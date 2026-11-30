from datetime import datetime
from uuid import UUID, uuid4

from sqlalchemy import (
    CheckConstraint,
    DateTime,
    ForeignKey,
    ForeignKeyConstraint,
    Index,
    Integer,
    String,
    Text,
    UniqueConstraint,
    func,
)
from sqlalchemy.dialects.postgresql import UUID as PostgreSQLUUID
from sqlalchemy.orm import Mapped, mapped_column

from app.infrastructure.database_models import Base


class StoryboardScopedColumns:
    id: Mapped[UUID] = mapped_column(PostgreSQLUUID(as_uuid=True), primary_key=True, default=uuid4)
    organization_id: Mapped[UUID] = mapped_column(PostgreSQLUUID(as_uuid=True), nullable=False)
    project_id: Mapped[UUID] = mapped_column(
        PostgreSQLUUID(as_uuid=True),
        ForeignKey("projects.id", ondelete="RESTRICT"),
        nullable=False,
    )


class OrderedStableColumns(StoryboardScopedColumns):
    episode_id: Mapped[UUID] = mapped_column(
        PostgreSQLUUID(as_uuid=True),
        ForeignKey("episodes.id", ondelete="RESTRICT"),
        nullable=False,
    )
    name: Mapped[str] = mapped_column(String(160), nullable=False)
    item_order: Mapped[int] = mapped_column(Integer(), nullable=False, default=0)
    status: Mapped[str] = mapped_column(String(20), nullable=False, default="DRAFT")
    current_version_id: Mapped[UUID | None] = mapped_column(PostgreSQLUUID(as_uuid=True))
    revision: Mapped[int] = mapped_column(Integer(), nullable=False, default=1)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), nullable=False
    )
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        server_default=func.now(),
        onupdate=func.now(),
        nullable=False,
    )


class StoryboardVersionColumns(StoryboardScopedColumns):
    version_no: Mapped[int] = mapped_column(Integer(), nullable=False)
    content_digest: Mapped[str] = mapped_column(String(64), nullable=False)
    basis_digest: Mapped[str] = mapped_column(String(64), nullable=False)
    created_by: Mapped[str] = mapped_column(String(120), nullable=False, default="development-user")
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), nullable=False
    )


class Scene(Base, OrderedStableColumns):
    __tablename__ = "scenes"
    __table_args__ = (
        CheckConstraint("revision >= 1", name="ck_scenes_revision"),
        CheckConstraint("status IN ('DRAFT', 'ACTIVE', 'ARCHIVED')", name="ck_scenes_status"),
        CheckConstraint("item_order >= 0", name="ck_scenes_order"),
        UniqueConstraint("episode_id", "name", name="uq_scenes_episode_name"),
        UniqueConstraint(
            "organization_id",
            "project_id",
            "id",
            name="uq_scenes_scope_id",
        ),
        UniqueConstraint(
            "organization_id",
            "project_id",
            "episode_id",
            "id",
            name="uq_scenes_scope_episode_id",
        ),
        UniqueConstraint(
            "organization_id",
            "project_id",
            "episode_id",
            "item_order",
            name="uq_scenes_episode_order",
            deferrable=True,
            initially="DEFERRED",
        ),
        ForeignKeyConstraint(
            ["organization_id", "project_id"],
            ["projects.organization_id", "projects.id"],
            name="fk_scenes_project_scope",
            ondelete="RESTRICT",
        ),
        ForeignKeyConstraint(
            ["organization_id", "project_id", "episode_id"],
            ["episodes.organization_id", "episodes.project_id", "episodes.id"],
            name="fk_scenes_episode_scope",
            ondelete="RESTRICT",
        ),
        ForeignKeyConstraint(
            ["id", "current_version_id"],
            ["scene_versions.scene_id", "scene_versions.id"],
            name="fk_scenes_current_version",
            ondelete="RESTRICT",
            use_alter=True,
            deferrable=True,
            initially="DEFERRED",
        ),
    )


class SceneVersion(Base, StoryboardVersionColumns):
    __tablename__ = "scene_versions"
    __table_args__ = (
        CheckConstraint("version_no >= 1", name="ck_scene_versions_number"),
        CheckConstraint("scene_order >= 0", name="ck_scene_versions_order"),
        CheckConstraint(
            "interior_exterior IN ('INTERIOR', 'EXTERIOR', 'MIXED', 'UNSPECIFIED')",
            name="ck_scene_versions_interior_exterior",
        ),
        UniqueConstraint("scene_id", "version_no", name="uq_scene_versions_number"),
        UniqueConstraint("scene_id", "id", name="uq_scene_versions_parent_id"),
        UniqueConstraint("organization_id", "project_id", "id", name="uq_scene_versions_scope_id"),
        UniqueConstraint(
            "organization_id",
            "project_id",
            "episode_id",
            "id",
            name="uq_scene_versions_scope_episode_id",
        ),
        UniqueConstraint(
            "organization_id",
            "project_id",
            "scene_id",
            "id",
            name="uq_scene_versions_scope_scene_id",
        ),
        ForeignKeyConstraint(
            ["organization_id", "project_id"],
            ["projects.organization_id", "projects.id"],
            name="fk_scene_versions_project_scope",
            ondelete="RESTRICT",
        ),
        ForeignKeyConstraint(
            ["organization_id", "project_id", "episode_id"],
            ["episodes.organization_id", "episodes.project_id", "episodes.id"],
            name="fk_scene_versions_episode_scope",
            ondelete="RESTRICT",
        ),
        ForeignKeyConstraint(
            ["organization_id", "project_id", "scene_id"],
            ["scenes.organization_id", "scenes.project_id", "scenes.id"],
            name="fk_scene_versions_parent_scope",
            ondelete="RESTRICT",
        ),
    )
    scene_id: Mapped[UUID] = mapped_column(PostgreSQLUUID(as_uuid=True), nullable=False)
    episode_id: Mapped[UUID] = mapped_column(PostgreSQLUUID(as_uuid=True), nullable=False)
    scene_order: Mapped[int] = mapped_column(Integer(), nullable=False)
    title: Mapped[str] = mapped_column(String(200), nullable=False)
    dramatic_purpose: Mapped[str] = mapped_column(Text(), nullable=False, default="")
    summary: Mapped[str] = mapped_column(Text(), nullable=False, default="")
    time_text: Mapped[str] = mapped_column(String(120), nullable=False, default="")
    location_text: Mapped[str] = mapped_column(String(240), nullable=False, default="")
    interior_exterior: Mapped[str] = mapped_column(
        String(20), nullable=False, default="UNSPECIFIED"
    )
    conflict: Mapped[str] = mapped_column(Text(), nullable=False, default="")
    turning_point: Mapped[str] = mapped_column(Text(), nullable=False, default="")
    entrance_state: Mapped[str] = mapped_column(Text(), nullable=False, default="")
    exit_state: Mapped[str] = mapped_column(Text(), nullable=False, default="")


