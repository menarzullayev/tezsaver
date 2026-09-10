"""downloads.error_detail: nosozlikning xom sababi

`error_key` foydalanuvchiga ko'rsatiladigan TOIFA, sabab emas. 2026-09-10
jonli bazada 20 ta nosozlikning 14 tasi `error.extract_failed` edi —
ya'ni "yt-dlp naqshlarimizga tushmagan xato berdi" — va nega ekanini
hech kim bila olmasdi.

Ustun 500 belgi: yt-dlp xabarlari qisqa, uzunroq matn esa qidiruvga
yordam bermaydi. Qiymat yozilishidan oldin maxfiy so'zlar bo'yicha
tozalanadi (`_error_detail`), chunki xatoda to'liq URL yoki cookie
bo'lishi mumkin.

Revision ID: 375734388a6b
Revises: 9c4e7a2b16f3
Create Date: 2026-09-10 22:40:00.000000

"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = "375734388a6b"
down_revision: str | Sequence[str] | None = "9c4e7a2b16f3"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.add_column("downloads", sa.Column("error_detail", sa.String(length=500), nullable=True))


def downgrade() -> None:
    op.drop_column("downloads", "error_detail")
