"""enable pgvector extension

Revision ID: 202607110001
Revises:
Create Date: 2026-07-11 00:00:01
"""

from collections.abc import Sequence

from alembic import op

revision: str = "202607110001"
down_revision: str | None = None
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    # Supabase supports pgvector; future embedding columns will depend on this extension.
    op.execute("CREATE EXTENSION IF NOT EXISTS vector")


def downgrade() -> None:
    # Keep this conservative: dropping vector can break embedding tables or
    # Supabase/project objects outside this migration's direct ownership.
    pass
