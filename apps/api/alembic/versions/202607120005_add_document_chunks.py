"""add document chunks

Revision ID: 202607120005
Revises: 202607120004
Create Date: 2026-07-12 00:00:05
"""

from collections.abc import Sequence

import sqlalchemy as sa
from sqlalchemy.dialects import postgresql

from alembic import op

revision: str = "202607120005"
down_revision: str | None = "202607120004"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.execute("ALTER TYPE document_status ADD VALUE IF NOT EXISTS 'chunking'")
    op.execute("ALTER TYPE document_status ADD VALUE IF NOT EXISTS 'ready_for_embedding'")
    op.execute("ALTER TYPE document_status ADD VALUE IF NOT EXISTS 'chunking_failed'")

    op.create_table(
        "document_chunks",
        sa.Column("organization_id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("document_id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("document_content_id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("sequence_number", sa.Integer(), nullable=False),
        sa.Column("content", sa.Text(), nullable=False),
        sa.Column("content_hash", sa.String(length=64), nullable=False),
        sa.Column("character_count", sa.BigInteger(), nullable=False),
        sa.Column("token_count", sa.Integer(), nullable=False),
        sa.Column("start_offset", sa.BigInteger(), nullable=False),
        sa.Column("end_offset", sa.BigInteger(), nullable=False),
        sa.Column("chunking_strategy", sa.String(length=100), nullable=False),
        sa.Column("chunking_version", sa.String(length=32), nullable=False),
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
        sa.CheckConstraint(
            "sequence_number >= 0", name="ck_document_chunks_sequence_number_non_negative"
        ),
        sa.CheckConstraint(
            "character_count > 0", name="ck_document_chunks_character_count_positive"
        ),
        sa.CheckConstraint("token_count > 0", name="ck_document_chunks_token_count_positive"),
        sa.CheckConstraint(
            "start_offset >= 0", name="ck_document_chunks_start_offset_non_negative"
        ),
        sa.CheckConstraint(
            "end_offset > start_offset", name="ck_document_chunks_end_offset_after_start"
        ),
        sa.ForeignKeyConstraint(
            ["document_content_id"],
            ["document_contents.id"],
            name=op.f("fk_document_chunks_document_content_id_document_contents"),
            ondelete="CASCADE",
        ),
        sa.ForeignKeyConstraint(
            ["document_id"],
            ["documents.id"],
            name=op.f("fk_document_chunks_document_id_documents"),
            ondelete="CASCADE",
        ),
        sa.ForeignKeyConstraint(
            ["organization_id"],
            ["organizations.id"],
            name=op.f("fk_document_chunks_organization_id_organizations"),
            ondelete="CASCADE",
        ),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_document_chunks")),
    )
    op.create_index(
        "ix_document_chunks_content_hash",
        "document_chunks",
        ["content_hash"],
    )
    op.create_index(
        op.f("ix_document_chunks_document_content_id"),
        "document_chunks",
        ["document_content_id"],
    )
    op.create_index(
        op.f("ix_document_chunks_document_id"),
        "document_chunks",
        ["document_id"],
    )
    op.create_index(
        op.f("ix_document_chunks_organization_id"),
        "document_chunks",
        ["organization_id"],
    )
    op.create_index(
        "ix_document_chunks_organization_document_sequence",
        "document_chunks",
        ["organization_id", "document_id", "sequence_number"],
    )
    op.create_index(
        "uq_document_chunks_document_sequence",
        "document_chunks",
        ["document_id", "sequence_number"],
        unique=True,
    )


def downgrade() -> None:
    op.drop_index("uq_document_chunks_document_sequence", table_name="document_chunks")
    op.drop_index(
        "ix_document_chunks_organization_document_sequence",
        table_name="document_chunks",
    )
    op.drop_index(op.f("ix_document_chunks_organization_id"), table_name="document_chunks")
    op.drop_index(op.f("ix_document_chunks_document_id"), table_name="document_chunks")
    op.drop_index(op.f("ix_document_chunks_document_content_id"), table_name="document_chunks")
    op.drop_index("ix_document_chunks_content_hash", table_name="document_chunks")
    op.drop_table("document_chunks")

    op.execute(
        """
        UPDATE documents
        SET status = CASE
            WHEN status::text = 'chunking_failed' THEN 'processing_failed'
            WHEN status::text IN ('chunking', 'ready_for_embedding') THEN 'ready_for_chunking'
            ELSE status::text
        END::document_status
        WHERE status::text IN ('chunking', 'ready_for_embedding', 'chunking_failed')
        """
    )
    op.execute("ALTER TYPE document_status RENAME TO document_status_with_chunking")
    op.execute(
        "CREATE TYPE document_status AS ENUM "
        "('pending_upload', 'uploaded', 'upload_failed', 'queued_for_processing', "
        "'processing', 'ready_for_chunking', 'processing_failed', 'deleting')"
    )
    op.execute(
        """
        ALTER TABLE documents
        ALTER COLUMN status TYPE document_status
        USING status::text::document_status
        """
    )
    op.execute("DROP TYPE document_status_with_chunking")
