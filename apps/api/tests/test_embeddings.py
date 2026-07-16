from datetime import UTC, datetime
from types import SimpleNamespace
from uuid import UUID, uuid4

import pytest

from app.core.exceptions import (
    EmbeddingResponseError,
    InvalidDocumentStateError,
    ResourceNotFoundError,
)
from app.models.document import Document, DocumentEmbeddingStatus, DocumentStatus
from app.models.document_chunk import DocumentChunk
from app.repositories.document_chunks import ChunkEmbeddingUpdate, EmbeddingConfiguration
from app.services.document_embeddings import DocumentEmbeddingService
from app.services.embeddings import FakeEmbeddingProvider, validate_embedding_vectors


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

    async def claim_embedding_job(
        self,
        *,
        organization_id: UUID,
        document_id: UUID,
        rebuild: bool,
    ) -> bool:
        _ = rebuild
        if self.document.organization_id != organization_id or self.document.id != document_id:
            return False
        if self.document.embedding_status == DocumentEmbeddingStatus.PROCESSING:
            return False
        self.document.embedding_status = DocumentEmbeddingStatus.PROCESSING
        self.document.embedding_started_at = datetime.now(UTC)
        self.document.embedding_completed_at = None
        self.document.embedding_error = None
        return True

    async def mark_embedding_completed(self, document: Document) -> Document:
        document.embedding_status = DocumentEmbeddingStatus.COMPLETED
        document.embedding_completed_at = datetime.now(UTC)
        document.embedding_error = None
        return document

    async def mark_embedding_failed(self, document: Document, reason: str) -> Document:
        document.embedding_status = DocumentEmbeddingStatus.FAILED
        document.embedding_error = reason
        return document


class FakeChunkRepository:
    def __init__(self, chunks: list[DocumentChunk]) -> None:
        self.chunks = chunks
        self.clear_calls = 0
        self.update_batches: list[list[UUID]] = []

    async def count_by_document_for_organization(
        self,
        *,
        organization_id: UUID,
        document_id: UUID,
    ) -> int:
        return len(self._scoped(organization_id, document_id))

    async def list_missing_current_embeddings(
        self,
        *,
        organization_id: UUID,
        document_id: UUID,
        configuration: EmbeddingConfiguration,
    ) -> list[DocumentChunk]:
        return [
            chunk
            for chunk in self._scoped(organization_id, document_id)
            if not self._is_current(chunk, configuration)
        ]

    async def count_current_embeddings(
        self,
        *,
        organization_id: UUID,
        document_id: UUID,
        configuration: EmbeddingConfiguration,
    ) -> int:
        return len(
            [
                chunk
                for chunk in self._scoped(organization_id, document_id)
                if self._is_current(chunk, configuration)
            ]
        )

    async def count_embedding_failures(
        self,
        *,
        organization_id: UUID,
        document_id: UUID,
    ) -> int:
        return len(
            [
                chunk
                for chunk in self._scoped(organization_id, document_id)
                if chunk.embedding_error is not None
            ]
        )

    async def clear_embeddings_for_document(
        self,
        *,
        organization_id: UUID,
        document_id: UUID,
    ) -> None:
        self.clear_calls += 1
        for chunk in self._scoped(organization_id, document_id):
            chunk.embedding = None
            chunk.embedding_provider = None
            chunk.embedding_model = None
            chunk.embedding_dimensions = None
            chunk.embedding_version = None
            chunk.embedded_at = None

    async def update_embedding_batch(
        self,
        *,
        organization_id: UUID,
        document_id: UUID,
        updates: list[ChunkEmbeddingUpdate],
        configuration: EmbeddingConfiguration,
    ) -> None:
        chunks_by_id = {chunk.id: chunk for chunk in self._scoped(organization_id, document_id)}
        self.update_batches.append([update.chunk_id for update in updates])
        now = datetime.now(UTC)
        for update in updates:
            chunk = chunks_by_id[update.chunk_id]
            chunk.embedding = update.vector
            chunk.embedding_provider = configuration.provider
            chunk.embedding_model = configuration.model
            chunk.embedding_dimensions = configuration.dimensions
            chunk.embedding_version = configuration.version
            chunk.embedded_at = now
            chunk.embedding_error = None

    def _scoped(self, organization_id: UUID, document_id: UUID) -> list[DocumentChunk]:
        return [
            chunk
            for chunk in self.chunks
            if chunk.organization_id == organization_id and chunk.document_id == document_id
        ]

    def _is_current(
        self,
        chunk: DocumentChunk,
        configuration: EmbeddingConfiguration,
    ) -> bool:
        return (
            chunk.embedding is not None
            and chunk.embedding_provider == configuration.provider
            and chunk.embedding_model == configuration.model
            and chunk.embedding_dimensions == configuration.dimensions
            and chunk.embedding_version == configuration.version
        )


class CountingProvider(FakeEmbeddingProvider):
    def __init__(self) -> None:
        super().__init__(model_name="fake-model", dimensions=4)
        self.calls: list[list[str]] = []

    async def embed_texts(self, texts: list[str]):
        self.calls.append(list(texts))
        return await super().embed_texts(texts)


def make_document(
    *,
    organization_id: UUID | None = None,
    status: DocumentStatus = DocumentStatus.READY_FOR_EMBEDDING,
    embedding_status: DocumentEmbeddingStatus = DocumentEmbeddingStatus.NOT_STARTED,
) -> Document:
    now = datetime.now(UTC)
    return Document(
        id=uuid4(),
        organization_id=organization_id or uuid4(),
        uploaded_by_user_id=uuid4(),
        original_filename="policy.txt",
        display_name="policy.txt",
        storage_bucket="contextdesk-documents",
        storage_path="organizations/test/documents/test/policy.txt",
        mime_type="text/plain",
        file_extension="txt",
        size_bytes=128,
        status=status,
        embedding_status=embedding_status,
        created_at=now,
        updated_at=now,
        uploaded_at=now,
    )


