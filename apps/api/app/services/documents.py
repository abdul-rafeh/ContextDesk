from __future__ import annotations

from uuid import UUID, uuid4

from sqlalchemy.ext.asyncio import AsyncSession

from app.core.authorization import OrganizationAccessContext, assert_role_at_least
from app.core.config import Settings, get_settings
from app.core.exceptions import (
    AuthorizationError,
    DocumentTooLargeError,
    DocumentUploadIncompleteError,
    InvalidDocumentStateError,
    ResourceNotFoundError,
    StorageObjectNotFoundError,
    StorageOperationError,
)
from app.models.document import Document, DocumentStatus
from app.models.organization_membership import OrganizationRole
from app.repositories.document_processing_jobs import DocumentProcessingJobRepository
from app.repositories.documents import DocumentRepository
from app.schemas.document import DocumentUploadInitialize
from app.services.document_processing import DocumentProcessingService
from app.services.document_storage import DocumentStorageService, SignedDownload, SignedUpload
from app.utils.documents import validate_document_metadata


class DocumentService:
    def __init__(
        self,
        session: AsyncSession,
        repository: DocumentRepository | None = None,
        storage_service: DocumentStorageService | None = None,
        settings: Settings | None = None,
        processing_job_repository: DocumentProcessingJobRepository | None = None,
    ) -> None:
        self.session = session
        self.repository = repository or DocumentRepository(session)
        self.storage_service = storage_service or DocumentStorageService()
        self.processing_service = DocumentProcessingService(
            session,
            document_repository=self.repository,
            job_repository=processing_job_repository,
            storage_service=self.storage_service,
            settings=settings,
        )
        self.settings = settings or get_settings()

    async def initialize_upload(
        self,
        *,
        access_context: OrganizationAccessContext,
        payload: DocumentUploadInitialize,
    ) -> tuple[Document, SignedUpload]:
        safe_filename, extension, mime_type = validate_document_metadata(
            filename=payload.filename,
            mime_type=payload.mime_type,
            size_bytes=payload.size_bytes,
            max_size_bytes=self.settings.document_max_upload_bytes,
        )
        document_id = uuid4()
        storage_path = (
            f"organizations/{access_context.organization.id}/documents/"
            f"{document_id}/{safe_filename}"
        )
        document = Document(
            id=document_id,
            organization_id=access_context.organization.id,
            uploaded_by_user_id=access_context.user.id,
            original_filename=payload.filename,
            display_name=safe_filename,
            storage_bucket=self.settings.supabase_documents_bucket,
            storage_path=storage_path,
            mime_type=mime_type,
            file_extension=extension,
            size_bytes=payload.size_bytes,
            status=DocumentStatus.PENDING_UPLOAD,
        )

        try:
            document = await self.repository.create(document)
            upload = await self.storage_service.create_signed_upload(storage_path)
            await self.session.commit()
        except Exception:
            await self.session.rollback()
            raise

        return document, upload

    async def complete_upload(
        self,
        *,
        access_context: OrganizationAccessContext,
        document_id: UUID,
    ) -> Document:
        document = await self._get_document_for_access(access_context, document_id)
        if document.status in {
            DocumentStatus.QUEUED_FOR_PROCESSING,
            DocumentStatus.PROCESSING,
            DocumentStatus.READY_FOR_CHUNKING,
            DocumentStatus.CHUNKING,
            DocumentStatus.READY_FOR_EMBEDDING,
        }:
            return document
        if document.status == DocumentStatus.UPLOADED:
            try:
                await self.processing_service.enqueue_after_upload(document)
                await self.session.commit()
            except Exception:
                await self.session.rollback()
                raise
            return document
        if document.status != DocumentStatus.PENDING_UPLOAD:
            raise InvalidDocumentStateError("Document is not awaiting upload completion")
        self._assert_can_complete_upload(access_context, document)

        try:
            info = await self.storage_service.get_object_info(document.storage_path)
        except StorageObjectNotFoundError as exc:
            raise DocumentUploadIncompleteError("Uploaded object was not found") from exc

        if info.size_bytes is not None:
            if info.size_bytes <= 0:
                await self._fail_upload_and_cleanup(document, "Uploaded object is empty")
                raise DocumentUploadIncompleteError("Uploaded object is empty")
            if info.size_bytes > self.settings.document_max_upload_bytes:
                await self._fail_upload_and_cleanup(document, "Uploaded object exceeds size limit")
                raise DocumentTooLargeError("Uploaded object exceeds size limit")
            if info.size_bytes != document.size_bytes:
                await self._fail_upload_and_cleanup(document, "Uploaded object size mismatch")
                raise DocumentUploadIncompleteError("Uploaded object size mismatch")

        try:
            document = await self.repository.mark_uploaded(document)
            await self.processing_service.enqueue_after_upload(document)
            await self.session.commit()
        except Exception:
            await self.session.rollback()
            raise
        return document

    async def list_documents(
        self,
        *,
        organization_id: UUID,
        limit: int = 50,
        offset: int = 0,
        status: DocumentStatus | None = None,
    ) -> list[Document]:
        documents = await self.repository.list_by_organization(
            organization_id=organization_id,
            limit=limit,
            offset=offset,
            status=status,
        )
        return list(documents)

    async def get_document(
        self,
        *,
        organization_id: UUID,
        document_id: UUID,
    ) -> Document:
        document = await self.repository.get_by_id_for_organization(
            organization_id=organization_id,
            document_id=document_id,
        )
        if document is None:
            raise ResourceNotFoundError("Document", str(document_id))
        return document

    async def create_download(
        self,
        *,
        access_context: OrganizationAccessContext,
        document_id: UUID,
    ) -> SignedDownload:
        document = await self._get_document_for_access(access_context, document_id)
        if document.status in {
            DocumentStatus.PENDING_UPLOAD,
            DocumentStatus.UPLOAD_FAILED,
            DocumentStatus.DELETING,
        }:
            raise InvalidDocumentStateError("Document is not available for download")
        return await self.storage_service.create_signed_download(
            document.storage_path,
            self.settings.document_download_url_ttl_seconds,
        )

    async def delete_document(
        self,
        *,
        access_context: OrganizationAccessContext,
        document_id: UUID,
    ) -> None:
        assert_role_at_least(access_context.role, OrganizationRole.ADMIN)
        document = await self._get_document_for_access(access_context, document_id)

        try:
            await self.repository.update_status(document, status=DocumentStatus.DELETING)
            await self.session.commit()
        except Exception:
            await self.session.rollback()
            raise

        try:
            await self.storage_service.delete_object(document.storage_path)
        except StorageObjectNotFoundError:
            pass
        except StorageOperationError:
            raise

        try:
            await self.repository.delete(document)
            await self.session.commit()
        except Exception:
            await self.session.rollback()
            raise

    async def _get_document_for_access(
        self,
        access_context: OrganizationAccessContext,
        document_id: UUID,
    ) -> Document:
        return await self.get_document(
            organization_id=access_context.organization.id,
            document_id=document_id,
        )

    def _assert_can_complete_upload(
        self,
        access_context: OrganizationAccessContext,
        document: Document,
    ) -> None:
        if document.uploaded_by_user_id == access_context.user.id:
            return
        if access_context.role in {OrganizationRole.ADMIN, OrganizationRole.OWNER}:
            return
        raise AuthorizationError(
            "Only the uploader or an organization admin can complete this upload"
        )

    async def _fail_upload_and_cleanup(self, document: Document, reason: str) -> None:
        try:
            await self.storage_service.delete_object(document.storage_path)
        except StorageOperationError:
            pass
        try:
            await self.repository.mark_upload_failed(document, reason)
            await self.session.commit()
        except Exception:
            await self.session.rollback()
            raise