class SceneAssetRef(Base, StoryboardScopedColumns):
    __tablename__ = "scene_asset_refs"
    __table_args__ = (
        CheckConstraint("ordinal >= 0", name="ck_scene_asset_refs_ordinal"),
        UniqueConstraint(
            "scene_version_id",
            "scene_asset_id",
            "role",
            name="uq_scene_asset_refs_target_role",
        ),
        UniqueConstraint("scene_version_id", "ordinal", name="uq_scene_asset_refs_ordinal"),
        ForeignKeyConstraint(
            ["organization_id", "project_id", "scene_id", "scene_version_id"],
            [
                "scene_versions.organization_id",
                "scene_versions.project_id",
                "scene_versions.scene_id",
                "scene_versions.id",
            ],
            name="fk_scene_asset_refs_version_scope",
            ondelete="RESTRICT",
        ),
        ForeignKeyConstraint(
            ["organization_id", "project_id", "scene_asset_id", "asset_version_id"],
            [
                "asset_versions.organization_id",
                "asset_versions.project_id",
                "asset_versions.asset_id",
                "asset_versions.id",
            ],
            name="fk_scene_asset_refs_asset_version_scope",
            ondelete="RESTRICT",
        ),
        ForeignKeyConstraint(
            [
                "organization_id",
                "project_id",
                "scene_asset_id",
                "variant_version_id",
            ],
            [
                "asset_variant_versions.organization_id",
                "asset_variant_versions.project_id",
                "asset_variant_versions.asset_id",
                "asset_variant_versions.id",
            ],
            name="fk_scene_asset_refs_variant_scope",
            ondelete="RESTRICT",
        ),
    )
    scene_id: Mapped[UUID] = mapped_column(PostgreSQLUUID(as_uuid=True), nullable=False)
    scene_version_id: Mapped[UUID] = mapped_column(PostgreSQLUUID(as_uuid=True), nullable=False)
    scene_asset_id: Mapped[UUID] = mapped_column(PostgreSQLUUID(as_uuid=True), nullable=False)
    asset_version_id: Mapped[UUID] = mapped_column(PostgreSQLUUID(as_uuid=True), nullable=False)
    variant_version_id: Mapped[UUID | None] = mapped_column(PostgreSQLUUID(as_uuid=True))
    role: Mapped[str] = mapped_column(String(80), nullable=False, default="PRIMARY")
    ordinal: Mapped[int] = mapped_column(Integer(), nullable=False, default=0)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), nullable=False
    )


class SceneCharacterRef(Base, StoryboardScopedColumns):
    __tablename__ = "scene_character_refs"
    __table_args__ = (
        CheckConstraint("ordinal >= 0", name="ck_scene_character_refs_ordinal"),
        UniqueConstraint(
            "scene_version_id",
            "character_asset_id",
            "role",
            name="uq_scene_character_refs_target_role",
        ),
        UniqueConstraint("scene_version_id", "ordinal", name="uq_scene_character_refs_ordinal"),
        ForeignKeyConstraint(
            ["organization_id", "project_id", "scene_id", "scene_version_id"],
            [
                "scene_versions.organization_id",
                "scene_versions.project_id",
                "scene_versions.scene_id",
                "scene_versions.id",
            ],
            name="fk_scene_character_refs_version_scope",
            ondelete="RESTRICT",
        ),
        ForeignKeyConstraint(
            [
                "organization_id",
                "project_id",
                "character_asset_id",
                "character_asset_version_id",
            ],
            [
                "asset_versions.organization_id",
                "asset_versions.project_id",
                "asset_versions.asset_id",
                "asset_versions.id",
            ],
            name="fk_scene_character_refs_asset_version_scope",
            ondelete="RESTRICT",
        ),
        ForeignKeyConstraint(
            [
                "organization_id",
                "project_id",
                "character_asset_id",
                "character_state_version_id",
            ],
            [
                "character_state_versions.organization_id",
                "character_state_versions.project_id",
                "character_state_versions.character_asset_id",
                "character_state_versions.id",
            ],
            name="fk_scene_character_refs_state_scope",
            ondelete="RESTRICT",
        ),
    )
    scene_id: Mapped[UUID] = mapped_column(PostgreSQLUUID(as_uuid=True), nullable=False)
    scene_version_id: Mapped[UUID] = mapped_column(PostgreSQLUUID(as_uuid=True), nullable=False)
    character_asset_id: Mapped[UUID] = mapped_column(PostgreSQLUUID(as_uuid=True), nullable=False)
    character_asset_version_id: Mapped[UUID] = mapped_column(
        PostgreSQLUUID(as_uuid=True), nullable=False
    )
    character_state_version_id: Mapped[UUID | None] = mapped_column(PostgreSQLUUID(as_uuid=True))
    role: Mapped[str] = mapped_column(String(80), nullable=False, default="PARTICIPANT")
    ordinal: Mapped[int] = mapped_column(Integer(), nullable=False, default=0)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), nullable=False
    )


class ScenePropRef(Base, StoryboardScopedColumns):
    __tablename__ = "scene_prop_refs"
    __table_args__ = (
        CheckConstraint("ordinal >= 0", name="ck_scene_prop_refs_ordinal"),
        UniqueConstraint(
            "scene_version_id",
            "prop_asset_id",
            "role",
            name="uq_scene_prop_refs_target_role",
        ),
        UniqueConstraint("scene_version_id", "ordinal", name="uq_scene_prop_refs_ordinal"),
        ForeignKeyConstraint(
            ["organization_id", "project_id", "scene_id", "scene_version_id"],
            [
                "scene_versions.organization_id",
                "scene_versions.project_id",
                "scene_versions.scene_id",
                "scene_versions.id",
            ],
            name="fk_scene_prop_refs_version_scope",
            ondelete="RESTRICT",
        ),
        ForeignKeyConstraint(
            ["organization_id", "project_id", "prop_asset_id", "asset_version_id"],
            [
                "asset_versions.organization_id",
                "asset_versions.project_id",
                "asset_versions.asset_id",
                "asset_versions.id",
            ],
            name="fk_scene_prop_refs_asset_version_scope",
            ondelete="RESTRICT",
        ),
        ForeignKeyConstraint(
            [
                "organization_id",
                "project_id",
                "prop_asset_id",
                "variant_version_id",
            ],
            [
                "asset_variant_versions.organization_id",
                "asset_variant_versions.project_id",
                "asset_variant_versions.asset_id",
                "asset_variant_versions.id",
            ],
            name="fk_scene_prop_refs_variant_scope",
            ondelete="RESTRICT",
        ),
    )
    scene_id: Mapped[UUID] = mapped_column(PostgreSQLUUID(as_uuid=True), nullable=False)
    scene_version_id: Mapped[UUID] = mapped_column(PostgreSQLUUID(as_uuid=True), nullable=False)
    prop_asset_id: Mapped[UUID] = mapped_column(PostgreSQLUUID(as_uuid=True), nullable=False)
    asset_version_id: Mapped[UUID] = mapped_column(PostgreSQLUUID(as_uuid=True), nullable=False)
    variant_version_id: Mapped[UUID | None] = mapped_column(PostgreSQLUUID(as_uuid=True))
    role: Mapped[str] = mapped_column(String(80), nullable=False, default="PRIMARY")
    ordinal: Mapped[int] = mapped_column(Integer(), nullable=False, default=0)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), nullable=False
    )


