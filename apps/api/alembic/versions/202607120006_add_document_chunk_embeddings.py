"""add document chunk embeddings

Revision ID: 202607120006
Revises: 202607120005
Create Date: 2026-07-12 00:00:06
"""

from collections.abc import Sequence

import sqlalchemy as sa
from pgvector.sqlalchemy import Vector
from sqlalchemy.dialects import postgresql

from alembic import op

revision: str = "202607120006"
down_revision: str | None = "202607120005"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None

document_embedding_status = postgresql.ENUM(
    "not_started",
    "processing",
    "completed",
    "failed",
    name="document_embedding_status",
    create_type=False,
)


def upgrade() -> None:
    # Supabase supports pgvector. If the migration role cannot create extensions,
    # enable "vector" once in the dashboard/SQL editor, then rerun this migration.
    op.execute("CREATE EXTENSION IF NOT EXISTS vector")
    document_embedding_status.create(op.get_bind(), checkfirst=True)

    op.add_column(
        "documents",
        sa.Column(
            "embedding_status",
            document_embedding_status,
            server_default="not_started",
            nullable=False,
        ),
    )
    op.add_column(
        "documents",
        sa.Column("embedding_started_at", sa.DateTime(timezone=True), nullable=True),
    )
    op.add_column(
        "documents",
        sa.Column("embedding_completed_at", sa.DateTime(timezone=True), nullable=True),
    )
    op.add_column("documents", sa.Column("embedding_error", sa.Text(), nullable=True))
    op.create_index(
        op.f("ix_documents_embedding_status"),
        "documents",
        ["embedding_status"],
    )
    op.create_index(
        "ix_documents_organization_embedding_status",
        "documents",
        ["organization_id", "embedding_status"],
    )

    op.add_column("document_chunks", sa.Column("embedding", Vector(1536), nullable=True))
    op.add_column(
        "document_chunks",
        sa.Column("embedding_provider", sa.String(length=100), nullable=True),
    )
    op.add_column(
        "document_chunks",
        sa.Column("embedding_model", sa.String(length=100), nullable=True),
    )
    op.add_column(
        "document_chunks",
        sa.Column("embedding_dimensions", sa.Integer(), nullable=True),
    )
    op.add_column(
        "document_chunks",
        sa.Column("embedding_version", sa.String(length=32), nullable=True),
    )
    op.add_column(
        "document_chunks",
        sa.Column("embedded_at", sa.DateTime(timezone=True), nullable=True),
    )
    op.add_column(
        "document_chunks",
        sa.Column("embedding_error", sa.String(length=100), nullable=True),
    )
    op.create_check_constraint(
        "ck_document_chunks_embedding_dimensions_positive",
        "document_chunks",
        "embedding_dimensions IS NULL OR embedding_dimensions > 0",
    )
    op.create_index(
        "ix_document_chunks_embedding_current",
        "document_chunks",
        [
            "organization_id",
            "document_id",
            "embedding_provider",
            "embedding_model",
            "embedding_dimensions",
            "embedding_version",
        ],
    )


def downgrade() -> None:
    op.drop_index("ix_document_chunks_embedding_current", table_name="document_chunks")
    op.drop_constraint(
        "ck_document_chunks_embedding_dimensions_positive",
        "document_chunks",
        type_="check",
    )
    op.drop_column("document_chunks", "embedding_error")
    op.drop_column("document_chunks", "embedded_at")
    op.drop_column("document_chunks", "embedding_version")
    op.drop_column("document_chunks", "embedding_dimensions")
    op.drop_column("document_chunks", "embedding_model")
    op.drop_column("document_chunks", "embedding_provider")
    op.drop_column("document_chunks", "embedding")

    op.drop_index("ix_documents_organization_embedding_status", table_name="documents")
    op.drop_index(op.f("ix_documents_embedding_status"), table_name="documents")
    op.drop_column("documents", "embedding_error")
    op.drop_column("documents", "embedding_completed_at")
    op.drop_column("documents", "embedding_started_at")
    op.drop_column("documents", "embedding_status")
    document_embedding_status.drop(op.get_bind(), checkfirst=True)
    # Deliberately do not drop the vector extension; it may be shared by other
    # application objects or future retrieval indexes.
