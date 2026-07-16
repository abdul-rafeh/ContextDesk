from typing import Annotated
from uuid import UUID

from fastapi import APIRouter, Depends, Query, status

from app.api.dependencies import (
    get_document_chunking_service,
    get_document_embedding_service,
    get_document_processing_service,
    get_document_service,
    rate_limit_rebuild,
    require_organization_admin,
    require_organization_member,
)
from app.core.authorization import OrganizationAccessContext
from app.models.document import Document, DocumentStatus
from app.models.document_content import DocumentContent
from app.models.document_processing_job import DocumentProcessingJob
from app.schemas.document import (
    DocumentChunkingResponse,
    DocumentChunkingStatusResponse,
    DocumentChunkItem,
    DocumentChunkListResponse,
    DocumentContentResponse,
    DocumentDownloadResponse,
    DocumentEmbeddingStatusRead,
    DocumentEmbeddingTriggerResponse,
    DocumentListItem,
    DocumentProcessingStatusResponse,
    DocumentProcessResponse,
    DocumentRead,
    DocumentUploadComplete,
    DocumentUploadInitialize,
    DocumentUploadInitializeResponse,
    DocumentUploadInstructions,
)
from app.services.document_chunking import ChunkingSummary, DocumentChunkingService
from app.services.document_embeddings import DocumentEmbeddingService, DocumentEmbeddingSummary
from app.services.document_processing import DocumentProcessingService
from app.services.documents import DocumentService

router = APIRouter(
    prefix="/organizations/{organization_id}/documents",
    tags=["documents"],
)


@router.post(
    "/uploads",
    response_model=DocumentUploadInitializeResponse,
    status_code=status.HTTP_201_CREATED,
)
async def initialize_document_upload(
    organization_id: UUID,
    payload: DocumentUploadInitialize,
    access_context: Annotated[OrganizationAccessContext, Depends(require_organization_member)],
    service: Annotated[DocumentService, Depends(get_document_service)],
) -> DocumentUploadInitializeResponse:
    _ = organization_id
    document, upload = await service.initialize_upload(
        access_context=access_context,
        payload=payload,
    )
    return DocumentUploadInitializeResponse(
        document=DocumentRead.model_validate(document),
        upload=DocumentUploadInstructions(
            bucket=document.storage_bucket,
            path=upload.path,
            token=upload.token,
            signed_url=upload.signed_url,
        ),
    )


@router.post("/{document_id}/complete", response_model=DocumentRead)
async def complete_document_upload(
    organization_id: UUID,
    document_id: UUID,
    _payload: DocumentUploadComplete,
    access_context: Annotated[OrganizationAccessContext, Depends(require_organization_member)],
    service: Annotated[DocumentService, Depends(get_document_service)],
) -> DocumentRead:
    _ = organization_id
    document = await service.complete_upload(
        access_context=access_context,
        document_id=document_id,
    )
    return DocumentRead.model_validate(document)


@router.get("", response_model=list[DocumentListItem])
async def list_documents(
    organization_id: UUID,
    access_context: Annotated[OrganizationAccessContext, Depends(require_organization_member)],
    service: Annotated[DocumentService, Depends(get_document_service)],
    limit: Annotated[int, Query(ge=1, le=100)] = 50,
    offset: Annotated[int, Query(ge=0)] = 0,
    status_filter: Annotated[DocumentStatus | None, Query(alias="status")] = None,
) -> list[DocumentListItem]:
    _ = organization_id
    documents = await service.list_documents(
        organization_id=access_context.organization.id,
        limit=limit,
        offset=offset,
        status=status_filter,
    )
    return [DocumentListItem.model_validate(document) for document in documents]


@router.get("/{document_id}", response_model=DocumentRead)
async def get_document(
    organization_id: UUID,
    document_id: UUID,
    access_context: Annotated[OrganizationAccessContext, Depends(require_organization_member)],
    service: Annotated[DocumentService, Depends(get_document_service)],
) -> DocumentRead:
    _ = organization_id
    document = await service.get_document(
        organization_id=access_context.organization.id,
        document_id=document_id,
    )
    return DocumentRead.model_validate(document)


@router.post("/{document_id}/download", response_model=DocumentDownloadResponse)
async def create_document_download(
    organization_id: UUID,
    document_id: UUID,
    access_context: Annotated[OrganizationAccessContext, Depends(require_organization_member)],
    service: Annotated[DocumentService, Depends(get_document_service)],
) -> DocumentDownloadResponse:
    _ = organization_id
    download = await service.create_download(
        access_context=access_context,
        document_id=document_id,
    )
    return DocumentDownloadResponse(
        signed_url=download.signed_url,
        expires_in=download.expires_in,
    )