class SceneScriptLink(Base, StoryboardScopedColumns):
    __tablename__ = "scene_script_links"
    __table_args__ = (
        CheckConstraint("ordinal >= 0", name="ck_scene_script_links_ordinal"),
        UniqueConstraint(
            "scene_version_id",
            "structured_script_version_id",
            "script_scene_id",
            name="uq_scene_script_links_target",
        ),
        UniqueConstraint("scene_version_id", "ordinal", name="uq_scene_script_links_ordinal"),
        ForeignKeyConstraint(
            ["organization_id", "project_id", "scene_id", "scene_version_id"],
            [
                "scene_versions.organization_id",
                "scene_versions.project_id",
                "scene_versions.scene_id",
                "scene_versions.id",
            ],
            name="fk_scene_script_links_version_scope",
            ondelete="RESTRICT",
        ),
        ForeignKeyConstraint(
            [
                "organization_id",
                "project_id",
                "structured_script_version_id",
                "script_scene_id",
            ],
            [
                "script_scenes.organization_id",
                "script_scenes.project_id",
                "script_scenes.structured_script_version_id",
                "script_scenes.id",
            ],
            name="fk_scene_script_links_scene_scope",
            ondelete="RESTRICT",
        ),
    )
    scene_id: Mapped[UUID] = mapped_column(PostgreSQLUUID(as_uuid=True), nullable=False)
    scene_version_id: Mapped[UUID] = mapped_column(PostgreSQLUUID(as_uuid=True), nullable=False)
    structured_script_version_id: Mapped[UUID] = mapped_column(
        PostgreSQLUUID(as_uuid=True), nullable=False
    )
    script_scene_id: Mapped[UUID] = mapped_column(PostgreSQLUUID(as_uuid=True), nullable=False)
    ordinal: Mapped[int] = mapped_column(Integer(), nullable=False, default=0)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), nullable=False
    )


class StoryEvent(Base, OrderedStableColumns):
    __tablename__ = "story_events"
    __table_args__ = (
        CheckConstraint("revision >= 1", name="ck_story_events_revision"),
        CheckConstraint(
            "status IN ('DRAFT', 'ACTIVE', 'ARCHIVED')",
            name="ck_story_events_status",
        ),
        CheckConstraint("item_order >= 0", name="ck_story_events_order"),
        UniqueConstraint("episode_id", "name", name="uq_story_events_episode_name"),
        UniqueConstraint("organization_id", "project_id", "id", name="uq_story_events_scope_id"),
        UniqueConstraint(
            "organization_id",
            "project_id",
            "episode_id",
            "id",
            name="uq_story_events_scope_episode_id",
        ),
        UniqueConstraint(
            "organization_id",
            "project_id",
            "episode_id",
            "item_order",
            name="uq_story_events_episode_order",
            deferrable=True,
            initially="DEFERRED",
        ),
        ForeignKeyConstraint(
            ["organization_id", "project_id", "episode_id"],
            ["episodes.organization_id", "episodes.project_id", "episodes.id"],
            name="fk_story_events_episode_scope",
            ondelete="RESTRICT",
        ),
        ForeignKeyConstraint(
            ["organization_id", "project_id", "episode_id", "scene_id"],
            [
                "scenes.organization_id",
                "scenes.project_id",
                "scenes.episode_id",
                "scenes.id",
            ],
            name="fk_story_events_scene_scope",
            ondelete="RESTRICT",
        ),
        ForeignKeyConstraint(
            ["id", "current_version_id"],
            ["story_event_versions.event_id", "story_event_versions.id"],
            name="fk_story_events_current_version",
            ondelete="RESTRICT",
            use_alter=True,
            deferrable=True,
            initially="DEFERRED",
        ),
    )
    scene_id: Mapped[UUID | None] = mapped_column(PostgreSQLUUID(as_uuid=True))


class StoryEventVersion(Base, StoryboardVersionColumns):
    __tablename__ = "story_event_versions"
    __table_args__ = (
        CheckConstraint("version_no >= 1", name="ck_story_event_versions_number"),
        UniqueConstraint("event_id", "version_no", name="uq_story_event_versions_number"),
        UniqueConstraint("event_id", "id", name="uq_story_event_versions_parent_id"),
        UniqueConstraint(
            "organization_id",
            "project_id",
            "id",
            name="uq_story_event_versions_scope_id",
        ),
        UniqueConstraint(
            "organization_id",
            "project_id",
            "episode_id",
            "id",
            name="uq_story_event_versions_scope_episode_id",
        ),
        UniqueConstraint(
            "organization_id",
            "project_id",
            "episode_id",
            "event_id",
            "id",
            name="uq_story_event_versions_scope_event_id",
        ),
        ForeignKeyConstraint(
            ["organization_id", "project_id", "episode_id"],
            ["episodes.organization_id", "episodes.project_id", "episodes.id"],
            name="fk_story_event_versions_episode_scope",
            ondelete="RESTRICT",
        ),
        ForeignKeyConstraint(
            ["organization_id", "project_id", "event_id"],
            [
                "story_events.organization_id",
                "story_events.project_id",
                "story_events.id",
            ],
            name="fk_story_event_versions_parent_scope",
            ondelete="RESTRICT",
        ),
        ForeignKeyConstraint(
            ["organization_id", "project_id", "episode_id", "scene_id"],
            [
                "scenes.organization_id",
                "scenes.project_id",
                "scenes.episode_id",
                "scenes.id",
            ],
            name="fk_story_event_versions_scene_scope",
            ondelete="RESTRICT",
        ),
    )
    event_id: Mapped[UUID] = mapped_column(PostgreSQLUUID(as_uuid=True), nullable=False)
    episode_id: Mapped[UUID] = mapped_column(PostgreSQLUUID(as_uuid=True), nullable=False)
    scene_id: Mapped[UUID | None] = mapped_column(PostgreSQLUUID(as_uuid=True))
    title: Mapped[str] = mapped_column(String(200), nullable=False)
    event_type: Mapped[str] = mapped_column(String(80), nullable=False)
    summary: Mapped[str] = mapped_column(Text(), nullable=False, default="")
    trigger_reason: Mapped[str] = mapped_column(Text(), nullable=False, default="")
    outcome: Mapped[str] = mapped_column(Text(), nullable=False, default="")
    hook: Mapped[str] = mapped_column(Text(), nullable=False, default="")
    state_before_digest: Mapped[str] = mapped_column(String(64), nullable=False, default="")
    state_after_digest: Mapped[str] = mapped_column(String(64), nullable=False, default="")


