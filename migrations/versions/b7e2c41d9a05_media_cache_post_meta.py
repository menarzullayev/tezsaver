"""media_cache: Instagram post matni, layk va izohlar, mualliflar

Caption endi Instagram post matnini to'liq beradi, ostida layklar, izohlar
va collab mualliflari. Kesh bu maydonlarni saqlamasa, ikkinchi so'rovchi
postni matnsiz va "Video by ..." sarlavhasi bilan olardi — xuddi
`uploader_id` saqlanmagan paytdagi `@jawed` / `jawed` farqi kabi.

Hammasi ixtiyoriy: boshqa platformalarda va eski yozuvlarda bo'sh.

Revision ID: b7e2c41d9a05
Revises: 375734388a6b
Create Date: 2026-09-11 11:30:00.000000

"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = "b7e2c41d9a05"
down_revision: str | Sequence[str] | None = "375734388a6b"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.add_column("media_cache", sa.Column("description", sa.Text(), nullable=True))
    op.add_column("media_cache", sa.Column("like_count", sa.BigInteger(), nullable=True))
    op.add_column("media_cache", sa.Column("comment_count", sa.BigInteger(), nullable=True))
    op.add_column("media_cache", sa.Column("authors", sa.Text(), nullable=True))


def downgrade() -> None:
    for column in ("authors", "comment_count", "like_count", "description"):
        op.drop_column("media_cache", column)
