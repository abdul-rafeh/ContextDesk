from __future__ import annotations

import hashlib
from datetime import UTC, datetime, timedelta
from pathlib import Path
from uuid import UUID, uuid4

from sqlalchemy.ext.asyncio import AsyncSession

from app.core.authorization import OrganizationAccessContext
from app.core.config import Settings, get_settings
from app.core.exceptions import (
    AuthorizationError,
    DocumentContentTooLargeError,
    DocumentContentUnavailableError,
    DocumentExtractionError,
    EmptyDocumentContentError,
    InvalidDocumentStateError,
    ProcessingConflictError,
    ResourceNotFoundError,
    StorageDownloadError,
)
from app.core.request_context import current_request_id
from app.models.document import Document, DocumentStatus
from app.models.document_content import DocumentContent
from app.models.document_processing_job import (
    DocumentProcessingJob,
    DocumentProcessingJobStatus,
)
from app.models.organization_membership import OrganizationRole
from app.repositories.document_contents import DocumentContentRepository
from app.repositories.document_processing_jobs import DocumentProcessingJobRepository
from app.repositories.documents import DocumentRepository
from app.services.document_chunking import DocumentChunkingService
from app.services.document_storage import DocumentStorageService
from app.services.extraction import TextExtractionService, TextNormalizationService


