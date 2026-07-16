"""add user auth identity link

Revision ID: 202607120002
Revises: 202607120001
Create Date: 2026-07-12 00:00:02
"""

from collections.abc import Sequence

import sqlalchemy as sa
from sqlalchemy.dialects import postgresql

from alembic import op

revision: str = "202607120002"
down_revision: str | None = "202607120001"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    # Nullable is intentional for existing Phase 2 development records. Fresh
    # authenticated users are linked on first /auth/me call, and a future
    # hardening migration can enforce NOT NULL after backfill.
    op.add_column("users", sa.Column("auth_user_id", postgresql.UUID(as_uuid=True), nullable=True))
    op.create_index(op.f("ix_users_auth_user_id"), "users", ["auth_user_id"], unique=False)
    op.create_unique_constraint(op.f("uq_users_auth_user_id"), "users", ["auth_user_id"])


def downgrade() -> None:
    op.drop_constraint(op.f("uq_users_auth_user_id"), "users", type_="unique")
    op.drop_index(op.f("ix_users_auth_user_id"), table_name="users")
    op.drop_column("users", "auth_user_id")
