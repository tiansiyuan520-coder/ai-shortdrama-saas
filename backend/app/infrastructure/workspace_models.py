from datetime import datetime
from uuid import UUID, uuid4

from sqlalchemy import (
    CheckConstraint,
    DateTime,
    ForeignKeyConstraint,
    Index,
    String,
    UniqueConstraint,
    func,
)
from sqlalchemy.dialects.postgresql import UUID as PostgreSQLUUID
from sqlalchemy.orm import Mapped, mapped_column

from app.infrastructure.database_models import Base


class ProjectWorkspaceState(Base):
    """Thin per-user continuation state; business content stays in its owning table."""

    __tablename__ = "project_workspace_states"
    __table_args__ = (
        CheckConstraint(
            "workspace_mode IN ('OVERVIEW', 'AI_DIRECTOR', 'STANDARD_WORKBENCH', 'CANVAS')",
            name="ck_project_workspace_states_mode",
        ),
        UniqueConstraint(
            "organization_id",
            "project_id",
            "user_ref",
            name="uq_project_workspace_states_user",
        ),
        UniqueConstraint(
            "organization_id",
            "project_id",
            "id",
            name="uq_project_workspace_states_scope_id",
        ),
        ForeignKeyConstraint(
            ["organization_id", "project_id"],
            ["projects.organization_id", "projects.id"],
            name="fk_project_workspace_states_project_scope",
            ondelete="CASCADE",
        ),
        ForeignKeyConstraint(
            ["organization_id", "project_id", "current_script_id"],
            ["scripts.organization_id", "scripts.project_id", "scripts.id"],
            name="fk_project_workspace_states_script_scope",
            ondelete="RESTRICT",
        ),
        ForeignKeyConstraint(
            ["organization_id", "project_id", "current_episode_id"],
            ["episodes.organization_id", "episodes.project_id", "episodes.id"],
            name="fk_project_workspace_states_episode_scope",
            ondelete="RESTRICT",
        ),
        ForeignKeyConstraint(
            ["organization_id", "project_id", "current_asset_id"],
            ["assets.organization_id", "assets.project_id", "assets.id"],
            name="fk_project_workspace_states_asset_scope",
            ondelete="RESTRICT",
        ),
        ForeignKeyConstraint(
            ["organization_id", "project_id", "current_storyboard_id"],
            ["storyboards.organization_id", "storyboards.project_id", "storyboards.id"],
            name="fk_project_workspace_states_storyboard_scope",
            ondelete="RESTRICT",
        ),
        ForeignKeyConstraint(
            ["organization_id", "project_id", "current_shot_id"],
            ["shots.organization_id", "shots.project_id", "shots.id"],
            name="fk_project_workspace_states_shot_scope",
            ondelete="RESTRICT",
        ),
        ForeignKeyConstraint(
            ["organization_id", "project_id", "current_workflow_id"],
            ["workflows.organization_id", "workflows.project_id", "workflows.id"],
            name="fk_project_workspace_states_workflow_scope",
            ondelete="RESTRICT",
        ),
        Index(
            "ix_project_workspace_states_project_user",
            "organization_id",
            "project_id",
            "user_ref",
        ),
    )

    id: Mapped[UUID] = mapped_column(PostgreSQLUUID(as_uuid=True), primary_key=True, default=uuid4)
    organization_id: Mapped[UUID] = mapped_column(PostgreSQLUUID(as_uuid=True), nullable=False)
    project_id: Mapped[UUID] = mapped_column(PostgreSQLUUID(as_uuid=True), nullable=False)
    user_ref: Mapped[str] = mapped_column(String(120), nullable=False)
    workspace_mode: Mapped[str] = mapped_column(
        String(30), nullable=False, default="STANDARD_WORKBENCH"
    )
    current_script_id: Mapped[UUID | None] = mapped_column(PostgreSQLUUID(as_uuid=True))
    current_episode_id: Mapped[UUID | None] = mapped_column(PostgreSQLUUID(as_uuid=True))
    current_asset_id: Mapped[UUID | None] = mapped_column(PostgreSQLUUID(as_uuid=True))
    current_storyboard_id: Mapped[UUID | None] = mapped_column(PostgreSQLUUID(as_uuid=True))
    current_shot_id: Mapped[UUID | None] = mapped_column(PostgreSQLUUID(as_uuid=True))
    current_workflow_id: Mapped[UUID | None] = mapped_column(PostgreSQLUUID(as_uuid=True))
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), nullable=False
    )
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        server_default=func.now(),
        onupdate=func.now(),
        nullable=False,
    )
