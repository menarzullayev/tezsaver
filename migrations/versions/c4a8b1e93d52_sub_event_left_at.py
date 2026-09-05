"""sub_event left_at

Revision ID: c4a8b1e93d52
Revises: b7d2e4c81f36
Create Date: 2026-09-06 01:00:00.000000

"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

# revision identifiers, used by Alembic.
revision: str = "c4a8b1e93d52"
down_revision: str | Sequence[str] | None = "b7d2e4c81f36"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    """Upgrade schema."""
    # Mavjud yozuvlar uchun `NULL`: ular hozir ham obuna deb hisoblanadi.
    # Chiqib ketganini bilishning imkoni yo'q — `chat_member` yangilanishi
    # shu paytgacha tinglanmagan.
    op.add_column("sub_events", sa.Column("left_at", sa.DateTime(timezone=True), nullable=True))


def downgrade() -> None:
    """Downgrade schema."""
    op.drop_column("sub_events", "left_at")
