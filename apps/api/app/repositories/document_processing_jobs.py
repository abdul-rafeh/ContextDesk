from collections.abc import Sequence
from datetime import UTC, datetime, timedelta
from uuid import UUID

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.models.document_processing_job import (
    DocumentProcessingJob,
    DocumentProcessingJobStatus,
)

ACTIVE_JOB_STATUSES = {
    DocumentProcessingJobStatus.PENDING,
    DocumentProcessingJobStatus.PROCESSING,
    DocumentProcessingJobStatus.RETRY_SCHEDULED,
}


class DocumentProcessingJobRepository:
    def __init__(self, session: AsyncSession) -> None:
        self.session = session

    async def create(self, job: DocumentProcessingJob) -> DocumentProcessingJob:
        self.session.add(job)
        await self.session.flush()
        await self.session.refresh(job)
        return job

    async def get_active_for_document(
        self,
        *,
        organization_id: UUID,
        document_id: UUID,
    ) -> DocumentProcessingJob | None:
        result = await self.session.execute(
            select(DocumentProcessingJob)
            .where(
                DocumentProcessingJob.organization_id == organization_id,
                DocumentProcessingJob.document_id == document_id,
                DocumentProcessingJob.status.in_(ACTIVE_JOB_STATUSES),
            )
            .order_by(DocumentProcessingJob.created_at.desc())
        )
        return result.scalars().first()

    async def get_latest_for_document(
        self,
        *,
        organization_id: UUID,
        document_id: UUID,
    ) -> DocumentProcessingJob | None:
        result = await self.session.execute(
            select(DocumentProcessingJob)
            .where(
                DocumentProcessingJob.organization_id == organization_id,
                DocumentProcessingJob.document_id == document_id,
            )
            .order_by(DocumentProcessingJob.created_at.desc())
        )
        return result.scalars().first()

    async def get_by_id_for_organization(
        self,
        *,
        organization_id: UUID,
        job_id: UUID,
    ) -> DocumentProcessingJob | None:
        result = await self.session.execute(
            select(DocumentProcessingJob).where(
                DocumentProcessingJob.organization_id == organization_id,
                DocumentProcessingJob.id == job_id,
            )
        )
        return result.scalar_one_or_none()

    async def list_by_document(
        self,
        *,
        organization_id: UUID,
        document_id: UUID,
        limit: int = 10,
    ) -> Sequence[DocumentProcessingJob]:
        result = await self.session.execute(
            select(DocumentProcessingJob)
            .where(
                DocumentProcessingJob.organization_id == organization_id,
                DocumentProcessingJob.document_id == document_id,
            )
            .order_by(DocumentProcessingJob.created_at.desc())
            .limit(limit)
        )
        return result.scalars().all()

    async def list_for_organization(
        self,
        *,
        organization_id: UUID,
        status: DocumentProcessingJobStatus | None,
        limit: int,
        offset: int,
    ) -> Sequence[DocumentProcessingJob]:
        statement = (
            select(DocumentProcessingJob)
            .where(DocumentProcessingJob.organization_id == organization_id)
            .order_by(DocumentProcessingJob.created_at.desc(), DocumentProcessingJob.id.desc())
            .limit(limit)
            .offset(offset)
        )
        if status is not None:
            statement = statement.where(DocumentProcessingJob.status == status)
        result = await self.session.execute(statement)
        return result.scalars().all()

    async def find_stale_running(
        self,
        *,
        stale_before: datetime,
        limit: int,
    ) -> Sequence[DocumentProcessingJob]:
        result = await self.session.execute(
            select(DocumentProcessingJob)
            .where(
                DocumentProcessingJob.status == DocumentProcessingJobStatus.PROCESSING,
                DocumentProcessingJob.locked_at <= stale_before,
            )
            .order_by(DocumentProcessingJob.locked_at.asc())
            .with_for_update(skip_locked=True)
            .limit(limit)
        )
        return result.scalars().all()

    async def claim_next(
        self,
        *,
        worker_id: str,
    ) -> DocumentProcessingJob | None:
        now = datetime.now(UTC)
        result = await self.session.execute(
            select(DocumentProcessingJob)
            .where(
                DocumentProcessingJob.status.in_(
                    {
                        DocumentProcessingJobStatus.PENDING,
                        DocumentProcessingJobStatus.RETRY_SCHEDULED,
                    }
                ),
                DocumentProcessingJob.available_at <= now,
            )
            .order_by(
                DocumentProcessingJob.available_at.asc(),
                DocumentProcessingJob.created_at.asc(),
            )
            .with_for_update(skip_locked=True)
            .limit(1)
        )
        job = result.scalar_one_or_none()
        if job is None:
            return None
        job.status = DocumentProcessingJobStatus.PROCESSING
        job.attempt_count += 1
        job.started_at = now
        job.completed_at = None
        job.locked_at = now
        job.locked_by = worker_id
        job.heartbeat_at = now
        await self.session.flush()
        await self.session.refresh(job)
        return job

    async def heartbeat(self, job: DocumentProcessingJob) -> DocumentProcessingJob:
        job.heartbeat_at = datetime.now(UTC)
        await self.session.flush()
        await self.session.refresh(job)
        return job

    async def mark_completed(self, job: DocumentProcessingJob) -> DocumentProcessingJob:
        job.status = DocumentProcessingJobStatus.COMPLETED
        job.completed_at = datetime.now(UTC)
        job.locked_at = None
        job.locked_by = None
        job.heartbeat_at = None
        job.last_error = None
        job.last_error_message = None
        await self.session.flush()
        await self.session.refresh(job)
        return job

    async def schedule_retry(
        self,
        job: DocumentProcessingJob,
        *,
        error_code: str,
        error_message: str,
        retry_base_seconds: int,
    ) -> DocumentProcessingJob:
        delay_seconds = retry_base_seconds * (2 ** max(job.attempt_count - 1, 0))
        job.status = DocumentProcessingJobStatus.RETRY_SCHEDULED
        job.available_at = datetime.now(UTC) + timedelta(seconds=delay_seconds)
        job.locked_at = None
        job.locked_by = None
        job.heartbeat_at = None
        job.last_error = error_code
        job.last_error_message = error_message[:500]
        await self.session.flush()
        await self.session.refresh(job)
        return job

    async def mark_failed(
        self,
        job: DocumentProcessingJob,
        *,
        error_code: str,
        error_message: str,
    ) -> DocumentProcessingJob:
        job.status = DocumentProcessingJobStatus.FAILED
        job.completed_at = datetime.now(UTC)
        job.locked_at = None
        job.locked_by = None
        job.heartbeat_at = None
        job.last_error = error_code
        job.last_error_message = error_message[:500]
        await self.session.flush()
        await self.session.refresh(job)
        return job

    async def mark_dead_lettered(
        self,
        job: DocumentProcessingJob,
        *,
        error_code: str,
        error_message: str,
    ) -> DocumentProcessingJob:
        job.status = DocumentProcessingJobStatus.DEAD_LETTERED
        job.completed_at = datetime.now(UTC)
        job.locked_at = None
        job.locked_by = None
        job.heartbeat_at = None
        job.last_error = error_code
        job.last_error_message = error_message[:500]
        await self.session.flush()
        await self.session.refresh(job)
        return job

    async def reactivate_for_retry(self, job: DocumentProcessingJob) -> DocumentProcessingJob:
        job.status = DocumentProcessingJobStatus.PENDING
        job.available_at = datetime.now(UTC)
        job.completed_at = None
        job.started_at = None
        job.locked_at = None
        job.locked_by = None
        job.heartbeat_at = None
        job.last_error = None
        job.last_error_message = None
        await self.session.flush()
        await self.session.refresh(job)
        return job
