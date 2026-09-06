"""referrals

Revision ID: d5e7a2b41c98
Revises: c4a8b1e93d52
Create Date: 2026-09-06 21:20:00.000000

"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

# revision identifiers, used by Alembic.
revision: str = "d5e7a2b41c98"
down_revision: str | Sequence[str] | None = "c4a8b1e93d52"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    """Upgrade schema."""
    # `SET NULL`: taklif qilgan odam o'chirilsa, taklif qilinganlar
    # yo'qolmasligi kerak — ular mustaqil foydalanuvchilar.
    #
    # FK faqat SQLite'dan tashqarida: SQLite `ALTER TABLE` bilan constraint
    # qo'sha olmaydi, `batch_alter_table` esa `users` ni DROP+RENAME bilan
    # qayta quradi va CASCADE bola qatorlarni o'chirib yuboradi. SQLite bu
    # yerda faqat testda ishlatiladi, ishlab chiqarish MySQL'da.
    op.add_column("users", sa.Column("invited_by", sa.BigInteger(), nullable=True))
    op.create_index("ix_users_invited_by", "users", ["invited_by"])
    if op.get_bind().dialect.name != "sqlite":
        op.create_foreign_key(
            "fk_users_invited_by", "users", "users", ["invited_by"], ["id"], ondelete="SET NULL"
        )


def downgrade() -> None:
    """Downgrade schema."""
    if op.get_bind().dialect.name != "sqlite":
        op.drop_constraint("fk_users_invited_by", "users", type_="foreignkey")
    op.drop_index("ix_users_invited_by", table_name="users")
    op.drop_column("users", "invited_by")
