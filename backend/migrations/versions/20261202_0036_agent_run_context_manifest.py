"""Persist the complete immutable Agent Run context manifest.

Revision ID: 20261202_0036
Revises: 20261202_0035
Create Date: 2026-12-02 15:30:00+08:00
"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects import postgresql

revision: str = "20261202_0036"
down_revision: str | Sequence[str] | None = "20261202_0035"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    # Some development databases were already stamped at 0035 before the final
    # Canvas/Media vocabulary was added to its check constraints. Reassert the
    # complete 1A vocabulary here so upgrading an existing database is safe.
    op.drop_constraint(
        "ck_agent_session_contexts_type",
        "agent_session_contexts",
        type_="check",
    )
    op.create_check_constraint(
        "ck_agent_session_contexts_type",
        "agent_session_contexts",
        "target_type IN ('SCRIPT', 'EPISODE', 'SCENE', 'SHOT', 'STORYBOARD', "
        "'ASSET', 'PROMPT', 'ARTIFACT', 'PRODUCTION_TASK', 'MEDIA', "
        "'CANVAS', 'CANVAS_NODE')",
    )
    op.add_column(
        "agent_run_context_snapshots",
        sa.Column(
            "context_manifest",
            postgresql.JSONB(astext_type=sa.Text()),
            server_default=sa.text("'{}'::jsonb"),
            nullable=False,
        ),
    )
    op.create_check_constraint(
        "ck_agent_run_context_snapshots_context_manifest_object",
        "agent_run_context_snapshots",
        "jsonb_typeof(context_manifest) = 'object'",
    )


def downgrade() -> None:
    op.drop_constraint(
        "ck_agent_run_context_snapshots_context_manifest_object",
        "agent_run_context_snapshots",
        type_="check",
    )
    op.drop_column("agent_run_context_snapshots", "context_manifest")
