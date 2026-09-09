"""media_cache.uploader_id

Revision ID: 5d3e91af7c20
Revises: 4c2c34c2423a
Create Date: 2026-09-09 15:20:00.000000

"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = "5d3e91af7c20"
down_revision: str | Sequence[str] | None = "4c2c34c2423a"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.add_column("media_cache", sa.Column("uploader_id", sa.String(length=255), nullable=True))


def downgrade() -> None:
    op.drop_column("media_cache", "uploader_id")
