"""Add structured script rewrite drafts.

Revision ID: 20261130_0023
Revises: 20261130_0022
Create Date: 2026-11-30 17:00:00.000000
"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects import postgresql

revision: str = "20261130_0023"
down_revision: str | None = "20261130_0022"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.create_table(
        "structured_script_rewrite_drafts",
        sa.Column("id", sa.UUID(), nullable=False),
        sa.Column("organization_id", sa.UUID(), nullable=False),
        sa.Column("project_id", sa.UUID(), nullable=False),
        sa.Column("episode_id", sa.UUID(), nullable=False),
        sa.Column("source_structured_script_version_id", sa.UUID(), nullable=False),
        sa.Column("target_type", sa.String(length=30), nullable=False),
        sa.Column("target_id", sa.UUID(), nullable=False),
        sa.Column("instruction", sa.Text(), nullable=False),
        sa.Column("status", sa.String(length=20), nullable=False),
        sa.Column("summary", sa.Text(), nullable=False),
        sa.Column("scene_heading", sa.String(length=240), nullable=True),
        sa.Column("patches", postgresql.JSONB(astext_type=sa.Text()), nullable=False),
        sa.Column("impact_summary", postgresql.JSONB(astext_type=sa.Text()), nullable=False),
        sa.Column("source_digest", sa.String(length=64), nullable=False),
        sa.Column("request_digest", sa.String(length=64), nullable=False),
        sa.Column("idempotency_key", sa.String(length=120), nullable=False),
        sa.Column("model_name", sa.String(length=120), nullable=False),
        sa.Column("input_tokens", sa.Integer(), nullable=False),
        sa.Column("output_tokens", sa.Integer(), nullable=False),
        sa.Column("duration_ms", sa.Integer(), nullable=False),
        sa.Column("confirmed_version_id", sa.UUID(), nullable=True),
        sa.Column("created_by", sa.String(length=120), nullable=False),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.Column("confirmed_at", sa.DateTime(timezone=True), nullable=True),
        sa.CheckConstraint(
            "status IN ('DRAFT', 'CONFIRMED', 'REJECTED')",
            name="ck_structured_script_rewrite_drafts_status",
        ),
        sa.CheckConstraint(
            "target_type IN ('SCENE', 'CHARACTER', 'DIALOGUE')",
            name="ck_structured_script_rewrite_drafts_target_type",
        ),
        sa.CheckConstraint(
            "source_digest ~ '^[0-9a-f]{64}$'",
            name="ck_structured_script_rewrite_drafts_source_digest",
        ),
        sa.CheckConstraint(
            "request_digest ~ '^[0-9a-f]{64}$'",
            name="ck_structured_script_rewrite_drafts_request_digest",
        ),
        sa.ForeignKeyConstraint(
            ["organization_id", "project_id", "episode_id"],
            ["episodes.organization_id", "episodes.project_id", "episodes.id"],
            name="fk_structured_script_rewrite_drafts_episode_scope",
            ondelete="RESTRICT",
        ),
        sa.ForeignKeyConstraint(
            ["organization_id", "project_id", "source_structured_script_version_id"],
            [
                "structured_script_versions.organization_id",
                "structured_script_versions.project_id",
                "structured_script_versions.id",
            ],
            name="fk_structured_script_rewrite_drafts_source_scope",
            ondelete="RESTRICT",
        ),
        sa.ForeignKeyConstraint(
            ["organization_id", "project_id"],
            ["projects.organization_id", "projects.id"],
            name="fk_structured_script_rewrite_drafts_project_scope",
            ondelete="RESTRICT",
        ),
        sa.ForeignKeyConstraint(
            ["organization_id", "project_id", "confirmed_version_id"],
            [
                "structured_script_versions.organization_id",
                "structured_script_versions.project_id",
                "structured_script_versions.id",
            ],
            name="fk_structured_script_rewrite_drafts_confirmed_version_scope",
            ondelete="RESTRICT",
        ),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint(
            "organization_id",
            "project_id",
            "id",
            name="uq_structured_script_rewrite_drafts_scope_id",
        ),
        sa.UniqueConstraint(
            "project_id",
            "idempotency_key",
            name="uq_structured_script_rewrite_drafts_idempotency",
        ),
    )
    op.create_index(
        "ix_structured_script_rewrite_drafts_project_created",
        "structured_script_rewrite_drafts",
        ["organization_id", "project_id", "created_at"],
        unique=False,
    )


def downgrade() -> None:
    op.drop_index(
        "ix_structured_script_rewrite_drafts_project_created",
        table_name="structured_script_rewrite_drafts",
    )
    op.drop_table("structured_script_rewrite_drafts")
