"""Add task-oriented text generation drafts and immutable revisions.

Revision ID: 20261201_0031
Revises: 20261201_0030
Create Date: 2026-12-01 12:00:00.000000
"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects import postgresql

revision: str = "20261201_0031"
down_revision: str | None = "20261201_0030"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.create_table(
        "text_generation_drafts",
        sa.Column("id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("organization_id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("project_id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("task_type", sa.String(length=40), nullable=False),
        sa.Column("target_type", sa.String(length=20), nullable=False),
        sa.Column("target_id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column(
            "status", sa.String(length=20), server_default=sa.text("'DRAFT'"), nullable=False
        ),
        sa.Column("current_revision_no", sa.Integer(), server_default=sa.text("1"), nullable=False),
        sa.Column("accepted_version_id", postgresql.UUID(as_uuid=True), nullable=True),
        sa.Column("accepted_version_type", sa.String(length=40), nullable=True),
        sa.Column("accept_mode", sa.String(length=40), nullable=False),
        sa.Column("idempotency_key", sa.String(length=120), nullable=False),
        sa.Column("request_digest", sa.String(length=64), nullable=False),
        sa.Column("created_by", sa.String(length=120), nullable=False),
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
        sa.Column("accepted_at", sa.DateTime(timezone=True), nullable=True),
        sa.CheckConstraint(
            "status IN ('DRAFT', 'ACCEPTED', 'REJECTED')",
            name="ck_text_generation_drafts_status",
        ),
        sa.CheckConstraint(
            "task_type IN ("
            "'STORY_DIRECTION_CARD', 'CHARACTER_CARD', 'EPISODE_OUTLINE', 'SCRIPT_DRAFT', "
            "'STORYBOARD_BREAKDOWN', 'CONTINUITY_CHECK', 'LOCAL_REWRITE')",
            name="ck_text_generation_drafts_task_type",
        ),
        sa.CheckConstraint(
            "target_type IN ('PROJECT', 'SCRIPT', 'EPISODE', 'ASSET', 'STORYBOARD', 'SHOT')",
            name="ck_text_generation_drafts_target_type",
        ),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint(
            "organization_id",
            "project_id",
            "id",
            name="uq_text_generation_drafts_scope_id",
        ),
        sa.UniqueConstraint(
            "project_id",
            "idempotency_key",
            name="uq_text_generation_drafts_idempotency",
        ),
        sa.ForeignKeyConstraint(
            ["organization_id", "project_id"],
            ["projects.organization_id", "projects.id"],
            name="fk_text_generation_drafts_project_scope",
            ondelete="RESTRICT",
        ),
    )
    op.create_index(
        "ix_text_generation_drafts_project_created",
        "text_generation_drafts",
        ["organization_id", "project_id", "created_at"],
    )
    op.create_index(
        "ix_text_generation_drafts_project_target",
        "text_generation_drafts",
        ["project_id", "target_type", "target_id"],
    )

    op.create_table(
        "text_generation_draft_revisions",
        sa.Column("id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("organization_id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("project_id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("draft_id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("revision_no", sa.Integer(), nullable=False),
        sa.Column(
            "origin", sa.String(length=20), server_default=sa.text("'MODEL'"), nullable=False
        ),
        sa.Column(
            "task_profile", sa.String(length=20), server_default=sa.text("'FAST'"), nullable=False
        ),
        sa.Column("input_summary", sa.Text(), server_default=sa.text("''"), nullable=False),
        sa.Column(
            "context_refs",
            postgresql.JSONB(astext_type=sa.Text()),
            server_default=sa.text("'{}'::jsonb"),
            nullable=False,
        ),
        sa.Column("source_version_id", postgresql.UUID(as_uuid=True), nullable=True),
        sa.Column("structured_payload", postgresql.JSONB(astext_type=sa.Text()), nullable=False),
        sa.Column("diff_vs_previous", sa.Text(), server_default=sa.text("''"), nullable=False),
        sa.Column(
            "model_name", sa.String(length=160), server_default=sa.text("''"), nullable=False
        ),
        sa.Column("provider", sa.String(length=60), server_default=sa.text("''"), nullable=False),
        sa.Column("input_tokens", sa.Integer(), server_default=sa.text("0"), nullable=False),
        sa.Column("output_tokens", sa.Integer(), server_default=sa.text("0"), nullable=False),
        sa.Column("duration_ms", sa.Integer(), server_default=sa.text("0"), nullable=False),
        sa.Column("request_id", sa.String(length=160), nullable=True),
        sa.Column(
            "status", sa.String(length=20), server_default=sa.text("'DRAFT'"), nullable=False
        ),
        sa.Column("error_code", sa.String(length=80), nullable=True),
        sa.Column("error_summary", sa.Text(), nullable=True),
        sa.Column("created_by", sa.String(length=120), nullable=False),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.CheckConstraint(
            "origin IN ('MODEL', 'USER_EDIT')",
            name="ck_text_generation_draft_revisions_origin",
        ),
        sa.CheckConstraint(
            "task_profile IN ('FAST', 'DEEP')",
            name="ck_text_generation_draft_revisions_task_profile",
        ),
        sa.CheckConstraint(
            "status IN ('DRAFT', 'ERROR')",
            name="ck_text_generation_draft_revisions_status",
        ),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint(
            "draft_id",
            "revision_no",
            name="uq_text_generation_draft_revisions_draft_revision",
        ),
        sa.ForeignKeyConstraint(
            ["organization_id", "project_id"],
            ["projects.organization_id", "projects.id"],
            name="fk_text_generation_draft_revisions_project_scope",
            ondelete="RESTRICT",
        ),
        sa.ForeignKeyConstraint(
            ["organization_id", "project_id", "draft_id"],
            [
                "text_generation_drafts.organization_id",
                "text_generation_drafts.project_id",
                "text_generation_drafts.id",
            ],
            name="fk_text_generation_draft_revisions_draft_scope",
            ondelete="RESTRICT",
        ),
    )
    op.create_index(
        "ix_text_generation_draft_revisions_draft",
        "text_generation_draft_revisions",
        ["draft_id", "revision_no"],
    )

    op.execute(
        """
        CREATE FUNCTION prevent_text_generation_revision_mutation()
        RETURNS trigger AS $$
        BEGIN
            RAISE EXCEPTION 'text generation draft revisions are immutable';
        END;
        $$ LANGUAGE plpgsql;
        """
    )
    op.execute(
        """
        CREATE TRIGGER text_generation_draft_revisions_immutable
        BEFORE UPDATE OR DELETE ON text_generation_draft_revisions
        FOR EACH ROW EXECUTE FUNCTION prevent_text_generation_revision_mutation();
        """
    )


def downgrade() -> None:
    op.execute(
        "DROP TRIGGER IF EXISTS text_generation_draft_revisions_immutable "
        "ON text_generation_draft_revisions"
    )
    op.execute("DROP FUNCTION IF EXISTS prevent_text_generation_revision_mutation()")
    op.drop_index(
        "ix_text_generation_draft_revisions_draft",
        table_name="text_generation_draft_revisions",
    )
    op.drop_table("text_generation_draft_revisions")
    op.drop_index(
        "ix_text_generation_drafts_project_target",
        table_name="text_generation_drafts",
    )
    op.drop_index(
        "ix_text_generation_drafts_project_created",
        table_name="text_generation_drafts",
    )
    op.drop_table("text_generation_drafts")