class StoryEventParticipant(Base, StoryboardScopedColumns):
    __tablename__ = "story_event_participants"
    __table_args__ = (
        CheckConstraint("ordinal >= 0", name="ck_story_event_participants_ordinal"),
        UniqueConstraint("event_version_id", "ordinal", name="uq_story_event_participants_ordinal"),
        UniqueConstraint(
            "event_version_id",
            "character_asset_id",
            "role",
            name="uq_story_event_participants_role",
        ),
        ForeignKeyConstraint(
            [
                "organization_id",
                "project_id",
                "episode_id",
                "event_id",
                "event_version_id",
            ],
            [
                "story_event_versions.organization_id",
                "story_event_versions.project_id",
                "story_event_versions.episode_id",
                "story_event_versions.event_id",
                "story_event_versions.id",
            ],
            name="fk_story_event_participants_version_scope",
            ondelete="RESTRICT",
        ),
        ForeignKeyConstraint(
            [
                "organization_id",
                "project_id",
                "character_asset_id",
                "character_asset_version_id",
            ],
            [
                "asset_versions.organization_id",
                "asset_versions.project_id",
                "asset_versions.asset_id",
                "asset_versions.id",
            ],
            name="fk_story_event_participants_asset_scope",
            ondelete="RESTRICT",
        ),
        ForeignKeyConstraint(
            [
                "organization_id",
                "project_id",
                "character_asset_id",
                "character_state_version_id",
            ],
            [
                "character_state_versions.organization_id",
                "character_state_versions.project_id",
                "character_state_versions.character_asset_id",
                "character_state_versions.id",
            ],
            name="fk_story_event_participants_state_scope",
            ondelete="RESTRICT",
        ),
    )
    episode_id: Mapped[UUID] = mapped_column(PostgreSQLUUID(as_uuid=True), nullable=False)
    event_id: Mapped[UUID] = mapped_column(PostgreSQLUUID(as_uuid=True), nullable=False)
    event_version_id: Mapped[UUID] = mapped_column(PostgreSQLUUID(as_uuid=True), nullable=False)
    character_asset_id: Mapped[UUID] = mapped_column(PostgreSQLUUID(as_uuid=True), nullable=False)
    character_asset_version_id: Mapped[UUID] = mapped_column(
        PostgreSQLUUID(as_uuid=True), nullable=False
    )
    character_state_version_id: Mapped[UUID | None] = mapped_column(PostgreSQLUUID(as_uuid=True))
    role: Mapped[str] = mapped_column(String(80), nullable=False, default="PARTICIPANT")
    knowledge_before: Mapped[str] = mapped_column(Text(), nullable=False, default="")
    knowledge_after: Mapped[str] = mapped_column(Text(), nullable=False, default="")
    action_decision: Mapped[str] = mapped_column(Text(), nullable=False, default="")
    prop_ownership_state: Mapped[str] = mapped_column(Text(), nullable=False, default="")
    ordinal: Mapped[int] = mapped_column(Integer(), nullable=False, default=0)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), nullable=False
    )


class StoryEventScriptLineRef(Base, StoryboardScopedColumns):
    __tablename__ = "story_event_script_line_refs"
    __table_args__ = (
        CheckConstraint("ordinal >= 0", name="ck_story_event_script_line_refs_ordinal"),
        UniqueConstraint(
            "event_version_id",
            "structured_script_version_id",
            "script_line_id",
            name="uq_story_event_script_line_refs_target",
        ),
        UniqueConstraint(
            "event_version_id",
            "ordinal",
            name="uq_story_event_script_line_refs_ordinal",
        ),
        ForeignKeyConstraint(
            [
                "organization_id",
                "project_id",
                "episode_id",
                "event_id",
                "event_version_id",
            ],
            [
                "story_event_versions.organization_id",
                "story_event_versions.project_id",
                "story_event_versions.episode_id",
                "story_event_versions.event_id",
                "story_event_versions.id",
            ],
            name="fk_story_event_script_line_refs_version_scope",
            ondelete="RESTRICT",
        ),
        ForeignKeyConstraint(
            [
                "organization_id",
                "project_id",
                "structured_script_version_id",
                "script_line_id",
            ],
            [
                "script_lines.organization_id",
                "script_lines.project_id",
                "script_lines.structured_script_version_id",
                "script_lines.id",
            ],
            name="fk_story_event_script_line_refs_line_scope",
            ondelete="RESTRICT",
        ),
    )
    episode_id: Mapped[UUID] = mapped_column(PostgreSQLUUID(as_uuid=True), nullable=False)
    event_id: Mapped[UUID] = mapped_column(PostgreSQLUUID(as_uuid=True), nullable=False)
    event_version_id: Mapped[UUID] = mapped_column(PostgreSQLUUID(as_uuid=True), nullable=False)
    structured_script_version_id: Mapped[UUID] = mapped_column(
        PostgreSQLUUID(as_uuid=True), nullable=False
    )
    script_line_id: Mapped[UUID] = mapped_column(PostgreSQLUUID(as_uuid=True), nullable=False)
    role: Mapped[str] = mapped_column(String(80), nullable=False, default="SOURCE")
    ordinal: Mapped[int] = mapped_column(Integer(), nullable=False, default=0)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), nullable=False
    )


class Shot(Base, OrderedStableColumns):
    __tablename__ = "shots"
    __table_args__ = (
        CheckConstraint("revision >= 1", name="ck_shots_revision"),
        CheckConstraint("status IN ('DRAFT', 'ACTIVE', 'ARCHIVED')", name="ck_shots_status"),
        CheckConstraint("item_order >= 0", name="ck_shots_order"),
        UniqueConstraint("episode_id", "name", name="uq_shots_episode_name"),
        UniqueConstraint("organization_id", "project_id", "id", name="uq_shots_scope_id"),
        UniqueConstraint(
            "organization_id",
            "project_id",
            "episode_id",
            "id",
            name="uq_shots_scope_episode_id",
        ),
        UniqueConstraint(
            "organization_id",
            "project_id",
            "episode_id",
            "item_order",
            name="uq_shots_episode_order",
            deferrable=True,
            initially="DEFERRED",
        ),
        ForeignKeyConstraint(
            ["organization_id", "project_id", "episode_id"],
            ["episodes.organization_id", "episodes.project_id", "episodes.id"],
            name="fk_shots_episode_scope",
            ondelete="RESTRICT",
        ),
        ForeignKeyConstraint(
            ["organization_id", "project_id", "episode_id", "scene_id"],
            [
                "scenes.organization_id",
                "scenes.project_id",
                "scenes.episode_id",
                "scenes.id",
            ],
            name="fk_shots_scene_scope",
            ondelete="RESTRICT",
        ),
        ForeignKeyConstraint(
            ["id", "current_version_id"],
            ["shot_versions.shot_id", "shot_versions.id"],
            name="fk_shots_current_version",
            ondelete="RESTRICT",
            use_alter=True,
            deferrable=True,
            initially="DEFERRED",
        ),
        Index("ix_shots_scene", "scene_id", "item_order"),
    )
    scene_id: Mapped[UUID] = mapped_column(PostgreSQLUUID(as_uuid=True), nullable=False)


