"""Add agent production context and invocation business links.

Revision ID: 20261130_0018
Revises: 20261130_0017
Create Date: 2026-11-30 12:20:00.000000
"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects import postgresql

revision: str = "20261130_0018"
down_revision: str | None = "20261130_0017"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None

UUID = postgresql.UUID(as_uuid=True)


def upgrade() -> None:
    op.add_column(
        "agent_sessions",
        sa.Column(
            "production_type",
            sa.String(length=30),
            server_default="UNSPECIFIED",
            nullable=False,
        ),
    )
    op.add_column(
        "agent_sessions",
        sa.Column(
            "generation_route",
            sa.String(length=30),
            server_default="UNSPECIFIED",
            nullable=False,
        ),
    )
    op.add_column(
        "agent_sessions",
        sa.Column(
            "capability_status",
            sa.String(length=30),
            server_default="UNAVAILABLE",
            nullable=False,
        ),
    )
    op.create_check_constraint(
        "ck_agent_sessions_production_type",
        "agent_sessions",
        "production_type IN ('LIVE_ACTION', 'ANIME_2D', 'ANIME_3D', 'MOTION_COMIC', 'UNSPECIFIED')",
    )
    op.create_check_constraint(
        "ck_agent_sessions_generation_route",
        "agent_sessions",
        "generation_route IN ('UNSPECIFIED', 'STORYBOARD', 'REFERENCE_VIDEO')",
    )
    op.create_check_constraint(
        "ck_agent_sessions_capability_status",
        "agent_sessions",
        "capability_status IN ('READY', 'SCHEMA_ONLY', 'UNAVAILABLE')",
    )
    op.create_unique_constraint(
        "uq_agent_sessions_organization_project_id",
        "agent_sessions",
        ["organization_id", "project_id", "id"],
    )
    op.create_unique_constraint(
        "uq_agent_tool_invocations_organization_project_id",
        "agent_tool_invocations",
        ["organization_id", "project_id", "id"],
    )

    op.create_table(
        "agent_session_contexts",
        sa.Column("id", UUID, nullable=False),
        sa.Column("organization_id", UUID, nullable=False),
        sa.Column("project_id", UUID, nullable=False),
        sa.Column("session_id", UUID, nullable=False),
        sa.Column("target_type", sa.String(length=30), nullable=False),
        sa.Column("target_id", UUID, nullable=False),
        sa.Column("target_version_id", UUID, nullable=True),
        sa.Column("role", sa.String(length=20), nullable=False),
        sa.Column("ordinal", sa.Integer(), nullable=False),
        sa.Column("label", sa.String(length=240), nullable=False),
        sa.Column("route", sa.String(length=500), nullable=False),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            server_default=sa.func.now(),
            nullable=False,
        ),
        sa.CheckConstraint(
            "target_type IN ('SCRIPT', 'EPISODE', 'SCENE', 'SHOT', 'STORYBOARD', "
            "'ASSET', 'PROMPT', 'ARTIFACT', 'PRODUCTION_TASK')",
            name="ck_agent_session_contexts_type",
        ),
        sa.CheckConstraint(
            "role IN ('PRIMARY', 'REFERENCE')",
            name="ck_agent_session_contexts_role",
        ),
        sa.CheckConstraint("ordinal >= 0", name="ck_agent_session_contexts_ordinal"),
        sa.ForeignKeyConstraint(
            ["organization_id", "project_id", "session_id"],
            [
                "agent_sessions.organization_id",
                "agent_sessions.project_id",
                "agent_sessions.id",
            ],
            name="fk_agent_session_contexts_session_scope",
            ondelete="RESTRICT",
        ),
        sa.ForeignKeyConstraint(
            ["organization_id", "project_id"],
            ["projects.organization_id", "projects.id"],
            name="fk_agent_session_contexts_project_scope",
            ondelete="RESTRICT",
        ),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint(
            "session_id",
            "target_type",
            "target_id",
            "role",
            name="uq_agent_session_contexts_target",
        ),
    )
    op.create_index(
        "ix_agent_session_contexts_session",
        "agent_session_contexts",
        ["session_id", "ordinal"],
    )

    op.create_table(
        "agent_invocation_business_links",
        sa.Column("id", UUID, nullable=False),
        sa.Column("organization_id", UUID, nullable=False),
        sa.Column("project_id", UUID, nullable=False),
        sa.Column("run_id", UUID, nullable=False),
        sa.Column("invocation_id", UUID, nullable=False),
        sa.Column("target_type", sa.String(length=30), nullable=False),
        sa.Column("target_id", UUID, nullable=False),
        sa.Column("target_version_id", UUID, nullable=True),
        sa.Column("action", sa.String(length=20), nullable=False),
        sa.Column("label", sa.String(length=240), nullable=False),
        sa.Column("route", sa.String(length=500), nullable=False),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            server_default=sa.func.now(),
            nullable=False,
        ),
        sa.CheckConstraint(
            "target_type IN ('SCRIPT', 'EPISODE', 'SCENE', 'SHOT', 'STORYBOARD', "
            "'ASSET', 'PROMPT', 'ARTIFACT', 'PRODUCTION_TASK', 'VERSION_LOCK', "
            "'REVIEW_DECISION', 'MOTION_PANEL', 'ANIME_DESIGN', "
            "'ANIME_MODEL_SHEET', 'ANIME_STYLE_BIBLE', 'CANVAS_NODE')",
            name="ck_agent_invocation_business_links_type",
        ),
        sa.CheckConstraint(
            "action IN ('CREATED', 'UPDATED', 'REFERENCED')",
            name="ck_agent_invocation_business_links_action",
        ),
        sa.ForeignKeyConstraint(
            ["organization_id", "project_id", "invocation_id"],
            [
                "agent_tool_invocations.organization_id",
                "agent_tool_invocations.project_id",
                "agent_tool_invocations.id",
            ],
            name="fk_agent_invocation_business_links_invocation_scope",
            ondelete="RESTRICT",
        ),
        sa.ForeignKeyConstraint(
            ["organization_id", "project_id"],
            ["projects.organization_id", "projects.id"],
            name="fk_agent_invocation_business_links_project_scope",
            ondelete="RESTRICT",
        ),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint(
            "invocation_id",
            "target_type",
            "target_id",
            "target_version_id",
            "action",
            name="uq_agent_invocation_business_links_target",
        ),
    )
    op.create_index(
        "ix_agent_invocation_business_links_run",
        "agent_invocation_business_links",
        ["run_id", "created_at"],
    )


def downgrade() -> None:
    op.drop_index(
        "ix_agent_invocation_business_links_run",
        table_name="agent_invocation_business_links",
    )
    op.drop_table("agent_invocation_business_links")
    op.drop_index(
        "ix_agent_session_contexts_session",
        table_name="agent_session_contexts",
    )
    op.drop_table("agent_session_contexts")
    op.drop_constraint(
        "uq_agent_tool_invocations_organization_project_id",
        "agent_tool_invocations",
        type_="unique",
    )
    op.drop_constraint(
        "uq_agent_sessions_organization_project_id",
        "agent_sessions",
        type_="unique",
    )
    op.drop_constraint(
        "ck_agent_sessions_capability_status",
        "agent_sessions",
        type_="check",
    )
    op.drop_constraint(
        "ck_agent_sessions_generation_route",
        "agent_sessions",
        type_="check",
    )
    op.drop_constraint(
        "ck_agent_sessions_production_type",
        "agent_sessions",
        type_="check",
    )
    op.drop_column("agent_sessions", "capability_status")
    op.drop_column("agent_sessions", "generation_route")
    op.drop_column("agent_sessions", "production_type")