@router.post("/{document_id}/process", response_model=DocumentProcessResponse)
async def process_document(
    organization_id: UUID,
    document_id: UUID,
    access_context: Annotated[OrganizationAccessContext, Depends(require_organization_member)],
    service: Annotated[DocumentProcessingService, Depends(get_document_processing_service)],
) -> DocumentProcessResponse:
    _ = organization_id
    job = await service.enqueue_document_for_access(
        access_context=access_context,
        document_id=document_id,
    )
    document, latest_job, content = await service.get_processing_status(
        organization_id=access_context.organization.id,
        document_id=document_id,
    )
    return DocumentProcessResponse(
        document=DocumentRead.model_validate(document),
        processing=_build_processing_status(document, latest_job or job, content),
    )


@router.get("/{document_id}/processing", response_model=DocumentProcessingStatusResponse)
async def get_document_processing_status(
    organization_id: UUID,
    document_id: UUID,
    access_context: Annotated[OrganizationAccessContext, Depends(require_organization_member)],
    service: Annotated[DocumentProcessingService, Depends(get_document_processing_service)],
) -> DocumentProcessingStatusResponse:
    _ = organization_id
    document, job, content = await service.get_processing_status(
        organization_id=access_context.organization.id,
        document_id=document_id,
    )
    return _build_processing_status(document, job, content)


@router.get("/{document_id}/content", response_model=DocumentContentResponse)
async def get_document_content(
    organization_id: UUID,
    document_id: UUID,
    access_context: Annotated[OrganizationAccessContext, Depends(require_organization_member)],
    service: Annotated[DocumentProcessingService, Depends(get_document_processing_service)],
) -> DocumentContentResponse:
    _ = organization_id
    content = await service.get_content(
        organization_id=access_context.organization.id,
        document_id=document_id,
    )
    return DocumentContentResponse(
        document_id=content.document_id,
        normalized_text=content.normalized_text,
        character_count=content.character_count,
        word_count=content.word_count,
        page_count=content.page_count,
        extraction_method=content.extraction_method,
        content_hash=content.content_hash,
        language=content.language,
        metadata_json=content.metadata_json,
    )


@router.post("/{document_id}/chunks", response_model=DocumentChunkingResponse)
async def chunk_document(
    organization_id: UUID,
    document_id: UUID,
    access_context: Annotated[OrganizationAccessContext, Depends(require_organization_admin)],
    service: Annotated[DocumentChunkingService, Depends(get_document_chunking_service)],
) -> DocumentChunkingResponse:
    _ = organization_id
    summary = await service.chunk_document_for_access(
        access_context=access_context,
        document_id=document_id,
    )
    return _build_chunking_response(summary)


@router.get("/{document_id}/chunks", response_model=DocumentChunkListResponse)
async def list_document_chunks(
    organization_id: UUID,
    document_id: UUID,
    access_context: Annotated[OrganizationAccessContext, Depends(require_organization_member)],
    service: Annotated[DocumentChunkingService, Depends(get_document_chunking_service)],
    limit: Annotated[int, Query(ge=1, le=100)] = 25,
    offset: Annotated[int, Query(ge=0)] = 0,
) -> DocumentChunkListResponse:
    _ = organization_id
    document, chunks, total = await service.list_chunks(
        organization_id=access_context.organization.id,
        document_id=document_id,
        limit=limit,
        offset=offset,
    )
    return DocumentChunkListResponse(
        document_id=document.id,
        document_status=document.status,
        total=total,
        limit=limit,
        offset=offset,
        chunks=[
            DocumentChunkItem(
                id=chunk.id,
                document_id=chunk.document_id,
                document_content_id=chunk.document_content_id,
                sequence_number=chunk.sequence_number,
                content_preview=_build_chunk_preview(chunk.content),
                content_hash=chunk.content_hash,
                character_count=chunk.character_count,
                token_count=chunk.token_count,
                start_offset=chunk.start_offset,
                end_offset=chunk.end_offset,
                chunking_strategy=chunk.chunking_strategy,
                chunking_version=chunk.chunking_version,
                created_at=chunk.created_at,
                updated_at=chunk.updated_at,
            )
            for chunk in chunks
        ],
    )


@router.get("/{document_id}/chunks/status", response_model=DocumentChunkingStatusResponse)
async def get_document_chunking_status(
    organization_id: UUID,
    document_id: UUID,
    access_context: Annotated[OrganizationAccessContext, Depends(require_organization_member)],
    service: Annotated[DocumentChunkingService, Depends(get_document_chunking_service)],
) -> DocumentChunkingStatusResponse:
    _ = organization_id
    summary = await service.get_status(
        organization_id=access_context.organization.id,
        document_id=document_id,
    )
    return _build_chunking_response(summary)


@router.post("/{document_id}/chunks/rebuild", response_model=DocumentChunkingResponse)
async def rebuild_document_chunks(
    organization_id: UUID,
    document_id: UUID,
    access_context: Annotated[OrganizationAccessContext, Depends(require_organization_admin)],
    service: Annotated[DocumentChunkingService, Depends(get_document_chunking_service)],
    _rate_limit: Annotated[None, Depends(rate_limit_rebuild)],
) -> DocumentChunkingResponse:
    _ = organization_id
    summary = await service.chunk_document_for_access(
        access_context=access_context,
        document_id=document_id,
        rebuild=True,
    )
    return _build_chunking_response(summary)


