"""add document processing tables

Revision ID: 202607120004
Revises: 202607120003
Create Date: 2026-07-12 00:00:04
"""

from collections.abc import Sequence

import sqlalchemy as sa
from sqlalchemy.dialects import postgresql

from alembic import op

revision: str = "202607120004"
down_revision: str | None = "202607120003"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None

processing_job_status = postgresql.ENUM(
    "pending",
    "processing",
    "completed",
    "failed",
    "retry_scheduled",
    name="document_processing_job_status",
    create_type=False,
)


def upgrade() -> None:
    op.execute("ALTER TYPE document_status ADD VALUE IF NOT EXISTS 'queued_for_processing'")
    op.execute("ALTER TYPE document_status ADD VALUE IF NOT EXISTS 'processing'")
    op.execute("ALTER TYPE document_status ADD VALUE IF NOT EXISTS 'ready_for_chunking'")
    op.execute("ALTER TYPE document_status ADD VALUE IF NOT EXISTS 'processing_failed'")

    processing_job_status.create(op.get_bind(), checkfirst=True)

    op.create_table(
        "document_contents",
        sa.Column("organization_id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("document_id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("raw_text", sa.Text(), nullable=True),
        sa.Column("normalized_text", sa.Text(), nullable=False),
        sa.Column("character_count", sa.BigInteger(), nullable=False),
        sa.Column("word_count", sa.BigInteger(), nullable=False),
        sa.Column("page_count", sa.Integer(), nullable=True),
        sa.Column("extraction_method", sa.String(length=100), nullable=False),
        sa.Column("content_hash", sa.String(length=64), nullable=False),
        sa.Column("language", sa.String(length=32), nullable=True),
        sa.Column("metadata_json", postgresql.JSONB(astext_type=sa.Text()), nullable=False),
        sa.Column("id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.Column(
            "updated_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.CheckConstraint("character_count >= 0", name="ck_document_contents_character_count"),
        sa.CheckConstraint("word_count >= 0", name="ck_document_contents_word_count"),
        sa.ForeignKeyConstraint(
            ["document_id"],
            ["documents.id"],
            name=op.f("fk_document_contents_document_id_documents"),
            ondelete="CASCADE",
        ),
        sa.ForeignKeyConstraint(
            ["organization_id"],
            ["organizations.id"],
            name=op.f("fk_document_contents_organization_id_organizations"),
            ondelete="CASCADE",
        ),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_document_contents")),
        sa.UniqueConstraint("document_id", name="uq_document_contents_document_id"),
    )
    op.create_index(
        "ix_document_contents_content_hash",
        "document_contents",
        ["content_hash"],
    )
    op.create_index(
        op.f("ix_document_contents_document_id"),
        "document_contents",
        ["document_id"],
    )
    op.create_index(
        op.f("ix_document_contents_organization_id"),
        "document_contents",
        ["organization_id"],
    )
    op.create_index(
        "ix_document_contents_organization_document",
        "document_contents",
        ["organization_id", "document_id"],
    )

    op.create_table(
        "document_processing_jobs",
        sa.Column("organization_id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("document_id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column(
            "status",
            processing_job_status,
            server_default="pending",
            nullable=False,
        ),
        sa.Column("attempt_count", sa.Integer(), server_default="0", nullable=False),
        sa.Column("max_attempts", sa.Integer(), server_default="3", nullable=False),
        sa.Column("available_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("started_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("completed_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("last_error", sa.String(length=100), nullable=True),
        sa.Column("last_error_message", sa.Text(), nullable=True),
        sa.Column("locked_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("locked_by", sa.String(length=255), nullable=True),
        sa.Column("id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.Column(
            "updated_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.CheckConstraint("attempt_count >= 0", name="ck_document_processing_jobs_attempt_count"),
        sa.CheckConstraint("max_attempts > 0", name="ck_document_processing_jobs_max_attempts"),
        sa.ForeignKeyConstraint(
            ["document_id"],
            ["documents.id"],
            name=op.f("fk_document_processing_jobs_document_id_documents"),
            ondelete="CASCADE",
        ),
        sa.ForeignKeyConstraint(
            ["organization_id"],
            ["organizations.id"],
            name=op.f("fk_document_processing_jobs_organization_id_organizations"),
            ondelete="CASCADE",
        ),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_document_processing_jobs")),
    )
    op.create_index(
        op.f("ix_document_processing_jobs_document_id"),
        "document_processing_jobs",
        ["document_id"],
    )
    op.create_index(
        op.f("ix_document_processing_jobs_organization_id"),
        "document_processing_jobs",
        ["organization_id"],
    )
    op.create_index(
        "ix_document_processing_jobs_organization_document",
        "document_processing_jobs",
        ["organization_id", "document_id"],
    )
    op.create_index(
        "ix_document_processing_jobs_polling",
        "document_processing_jobs",
        ["status", "available_at", "created_at"],
    )
    op.create_index(
        op.f("ix_document_processing_jobs_status"),
        "document_processing_jobs",
        ["status"],
    )
    op.create_index(
        "uq_document_processing_jobs_active_document",
        "document_processing_jobs",
        ["document_id"],
        unique=True,
        postgresql_where=sa.text("status IN ('pending', 'processing', 'retry_scheduled')"),
    )


def downgrade() -> None:
    op.drop_index(
        "uq_document_processing_jobs_active_document",
        table_name="document_processing_jobs",
    )
    op.drop_index(op.f("ix_document_processing_jobs_status"), table_name="document_processing_jobs")
    op.drop_index("ix_document_processing_jobs_polling", table_name="document_processing_jobs")
    op.drop_index(
        "ix_document_processing_jobs_organization_document",
        table_name="document_processing_jobs",
    )
    op.drop_index(
        op.f("ix_document_processing_jobs_organization_id"),
        table_name="document_processing_jobs",
    )
    op.drop_index(
        op.f("ix_document_processing_jobs_document_id"),
        table_name="document_processing_jobs",
    )
    op.drop_table("document_processing_jobs")
    processing_job_status.drop(op.get_bind(), checkfirst=True)

    op.drop_index("ix_document_contents_organization_document", table_name="document_contents")
    op.drop_index(op.f("ix_document_contents_organization_id"), table_name="document_contents")
    op.drop_index(op.f("ix_document_contents_document_id"), table_name="document_contents")
    op.drop_index("ix_document_contents_content_hash", table_name="document_contents")
    op.drop_table("document_contents")

    op.execute(
        """
        UPDATE documents
        SET status = CASE
            WHEN status::text = 'processing_failed' THEN 'upload_failed'
            WHEN status::text IN ('queued_for_processing', 'processing', 'ready_for_chunking')
                THEN 'uploaded'
            ELSE status::text
        END::document_status
        WHERE status::text IN (
            'queued_for_processing',
            'processing',
            'ready_for_chunking',
            'processing_failed'
        )
        """
    )
    op.execute("ALTER TYPE document_status RENAME TO document_status_with_processing")
    op.execute(
        "CREATE TYPE document_status AS ENUM "
        "('pending_upload', 'uploaded', 'upload_failed', 'deleting')"
    )
    op.execute(
        """
        ALTER TABLE documents
        ALTER COLUMN status TYPE document_status
        USING status::text::document_status
        """
    )
    op.execute("DROP TYPE document_status_with_processing")
