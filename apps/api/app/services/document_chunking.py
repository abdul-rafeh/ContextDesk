from __future__ import annotations

import hashlib
import re
from collections.abc import Sequence
from dataclasses import dataclass
from uuid import UUID, uuid4

from sqlalchemy.ext.asyncio import AsyncSession

from app.core.authorization import OrganizationAccessContext, assert_role_at_least
from app.core.config import Settings, get_settings
from app.core.exceptions import (
    DocumentContentUnavailableError,
    InvalidDocumentStateError,
    ResourceNotFoundError,
)
from app.models.document import Document, DocumentStatus
from app.models.document_chunk import DocumentChunk
from app.models.document_content import DocumentContent
from app.models.organization_membership import OrganizationRole
from app.repositories.document_chunks import DocumentChunkRepository
from app.repositories.document_contents import DocumentContentRepository
from app.repositories.documents import DocumentRepository

_TOKEN_RE = re.compile(r"\S+")
_SENTENCE_BOUNDARY_RE = re.compile(r"[.!?][\"')\]]?\s+")


@dataclass(frozen=True)
class TokenSpan:
    start: int
    end: int


@dataclass(frozen=True)
class GeneratedChunk:
    sequence_number: int
    content: str
    content_hash: str
    character_count: int
    token_count: int
    start_offset: int
    end_offset: int


@dataclass(frozen=True)
class ChunkingSummary:
    document_id: UUID
    document_status: DocumentStatus
    total_chunks: int
    chunking_strategy: str
    chunking_version: str
    document_content_id: UUID | None


class WhitespaceTokenCounter:
    """Deterministic tokenizer estimate until a production tokenizer is introduced."""

    def spans(self, text: str) -> list[TokenSpan]:
        return [TokenSpan(match.start(), match.end()) for match in _TOKEN_RE.finditer(text)]

    def count(self, text: str) -> int:
        return len(_TOKEN_RE.findall(text))


class RecursiveTextChunker:
    def __init__(
        self,
        *,
        chunk_size_tokens: int,
        chunk_overlap_tokens: int,
        chunk_min_tokens: int,
        token_counter: WhitespaceTokenCounter | None = None,
    ) -> None:
        if chunk_size_tokens <= 0:
            raise ValueError("chunk_size_tokens must be greater than 0")
        if chunk_overlap_tokens < 0:
            raise ValueError("chunk_overlap_tokens must be greater than or equal to 0")
        if chunk_overlap_tokens >= chunk_size_tokens:
            raise ValueError("chunk_overlap_tokens must be smaller than chunk_size_tokens")
        if chunk_min_tokens < 0:
            raise ValueError("chunk_min_tokens must be greater than or equal to 0")
        if chunk_min_tokens > chunk_size_tokens:
            raise ValueError("chunk_min_tokens must be smaller than or equal to chunk_size_tokens")

        self.chunk_size_tokens = chunk_size_tokens
        self.chunk_overlap_tokens = chunk_overlap_tokens
        self.chunk_min_tokens = chunk_min_tokens
        self.token_counter = token_counter or WhitespaceTokenCounter()

    def chunk(self, text: str) -> list[GeneratedChunk]:
        token_spans = self.token_counter.spans(text)
        if not text.strip() or not token_spans:
            return []

        chunks: list[GeneratedChunk] = []
        start_token_index = 0
        while start_token_index < len(token_spans):
            chunk = self._build_next_chunk(
                text=text,
                token_spans=token_spans,
                start_token_index=start_token_index,
                sequence_number=len(chunks),
            )
            if chunk is None:
                break
            chunks.append(chunk)

            end_token_index = self._first_token_index_after_offset(token_spans, chunk.end_offset)
            if end_token_index >= len(token_spans):
                break
            start_token_index = max(
                end_token_index - self.chunk_overlap_tokens,
                start_token_index + 1,
            )

        return chunks

    def _build_next_chunk(
        self,
        *,
        text: str,
        token_spans: Sequence[TokenSpan],
        start_token_index: int,
        sequence_number: int,
    ) -> GeneratedChunk | None:
        start_offset = token_spans[start_token_index].start
        target_end_token_index = min(start_token_index + self.chunk_size_tokens, len(token_spans))
        target_end_offset = token_spans[target_end_token_index - 1].end
        is_final_window = target_end_token_index >= len(token_spans)
        end_offset = (
            target_end_offset
            if is_final_window
            else self._choose_boundary(
                text=text,
                start_offset=start_offset,
                target_end_offset=target_end_offset,
                token_spans=token_spans,
            )
        )

        trimmed_start, trimmed_end = self._trim_span(text, start_offset, end_offset)
        if trimmed_start >= trimmed_end:
            return None

        content = text[trimmed_start:trimmed_end]
        token_count = self.token_counter.count(content)
        if token_count == 0:
            return None

        return GeneratedChunk(
            sequence_number=sequence_number,
            content=content,
            content_hash=hashlib.sha256(content.encode("utf-8")).hexdigest(),
            character_count=len(content),
            token_count=token_count,
            start_offset=trimmed_start,
            end_offset=trimmed_end,
        )

    def _choose_boundary(
        self,
        *,
        text: str,
        start_offset: int,
        target_end_offset: int,
        token_spans: Sequence[TokenSpan],
    ) -> int:
        minimum_end_offset = self._minimum_end_offset(
            token_spans=token_spans,
            start_offset=start_offset,
            target_end_offset=target_end_offset,
        )
        candidates = [
            self._last_paragraph_boundary(text, start_offset, target_end_offset),
            self._last_newline_boundary(text, start_offset, target_end_offset),
            self._last_sentence_boundary(text, start_offset, target_end_offset),
            self._last_whitespace_boundary(text, start_offset, target_end_offset),
        ]
        for candidate in candidates:
            if candidate is not None and minimum_end_offset <= candidate < target_end_offset:
                return candidate
        return target_end_offset

    def _minimum_end_offset(
        self,
        *,
        token_spans: Sequence[TokenSpan],
        start_offset: int,
        target_end_offset: int,
    ) -> int:
        if self.chunk_min_tokens == 0:
            return start_offset + 1
        tokens_after_start = [span for span in token_spans if span.start >= start_offset]
        if len(tokens_after_start) <= self.chunk_min_tokens:
            return target_end_offset
        return tokens_after_start[self.chunk_min_tokens - 1].end

    def _last_paragraph_boundary(
        self,
        text: str,
        start_offset: int,
        target_end_offset: int,
    ) -> int | None:
        index = text.rfind("\n\n", start_offset, target_end_offset)
        return index + 2 if index >= 0 else None

    def _last_newline_boundary(
        self,
        text: str,
        start_offset: int,
        target_end_offset: int,
    ) -> int | None:
        index = text.rfind("\n", start_offset, target_end_offset)
        return index + 1 if index >= 0 else None

    def _last_sentence_boundary(
        self,
        text: str,
        start_offset: int,
        target_end_offset: int,
    ) -> int | None:
        window = text[start_offset:target_end_offset]
        matches = list(_SENTENCE_BOUNDARY_RE.finditer(window))
        return start_offset + matches[-1].end() if matches else None

    def _last_whitespace_boundary(
        self,
        text: str,
        start_offset: int,
        target_end_offset: int,
    ) -> int | None:
        for offset in range(target_end_offset - 1, start_offset, -1):
            if text[offset].isspace():
                return offset + 1
        return None

    def _trim_span(self, text: str, start_offset: int, end_offset: int) -> tuple[int, int]:
        while start_offset < end_offset and text[start_offset].isspace():
            start_offset += 1
        while end_offset > start_offset and text[end_offset - 1].isspace():
            end_offset -= 1
        return start_offset, end_offset

    def _first_token_index_after_offset(
        self,
        token_spans: Sequence[TokenSpan],
        offset: int,
    ) -> int:
        for index, span in enumerate(token_spans):
            if span.end > offset:
                return index
        return len(token_spans)