class ShotVersion(Base, StoryboardVersionColumns):
    __tablename__ = "shot_versions"
    __table_args__ = (
        CheckConstraint("version_no >= 1", name="ck_shot_versions_number"),
        CheckConstraint(
            "production_type IN ('LIVE_ACTION', 'ANIME_2D', 'MOTION_COMIC')",
            name="ck_shot_versions_production_type",
        ),
        CheckConstraint(
            "generation_route IN ('STORYBOARD', 'REFERENCE_VIDEO')",
            name="ck_shot_versions_generation_route",
        ),
        CheckConstraint(
            "duration_ms IS NULL OR duration_ms >= 0",
            name="ck_shot_versions_duration",
        ),
        CheckConstraint(
            "action_source_note <> '' OR script_line_ref_count > 0",
            name="ck_shot_versions_source",
        ),
        UniqueConstraint("shot_id", "version_no", name="uq_shot_versions_number"),
        UniqueConstraint("shot_id", "id", name="uq_shot_versions_parent_id"),
        UniqueConstraint("organization_id", "project_id", "id", name="uq_shot_versions_scope_id"),
        UniqueConstraint(
            "organization_id",
            "project_id",
            "episode_id",
            "id",
            name="uq_shot_versions_scope_episode_id",
        ),
        UniqueConstraint(
            "organization_id",
            "project_id",
            "episode_id",
            "shot_id",
            "id",
            name="uq_shot_versions_scope_shot_id",
        ),
        ForeignKeyConstraint(
            ["organization_id", "project_id", "episode_id"],
            ["episodes.organization_id", "episodes.project_id", "episodes.id"],
            name="fk_shot_versions_episode_scope",
            ondelete="RESTRICT",
        ),
        ForeignKeyConstraint(
            ["organization_id", "project_id", "episode_id", "scene_id"],
            [
                "scenes.organization_id",
                "scenes.project_id",
                "scenes.episode_id",
                "scenes.id",
            ],
            name="fk_shot_versions_scene_scope",
            ondelete="RESTRICT",
        ),
        ForeignKeyConstraint(
            ["organization_id", "project_id", "shot_id"],
            ["shots.organization_id", "shots.project_id", "shots.id"],
            name="fk_shot_versions_parent_scope",
            ondelete="RESTRICT",
        ),
        Index("ix_shot_versions_scene", "scene_id", "shot_id"),
    )
    shot_id: Mapped[UUID] = mapped_column(PostgreSQLUUID(as_uuid=True), nullable=False)
    episode_id: Mapped[UUID] = mapped_column(PostgreSQLUUID(as_uuid=True), nullable=False)
    scene_id: Mapped[UUID] = mapped_column(PostgreSQLUUID(as_uuid=True), nullable=False)
    production_type: Mapped[str] = mapped_column(String(30), nullable=False)
    generation_route: Mapped[str] = mapped_column(String(30), nullable=False)
    shot_size: Mapped[str] = mapped_column(String(80), nullable=False, default="")
    angle: Mapped[str] = mapped_column(String(80), nullable=False, default="")
    camera_position: Mapped[str] = mapped_column(Text(), nullable=False, default="")
    movement: Mapped[str] = mapped_column(Text(), nullable=False, default="")
    duration_ms: Mapped[int | None] = mapped_column(Integer())
    visual_action: Mapped[str] = mapped_column(Text(), nullable=False, default="")
    dialogue_summary: Mapped[str] = mapped_column(Text(), nullable=False, default="")
    sound_design: Mapped[str] = mapped_column(Text(), nullable=False, default="")
    transition: Mapped[str] = mapped_column(Text(), nullable=False, default="")
    production_notes: Mapped[str] = mapped_column(Text(), nullable=False, default="")
    action_source_note: Mapped[str] = mapped_column(Text(), nullable=False, default="")
    script_line_ref_count: Mapped[int] = mapped_column(Integer(), nullable=False, default=0)


class ShotAssetRef(Base, StoryboardScopedColumns):
    __tablename__ = "shot_asset_refs"
    __table_args__ = (
        CheckConstraint("ordinal >= 0", name="ck_shot_asset_refs_ordinal"),
        UniqueConstraint(
            "shot_version_id",
            "asset_id",
            "role",
            name="uq_shot_asset_refs_target_role",
        ),
        UniqueConstraint("shot_version_id", "ordinal", name="uq_shot_asset_refs_ordinal"),
        ForeignKeyConstraint(
            ["organization_id", "project_id", "episode_id", "shot_id", "shot_version_id"],
            [
                "shot_versions.organization_id",
                "shot_versions.project_id",
                "shot_versions.episode_id",
                "shot_versions.shot_id",
                "shot_versions.id",
            ],
            name="fk_shot_asset_refs_version_scope",
            ondelete="RESTRICT",
        ),
        ForeignKeyConstraint(
            ["organization_id", "project_id", "asset_id", "asset_version_id"],
            [
                "asset_versions.organization_id",
                "asset_versions.project_id",
                "asset_versions.asset_id",
                "asset_versions.id",
            ],
            name="fk_shot_asset_refs_asset_version_scope",
            ondelete="RESTRICT",
        ),
        ForeignKeyConstraint(
            ["organization_id", "project_id", "asset_id", "variant_version_id"],
            [
                "asset_variant_versions.organization_id",
                "asset_variant_versions.project_id",
                "asset_variant_versions.asset_id",
                "asset_variant_versions.id",
            ],
            name="fk_shot_asset_refs_variant_scope",
            ondelete="RESTRICT",
        ),
        ForeignKeyConstraint(
            ["organization_id", "project_id", "asset_id", "character_state_version_id"],
            [
                "character_state_versions.organization_id",
                "character_state_versions.project_id",
                "character_state_versions.character_asset_id",
                "character_state_versions.id",
            ],
            name="fk_shot_asset_refs_state_scope",
            ondelete="RESTRICT",
        ),
        Index("ix_shot_asset_refs_asset", "asset_id", "role"),
    )
    episode_id: Mapped[UUID] = mapped_column(PostgreSQLUUID(as_uuid=True), nullable=False)
    shot_id: Mapped[UUID] = mapped_column(PostgreSQLUUID(as_uuid=True), nullable=False)
    shot_version_id: Mapped[UUID] = mapped_column(PostgreSQLUUID(as_uuid=True), nullable=False)
    asset_id: Mapped[UUID] = mapped_column(PostgreSQLUUID(as_uuid=True), nullable=False)
    asset_version_id: Mapped[UUID] = mapped_column(PostgreSQLUUID(as_uuid=True), nullable=False)
    variant_version_id: Mapped[UUID | None] = mapped_column(PostgreSQLUUID(as_uuid=True))
    character_state_version_id: Mapped[UUID | None] = mapped_column(PostgreSQLUUID(as_uuid=True))
    role: Mapped[str] = mapped_column(String(80), nullable=False, default="REFERENCE")
    ordinal: Mapped[int] = mapped_column(Integer(), nullable=False, default=0)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), nullable=False
    )


class ShotScriptLineRef(Base, StoryboardScopedColumns):
    __tablename__ = "shot_script_line_refs"
    __table_args__ = (
        CheckConstraint("ordinal >= 0", name="ck_shot_script_line_refs_ordinal"),
        UniqueConstraint(
            "shot_version_id",
            "structured_script_version_id",
            "script_line_id",
            name="uq_shot_script_line_refs_target",
        ),
        UniqueConstraint("shot_version_id", "ordinal", name="uq_shot_script_line_refs_ordinal"),
        ForeignKeyConstraint(
            ["organization_id", "project_id", "episode_id", "shot_id", "shot_version_id"],
            [
                "shot_versions.organization_id",
                "shot_versions.project_id",
                "shot_versions.episode_id",
                "shot_versions.shot_id",
                "shot_versions.id",
            ],
            name="fk_shot_script_line_refs_version_scope",
            ondelete="RESTRICT",
        ),
        ForeignKeyConstraint(
            [
                "organization_id",
                "project_id",
                "structured_script_version_id",
                "script_line_id",
            ],
            [
                "script_lines.organization_id",
                "script_lines.project_id",
                "script_lines.structured_script_version_id",
                "script_lines.id",
            ],
            name="fk_shot_script_line_refs_line_scope",
            ondelete="RESTRICT",
        ),
    )
    episode_id: Mapped[UUID] = mapped_column(PostgreSQLUUID(as_uuid=True), nullable=False)
    shot_id: Mapped[UUID] = mapped_column(PostgreSQLUUID(as_uuid=True), nullable=False)
    shot_version_id: Mapped[UUID] = mapped_column(PostgreSQLUUID(as_uuid=True), nullable=False)
    structured_script_version_id: Mapped[UUID] = mapped_column(
        PostgreSQLUUID(as_uuid=True), nullable=False
    )
    script_line_id: Mapped[UUID] = mapped_column(PostgreSQLUUID(as_uuid=True), nullable=False)
    role: Mapped[str] = mapped_column(String(80), nullable=False, default="SOURCE")
    ordinal: Mapped[int] = mapped_column(Integer(), nullable=False, default=0)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), nullable=False
    )


