from datetime import UTC, datetime
from types import SimpleNamespace
from uuid import UUID, uuid4

import pytest
from fastapi.testclient import TestClient

from app.api.dependencies import (
    get_document_processing_service,
    get_document_service,
    require_organization_admin,
    require_organization_member,
)
from app.core.authorization import OrganizationAccessContext
from app.core.exceptions import (
    AuthorizationError,
    DocumentUploadIncompleteError,
    InvalidDocumentStateError,
    StorageOperationError,
)
from app.main import create_app
from app.models.document import Document, DocumentStatus
from app.models.document_processing_job import (
    DocumentProcessingJob,
    DocumentProcessingJobStatus,
)
from app.models.organization_membership import OrganizationRole
from app.schemas.document import DocumentUploadInitialize
from app.services.document_storage import SignedDownload, SignedUpload, StorageObjectInfo
from app.services.documents import DocumentService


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

    async def create(self, document: Document) -> Document:
        document.created_at = datetime.now(UTC)
        document.updated_at = document.created_at
        self.documents[document.id] = document
        return document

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

    async def list_by_organization(
        self,
        *,
        organization_id: UUID,
        limit: int,
        offset: int,
        status: DocumentStatus | None = None,
    ) -> list[Document]:
        documents = [
            document
            for document in self.documents.values()
            if document.organization_id == organization_id
            and (status is None or document.status == status)
        ]
        return documents[offset : offset + limit]

    async def update_status(
        self,
        document: Document,
        *,
        status: DocumentStatus,
        failure_reason: str | None = None,
    ) -> Document:
        document.status = status
        document.failure_reason = failure_reason
        return document

    async def mark_uploaded(self, document: Document) -> Document:
        document.status = DocumentStatus.UPLOADED
        document.uploaded_at = datetime.now(UTC)
        document.failure_reason = None
        return document

    async def mark_queued_for_processing(self, document: Document) -> Document:
        document.status = DocumentStatus.QUEUED_FOR_PROCESSING
        document.failure_reason = None
        return document

    async def mark_upload_failed(self, document: Document, reason: str) -> Document:
        document.status = DocumentStatus.UPLOAD_FAILED
        document.failure_reason = reason
        return document

    async def delete(self, document: Document) -> None:
        self.documents.pop(document.id, None)


class FakeStorageService:
    def __init__(self) -> None:
        self.fail_signing = False
        self.info = StorageObjectInfo(size_bytes=1024, mime_type="application/pdf")
        self.deleted_paths: list[str] = []
        self.delete_fails = False

    async def create_signed_upload(self, path: str) -> SignedUpload:
        if self.fail_signing:
            raise StorageOperationError("signing failed")
        return SignedUpload(
            path=path, token="upload-token", signed_url="https://example.test/upload"
        )

    async def get_object_info(self, _path: str) -> StorageObjectInfo:
        if self.info.size_bytes is None:
            raise DocumentUploadIncompleteError()
        return self.info

    async def create_signed_download(self, path: str, expires_in: int) -> SignedDownload:
        return SignedDownload(signed_url=f"https://example.test/{path}", expires_in=expires_in)

    async def delete_object(self, path: str) -> None:
        if self.delete_fails:
            raise StorageOperationError("delete failed")
        self.deleted_paths.append(path)


class FakeProcessingJobRepository:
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

    async def create(self, job: DocumentProcessingJob) -> DocumentProcessingJob:
        now = datetime.now(UTC)
        if job.id is None:
            job.id = uuid4()
        job.created_at = now
        job.updated_at = now
        self.jobs[job.id] = job
        return job


def timestamped(**values: object) -> SimpleNamespace:
    now = datetime.now(UTC)
    return SimpleNamespace(
        id=values.pop("id", uuid4()),
        created_at=now,
        updated_at=now,
        **values,
    )


def fake_access_context(
    *,
    user_id: UUID | None = None,
    organization_id: UUID | None = None,
    role: OrganizationRole = OrganizationRole.MEMBER,
) -> OrganizationAccessContext:
    user = timestamped(id=user_id or uuid4(), email="user@example.com")
    organization = timestamped(id=organization_id or uuid4(), name="Acme", slug="acme")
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


def make_service(
    repository: FakeDocumentRepository | None = None,
    storage: FakeStorageService | None = None,
) -> tuple[DocumentService, FakeSession, FakeDocumentRepository, FakeStorageService]:
    session = FakeSession()
    repo = repository or FakeDocumentRepository()
    storage_service = storage or FakeStorageService()
    settings = SimpleNamespace(
        document_max_upload_bytes=20 * 1024 * 1024,
        document_download_url_ttl_seconds=120,
        document_processing_max_attempts=3,
        supabase_documents_bucket="contextdesk-documents",
        chunk_size_tokens=500,
        chunk_overlap_tokens=75,
        chunk_min_tokens=40,
        chunking_strategy="recursive_text",
        chunking_version="v1",
    )
    service = DocumentService(
        session,  # type: ignore[arg-type]
        repo,  # type: ignore[arg-type]
        storage_service,  # type: ignore[arg-type]
        settings,  # type: ignore[arg-type]
        FakeProcessingJobRepository(),  # type: ignore[arg-type]
    )
    return service, session, repo, storage_service