@router.post(
    "/{document_id}/embeddings",
    response_model=DocumentEmbeddingTriggerResponse,
    status_code=status.HTTP_202_ACCEPTED,
)
async def embed_document(
    organization_id: UUID,
    document_id: UUID,
    access_context: Annotated[OrganizationAccessContext, Depends(require_organization_admin)],
    service: Annotated[DocumentEmbeddingService, Depends(get_document_embedding_service)],
    _rate_limit: Annotated[None, Depends(rate_limit_rebuild)],
) -> DocumentEmbeddingTriggerResponse:
    _ = organization_id
    summary = await service.embed_document_for_access(
        access_context=access_context,
        document_id=document_id,
    )
    return _build_embedding_response(summary)


@router.get("/{document_id}/embeddings/status", response_model=DocumentEmbeddingStatusRead)
async def get_document_embedding_status(
    organization_id: UUID,
    document_id: UUID,
    access_context: Annotated[OrganizationAccessContext, Depends(require_organization_member)],
    service: Annotated[DocumentEmbeddingService, Depends(get_document_embedding_service)],
) -> DocumentEmbeddingStatusRead:
    _ = organization_id
    summary = await service.get_embedding_status(
        organization_id=access_context.organization.id,
        document_id=document_id,
    )
    return _build_embedding_response(summary)


@router.post(
    "/{document_id}/embeddings/rebuild",
    response_model=DocumentEmbeddingTriggerResponse,
    status_code=status.HTTP_202_ACCEPTED,
)
async def rebuild_document_embeddings(
    organization_id: UUID,
    document_id: UUID,
    access_context: Annotated[OrganizationAccessContext, Depends(require_organization_admin)],
    service: Annotated[DocumentEmbeddingService, Depends(get_document_embedding_service)],
    _rate_limit: Annotated[None, Depends(rate_limit_rebuild)],
) -> DocumentEmbeddingTriggerResponse:
    _ = organization_id
    summary = await service.embed_document_for_access(
        access_context=access_context,
        document_id=document_id,
        rebuild=True,
    )
    return _build_embedding_response(summary)


@router.delete("/{document_id}", status_code=status.HTTP_204_NO_CONTENT)
async def delete_document(
    organization_id: UUID,
    document_id: UUID,
    access_context: Annotated[OrganizationAccessContext, Depends(require_organization_admin)],
    service: Annotated[DocumentService, Depends(get_document_service)],
) -> None:
    _ = organization_id
    await service.delete_document(
        access_context=access_context,
        document_id=document_id,
    )


def _build_processing_status(
    document: Document,
    job: DocumentProcessingJob | None,
    content: DocumentContent | None,
) -> DocumentProcessingStatusResponse:
    return DocumentProcessingStatusResponse(
        document_id=document.id,
        document_status=document.status,
        job_id=job.id if job is not None else None,
        job_status=job.status if job is not None else None,
        attempt_count=job.attempt_count if job is not None else 0,
        max_attempts=job.max_attempts if job is not None else None,
        last_error=job.last_error if job is not None else None,
        last_error_message=job.last_error_message if job is not None else None,
        queued_at=job.created_at if job is not None else None,
        started_at=job.started_at if job is not None else None,
        completed_at=job.completed_at if job is not None else None,
        character_count=content.character_count if content is not None else None,
        word_count=content.word_count if content is not None else None,
        page_count=content.page_count if content is not None else None,
    )


def _build_chunking_response(summary: ChunkingSummary) -> DocumentChunkingResponse:
    return DocumentChunkingResponse(
        document_id=summary.document_id,
        document_status=summary.document_status,
        total_chunks=summary.total_chunks,
        chunking_strategy=summary.chunking_strategy,
        chunking_version=summary.chunking_version,
        document_content_id=summary.document_content_id,
    )


def _build_chunk_preview(content: str, limit: int = 500) -> str:
    if len(content) <= limit:
        return content
    return f"{content[:limit].rstrip()}\n\n[Preview truncated]"


def _build_embedding_response(
    summary: DocumentEmbeddingSummary,
) -> DocumentEmbeddingTriggerResponse:
    return DocumentEmbeddingTriggerResponse(
        document_id=summary.document_id,
        status=summary.status,
        total_chunks=summary.total_chunks,
        embedded_chunks=summary.embedded_chunks,
        failed_chunks=summary.failed_chunks,
        provider=summary.provider,
        model=summary.model,
        dimensions=summary.dimensions,
        pipeline_version=summary.pipeline_version,
        started_at=summary.started_at,
        completed_at=summary.completed_at,
        last_error_category=summary.last_error_category,
    )
