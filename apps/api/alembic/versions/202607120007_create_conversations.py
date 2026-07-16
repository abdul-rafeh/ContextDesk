"""create conversations

Revision ID: 202607120007
Revises: 202607120006
Create Date: 2026-07-12 00:00:07
"""

from collections.abc import Sequence

import sqlalchemy as sa
from sqlalchemy.dialects import postgresql

from alembic import op

revision: str = "202607120007"
down_revision: str | None = "202607120006"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None

conversation_status = postgresql.ENUM(
    "active",
    "archived",
    name="conversation_status",
    create_type=False,
)
conversation_message_role = postgresql.ENUM(
    "user",
    "assistant",
    name="conversation_message_role",
    create_type=False,
)
conversation_message_status = postgresql.ENUM(
    "pending",
    "completed",
    "failed",
    "cancelled",
    name="conversation_message_status",
    create_type=False,
)


def upgrade() -> None:
    bind = op.get_bind()
    conversation_status.create(bind, checkfirst=True)
    conversation_message_role.create(bind, checkfirst=True)
    conversation_message_status.create(bind, checkfirst=True)

    op.create_table(
        "conversations",
        sa.Column("organization_id", sa.UUID(), nullable=False),
        sa.Column("created_by_user_id", sa.UUID(), nullable=False),
        sa.Column("title", sa.String(length=120), nullable=False),
        sa.Column("status", conversation_status, server_default="active", nullable=False),
        sa.Column("last_message_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("id", sa.UUID(), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False),
        sa.ForeignKeyConstraint(
            ["created_by_user_id"],
            ["users.id"],
            name=op.f("fk_conversations_created_by_user_id_users"),
            ondelete="RESTRICT",
        ),
        sa.ForeignKeyConstraint(
            ["organization_id"],
            ["organizations.id"],
            name=op.f("fk_conversations_organization_id_organizations"),
            ondelete="CASCADE",
        ),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_conversations")),
    )
    op.create_index(op.f("ix_conversations_organization_id"), "conversations", ["organization_id"])
    op.create_index(op.f("ix_conversations_created_by_user_id"), "conversations", ["created_by_user_id"])
    op.create_index(op.f("ix_conversations_last_message_at"), "conversations", ["last_message_at"])
    op.create_index(op.f("ix_conversations_status"), "conversations", ["status"])
    op.create_index(
        "ix_conversations_organization_last_message",
        "conversations",
        ["organization_id", "last_message_at"],
    )
    op.create_index(
        "ix_conversations_organization_status",
        "conversations",
        ["organization_id", "status"],
    )

    op.create_table(
        "conversation_messages",
        sa.Column("organization_id", sa.UUID(), nullable=False),
        sa.Column("conversation_id", sa.UUID(), nullable=False),
        sa.Column("user_id", sa.UUID(), nullable=True),
        sa.Column("in_reply_to_message_id", sa.UUID(), nullable=True),
        sa.Column("role", conversation_message_role, nullable=False),
        sa.Column("status", conversation_message_status, server_default="pending", nullable=False),
        sa.Column("content", sa.Text(), server_default="", nullable=False),
        sa.Column("client_message_id", sa.String(length=120), nullable=True),
        sa.Column("error_category", sa.String(length=100), nullable=True),
        sa.Column("insufficient_evidence", sa.Boolean(), server_default=sa.text("false"), nullable=False),
        sa.Column("generation_provider", sa.String(length=100), nullable=True),
        sa.Column("generation_model", sa.String(length=100), nullable=True),
        sa.Column("prompt_version", sa.String(length=32), nullable=True),
        sa.Column("input_tokens", sa.Integer(), nullable=True),
        sa.Column("output_tokens", sa.Integer(), nullable=True),
        sa.Column("completed_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("id", sa.UUID(), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False),
        sa.ForeignKeyConstraint(
            ["conversation_id"],
            ["conversations.id"],
            name=op.f("fk_conversation_messages_conversation_id_conversations"),
            ondelete="CASCADE",
        ),
        sa.ForeignKeyConstraint(
            ["in_reply_to_message_id"],
            ["conversation_messages.id"],
            name=op.f("fk_conversation_messages_in_reply_to_message_id_conversation_messages"),
            ondelete="RESTRICT",
        ),
        sa.ForeignKeyConstraint(
            ["organization_id"],
            ["organizations.id"],
            name=op.f("fk_conversation_messages_organization_id_organizations"),
            ondelete="CASCADE",
        ),
        sa.ForeignKeyConstraint(
            ["user_id"],
            ["users.id"],
            name=op.f("fk_conversation_messages_user_id_users"),
            ondelete="RESTRICT",
        ),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_conversation_messages")),
    )
    op.create_index(op.f("ix_conversation_messages_organization_id"), "conversation_messages", ["organization_id"])
    op.create_index(op.f("ix_conversation_messages_conversation_id"), "conversation_messages", ["conversation_id"])
    op.create_index(op.f("ix_conversation_messages_user_id"), "conversation_messages", ["user_id"])
    op.create_index(op.f("ix_conversation_messages_status"), "conversation_messages", ["status"])
    op.create_index(op.f("ix_conversation_messages_in_reply_to_message_id"), "conversation_messages", ["in_reply_to_message_id"])
    op.create_index(
        "ix_conversation_messages_conversation_created",
        "conversation_messages",
        ["conversation_id", "created_at"],
    )
    op.create_index(
        "ix_conversation_messages_client_message",
        "conversation_messages",
        ["conversation_id", "client_message_id"],
        unique=True,
    )
    op.create_index(
        "ix_conversation_messages_active_generation",
        "conversation_messages",
        ["conversation_id", "status"],
    )
    op.create_index(
        "ix_conversation_messages_reply_unique",
        "conversation_messages",
        ["in_reply_to_message_id"],
        unique=True,
    )

    op.create_table(
        "message_citations",
        sa.Column("organization_id", sa.UUID(), nullable=False),
        sa.Column("message_id", sa.UUID(), nullable=False),
        sa.Column("source_number", sa.Integer(), nullable=False),
        sa.Column("source_id", sa.String(length=20), nullable=False),
        sa.Column("document_id", sa.UUID(), nullable=False),
        sa.Column("document_chunk_id", sa.UUID(), nullable=False),
        sa.Column("document_name_snapshot", sa.String(length=255), nullable=False),
        sa.Column("sequence_number", sa.Integer(), nullable=False),
        sa.Column("content_preview", sa.Text(), nullable=False),
        sa.Column("start_offset", sa.BigInteger(), nullable=False),
        sa.Column("end_offset", sa.BigInteger(), nullable=False),
        sa.Column("similarity", sa.Float(), nullable=False),
        sa.Column("id", sa.UUID(), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False),
        sa.ForeignKeyConstraint(
            ["document_chunk_id"],
            ["document_chunks.id"],
            name=op.f("fk_message_citations_document_chunk_id_document_chunks"),
            ondelete="RESTRICT",
        ),
        sa.ForeignKeyConstraint(
            ["document_id"],
            ["documents.id"],
            name=op.f("fk_message_citations_document_id_documents"),
            ondelete="RESTRICT",
        ),
        sa.ForeignKeyConstraint(
            ["message_id"],
            ["conversation_messages.id"],
            name=op.f("fk_message_citations_message_id_conversation_messages"),
            ondelete="CASCADE",
        ),
        sa.ForeignKeyConstraint(
            ["organization_id"],
            ["organizations.id"],
            name=op.f("fk_message_citations_organization_id_organizations"),
            ondelete="CASCADE",
        ),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_message_citations")),
    )
    op.create_index(op.f("ix_message_citations_organization_id"), "message_citations", ["organization_id"])
    op.create_index(op.f("ix_message_citations_message_id"), "message_citations", ["message_id"])
    op.create_index("ix_message_citations_document_id", "message_citations", ["document_id"])
    op.create_index("ix_message_citations_document_chunk_id", "message_citations", ["document_chunk_id"])
    op.create_index(
        "ix_message_citations_message_number",
        "message_citations",
        ["message_id", "source_number"],
        unique=True,
    )


def downgrade() -> None:
    op.drop_index("ix_message_citations_message_number", table_name="message_citations")
    op.drop_index("ix_message_citations_document_chunk_id", table_name="message_citations")
    op.drop_index("ix_message_citations_document_id", table_name="message_citations")
    op.drop_index(op.f("ix_message_citations_message_id"), table_name="message_citations")
    op.drop_index(op.f("ix_message_citations_organization_id"), table_name="message_citations")
    op.drop_table("message_citations")

    op.drop_index("ix_conversation_messages_reply_unique", table_name="conversation_messages")
    op.drop_index("ix_conversation_messages_active_generation", table_name="conversation_messages")
    op.drop_index("ix_conversation_messages_client_message", table_name="conversation_messages")
    op.drop_index("ix_conversation_messages_conversation_created", table_name="conversation_messages")
    op.drop_index(op.f("ix_conversation_messages_in_reply_to_message_id"), table_name="conversation_messages")
    op.drop_index(op.f("ix_conversation_messages_status"), table_name="conversation_messages")
    op.drop_index(op.f("ix_conversation_messages_user_id"), table_name="conversation_messages")
    op.drop_index(op.f("ix_conversation_messages_conversation_id"), table_name="conversation_messages")
    op.drop_index(op.f("ix_conversation_messages_organization_id"), table_name="conversation_messages")
    op.drop_table("conversation_messages")

    op.drop_index("ix_conversations_organization_status", table_name="conversations")
    op.drop_index("ix_conversations_organization_last_message", table_name="conversations")
    op.drop_index(op.f("ix_conversations_status"), table_name="conversations")
    op.drop_index(op.f("ix_conversations_last_message_at"), table_name="conversations")
    op.drop_index(op.f("ix_conversations_created_by_user_id"), table_name="conversations")
    op.drop_index(op.f("ix_conversations_organization_id"), table_name="conversations")
    op.drop_table("conversations")

    conversation_message_status.drop(op.get_bind(), checkfirst=True)
    conversation_message_role.drop(op.get_bind(), checkfirst=True)
    conversation_status.drop(op.get_bind(), checkfirst=True)