class ShotContinuityRef(Base, StoryboardScopedColumns):
    __tablename__ = "shot_continuity_refs"
    __table_args__ = (
        CheckConstraint(
            "relation_type IN ('PREVIOUS', 'NEXT', 'MATCH_ACTION', 'REVERSE', 'OTHER')",
            name="ck_shot_continuity_refs_type",
        ),
        CheckConstraint("shot_id <> related_shot_id", name="ck_shot_continuity_refs_no_self"),
        CheckConstraint("ordinal >= 0", name="ck_shot_continuity_refs_ordinal"),
        UniqueConstraint(
            "shot_version_id",
            "related_shot_id",
            "relation_type",
            name="uq_shot_continuity_refs_target",
        ),
        UniqueConstraint("shot_version_id", "ordinal", name="uq_shot_continuity_refs_ordinal"),
        ForeignKeyConstraint(
            ["organization_id", "project_id", "episode_id", "shot_id", "shot_version_id"],
            [
                "shot_versions.organization_id",
                "shot_versions.project_id",
                "shot_versions.episode_id",
                "shot_versions.shot_id",
                "shot_versions.id",
            ],
            name="fk_shot_continuity_refs_version_scope",
            ondelete="RESTRICT",
        ),
        ForeignKeyConstraint(
            ["organization_id", "project_id", "episode_id", "related_shot_id"],
            [
                "shots.organization_id",
                "shots.project_id",
                "shots.episode_id",
                "shots.id",
            ],
            name="fk_shot_continuity_refs_related_scope",
            ondelete="RESTRICT",
        ),
    )
    episode_id: Mapped[UUID] = mapped_column(PostgreSQLUUID(as_uuid=True), nullable=False)
    shot_id: Mapped[UUID] = mapped_column(PostgreSQLUUID(as_uuid=True), nullable=False)
    shot_version_id: Mapped[UUID] = mapped_column(PostgreSQLUUID(as_uuid=True), nullable=False)
    related_shot_id: Mapped[UUID] = mapped_column(PostgreSQLUUID(as_uuid=True), nullable=False)
    relation_type: Mapped[str] = mapped_column(String(30), nullable=False)
    ordinal: Mapped[int] = mapped_column(Integer(), nullable=False, default=0)
    note: Mapped[str] = mapped_column(Text(), nullable=False, default="")
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), nullable=False
    )


class Storyboard(Base, StoryboardScopedColumns):
    __tablename__ = "storyboards"
    __table_args__ = (
        CheckConstraint("revision >= 1", name="ck_storyboards_revision"),
        CheckConstraint(
            "status IN ('DRAFT', 'ACTIVE', 'ARCHIVED')",
            name="ck_storyboards_status",
        ),
        UniqueConstraint("episode_id", "name", name="uq_storyboards_episode_name"),
        UniqueConstraint("organization_id", "project_id", "id", name="uq_storyboards_scope_id"),
        UniqueConstraint(
            "organization_id",
            "project_id",
            "episode_id",
            "id",
            name="uq_storyboards_scope_episode_id",
        ),
        ForeignKeyConstraint(
            ["organization_id", "project_id", "episode_id"],
            ["episodes.organization_id", "episodes.project_id", "episodes.id"],
            name="fk_storyboards_episode_scope",
            ondelete="RESTRICT",
        ),
        ForeignKeyConstraint(
            ["id", "current_version_id"],
            ["storyboard_versions.storyboard_id", "storyboard_versions.id"],
            name="fk_storyboards_current_version",
            ondelete="RESTRICT",
            use_alter=True,
            deferrable=True,
            initially="DEFERRED",
        ),
    )
    episode_id: Mapped[UUID] = mapped_column(PostgreSQLUUID(as_uuid=True), nullable=False)
    name: Mapped[str] = mapped_column(String(160), nullable=False)
    status: Mapped[str] = mapped_column(String(20), nullable=False, default="DRAFT")
    current_version_id: Mapped[UUID | None] = mapped_column(PostgreSQLUUID(as_uuid=True))
    revision: Mapped[int] = mapped_column(Integer(), nullable=False, default=1)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), nullable=False
    )
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        server_default=func.now(),
        onupdate=func.now(),
        nullable=False,
    )


class StoryboardVersion(Base, StoryboardVersionColumns):
    __tablename__ = "storyboard_versions"
    __table_args__ = (
        CheckConstraint("version_no >= 1", name="ck_storyboard_versions_number"),
        CheckConstraint(
            "production_type IN ('LIVE_ACTION', 'ANIME_2D', 'MOTION_COMIC')",
            name="ck_storyboard_versions_production_type",
        ),
        CheckConstraint(
            "range_start_ms >= 0 AND range_end_ms >= range_start_ms",
            name="ck_storyboard_versions_range",
        ),
        UniqueConstraint("storyboard_id", "version_no", name="uq_storyboard_versions_number"),
        UniqueConstraint("storyboard_id", "id", name="uq_storyboard_versions_parent_id"),
        UniqueConstraint(
            "organization_id",
            "project_id",
            "id",
            name="uq_storyboard_versions_scope_id",
        ),
        UniqueConstraint(
            "organization_id",
            "project_id",
            "episode_id",
            "id",
            name="uq_storyboard_versions_scope_episode_id",
        ),
        UniqueConstraint(
            "organization_id",
            "project_id",
            "episode_id",
            "storyboard_id",
            "id",
            name="uq_storyboard_versions_scope_storyboard_id",
        ),
        ForeignKeyConstraint(
            ["organization_id", "project_id", "episode_id"],
            ["episodes.organization_id", "episodes.project_id", "episodes.id"],
            name="fk_storyboard_versions_episode_scope",
            ondelete="RESTRICT",
        ),
        ForeignKeyConstraint(
            ["organization_id", "project_id", "storyboard_id"],
            [
                "storyboards.organization_id",
                "storyboards.project_id",
                "storyboards.id",
            ],
            name="fk_storyboard_versions_parent_scope",
            ondelete="RESTRICT",
        ),
    )
    storyboard_id: Mapped[UUID] = mapped_column(PostgreSQLUUID(as_uuid=True), nullable=False)
    episode_id: Mapped[UUID] = mapped_column(PostgreSQLUUID(as_uuid=True), nullable=False)
    title: Mapped[str] = mapped_column(String(200), nullable=False)
    production_type: Mapped[str] = mapped_column(String(30), nullable=False)
    aspect_ratio: Mapped[str] = mapped_column(String(20), nullable=False, default="9:16")
    layout_template: Mapped[str] = mapped_column(String(80), nullable=False, default="")
    range_start_ms: Mapped[int] = mapped_column(Integer(), nullable=False, default=0)
    range_end_ms: Mapped[int] = mapped_column(Integer(), nullable=False, default=0)
    summary: Mapped[str] = mapped_column(Text(), nullable=False, default="")


