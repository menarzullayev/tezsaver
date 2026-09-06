"""payment is_subscription

Revision ID: f7d2a4c86b19
Revises: e6c9d3f52a71
Create Date: 2026-09-06 23:40:00.000000

"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

# revision identifiers, used by Alembic.
revision: str = "f7d2a4c86b19"
down_revision: str | Sequence[str] | None = "e6c9d3f52a71"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    """Upgrade schema."""
    # Mavjud qatorlar bir martalik to'lovlar — `server_default` shuni beradi.
    op.add_column(
        "payments",
        sa.Column("is_subscription", sa.Boolean(), nullable=False, server_default="0"),
    )


def downgrade() -> None:
    """Downgrade schema."""
    op.drop_column("payments", "is_subscription")
