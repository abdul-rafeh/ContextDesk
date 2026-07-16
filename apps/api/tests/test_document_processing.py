from datetime import UTC, datetime, timedelta
from pathlib import Path
from types import SimpleNamespace
from uuid import UUID, uuid4

import pytest

from app.core.authorization import OrganizationAccessContext
from app.core.exceptions import CorruptDocumentError, StorageDownloadError
from app.models.document import Document, DocumentStatus
from app.models.document_content import DocumentContent
from app.models.document_processing_job import (
    DocumentProcessingJob,
    DocumentProcessingJobStatus,
)
from app.models.organization_membership import OrganizationRole
from app.services.document_processing import DocumentProcessingService
from app.services.document_storage import DownloadedObject
from app.services.extraction import TextExtractionResult, TextNormalizationService


class FakeSession:
    def __init__(self) -> None:
        self.commits = 0
        self.rollbacks = 0

    async def commit(self) -> None:
        self.commits += 1

    async def rollback(self) -> None:
        self.rollbacks += 1


class FakeDocumentRepository:
    def __init__(self) -> None:
        self.documents: dict[UUID, Document] = {}

    async def get_by_id_for_organization(
        self,
        *,
        organization_id: UUID,
        document_id: UUID,
    ) -> Document | None:
        document = self.documents.get(document_id)
        if document is None or document.organization_id != organization_id:
            return None
        return document

    async def mark_queued_for_processing(self, document: Document) -> Document:
        document.status = DocumentStatus.QUEUED_FOR_PROCESSING
        document.failure_reason = None
        return document

    async def mark_processing(self, document: Document) -> Document:
        document.status = DocumentStatus.PROCESSING
        document.failure_reason = None
        return document

    async def mark_ready_for_chunking(self, document: Document) -> Document:
        document.status = DocumentStatus.READY_FOR_CHUNKING
        return document

    async def mark_processing_failed(self, document: Document, reason: str) -> Document:
        document.status = DocumentStatus.PROCESSING_FAILED
        document.failure_reason = reason
        return document


class FakeJobRepository:
    def __init__(self) -> None:
        self.jobs: dict[UUID, DocumentProcessingJob] = {}

    async def get_active_for_document(
        self,
        *,
        organization_id: UUID,
        document_id: UUID,
    ) -> DocumentProcessingJob | None:
        return next(
            (
                job
                for job in self.jobs.values()
                if job.organization_id == organization_id
                and job.document_id == document_id
                and job.status
                in {
                    DocumentProcessingJobStatus.PENDING,
                    DocumentProcessingJobStatus.PROCESSING,
                    DocumentProcessingJobStatus.RETRY_SCHEDULED,
                }
            ),
            None,
        )

    async def get_latest_for_document(
        self,
        *,
        organization_id: UUID,
        document_id: UUID,
    ) -> DocumentProcessingJob | None:
        jobs = [
            job
            for job in self.jobs.values()
            if job.organization_id == organization_id and job.document_id == document_id
        ]
        return jobs[-1] if jobs else None

    async def get_by_id_for_organization(
        self,
        *,
        organization_id: UUID,
        job_id: UUID,
    ) -> DocumentProcessingJob | None:
        job = self.jobs.get(job_id)
        if job is None or job.organization_id != organization_id:
            return None
        return job

    async def create(self, job: DocumentProcessingJob) -> DocumentProcessingJob:
        now = datetime.now(UTC)
        job.id = job.id or uuid4()
        job.created_at = now
        job.updated_at = now
        self.jobs[job.id] = job
        return job

    async def claim_next(self, *, worker_id: str) -> DocumentProcessingJob | None:
        job = next(
            (
                item
                for item in self.jobs.values()
                if item.status == DocumentProcessingJobStatus.PENDING
            ),
            None,
        )
        if job is None:
            return None
        job.status = DocumentProcessingJobStatus.PROCESSING
        job.attempt_count += 1
        job.locked_by = worker_id
        return job

    async def mark_completed(self, job: DocumentProcessingJob) -> DocumentProcessingJob:
        job.status = DocumentProcessingJobStatus.COMPLETED
        job.completed_at = datetime.now(UTC)
        job.locked_by = None
        return job

    async def schedule_retry(
        self,
        job: DocumentProcessingJob,
        *,
        error_code: str,
        error_message: str,
        retry_base_seconds: int,
    ) -> DocumentProcessingJob:
        job.status = DocumentProcessingJobStatus.RETRY_SCHEDULED
        job.last_error = error_code
        job.last_error_message = error_message
        return job

    async def mark_failed(
        self,
        job: DocumentProcessingJob,
        *,
        error_code: str,
        error_message: str,
    ) -> DocumentProcessingJob:
        job.status = DocumentProcessingJobStatus.FAILED
        job.last_error = error_code
        job.last_error_message = error_message
        return job

    async def mark_dead_lettered(
        self,
        job: DocumentProcessingJob,
        *,
        error_code: str,
        error_message: str,
    ) -> DocumentProcessingJob:
        job.status = DocumentProcessingJobStatus.DEAD_LETTERED
        job.last_error = error_code
        job.last_error_message = error_message
        return job

    async def reactivate_for_retry(self, job: DocumentProcessingJob) -> DocumentProcessingJob:
        job.status = DocumentProcessingJobStatus.PENDING
        job.last_error = None
        job.last_error_message = None
        return job

    async def find_stale_running(
        self,
        *,
        stale_before: datetime,
        limit: int,
    ) -> list[DocumentProcessingJob]:
        _ = limit
        return [
            job
            for job in self.jobs.values()
            if job.status == DocumentProcessingJobStatus.PROCESSING
            and job.locked_at is not None
            and job.locked_at <= stale_before
        ]


