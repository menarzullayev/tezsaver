"""auto approve join requests

Revision ID: b7d2e4c81f36
Revises: a3f1c9d20e47
Create Date: 2026-09-06 00:40:00.000000

"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

# revision identifiers, used by Alembic.
revision: str = "b7d2e4c81f36"
down_revision: str | Sequence[str] | None = "a3f1c9d20e47"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    """Upgrade schema."""
    # Mavjud kanallar uchun `1`: ular oddiy rejimda ishlagan, ya'ni bayroq
    # ularning xatti-harakatini o'zgartirmaydi — join-request'siz kanalda
    # tasdiqlaydigan narsa yo'q.
    op.add_column(
        "sponsor_channels",
        sa.Column("auto_approve", sa.Boolean(), nullable=False, server_default="1"),
    )


def downgrade() -> None:
    """Downgrade schema."""
    op.drop_column("sponsor_channels", "auto_approve")
