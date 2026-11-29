"""Add the last accepted workflow save request digest.

Revision ID: 20261129_0004
Revises: 20261129_0003
Create Date: 2026-11-29
"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = "20261129_0004"
down_revision: str | None = "20261129_0003"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.add_column(
        "workflows",
        sa.Column("last_save_request_digest", sa.String(length=64), nullable=True),
    )


def downgrade() -> None:
    op.drop_column("workflows", "last_save_request_digest")