class FakeContentRepository:
    def __init__(self) -> None:
        self.contents: dict[UUID, DocumentContent] = {}

    async def get_by_document_for_organization(
        self,
        *,
        organization_id: UUID,
        document_id: UUID,
    ) -> DocumentContent | None:
        content = self.contents.get(document_id)
        if content is None or content.organization_id != organization_id:
            return None
        return content

    async def upsert_for_document(self, *, content: DocumentContent) -> DocumentContent:
        self.contents[content.document_id] = content
        return content


class FakeStorageService:
    def __init__(self, tmp_path: Path) -> None:
        self.tmp_path = tmp_path
        self.fail_download = False
        self.downloaded_path: Path | None = None

    async def download_object_to_temp(
        self,
        _path: str,
        *,
        max_size_bytes: int,
        temp_directory: str | None = None,
    ) -> DownloadedObject:
        if self.fail_download:
            raise StorageDownloadError()
        path = self.tmp_path / f"{uuid4()}.txt"
        path.write_text("Temporary extracted text source", encoding="utf-8")
        self.downloaded_path = path
        return DownloadedObject(path=path, size_bytes=path.stat().st_size)


class FakeExtractionService:
    def __init__(self) -> None:
        self.error: Exception | None = None

    def extract(self, *, path: Path, file_extension: str) -> TextExtractionResult:
        if self.error:
            raise self.error
        return TextExtractionResult(
            text="Extracted text for future chunking with enough words.",
            extraction_method="fake",
            page_count=2 if file_extension == "pdf" else None,
            metadata={"fake": True},
        )


class FakeChunkingService:
    def __init__(self) -> None:
        self.document_ids: list[UUID] = []

    async def chunk_document(
        self,
        *,
        organization_id: UUID,
        document_id: UUID,
        rebuild: bool = False,
    ) -> object:
        _ = organization_id, rebuild
        self.document_ids.append(document_id)
        return object()


def timestamped(**values: object) -> SimpleNamespace:
    now = datetime.now(UTC)
    return SimpleNamespace(id=values.pop("id", uuid4()), created_at=now, updated_at=now, **values)


def make_document(*, organization_id: UUID | None = None) -> Document:
    now = datetime.now(UTC)
    return Document(
        id=uuid4(),
        organization_id=organization_id or uuid4(),
        uploaded_by_user_id=uuid4(),
        original_filename="policy.pdf",
        display_name="policy.pdf",
        storage_bucket="contextdesk-documents",
        storage_path="organizations/test/documents/test/policy.pdf",
        mime_type="application/pdf",
        file_extension="pdf",
        size_bytes=1024,
        status=DocumentStatus.UPLOADED,
        created_at=now,
        updated_at=now,
        uploaded_at=now,
    )


