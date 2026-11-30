"""Add durable production task blockers, checkpoints and task canvas references.

Revision ID: 20261130_0017
Revises: 20261130_0016
Create Date: 2026-11-30 07:15:00.000000
"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects import postgresql

revision: str = "20261130_0017"
down_revision: str | None = "20261130_0016"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None

UUID = postgresql.UUID(as_uuid=True)
JSONB = postgresql.JSONB(astext_type=sa.Text())


def upgrade() -> None:
    op.add_column(
        "production_tasks",
        sa.Column("output_digest", sa.String(length=64), nullable=True),
    )
    op.add_column(
        "production_tasks",
        sa.Column("max_attempts", sa.Integer(), server_default="3", nullable=False),
    )
    op.add_column(
        "production_tasks",
        sa.Column("timeout_seconds", sa.Integer(), server_default="60", nullable=False),
    )
    op.create_check_constraint(
        "ck_production_tasks_runtime_limits",
        "production_tasks",
        "max_attempts >= 1 AND timeout_seconds >= 1",
    )
    op.create_unique_constraint(
        "uq_production_task_attempts_scope_id",
        "production_task_attempts",
        ["organization_id", "project_id", "id"],
    )
    op.create_unique_constraint(
        "uq_production_task_dependencies_scope_id",
        "production_task_dependencies",
        ["organization_id", "project_id", "id"],
    )
    op.create_table(
        "production_task_blockers",
        sa.Column("id", UUID, nullable=False),
        sa.Column("organization_id", UUID, nullable=False),
        sa.Column("project_id", UUID, nullable=False),
        sa.Column("task_id", UUID, nullable=False),
        sa.Column("dependency_id", UUID, nullable=False),
        sa.Column("blocker_type", sa.String(length=30), nullable=False),
        sa.Column("blocked_by_task_id", UUID, nullable=True),
        sa.Column("source_type", sa.String(length=40), nullable=True),
        sa.Column("source_id", UUID, nullable=True),
        sa.Column("source_version_id", UUID, nullable=True),
        sa.Column("reason", sa.String(length=500), nullable=False),
        sa.Column("status", sa.String(length=20), nullable=False),
        sa.Column(
            "computed_at",
            sa.DateTime(timezone=True),
            server_default=sa.func.now(),
            nullable=False,
        ),
        sa.Column("released_at", sa.DateTime(timezone=True), nullable=True),
        sa.CheckConstraint(
            "blocker_type IN ('FINISH_TO_START', 'INPUT_VERSION', 'APPROVAL')",
            name="ck_production_task_blockers_type",
        ),
        sa.CheckConstraint(
            "status IN ('ACTIVE', 'RELEASED')",
            name="ck_production_task_blockers_status",
        ),
        sa.ForeignKeyConstraint(
            ["organization_id", "project_id", "task_id"],
            [
                "production_tasks.organization_id",
                "production_tasks.project_id",
                "production_tasks.id",
            ],
            name="fk_production_task_blockers_task_scope",
            ondelete="RESTRICT",
        ),
        sa.ForeignKeyConstraint(
            ["organization_id", "project_id", "dependency_id"],
            [
                "production_task_dependencies.organization_id",
                "production_task_dependencies.project_id",
                "production_task_dependencies.id",
            ],
            name="fk_production_task_blockers_dependency_scope",
            ondelete="RESTRICT",
        ),
        sa.ForeignKeyConstraint(
            ["organization_id", "project_id"],
            ["projects.organization_id", "projects.id"],
            name="fk_production_task_blockers_project_scope",
            ondelete="RESTRICT",
        ),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint(
            "organization_id",
            "project_id",
            "id",
            name="uq_production_task_blockers_scope_id",
        ),
        sa.UniqueConstraint(
            "task_id",
            "dependency_id",
            name="uq_production_task_blockers_dependency",
        ),
    )
    op.create_index(
        "ix_production_task_blockers_task_status",
        "production_task_blockers",
        ["task_id", "status"],
    )
    op.create_index(
        "ix_production_task_blockers_scope_status",
        "production_task_blockers",
        ["organization_id", "project_id", "status"],
    )

    op.create_table(
        "production_task_checkpoints",
        sa.Column("id", UUID, nullable=False),
        sa.Column("organization_id", UUID, nullable=False),
        sa.Column("project_id", UUID, nullable=False),
        sa.Column("task_id", UUID, nullable=False),
        sa.Column("attempt_id", UUID, nullable=False),
        sa.Column("seq", sa.Integer(), nullable=False),
        sa.Column("phase", sa.String(length=80), nullable=False),
        sa.Column("state", JSONB, nullable=False),
        sa.Column("checkpoint_schema_version", sa.Integer(), nullable=False),
        sa.Column("state_digest", sa.String(length=64), nullable=False),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            server_default=sa.func.now(),
            nullable=False,
        ),
        sa.CheckConstraint("seq >= 1", name="ck_production_task_checkpoints_seq"),
        sa.CheckConstraint(
            "checkpoint_schema_version >= 1",
            name="ck_production_task_checkpoints_schema",
        ),
        sa.CheckConstraint(
            "pg_column_size(state) <= 16384",
            name="ck_production_task_checkpoints_size",
        ),
        sa.CheckConstraint(
            "state_digest ~ '^[0-9a-f]{64}$'",
            name="ck_production_task_checkpoints_digest",
        ),
        sa.ForeignKeyConstraint(
            ["organization_id", "project_id", "task_id"],
            [
                "production_tasks.organization_id",
                "production_tasks.project_id",
                "production_tasks.id",
            ],
            name="fk_production_task_checkpoints_task_scope",
            ondelete="RESTRICT",
        ),
        sa.ForeignKeyConstraint(
            ["organization_id", "project_id", "attempt_id"],
            [
                "production_task_attempts.organization_id",
                "production_task_attempts.project_id",
                "production_task_attempts.id",
            ],
            name="fk_production_task_checkpoints_attempt_scope",
            ondelete="RESTRICT",
        ),
        sa.ForeignKeyConstraint(
            ["organization_id", "project_id"],
            ["projects.organization_id", "projects.id"],
            name="fk_production_task_checkpoints_project_scope",
            ondelete="RESTRICT",
        ),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint(
            "attempt_id",
            "seq",
            name="uq_production_task_checkpoints_attempt_seq",
        ),
        sa.UniqueConstraint(
            "organization_id",
            "project_id",
            "id",
            name="uq_production_task_checkpoints_scope_id",
        ),
    )
    op.create_index(
        "ix_production_task_checkpoints_attempt_seq",
        "production_task_checkpoints",
        ["attempt_id", "seq"],
    )
    op.create_index(
        "ix_production_task_checkpoints_task_created",
        "production_task_checkpoints",
        ["task_id", "created_at"],
    )

    op.drop_constraint(
        "ck_workflow_nodes_ref_kind",
        "workflow_nodes",
        type_="check",
    )
    op.create_check_constraint(
        "ck_workflow_nodes_ref_kind",
        "workflow_nodes",
        "ref_type IS NULL OR ref_type IN "
        "('project', 'script', 'episode', 'character', 'scene', 'prop', 'media', 'task')",
    )


def downgrade() -> None:
    op.drop_constraint(
        "ck_workflow_nodes_ref_kind",
        "workflow_nodes",
        type_="check",
    )
    op.execute("DELETE FROM workflow_nodes WHERE ref_type = 'task'")
    op.create_check_constraint(
        "ck_workflow_nodes_ref_kind",
        "workflow_nodes",
        "ref_type IS NULL OR ref_type IN "
        "('project', 'script', 'episode', 'character', 'scene', 'prop', 'media')",
    )

    op.drop_index(
        "ix_production_task_checkpoints_task_created",
        table_name="production_task_checkpoints",
    )
    op.drop_index(
        "ix_production_task_checkpoints_attempt_seq",
        table_name="production_task_checkpoints",
    )
    op.drop_table("production_task_checkpoints")

    op.drop_index(
        "ix_production_task_blockers_scope_status",
        table_name="production_task_blockers",
    )
    op.drop_index(
        "ix_production_task_blockers_task_status",
        table_name="production_task_blockers",
    )
    op.drop_table("production_task_blockers")
    op.drop_constraint(
        "ck_production_tasks_runtime_limits",
        "production_tasks",
        type_="check",
    )
    op.drop_column("production_tasks", "timeout_seconds")
    op.drop_column("production_tasks", "max_attempts")
    op.drop_column("production_tasks", "output_digest")
    op.drop_constraint(
        "uq_production_task_dependencies_scope_id",
        "production_task_dependencies",
        type_="unique",
    )
    op.drop_constraint(
        "uq_production_task_attempts_scope_id",
        "production_task_attempts",
        type_="unique",
    )
