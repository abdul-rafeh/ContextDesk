from datetime import UTC, datetime
from types import SimpleNamespace
from uuid import UUID, uuid4

import pytest

from app.core.exceptions import InvalidDocumentStateError
from app.models.document import Document, DocumentStatus
from app.models.document_chunk import DocumentChunk
from app.models.document_content import DocumentContent
from app.services.document_chunking import DocumentChunkingService, RecursiveTextChunker


class FakeSession:
    def __init__(self) -> None:
        self.commits = 0
        self.rollbacks = 0

    async def commit(self) -> None:
        self.commits += 1

    async def rollback(self) -> None:
        self.rollbacks += 1


class FakeDocumentRepository:
    def __init__(self, document: Document) -> None:
        self.document = document

    async def get_by_id_for_organization(
        self,
        *,
        organization_id: UUID,
        document_id: UUID,
    ) -> Document | None:
        if self.document.organization_id == organization_id and self.document.id == document_id:
            return self.document
        return None

    async def mark_chunking(self, document: Document) -> Document:
        document.status = DocumentStatus.CHUNKING
        document.failure_reason = None
        return document

    async def mark_ready_for_embedding(self, document: Document) -> Document:
        document.status = DocumentStatus.READY_FOR_EMBEDDING
        document.failure_reason = None
        return document

    async def mark_chunking_failed(self, document: Document, reason: str) -> Document:
        document.status = DocumentStatus.CHUNKING_FAILED
        document.failure_reason = reason
        return document


class FakeContentRepository:
    def __init__(self, content: DocumentContent) -> None:
        self.content = content

    async def get_by_document_for_organization(
        self,
        *,
        organization_id: UUID,
        document_id: UUID,
    ) -> DocumentContent | None:
        if (
            self.content.organization_id == organization_id
            and self.content.document_id == document_id
        ):
            return self.content
        return None


class FakeChunkRepository:
    def __init__(self) -> None:
        self.chunks: list[DocumentChunk] = []
        self.deletes = 0

    async def list_by_document_for_organization(
        self,
        *,
        organization_id: UUID,
        document_id: UUID,
        limit: int,
        offset: int,
    ) -> list[DocumentChunk]:
        scoped = [
            chunk
            for chunk in self.chunks
            if chunk.organization_id == organization_id and chunk.document_id == document_id
        ]
        return scoped[offset : offset + limit]

    async def count_by_document_for_organization(
        self,
        *,
        organization_id: UUID,
        document_id: UUID,
    ) -> int:
        return len(
            [
                chunk
                for chunk in self.chunks
                if chunk.organization_id == organization_id and chunk.document_id == document_id
            ]
        )

    async def count_current_by_document(
        self,
        *,
        organization_id: UUID,
        document_id: UUID,
        document_content_id: UUID,
        chunking_strategy: str,
        chunking_version: str,
    ) -> int:
        return len(
            [
                chunk
                for chunk in self.chunks
                if chunk.organization_id == organization_id
                and chunk.document_id == document_id
                and chunk.document_content_id == document_content_id
                and chunk.chunking_strategy == chunking_strategy
                and chunk.chunking_version == chunking_version
            ]
        )

    async def delete_by_document_for_organization(
        self,
        *,
        organization_id: UUID,
        document_id: UUID,
    ) -> None:
        self.deletes += 1
        self.chunks = [
            chunk
            for chunk in self.chunks
            if chunk.organization_id != organization_id or chunk.document_id != document_id
        ]

    async def create_many(self, chunks: list[DocumentChunk]) -> list[DocumentChunk]:
        self.chunks.extend(chunks)
        return chunks


def make_document(status: DocumentStatus = DocumentStatus.READY_FOR_CHUNKING) -> Document:
    now = datetime.now(UTC)
    return Document(
        id=uuid4(),
        organization_id=uuid4(),
        uploaded_by_user_id=uuid4(),
        original_filename="handbook.txt",
        display_name="handbook.txt",
        storage_bucket="contextdesk-documents",
        storage_path="organizations/test/documents/test/handbook.txt",
        mime_type="text/plain",
        file_extension="txt",
        size_bytes=256,
        status=status,
        created_at=now,
        updated_at=now,
        uploaded_at=now,
    )


def make_content(document: Document, text: str) -> DocumentContent:
    now = datetime.now(UTC)
    return DocumentContent(
        id=uuid4(),
        organization_id=document.organization_id,
        document_id=document.id,
        raw_text=None,
        normalized_text=text,
        character_count=len(text),
        word_count=len(text.split()),
        page_count=None,
        extraction_method="fake",
        content_hash="source-hash",
        language=None,
        metadata_json={},
        created_at=now,
        updated_at=now,
    )