def fake_access_context(document: Document, role: OrganizationRole = OrganizationRole.MEMBER):
    user = timestamped(id=document.uploaded_by_user_id, email="u@example.com")
    organization = timestamped(id=document.organization_id, name="Acme", slug="acme")
    membership = timestamped(
        organization_id=organization.id,
        user_id=user.id,
        role=role,
        organization=organization,
        user=user,
    )
    return OrganizationAccessContext(
        user=user,  # type: ignore[arg-type]
        organization=organization,  # type: ignore[arg-type]
        membership=membership,  # type: ignore[arg-type]
        role=role,
    )


def make_service(tmp_path: Path):
    session = FakeSession()
    document_repo = FakeDocumentRepository()
    job_repo = FakeJobRepository()
    content_repo = FakeContentRepository()
    storage = FakeStorageService(tmp_path)
    extraction = FakeExtractionService()
    chunking = FakeChunkingService()
    settings = SimpleNamespace(
        document_max_upload_bytes=20 * 1024 * 1024,
        document_temp_directory="",
        document_min_extracted_characters=20,
        document_max_extracted_characters=5_000_000,
        document_processing_max_attempts=3,
        document_processing_retry_base_seconds=30,
        job_retry_base_seconds=5,
        job_stale_after_seconds=600,
    )
    service = DocumentProcessingService(
        session,  # type: ignore[arg-type]
        document_repo,  # type: ignore[arg-type]
        job_repo,  # type: ignore[arg-type]
        content_repo,  # type: ignore[arg-type]
        storage,  # type: ignore[arg-type]
        extraction,  # type: ignore[arg-type]
        TextNormalizationService(),
        settings,  # type: ignore[arg-type]
        chunking,  # type: ignore[arg-type]
    )
    return service, session, document_repo, job_repo, content_repo, storage, extraction, chunking


@pytest.mark.asyncio
async def test_uploaded_document_is_queued_idempotently(tmp_path: Path) -> None:
    service, session, document_repo, job_repo, _content_repo, _storage, _extraction, _chunking = (
        make_service(tmp_path)
    )
    document = make_document()
    document_repo.documents[document.id] = document

    first_job = await service.enqueue_document_for_access(
        access_context=fake_access_context(document),
        document_id=document.id,
    )
    second_job = await service.enqueue_document_for_access(
        access_context=fake_access_context(document),
        document_id=document.id,
    )

    assert first_job.id == second_job.id
    assert document.status == DocumentStatus.QUEUED_FOR_PROCESSING
    assert len(job_repo.jobs) == 1
    assert session.commits == 2


@pytest.mark.asyncio
async def test_processing_success_persists_content_and_cleans_temp_file(tmp_path: Path) -> None:
    service, _session, document_repo, job_repo, content_repo, storage, _extraction, chunking = (
        make_service(tmp_path)
    )
    document = make_document()
    document_repo.documents[document.id] = document
    await service.enqueue_document_for_access(
        access_context=fake_access_context(document),
        document_id=document.id,
    )

    processed = await service.process_next_job(worker_id="test-worker")

    assert processed is True
    assert document.status == DocumentStatus.READY_FOR_CHUNKING
    assert chunking.document_ids == [document.id]
    assert next(iter(job_repo.jobs.values())).status == DocumentProcessingJobStatus.COMPLETED
    assert content_repo.contents[document.id].content_hash
    assert content_repo.contents[document.id].page_count == 2
    assert storage.downloaded_path is not None
    assert not storage.downloaded_path.exists()