async def create_pending_document(
    service: DocumentService,
    access: OrganizationAccessContext,
    *,
    size_bytes: int = 1024,
) -> Document:
    document, _upload = await service.initialize_upload(
        access_context=access,
        payload=DocumentUploadInitialize(
            filename="policy.pdf",
            mime_type="application/pdf",
            size_bytes=size_bytes,
        ),
    )
    return document


@pytest.mark.asyncio
async def test_initialize_upload_creates_pending_tenant_scoped_document() -> None:
    service, session, _repo, _storage = make_service()
    access = fake_access_context()

    document, upload = await service.initialize_upload(
        access_context=access,
        payload=DocumentUploadInitialize(
            filename="policy.pdf",
            mime_type="application/pdf",
            size_bytes=1024,
        ),
    )

    assert document.organization_id == access.organization.id
    assert document.uploaded_by_user_id == access.user.id
    assert document.status == DocumentStatus.PENDING_UPLOAD
    assert document.storage_path.startswith(f"organizations/{access.organization.id}/documents/")
    assert upload.token == "upload-token"
    assert session.commits == 1


@pytest.mark.asyncio
async def test_initialize_upload_rolls_back_when_storage_signing_fails() -> None:
    storage = FakeStorageService()
    storage.fail_signing = True
    service, session, _repo, _storage = make_service(storage=storage)

    with pytest.raises(StorageOperationError):
        await service.initialize_upload(
            access_context=fake_access_context(),
            payload=DocumentUploadInitialize(
                filename="policy.pdf",
                mime_type="application/pdf",
                size_bytes=1024,
            ),
        )

    assert session.rollbacks == 1


@pytest.mark.asyncio
async def test_uploader_can_complete_upload() -> None:
    service, session, _repo, storage = make_service()
    access = fake_access_context()
    document = await create_pending_document(service, access)

    storage.info = StorageObjectInfo(size_bytes=document.size_bytes, mime_type=document.mime_type)
    completed = await service.complete_upload(access_context=access, document_id=document.id)

    assert completed.status == DocumentStatus.QUEUED_FOR_PROCESSING
    assert completed.uploaded_at is not None
    assert session.commits == 2


@pytest.mark.asyncio
async def test_member_cannot_complete_another_users_pending_upload() -> None:
    service, _session, _repo, _storage = make_service()
    uploader = fake_access_context()
    document = await create_pending_document(service, uploader)
    other_member = fake_access_context(organization_id=uploader.organization.id)

    with pytest.raises(AuthorizationError):
        await service.complete_upload(access_context=other_member, document_id=document.id)


@pytest.mark.asyncio
async def test_uploaded_documents_can_be_downloaded() -> None:
    service, _session, _repo, storage = make_service()
    access = fake_access_context()
    document = await create_pending_document(service, access)
    storage.info = StorageObjectInfo(size_bytes=document.size_bytes, mime_type=document.mime_type)
    await service.complete_upload(access_context=access, document_id=document.id)

    download = await service.create_download(access_context=access, document_id=document.id)

    assert download.expires_in == 120
    assert document.storage_path in download.signed_url


@pytest.mark.asyncio
async def test_pending_documents_cannot_be_downloaded() -> None:
    service, _session, _repo, _storage = make_service()
    access = fake_access_context()
    document = await create_pending_document(service, access)

    with pytest.raises(InvalidDocumentStateError):
        await service.create_download(access_context=access, document_id=document.id)


@pytest.mark.asyncio
async def test_delete_preserves_deleting_status_when_storage_delete_fails() -> None:
    service, _session, repo, storage = make_service()
    access = fake_access_context(role=OrganizationRole.ADMIN)
    document = await create_pending_document(service, access)
    storage.delete_fails = True

    with pytest.raises(StorageOperationError):
        await service.delete_document(access_context=access, document_id=document.id)

    assert repo.documents[document.id].status == DocumentStatus.DELETING


class FakeRouteDocumentService:
    def __init__(self, document: SimpleNamespace) -> None:
        self.document = document
        self.deleted_document_id: UUID | None = None

    async def initialize_upload(
        self,
        *,
        access_context: OrganizationAccessContext,
        payload: DocumentUploadInitialize,
    ) -> tuple[SimpleNamespace, SignedUpload]:
        self.document.organization_id = access_context.organization.id
        self.document.uploaded_by_user_id = access_context.user.id
        self.document.original_filename = payload.filename
        self.document.display_name = payload.filename
        self.document.mime_type = payload.mime_type
        self.document.file_extension = "pdf"
        self.document.size_bytes = payload.size_bytes
        return self.document, SignedUpload(
            path="organizations/test/documents/test/policy.pdf",
            token="upload-token",
            signed_url=None,
        )

    async def list_documents(
        self,
        *,
        organization_id: UUID,
        limit: int = 50,
        offset: int = 0,
        status: DocumentStatus | None = None,
    ) -> list[SimpleNamespace]:
        if organization_id and limit and offset == 0 and status is None:
            return [self.document]
        return []

    async def delete_document(
        self,
        *,
        access_context: OrganizationAccessContext,
        document_id: UUID,
    ) -> None:
        self.deleted_document_id = document_id


