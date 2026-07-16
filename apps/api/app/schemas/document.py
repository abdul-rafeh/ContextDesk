from datetime import datetime
from uuid import UUID

from pydantic import BaseModel, ConfigDict, Field, field_validator

from app.models.document import DocumentEmbeddingStatus, DocumentStatus
from app.models.document_processing_job import DocumentProcessingJobStatus


class DocumentUploadInitialize(BaseModel):
    model_config = ConfigDict(extra="forbid")

    filename: str = Field(min_length=1, max_length=255)
    mime_type: str = Field(min_length=1, max_length=255)
    size_bytes: int = Field(gt=0)

    @field_validator("filename", "mime_type")
    @classmethod
    def strip_required_strings(cls, value: str) -> str:
        stripped = value.strip()
        if not stripped:
            raise ValueError("Value cannot be empty")
        return stripped


class DocumentUploadComplete(BaseModel):
    model_config = ConfigDict(extra="forbid")


class DocumentRead(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: UUID
    organization_id: UUID
    uploaded_by_user_id: UUID
    original_filename: str
    display_name: str
    mime_type: str
    file_extension: str
    size_bytes: int
    status: DocumentStatus
    failure_reason: str | None = None
    created_at: datetime
    updated_at: datetime
    uploaded_at: datetime | None = None
    embedding_status: DocumentEmbeddingStatus = DocumentEmbeddingStatus.NOT_STARTED
    embedding_started_at: datetime | None = None
    embedding_completed_at: datetime | None = None
    embedding_error: str | None = None


class DocumentListItem(DocumentRead):
    pass


class DocumentUploadInstructions(BaseModel):
    bucket: str
    path: str
    token: str
    signed_url: str | None = None


class DocumentUploadInitializeResponse(BaseModel):
    document: DocumentRead
    upload: DocumentUploadInstructions


class DocumentDownloadResponse(BaseModel):
    signed_url: str
    expires_in: int


class DocumentProcessingStatusResponse(BaseModel):
    document_id: UUID
    document_status: DocumentStatus
    job_id: UUID | None = None
    job_status: DocumentProcessingJobStatus | None = None
    attempt_count: int = 0
    max_attempts: int | None = None
    last_error: str | None = None
    last_error_message: str | None = None
    queued_at: datetime | None = None
    started_at: datetime | None = None
    completed_at: datetime | None = None
    character_count: int | None = None
    word_count: int | None = None
    page_count: int | None = None


class DocumentProcessResponse(BaseModel):
    document: DocumentRead
    processing: DocumentProcessingStatusResponse


class DocumentContentResponse(BaseModel):
    document_id: UUID
    normalized_text: str
    character_count: int
    word_count: int
    page_count: int | None = None
    extraction_method: str
    content_hash: str
    language: str | None = None
    metadata_json: dict[str, object]


class DocumentChunkItem(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: UUID
    document_id: UUID
    document_content_id: UUID
    sequence_number: int
    content_preview: str
    content_hash: str
    character_count: int
    token_count: int
    start_offset: int
    end_offset: int
    chunking_strategy: str
    chunking_version: str
    created_at: datetime
    updated_at: datetime


class DocumentChunkListResponse(BaseModel):
    document_id: UUID
    document_status: DocumentStatus
    total: int
    limit: int
    offset: int
    chunks: list[DocumentChunkItem]


class DocumentChunkingStatusResponse(BaseModel):
    document_id: UUID
    document_status: DocumentStatus
    total_chunks: int
    chunking_strategy: str
    chunking_version: str
    document_content_id: UUID | None = None


class DocumentChunkingResponse(DocumentChunkingStatusResponse):
    pass


class DocumentEmbeddingStatusRead(BaseModel):
    document_id: UUID
    status: DocumentEmbeddingStatus
    total_chunks: int
    embedded_chunks: int
    failed_chunks: int
    provider: str
    model: str
    dimensions: int
    pipeline_version: str
    started_at: datetime | None = None
    completed_at: datetime | None = None
    last_error_category: str | None = None


class DocumentEmbeddingTriggerResponse(DocumentEmbeddingStatusRead):
    pass