def make_settings() -> SimpleNamespace:
    return SimpleNamespace(
        chunk_size_tokens=5,
        chunk_overlap_tokens=1,
        chunk_min_tokens=2,
        chunking_strategy="recursive_text",
        chunking_version="v1",
    )


def test_recursive_text_chunker_preserves_exact_offsets() -> None:
    text = "Alpha beta gamma.\n\nDelta epsilon zeta eta theta iota kappa lambda."
    chunker = RecursiveTextChunker(
        chunk_size_tokens=5,
        chunk_overlap_tokens=1,
        chunk_min_tokens=2,
    )

    chunks = chunker.chunk(text)

    assert len(chunks) >= 2
    assert [chunk.sequence_number for chunk in chunks] == list(range(len(chunks)))
    for chunk in chunks:
        assert chunk.content == text[chunk.start_offset : chunk.end_offset]
        assert chunk.content.strip() == chunk.content
        assert chunk.content_hash
        assert chunk.token_count > 0


def test_recursive_text_chunker_is_deterministic() -> None:
    text = " ".join(f"token-{index}" for index in range(30))
    chunker = RecursiveTextChunker(
        chunk_size_tokens=7,
        chunk_overlap_tokens=2,
        chunk_min_tokens=3,
    )

    first = chunker.chunk(text)
    second = chunker.chunk(text)

    assert first == second


def test_recursive_text_chunker_validates_overlap() -> None:
    with pytest.raises(ValueError, match="smaller than chunk_size_tokens"):
        RecursiveTextChunker(
            chunk_size_tokens=10,
            chunk_overlap_tokens=10,
            chunk_min_tokens=1,
        )


@pytest.mark.asyncio
async def test_chunk_document_replaces_chunks_and_marks_ready_for_embedding() -> None:
    document = make_document()
    content = make_content(document, "one two three four five six seven eight nine ten")
    session = FakeSession()
    chunk_repository = FakeChunkRepository()
    service = DocumentChunkingService(
        session,  # type: ignore[arg-type]
        FakeDocumentRepository(document),  # type: ignore[arg-type]
        FakeContentRepository(content),  # type: ignore[arg-type]
        chunk_repository,  # type: ignore[arg-type]
        make_settings(),  # type: ignore[arg-type]
    )

    summary = await service.chunk_document(
        organization_id=document.organization_id,
        document_id=document.id,
    )

    assert summary.document_status == DocumentStatus.READY_FOR_EMBEDDING
    assert summary.total_chunks == len(chunk_repository.chunks)
    assert document.status == DocumentStatus.READY_FOR_EMBEDDING
    assert chunk_repository.deletes == 1
    assert session.commits == 1


@pytest.mark.asyncio
async def test_chunk_document_is_idempotent_when_chunks_are_current() -> None:
    document = make_document(status=DocumentStatus.READY_FOR_EMBEDDING)
    content = make_content(document, "one two three four five six seven eight nine ten")
    session = FakeSession()
    chunk_repository = FakeChunkRepository()
    existing = DocumentChunk(
        id=uuid4(),
        organization_id=document.organization_id,
        document_id=document.id,
        document_content_id=content.id,
        sequence_number=0,
        content="one two three",
        content_hash="hash",
        character_count=13,
        token_count=3,
        start_offset=0,
        end_offset=13,
        chunking_strategy="recursive_text",
        chunking_version="v1",
    )
    chunk_repository.chunks.append(existing)
    service = DocumentChunkingService(
        session,  # type: ignore[arg-type]
        FakeDocumentRepository(document),  # type: ignore[arg-type]
        FakeContentRepository(content),  # type: ignore[arg-type]
        chunk_repository,  # type: ignore[arg-type]
        make_settings(),  # type: ignore[arg-type]
    )

    summary = await service.chunk_document(
        organization_id=document.organization_id,
        document_id=document.id,
    )

    assert summary.total_chunks == 1
    assert chunk_repository.deletes == 0
    assert chunk_repository.chunks == [existing]


@pytest.mark.asyncio
async def test_chunk_document_rejects_non_chunkable_status() -> None:
    document = make_document(status=DocumentStatus.UPLOADED)
    content = make_content(document, "one two three four five six")
    service = DocumentChunkingService(
        FakeSession(),  # type: ignore[arg-type]
        FakeDocumentRepository(document),  # type: ignore[arg-type]
        FakeContentRepository(content),  # type: ignore[arg-type]
        FakeChunkRepository(),  # type: ignore[arg-type]
        make_settings(),  # type: ignore[arg-type]
    )

    with pytest.raises(InvalidDocumentStateError):
        await service.chunk_document(
            organization_id=document.organization_id,
            document_id=document.id,
        )
