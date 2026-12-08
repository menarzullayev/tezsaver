"""paid copy in media_cache

Revision ID: a3f1c9d20e47
Revises: ed1df8f5ff88
Create Date: 2026-09-06 00:20:00.000000

"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

# revision identifiers, used by Alembic.
revision: str = "a3f1c9d20e47"
down_revision: str | Sequence[str] | None = "ed1df8f5ff88"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    """Upgrade schema."""
    # Stars evaziga sotilgan nusxa alohida yozuv bo'ladi: bir xil video bepul
    # keshda ham, pullik keshda ham yashashi mumkin, shuning uchun `is_paid`
    # identifikatorga kiradi. Mavjud qatorlar bepul (`0`).
    #
    # SQLite cheklovlarni ALTER qila olmaydi — batch rejimi ishlatiladi.
    # `media_cache` ga hech qanday tashqi kalit bog'lanmagan, ya'ni jadvalni
    # qayta qurish bolalarni yo'qotmaydi.
    with op.batch_alter_table("media_cache", schema=None) as batch:
        batch.add_column(sa.Column("is_paid", sa.Boolean(), nullable=False, server_default="0"))
        batch.drop_constraint("media_cache_identity", type_="unique")
        batch.create_unique_constraint(
            "media_cache_identity",
            ["platform", "media_id", "quality", "item_index", "is_paid"],
        )


def downgrade() -> None:
    """Downgrade schema."""
    # Pullik nusxalar o'chiriladi: ularsiz cheklov qayta qurilganda bir xil
    # (platforma, media, sifat) juftligi ikki marta uchrab, migratsiya
    # yiqilardi.
    # Bool ustun: `= 1` PostgreSQL'da `boolean = integer` xatosi beradi (0008.43).
    op.execute(sa.text("DELETE FROM media_cache WHERE is_paid"))
    with op.batch_alter_table("media_cache", schema=None) as batch:
        batch.drop_constraint("media_cache_identity", type_="unique")
        batch.create_unique_constraint(
            "media_cache_identity", ["platform", "media_id", "quality", "item_index"]
        )
        batch.drop_column("is_paid")
