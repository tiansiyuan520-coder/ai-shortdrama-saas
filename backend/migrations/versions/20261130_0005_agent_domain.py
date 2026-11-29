"""Create the durable Agent definition, run, approval, skill, event, and MCP tables.

Revision ID: 20261130_0005
Revises: 20261129_0004
Create Date: 2026-11-29
"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects import postgresql

revision: str = "20261130_0005"
down_revision: str | None = "20261129_0004"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None

UUID = postgresql.UUID(as_uuid=True)
JSONB = postgresql.JSONB(astext_type=sa.Text())


def _timestamps() -> list[sa.Column]:
    return [
        sa.Column(
            "created_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False
        ),
        sa.Column(
            "updated_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False
        ),
    ]


def upgrade() -> None:
    op.create_table(
        "agent_definitions",
        sa.Column("id", UUID, nullable=False),
        sa.Column("organization_id", UUID, nullable=False),
        sa.Column("project_id", UUID, nullable=False),
        sa.Column("slug", sa.String(length=80), nullable=False),
        sa.Column("name", sa.String(length=120), nullable=False),
        sa.Column("description", sa.Text(), nullable=False),
        sa.Column("active", sa.Boolean(), nullable=False),
        *_timestamps(),
        sa.ForeignKeyConstraint(["project_id"], ["projects.id"], ondelete="RESTRICT"),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint(
            "organization_id", "project_id", "slug", name="uq_agent_definitions_scope_slug"
        ),
    )
    op.create_index(
        "ix_agent_definitions_project",
        "agent_definitions",
        ["organization_id", "project_id", "active"],
        unique=False,
    )

    op.create_table(
        "agent_definition_versions",
        sa.Column("id", UUID, nullable=False),
        sa.Column("organization_id", UUID, nullable=False),
        sa.Column("project_id", UUID, nullable=False),
        sa.Column("definition_id", UUID, nullable=False),
        sa.Column("version", sa.Integer(), nullable=False),
        sa.Column("system_prompt", sa.Text(), nullable=False),
        sa.Column("skill_allowlist", JSONB, nullable=False),
        sa.Column("tool_scope", JSONB, nullable=False),
        sa.Column("model_policy", JSONB, nullable=False),
        sa.Column(
            "created_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False
        ),
        sa.ForeignKeyConstraint(["definition_id"], ["agent_definitions.id"], ondelete="RESTRICT"),
        sa.ForeignKeyConstraint(["project_id"], ["projects.id"], ondelete="RESTRICT"),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint("definition_id", "version", name="uq_agent_definition_versions_number"),
    )
    op.create_index(
        "ix_agent_definition_versions_definition",
        "agent_definition_versions",
        ["definition_id", "version"],
        unique=False,
    )

    op.create_table(
        "agent_sessions",
        sa.Column("id", UUID, nullable=False),
        sa.Column("organization_id", UUID, nullable=False),
        sa.Column("project_id", UUID, nullable=False),
        sa.Column("user_ref", sa.String(length=120), nullable=False),
        sa.Column("definition_version_id", UUID, nullable=False),
        sa.Column("profile_slug", sa.String(length=80), nullable=False),
        sa.Column("title", sa.String(length=200), nullable=False),
        sa.Column("status", sa.String(length=20), nullable=False),
        sa.Column("model_policy", JSONB, nullable=False),
        sa.Column("tool_scope_snapshot", JSONB, nullable=False),
        sa.Column("skill_allowlist", JSONB, nullable=False),
        sa.Column("budget_limit_tokens", sa.BigInteger(), nullable=False),
        *_timestamps(),
        sa.CheckConstraint(
            "status IN ('created', 'active', 'idle', 'closed', 'archived')",
            name="ck_agent_sessions_status",
        ),
        sa.CheckConstraint("budget_limit_tokens >= 0", name="ck_agent_sessions_budget"),
        sa.ForeignKeyConstraint(
            ["definition_version_id"], ["agent_definition_versions.id"], ondelete="RESTRICT"
        ),
        sa.ForeignKeyConstraint(["project_id"], ["projects.id"], ondelete="RESTRICT"),
        sa.PrimaryKeyConstraint("id"),
    )
    op.create_index(
        "ix_agent_sessions_project_updated",
        "agent_sessions",
        ["organization_id", "project_id", "updated_at"],
        unique=False,
    )

    op.create_table(
        "agent_runs",
        sa.Column("id", UUID, nullable=False),
        sa.Column("organization_id", UUID, nullable=False),
        sa.Column("project_id", UUID, nullable=False),
        sa.Column("session_id", UUID, nullable=False),
        sa.Column("task_id", UUID, nullable=True),
        sa.Column("parent_run_id", UUID, nullable=True),
        sa.Column("definition_version_id", UUID, nullable=False),
        sa.Column("profile_slug", sa.String(length=80), nullable=False),
        sa.Column("goal", sa.Text(), nullable=False),
        sa.Column("status", sa.String(length=30), nullable=False),
        sa.Column("plan", JSONB, nullable=False),
        sa.Column("result_summary", sa.Text(), nullable=False),
        sa.Column("model_policy", JSONB, nullable=False),
        sa.Column("tool_scope_snapshot", JSONB, nullable=False),
        sa.Column("budget_limit_tokens", sa.BigInteger(), nullable=False),
        sa.Column("input_tokens", sa.BigInteger(), nullable=False),
        sa.Column("output_tokens", sa.BigInteger(), nullable=False),
        sa.Column("lease_owner", sa.String(length=160), nullable=True),
        sa.Column("lease_expires_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("heartbeat_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("attempt_count", sa.Integer(), nullable=False),
        sa.Column("max_attempts", sa.Integer(), nullable=False),
        sa.Column(
            "available_at",
            sa.DateTime(timezone=True),
            server_default=sa.func.now(),
            nullable=False,
        ),
        sa.Column("started_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("finished_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("cancel_requested_at", sa.DateTime(timezone=True), nullable=True),
        *_timestamps(),
        sa.CheckConstraint(
            "status IN ('queued', 'planning', 'running', 'waiting_approval', "
            "'waiting_user', 'completed', 'failed', 'cancelled')",
            name="ck_agent_runs_status",
        ),
        sa.CheckConstraint("attempt_count >= 0", name="ck_agent_runs_attempt_count"),
        sa.CheckConstraint("max_attempts >= 1", name="ck_agent_runs_max_attempts"),
        sa.CheckConstraint("budget_limit_tokens >= 0", name="ck_agent_runs_budget"),
        sa.ForeignKeyConstraint(
            ["definition_version_id"], ["agent_definition_versions.id"], ondelete="RESTRICT"
        ),
        sa.ForeignKeyConstraint(["parent_run_id"], ["agent_runs.id"], ondelete="RESTRICT"),
        sa.ForeignKeyConstraint(["project_id"], ["projects.id"], ondelete="RESTRICT"),
        sa.ForeignKeyConstraint(["session_id"], ["agent_sessions.id"], ondelete="RESTRICT"),
        sa.PrimaryKeyConstraint("id"),
    )
    op.create_index(
        "ix_agent_runs_project_status",
        "agent_runs",
        ["organization_id", "project_id", "status"],
        unique=False,
    )
    op.create_index(
        "ix_agent_runs_session_created",
        "agent_runs",
        ["session_id", "created_at"],
        unique=False,
    )
    op.create_index(
        "ix_agent_runs_lease",
        "agent_runs",
        ["status", "available_at", "lease_expires_at"],
        unique=False,
    )

    op.create_table(
        "agent_messages",
        sa.Column("id", UUID, nullable=False),
        sa.Column("organization_id", UUID, nullable=False),
        sa.Column("project_id", UUID, nullable=False),
        sa.Column("session_id", UUID, nullable=False),
        sa.Column("run_id", UUID, nullable=True),
        sa.Column("role", sa.String(length=20), nullable=False),
        sa.Column("content", sa.Text(), nullable=False),
        sa.Column("content_digest", sa.String(length=64), nullable=False),
        sa.Column(
            "created_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False
        ),
        sa.CheckConstraint(
            "role IN ('user', 'assistant', 'system')", name="ck_agent_messages_role"
        ),
        sa.ForeignKeyConstraint(["project_id"], ["projects.id"], ondelete="RESTRICT"),
        sa.ForeignKeyConstraint(["run_id"], ["agent_runs.id"], ondelete="RESTRICT"),
        sa.ForeignKeyConstraint(["session_id"], ["agent_sessions.id"], ondelete="RESTRICT"),
        sa.PrimaryKeyConstraint("id"),
    )
    op.create_index(
        "ix_agent_messages_session_created",
        "agent_messages",
        ["session_id", "created_at"],
        unique=False,
    )

    op.create_table(
        "agent_steps",
        sa.Column("id", UUID, nullable=False),
        sa.Column("organization_id", UUID, nullable=False),
        sa.Column("project_id", UUID, nullable=False),
        sa.Column("run_id", UUID, nullable=False),
        sa.Column("step_no", sa.Integer(), nullable=False),
        sa.Column("step_type", sa.String(length=30), nullable=False),
        sa.Column("status", sa.String(length=20), nullable=False),
        sa.Column("input_digest", sa.String(length=64), nullable=True),
        sa.Column("output_digest", sa.String(length=64), nullable=True),
        sa.Column("input_summary", JSONB, nullable=False),
        sa.Column("output_summary", JSONB, nullable=False),
        sa.Column("model_name", sa.String(length=160), nullable=True),
        sa.Column("input_tokens", sa.BigInteger(), nullable=False),
        sa.Column("output_tokens", sa.BigInteger(), nullable=False),
        sa.Column("duration_ms", sa.BigInteger(), nullable=False),
        sa.Column("error_code", sa.String(length=120), nullable=True),
        sa.Column("error_summary", sa.String(length=500), nullable=True),
        sa.Column("retry_count", sa.Integer(), nullable=False),
        sa.Column(
            "created_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False
        ),
        sa.Column("started_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("finished_at", sa.DateTime(timezone=True), nullable=True),
        sa.CheckConstraint(
            "step_type IN ('model_call', 'tool_call', 'approval', 'state', 'handoff')",
            name="ck_agent_steps_type",
        ),
        sa.CheckConstraint(
            "status IN ('pending', 'running', 'succeeded', 'failed', 'skipped', 'cancelled')",
            name="ck_agent_steps_status",
        ),
        sa.ForeignKeyConstraint(["project_id"], ["projects.id"], ondelete="RESTRICT"),
        sa.ForeignKeyConstraint(["run_id"], ["agent_runs.id"], ondelete="RESTRICT"),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint("run_id", "step_no", name="uq_agent_steps_run_number"),
    )
    op.create_index("ix_agent_steps_run_order", "agent_steps", ["run_id", "step_no"], unique=False)

    op.create_table(
        "agent_tool_invocations",
        sa.Column("id", UUID, nullable=False),
        sa.Column("organization_id", UUID, nullable=False),
        sa.Column("project_id", UUID, nullable=False),
        sa.Column("run_id", UUID, nullable=False),
        sa.Column("step_id", UUID, nullable=False),
        sa.Column("tool_id", sa.String(length=160), nullable=False),
        sa.Column("tool_version", sa.Integer(), nullable=False),
        sa.Column("category", sa.String(length=30), nullable=False),
        sa.Column("risk_level", sa.String(length=30), nullable=False),
        sa.Column("args_digest", sa.String(length=64), nullable=False),
        sa.Column("arguments", JSONB, nullable=False),
        sa.Column("args_summary", JSONB, nullable=False),
        sa.Column("status", sa.String(length=30), nullable=False),
        sa.Column("approval_id", UUID, nullable=True),
        sa.Column("idempotency_key", sa.String(length=64), nullable=False),
        sa.Column("result_digest", sa.String(length=64), nullable=True),
        sa.Column("result_summary", JSONB, nullable=False),
        sa.Column("error_code", sa.String(length=120), nullable=True),
        sa.Column("error_summary", sa.String(length=500), nullable=True),
        sa.Column("duration_ms", sa.BigInteger(), nullable=False),
        sa.Column(
            "created_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False
        ),
        sa.Column("started_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("finished_at", sa.DateTime(timezone=True), nullable=True),
        sa.CheckConstraint(
            "status IN ('pending_approval', 'approved', 'running', 'succeeded', 'failed', "
            "'rejected', 'expired', 'cancelled')",
            name="ck_agent_tool_invocations_status",
        ),
        sa.ForeignKeyConstraint(["project_id"], ["projects.id"], ondelete="RESTRICT"),
        sa.ForeignKeyConstraint(["run_id"], ["agent_runs.id"], ondelete="RESTRICT"),
        sa.ForeignKeyConstraint(["step_id"], ["agent_steps.id"], ondelete="RESTRICT"),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint(
            "run_id",
            "tool_id",
            "tool_version",
            "idempotency_key",
            name="uq_agent_tool_invocations_idempotency",
        ),
    )
    op.create_index(
        "ix_agent_tool_invocations_run",
        "agent_tool_invocations",
        ["run_id", "created_at"],
        unique=False,
    )
    op.create_index(
        "ix_agent_tool_invocations_tool",
        "agent_tool_invocations",
        ["tool_id", "tool_version"],
        unique=False,
    )

    op.create_table(
        "agent_skill_versions",
        sa.Column("id", UUID, nullable=False),
        sa.Column("organization_id", UUID, nullable=False),
        sa.Column("project_id", UUID, nullable=False),
        sa.Column("skill_id", sa.String(length=120), nullable=False),
        sa.Column("version", sa.String(length=40), nullable=False),
        sa.Column("name", sa.String(length=160), nullable=False),
        sa.Column("summary", sa.Text(), nullable=False),
        sa.Column("content_digest", sa.String(length=64), nullable=False),
        sa.Column("source", sa.String(length=240), nullable=False),
        sa.Column("license", sa.String(length=80), nullable=False),
        sa.Column("manifest", JSONB, nullable=False),
        sa.Column(
            "created_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False
        ),
        sa.ForeignKeyConstraint(["project_id"], ["projects.id"], ondelete="RESTRICT"),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint(
            "organization_id",
            "project_id",
            "skill_id",
            "version",
            name="uq_agent_skill_versions_scope_number",
        ),
    )
    op.create_index(
        "ix_agent_skill_versions_project",
        "agent_skill_versions",
        ["organization_id", "project_id", "skill_id"],
        unique=False,
    )

    op.create_table(
        "agent_approvals",
        sa.Column("id", UUID, nullable=False),
        sa.Column("organization_id", UUID, nullable=False),
        sa.Column("project_id", UUID, nullable=False),
        sa.Column("run_id", UUID, nullable=False),
        sa.Column("invocation_id", UUID, nullable=False),
        sa.Column("tool_id", sa.String(length=160), nullable=False),
        sa.Column("tool_version", sa.Integer(), nullable=False),
        sa.Column("requested_by", sa.String(length=120), nullable=False),
        sa.Column("approver_ref", sa.String(length=120), nullable=True),
        sa.Column("status", sa.String(length=20), nullable=False),
        sa.Column("risk_level", sa.String(length=30), nullable=False),
        sa.Column("parameter_summary", JSONB, nullable=False),
        sa.Column("impact_summary", sa.Text(), nullable=False),
        sa.Column("expires_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("reason", sa.String(length=500), nullable=True),
        sa.Column(
            "created_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False
        ),
        sa.Column("decided_at", sa.DateTime(timezone=True), nullable=True),
        sa.CheckConstraint(
            "status IN ('pending', 'approved', 'rejected', 'expired', 'cancelled')",
            name="ck_agent_approvals_status",
        ),
        sa.ForeignKeyConstraint(
            ["invocation_id"], ["agent_tool_invocations.id"], ondelete="RESTRICT"
        ),
        sa.ForeignKeyConstraint(["project_id"], ["projects.id"], ondelete="RESTRICT"),
        sa.ForeignKeyConstraint(["run_id"], ["agent_runs.id"], ondelete="RESTRICT"),
        sa.PrimaryKeyConstraint("id"),
    )
    op.create_index(
        "ix_agent_approvals_pending", "agent_approvals", ["status", "expires_at"], unique=False
    )
    op.create_index(
        "ix_agent_approvals_project",
        "agent_approvals",
        ["organization_id", "project_id", "status"],
        unique=False,
    )

    op.create_table(
        "agent_run_events",
        sa.Column("id", UUID, nullable=False),
        sa.Column("organization_id", UUID, nullable=False),
        sa.Column("project_id", UUID, nullable=False),
        sa.Column("run_id", UUID, nullable=False),
        sa.Column("seq", sa.Integer(), nullable=False),
        sa.Column("event_type", sa.String(length=80), nullable=False),
        sa.Column("payload", JSONB, nullable=False),
        sa.Column("actor_ref", sa.String(length=120), nullable=False),
        sa.Column(
            "created_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False
        ),
        sa.ForeignKeyConstraint(["project_id"], ["projects.id"], ondelete="RESTRICT"),
        sa.ForeignKeyConstraint(["run_id"], ["agent_runs.id"], ondelete="RESTRICT"),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint("run_id", "seq", name="uq_agent_run_events_run_seq"),
    )
    op.create_index(
        "ix_agent_run_events_run_created",
        "agent_run_events",
        ["run_id", "seq"],
        unique=False,
    )
    op.create_index(
        "ix_agent_run_events_project_created",
        "agent_run_events",
        ["organization_id", "project_id", "created_at"],
        unique=False,
    )

    op.create_table(
        "agent_mcp_connections",
        sa.Column("id", UUID, nullable=False),
        sa.Column("organization_id", UUID, nullable=False),
        sa.Column("project_id", UUID, nullable=False),
        sa.Column("name", sa.String(length=120), nullable=False),
        sa.Column("transport", sa.String(length=20), nullable=False),
        sa.Column("server_ref", sa.String(length=240), nullable=False),
        sa.Column("allowed_tools", JSONB, nullable=False),
        sa.Column("status", sa.String(length=20), nullable=False),
        sa.Column("config", JSONB, nullable=False),
        *_timestamps(),
        sa.CheckConstraint("transport IN ('stdio', 'http', 'sse')", name="ck_agent_mcp_transport"),
        sa.CheckConstraint(
            "status IN ('enabled', 'disabled', 'unhealthy')", name="ck_agent_mcp_status"
        ),
        sa.ForeignKeyConstraint(["project_id"], ["projects.id"], ondelete="RESTRICT"),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint(
            "organization_id", "project_id", "name", name="uq_agent_mcp_connections_scope_name"
        ),
    )
    op.create_index(
        "ix_agent_mcp_connections_project",
        "agent_mcp_connections",
        ["organization_id", "project_id", "status"],
        unique=False,
    )


def downgrade() -> None:
    op.drop_index("ix_agent_mcp_connections_project", table_name="agent_mcp_connections")
    op.drop_table("agent_mcp_connections")
    op.drop_index("ix_agent_run_events_project_created", table_name="agent_run_events")
    op.drop_index("ix_agent_run_events_run_created", table_name="agent_run_events")
    op.drop_table("agent_run_events")
    op.drop_index("ix_agent_approvals_project", table_name="agent_approvals")
    op.drop_index("ix_agent_approvals_pending", table_name="agent_approvals")
    op.drop_table("agent_approvals")
    op.drop_index("ix_agent_skill_versions_project", table_name="agent_skill_versions")
    op.drop_table("agent_skill_versions")
    op.drop_index("ix_agent_tool_invocations_tool", table_name="agent_tool_invocations")
    op.drop_index("ix_agent_tool_invocations_run", table_name="agent_tool_invocations")
    op.drop_table("agent_tool_invocations")
    op.drop_index("ix_agent_steps_run_order", table_name="agent_steps")
    op.drop_table("agent_steps")
    op.drop_index("ix_agent_messages_session_created", table_name="agent_messages")
    op.drop_table("agent_messages")
    op.drop_index("ix_agent_runs_lease", table_name="agent_runs")
    op.drop_index("ix_agent_runs_session_created", table_name="agent_runs")
    op.drop_index("ix_agent_runs_project_status", table_name="agent_runs")
    op.drop_table("agent_runs")
    op.drop_index("ix_agent_sessions_project_updated", table_name="agent_sessions")
    op.drop_table("agent_sessions")
    op.drop_index("ix_agent_definition_versions_definition", table_name="agent_definition_versions")
    op.drop_table("agent_definition_versions")
    op.drop_index("ix_agent_definitions_project", table_name="agent_definitions")
    op.drop_table("agent_definitions")
