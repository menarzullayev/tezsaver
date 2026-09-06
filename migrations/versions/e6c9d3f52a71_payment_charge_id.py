"""payment charge_id

Revision ID: e6c9d3f52a71
Revises: d5e7a2b41c98
Create Date: 2026-09-06 22:40:00.000000

"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

# revision identifiers, used by Alembic.
revision: str = "e6c9d3f52a71"
down_revision: str | Sequence[str] | None = "d5e7a2b41c98"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    """Upgrade schema."""
    op.add_column("payments", sa.Column("charge_id", sa.String(length=128), nullable=True))
    op.create_index("ix_payments_charge_id", "payments", ["charge_id"])


def downgrade() -> None:
    """Downgrade schema."""
    op.drop_index("ix_payments_charge_id", table_name="payments")
    op.drop_column("payments", "charge_id")
