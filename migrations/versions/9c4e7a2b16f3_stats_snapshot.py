"""stats_snapshot: admin paneli raqamlarining oldindan hisoblangan nusxasi

2026-09-10 miqyos o'lchovidan (docs/10-operations/miqyos.md). Panel
o'n uchta yig'ma so'rov bajaradi; 30M yuklashda ular birgalikda 133
soniya olardi, ya'ni Telegram callback javobini kutmasdan uzardi.
Endi raqamlarni kunlik tozalash taymeri hisoblab shu jadvalga yozadi,
panel esa tayyor qiymatni o'qiydi (o'lchandi: 0.2 ms).

Revision ID: 9c4e7a2b16f3
Revises: 8b3f5c17d942
Create Date: 2026-09-10 06:40:00.000000

"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = "9c4e7a2b16f3"
down_revision: str | Sequence[str] | None = "8b3f5c17d942"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.create_table(
        "stats_snapshot",
        sa.Column("id", sa.BigInteger().with_variant(sa.Integer, "sqlite"), nullable=False),
        sa.Column("payload", sa.JSON(), nullable=False),
        sa.Column("computed_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("compute_seconds", sa.Float(), nullable=False),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            server_default=sa.func.now(),
            nullable=False,
        ),
        sa.Column(
            "updated_at",
            sa.DateTime(timezone=True),
            server_default=sa.func.now(),
            nullable=False,
        ),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_stats_snapshot")),
    )


def downgrade() -> None:
    op.drop_table("stats_snapshot")