class DocumentChunkingService:
    def __init__(
        self,
        session: AsyncSession,
        document_repository: DocumentRepository | None = None,
        content_repository: DocumentContentRepository | None = None,
        chunk_repository: DocumentChunkRepository | None = None,
        settings: Settings | None = None,
        chunker: RecursiveTextChunker | None = None,
    ) -> None:
        self.session = session
        self.document_repository = document_repository or DocumentRepository(session)
        self.content_repository = content_repository or DocumentContentRepository(session)
        self.chunk_repository = chunk_repository or DocumentChunkRepository(session)
        self.settings = settings or get_settings()
        self.chunker = chunker or RecursiveTextChunker(
            chunk_size_tokens=self.settings.chunk_size_tokens,
            chunk_overlap_tokens=self.settings.chunk_overlap_tokens,
            chunk_min_tokens=self.settings.chunk_min_tokens,
        )

    async def chunk_document_for_access(
        self,
        *,
        access_context: OrganizationAccessContext,
        document_id: UUID,
        rebuild: bool = False,
    ) -> ChunkingSummary:
        assert_role_at_least(access_context.role, OrganizationRole.ADMIN)
        return await self.chunk_document(
            organization_id=access_context.organization.id,
            document_id=document_id,
            rebuild=rebuild,
        )

    async def chunk_document(
        self,
        *,
        organization_id: UUID,
        document_id: UUID,
        rebuild: bool = False,
    ) -> ChunkingSummary:
        document, content = await self._get_document_and_content(
            organization_id=organization_id,
            document_id=document_id,
        )
        current_count = await self.chunk_repository.count_current_by_document(
            organization_id=organization_id,
            document_id=document_id,
            document_content_id=content.id,
            chunking_strategy=self.settings.chunking_strategy,
            chunking_version=self.settings.chunking_version,
        )
        total_count = await self.chunk_repository.count_by_document_for_organization(
            organization_id=organization_id,
            document_id=document_id,
        )
        if not rebuild and current_count > 0 and current_count == total_count:
            if document.status != DocumentStatus.READY_FOR_EMBEDDING:
                await self._mark_ready_for_embedding(document)
            return self._summary(document=document, content=content, total_chunks=current_count)

        self._assert_document_is_chunkable(document=document, rebuild=rebuild)
        generated_chunks = self.chunker.chunk(content.normalized_text)
        if not generated_chunks:
            raise DocumentContentUnavailableError("Extracted content is empty after normalization")
        chunks = [
            self._build_model(
                generated=generated,
                organization_id=organization_id,
                document_id=document_id,
                document_content_id=content.id,
            )
            for generated in generated_chunks
        ]

        try:
            await self.document_repository.mark_chunking(document)
            await self.chunk_repository.delete_by_document_for_organization(
                organization_id=organization_id,
                document_id=document_id,
            )
            await self.chunk_repository.create_many(chunks)
            await self.document_repository.mark_ready_for_embedding(document)
            await self.session.commit()
        except Exception:
            await self.session.rollback()
            await self._mark_chunking_failed(
                organization_id=organization_id,
                document_id=document_id,
                reason="Document chunking failed",
            )
            raise

        return self._summary(document=document, content=content, total_chunks=len(chunks))

    async def list_chunks(
        self,
        *,
        organization_id: UUID,
        document_id: UUID,
        limit: int,
        offset: int,
    ) -> tuple[Document, Sequence[DocumentChunk], int]:
        document = await self.document_repository.get_by_id_for_organization(
            organization_id=organization_id,
            document_id=document_id,
        )
        if document is None:
            raise ResourceNotFoundError("Document", str(document_id))
        chunks = await self.chunk_repository.list_by_document_for_organization(
            organization_id=organization_id,
            document_id=document_id,
            limit=limit,
            offset=offset,
        )
        total = await self.chunk_repository.count_by_document_for_organization(
            organization_id=organization_id,
            document_id=document_id,
        )
        return document, chunks, total

    async def get_status(
        self,
        *,
        organization_id: UUID,
        document_id: UUID,
    ) -> ChunkingSummary:
        document = await self.document_repository.get_by_id_for_organization(
            organization_id=organization_id,
            document_id=document_id,
        )
        if document is None:
            raise ResourceNotFoundError("Document", str(document_id))
        content = await self.content_repository.get_by_document_for_organization(
            organization_id=organization_id,
            document_id=document_id,
        )
        total = await self.chunk_repository.count_by_document_for_organization(
            organization_id=organization_id,
            document_id=document_id,
        )
        return self._summary(document=document, content=content, total_chunks=total)

    async def _get_document_and_content(
        self,
        *,
        organization_id: UUID,
        document_id: UUID,
    ) -> tuple[Document, DocumentContent]:
        document = await self.document_repository.get_by_id_for_organization(
            organization_id=organization_id,
            document_id=document_id,
        )
        if document is None:
            raise ResourceNotFoundError("Document", str(document_id))
        content = await self.content_repository.get_by_document_for_organization(
            organization_id=organization_id,
            document_id=document_id,
        )
        if content is None or not content.normalized_text.strip():
            raise DocumentContentUnavailableError()
        return document, content

    def _assert_document_is_chunkable(self, *, document: Document, rebuild: bool) -> None:
        eligible_statuses = {
            DocumentStatus.READY_FOR_CHUNKING,
            DocumentStatus.CHUNKING_FAILED,
        }
        if rebuild:
            eligible_statuses.add(DocumentStatus.READY_FOR_EMBEDDING)
        if document.status not in eligible_statuses:
            raise InvalidDocumentStateError("Document is not eligible for chunking")

    def _build_model(
        self,
        *,
        generated: GeneratedChunk,
        organization_id: UUID,
        document_id: UUID,
        document_content_id: UUID,
    ) -> DocumentChunk:
        return DocumentChunk(
            id=uuid4(),
            organization_id=organization_id,
            document_id=document_id,
            document_content_id=document_content_id,
            sequence_number=generated.sequence_number,
            content=generated.content,
            content_hash=generated.content_hash,
            character_count=generated.character_count,
            token_count=generated.token_count,
            start_offset=generated.start_offset,
            end_offset=generated.end_offset,
            chunking_strategy=self.settings.chunking_strategy,
            chunking_version=self.settings.chunking_version,
        )

    async def _mark_ready_for_embedding(self, document: Document) -> None:
        try:
            await self.document_repository.mark_ready_for_embedding(document)
            await self.session.commit()
        except Exception:
            await self.session.rollback()
            raise

    async def _mark_chunking_failed(
        self,
        *,
        organization_id: UUID,
        document_id: UUID,
        reason: str,
    ) -> None:
        document = await self.document_repository.get_by_id_for_organization(
            organization_id=organization_id,
            document_id=document_id,
        )
        if document is None:
            return
        try:
            await self.document_repository.mark_chunking_failed(document, reason)
            await self.session.commit()
        except Exception:
            await self.session.rollback()
            raise

    def _summary(
        self,
        *,
        document: Document,
        content: DocumentContent | None,
        total_chunks: int,
    ) -> ChunkingSummary:
        return ChunkingSummary(
            document_id=document.id,
            document_status=document.status,
            total_chunks=total_chunks,
            chunking_strategy=self.settings.chunking_strategy,
            chunking_version=self.settings.chunking_version,
            document_content_id=content.id if content is not None else None,
        )
