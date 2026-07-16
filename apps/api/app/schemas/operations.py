from __future__ import annotations

from datetime import datetime
from uuid import UUID

from pydantic import BaseModel, ConfigDict

from app.models.audit_log import AuditOutcome
from app.models.document_processing_job import DocumentProcessingJobStatus


class JobRead(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: UUID
    organization_id: UUID
    document_id: UUID
    status: DocumentProcessingJobStatus
    attempt_count: int
    max_attempts: int
    queue_name: str
    deduplication_key: str | None = None
    request_id: str | None = None
    available_at: datetime
    started_at: datetime | None = None
    heartbeat_at: datetime | None = None
    completed_at: datetime | None = None
    last_error: str | None = None
    last_error_message: str | None = None
    locked_by: str | None = None
    created_at: datetime
    updated_at: datetime


class JobListResponse(BaseModel):
    jobs: list[JobRead]
    limit: int
    offset: int


class AuditLogRead(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: UUID
    organization_id: UUID
    actor_user_id: UUID | None = None
    action: str
    resource_type: str
    resource_id: UUID | None = None
    outcome: AuditOutcome
    request_id: str | None = None
    metadata_json: dict[str, object]
    created_at: datetime


class AuditLogListResponse(BaseModel):
    audit_logs: list[AuditLogRead]
    limit: int
    offset: int
