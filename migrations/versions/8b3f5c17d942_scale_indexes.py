"""miqyos indekslari: downloads(status, created_at), deliveries(created_at)

2026-09-10 miqyos o'lchovidan (docs/10-operations/miqyos.md).

`downloads` da `created_at` hech bir indeksda yo'q edi, `status` esa
qatorlarning ~95% iga mos keladi — ya'ni `/stats` dagi «bugungi» va
«haftalik» sanoqlar butun jadvalni skan qilardi. 30M qatorda o'lchandi:
`downloads_today` **28 674 → 59 ms** (486 barobar).

`broadcast_deliveries` da esa `created_at` bo'yicha indeks yo'qligi
tozalashning o'zini to'liq skanga aylantirardi.

Revision ID: 8b3f5c17d942
Revises: 7a91c4e28b30
Create Date: 2026-09-10 06:10:00.000000

"""

from collections.abc import Sequence

from alembic import op

revision: str = "8b3f5c17d942"
down_revision: str | Sequence[str] | None = "7a91c4e28b30"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.create_index("ix_downloads_status_created", "downloads", ["status", "created_at"])
    op.create_index("ix_broadcast_deliveries_created", "broadcast_deliveries", ["created_at"])


def downgrade() -> None:
    op.drop_index("ix_broadcast_deliveries_created", table_name="broadcast_deliveries")
    op.drop_index("ix_downloads_status_created", table_name="downloads")
