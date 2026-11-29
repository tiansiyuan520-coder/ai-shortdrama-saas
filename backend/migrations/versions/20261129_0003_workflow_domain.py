"""Create workflow, node layout, node config, edge, and version tables.

Revision ID: 20261129_0003
Revises: 20261129_0002
Create Date: 2026-11-29
"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects import postgresql

revision: str = "20261129_0003"
down_revision: str | None = "20261129_0002"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None

UUID = postgresql.UUID(as_uuid=True)


def upgrade() -> None:
    op.create_table(
        "workflows",
        sa.Column("id", UUID, nullable=False),
        sa.Column("organization_id", UUID, nullable=False),
        sa.Column("project_id", UUID, nullable=False),
        sa.Column("name", sa.String(length=160), nullable=False),
        sa.Column("description", sa.Text(), nullable=False),
        sa.Column("schema_version", sa.Integer(), nullable=False),
        sa.Column(
            "viewport",
            postgresql.JSONB(astext_type=sa.Text()),
            server_default=sa.text("'{}'::jsonb"),
            nullable=False,
        ),
        sa.Column("revision", sa.Integer(), nullable=False),
        sa.Column("last_save_client_sequence", sa.Integer(), nullable=False),
        sa.Column("last_save_idempotency_key", sa.String(length=80), nullable=True),
        sa.Column("current_version_no", sa.Integer(), nullable=False),
        sa.Column("deleted_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column(
            "created_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False
        ),
        sa.Column(
            "updated_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False
        ),
        sa.CheckConstraint("revision >= 1", name="ck_workflows_revision_positive"),
        sa.CheckConstraint("schema_version >= 1", name="ck_workflows_schema_version_positive"),
        sa.CheckConstraint("current_version_no >= 0", name="ck_workflows_version_nonnegative"),
        sa.ForeignKeyConstraint(["project_id"], ["projects.id"], ondelete="CASCADE"),
        sa.PrimaryKeyConstraint("id"),
    )
    op.create_index(
        "ix_workflows_project_updated",
        "workflows",
        ["organization_id", "project_id", "updated_at"],
        unique=False,
    )

    op.create_table(
        "workflow_nodes",
        sa.Column("id", UUID, nullable=False),
        sa.Column("organization_id", UUID, nullable=False),
        sa.Column("project_id", UUID, nullable=False),
        sa.Column("workflow_id", UUID, nullable=False),
        sa.Column("node_type_id", sa.String(length=120), nullable=False),
        sa.Column("node_type_version", sa.Integer(), nullable=False),
        sa.Column("name", sa.String(length=160), nullable=False),
        sa.Column("position_x", sa.Float(), nullable=False),
        sa.Column("position_y", sa.Float(), nullable=False),
        sa.Column("width", sa.Float(), nullable=False),
        sa.Column("height", sa.Float(), nullable=False),
        sa.Column("z_index", sa.Integer(), nullable=False),
        sa.Column("parent_node_id", UUID, nullable=True),
        sa.Column("ref_type", sa.String(length=20), nullable=True),
        sa.Column("ref_id", UUID, nullable=True),
        sa.Column("node_revision", sa.Integer(), nullable=False),
        sa.Column("deleted_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column(
            "created_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False
        ),
        sa.Column(
            "updated_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False
        ),
        sa.CheckConstraint(
            "node_type_version >= 1", name="ck_workflow_nodes_type_version_positive"
        ),
        sa.CheckConstraint("node_revision >= 1", name="ck_workflow_nodes_revision_positive"),
        sa.CheckConstraint("width > 0 AND height > 0", name="ck_workflow_nodes_positive_size"),
        sa.CheckConstraint(
            "ref_type IS NULL OR ref_type IN "
            "('project', 'script', 'episode', 'character', 'scene', 'prop', 'media')",
            name="ck_workflow_nodes_ref_kind",
        ),
        sa.ForeignKeyConstraint(["project_id"], ["projects.id"], ondelete="CASCADE"),
        sa.ForeignKeyConstraint(["workflow_id"], ["workflows.id"], ondelete="CASCADE"),
        sa.PrimaryKeyConstraint("id"),
    )
    op.create_index(
        "ix_workflow_nodes_workflow",
        "workflow_nodes",
        ["workflow_id", "deleted_at"],
        unique=False,
    )
    op.create_index("ix_workflow_nodes_ref", "workflow_nodes", ["ref_type", "ref_id"], unique=False)
    op.create_foreign_key(
        "fk_workflow_nodes_parent",
        "workflow_nodes",
        "workflow_nodes",
        ["parent_node_id"],
        ["id"],
        ondelete="SET NULL",
    )

    op.create_table(
        "workflow_node_configs",
        sa.Column("node_id", UUID, nullable=False),
        sa.Column("organization_id", UUID, nullable=False),
        sa.Column("project_id", UUID, nullable=False),
        sa.Column("workflow_id", UUID, nullable=False),
        sa.Column(
            "parameters",
            postgresql.JSONB(astext_type=sa.Text()),
            server_default=sa.text("'{}'::jsonb"),
            nullable=False,
        ),
        sa.Column(
            "input_config",
            postgresql.JSONB(astext_type=sa.Text()),
            server_default=sa.text("'{}'::jsonb"),
            nullable=False,
        ),
        sa.Column(
            "output_config",
            postgresql.JSONB(astext_type=sa.Text()),
            server_default=sa.text("'{}'::jsonb"),
            nullable=False,
        ),
        sa.Column("text_content", sa.Text(), nullable=False),
        sa.Column("schema_version", sa.Integer(), nullable=False),
        sa.Column("config_revision", sa.Integer(), nullable=False),
        sa.Column("deleted_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column(
            "created_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False
        ),
        sa.Column(
            "updated_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False
        ),
        sa.CheckConstraint("schema_version >= 1", name="ck_workflow_node_configs_schema_version"),
        sa.CheckConstraint("config_revision >= 1", name="ck_workflow_node_configs_revision"),
        sa.CheckConstraint(
            "pg_column_size(parameters) + pg_column_size(input_config) + "
            "pg_column_size(output_config) <= 65536 + length(text_content)",
            name="ck_workflow_node_configs_size",
        ),
        sa.ForeignKeyConstraint(["node_id"], ["workflow_nodes.id"], ondelete="CASCADE"),
        sa.ForeignKeyConstraint(["project_id"], ["projects.id"], ondelete="CASCADE"),
        sa.ForeignKeyConstraint(["workflow_id"], ["workflows.id"], ondelete="CASCADE"),
        sa.PrimaryKeyConstraint("node_id"),
    )
    op.create_index(
        "ix_workflow_node_configs_workflow",
        "workflow_node_configs",
        ["workflow_id"],
        unique=False,
    )

    op.create_table(
        "workflow_edges",
        sa.Column("id", UUID, nullable=False),
        sa.Column("organization_id", UUID, nullable=False),
        sa.Column("project_id", UUID, nullable=False),
        sa.Column("workflow_id", UUID, nullable=False),
        sa.Column("source_node_id", UUID, nullable=False),
        sa.Column("source_port_id", sa.String(length=120), nullable=False),
        sa.Column("target_node_id", UUID, nullable=False),
        sa.Column("target_port_id", sa.String(length=120), nullable=False),
        sa.Column("edge_type", sa.String(length=40), nullable=False),
        sa.Column("data_type", sa.String(length=20), nullable=False),
        sa.Column(
            "created_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False
        ),
        sa.Column("deleted_at", sa.DateTime(timezone=True), nullable=True),
        sa.CheckConstraint(
            "edge_type IN ('flow', 'dependency', 'reference')", name="ck_workflow_edges_type"
        ),
        sa.ForeignKeyConstraint(["project_id"], ["projects.id"], ondelete="CASCADE"),
        sa.ForeignKeyConstraint(["workflow_id"], ["workflows.id"], ondelete="CASCADE"),
        sa.ForeignKeyConstraint(["source_node_id"], ["workflow_nodes.id"], ondelete="CASCADE"),
        sa.ForeignKeyConstraint(["target_node_id"], ["workflow_nodes.id"], ondelete="CASCADE"),
        sa.PrimaryKeyConstraint("id"),
    )
    op.create_index(
        "ix_workflow_edges_workflow",
        "workflow_edges",
        ["workflow_id", "deleted_at"],
        unique=False,
    )
    op.create_index(
        "ix_workflow_edges_active_ports",
        "workflow_edges",
        [
            "workflow_id",
            "source_node_id",
            "source_port_id",
            "target_node_id",
            "target_port_id",
        ],
        unique=False,
    )

    op.create_table(
        "workflow_versions",
        sa.Column("id", UUID, nullable=False),
        sa.Column("organization_id", UUID, nullable=False),
        sa.Column("project_id", UUID, nullable=False),
        sa.Column("workflow_id", UUID, nullable=False),
        sa.Column("version_no", sa.Integer(), nullable=False),
        sa.Column("summary", sa.String(length=240), nullable=False),
        sa.Column("base_revision", sa.Integer(), nullable=False),
        sa.Column("restored_from_version", sa.Integer(), nullable=True),
        sa.Column("operator_ref", sa.String(length=80), nullable=True),
        sa.Column("restore_reason", sa.String(length=240), nullable=True),
        sa.Column("snapshot", postgresql.JSONB(astext_type=sa.Text()), nullable=False),
        sa.Column(
            "created_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False
        ),
        sa.ForeignKeyConstraint(["project_id"], ["projects.id"], ondelete="CASCADE"),
        sa.ForeignKeyConstraint(["workflow_id"], ["workflows.id"], ondelete="CASCADE"),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint("workflow_id", "version_no", name="uq_workflow_versions_number"),
    )
    op.create_index(
        "ix_workflow_versions_workflow",
        "workflow_versions",
        ["workflow_id", "version_no"],
        unique=False,
    )


def downgrade() -> None:
    op.drop_index("ix_workflow_versions_workflow", table_name="workflow_versions")
    op.drop_table("workflow_versions")
    op.drop_index("ix_workflow_edges_active_ports", table_name="workflow_edges")
    op.drop_index("ix_workflow_edges_workflow", table_name="workflow_edges")
    op.drop_table("workflow_edges")
    op.drop_index("ix_workflow_node_configs_workflow", table_name="workflow_node_configs")
    op.drop_table("workflow_node_configs")
    op.drop_constraint("fk_workflow_nodes_parent", "workflow_nodes", type_="foreignkey")
    op.drop_index("ix_workflow_nodes_ref", table_name="workflow_nodes")
    op.drop_index("ix_workflow_nodes_workflow", table_name="workflow_nodes")
    op.drop_table("workflow_nodes")
    op.drop_index("ix_workflows_project_updated", table_name="workflows")
    op.drop_table("workflows")
