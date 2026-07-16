from __future__ import annotations

from collections.abc import Sequence
from dataclasses import dataclass
from datetime import datetime
from uuid import UUID

from sqlalchemy.ext.asyncio import AsyncSession

from app.core.authorization import OrganizationAccessContext, assert_role_at_least
from app.core.config import Settings, get_settings
from app.core.exceptions import (
    EmbeddingProviderError,
    EmbeddingResponseError,
    InvalidDocumentStateError,
    ResourceNotFoundError,
)
from app.models.document import Document, DocumentEmbeddingStatus, DocumentStatus
from app.models.document_chunk import DocumentChunk
from app.models.organization_membership import OrganizationRole
from app.repositories.document_chunks import (
    ChunkEmbeddingUpdate,
    DocumentChunkRepository,
    EmbeddingConfiguration,
)
from app.repositories.documents import DocumentRepository
from app.services.embeddings import EmbeddingProvider, build_embedding_provider


@dataclass(frozen=True)
class DocumentEmbeddingSummary:
    document_id: UUID
    status: DocumentEmbeddingStatus
    total_chunks: int
    embedded_chunks: int
    failed_chunks: int
    provider: str
    model: str
    dimensions: int
    pipeline_version: str
    started_at: datetime | None
    completed_at: datetime | None
    last_error_category: str | None


