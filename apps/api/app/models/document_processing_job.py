from __future__ import annotations

from datetime import datetime
from enum import StrEnum
from typing import TYPE_CHECKING
from uuid import UUID

from sqlalchemy import DateTime, Enum, ForeignKey, Index, Integer, String, Text
from sqlalchemy.dialects.postgresql import UUID as PostgresUUID
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.core.database import Base, TimestampMixin, UUIDMixin

if TYPE_CHECKING:
    from app.models.document import Document
    from app.models.organization import Organization


class DocumentProcessingJobStatus(StrEnum):
    PENDING = "pending"
    PROCESSING = "processing"
    COMPLETED = "completed"
    FAILED = "failed"
    RETRY_SCHEDULED = "retry_scheduled"
    DEAD_LETTERED = "dead_lettered"


class DocumentProcessingJob(UUIDMixin, TimestampMixin, Base):
    __tablename__ = "document_processing_jobs"
    __table_args__ = (
        Index("ix_document_processing_jobs_document_id", "document_id"),
        Index("ix_document_processing_jobs_status", "status"),
        Index("ix_document_processing_jobs_queue_name", "queue_name"),
        Index("ix_document_processing_jobs_deduplication_key", "deduplication_key"),
        Index(
            "ix_document_processing_jobs_polling",
            "status",
            "available_at",
            "created_at",
        ),
        Index(
            "ix_document_processing_jobs_organization_document",
            "organization_id",
            "document_id",
        ),
    )

    organization_id: Mapped[UUID] = mapped_column(
        PostgresUUID(as_uuid=True),
        ForeignKey("organizations.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )
    document_id: Mapped[UUID] = mapped_column(
        PostgresUUID(as_uuid=True),
        ForeignKey("documents.id", ondelete="CASCADE"),
        nullable=False,
    )
    status: Mapped[DocumentProcessingJobStatus] = mapped_column(
        Enum(
            DocumentProcessingJobStatus,
            name="document_processing_job_status",
            values_callable=lambda enum: [e.value for e in enum],
        ),
        nullable=False,
        default=DocumentProcessingJobStatus.PENDING,
        server_default=DocumentProcessingJobStatus.PENDING.value,
    )
    attempt_count: Mapped[int] = mapped_column(
        Integer,
        nullable=False,
        default=0,
        server_default="0",
    )
    max_attempts: Mapped[int] = mapped_column(
        Integer,
        nullable=False,
        default=3,
        server_default="3",
    )
    available_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)
    queue_name: Mapped[str] = mapped_column(String(100), nullable=False, default="contextdesk")
    deduplication_key: Mapped[str | None] = mapped_column(String(255), nullable=True)
    request_id: Mapped[str | None] = mapped_column(String(128), nullable=True)
    started_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    completed_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    heartbeat_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    last_error: Mapped[str | None] = mapped_column(String(100), nullable=True)
    last_error_message: Mapped[str | None] = mapped_column(Text, nullable=True)
    locked_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    locked_by: Mapped[str | None] = mapped_column(String(255), nullable=True)

    document: Mapped[Document] = relationship(lazy="raise")
    organization: Mapped[Organization] = relationship(lazy="raise")
