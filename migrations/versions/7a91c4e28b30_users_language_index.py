"""users.language indeksi

Revision ID: 7a91c4e28b30
Revises: 5d3e91af7c20
Create Date: 2026-09-09 21:30:00.000000

"""

from collections.abc import Sequence

from alembic import op

revision: str = "7a91c4e28b30"
down_revision: str | Sequence[str] | None = "5d3e91af7c20"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.create_index("ix_users_language_blocked", "users", ["language", "is_blocked"])


def downgrade() -> None:
    op.drop_index("ix_users_language_blocked", table_name="users")
