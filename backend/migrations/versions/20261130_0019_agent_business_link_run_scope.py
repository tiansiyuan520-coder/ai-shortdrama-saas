"""Bind Agent invocation business links to the scoped Agent Run.

Revision ID: 20261130_0019
Revises: 20261130_0018
Create Date: 2026-11-30 12:50:00.000000
"""

from collections.abc import Sequence

from alembic import op

revision: str = "20261130_0019"
down_revision: str | None = "20261130_0018"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.create_foreign_key(
        "fk_agent_invocation_business_links_run_scope",
        "agent_invocation_business_links",
        "agent_runs",
        ["organization_id", "project_id", "run_id"],
        ["organization_id", "project_id", "id"],
        ondelete="RESTRICT",
    )


def downgrade() -> None:
    op.drop_constraint(
        "fk_agent_invocation_business_links_run_scope",
        "agent_invocation_business_links",
        type_="foreignkey",
    )
