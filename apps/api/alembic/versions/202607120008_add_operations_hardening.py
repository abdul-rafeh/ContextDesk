"""add operations hardening

Revision ID: 202607120008
Revises: 202607120007
Create Date: 2026-07-15 00:00:08
"""

from collections.abc import Sequence

import sqlalchemy as sa
from sqlalchemy.dialects import postgresql

from alembic import op

revision: str = "202607120008"
down_revision: str | None = "202607120007"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None

audit_outcome = postgresql.ENUM(
    "success",
    "failure",
    name="audit_outcome",
    create_type=False,
)


def upgrade() -> None:
    op.execute("ALTER TYPE document_processing_job_status ADD VALUE IF NOT EXISTS 'dead_lettered'")

    op.add_column(
        "document_processing_jobs",
        sa.Column("queue_name", sa.String(length=100), server_default="contextdesk", nullable=False),
    )
    op.add_column(
        "document_processing_jobs",
        sa.Column("deduplication_key", sa.String(length=255), nullable=True),
    )
    op.add_column(
        "document_processing_jobs",
        sa.Column("request_id", sa.String(length=128), nullable=True),
    )
    op.add_column(
        "document_processing_jobs",
        sa.Column("heartbeat_at", sa.DateTime(timezone=True), nullable=True),
    )
    op.create_index(
        "ix_document_processing_jobs_queue_name",
        "document_processing_jobs",
        ["queue_name"],
    )
    op.create_index(
        "ix_document_processing_jobs_deduplication_key",
        "document_processing_jobs",
        ["deduplication_key"],
    )

    audit_outcome.create(op.get_bind(), checkfirst=True)
    op.create_table(
        "audit_logs",
        sa.Column("organization_id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("actor_user_id", postgresql.UUID(as_uuid=True), nullable=True),
        sa.Column("action", sa.String(length=100), nullable=False),
        sa.Column("resource_type", sa.String(length=100), nullable=False),
        sa.Column("resource_id", postgresql.UUID(as_uuid=True), nullable=True),
        sa.Column("outcome", audit_outcome, nullable=False),
        sa.Column("request_id", sa.String(length=128), nullable=True),
        sa.Column(
            "metadata_json",
            postgresql.JSONB(astext_type=sa.Text()),
            server_default="{}",
            nullable=False,
        ),
        sa.Column("id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.ForeignKeyConstraint(
            ["actor_user_id"],
            ["users.id"],
            name=op.f("fk_audit_logs_actor_user_id_users"),
            ondelete="SET NULL",
        ),
        sa.ForeignKeyConstraint(
            ["organization_id"],
            ["organizations.id"],
            name=op.f("fk_audit_logs_organization_id_organizations"),
            ondelete="CASCADE",
        ),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_audit_logs")),
    )
    op.create_index(op.f("ix_audit_logs_organization_id"), "audit_logs", ["organization_id"])
    op.create_index("ix_audit_logs_organization_created_at", "audit_logs", ["organization_id", "created_at"])
    op.create_index("ix_audit_logs_actor_user_id", "audit_logs", ["actor_user_id"])
    op.create_index("ix_audit_logs_action", "audit_logs", ["action"])
    op.create_index("ix_audit_logs_resource", "audit_logs", ["resource_type", "resource_id"])


def downgrade() -> None:
    op.drop_index("ix_audit_logs_resource", table_name="audit_logs")
    op.drop_index("ix_audit_logs_action", table_name="audit_logs")
    op.drop_index("ix_audit_logs_actor_user_id", table_name="audit_logs")
    op.drop_index("ix_audit_logs_organization_created_at", table_name="audit_logs")
    op.drop_index(op.f("ix_audit_logs_organization_id"), table_name="audit_logs")
    op.drop_table("audit_logs")
    audit_outcome.drop(op.get_bind(), checkfirst=True)

    op.drop_index("ix_document_processing_jobs_deduplication_key", table_name="document_processing_jobs")
    op.drop_index("ix_document_processing_jobs_queue_name", table_name="document_processing_jobs")
    op.drop_column("document_processing_jobs", "heartbeat_at")
    op.drop_column("document_processing_jobs", "request_id")
    op.drop_column("document_processing_jobs", "deduplication_key")
    op.drop_column("document_processing_jobs", "queue_name")

    op.execute(
        """
        UPDATE document_processing_jobs
        SET status = 'failed'
        WHERE status::text = 'dead_lettered'
        """
    )
    op.execute("ALTER TYPE document_processing_job_status RENAME TO document_processing_job_status_with_dead_letter")
    op.execute(
        "CREATE TYPE document_processing_job_status AS ENUM "
        "('pending', 'processing', 'completed', 'failed', 'retry_scheduled')"
    )
    op.execute(
        """
        ALTER TABLE document_processing_jobs
        ALTER COLUMN status TYPE document_processing_job_status
        USING status::text::document_processing_job_status
        """
    )
    op.execute("DROP TYPE document_processing_job_status_with_dead_letter")
