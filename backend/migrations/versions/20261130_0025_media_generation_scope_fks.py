"""Add composite prompt and event attempt scope foreign keys.

Revision ID: 20261130_0025
Revises: 20261130_0024
Create Date: 2026-11-30 23:10:00.000000
"""

from collections.abc import Sequence

from alembic import op

revision: str = "20261130_0025"
down_revision: str | None = "20261130_0024"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.create_foreign_key(
        "fk_media_generation_jobs_prompt_scope",
        "media_generation_jobs",
        "prompts",
        ["organization_id", "project_id", "prompt_id"],
        ["organization_id", "project_id", "id"],
        ondelete="RESTRICT",
    )
    op.create_foreign_key(
        "fk_media_generation_events_attempt_scope",
        "media_generation_events",
        "media_generation_attempts",
        ["organization_id", "project_id", "attempt_id"],
        ["organization_id", "project_id", "id"],
        ondelete="RESTRICT",
    )


def downgrade() -> None:
    op.drop_constraint(
        "fk_media_generation_events_attempt_scope",
        "media_generation_events",
        type_="foreignkey",
    )
    op.drop_constraint(
        "fk_media_generation_jobs_prompt_scope",
        "media_generation_jobs",
        type_="foreignkey",
    )
