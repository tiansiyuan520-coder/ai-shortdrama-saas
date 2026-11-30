"""Add production scope constraints and Attempt updated_at.

Revision ID: 20261130_0008
Revises: 20261130_0007
Create Date: 2026-11-30
"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = "20261130_0008"
down_revision: str | None = "20261130_0007"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.add_column(
        "production_task_attempts",
        sa.Column(
            "updated_at",
            sa.DateTime(timezone=True),
            server_default=sa.func.now(),
            nullable=True,
        ),
    )
    op.execute(
        sa.text(
            """
            UPDATE production_task_attempts
            SET updated_at = COALESCE(created_at, now())
            WHERE updated_at IS NULL
            """
        )
    )
    op.alter_column(
        "production_task_attempts",
        "updated_at",
        existing_type=sa.DateTime(timezone=True),
        nullable=False,
    )

    op.create_unique_constraint(
        "uq_projects_organization_id_id",
        "projects",
        ["organization_id", "id"],
    )
    op.create_unique_constraint(
        "uq_agent_runs_organization_project_id",
        "agent_runs",
        ["organization_id", "project_id", "id"],
    )
    op.create_unique_constraint(
        "uq_production_tasks_organization_project_id",
        "production_tasks",
        ["organization_id", "project_id", "id"],
    )

    op.create_foreign_key(
        "fk_project_production_profiles_project_scope",
        "project_production_profiles",
        "projects",
        ["organization_id", "project_id"],
        ["organization_id", "id"],
        ondelete="RESTRICT",
    )
    op.create_foreign_key(
        "fk_production_tasks_project_scope",
        "production_tasks",
        "projects",
        ["organization_id", "project_id"],
        ["organization_id", "id"],
        ondelete="RESTRICT",
    )
    op.create_foreign_key(
        "fk_production_task_attempts_task_scope",
        "production_task_attempts",
        "production_tasks",
        ["organization_id", "project_id", "task_id"],
        ["organization_id", "project_id", "id"],
        ondelete="RESTRICT",
    )
    op.create_foreign_key(
        "fk_production_task_events_task_scope",
        "production_task_events",
        "production_tasks",
        ["organization_id", "project_id", "task_id"],
        ["organization_id", "project_id", "id"],
        ondelete="RESTRICT",
    )
    op.create_foreign_key(
        "fk_production_task_dependencies_task_scope",
        "production_task_dependencies",
        "production_tasks",
        ["organization_id", "project_id", "task_id"],
        ["organization_id", "project_id", "id"],
        ondelete="RESTRICT",
    )
    op.create_foreign_key(
        "fk_production_task_dependencies_depends_on_scope",
        "production_task_dependencies",
        "production_tasks",
        ["organization_id", "project_id", "depends_on_task_id"],
        ["organization_id", "project_id", "id"],
        ondelete="RESTRICT",
    )
    op.create_foreign_key(
        "fk_agent_run_task_links_task_scope",
        "agent_run_task_links",
        "production_tasks",
        ["organization_id", "project_id", "production_task_id"],
        ["organization_id", "project_id", "id"],
        ondelete="RESTRICT",
    )
    op.create_foreign_key(
        "fk_agent_run_task_links_agent_run_scope",
        "agent_run_task_links",
        "agent_runs",
        ["organization_id", "project_id", "agent_run_id"],
        ["organization_id", "project_id", "id"],
        ondelete="RESTRICT",
    )


def downgrade() -> None:
    op.drop_constraint(
        "fk_agent_run_task_links_agent_run_scope",
        "agent_run_task_links",
        type_="foreignkey",
    )
    op.drop_constraint(
        "fk_agent_run_task_links_task_scope",
        "agent_run_task_links",
        type_="foreignkey",
    )
    op.drop_constraint(
        "fk_production_task_dependencies_depends_on_scope",
        "production_task_dependencies",
        type_="foreignkey",
    )
    op.drop_constraint(
        "fk_production_task_dependencies_task_scope",
        "production_task_dependencies",
        type_="foreignkey",
    )
    op.drop_constraint(
        "fk_production_task_events_task_scope",
        "production_task_events",
        type_="foreignkey",
    )
    op.drop_constraint(
        "fk_production_task_attempts_task_scope",
        "production_task_attempts",
        type_="foreignkey",
    )
    op.drop_constraint(
        "fk_production_tasks_project_scope",
        "production_tasks",
        type_="foreignkey",
    )
    op.drop_constraint(
        "fk_project_production_profiles_project_scope",
        "project_production_profiles",
        type_="foreignkey",
    )
    op.drop_constraint(
        "uq_production_tasks_organization_project_id",
        "production_tasks",
        type_="unique",
    )
    op.drop_constraint(
        "uq_agent_runs_organization_project_id",
        "agent_runs",
        type_="unique",
    )
    op.drop_constraint(
        "uq_projects_organization_id_id",
        "projects",
        type_="unique",
    )
    op.drop_column("production_task_attempts", "updated_at")