def make_chunk(document: Document, sequence_number: int, content: str) -> DocumentChunk:
    return DocumentChunk(
        id=uuid4(),
        organization_id=document.organization_id,
        document_id=document.id,
        document_content_id=uuid4(),
        sequence_number=sequence_number,
        content=content,
        content_hash="hash",
        character_count=len(content),
        token_count=max(len(content.split()), 1),
        start_offset=sequence_number * 100,
        end_offset=sequence_number * 100 + len(content),
        chunking_strategy="recursive_text",
        chunking_version="v1",
    )


def make_settings() -> SimpleNamespace:
    return SimpleNamespace(
        embedding_provider="fake",
        embedding_model="fake-model",
        embedding_dimensions=4,
        embedding_batch_size=2,
        embedding_pipeline_version="v1",
    )


def test_validate_embedding_vectors_rejects_bad_counts_and_values() -> None:
    validate_embedding_vectors(vectors=[[0.1, 0.2]], expected_count=1, expected_dimensions=2)

    with pytest.raises(EmbeddingResponseError):
        validate_embedding_vectors(vectors=[], expected_count=1, expected_dimensions=2)
    with pytest.raises(EmbeddingResponseError):
        validate_embedding_vectors(vectors=[[0.1]], expected_count=1, expected_dimensions=2)
    with pytest.raises(EmbeddingResponseError):
        validate_embedding_vectors(
            vectors=[[float("nan"), 0.2]], expected_count=1, expected_dimensions=2
        )
    with pytest.raises(EmbeddingResponseError):
        validate_embedding_vectors(vectors=[[]], expected_count=1, expected_dimensions=2)


@pytest.mark.asyncio
async def test_fake_provider_is_deterministic_and_ordered() -> None:
    provider = FakeEmbeddingProvider(model_name="fake", dimensions=4)

    first = await provider.embed_texts(["alpha", "beta"])
    second = await provider.embed_texts(["alpha", "beta"])

    assert first.vectors == second.vectors
    assert first.vectors[0] != first.vectors[1]
    assert first.dimensions == 4


@pytest.mark.asyncio
async def test_embedding_pipeline_batches_and_marks_completed() -> None:
    document = make_document()
    chunks = [make_chunk(document, index, f"chunk {index}") for index in range(5)]
    provider = CountingProvider()
    repository = FakeChunkRepository(chunks)
    service = DocumentEmbeddingService(
        FakeSession(),  # type: ignore[arg-type]
        FakeDocumentRepository(document),  # type: ignore[arg-type]
        repository,  # type: ignore[arg-type]
        make_settings(),  # type: ignore[arg-type]
        provider,
    )

    summary = await service.embed_document(
        organization_id=document.organization_id,
        document_id=document.id,
    )

    assert summary.status == DocumentEmbeddingStatus.COMPLETED
    assert summary.embedded_chunks == 5
    assert [len(call) for call in provider.calls] == [2, 2, 1]
    assert [len(batch) for batch in repository.update_batches] == [2, 2, 1]
    assert all(chunk.embedding is not None for chunk in chunks)


@pytest.mark.asyncio
async def test_current_embeddings_are_skipped() -> None:
    document = make_document(embedding_status=DocumentEmbeddingStatus.COMPLETED)
    chunks = [make_chunk(document, 0, "already embedded")]
    chunks[0].embedding = [0.0, 0.1, 0.2, 0.3]
    chunks[0].embedding_provider = "fake"
    chunks[0].embedding_model = "fake-model"
    chunks[0].embedding_dimensions = 4
    chunks[0].embedding_version = "v1"
    provider = CountingProvider()
    service = DocumentEmbeddingService(
        FakeSession(),  # type: ignore[arg-type]
        FakeDocumentRepository(document),  # type: ignore[arg-type]
        FakeChunkRepository(chunks),  # type: ignore[arg-type]
        make_settings(),  # type: ignore[arg-type]
        provider,
    )

    summary = await service.embed_document(
        organization_id=document.organization_id,
        document_id=document.id,
    )

    assert summary.embedded_chunks == 1
    assert provider.calls == []


@pytest.mark.asyncio
async def test_non_ready_document_is_rejected() -> None:
    document = make_document(status=DocumentStatus.UPLOADED)
    service = DocumentEmbeddingService(
        FakeSession(),  # type: ignore[arg-type]
        FakeDocumentRepository(document),  # type: ignore[arg-type]
        FakeChunkRepository([make_chunk(document, 0, "chunk")]),  # type: ignore[arg-type]
        make_settings(),  # type: ignore[arg-type]
        CountingProvider(),
    )

    with pytest.raises(InvalidDocumentStateError):
        await service.embed_document(
            organization_id=document.organization_id,
            document_id=document.id,
        )


@pytest.mark.asyncio
async def test_cross_tenant_document_fails_before_provider_call() -> None:
    document = make_document()
    provider = CountingProvider()
    service = DocumentEmbeddingService(
        FakeSession(),  # type: ignore[arg-type]
        FakeDocumentRepository(document),  # type: ignore[arg-type]
        FakeChunkRepository([make_chunk(document, 0, "chunk")]),  # type: ignore[arg-type]
        make_settings(),  # type: ignore[arg-type]
        provider,
    )

    with pytest.raises(ResourceNotFoundError):
        await service.embed_document(organization_id=uuid4(), document_id=document.id)
    assert provider.calls == []
