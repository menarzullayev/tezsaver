"""users.client_language

Revision ID: 4c2c34c2423a
Revises: b1c2d3e4f5a6
Create Date: 2026-09-09 02:46:46.199397

"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = "4c2c34c2423a"
down_revision: str | Sequence[str] | None = "b1c2d3e4f5a6"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.add_column("users", sa.Column("client_language", sa.String(length=16), nullable=True))


def downgrade() -> None:
    op.drop_column("users", "client_language")