class FakeRouteProcessingService:
    def __init__(self, document: SimpleNamespace) -> None:
        self.document = document
        self.job = timestamped(
            organization_id=document.organization_id,
            document_id=document.id,
            status=DocumentProcessingJobStatus.PENDING,
            attempt_count=0,
            max_attempts=3,
            last_error=None,
            last_error_message=None,
            started_at=None,
            completed_at=None,
        )
        self.content = timestamped(
            organization_id=document.organization_id,
            document_id=document.id,
            normalized_text="Extracted content ready for chunking.",
            character_count=37,
            word_count=5,
            page_count=1,
            extraction_method="fake",
            content_hash="a" * 64,
            language=None,
            metadata_json={"warnings": []},
        )

    async def enqueue_document_for_access(
        self,
        *,
        access_context: OrganizationAccessContext,
        document_id: UUID,
    ) -> SimpleNamespace:
        self.document.organization_id = access_context.organization.id
        self.document.status = DocumentStatus.QUEUED_FOR_PROCESSING
        return self.job

    async def get_processing_status(
        self,
        *,
        organization_id: UUID,
        document_id: UUID,
    ) -> tuple[SimpleNamespace, SimpleNamespace, SimpleNamespace]:
        self.document.organization_id = organization_id
        return self.document, self.job, self.content

    async def get_content(
        self,
        *,
        organization_id: UUID,
        document_id: UUID,
    ) -> SimpleNamespace:
        self.content.organization_id = organization_id
        return self.content


def route_document() -> SimpleNamespace:
    now = datetime.now(UTC)
    return SimpleNamespace(
        id=uuid4(),
        organization_id=uuid4(),
        uploaded_by_user_id=uuid4(),
        original_filename="policy.pdf",
        display_name="policy.pdf",
        storage_bucket="contextdesk-documents",
        storage_path="organizations/test/documents/test/policy.pdf",
        mime_type="application/pdf",
        file_extension="pdf",
        size_bytes=1024,
        status=DocumentStatus.PENDING_UPLOAD,
        failure_reason=None,
        created_at=now,
        updated_at=now,
        uploaded_at=None,
    )


def test_document_routes_initialize_and_list_documents() -> None:
    app = create_app()
    access = fake_access_context(role=OrganizationRole.MEMBER)
    document = route_document()
    service = FakeRouteDocumentService(document)
    app.dependency_overrides[require_organization_member] = lambda: access
    app.dependency_overrides[get_document_service] = lambda: service
    client = TestClient(app)

    response = client.post(
        f"/api/v1/organizations/{access.organization.id}/documents/uploads",
        json={"filename": "policy.pdf", "mime_type": "application/pdf", "size_bytes": 1024},
    )

    assert response.status_code == 201
    assert response.json()["upload"]["bucket"] == "contextdesk-documents"
    assert "storage_path" not in response.json()["document"]

    list_response = client.get(f"/api/v1/organizations/{access.organization.id}/documents")
    assert list_response.status_code == 200
    assert len(list_response.json()) == 1


def test_document_delete_route_uses_admin_dependency() -> None:
    app = create_app()
    access = fake_access_context(role=OrganizationRole.ADMIN)
    document = route_document()
    service = FakeRouteDocumentService(document)
    app.dependency_overrides[require_organization_admin] = lambda: access
    app.dependency_overrides[get_document_service] = lambda: service
    client = TestClient(app)

    response = client.delete(
        f"/api/v1/organizations/{access.organization.id}/documents/{document.id}"
    )

    assert response.status_code == 204
    assert service.deleted_document_id == document.id


def test_processing_routes_trigger_and_return_content() -> None:
    app = create_app()
    access = fake_access_context(role=OrganizationRole.MEMBER)
    document = route_document()
    processing_service = FakeRouteProcessingService(document)
    app.dependency_overrides[require_organization_member] = lambda: access
    app.dependency_overrides[get_document_processing_service] = lambda: processing_service
    client = TestClient(app)

    process_response = client.post(
        f"/api/v1/organizations/{access.organization.id}/documents/{document.id}/process"
    )

    assert process_response.status_code == 200
    assert process_response.json()["document"]["status"] == "queued_for_processing"

    content_response = client.get(
        f"/api/v1/organizations/{access.organization.id}/documents/{document.id}/content"
    )
    assert content_response.status_code == 200
    assert content_response.json()["normalized_text"].startswith("Extracted content")