class DocumentProcessingService:
    def __init__(
        self,
        session: AsyncSession,
        document_repository: DocumentRepository | None = None,
        job_repository: DocumentProcessingJobRepository | None = None,
        content_repository: DocumentContentRepository | None = None,
        storage_service: DocumentStorageService | None = None,
        extraction_service: TextExtractionService | None = None,
        normalization_service: TextNormalizationService | None = None,
        settings: Settings | None = None,
        chunking_service: DocumentChunkingService | None = None,
    ) -> None:
        self.session = session
        self.document_repository = document_repository or DocumentRepository(session)
        self.job_repository = job_repository or DocumentProcessingJobRepository(session)
        self.content_repository = content_repository or DocumentContentRepository(session)
        self.storage_service = storage_service or DocumentStorageService()
        self.extraction_service = extraction_service or TextExtractionService()
        self.normalization_service = normalization_service or TextNormalizationService()
        self.settings = settings or get_settings()
        self.chunking_service = chunking_service or DocumentChunkingService(
            session,
            document_repository=self.document_repository,
            content_repository=self.content_repository,
            settings=self.settings,
        )

    async def enqueue_after_upload(self, document: Document) -> DocumentProcessingJob:
        return await self._enqueue_document(document=document)

    async def enqueue_document_for_access(
        self,
        *,
        access_context: OrganizationAccessContext,
        document_id: UUID,
    ) -> DocumentProcessingJob:
        document = await self._get_document_for_access(access_context, document_id)
        self._assert_can_trigger_processing(access_context, document)
        if document.status not in {
            DocumentStatus.UPLOADED,
            DocumentStatus.PROCESSING_FAILED,
            DocumentStatus.QUEUED_FOR_PROCESSING,
            DocumentStatus.PROCESSING,
        }:
            raise InvalidDocumentStateError("Document is not eligible for processing")

        try:
            job = await self._enqueue_document(document=document)
            await self.session.commit()
        except Exception:
            await self.session.rollback()
            raise
        return job

    async def get_processing_status(
        self,
        *,
        organization_id: UUID,
        document_id: UUID,
    ) -> tuple[Document, DocumentProcessingJob | None, DocumentContent | None]:
        document = await self.document_repository.get_by_id_for_organization(
            organization_id=organization_id,
            document_id=document_id,
        )
        if document is None:
            raise ResourceNotFoundError("Document", str(document_id))
        job = await self.job_repository.get_latest_for_document(
            organization_id=organization_id,
            document_id=document_id,
        )
        content = await self.content_repository.get_by_document_for_organization(
            organization_id=organization_id,
            document_id=document_id,
        )
        return document, job, content

    async def list_jobs(
        self,
        *,
        organization_id: UUID,
        status: DocumentProcessingJobStatus | None,
        limit: int,
        offset: int,
    ) -> list[DocumentProcessingJob]:
        return list(
            await self.job_repository.list_for_organization(
                organization_id=organization_id,
                status=status,
                limit=limit,
                offset=offset,
            )
        )

    async def get_job(
        self,
        *,
        organization_id: UUID,
        job_id: UUID,
    ) -> DocumentProcessingJob:
        job = await self.job_repository.get_by_id_for_organization(
            organization_id=organization_id,
            job_id=job_id,
        )
        if job is None:
            raise ResourceNotFoundError("Document processing job", str(job_id))
        return job

    async def retry_job_for_access(
        self,
        *,
        access_context: OrganizationAccessContext,
        job_id: UUID,
    ) -> DocumentProcessingJob:
        if access_context.role not in {OrganizationRole.ADMIN, OrganizationRole.OWNER}:
            raise AuthorizationError("Only organization admins can retry jobs")
        job = await self.get_job(
            organization_id=access_context.organization.id,
            job_id=job_id,
        )
        if job.status not in {
            DocumentProcessingJobStatus.FAILED,
            DocumentProcessingJobStatus.DEAD_LETTERED,
        }:
            raise ProcessingConflictError("Only failed or dead-lettered jobs can be retried")
        document = await self.document_repository.get_by_id_for_organization(
            organization_id=access_context.organization.id,
            document_id=job.document_id,
        )
        if document is None:
            raise ResourceNotFoundError("Document", str(job.document_id))
        try:
            job = await self.job_repository.reactivate_for_retry(job)
            await self.document_repository.mark_queued_for_processing(document)
            await self.session.commit()
        except Exception:
            await self.session.rollback()
            raise
        return job

    async def recover_stale_jobs(self, *, limit: int = 50) -> int:
        stale_before = datetime.now(UTC) - self._stale_job_delta()
        jobs = await self.job_repository.find_stale_running(
            stale_before=stale_before,
            limit=limit,
        )
        recovered = 0
        try:
            for job in jobs:
                if job.attempt_count >= job.max_attempts:
                    await self.job_repository.mark_dead_lettered(
                        job,
                        error_code="worker_heartbeat_stale",
                        error_message="Worker heartbeat became stale",
                    )
                else:
                    await self.job_repository.schedule_retry(
                        job,
                        error_code="worker_heartbeat_stale",
                        error_message="Worker heartbeat became stale",
                        retry_base_seconds=self.settings.job_retry_base_seconds,
                    )
                recovered += 1
            await self.session.commit()
        except Exception:
            await self.session.rollback()
            raise
        return recovered

    async def get_content(
        self,
        *,
        organization_id: UUID,
        document_id: UUID,
    ) -> DocumentContent:
        document, _job, content = await self.get_processing_status(
            organization_id=organization_id,
            document_id=document_id,
        )
        if (
            document.status
            not in {
                DocumentStatus.READY_FOR_CHUNKING,
                DocumentStatus.CHUNKING,
                DocumentStatus.READY_FOR_EMBEDDING,
                DocumentStatus.CHUNKING_FAILED,
            }
            or content is None
        ):
            raise DocumentContentUnavailableError()
        return content

    async def claim_next_job(self, *, worker_id: str) -> DocumentProcessingJob | None:
        try:
            job = await self.job_repository.claim_next(worker_id=worker_id)
            await self.session.commit()
        except Exception:
            await self.session.rollback()
            raise
        return job

    async def process_next_job(self, *, worker_id: str) -> bool:
        job = await self.claim_next_job(worker_id=worker_id)
        if job is None:
            return False
        await self.process_claimed_job(job_id=job.id, organization_id=job.organization_id)
        return True

    async def process_claimed_job(self, *, job_id: UUID, organization_id: UUID) -> None:
        job = await self.job_repository.get_by_id_for_organization(
            organization_id=organization_id,
            job_id=job_id,
        )
        if job is None:
            raise ResourceNotFoundError("Document processing job", str(job_id))
        document = await self.document_repository.get_by_id_for_organization(
            organization_id=job.organization_id,
            document_id=job.document_id,
        )
        if document is None or document.organization_id != job.organization_id:
            await self._mark_failure(
                job=job,
                document=None,
                error_code="tenant_mismatch",
                error_message="Processing job does not match a tenant-scoped document",
                transient=False,
            )
            return

        try:
            await self._mark_job_processing(job=job, document=document)
            downloaded = await self.storage_service.download_object_to_temp(
                document.storage_path,
                max_size_bytes=self.settings.document_max_upload_bytes,
                temp_directory=self.settings.document_temp_directory or None,
            )
            try:
                content = self._extract_content(document=document, path=downloaded.path)
            finally:
                downloaded.path.unlink(missing_ok=True)
            await self._mark_success(job=job, document=document, content=content)
        except Exception as exc:
            error_code, error_message, transient = self._normalize_processing_error(exc)
            await self._mark_failure(
                job=job,
                document=document,
                error_code=error_code,
                error_message=error_message,
                transient=transient,
            )

    async def _enqueue_document(self, *, document: Document) -> DocumentProcessingJob:
        active_job = await self.job_repository.get_active_for_document(
            organization_id=document.organization_id,
            document_id=document.id,
        )
        if active_job is not None:
            if document.status == DocumentStatus.UPLOADED:
                await self.document_repository.mark_queued_for_processing(document)
            return active_job

        now = datetime.now(UTC)
        job = DocumentProcessingJob(
            organization_id=document.organization_id,
            document_id=document.id,
            status=DocumentProcessingJobStatus.PENDING,
            attempt_count=0,
            max_attempts=self.settings.document_processing_max_attempts,
            available_at=now,
            queue_name=getattr(self.settings, "queue_name", "contextdesk"),
            deduplication_key=f"document_pipeline:{document.organization_id}:{document.id}",
            request_id=current_request_id(),
        )
        job = await self.job_repository.create(job)
        await self.document_repository.mark_queued_for_processing(document)
        return job

    async def _mark_job_processing(
        self,
        *,
        job: DocumentProcessingJob,
        document: Document,
    ) -> None:
        if job.status != DocumentProcessingJobStatus.PROCESSING:
            raise ProcessingConflictError("Processing job was not claimed")
        if document.status not in {
            DocumentStatus.QUEUED_FOR_PROCESSING,
            DocumentStatus.PROCESSING,
        }:
            raise InvalidDocumentStateError("Document is not queued for processing")
        try:
            await self.document_repository.mark_processing(document)
            await self.session.commit()
        except Exception:
            await self.session.rollback()
            raise

    def _extract_content(self, *, document: Document, path: Path) -> DocumentContent:
        result = self.extraction_service.extract(
            path=path,
            file_extension=document.file_extension,
        )
        normalized_text = self.normalization_service.normalize(result.text)
        character_count = len(normalized_text)
        if character_count < self.settings.document_min_extracted_characters:
            raise EmptyDocumentContentError("Extracted text is below the configured minimum")
        if character_count > self.settings.document_max_extracted_characters:
            raise DocumentContentTooLargeError()
        word_count = self.normalization_service.word_count(normalized_text)
        content_hash = hashlib.sha256(normalized_text.encode("utf-8")).hexdigest()
        metadata = {
            **result.metadata,
            "warnings": result.warnings,
            "source_size_bytes": document.size_bytes,
            "processed_at": datetime.now(UTC).isoformat(),
        }
        return DocumentContent(
            id=uuid4(),
            organization_id=document.organization_id,
            document_id=document.id,
            raw_text=None,
            normalized_text=normalized_text,
            character_count=character_count,
            word_count=word_count,
            page_count=result.page_count,
            extraction_method=result.extraction_method,
            content_hash=content_hash,
            language=None,
            metadata_json=metadata,
        )

    async def _mark_success(
        self,
        *,
        job: DocumentProcessingJob,
        document: Document,
        content: DocumentContent,
    ) -> None:
        current_document = await self.document_repository.get_by_id_for_organization(
            organization_id=document.organization_id,
            document_id=document.id,
        )
        if current_document is None or current_document.status != DocumentStatus.PROCESSING:
            raise ProcessingConflictError("Document processing state changed")

        try:
            await self.content_repository.upsert_for_document(content=content)
            await self.job_repository.mark_completed(job)
            await self.document_repository.mark_ready_for_chunking(current_document)
            await self.session.commit()
        except Exception:
            await self.session.rollback()
            raise
        await self.chunking_service.chunk_document(
            organization_id=current_document.organization_id,
            document_id=current_document.id,
        )

    async def _mark_failure(
        self,
        *,
        job: DocumentProcessingJob,
        document: Document | None,
        error_code: str,
        error_message: str,
        transient: bool,
    ) -> None:
        try:
            should_retry = transient and job.attempt_count < job.max_attempts
            if should_retry:
                await self.job_repository.schedule_retry(
                    job,
                    error_code=error_code,
                    error_message=error_message,
                    retry_base_seconds=self.settings.document_processing_retry_base_seconds,
                )
                if document is not None:
                    await self.document_repository.mark_queued_for_processing(document)
            else:
                if job.attempt_count >= job.max_attempts:
                    await self.job_repository.mark_dead_lettered(
                        job,
                        error_code=error_code,
                        error_message=error_message,
                    )
                else:
                    await self.job_repository.mark_failed(
                        job,
                        error_code=error_code,
                        error_message=error_message,
                    )
                if document is not None:
                    await self.document_repository.mark_processing_failed(document, error_message)
            await self.session.commit()
        except Exception:
            await self.session.rollback()
            raise

    def _normalize_processing_error(self, exc: Exception) -> tuple[str, str, bool]:
        if isinstance(exc, StorageDownloadError):
            return exc.error_code, exc.message, True
        if isinstance(exc, DocumentExtractionError):
            return exc.error_code, exc.message, exc.is_transient
        if isinstance(exc, ProcessingConflictError | InvalidDocumentStateError):
            return "processing_conflict", exc.message, False
        return "processing_failed", "Document processing failed", False

    def _stale_job_delta(self) -> timedelta:
        return timedelta(seconds=self.settings.job_stale_after_seconds)

    async def _get_document_for_access(
        self,
        access_context: OrganizationAccessContext,
        document_id: UUID,
    ) -> Document:
        document = await self.document_repository.get_by_id_for_organization(
            organization_id=access_context.organization.id,
            document_id=document_id,
        )
        if document is None:
            raise ResourceNotFoundError("Document", str(document_id))
        return document

    def _assert_can_trigger_processing(
        self,
        access_context: OrganizationAccessContext,
        document: Document,
    ) -> None:
        if document.uploaded_by_user_id == access_context.user.id:
            return
        if access_context.role in {OrganizationRole.ADMIN, OrganizationRole.OWNER}:
            return
        raise AuthorizationError(
            "Only the uploader or an organization admin can process this document"
        )
