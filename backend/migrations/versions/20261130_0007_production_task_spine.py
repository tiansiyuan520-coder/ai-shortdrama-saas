"""Create the PostgreSQL-backed production task spine.

Revision ID: 20261130_0007
Revises: 20261130_0006
Create Date: 2026-11-30
"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects import postgresql

revision: str = "20261130_0007"
down_revision: str | None = "20261130_0006"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None

UUID = postgresql.UUID(as_uuid=True)
JSONB = postgresql.JSONB(astext_type=sa.Text())


def upgrade() -> None:
    op.create_table(
        "production_tasks",
        sa.Column("id", UUID, nullable=False),
        sa.Column("organization_id", UUID, nullable=False),
        sa.Column("project_id", UUID, nullable=False),
        sa.Column("task_type", sa.String(length=80), nullable=False),
        sa.Column("title", sa.String(length=200), nullable=False),
        sa.Column("description", sa.Text(), nullable=False),
        sa.Column("target_type", sa.String(length=40), nullable=False),
        sa.Column("target_id", UUID, nullable=False),
        sa.Column("target_version_id", UUID, nullable=True),
        sa.Column("status", sa.String(length=30), nullable=False),
        sa.Column("priority", sa.Integer(), nullable=False),
        sa.Column("idempotency_key", sa.String(length=120), nullable=False),
        sa.Column("request_digest", sa.String(length=64), nullable=False),
        sa.Column("input_digest", sa.String(length=64), nullable=True),
        sa.Column("current_attempt_id", UUID, nullable=True),
        sa.Column("budget_limit_tokens", sa.BigInteger(), nullable=False),
        sa.Column("input_tokens", sa.BigInteger(), nullable=False),
        sa.Column("output_tokens", sa.BigInteger(), nullable=False),
        sa.Column("error_code", sa.String(length=120), nullable=True),
        sa.Column("error_summary", sa.String(length=500), nullable=True),
        sa.Column("blocked_reason", sa.String(length=500), nullable=True),
        sa.Column("cancel_requested_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("data_origin", sa.String(length=20), nullable=False),
        sa.Column("created_by", sa.String(length=120), nullable=False),
        sa.Column("available_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("deadline_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("started_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("finished_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("revision", sa.Integer(), nullable=False),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            server_default=sa.func.now(),
            nullable=False,
        ),
        sa.Column(
            "updated_at",
            sa.DateTime(timezone=True),
            server_default=sa.func.now(),
            nullable=False,
        ),
        sa.CheckConstraint(
            "status IN ('CREATED', 'QUEUED', 'RUNNING', 'WAITING_INPUT', "
            "'WAITING_APPROVAL', 'SUCCEEDED', 'FAILED', 'CANCELLED', 'BLOCKED')",
            name="ck_production_tasks_status",
        ),
        sa.CheckConstraint(
            "data_origin IN ('USER', 'AGENT', 'IMPORT')",
            name="ck_production_tasks_data_origin",
        ),
        sa.CheckConstraint(
            "priority >= 0 AND priority <= 100",
            name="ck_production_tasks_priority",
        ),
        sa.CheckConstraint(
            "budget_limit_tokens >= 0 AND input_tokens >= 0 AND output_tokens >= 0",
            name="ck_production_tasks_tokens",
        ),
        sa.CheckConstraint(
            "status <> 'FAILED' OR (error_code IS NOT NULL AND error_summary IS NOT NULL)",
            name="ck_production_tasks_failure_detail",
        ),
        sa.CheckConstraint(
            "status <> 'BLOCKED' OR blocked_reason IS NOT NULL",
            name="ck_production_tasks_blocked_reason",
        ),
        sa.CheckConstraint("revision >= 1", name="ck_production_tasks_revision"),
        sa.ForeignKeyConstraint(
            ["project_id"],
            ["projects.id"],
            name="fk_production_tasks_project",
            ondelete="RESTRICT",
        ),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint(
            "project_id",
            "idempotency_key",
            name="uq_production_tasks_project_idempotency",
        ),
    )
    op.create_index(
        "ix_production_tasks_scope_status",
        "production_tasks",
        ["organization_id", "project_id", "status"],
    )
    op.create_index(
        "ix_production_tasks_claim",
        "production_tasks",
        ["project_id", "task_type", "status", "priority", "available_at"],
    )

    op.create_table(
        "production_task_attempts",
        sa.Column("id", UUID, nullable=False),
        sa.Column("organization_id", UUID, nullable=False),
        sa.Column("project_id", UUID, nullable=False),
        sa.Column("task_id", UUID, nullable=False),
        sa.Column("attempt_no", sa.Integer(), nullable=False),
        sa.Column("status", sa.String(length=30), nullable=False),
        sa.Column("executor_key", sa.String(length=120), nullable=False),
        sa.Column("executor_version", sa.Integer(), nullable=False),
        sa.Column("lease_owner", sa.String(length=160), nullable=True),
        sa.Column("lease_expires_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("heartbeat_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("checkpoint", JSONB, nullable=False),
        sa.Column("checkpoint_schema_version", sa.Integer(), nullable=False),
        sa.Column("input_digest", sa.String(length=64), nullable=True),
        sa.Column("output_digest", sa.String(length=64), nullable=True),
        sa.Column("input_tokens", sa.BigInteger(), nullable=False),
        sa.Column("output_tokens", sa.BigInteger(), nullable=False),
        sa.Column("error_code", sa.String(length=120), nullable=True),
        sa.Column("error_summary", sa.String(length=500), nullable=True),
        sa.Column("cancel_requested_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("started_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("finished_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            server_default=sa.func.now(),
            nullable=False,
        ),
        sa.CheckConstraint(
            "status IN ('CREATED', 'RUNNING', 'SUCCEEDED', 'FAILED', 'CANCELLED')",
            name="ck_production_task_attempts_status",
        ),
        sa.CheckConstraint("attempt_no >= 1", name="ck_production_task_attempts_no"),
        sa.CheckConstraint(
            "input_tokens >= 0 AND output_tokens >= 0",
            name="ck_production_task_attempts_tokens",
        ),
        sa.CheckConstraint(
            "pg_column_size(checkpoint) <= 16384",
            name="ck_production_task_attempts_checkpoint_size",
        ),
        sa.ForeignKeyConstraint(
            ["project_id"],
            ["projects.id"],
            name="fk_production_task_attempts_project",
            ondelete="RESTRICT",
        ),
        sa.ForeignKeyConstraint(
            ["task_id"],
            ["production_tasks.id"],
            name="fk_production_task_attempts_task",
            ondelete="RESTRICT",
        ),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint(
            "task_id",
            "attempt_no",
            name="uq_production_task_attempts_task_number",
        ),
        sa.UniqueConstraint(
            "task_id",
            "id",
            name="uq_production_task_attempts_task_id",
        ),
    )
    op.create_index(
        "ix_production_task_attempts_active",
        "production_task_attempts",
        ["task_id"],
        unique=True,
        postgresql_where=sa.text("status IN ('CREATED', 'RUNNING')"),
    )
    op.create_index(
        "ix_production_task_attempts_lease",
        "production_task_attempts",
        ["status", "lease_expires_at"],
    )
    op.create_foreign_key(
        "fk_production_tasks_current_attempt",
        "production_tasks",
        "production_task_attempts",
        ["id", "current_attempt_id"],
        ["task_id", "id"],
        ondelete="RESTRICT",
        deferrable=True,
        initially="DEFERRED",
    )

    op.create_table(
        "production_task_dependencies",
        sa.Column("id", UUID, nullable=False),
        sa.Column("organization_id", UUID, nullable=False),
        sa.Column("project_id", UUID, nullable=False),
        sa.Column("task_id", UUID, nullable=False),
        sa.Column("depends_on_task_id", UUID, nullable=False),
        sa.Column("dependency_type", sa.String(length=30), nullable=False),
        sa.Column("required", sa.Boolean(), nullable=False),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            server_default=sa.func.now(),
            nullable=False,
        ),
        sa.CheckConstraint(
            "dependency_type IN ('FINISH_TO_START', 'INPUT_VERSION', 'APPROVAL')",
            name="ck_production_task_dependencies_type",
        ),
        sa.CheckConstraint(
            "task_id <> depends_on_task_id",
            name="ck_production_task_dependencies_no_self",
        ),
        sa.ForeignKeyConstraint(
            ["project_id"],
            ["projects.id"],
            name="fk_production_task_dependencies_project",
            ondelete="RESTRICT",
        ),
        sa.ForeignKeyConstraint(
            ["task_id"],
            ["production_tasks.id"],
            name="fk_production_task_dependencies_task",
            ondelete="RESTRICT",
        ),
        sa.ForeignKeyConstraint(
            ["depends_on_task_id"],
            ["production_tasks.id"],
            name="fk_production_task_dependencies_depends_on",
            ondelete="RESTRICT",
        ),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint(
            "task_id",
            "depends_on_task_id",
            "dependency_type",
            name="uq_production_task_dependencies_edge",
        ),
    )
    op.create_index(
        "ix_production_task_dependencies_scope",
        "production_task_dependencies",
        ["organization_id", "project_id"],
    )

    op.create_table(
        "production_task_events",
        sa.Column("id", UUID, nullable=False),
        sa.Column("organization_id", UUID, nullable=False),
        sa.Column("project_id", UUID, nullable=False),
        sa.Column("task_id", UUID, nullable=False),
        sa.Column("seq", sa.Integer(), nullable=False),
        sa.Column("event_type", sa.String(length=100), nullable=False),
        sa.Column("payload", JSONB, nullable=False),
        sa.Column("actor_ref", sa.String(length=120), nullable=False),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            server_default=sa.func.now(),
            nullable=False,
        ),
        sa.CheckConstraint("seq >= 1", name="ck_production_task_events_seq"),
        sa.CheckConstraint(
            "pg_column_size(payload) <= 16384",
            name="ck_production_task_events_payload_size",
        ),
        sa.ForeignKeyConstraint(
            ["project_id"],
            ["projects.id"],
            name="fk_production_task_events_project",
            ondelete="RESTRICT",
        ),
        sa.ForeignKeyConstraint(
            ["task_id"],
            ["production_tasks.id"],
            name="fk_production_task_events_task",
            ondelete="RESTRICT",
        ),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint("task_id", "seq", name="uq_production_task_events_task_seq"),
    )
    op.create_index(
        "ix_production_task_events_task_seq",
        "production_task_events",
        ["task_id", "seq"],
    )
    op.create_index(
        "ix_production_task_events_scope_created",
        "production_task_events",
        ["organization_id", "project_id", "created_at"],
    )

    op.create_table(
        "agent_run_task_links",
        sa.Column("id", UUID, nullable=False),
        sa.Column("organization_id", UUID, nullable=False),
        sa.Column("project_id", UUID, nullable=False),
        sa.Column("agent_run_id", UUID, nullable=False),
        sa.Column("production_task_id", UUID, nullable=False),
        sa.Column("relation_type", sa.String(length=30), nullable=False),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            server_default=sa.func.now(),
            nullable=False,
        ),
        sa.CheckConstraint(
            "relation_type IN ('CREATED', 'CONTROLS', 'REPORTED_BY')",
            name="ck_agent_run_task_links_relation",
        ),
        sa.ForeignKeyConstraint(
            ["project_id"],
            ["projects.id"],
            name="fk_agent_run_task_links_project",
            ondelete="RESTRICT",
        ),
        sa.ForeignKeyConstraint(
            ["agent_run_id"],
            ["agent_runs.id"],
            name="fk_agent_run_task_links_agent_run",
            ondelete="RESTRICT",
        ),
        sa.ForeignKeyConstraint(
            ["production_task_id"],
            ["production_tasks.id"],
            name="fk_agent_run_task_links_task",
            ondelete="RESTRICT",
        ),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint(
            "agent_run_id",
            "production_task_id",
            "relation_type",
            name="uq_agent_run_task_links_edge",
        ),
    )
    op.create_index(
        "ix_agent_run_task_links_scope",
        "agent_run_task_links",
        ["organization_id", "project_id"],
    )


def downgrade() -> None:
    op.drop_index("ix_agent_run_task_links_scope", table_name="agent_run_task_links")
    op.drop_table("agent_run_task_links")
    op.drop_index(
        "ix_production_task_events_scope_created",
        table_name="production_task_events",
    )
    op.drop_index(
        "ix_production_task_events_task_seq",
        table_name="production_task_events",
    )
    op.drop_table("production_task_events")
    op.drop_index(
        "ix_production_task_dependencies_scope",
        table_name="production_task_dependencies",
    )
    op.drop_table("production_task_dependencies")
    op.drop_constraint(
        "fk_production_tasks_current_attempt",
        "production_tasks",
        type_="foreignkey",
    )
    op.drop_index(
        "ix_production_task_attempts_lease",
        table_name="production_task_attempts",
    )
    op.drop_index(
        "ix_production_task_attempts_active",
        table_name="production_task_attempts",
    )
    op.drop_table("production_task_attempts")
    op.drop_index("ix_production_tasks_claim", table_name="production_tasks")
    op.drop_index("ix_production_tasks_scope_status", table_name="production_tasks")
    op.drop_table("production_tasks")
