"""Add thin per-user project continuation state.

Revision ID: 20261201_0029
Revises: 20261201_0028
Create Date: 2026-12-01 09:00:00.000000
"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects import postgresql

revision: str = "20261201_0029"
down_revision: str | None = "20261201_0028"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.create_unique_constraint(
        "uq_workflows_scope_id",
        "workflows",
        ["organization_id", "project_id", "id"],
    )
    op.create_table(
        "project_workspace_states",
        sa.Column("id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("organization_id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("project_id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("user_ref", sa.String(length=120), nullable=False),
        sa.Column(
            "workspace_mode",
            sa.String(length=30),
            server_default=sa.text("'STANDARD_WORKBENCH'"),
            nullable=False,
        ),
        sa.Column("current_script_id", postgresql.UUID(as_uuid=True), nullable=True),
        sa.Column("current_episode_id", postgresql.UUID(as_uuid=True), nullable=True),
        sa.Column("current_asset_id", postgresql.UUID(as_uuid=True), nullable=True),
        sa.Column("current_storyboard_id", postgresql.UUID(as_uuid=True), nullable=True),
        sa.Column("current_shot_id", postgresql.UUID(as_uuid=True), nullable=True),
        sa.Column("current_workflow_id", postgresql.UUID(as_uuid=True), nullable=True),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.Column(
            "updated_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.CheckConstraint(
            "workspace_mode IN ('OVERVIEW', 'AI_DIRECTOR', 'STANDARD_WORKBENCH', 'CANVAS')",
            name="ck_project_workspace_states_mode",
        ),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint(
            "organization_id",
            "project_id",
            "id",
            name="uq_project_workspace_states_scope_id",
        ),
        sa.UniqueConstraint(
            "organization_id",
            "project_id",
            "user_ref",
            name="uq_project_workspace_states_user",
        ),
        sa.ForeignKeyConstraint(
            ["organization_id", "project_id"],
            ["projects.organization_id", "projects.id"],
            name="fk_project_workspace_states_project_scope",
            ondelete="CASCADE",
        ),
        sa.ForeignKeyConstraint(
            ["organization_id", "project_id", "current_script_id"],
            ["scripts.organization_id", "scripts.project_id", "scripts.id"],
            name="fk_project_workspace_states_script_scope",
            ondelete="RESTRICT",
        ),
        sa.ForeignKeyConstraint(
            ["organization_id", "project_id", "current_episode_id"],
            ["episodes.organization_id", "episodes.project_id", "episodes.id"],
            name="fk_project_workspace_states_episode_scope",
            ondelete="RESTRICT",
        ),
        sa.ForeignKeyConstraint(
            ["organization_id", "project_id", "current_asset_id"],
            ["assets.organization_id", "assets.project_id", "assets.id"],
            name="fk_project_workspace_states_asset_scope",
            ondelete="RESTRICT",
        ),
        sa.ForeignKeyConstraint(
            ["organization_id", "project_id", "current_storyboard_id"],
            [
                "storyboards.organization_id",
                "storyboards.project_id",
                "storyboards.id",
            ],
            name="fk_project_workspace_states_storyboard_scope",
            ondelete="RESTRICT",
        ),
        sa.ForeignKeyConstraint(
            ["organization_id", "project_id", "current_shot_id"],
            ["shots.organization_id", "shots.project_id", "shots.id"],
            name="fk_project_workspace_states_shot_scope",
            ondelete="RESTRICT",
        ),
        sa.ForeignKeyConstraint(
            ["organization_id", "project_id", "current_workflow_id"],
            ["workflows.organization_id", "workflows.project_id", "workflows.id"],
            name="fk_project_workspace_states_workflow_scope",
            ondelete="RESTRICT",
        ),
    )
    op.create_index(
        "ix_project_workspace_states_project_user",
        "project_workspace_states",
        ["organization_id", "project_id", "user_ref"],
    )


def downgrade() -> None:
    op.drop_index(
        "ix_project_workspace_states_project_user",
        table_name="project_workspace_states",
    )
    op.drop_table("project_workspace_states")
    op.drop_constraint("uq_workflows_scope_id", "workflows", type_="unique")