class StoryboardPanel(Base, StoryboardScopedColumns):
    __tablename__ = "storyboard_panels"
    __table_args__ = (
        CheckConstraint("panel_order >= 0", name="ck_storyboard_panels_order"),
        CheckConstraint(
            "duration_ms IS NULL OR duration_ms >= 0",
            name="ck_storyboard_panels_duration",
        ),
        UniqueConstraint(
            "storyboard_version_id",
            "panel_order",
            name="uq_storyboard_panels_order",
        ),
        UniqueConstraint("storyboard_version_id", "id", name="uq_storyboard_panels_version_id"),
        UniqueConstraint(
            "organization_id",
            "project_id",
            "episode_id",
            "id",
            name="uq_storyboard_panels_scope_episode_id",
        ),
        UniqueConstraint(
            "organization_id",
            "project_id",
            "episode_id",
            "storyboard_version_id",
            "id",
            name="uq_storyboard_panels_scope_version_id",
        ),
        ForeignKeyConstraint(
            [
                "organization_id",
                "project_id",
                "episode_id",
                "storyboard_id",
                "storyboard_version_id",
            ],
            [
                "storyboard_versions.organization_id",
                "storyboard_versions.project_id",
                "storyboard_versions.episode_id",
                "storyboard_versions.storyboard_id",
                "storyboard_versions.id",
            ],
            name="fk_storyboard_panels_version_scope",
            ondelete="RESTRICT",
        ),
        ForeignKeyConstraint(
            ["organization_id", "project_id", "episode_id", "shot_version_id"],
            [
                "shot_versions.organization_id",
                "shot_versions.project_id",
                "shot_versions.episode_id",
                "shot_versions.id",
            ],
            name="fk_storyboard_panels_shot_scope",
            ondelete="RESTRICT",
        ),
    )
    episode_id: Mapped[UUID] = mapped_column(PostgreSQLUUID(as_uuid=True), nullable=False)
    storyboard_id: Mapped[UUID] = mapped_column(PostgreSQLUUID(as_uuid=True), nullable=False)
    storyboard_version_id: Mapped[UUID] = mapped_column(
        PostgreSQLUUID(as_uuid=True), nullable=False
    )
    panel_order: Mapped[int] = mapped_column(Integer(), nullable=False)
    shot_version_id: Mapped[UUID | None] = mapped_column(PostgreSQLUUID(as_uuid=True))
    composition: Mapped[str] = mapped_column(Text(), nullable=False, default="")
    action_description: Mapped[str] = mapped_column(Text(), nullable=False, default="")
    dialogue_hint: Mapped[str] = mapped_column(Text(), nullable=False, default="")
    sound_hint: Mapped[str] = mapped_column(Text(), nullable=False, default="")
    transition_hint: Mapped[str] = mapped_column(Text(), nullable=False, default="")
    duration_ms: Mapped[int | None] = mapped_column(Integer())
    rhythm_hint: Mapped[str] = mapped_column(String(120), nullable=False, default="")
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), nullable=False
    )


class StoryboardPanelMediaRef(Base, StoryboardScopedColumns):
    __tablename__ = "storyboard_panel_media_refs"
    __table_args__ = (
        CheckConstraint("ordinal >= 0", name="ck_storyboard_panel_media_refs_ordinal"),
        UniqueConstraint(
            "panel_id",
            "media_id",
            "role",
            name="uq_storyboard_panel_media_refs_target",
        ),
        UniqueConstraint("panel_id", "ordinal", name="uq_storyboard_panel_media_refs_ordinal"),
        ForeignKeyConstraint(
            [
                "organization_id",
                "project_id",
                "episode_id",
                "storyboard_version_id",
                "panel_id",
            ],
            [
                "storyboard_panels.organization_id",
                "storyboard_panels.project_id",
                "storyboard_panels.episode_id",
                "storyboard_panels.storyboard_version_id",
                "storyboard_panels.id",
            ],
            name="fk_storyboard_panel_media_refs_panel_scope",
            ondelete="RESTRICT",
        ),
        ForeignKeyConstraint(
            ["organization_id", "project_id", "media_id"],
            ["media_assets.organization_id", "media_assets.project_id", "media_assets.id"],
            name="fk_storyboard_panel_media_refs_media_scope",
            ondelete="RESTRICT",
        ),
        Index("ix_storyboard_panel_media_refs_media", "media_id"),
    )
    episode_id: Mapped[UUID] = mapped_column(PostgreSQLUUID(as_uuid=True), nullable=False)
    storyboard_version_id: Mapped[UUID] = mapped_column(
        PostgreSQLUUID(as_uuid=True), nullable=False
    )
    panel_id: Mapped[UUID] = mapped_column(PostgreSQLUUID(as_uuid=True), nullable=False)
    media_id: Mapped[UUID] = mapped_column(PostgreSQLUUID(as_uuid=True), nullable=False)
    media_sha256: Mapped[str] = mapped_column(String(64), nullable=False)
    role: Mapped[str] = mapped_column(String(80), nullable=False, default="REFERENCE")
    ordinal: Mapped[int] = mapped_column(Integer(), nullable=False, default=0)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), nullable=False
    )


class MotionComicSequence(Base, StoryboardScopedColumns):
    __tablename__ = "motion_comic_sequences"
    __table_args__ = (
        CheckConstraint("revision >= 1", name="ck_motion_comic_sequences_revision"),
        CheckConstraint(
            "status IN ('DRAFT', 'ACTIVE', 'ARCHIVED')",
            name="ck_motion_comic_sequences_status",
        ),
        UniqueConstraint("episode_id", "name", name="uq_motion_comic_sequences_episode_name"),
        UniqueConstraint(
            "organization_id", "project_id", "id", name="uq_motion_comic_sequences_scope_id"
        ),
        UniqueConstraint(
            "organization_id",
            "project_id",
            "episode_id",
            "id",
            name="uq_motion_comic_sequences_scope_episode_id",
        ),
        ForeignKeyConstraint(
            ["organization_id", "project_id", "episode_id"],
            ["episodes.organization_id", "episodes.project_id", "episodes.id"],
            name="fk_motion_comic_sequences_episode_scope",
            ondelete="RESTRICT",
        ),
        ForeignKeyConstraint(
            ["id", "current_version_id"],
            [
                "motion_comic_sequence_versions.sequence_id",
                "motion_comic_sequence_versions.id",
            ],
            name="fk_motion_comic_sequences_current_version",
            ondelete="RESTRICT",
            use_alter=True,
            deferrable=True,
            initially="DEFERRED",
        ),
    )
    episode_id: Mapped[UUID] = mapped_column(PostgreSQLUUID(as_uuid=True), nullable=False)
    name: Mapped[str] = mapped_column(String(160), nullable=False)
    status: Mapped[str] = mapped_column(String(20), nullable=False, default="DRAFT")
    current_version_id: Mapped[UUID | None] = mapped_column(PostgreSQLUUID(as_uuid=True))
    revision: Mapped[int] = mapped_column(Integer(), nullable=False, default=1)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), nullable=False
    )
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        server_default=func.now(),
        onupdate=func.now(),
        nullable=False,
    )


