"""Correct Seedream 5.0 Pro text rendering capability.

Revision ID: 20261130_0027
Revises: 20261130_0026
Create Date: 2026-12-01 01:40:00.000000
"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = "20261130_0027"
down_revision: str | None = "20261130_0026"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.execute(
        sa.text(
            """
            UPDATE media_provider_models
            SET capability_snapshot = jsonb_set(
                    capability_snapshot,
                    '{supports_text_rendering}',
                    'true'::jsonb,
                    true
                ),
                updated_at = now()
            WHERE provider_key = 'ark'
              AND model_key = 'doubao-seedream-5.0-pro'
            """
        )
    )


def downgrade() -> None:
    op.execute(
        sa.text(
            """
            UPDATE media_provider_models
            SET capability_snapshot = jsonb_set(
                    capability_snapshot,
                    '{supports_text_rendering}',
                    'false'::jsonb,
                    true
                ),
                updated_at = now()
            WHERE provider_key = 'ark'
              AND model_key = 'doubao-seedream-5.0-pro'
            """
        )
    )
