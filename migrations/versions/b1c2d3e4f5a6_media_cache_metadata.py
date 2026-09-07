"""media_cache metadata columns

Revision ID: b1c2d3e4f5a6
Revises: a8b3c4d5e6f7
Create Date: 2026-09-07 15:30:00.000000

"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = "b1c2d3e4f5a6"
down_revision: str | Sequence[str] | None = "a8b3c4d5e6f7"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.add_column("media_cache", sa.Column("uploader", sa.String(length=255), nullable=True))
    op.add_column("media_cache", sa.Column("thumbnail_url", sa.Text(), nullable=True))
    op.add_column("media_cache", sa.Column("view_count", sa.BigInteger(), nullable=True))


def downgrade() -> None:
    op.drop_column("media_cache", "view_count")
    op.drop_column("media_cache", "thumbnail_url")
    op.drop_column("media_cache", "uploader")