class MotionComicSequenceVersion(Base, StoryboardVersionColumns):
    __tablename__ = "motion_comic_sequence_versions"
    __table_args__ = (
        CheckConstraint("version_no >= 1", name="ck_motion_comic_sequence_versions_number"),
        UniqueConstraint(
            "sequence_id",
            "version_no",
            name="uq_motion_comic_sequence_versions_number",
        ),
        UniqueConstraint(
            "sequence_id",
            "id",
            name="uq_motion_comic_sequence_versions_parent_id",
        ),
        UniqueConstraint(
            "organization_id",
            "project_id",
            "id",
            name="uq_motion_comic_sequence_versions_scope_id",
        ),
        UniqueConstraint(
            "organization_id",
            "project_id",
            "episode_id",
            "id",
            name="uq_motion_comic_sequence_versions_scope_episode_id",
        ),
        UniqueConstraint(
            "organization_id",
            "project_id",
            "episode_id",
            "sequence_id",
            "id",
            name="uq_motion_comic_sequence_versions_scope_sequence_id",
        ),
        ForeignKeyConstraint(
            ["organization_id", "project_id", "episode_id"],
            ["episodes.organization_id", "episodes.project_id", "episodes.id"],
            name="fk_motion_comic_sequence_versions_episode_scope",
            ondelete="RESTRICT",
        ),
        ForeignKeyConstraint(
            ["organization_id", "project_id", "sequence_id"],
            [
                "motion_comic_sequences.organization_id",
                "motion_comic_sequences.project_id",
                "motion_comic_sequences.id",
            ],
            name="fk_motion_comic_sequence_versions_parent_scope",
            ondelete="RESTRICT",
        ),
    )
    sequence_id: Mapped[UUID] = mapped_column(PostgreSQLUUID(as_uuid=True), nullable=False)
    episode_id: Mapped[UUID] = mapped_column(PostgreSQLUUID(as_uuid=True), nullable=False)
    title: Mapped[str] = mapped_column(String(200), nullable=False)
    reading_order: Mapped[str] = mapped_column(Text(), nullable=False, default="LEFT_TO_RIGHT")
    section_summary: Mapped[str] = mapped_column(Text(), nullable=False, default="")


class MotionComicSequencePanel(Base, StoryboardScopedColumns):
    __tablename__ = "motion_comic_sequence_panels"
    __table_args__ = (
        CheckConstraint("panel_order >= 0", name="ck_motion_comic_sequence_panels_order"),
        UniqueConstraint(
            "sequence_version_id",
            "panel_order",
            name="uq_motion_comic_sequence_panels_order",
        ),
        UniqueConstraint(
            "sequence_version_id",
            "panel_id",
            name="uq_motion_comic_sequence_panels_panel",
        ),
        ForeignKeyConstraint(
            [
                "organization_id",
                "project_id",
                "episode_id",
                "sequence_id",
                "sequence_version_id",
            ],
            [
                "motion_comic_sequence_versions.organization_id",
                "motion_comic_sequence_versions.project_id",
                "motion_comic_sequence_versions.episode_id",
                "motion_comic_sequence_versions.sequence_id",
                "motion_comic_sequence_versions.id",
            ],
            name="fk_motion_comic_sequence_panels_version_scope",
            ondelete="RESTRICT",
        ),
        ForeignKeyConstraint(
            ["organization_id", "project_id", "panel_id", "panel_version_id"],
            [
                "motion_comic_panel_versions.organization_id",
                "motion_comic_panel_versions.project_id",
                "motion_comic_panel_versions.panel_id",
                "motion_comic_panel_versions.id",
            ],
            name="fk_motion_comic_sequence_panels_panel_scope",
            ondelete="RESTRICT",
        ),
        ForeignKeyConstraint(
            ["organization_id", "project_id", "episode_id", "shot_version_id"],
            [
                "shot_versions.organization_id",
                "shot_versions.project_id",
                "shot_versions.episode_id",
                "shot_versions.id",
            ],
            name="fk_motion_comic_sequence_panels_shot_scope",
            ondelete="RESTRICT",
        ),
    )
    episode_id: Mapped[UUID] = mapped_column(PostgreSQLUUID(as_uuid=True), nullable=False)
    sequence_id: Mapped[UUID] = mapped_column(PostgreSQLUUID(as_uuid=True), nullable=False)
    sequence_version_id: Mapped[UUID] = mapped_column(PostgreSQLUUID(as_uuid=True), nullable=False)
    panel_id: Mapped[UUID] = mapped_column(PostgreSQLUUID(as_uuid=True), nullable=False)
    panel_version_id: Mapped[UUID] = mapped_column(PostgreSQLUUID(as_uuid=True), nullable=False)
    shot_version_id: Mapped[UUID | None] = mapped_column(PostgreSQLUUID(as_uuid=True))
    panel_order: Mapped[int] = mapped_column(Integer(), nullable=False)
    reading_note: Mapped[str] = mapped_column(Text(), nullable=False, default="")
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), nullable=False
    )


def _append_storyboard_scope_contracts() -> None:
    table_names = {
        "scenes",
        "scene_versions",
        "scene_asset_refs",
        "scene_character_refs",
        "scene_prop_refs",
        "scene_script_links",
        "story_events",
        "story_event_versions",
        "story_event_participants",
        "story_event_script_line_refs",
        "shots",
        "shot_versions",
        "shot_asset_refs",
        "shot_script_line_refs",
        "shot_continuity_refs",
        "storyboards",
        "storyboard_versions",
        "storyboard_panels",
        "storyboard_panel_media_refs",
        "motion_comic_sequences",
        "motion_comic_sequence_versions",
        "motion_comic_sequence_panels",
    }
    for table_name, table in Base.metadata.tables.items():
        if table_name not in table_names:
            continue
        constraints = table.constraints
        has_scope_unique = any(
            isinstance(constraint, UniqueConstraint)
            and tuple(column.name for column in constraint.columns)
            == ("organization_id", "project_id", "id")
            for constraint in constraints
        )
        if not has_scope_unique:
            table.append_constraint(
                UniqueConstraint(
                    "organization_id",
                    "project_id",
                    "id",
                    name=f"uq_{table_name}_scope_id",
                )
            )
        has_project_fk = any(
            isinstance(constraint, ForeignKeyConstraint)
            and tuple(column.name for column in constraint.columns)
            == ("organization_id", "project_id")
            and tuple(element.target_fullname for element in constraint.elements)
            == ("projects.organization_id", "projects.id")
            for constraint in constraints
        )
        if not has_project_fk:
            table.append_constraint(
                ForeignKeyConstraint(
                    ["organization_id", "project_id"],
                    ["projects.organization_id", "projects.id"],
                    name=f"fk_{table_name}_org_project_scope",
                    ondelete="RESTRICT",
                )
            )


_append_storyboard_scope_contracts()