class DocumentEmbeddingService:
    def __init__(
        self,
        session: AsyncSession,
        document_repository: DocumentRepository | None = None,
        chunk_repository: DocumentChunkRepository | None = None,
        settings: Settings | None = None,
        provider: EmbeddingProvider | None = None,
    ) -> None:
        self.session = session
        self.document_repository = document_repository or DocumentRepository(session)
        self.chunk_repository = chunk_repository or DocumentChunkRepository(session)
        self.settings = settings or get_settings()
        self.provider = provider
        self.configuration = EmbeddingConfiguration(
            provider=provider.provider_name
            if provider is not None
            else self.settings.embedding_provider,
            model=provider.model_name if provider is not None else self.settings.embedding_model,
            dimensions=provider.dimensions
            if provider is not None
            else self.settings.embedding_dimensions,
            version=self.settings.embedding_pipeline_version,
        )

    async def embed_document_for_access(
        self,
        *,
        access_context: OrganizationAccessContext,
        document_id: UUID,
        rebuild: bool = False,
    ) -> DocumentEmbeddingSummary:
        assert_role_at_least(access_context.role, OrganizationRole.ADMIN)
        return await self.embed_document(
            organization_id=access_context.organization.id,
            document_id=document_id,
            rebuild=rebuild,
        )

    async def embed_document(
        self,
        *,
        organization_id: UUID,
        document_id: UUID,
        rebuild: bool = False,
    ) -> DocumentEmbeddingSummary:
        document = await self._get_document(
            organization_id=organization_id, document_id=document_id
        )
        await self._assert_eligible(document=document)

        total_chunks = await self.chunk_repository.count_by_document_for_organization(
            organization_id=organization_id,
            document_id=document_id,
        )
        current_chunks = await self.chunk_repository.count_current_embeddings(
            organization_id=organization_id,
            document_id=document_id,
            configuration=self.configuration,
        )
        if not rebuild and total_chunks > 0 and current_chunks == total_chunks:
            if document.embedding_status != DocumentEmbeddingStatus.COMPLETED:
                await self._mark_completed(document)
            return await self.get_embedding_status(
                organization_id=organization_id,
                document_id=document_id,
            )

        claimed = await self.document_repository.claim_embedding_job(
            organization_id=organization_id,
            document_id=document_id,
            rebuild=rebuild,
        )
        if not claimed:
            document = await self._get_document(
                organization_id=organization_id,
                document_id=document_id,
            )
            if document.embedding_status == DocumentEmbeddingStatus.PROCESSING:
                raise InvalidDocumentStateError("Document embedding is already in progress")
            return await self.get_embedding_status(
                organization_id=organization_id,
                document_id=document_id,
            )
        await self.session.commit()

        try:
            if rebuild:
                await self.chunk_repository.clear_embeddings_for_document(
                    organization_id=organization_id,
                    document_id=document_id,
                )
                await self.session.commit()

            chunks = await self.chunk_repository.list_missing_current_embeddings(
                organization_id=organization_id,
                document_id=document_id,
                configuration=self.configuration,
            )
            self._validate_chunks(chunks)
            provider = self._get_provider()

            for batch in self._batches(list(chunks), self.settings.embedding_batch_size):
                vectors = await provider.embed_texts(
                    [self.prepare_embedding_input(chunk) for chunk in batch]
                )
                updates = [
                    ChunkEmbeddingUpdate(chunk_id=chunk.id, vector=vector)
                    for chunk, vector in zip(batch, vectors.vectors, strict=True)
                ]
                await self.chunk_repository.update_embedding_batch(
                    organization_id=organization_id,
                    document_id=document_id,
                    updates=updates,
                    configuration=self.configuration,
                )
                await self.session.commit()

            current_after = await self.chunk_repository.count_current_embeddings(
                organization_id=organization_id,
                document_id=document_id,
                configuration=self.configuration,
            )
            total_after = await self.chunk_repository.count_by_document_for_organization(
                organization_id=organization_id,
                document_id=document_id,
            )
            if total_after == 0 or current_after != total_after:
                raise InvalidDocumentStateError("Document embeddings are incomplete")

            document = await self._get_document(
                organization_id=organization_id,
                document_id=document_id,
            )
            await self._mark_completed(document)
        except Exception as exc:
            await self.session.rollback()
            await self._mark_failed(
                organization_id=organization_id,
                document_id=document_id,
                reason=self._failure_category(exc),
            )
            raise

        return await self.get_embedding_status(
            organization_id=organization_id,
            document_id=document_id,
        )

    async def get_embedding_status(
        self,
        *,
        organization_id: UUID,
        document_id: UUID,
    ) -> DocumentEmbeddingSummary:
        document = await self._get_document(
            organization_id=organization_id, document_id=document_id
        )
        total = await self.chunk_repository.count_by_document_for_organization(
            organization_id=organization_id,
            document_id=document_id,
        )
        embedded = await self.chunk_repository.count_current_embeddings(
            organization_id=organization_id,
            document_id=document_id,
            configuration=self.configuration,
        )
        failed = await self.chunk_repository.count_embedding_failures(
            organization_id=organization_id,
            document_id=document_id,
        )
        return DocumentEmbeddingSummary(
            document_id=document.id,
            status=document.embedding_status,
            total_chunks=total,
            embedded_chunks=embedded,
            failed_chunks=failed,
            provider=self.configuration.provider,
            model=self.configuration.model,
            dimensions=self.configuration.dimensions,
            pipeline_version=self.configuration.version,
            started_at=document.embedding_started_at,
            completed_at=document.embedding_completed_at,
            last_error_category=document.embedding_error,
        )

    def prepare_embedding_input(self, chunk: DocumentChunk) -> str:
        return chunk.content

    async def _get_document(self, *, organization_id: UUID, document_id: UUID) -> Document:
        document = await self.document_repository.get_by_id_for_organization(
            organization_id=organization_id,
            document_id=document_id,
        )
        if document is None:
            raise ResourceNotFoundError("Document", str(document_id))
        return document

    async def _assert_eligible(self, *, document: Document) -> None:
        if document.status != DocumentStatus.READY_FOR_EMBEDDING:
            raise InvalidDocumentStateError("Document is not ready for embedding")
        if document.status == DocumentStatus.DELETING:
            raise InvalidDocumentStateError("Document is deleting")
        total = await self.chunk_repository.count_by_document_for_organization(
            organization_id=document.organization_id,
            document_id=document.id,
        )
        if total == 0:
            raise InvalidDocumentStateError("Document has no chunks to embed")

    def _validate_chunks(self, chunks: Sequence[DocumentChunk]) -> None:
        if not chunks:
            return
        for chunk in chunks:
            if not chunk.content.strip():
                raise InvalidDocumentStateError("Document contains an empty chunk")

    def _batches(
        self,
        chunks: list[DocumentChunk],
        batch_size: int,
    ) -> list[list[DocumentChunk]]:
        if batch_size <= 0:
            raise InvalidDocumentStateError("Embedding batch size must be positive")
        return [chunks[index : index + batch_size] for index in range(0, len(chunks), batch_size)]

    def _get_provider(self) -> EmbeddingProvider:
        if self.provider is None:
            self.provider = build_embedding_provider(self.settings)
        return self.provider

    async def _mark_completed(self, document: Document) -> None:
        try:
            await self.document_repository.mark_embedding_completed(document)
            await self.session.commit()
        except Exception:
            await self.session.rollback()
            raise

    async def _mark_failed(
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
            await self.document_repository.mark_embedding_failed(document, reason)
            await self.session.commit()
        except Exception:
            await self.session.rollback()
            raise

    def _failure_category(self, exc: Exception) -> str:
        if isinstance(exc, EmbeddingProviderError | EmbeddingResponseError):
            return exc.category
        if isinstance(exc, InvalidDocumentStateError):
            return "invalid_document_state"
        return "embedding_failed"