@pytest.mark.asyncio
async def test_permanent_extraction_failure_marks_processing_failed(tmp_path: Path) -> None:
    service, _session, document_repo, job_repo, _content_repo, _storage, extraction, _chunking = (
        make_service(tmp_path)
    )
    document = make_document()
    document_repo.documents[document.id] = document
    extraction.error = CorruptDocumentError("Invalid PDF signature")
    await service.enqueue_document_for_access(
        access_context=fake_access_context(document),
        document_id=document.id,
    )

    await service.process_next_job(worker_id="test-worker")

    job = next(iter(job_repo.jobs.values()))
    assert document.status == DocumentStatus.PROCESSING_FAILED
    assert job.status == DocumentProcessingJobStatus.FAILED
    assert job.last_error == "corrupt_document"


@pytest.mark.asyncio
async def test_transient_storage_failure_schedules_retry(tmp_path: Path) -> None:
    service, _session, document_repo, job_repo, _content_repo, storage, _extraction, _chunking = (
        make_service(tmp_path)
    )
    document = make_document()
    document_repo.documents[document.id] = document
    storage.fail_download = True
    await service.enqueue_document_for_access(
        access_context=fake_access_context(document),
        document_id=document.id,
    )

    await service.process_next_job(worker_id="test-worker")

    job = next(iter(job_repo.jobs.values()))
    assert document.status == DocumentStatus.QUEUED_FOR_PROCESSING
    assert job.status == DocumentProcessingJobStatus.RETRY_SCHEDULED
    assert job.last_error == "storage_download_failed"


@pytest.mark.asyncio
async def test_stale_running_job_is_recovered(tmp_path: Path) -> None:
    service, session, document_repo, job_repo, _content_repo, _storage, _extraction, _chunking = (
        make_service(tmp_path)
    )
    document = make_document()
    document_repo.documents[document.id] = document
    job = DocumentProcessingJob(
        id=uuid4(),
        organization_id=document.organization_id,
        document_id=document.id,
        status=DocumentProcessingJobStatus.PROCESSING,
        attempt_count=1,
        max_attempts=3,
        available_at=datetime.now(UTC),
        locked_at=datetime.now(UTC) - timedelta(seconds=900),
        locked_by="stale-worker",
    )
    job_repo.jobs[job.id] = job

    recovered = await service.recover_stale_jobs()

    assert recovered == 1
    assert session.commits == 1
    assert job.status == DocumentProcessingJobStatus.RETRY_SCHEDULED
    assert job.last_error == "worker_heartbeat_stale"


@pytest.mark.asyncio
async def test_admin_can_reactivate_failed_job(tmp_path: Path) -> None:
    service, _session, document_repo, job_repo, _content_repo, _storage, _extraction, _chunking = (
        make_service(tmp_path)
    )
    document = make_document()
    document.status = DocumentStatus.PROCESSING_FAILED
    document_repo.documents[document.id] = document
    job = DocumentProcessingJob(
        id=uuid4(),
        organization_id=document.organization_id,
        document_id=document.id,
        status=DocumentProcessingJobStatus.DEAD_LETTERED,
        attempt_count=3,
        max_attempts=3,
        available_at=datetime.now(UTC),
        last_error="storage_download_failed",
    )
    job_repo.jobs[job.id] = job

    retried = await service.retry_job_for_access(
        access_context=fake_access_context(document, OrganizationRole.ADMIN),
        job_id=job.id,
    )

    assert retried.id == job.id
    assert retried.status == DocumentProcessingJobStatus.PENDING
    assert document.status == DocumentStatus.QUEUED_FOR_PROCESSING


@pytest.mark.asyncio
async def test_cross_tenant_job_is_failed_without_content(tmp_path: Path) -> None:
    service, _session, document_repo, job_repo, content_repo, _storage, _extraction, _chunking = (
        make_service(tmp_path)
    )
    document = make_document()
    document_repo.documents[document.id] = document
    job = DocumentProcessingJob(
        id=uuid4(),
        organization_id=uuid4(),
        document_id=document.id,
        status=DocumentProcessingJobStatus.PROCESSING,
        attempt_count=1,
        max_attempts=3,
        available_at=datetime.now(UTC),
    )
    await job_repo.create(job)

    await service.process_claimed_job(job_id=job.id, organization_id=job.organization_id)

    assert job.status == DocumentProcessingJobStatus.FAILED
    assert job.last_error == "tenant_mismatch"
    assert content_repo.contents == {}
