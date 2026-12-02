"""Extend canvas ref kinds, agent canvas context types, and run context snapshots.

Revision ID: 20261202_0035
Revises: 20261201_0034
Create Date: 2026-12-02 02:00:00+00:00
"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects import postgresql

revision: str = "20261202_0035"
down_revision: str | Sequence[str] | None = "20261201_0034"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.drop_constraint("ck_workflow_nodes_ref_kind", "workflow_nodes", type_="check")
    op.create_check_constraint(
        "ck_workflow_nodes_ref_kind",
        "workflow_nodes",
        "ref_type IS NULL OR ref_type IN "
        "('project', 'script', 'episode', 'character', 'scene', 'prop', "
        "'shot', 'storyboard', 'media', 'task')",
    )

    op.drop_constraint("ck_agent_session_contexts_type", "agent_session_contexts", type_="check")
    op.create_check_constraint(
        "ck_agent_session_contexts_type",
        "agent_session_contexts",
        "target_type IN ('SCRIPT', 'EPISODE', 'SCENE', 'SHOT', 'STORYBOARD', "
        "'ASSET', 'PROMPT', 'ARTIFACT', 'PRODUCTION_TASK', 'MEDIA', "
        "'CANVAS', 'CANVAS_NODE')",
    )

    op.drop_constraint(
        "ck_agent_invocation_business_links_type",
        "agent_invocation_business_links",
        type_="check",
    )
    op.create_check_constraint(
        "ck_agent_invocation_business_links_type",
        "agent_invocation_business_links",
        "target_type IN ('SCRIPT', 'EPISODE', 'SCENE', 'SHOT', 'STORYBOARD', "
        "'ASSET', 'PROMPT', 'ARTIFACT', 'PRODUCTION_TASK', 'MEDIA', "
        "'VERSION_LOCK', "
        "'REVIEW_DECISION', 'MOTION_PANEL', 'MOTION_SEQUENCE', 'ANIME_DESIGN', "
        "'ANIME_MODEL_SHEET', 'ANIME_STYLE_BIBLE', 'CANVAS', 'CANVAS_NODE', "
        "'STORY_BIBLE_VERSION', 'CHARACTER_BIBLE_VERSION', "
        "'CHARACTER_RELATIONSHIP_VERSION', 'EPISODE_OUTLINE_VERSION', "
        "'SCRIPT_PARSE_DRAFT', 'CONTINUITY_SCAN_DRAFT', "
        "'STRUCTURED_SCRIPT_VERSION', 'CONTINUITY_ISSUE')",
    )

    op.create_table(
        "agent_run_context_snapshots",
        sa.Column("id", postgresql.UUID(as_uuid=True), primary_key=True, nullable=False),
        sa.Column("organization_id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("project_id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("session_id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("run_id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("workspace_type", sa.String(length=40), nullable=False),
        sa.Column("episode_id", postgresql.UUID(as_uuid=True), nullable=True),
        sa.Column("workflow_id", postgresql.UUID(as_uuid=True), nullable=True),
        sa.Column("canvas_revision", sa.Integer(), nullable=True),
        sa.Column("selected_node_ids", postgresql.JSONB(astext_type=sa.Text()), nullable=False),
        sa.Column("selected_node_refs", postgresql.JSONB(astext_type=sa.Text()), nullable=False),
        sa.Column("explicit_contexts", postgresql.JSONB(astext_type=sa.Text()), nullable=False),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            server_default=sa.func.now(),
            nullable=False,
        ),
        sa.CheckConstraint(
            "workspace_type IN ('CANVAS', 'STANDARD_WORKBENCH', 'DIRECTOR', 'AGENT_STUDIO')",
            name="ck_agent_run_context_snapshots_workspace_type",
        ),
        sa.CheckConstraint(
            "canvas_revision IS NULL OR canvas_revision >= 1",
            name="ck_agent_run_context_snapshots_canvas_revision",
        ),
        sa.UniqueConstraint("run_id", name="uq_agent_run_context_snapshots_run"),
        sa.ForeignKeyConstraint(
            ["organization_id", "project_id", "run_id"],
            ["agent_runs.organization_id", "agent_runs.project_id", "agent_runs.id"],
            name="fk_agent_run_context_snapshots_run_scope",
            ondelete="RESTRICT",
        ),
        sa.ForeignKeyConstraint(
            ["organization_id", "project_id", "session_id"],
            ["agent_sessions.organization_id", "agent_sessions.project_id", "agent_sessions.id"],
            name="fk_agent_run_context_snapshots_session_scope",
            ondelete="RESTRICT",
        ),
        sa.ForeignKeyConstraint(
            ["organization_id", "project_id"],
            ["projects.organization_id", "projects.id"],
            name="fk_agent_run_context_snapshots_project_scope",
            ondelete="RESTRICT",
        ),
    )
    op.create_index(
        "ix_agent_run_context_snapshots_project_workflow",
        "agent_run_context_snapshots",
        ["organization_id", "project_id", "workflow_id"],
    )


def downgrade() -> None:
    # Refuse to destroy populated 1A facts or leave rows that the 0034 vocabulary
    # cannot represent. The operator must export/archive facts before an explicit
    # data-removal decision; this downgrade never silently deletes business history.
    bind = op.get_bind()
    blockers = {
        "run_context_snapshots": bind.execute(
            sa.text("SELECT count(*) FROM agent_run_context_snapshots")
        ).scalar_one(),
        "canvas_shot_storyboard_nodes": bind.execute(
            sa.text("SELECT count(*) FROM workflow_nodes WHERE ref_type IN ('shot', 'storyboard')")
        ).scalar_one(),
        "canvas_agent_session_contexts": bind.execute(
            sa.text(
                "SELECT count(*) FROM agent_session_contexts "
                "WHERE target_type IN ('CANVAS', 'CANVAS_NODE', 'MEDIA')"
            )
        ).scalar_one(),
        "canvas_media_business_links": bind.execute(
            sa.text(
                "SELECT count(*) FROM agent_invocation_business_links "
                "WHERE target_type IN ('CANVAS', 'MEDIA')"
            )
        ).scalar_one(),
    }
    populated = {key: value for key, value in blockers.items() if value}
    if populated:
        details = ", ".join(f"{key}={value}" for key, value in populated.items())
        raise RuntimeError(
            "Canvas Agent V1 downgrade blocked because 0035-era data is still in use "
            f"({details}). Preserve/export these facts and make an explicit data "
            "disposition before downgrading; no rows were deleted."
        )

    op.drop_index(
        "ix_agent_run_context_snapshots_project_workflow",
        table_name="agent_run_context_snapshots",
    )
    op.drop_table("agent_run_context_snapshots")

    op.drop_constraint(
        "ck_agent_invocation_business_links_type",
        "agent_invocation_business_links",
        type_="check",
    )
    op.create_check_constraint(
        "ck_agent_invocation_business_links_type",
        "agent_invocation_business_links",
        "target_type IN ('SCRIPT', 'EPISODE', 'SCENE', 'SHOT', 'STORYBOARD', "
        "'ASSET', 'PROMPT', 'ARTIFACT', 'PRODUCTION_TASK', 'VERSION_LOCK', "
        "'REVIEW_DECISION', 'MOTION_PANEL', 'MOTION_SEQUENCE', 'ANIME_DESIGN', "
        "'ANIME_MODEL_SHEET', 'ANIME_STYLE_BIBLE', 'CANVAS_NODE', "
        "'STORY_BIBLE_VERSION', 'CHARACTER_BIBLE_VERSION', "
        "'CHARACTER_RELATIONSHIP_VERSION', 'EPISODE_OUTLINE_VERSION', "
        "'SCRIPT_PARSE_DRAFT', 'CONTINUITY_SCAN_DRAFT', "
        "'STRUCTURED_SCRIPT_VERSION', 'CONTINUITY_ISSUE')",
    )

    op.drop_constraint("ck_agent_session_contexts_type", "agent_session_contexts", type_="check")
    op.create_check_constraint(
        "ck_agent_session_contexts_type",
        "agent_session_contexts",
        "target_type IN ('SCRIPT', 'EPISODE', 'SCENE', 'SHOT', 'STORYBOARD', "
        "'ASSET', 'PROMPT', 'ARTIFACT', 'PRODUCTION_TASK')",
    )

    op.drop_constraint("ck_workflow_nodes_ref_kind", "workflow_nodes", type_="check")
    op.create_check_constraint(
        "ck_workflow_nodes_ref_kind",
        "workflow_nodes",
        "ref_type IS NULL OR ref_type IN "
        "('project', 'script', 'episode', 'character', 'scene', 'prop', 'media', 'task')",
    )
