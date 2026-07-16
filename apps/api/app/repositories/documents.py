from collections.abc import Sequence
from datetime import UTC, datetime
from uuid import UUID

from sqlalchemy import delete, select, update
from sqlalchemy.ext.asyncio import AsyncSession

from app.models.document import Document, DocumentEmbeddingStatus, DocumentStatus


class DocumentRepository:
    def __init__(self, session: AsyncSession) -> None:
        self.session = session

    async def create(self, document: Document) -> Document:
        self.session.add(document)
        await self.session.flush()
        await self.session.refresh(document)
        return document

    async def get_by_id_for_organization(
        self,
        *,
        organization_id: UUID,
        document_id: UUID,
    ) -> Document | None:
        result = await self.session.execute(
            select(Document).where(
                Document.organization_id == organization_id,
                Document.id == document_id,
            )
        )
        return result.scalar_one_or_none()

    async def get_by_storage_path(self, storage_path: str) -> Document | None:
        result = await self.session.execute(
            select(Document).where(Document.storage_path == storage_path)
        )
        return result.scalar_one_or_none()

    async def list_by_organization(
        self,
        *,
        organization_id: UUID,
        limit: int,
        offset: int,
        status: DocumentStatus | None = None,
    ) -> Sequence[Document]:
        statement = select(Document).where(Document.organization_id == organization_id)
        if status is not None:
            statement = statement.where(Document.status == status)
        statement = (
            statement.order_by(Document.created_at.desc(), Document.id.desc())
            .limit(limit)
            .offset(offset)
        )
        result = await self.session.execute(statement)
        return result.scalars().all()

    async def count_ready_for_retrieval(
        self,
        *,
        organization_id: UUID,
        document_ids: Sequence[UUID],
    ) -> int:
        result = await self.session.execute(
            select(Document.id).where(
                Document.organization_id == organization_id,
                Document.id.in_(list(document_ids)),
                Document.status == DocumentStatus.READY_FOR_EMBEDDING,
                Document.embedding_status == DocumentEmbeddingStatus.COMPLETED,
            )
        )
        return len(result.scalars().all())

    async def update_status(
        self,
        document: Document,
        *,
        status: DocumentStatus,
        failure_reason: str | None = None,
    ) -> Document:
        document.status = status
        document.failure_reason = failure_reason
        await self.session.flush()
        await self.session.refresh(document)
        return document

    async def mark_uploaded(self, document: Document) -> Document:
        document.status = DocumentStatus.UPLOADED
        document.failure_reason = None
        document.uploaded_at = datetime.now(UTC)
        await self.session.flush()
        await self.session.refresh(document)
        return document

    async def mark_queued_for_processing(self, document: Document) -> Document:
        document.status = DocumentStatus.QUEUED_FOR_PROCESSING
        document.failure_reason = None
        await self.session.flush()
        await self.session.refresh(document)
        return document

    async def mark_processing(self, document: Document) -> Document:
        document.status = DocumentStatus.PROCESSING
        document.failure_reason = None
        await self.session.flush()
        await self.session.refresh(document)
        return document

    async def mark_ready_for_chunking(self, document: Document) -> Document:
        document.status = DocumentStatus.READY_FOR_CHUNKING
        document.failure_reason = None
        await self.session.flush()
        await self.session.refresh(document)
        return document

    async def mark_chunking(self, document: Document) -> Document:
        document.status = DocumentStatus.CHUNKING
        document.failure_reason = None
        await self.session.flush()
        await self.session.refresh(document)
        return document

    async def mark_ready_for_embedding(self, document: Document) -> Document:
        document.status = DocumentStatus.READY_FOR_EMBEDDING
        document.failure_reason = None
        await self.session.flush()
        await self.session.refresh(document)
        return document

    async def mark_chunking_failed(self, document: Document, reason: str) -> Document:
        document.status = DocumentStatus.CHUNKING_FAILED
        document.failure_reason = reason[:500]
        await self.session.flush()
        await self.session.refresh(document)
        return document

    async def mark_processing_failed(self, document: Document, reason: str) -> Document:
        document.status = DocumentStatus.PROCESSING_FAILED
        document.failure_reason = reason[:500]
        await self.session.flush()
        await self.session.refresh(document)
        return document

    async def mark_upload_failed(self, document: Document, reason: str) -> Document:
        document.status = DocumentStatus.UPLOAD_FAILED
        document.failure_reason = reason[:500]
        await self.session.flush()
        await self.session.refresh(document)
        return document

    async def claim_embedding_job(
        self,
        *,
        organization_id: UUID,
        document_id: UUID,
        rebuild: bool,
    ) -> bool:
        allowed_statuses = [
            DocumentEmbeddingStatus.NOT_STARTED,
            DocumentEmbeddingStatus.FAILED,
        ]
        if rebuild:
            allowed_statuses.append(DocumentEmbeddingStatus.COMPLETED)
        result = await self.session.execute(
            update(Document)
            .where(
                Document.organization_id == organization_id,
                Document.id == document_id,
                Document.embedding_status.in_(allowed_statuses),
                Document.status != DocumentStatus.DELETING,
            )
            .values(
                embedding_status=DocumentEmbeddingStatus.PROCESSING,
                embedding_started_at=datetime.now(UTC),
                embedding_completed_at=None,
                embedding_error=None,
            )
            .returning(Document.id)
        )
        await self.session.flush()
        return result.scalar_one_or_none() is not None

    async def mark_embedding_completed(self, document: Document) -> Document:
        document.embedding_status = DocumentEmbeddingStatus.COMPLETED
        document.embedding_completed_at = datetime.now(UTC)
        document.embedding_error = None
        await self.session.flush()
        await self.session.refresh(document)
        return document

    async def mark_embedding_failed(self, document: Document, reason: str) -> Document:
        document.embedding_status = DocumentEmbeddingStatus.FAILED
        document.embedding_error = reason[:500]
        await self.session.flush()
        await self.session.refresh(document)
        return document

    async def delete(self, document: Document) -> None:
        await self.session.execute(delete(Document).where(Document.id == document.id))
        await self.session.flush()
