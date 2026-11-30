from datetime import date, datetime
from uuid import UUID, uuid4

from sqlalchemy import (
    CheckConstraint,
    Date,
    DateTime,
    ForeignKey,
    ForeignKeyConstraint,
    Index,
    Integer,
    String,
    Text,
    UniqueConstraint,
    func,
    text,
)
from sqlalchemy.dialects.postgresql import UUID as PostgreSQLUUID
from sqlalchemy.orm import Mapped, mapped_column

from app.infrastructure.database_models import Base


class ScopedRecord:
    id: Mapped[UUID] = mapped_column(PostgreSQLUUID(as_uuid=True), primary_key=True, default=uuid4)
    organization_id: Mapped[UUID] = mapped_column(PostgreSQLUUID(as_uuid=True), nullable=False)
    project_id: Mapped[UUID] = mapped_column(
        PostgreSQLUUID(as_uuid=True),
        ForeignKey("projects.id", ondelete="RESTRICT"),
        nullable=False,
    )


class StableRecord(ScopedRecord):
    status: Mapped[str] = mapped_column(String(30), nullable=False, default="DRAFT")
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


class ImmutableVersion(ScopedRecord):
    version_no: Mapped[int] = mapped_column(Integer(), nullable=False)
    content_digest: Mapped[str] = mapped_column(String(64), nullable=False)
    basis_digest: Mapped[str] = mapped_column(String(64), nullable=False)
    created_by: Mapped[str] = mapped_column(String(120), nullable=False, default="development-user")
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), nullable=False
    )


class LiveActionCharacterProfile(Base, StableRecord):
    __tablename__ = "live_action_character_profiles"
    __table_args__ = (
        CheckConstraint("revision >= 1", name="ck_live_action_character_profiles_revision"),
        CheckConstraint(
            "status IN ('DRAFT', 'ACTIVE', 'ARCHIVED')",
            name="ck_live_action_character_profiles_status",
        ),
        UniqueConstraint(
            "character_asset_id",
            "name",
            name="uq_live_action_character_profiles_asset_name",
        ),
        UniqueConstraint(
            "organization_id",
            "project_id",
            "id",
            name="uq_live_action_character_profiles_scope_id",
        ),
        ForeignKeyConstraint(
            ["organization_id", "project_id"],
            ["projects.organization_id", "projects.id"],
            name="fk_live_action_character_profiles_project_scope",
            ondelete="RESTRICT",
        ),
        ForeignKeyConstraint(
            ["organization_id", "project_id", "character_asset_id"],
            ["assets.organization_id", "assets.project_id", "assets.id"],
            name="fk_live_action_character_profiles_asset_scope",
            ondelete="RESTRICT",
        ),
        ForeignKeyConstraint(
            ["id", "current_version_id"],
            [
                "live_action_character_profile_versions.profile_id",
                "live_action_character_profile_versions.id",
            ],
            name="fk_live_action_character_profiles_current_version",
            ondelete="RESTRICT",
            use_alter=True,
            deferrable=True,
            initially="DEFERRED",
        ),
    )
    character_asset_id: Mapped[UUID] = mapped_column(
        PostgreSQLUUID(as_uuid=True),
        ForeignKey("assets.id", ondelete="RESTRICT"),
        nullable=False,
    )
    name: Mapped[str] = mapped_column(String(160), nullable=False)


class LiveActionCharacterProfileVersion(Base, ImmutableVersion):
    __tablename__ = "live_action_character_profile_versions"
    __table_args__ = (
        CheckConstraint("version_no >= 1", name="ck_live_action_character_profile_versions_no"),
        CheckConstraint(
            "portrait_authorization_status IN "
            "('UNKNOWN', 'NOT_REQUIRED', 'PENDING', 'APPROVED', 'EXPIRED')",
            name="ck_live_action_character_profile_versions_portrait_status",
        ),
        UniqueConstraint(
            "profile_id",
            "version_no",
            name="uq_live_action_character_profile_versions_number",
        ),
        UniqueConstraint(
            "profile_id",
            "id",
            name="uq_live_action_character_profile_versions_parent_id",
        ),
        UniqueConstraint(
            "organization_id",
            "project_id",
            "id",
            name="uq_live_action_character_profile_versions_scope_id",
        ),
        UniqueConstraint(
            "organization_id",
            "project_id",
            "profile_id",
            "id",
            name="uq_live_action_character_profile_versions_scope_profile_id",
        ),
        ForeignKeyConstraint(
            ["organization_id", "project_id", "profile_id"],
            [
                "live_action_character_profiles.organization_id",
                "live_action_character_profiles.project_id",
                "live_action_character_profiles.id",
            ],
            name="fk_live_action_character_profile_versions_profile_scope",
            ondelete="RESTRICT",
        ),
        ForeignKeyConstraint(
            ["organization_id", "project_id", "character_asset_id"],
            ["assets.organization_id", "assets.project_id", "assets.id"],
            name="fk_live_action_character_profile_versions_asset_scope",
            ondelete="RESTRICT",
        ),
        ForeignKeyConstraint(
            ["organization_id", "project_id", "character_asset_id", "source_asset_version_id"],
            [
                "asset_versions.organization_id",
                "asset_versions.project_id",
                "asset_versions.asset_id",
                "asset_versions.id",
            ],
            name="fk_live_action_character_profile_versions_source_scope",
            ondelete="RESTRICT",
        ),
        ForeignKeyConstraint(
            ["organization_id", "project_id", "character_asset_id", "variant_version_id"],
            [
                "asset_variant_versions.organization_id",
                "asset_variant_versions.project_id",
                "asset_variant_versions.asset_id",
                "asset_variant_versions.id",
            ],
            name="fk_live_action_character_profile_versions_variant_scope",
            ondelete="RESTRICT",
        ),
        ForeignKeyConstraint(
            [
                "organization_id",
                "project_id",
                "character_asset_id",
                "outfit_version_id",
            ],
            [
                "character_outfit_versions.organization_id",
                "character_outfit_versions.project_id",
                "character_outfit_versions.character_asset_id",
                "character_outfit_versions.id",
            ],
            name="fk_live_action_character_profile_versions_outfit_scope",
            ondelete="RESTRICT",
        ),
    )
    profile_id: Mapped[UUID] = mapped_column(PostgreSQLUUID(as_uuid=True), nullable=False)
    character_asset_id: Mapped[UUID] = mapped_column(PostgreSQLUUID(as_uuid=True), nullable=False)
    source_asset_version_id: Mapped[UUID] = mapped_column(
        PostgreSQLUUID(as_uuid=True), nullable=False
    )
    variant_version_id: Mapped[UUID | None] = mapped_column(PostgreSQLUUID(as_uuid=True))
    outfit_version_id: Mapped[UUID | None] = mapped_column(PostgreSQLUUID(as_uuid=True))
    performer_description: Mapped[str] = mapped_column(Text(), nullable=False, default="")
    performance_tone: Mapped[str] = mapped_column(Text(), nullable=False, default="")
    speech_rhythm: Mapped[str] = mapped_column(Text(), nullable=False, default="")
    accent: Mapped[str] = mapped_column(String(120), nullable=False, default="")
    language: Mapped[str] = mapped_column(String(60), nullable=False, default="")
    body_language: Mapped[str] = mapped_column(Text(), nullable=False, default="")
    comedic_rhythm: Mapped[str] = mapped_column(Text(), nullable=False, default="")
    emotion_rhythm: Mapped[str] = mapped_column(Text(), nullable=False, default="")
    voice_description: Mapped[str] = mapped_column(Text(), nullable=False, default="")
    makeup_hair_description: Mapped[str] = mapped_column(Text(), nullable=False, default="")
    performance_direction: Mapped[str] = mapped_column(Text(), nullable=False, default="")
    skin_tone_age_appearance: Mapped[str] = mapped_column(Text(), nullable=False, default="")
    injury_effects: Mapped[str] = mapped_column(Text(), nullable=False, default="")
    stunt_requirements: Mapped[str] = mapped_column(Text(), nullable=False, default="")
    portrait_authorization_status: Mapped[str] = mapped_column(
        String(20), nullable=False, default="UNKNOWN"
    )
    portrait_authorization_note: Mapped[str] = mapped_column(Text(), nullable=False, default="")
    portrait_authorization_expires_on: Mapped[date | None] = mapped_column(Date())


class LiveActionWardrobe(Base, StableRecord):
    __tablename__ = "live_action_wardrobes"
    __table_args__ = (
        CheckConstraint("revision >= 1", name="ck_live_action_wardrobes_revision"),
        CheckConstraint(
            "status IN ('DRAFT', 'ACTIVE', 'ARCHIVED')",
            name="ck_live_action_wardrobes_status",
        ),
        UniqueConstraint("character_asset_id", "name", name="uq_live_action_wardrobes_asset_name"),
        UniqueConstraint(
            "organization_id", "project_id", "id", name="uq_live_action_wardrobes_scope_id"
        ),
        ForeignKeyConstraint(
            ["organization_id", "project_id"],
            ["projects.organization_id", "projects.id"],
            name="fk_live_action_wardrobes_project_scope",
            ondelete="RESTRICT",
        ),
        ForeignKeyConstraint(
            ["organization_id", "project_id", "character_asset_id"],
            ["assets.organization_id", "assets.project_id", "assets.id"],
            name="fk_live_action_wardrobes_asset_scope",
            ondelete="RESTRICT",
        ),
        ForeignKeyConstraint(
            ["id", "current_version_id"],
            ["live_action_wardrobe_versions.wardrobe_id", "live_action_wardrobe_versions.id"],
            name="fk_live_action_wardrobes_current_version",
            ondelete="RESTRICT",
            use_alter=True,
            deferrable=True,
            initially="DEFERRED",
        ),
    )
    character_asset_id: Mapped[UUID] = mapped_column(PostgreSQLUUID(as_uuid=True), nullable=False)
    name: Mapped[str] = mapped_column(String(160), nullable=False)


class LiveActionWardrobeVersion(Base, ImmutableVersion):
    __tablename__ = "live_action_wardrobe_versions"
    __table_args__ = (
        CheckConstraint("version_no >= 1", name="ck_live_action_wardrobe_versions_no"),
        UniqueConstraint(
            "wardrobe_id", "version_no", name="uq_live_action_wardrobe_versions_number"
        ),
        UniqueConstraint("wardrobe_id", "id", name="uq_live_action_wardrobe_versions_parent_id"),
        UniqueConstraint(
            "organization_id", "project_id", "id", name="uq_live_action_wardrobe_versions_scope_id"
        ),
        UniqueConstraint(
            "organization_id",
            "project_id",
            "character_asset_id",
            "id",
            name="uq_live_action_wardrobe_versions_scope_character_id",
        ),
        ForeignKeyConstraint(
            ["organization_id", "project_id", "wardrobe_id"],
            [
                "live_action_wardrobes.organization_id",
                "live_action_wardrobes.project_id",
                "live_action_wardrobes.id",
            ],
            name="fk_live_action_wardrobe_versions_wardrobe_scope",
            ondelete="RESTRICT",
        ),
        ForeignKeyConstraint(
            ["organization_id", "project_id", "character_asset_id"],
            ["assets.organization_id", "assets.project_id", "assets.id"],
            name="fk_live_action_wardrobe_versions_asset_scope",
            ondelete="RESTRICT",
        ),
        ForeignKeyConstraint(
            ["organization_id", "project_id", "character_asset_id", "source_asset_version_id"],
            [
                "asset_versions.organization_id",
                "asset_versions.project_id",
                "asset_versions.asset_id",
                "asset_versions.id",
            ],
            name="fk_live_action_wardrobe_versions_source_scope",
            ondelete="RESTRICT",
        ),
    )
    wardrobe_id: Mapped[UUID] = mapped_column(PostgreSQLUUID(as_uuid=True), nullable=False)
    character_asset_id: Mapped[UUID] = mapped_column(PostgreSQLUUID(as_uuid=True), nullable=False)
    source_asset_version_id: Mapped[UUID] = mapped_column(
        PostgreSQLUUID(as_uuid=True), nullable=False
    )
    display_name: Mapped[str] = mapped_column(String(160), nullable=False)
    description: Mapped[str] = mapped_column(Text(), nullable=False, default="")
    continuity_note: Mapped[str] = mapped_column(Text(), nullable=False, default="")
    change_conditions: Mapped[str] = mapped_column(Text(), nullable=False, default="")
    damage_state: Mapped[str] = mapped_column(Text(), nullable=False, default="")
    weather_state: Mapped[str] = mapped_column(Text(), nullable=False, default="")
    special_constraints: Mapped[str] = mapped_column(Text(), nullable=False, default="")


class LiveActionWardrobeVersionOutfit(Base):
    __tablename__ = "live_action_wardrobe_version_outfits"
    __table_args__ = (
        CheckConstraint("ordinal >= 0", name="ck_live_action_wardrobe_version_outfits_ordinal"),
        UniqueConstraint(
            "wardrobe_version_id",
            "outfit_version_id",
            name="uq_live_action_wardrobe_version_outfits_outfit",
        ),
        UniqueConstraint(
            "wardrobe_version_id",
            "ordinal",
            name="uq_live_action_wardrobe_version_outfits_ordinal",
        ),
        ForeignKeyConstraint(
            ["organization_id", "project_id", "character_asset_id"],
            ["assets.organization_id", "assets.project_id", "assets.id"],
            name="fk_live_action_wardrobe_version_outfits_character_scope",
            ondelete="RESTRICT",
        ),
        ForeignKeyConstraint(
            [
                "organization_id",
                "project_id",
                "character_asset_id",
                "wardrobe_version_id",
            ],
            [
                "live_action_wardrobe_versions.organization_id",
                "live_action_wardrobe_versions.project_id",
                "live_action_wardrobe_versions.character_asset_id",
                "live_action_wardrobe_versions.id",
            ],
            name="fk_live_action_wardrobe_version_outfits_wardrobe_scope",
            ondelete="RESTRICT",
        ),
        ForeignKeyConstraint(
            [
                "organization_id",
                "project_id",
                "character_asset_id",
                "outfit_version_id",
            ],
            [
                "character_outfit_versions.organization_id",
                "character_outfit_versions.project_id",
                "character_outfit_versions.character_asset_id",
                "character_outfit_versions.id",
            ],
            name="fk_live_action_wardrobe_version_outfits_outfit_scope",
            ondelete="RESTRICT",
        ),
    )
    id: Mapped[UUID] = mapped_column(PostgreSQLUUID(as_uuid=True), primary_key=True, default=uuid4)
    organization_id: Mapped[UUID] = mapped_column(PostgreSQLUUID(as_uuid=True), nullable=False)
    project_id: Mapped[UUID] = mapped_column(PostgreSQLUUID(as_uuid=True), nullable=False)
    character_asset_id: Mapped[UUID] = mapped_column(PostgreSQLUUID(as_uuid=True), nullable=False)
    wardrobe_version_id: Mapped[UUID] = mapped_column(PostgreSQLUUID(as_uuid=True), nullable=False)
    outfit_version_id: Mapped[UUID] = mapped_column(PostgreSQLUUID(as_uuid=True), nullable=False)
    role: Mapped[str] = mapped_column(String(80), nullable=False, default="PRIMARY")
    ordinal: Mapped[int] = mapped_column(Integer(), nullable=False, default=0)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), nullable=False
    )


class LiveActionSceneProfile(Base, StableRecord):
    __tablename__ = "live_action_scene_profiles"
    __table_args__ = (
        CheckConstraint("revision >= 1", name="ck_live_action_scene_profiles_revision"),
        CheckConstraint(
            "status IN ('DRAFT', 'ACTIVE', 'ARCHIVED')",
            name="ck_live_action_scene_profiles_status",
        ),
        UniqueConstraint("scene_asset_id", "name", name="uq_live_action_scene_profiles_asset_name"),
        UniqueConstraint(
            "organization_id", "project_id", "id", name="uq_live_action_scene_profiles_scope_id"
        ),
        ForeignKeyConstraint(
            ["organization_id", "project_id"],
            ["projects.organization_id", "projects.id"],
            name="fk_live_action_scene_profiles_project_scope",
            ondelete="RESTRICT",
        ),
        ForeignKeyConstraint(
            ["organization_id", "project_id", "scene_asset_id"],
            ["assets.organization_id", "assets.project_id", "assets.id"],
            name="fk_live_action_scene_profiles_asset_scope",
            ondelete="RESTRICT",
        ),
        ForeignKeyConstraint(
            ["id", "current_version_id"],
            [
                "live_action_scene_profile_versions.profile_id",
                "live_action_scene_profile_versions.id",
            ],
            name="fk_live_action_scene_profiles_current_version",
            ondelete="RESTRICT",
            use_alter=True,
            deferrable=True,
            initially="DEFERRED",
        ),
    )
    scene_asset_id: Mapped[UUID] = mapped_column(PostgreSQLUUID(as_uuid=True), nullable=False)
    name: Mapped[str] = mapped_column(String(160), nullable=False)


class LiveActionSceneProfileVersion(Base, ImmutableVersion):
    __tablename__ = "live_action_scene_profile_versions"
    __table_args__ = (
        CheckConstraint("version_no >= 1", name="ck_live_action_scene_profile_versions_no"),
        CheckConstraint(
            "production_mode IN ('REAL_LOCATION', 'STUDIO', 'EXTERIOR', 'VIRTUAL_PRODUCTION')",
            name="ck_live_action_scene_profile_versions_mode",
        ),
        CheckConstraint(
            "location_authorization_status IN "
            "('UNKNOWN', 'NOT_REQUIRED', 'PENDING', 'APPROVED', 'EXPIRED')",
            name="ck_live_action_scene_profile_versions_authorization",
        ),
        UniqueConstraint(
            "profile_id", "version_no", name="uq_live_action_scene_profile_versions_number"
        ),
        UniqueConstraint(
            "profile_id", "id", name="uq_live_action_scene_profile_versions_parent_id"
        ),
        UniqueConstraint(
            "organization_id",
            "project_id",
            "id",
            name="uq_live_action_scene_profile_versions_scope_id",
        ),
        UniqueConstraint(
            "organization_id",
            "project_id",
            "scene_asset_id",
            "id",
            name="uq_live_action_scene_profile_versions_scope_asset_id",
        ),
        ForeignKeyConstraint(
            ["organization_id", "project_id", "profile_id"],
            [
                "live_action_scene_profiles.organization_id",
                "live_action_scene_profiles.project_id",
                "live_action_scene_profiles.id",
            ],
            name="fk_live_action_scene_profile_versions_profile_scope",
            ondelete="RESTRICT",
        ),
        ForeignKeyConstraint(
            ["organization_id", "project_id", "scene_asset_id"],
            ["assets.organization_id", "assets.project_id", "assets.id"],
            name="fk_live_action_scene_profile_versions_asset_scope",
            ondelete="RESTRICT",
        ),
        ForeignKeyConstraint(
            ["organization_id", "project_id", "scene_asset_id", "source_asset_version_id"],
            [
                "asset_versions.organization_id",
                "asset_versions.project_id",
                "asset_versions.asset_id",
                "asset_versions.id",
            ],
            name="fk_live_action_scene_profile_versions_source_scope",
            ondelete="RESTRICT",
        ),
    )
    profile_id: Mapped[UUID] = mapped_column(PostgreSQLUUID(as_uuid=True), nullable=False)
    scene_asset_id: Mapped[UUID] = mapped_column(PostgreSQLUUID(as_uuid=True), nullable=False)
    source_asset_version_id: Mapped[UUID] = mapped_column(
        PostgreSQLUUID(as_uuid=True), nullable=False
    )
    production_mode: Mapped[str] = mapped_column(
        String(30), nullable=False, default="REAL_LOCATION"
    )
    location: Mapped[str] = mapped_column(String(240), nullable=False, default="")
    era: Mapped[str] = mapped_column(String(120), nullable=False, default="")
    season: Mapped[str] = mapped_column(String(80), nullable=False, default="")
    weather: Mapped[str] = mapped_column(String(120), nullable=False, default="")
    time_of_day: Mapped[str] = mapped_column(String(80), nullable=False, default="")
    art_direction: Mapped[str] = mapped_column(Text(), nullable=False, default="")
    set_dressing: Mapped[str] = mapped_column(Text(), nullable=False, default="")
    materials: Mapped[str] = mapped_column(Text(), nullable=False, default="")
    colors: Mapped[str] = mapped_column(Text(), nullable=False, default="")
    reflections: Mapped[str] = mapped_column(Text(), nullable=False, default="")
    continuity_requirements: Mapped[str] = mapped_column(Text(), nullable=False, default="")
    lighting_plan: Mapped[str] = mapped_column(Text(), nullable=False, default="")
    light_source: Mapped[str] = mapped_column(String(80), nullable=False, default="")
    color_temperature: Mapped[str] = mapped_column(String(80), nullable=False, default="")
    light_softness: Mapped[str] = mapped_column(String(80), nullable=False, default="")
    night_constraints: Mapped[str] = mapped_column(Text(), nullable=False, default="")
    shooting_limitations: Mapped[str] = mapped_column(Text(), nullable=False, default="")
    sound_limitations: Mapped[str] = mapped_column(Text(), nullable=False, default="")
    safety_limitations: Mapped[str] = mapped_column(Text(), nullable=False, default="")
    location_authorization_status: Mapped[str] = mapped_column(
        String(20), nullable=False, default="UNKNOWN"
    )
    location_authorization_note: Mapped[str] = mapped_column(Text(), nullable=False, default="")


class LiveActionCameraSetup(Base, StableRecord):
    __tablename__ = "live_action_camera_setups"
    __table_args__ = (
        CheckConstraint("revision >= 1", name="ck_live_action_camera_setups_revision"),
        CheckConstraint(
            "status IN ('DRAFT', 'ACTIVE', 'ARCHIVED')",
            name="ck_live_action_camera_setups_status",
        ),
        UniqueConstraint("scene_asset_id", "name", name="uq_live_action_camera_setups_scene_name"),
        UniqueConstraint(
            "organization_id", "project_id", "id", name="uq_live_action_camera_setups_scope_id"
        ),
        ForeignKeyConstraint(
            ["organization_id", "project_id"],
            ["projects.organization_id", "projects.id"],
            name="fk_live_action_camera_setups_project_scope",
            ondelete="RESTRICT",
        ),
        ForeignKeyConstraint(
            ["organization_id", "project_id", "scene_asset_id"],
            ["assets.organization_id", "assets.project_id", "assets.id"],
            name="fk_live_action_camera_setups_scene_scope",
            ondelete="RESTRICT",
        ),
        ForeignKeyConstraint(
            ["id", "current_version_id"],
            ["live_action_camera_setup_versions.setup_id", "live_action_camera_setup_versions.id"],
            name="fk_live_action_camera_setups_current_version",
            ondelete="RESTRICT",
            use_alter=True,
            deferrable=True,
            initially="DEFERRED",
        ),
    )
    scene_asset_id: Mapped[UUID] = mapped_column(PostgreSQLUUID(as_uuid=True), nullable=False)
    name: Mapped[str] = mapped_column(String(160), nullable=False)


class LiveActionCameraSetupVersion(Base, ImmutableVersion):
    __tablename__ = "live_action_camera_setup_versions"
    __table_args__ = (
        CheckConstraint("version_no >= 1", name="ck_live_action_camera_setup_versions_no"),
        UniqueConstraint(
            "setup_id", "version_no", name="uq_live_action_camera_setup_versions_number"
        ),
        UniqueConstraint("setup_id", "id", name="uq_live_action_camera_setup_versions_parent_id"),
        UniqueConstraint(
            "organization_id",
            "project_id",
            "id",
            name="uq_live_action_camera_setup_versions_scope_id",
        ),
        UniqueConstraint(
            "organization_id",
            "project_id",
            "scene_asset_id",
            "id",
            name="uq_live_action_camera_setup_versions_scope_scene_id",
        ),
        ForeignKeyConstraint(
            ["organization_id", "project_id", "setup_id"],
            [
                "live_action_camera_setups.organization_id",
                "live_action_camera_setups.project_id",
                "live_action_camera_setups.id",
            ],
            name="fk_live_action_camera_setup_versions_setup_scope",
            ondelete="RESTRICT",
        ),
        ForeignKeyConstraint(
            ["organization_id", "project_id", "scene_asset_id"],
            ["assets.organization_id", "assets.project_id", "assets.id"],
            name="fk_live_action_camera_setup_versions_scene_scope",
            ondelete="RESTRICT",
        ),
        ForeignKeyConstraint(
            ["organization_id", "project_id", "scene_asset_id", "source_scene_asset_version_id"],
            [
                "asset_versions.organization_id",
                "asset_versions.project_id",
                "asset_versions.asset_id",
                "asset_versions.id",
            ],
            name="fk_live_action_camera_setup_versions_source_scope",
            ondelete="RESTRICT",
        ),
    )
    setup_id: Mapped[UUID] = mapped_column(PostgreSQLUUID(as_uuid=True), nullable=False)
    scene_asset_id: Mapped[UUID] = mapped_column(PostgreSQLUUID(as_uuid=True), nullable=False)
    source_scene_asset_version_id: Mapped[UUID] = mapped_column(
        PostgreSQLUUID(as_uuid=True), nullable=False
    )
    shot_size: Mapped[str] = mapped_column(String(80), nullable=False, default="")
    angle: Mapped[str] = mapped_column(String(80), nullable=False, default="")
    camera_position: Mapped[str] = mapped_column(Text(), nullable=False, default="")
    lens_range: Mapped[str] = mapped_column(String(80), nullable=False, default="")
    movement: Mapped[str] = mapped_column(Text(), nullable=False, default="")
    frame_rate: Mapped[str] = mapped_column(String(40), nullable=False, default="")
    stabilization: Mapped[str] = mapped_column(String(80), nullable=False, default="")
    composition: Mapped[str] = mapped_column(Text(), nullable=False, default="")
    axis_line: Mapped[str] = mapped_column(Text(), nullable=False, default="")
    lighting_coordination: Mapped[str] = mapped_column(Text(), nullable=False, default="")
    audio_requirements: Mapped[str] = mapped_column(Text(), nullable=False, default="")
    reusable: Mapped[bool] = mapped_column(nullable=False, default=True)
    ordinal: Mapped[int] = mapped_column(Integer(), nullable=False, default=0)
    purpose: Mapped[str] = mapped_column(String(160), nullable=False, default="")


class LiveActionPerformanceNote(Base, StableRecord):
    __tablename__ = "live_action_performance_notes"
    __table_args__ = (
        CheckConstraint("revision >= 1", name="ck_live_action_performance_notes_revision"),
        CheckConstraint(
            "status IN ('DRAFT', 'ACTIVE', 'ARCHIVED')",
            name="ck_live_action_performance_notes_status",
        ),
        UniqueConstraint(
            "character_asset_id", "name", name="uq_live_action_performance_notes_asset_name"
        ),
        UniqueConstraint(
            "organization_id", "project_id", "id", name="uq_live_action_performance_notes_scope_id"
        ),
        ForeignKeyConstraint(
            ["organization_id", "project_id"],
            ["projects.organization_id", "projects.id"],
            name="fk_live_action_performance_notes_project_scope",
            ondelete="RESTRICT",
        ),
        ForeignKeyConstraint(
            ["organization_id", "project_id", "character_asset_id"],
            ["assets.organization_id", "assets.project_id", "assets.id"],
            name="fk_live_action_performance_notes_asset_scope",
            ondelete="RESTRICT",
        ),
        ForeignKeyConstraint(
            ["id", "current_version_id"],
            [
                "live_action_performance_note_versions.note_id",
                "live_action_performance_note_versions.id",
            ],
            name="fk_live_action_performance_notes_current_version",
            ondelete="RESTRICT",
            use_alter=True,
            deferrable=True,
            initially="DEFERRED",
        ),
    )
    character_asset_id: Mapped[UUID] = mapped_column(PostgreSQLUUID(as_uuid=True), nullable=False)
    name: Mapped[str] = mapped_column(String(160), nullable=False)


class LiveActionPerformanceNoteVersion(Base, ImmutableVersion):
    __tablename__ = "live_action_performance_note_versions"
    __table_args__ = (
        CheckConstraint("version_no >= 1", name="ck_live_action_performance_note_versions_no"),
        UniqueConstraint(
            "note_id", "version_no", name="uq_live_action_performance_note_versions_number"
        ),
        UniqueConstraint(
            "note_id", "id", name="uq_live_action_performance_note_versions_parent_id"
        ),
        UniqueConstraint(
            "organization_id",
            "project_id",
            "id",
            name="uq_live_action_performance_note_versions_scope_id",
        ),
        UniqueConstraint(
            "organization_id",
            "project_id",
            "character_asset_id",
            "id",
            name="uq_live_action_performance_note_versions_scope_character_id",
        ),
        ForeignKeyConstraint(
            ["organization_id", "project_id", "note_id"],
            [
                "live_action_performance_notes.organization_id",
                "live_action_performance_notes.project_id",
                "live_action_performance_notes.id",
            ],
            name="fk_live_action_performance_note_versions_note_scope",
            ondelete="RESTRICT",
        ),
        ForeignKeyConstraint(
            ["organization_id", "project_id", "character_asset_id"],
            ["assets.organization_id", "assets.project_id", "assets.id"],
            name="fk_live_action_performance_note_versions_asset_scope",
            ondelete="RESTRICT",
        ),
        ForeignKeyConstraint(
            ["organization_id", "project_id", "character_asset_id", "source_asset_version_id"],
            [
                "asset_versions.organization_id",
                "asset_versions.project_id",
                "asset_versions.asset_id",
                "asset_versions.id",
            ],
            name="fk_live_action_performance_note_versions_source_scope",
            ondelete="RESTRICT",
        ),
        ForeignKeyConstraint(
            ["organization_id", "project_id", "valid_from_episode_id"],
            ["episodes.organization_id", "episodes.project_id", "episodes.id"],
            name="fk_live_action_performance_note_versions_from_episode_scope",
            ondelete="RESTRICT",
        ),
        ForeignKeyConstraint(
            ["organization_id", "project_id", "valid_to_episode_id"],
            ["episodes.organization_id", "episodes.project_id", "episodes.id"],
            name="fk_live_action_performance_note_versions_to_episode_scope",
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
            name="fk_live_action_performance_note_versions_state_scope",
            ondelete="RESTRICT",
        ),
    )
    note_id: Mapped[UUID] = mapped_column(PostgreSQLUUID(as_uuid=True), nullable=False)
    character_asset_id: Mapped[UUID] = mapped_column(PostgreSQLUUID(as_uuid=True), nullable=False)
    source_asset_version_id: Mapped[UUID] = mapped_column(
        PostgreSQLUUID(as_uuid=True), nullable=False
    )
    character_state_version_id: Mapped[UUID | None] = mapped_column(PostgreSQLUUID(as_uuid=True))
    valid_from_episode_id: Mapped[UUID | None] = mapped_column(PostgreSQLUUID(as_uuid=True))
    valid_to_episode_id: Mapped[UUID | None] = mapped_column(PostgreSQLUUID(as_uuid=True))
    action_beats: Mapped[str] = mapped_column(Text(), nullable=False, default="")
    emotion: Mapped[str] = mapped_column(Text(), nullable=False, default="")
    line_rhythm: Mapped[str] = mapped_column(Text(), nullable=False, default="")
    gaze: Mapped[str] = mapped_column(Text(), nullable=False, default="")
    blocking: Mapped[str] = mapped_column(Text(), nullable=False, default="")
    context_before: Mapped[str] = mapped_column(Text(), nullable=False, default="")
    context_after: Mapped[str] = mapped_column(Text(), nullable=False, default="")


class LiveActionMediaBinding(Base):
    __tablename__ = "live_action_media_bindings"
    __table_args__ = (
        CheckConstraint(
            "(character_profile_version_id IS NOT NULL)::integer + "
            "(wardrobe_version_id IS NOT NULL)::integer + "
            "(scene_profile_version_id IS NOT NULL)::integer + "
            "(camera_setup_version_id IS NOT NULL)::integer + "
            "(performance_note_version_id IS NOT NULL)::integer = 1",
            name="ck_live_action_media_bindings_exactly_one_target",
        ),
        CheckConstraint("ordinal >= 0", name="ck_live_action_media_bindings_ordinal"),
        ForeignKeyConstraint(
            ["organization_id", "project_id"],
            ["projects.organization_id", "projects.id"],
            name="fk_live_action_media_bindings_project_scope",
            ondelete="RESTRICT",
        ),
        ForeignKeyConstraint(
            ["organization_id", "project_id", "media_id"],
            ["media_assets.organization_id", "media_assets.project_id", "media_assets.id"],
            name="fk_live_action_media_bindings_media_scope",
            ondelete="RESTRICT",
        ),
        ForeignKeyConstraint(
            ["organization_id", "project_id", "character_profile_version_id"],
            [
                "live_action_character_profile_versions.organization_id",
                "live_action_character_profile_versions.project_id",
                "live_action_character_profile_versions.id",
            ],
            name="fk_live_action_media_bindings_profile_scope",
            ondelete="RESTRICT",
        ),
        ForeignKeyConstraint(
            ["organization_id", "project_id", "wardrobe_version_id"],
            [
                "live_action_wardrobe_versions.organization_id",
                "live_action_wardrobe_versions.project_id",
                "live_action_wardrobe_versions.id",
            ],
            name="fk_live_action_media_bindings_wardrobe_scope",
            ondelete="RESTRICT",
        ),
        ForeignKeyConstraint(
            ["organization_id", "project_id", "scene_profile_version_id"],
            [
                "live_action_scene_profile_versions.organization_id",
                "live_action_scene_profile_versions.project_id",
                "live_action_scene_profile_versions.id",
            ],
            name="fk_live_action_media_bindings_scene_scope",
            ondelete="RESTRICT",
        ),
        ForeignKeyConstraint(
            ["organization_id", "project_id", "camera_setup_version_id"],
            [
                "live_action_camera_setup_versions.organization_id",
                "live_action_camera_setup_versions.project_id",
                "live_action_camera_setup_versions.id",
            ],
            name="fk_live_action_media_bindings_camera_scope",
            ondelete="RESTRICT",
        ),
        ForeignKeyConstraint(
            ["organization_id", "project_id", "performance_note_version_id"],
            [
                "live_action_performance_note_versions.organization_id",
                "live_action_performance_note_versions.project_id",
                "live_action_performance_note_versions.id",
            ],
            name="fk_live_action_media_bindings_note_scope",
            ondelete="RESTRICT",
        ),
        Index(
            "uq_live_action_media_bindings_profile_target",
            "character_profile_version_id",
            "media_id",
            "role",
            unique=True,
            postgresql_where=text("character_profile_version_id IS NOT NULL"),
        ),
        Index(
            "uq_live_action_media_bindings_wardrobe_target",
            "wardrobe_version_id",
            "media_id",
            "role",
            unique=True,
            postgresql_where=text("wardrobe_version_id IS NOT NULL"),
        ),
        Index(
            "uq_live_action_media_bindings_scene_target",
            "scene_profile_version_id",
            "media_id",
            "role",
            unique=True,
            postgresql_where=text("scene_profile_version_id IS NOT NULL"),
        ),
        Index(
            "uq_live_action_media_bindings_camera_target",
            "camera_setup_version_id",
            "media_id",
            "role",
            unique=True,
            postgresql_where=text("camera_setup_version_id IS NOT NULL"),
        ),
        Index(
            "uq_live_action_media_bindings_note_target",
            "performance_note_version_id",
            "media_id",
            "role",
            unique=True,
            postgresql_where=text("performance_note_version_id IS NOT NULL"),
        ),
    )
    id: Mapped[UUID] = mapped_column(PostgreSQLUUID(as_uuid=True), primary_key=True, default=uuid4)
    organization_id: Mapped[UUID] = mapped_column(PostgreSQLUUID(as_uuid=True), nullable=False)
    project_id: Mapped[UUID] = mapped_column(PostgreSQLUUID(as_uuid=True), nullable=False)
    character_profile_version_id: Mapped[UUID | None] = mapped_column(PostgreSQLUUID(as_uuid=True))
    wardrobe_version_id: Mapped[UUID | None] = mapped_column(PostgreSQLUUID(as_uuid=True))
    scene_profile_version_id: Mapped[UUID | None] = mapped_column(PostgreSQLUUID(as_uuid=True))
    camera_setup_version_id: Mapped[UUID | None] = mapped_column(PostgreSQLUUID(as_uuid=True))
    performance_note_version_id: Mapped[UUID | None] = mapped_column(PostgreSQLUUID(as_uuid=True))
    media_id: Mapped[UUID] = mapped_column(PostgreSQLUUID(as_uuid=True), nullable=False)
    media_sha256: Mapped[str] = mapped_column(String(64), nullable=False)
    role: Mapped[str] = mapped_column(String(80), nullable=False, default="REFERENCE")
    ordinal: Mapped[int] = mapped_column(Integer(), nullable=False, default=0)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), nullable=False
    )


class AnimeStyleBible(Base, StableRecord):
    __tablename__ = "anime_style_bibles"
    __table_args__ = (
        CheckConstraint("revision >= 1", name="ck_anime_style_bibles_revision"),
        CheckConstraint(
            "status IN ('DRAFT', 'ACTIVE', 'ARCHIVED')",
            name="ck_anime_style_bibles_status",
        ),
        UniqueConstraint("project_id", name="uq_anime_style_bibles_project"),
        UniqueConstraint(
            "organization_id", "project_id", "id", name="uq_anime_style_bibles_scope_id"
        ),
        ForeignKeyConstraint(
            ["organization_id", "project_id"],
            ["projects.organization_id", "projects.id"],
            name="fk_anime_style_bibles_project_scope",
            ondelete="RESTRICT",
        ),
        ForeignKeyConstraint(
            ["id", "current_version_id"],
            ["anime_style_bible_versions.style_bible_id", "anime_style_bible_versions.id"],
            name="fk_anime_style_bibles_current_version",
            ondelete="RESTRICT",
            use_alter=True,
            deferrable=True,
            initially="DEFERRED",
        ),
    )


class AnimeStyleBibleVersion(Base, ImmutableVersion):
    __tablename__ = "anime_style_bible_versions"
    __table_args__ = (
        CheckConstraint("version_no >= 1", name="ck_anime_style_bible_versions_no"),
        CheckConstraint("schema_version >= 1", name="ck_anime_style_bible_versions_schema"),
        UniqueConstraint(
            "style_bible_id", "version_no", name="uq_anime_style_bible_versions_number"
        ),
        UniqueConstraint("style_bible_id", "id", name="uq_anime_style_bible_versions_parent_id"),
        UniqueConstraint(
            "organization_id", "project_id", "id", name="uq_anime_style_bible_versions_scope_id"
        ),
        ForeignKeyConstraint(
            ["organization_id", "project_id", "style_bible_id"],
            [
                "anime_style_bibles.organization_id",
                "anime_style_bibles.project_id",
                "anime_style_bibles.id",
            ],
            name="fk_anime_style_bible_versions_parent_scope",
            ondelete="RESTRICT",
        ),
    )
    style_bible_id: Mapped[UUID] = mapped_column(PostgreSQLUUID(as_uuid=True), nullable=False)
    schema_version: Mapped[int] = mapped_column(Integer(), nullable=False, default=1)
    line_style: Mapped[str] = mapped_column(Text(), nullable=False, default="")
    color_palette: Mapped[str] = mapped_column(Text(), nullable=False, default="")
    shadow_style: Mapped[str] = mapped_column(Text(), nullable=False, default="")
    material_rendering: Mapped[str] = mapped_column(Text(), nullable=False, default="")
    background_style: Mapped[str] = mapped_column(Text(), nullable=False, default="")
    camera_language: Mapped[str] = mapped_column(Text(), nullable=False, default="")
    composition_rules: Mapped[str] = mapped_column(Text(), nullable=False, default="")
    proportion_rules: Mapped[str] = mapped_column(Text(), nullable=False, default="")
    character_silhouette_rules: Mapped[str] = mapped_column(Text(), nullable=False, default="")
    eye_rules: Mapped[str] = mapped_column(Text(), nullable=False, default="")
    hair_rules: Mapped[str] = mapped_column(Text(), nullable=False, default="")
    costume_rules: Mapped[str] = mapped_column(Text(), nullable=False, default="")
    discouraged_styles: Mapped[str] = mapped_column(Text(), nullable=False, default="")
    reference_sources: Mapped[str] = mapped_column(Text(), nullable=False, default="")
    consistency_rules: Mapped[str] = mapped_column(Text(), nullable=False, default="")


class AnimeCharacterDesign(Base, StableRecord):
    __tablename__ = "anime_character_designs"
    __table_args__ = (
        CheckConstraint("revision >= 1", name="ck_anime_character_designs_revision"),
        CheckConstraint(
            "status IN ('DRAFT', 'ACTIVE', 'ARCHIVED')",
            name="ck_anime_character_designs_status",
        ),
        UniqueConstraint(
            "character_asset_id", "name", name="uq_anime_character_designs_asset_name"
        ),
        UniqueConstraint(
            "organization_id", "project_id", "id", name="uq_anime_character_designs_scope_id"
        ),
        UniqueConstraint(
            "organization_id",
            "project_id",
            "character_asset_id",
            "id",
            name="uq_anime_character_designs_scope_character_id",
        ),
        ForeignKeyConstraint(
            ["organization_id", "project_id", "character_asset_id"],
            ["assets.organization_id", "assets.project_id", "assets.id"],
            name="fk_anime_character_designs_asset_scope",
            ondelete="RESTRICT",
        ),
        ForeignKeyConstraint(
            ["id", "current_version_id"],
            [
                "anime_character_design_versions.design_id",
                "anime_character_design_versions.id",
            ],
            name="fk_anime_character_designs_current_version",
            ondelete="RESTRICT",
            use_alter=True,
            deferrable=True,
            initially="DEFERRED",
        ),
    )
    character_asset_id: Mapped[UUID] = mapped_column(PostgreSQLUUID(as_uuid=True), nullable=False)
    name: Mapped[str] = mapped_column(String(160), nullable=False)


class AnimeCharacterDesignVersion(Base, ImmutableVersion):
    __tablename__ = "anime_character_design_versions"
    __table_args__ = (
        CheckConstraint("version_no >= 1", name="ck_anime_character_design_versions_no"),
        CheckConstraint("schema_version >= 1", name="ck_anime_character_design_versions_schema"),
        UniqueConstraint(
            "design_id", "version_no", name="uq_anime_character_design_versions_number"
        ),
        UniqueConstraint("design_id", "id", name="uq_anime_character_design_versions_parent_id"),
        UniqueConstraint(
            "organization_id",
            "project_id",
            "id",
            name="uq_anime_character_design_versions_scope_id",
        ),
        UniqueConstraint(
            "organization_id",
            "project_id",
            "character_asset_id",
            "id",
            name="uq_anime_character_design_versions_scope_character_id",
        ),
        ForeignKeyConstraint(
            ["organization_id", "project_id", "design_id"],
            [
                "anime_character_designs.organization_id",
                "anime_character_designs.project_id",
                "anime_character_designs.id",
            ],
            name="fk_anime_character_design_versions_parent_scope",
            ondelete="RESTRICT",
        ),
        ForeignKeyConstraint(
            ["organization_id", "project_id", "character_asset_id"],
            ["assets.organization_id", "assets.project_id", "assets.id"],
            name="fk_anime_character_design_versions_asset_scope",
            ondelete="RESTRICT",
        ),
        ForeignKeyConstraint(
            ["organization_id", "project_id", "character_asset_id", "source_asset_version_id"],
            [
                "asset_versions.organization_id",
                "asset_versions.project_id",
                "asset_versions.asset_id",
                "asset_versions.id",
            ],
            name="fk_anime_character_design_versions_source_scope",
            ondelete="RESTRICT",
        ),
        ForeignKeyConstraint(
            ["organization_id", "project_id", "style_bible_version_id"],
            [
                "anime_style_bible_versions.organization_id",
                "anime_style_bible_versions.project_id",
                "anime_style_bible_versions.id",
            ],
            name="fk_anime_character_design_versions_style_scope",
            ondelete="RESTRICT",
        ),
    )
    design_id: Mapped[UUID] = mapped_column(PostgreSQLUUID(as_uuid=True), nullable=False)
    character_asset_id: Mapped[UUID] = mapped_column(PostgreSQLUUID(as_uuid=True), nullable=False)
    source_asset_version_id: Mapped[UUID] = mapped_column(
        PostgreSQLUUID(as_uuid=True), nullable=False
    )
    style_bible_version_id: Mapped[UUID] = mapped_column(
        PostgreSQLUUID(as_uuid=True), nullable=False
    )
    schema_version: Mapped[int] = mapped_column(Integer(), nullable=False, default=1)
    concept: Mapped[str] = mapped_column(Text(), nullable=False, default="")
    silhouette: Mapped[str] = mapped_column(Text(), nullable=False, default="")
    proportions: Mapped[str] = mapped_column(Text(), nullable=False, default="")
    line_language: Mapped[str] = mapped_column(Text(), nullable=False, default="")
    color_notes: Mapped[str] = mapped_column(Text(), nullable=False, default="")
    expression_notes: Mapped[str] = mapped_column(Text(), nullable=False, default="")
    costume_notes: Mapped[str] = mapped_column(Text(), nullable=False, default="")
    consistency_notes: Mapped[str] = mapped_column(Text(), nullable=False, default="")


class AnimeCharacterModelSheetVersion(Base, ImmutableVersion):
    __tablename__ = "anime_character_model_sheet_versions"
    __table_args__ = (
        CheckConstraint("version_no >= 1", name="ck_anime_character_model_sheet_versions_no"),
        UniqueConstraint(
            "design_version_id",
            "version_no",
            name="uq_anime_character_model_sheet_versions_number",
        ),
        UniqueConstraint(
            "design_version_id",
            "id",
            name="uq_anime_character_model_sheet_versions_parent_id",
        ),
        UniqueConstraint(
            "organization_id",
            "project_id",
            "id",
            name="uq_anime_character_model_sheet_versions_scope_id",
        ),
        ForeignKeyConstraint(
            ["organization_id", "project_id", "design_version_id"],
            [
                "anime_character_design_versions.organization_id",
                "anime_character_design_versions.project_id",
                "anime_character_design_versions.id",
            ],
            name="fk_anime_character_model_sheet_versions_design_scope",
            ondelete="RESTRICT",
        ),
    )
    design_version_id: Mapped[UUID] = mapped_column(PostgreSQLUUID(as_uuid=True), nullable=False)
    title: Mapped[str] = mapped_column(String(160), nullable=False)
    description: Mapped[str] = mapped_column(Text(), nullable=False, default="")


class AnimeCharacterModelSheetView(Base):
    __tablename__ = "anime_character_model_sheet_views"
    __table_args__ = (
        CheckConstraint(
            "view_type IN ('FRONT', 'THREE_QUARTER', 'SIDE', 'BACK', 'DETAIL', 'OTHER')",
            name="ck_anime_character_model_sheet_views_type",
        ),
        CheckConstraint("ordinal >= 0", name="ck_anime_character_model_sheet_views_ordinal"),
        UniqueConstraint(
            "model_sheet_version_id",
            "view_type",
            name="uq_anime_character_model_sheet_views_type",
        ),
        UniqueConstraint(
            "model_sheet_version_id",
            "ordinal",
            name="uq_anime_character_model_sheet_views_ordinal",
        ),
        UniqueConstraint(
            "organization_id",
            "project_id",
            "id",
            name="uq_anime_character_model_sheet_views_scope_id",
        ),
        ForeignKeyConstraint(
            ["organization_id", "project_id", "model_sheet_version_id"],
            [
                "anime_character_model_sheet_versions.organization_id",
                "anime_character_model_sheet_versions.project_id",
                "anime_character_model_sheet_versions.id",
            ],
            name="fk_anime_character_model_sheet_views_version_scope",
            ondelete="RESTRICT",
        ),
    )
    id: Mapped[UUID] = mapped_column(PostgreSQLUUID(as_uuid=True), primary_key=True, default=uuid4)
    organization_id: Mapped[UUID] = mapped_column(PostgreSQLUUID(as_uuid=True), nullable=False)
    project_id: Mapped[UUID] = mapped_column(PostgreSQLUUID(as_uuid=True), nullable=False)
    model_sheet_version_id: Mapped[UUID] = mapped_column(
        PostgreSQLUUID(as_uuid=True), nullable=False
    )
    view_type: Mapped[str] = mapped_column(String(20), nullable=False)
    ordinal: Mapped[int] = mapped_column(Integer(), nullable=False)
    illustration_note: Mapped[str] = mapped_column(Text(), nullable=False, default="")
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), nullable=False
    )


class AnimeCharacterExpression(Base, StableRecord):
    __tablename__ = "anime_character_expressions"
    __table_args__ = (
        CheckConstraint("revision >= 1", name="ck_anime_character_expressions_revision"),
        CheckConstraint(
            "status IN ('DRAFT', 'ACTIVE', 'ARCHIVED')",
            name="ck_anime_character_expressions_status",
        ),
        ForeignKeyConstraint(
            ["organization_id", "project_id", "character_asset_id"],
            ["assets.organization_id", "assets.project_id", "assets.id"],
            name="fk_anime_character_expressions_asset_scope",
            ondelete="RESTRICT",
        ),
        ForeignKeyConstraint(
            ["organization_id", "project_id", "character_asset_id", "design_id"],
            [
                "anime_character_designs.organization_id",
                "anime_character_designs.project_id",
                "anime_character_designs.character_asset_id",
                "anime_character_designs.id",
            ],
            name="fk_anime_character_expressions_design_scope",
            ondelete="RESTRICT",
        ),
        UniqueConstraint(
            "organization_id",
            "project_id",
            "id",
            name="uq_anime_character_expressions_scope_id",
        ),
        ForeignKeyConstraint(
            ["id", "current_version_id"],
            [
                "anime_character_expression_versions.expression_id",
                "anime_character_expression_versions.id",
            ],
            name="fk_anime_character_expressions_current_version",
            ondelete="RESTRICT",
            use_alter=True,
            deferrable=True,
            initially="DEFERRED",
        ),
    )
    character_asset_id: Mapped[UUID] = mapped_column(PostgreSQLUUID(as_uuid=True), nullable=False)
    design_id: Mapped[UUID] = mapped_column(PostgreSQLUUID(as_uuid=True), nullable=False)
    name: Mapped[str] = mapped_column(String(160), nullable=False)


class AnimeCharacterExpressionVersion(Base, ImmutableVersion):
    __tablename__ = "anime_character_expression_versions"
    __table_args__ = (
        CheckConstraint("version_no >= 1", name="ck_anime_character_expression_versions_no"),
        UniqueConstraint(
            "expression_id",
            "version_no",
            name="uq_anime_character_expression_versions_number",
        ),
        UniqueConstraint(
            "expression_id", "id", name="uq_anime_character_expression_versions_parent_id"
        ),
        UniqueConstraint(
            "organization_id",
            "project_id",
            "id",
            name="uq_anime_character_expression_versions_scope_id",
        ),
        ForeignKeyConstraint(
            ["organization_id", "project_id", "expression_id"],
            [
                "anime_character_expressions.organization_id",
                "anime_character_expressions.project_id",
                "anime_character_expressions.id",
            ],
            name="fk_anime_character_expression_versions_parent_scope",
            ondelete="RESTRICT",
        ),
        ForeignKeyConstraint(
            [
                "organization_id",
                "project_id",
                "character_asset_id",
                "character_design_version_id",
            ],
            [
                "anime_character_design_versions.organization_id",
                "anime_character_design_versions.project_id",
                "anime_character_design_versions.character_asset_id",
                "anime_character_design_versions.id",
            ],
            name="fk_anime_character_expression_versions_design_scope",
            ondelete="RESTRICT",
        ),
    )
    expression_id: Mapped[UUID] = mapped_column(PostgreSQLUUID(as_uuid=True), nullable=False)
    character_asset_id: Mapped[UUID] = mapped_column(PostgreSQLUUID(as_uuid=True), nullable=False)
    character_design_version_id: Mapped[UUID] = mapped_column(
        PostgreSQLUUID(as_uuid=True), nullable=False
    )
    display_name: Mapped[str] = mapped_column(String(160), nullable=False)
    expression_description: Mapped[str] = mapped_column(Text(), nullable=False, default="")
    eye_change: Mapped[str] = mapped_column(Text(), nullable=False, default="")
    mouth_change: Mapped[str] = mapped_column(Text(), nullable=False, default="")
    brow_change: Mapped[str] = mapped_column(Text(), nullable=False, default="")
    effect_notes: Mapped[str] = mapped_column(Text(), nullable=False, default="")


class AnimeCharacterPose(Base, StableRecord):
    __tablename__ = "anime_character_poses"
    __table_args__ = (
        CheckConstraint("revision >= 1", name="ck_anime_character_poses_revision"),
        CheckConstraint(
            "status IN ('DRAFT', 'ACTIVE', 'ARCHIVED')",
            name="ck_anime_character_poses_status",
        ),
        ForeignKeyConstraint(
            ["organization_id", "project_id", "character_asset_id"],
            ["assets.organization_id", "assets.project_id", "assets.id"],
            name="fk_anime_character_poses_asset_scope",
            ondelete="RESTRICT",
        ),
        ForeignKeyConstraint(
            ["organization_id", "project_id", "character_asset_id", "design_id"],
            [
                "anime_character_designs.organization_id",
                "anime_character_designs.project_id",
                "anime_character_designs.character_asset_id",
                "anime_character_designs.id",
            ],
            name="fk_anime_character_poses_design_scope",
            ondelete="RESTRICT",
        ),
        UniqueConstraint(
            "organization_id", "project_id", "id", name="uq_anime_character_poses_scope_id"
        ),
        ForeignKeyConstraint(
            ["id", "current_version_id"],
            ["anime_character_pose_versions.pose_id", "anime_character_pose_versions.id"],
            name="fk_anime_character_poses_current_version",
            ondelete="RESTRICT",
            use_alter=True,
            deferrable=True,
            initially="DEFERRED",
        ),
    )
    character_asset_id: Mapped[UUID] = mapped_column(PostgreSQLUUID(as_uuid=True), nullable=False)
    design_id: Mapped[UUID] = mapped_column(PostgreSQLUUID(as_uuid=True), nullable=False)
    name: Mapped[str] = mapped_column(String(160), nullable=False)


class AnimeCharacterPoseVersion(Base, ImmutableVersion):
    __tablename__ = "anime_character_pose_versions"
    __table_args__ = (
        CheckConstraint("version_no >= 1", name="ck_anime_character_pose_versions_no"),
        UniqueConstraint("pose_id", "version_no", name="uq_anime_character_pose_versions_number"),
        UniqueConstraint("pose_id", "id", name="uq_anime_character_pose_versions_parent_id"),
        UniqueConstraint(
            "organization_id",
            "project_id",
            "id",
            name="uq_anime_character_pose_versions_scope_id",
        ),
        ForeignKeyConstraint(
            ["organization_id", "project_id", "pose_id"],
            [
                "anime_character_poses.organization_id",
                "anime_character_poses.project_id",
                "anime_character_poses.id",
            ],
            name="fk_anime_character_pose_versions_parent_scope",
            ondelete="RESTRICT",
        ),
        ForeignKeyConstraint(
            [
                "organization_id",
                "project_id",
                "character_asset_id",
                "character_design_version_id",
            ],
            [
                "anime_character_design_versions.organization_id",
                "anime_character_design_versions.project_id",
                "anime_character_design_versions.character_asset_id",
                "anime_character_design_versions.id",
            ],
            name="fk_anime_character_pose_versions_design_scope",
            ondelete="RESTRICT",
        ),
    )
    pose_id: Mapped[UUID] = mapped_column(PostgreSQLUUID(as_uuid=True), nullable=False)
    character_asset_id: Mapped[UUID] = mapped_column(PostgreSQLUUID(as_uuid=True), nullable=False)
    character_design_version_id: Mapped[UUID] = mapped_column(
        PostgreSQLUUID(as_uuid=True), nullable=False
    )
    display_name: Mapped[str] = mapped_column(String(160), nullable=False)
    pose_description: Mapped[str] = mapped_column(Text(), nullable=False, default="")
    body_rotation: Mapped[str] = mapped_column(Text(), nullable=False, default="")
    limb_position: Mapped[str] = mapped_column(Text(), nullable=False, default="")
    hand_gesture: Mapped[str] = mapped_column(Text(), nullable=False, default="")
    silhouette_notes: Mapped[str] = mapped_column(Text(), nullable=False, default="")


class AnimeCharacterAction(Base, StableRecord):
    __tablename__ = "anime_character_actions"
    __table_args__ = (
        CheckConstraint("revision >= 1", name="ck_anime_character_actions_revision"),
        CheckConstraint(
            "status IN ('DRAFT', 'ACTIVE', 'ARCHIVED')",
            name="ck_anime_character_actions_status",
        ),
        ForeignKeyConstraint(
            ["organization_id", "project_id", "character_asset_id"],
            ["assets.organization_id", "assets.project_id", "assets.id"],
            name="fk_anime_character_actions_asset_scope",
            ondelete="RESTRICT",
        ),
        ForeignKeyConstraint(
            ["organization_id", "project_id", "character_asset_id", "design_id"],
            [
                "anime_character_designs.organization_id",
                "anime_character_designs.project_id",
                "anime_character_designs.character_asset_id",
                "anime_character_designs.id",
            ],
            name="fk_anime_character_actions_design_scope",
            ondelete="RESTRICT",
        ),
        UniqueConstraint(
            "organization_id", "project_id", "id", name="uq_anime_character_actions_scope_id"
        ),
        ForeignKeyConstraint(
            ["id", "current_version_id"],
            ["anime_character_action_versions.action_id", "anime_character_action_versions.id"],
            name="fk_anime_character_actions_current_version",
            ondelete="RESTRICT",
            use_alter=True,
            deferrable=True,
            initially="DEFERRED",
        ),
    )
    character_asset_id: Mapped[UUID] = mapped_column(PostgreSQLUUID(as_uuid=True), nullable=False)
    design_id: Mapped[UUID] = mapped_column(PostgreSQLUUID(as_uuid=True), nullable=False)
    name: Mapped[str] = mapped_column(String(160), nullable=False)


class AnimeCharacterActionVersion(Base, ImmutableVersion):
    __tablename__ = "anime_character_action_versions"
    __table_args__ = (
        CheckConstraint("version_no >= 1", name="ck_anime_character_action_versions_no"),
        UniqueConstraint(
            "action_id", "version_no", name="uq_anime_character_action_versions_number"
        ),
        UniqueConstraint("action_id", "id", name="uq_anime_character_action_versions_parent_id"),
        UniqueConstraint(
            "organization_id",
            "project_id",
            "id",
            name="uq_anime_character_action_versions_scope_id",
        ),
        UniqueConstraint(
            "organization_id",
            "project_id",
            "character_asset_id",
            "id",
            name="uq_anime_character_action_versions_scope_character_id",
        ),
        ForeignKeyConstraint(
            ["organization_id", "project_id", "action_id"],
            [
                "anime_character_actions.organization_id",
                "anime_character_actions.project_id",
                "anime_character_actions.id",
            ],
            name="fk_anime_character_action_versions_parent_scope",
            ondelete="RESTRICT",
        ),
        ForeignKeyConstraint(
            [
                "organization_id",
                "project_id",
                "character_asset_id",
                "character_design_version_id",
            ],
            [
                "anime_character_design_versions.organization_id",
                "anime_character_design_versions.project_id",
                "anime_character_design_versions.character_asset_id",
                "anime_character_design_versions.id",
            ],
            name="fk_anime_character_action_versions_design_scope",
            ondelete="RESTRICT",
        ),
    )
    action_id: Mapped[UUID] = mapped_column(PostgreSQLUUID(as_uuid=True), nullable=False)
    character_asset_id: Mapped[UUID] = mapped_column(PostgreSQLUUID(as_uuid=True), nullable=False)
    character_design_version_id: Mapped[UUID] = mapped_column(
        PostgreSQLUUID(as_uuid=True), nullable=False
    )
    display_name: Mapped[str] = mapped_column(String(160), nullable=False)
    action_description: Mapped[str] = mapped_column(Text(), nullable=False, default="")
    duration_ms: Mapped[int | None] = mapped_column(Integer())
    loopable: Mapped[bool] = mapped_column(nullable=False, default=False)


class AnimeCharacterActionKeyframe(Base):
    __tablename__ = "anime_character_action_keyframes"
    __table_args__ = (
        CheckConstraint("ordinal >= 0", name="ck_anime_character_action_keyframes_ordinal"),
        CheckConstraint(
            "relative_time_ms IS NULL OR relative_time_ms >= 0",
            name="ck_anime_character_action_keyframes_time",
        ),
        UniqueConstraint(
            "action_version_id",
            "ordinal",
            name="uq_anime_character_action_keyframes_ordinal",
        ),
        UniqueConstraint(
            "organization_id",
            "project_id",
            "id",
            name="uq_anime_character_action_keyframes_scope_id",
        ),
        ForeignKeyConstraint(
            ["organization_id", "project_id", "character_asset_id"],
            ["assets.organization_id", "assets.project_id", "assets.id"],
            name="fk_anime_character_action_keyframes_character_scope",
            ondelete="RESTRICT",
        ),
        ForeignKeyConstraint(
            [
                "organization_id",
                "project_id",
                "character_asset_id",
                "action_version_id",
            ],
            [
                "anime_character_action_versions.organization_id",
                "anime_character_action_versions.project_id",
                "anime_character_action_versions.character_asset_id",
                "anime_character_action_versions.id",
            ],
            name="fk_anime_character_action_keyframes_action_scope",
            ondelete="RESTRICT",
        ),
        ForeignKeyConstraint(
            ["organization_id", "project_id", "pose_version_id"],
            [
                "anime_character_pose_versions.organization_id",
                "anime_character_pose_versions.project_id",
                "anime_character_pose_versions.id",
            ],
            name="fk_anime_character_action_keyframes_pose_scope",
            ondelete="RESTRICT",
        ),
        ForeignKeyConstraint(
            ["organization_id", "project_id", "expression_version_id"],
            [
                "anime_character_expression_versions.organization_id",
                "anime_character_expression_versions.project_id",
                "anime_character_expression_versions.id",
            ],
            name="fk_anime_character_action_keyframes_expression_scope",
            ondelete="RESTRICT",
        ),
    )
    id: Mapped[UUID] = mapped_column(PostgreSQLUUID(as_uuid=True), primary_key=True, default=uuid4)
    organization_id: Mapped[UUID] = mapped_column(PostgreSQLUUID(as_uuid=True), nullable=False)
    project_id: Mapped[UUID] = mapped_column(PostgreSQLUUID(as_uuid=True), nullable=False)
    character_asset_id: Mapped[UUID] = mapped_column(PostgreSQLUUID(as_uuid=True), nullable=False)
    action_version_id: Mapped[UUID] = mapped_column(PostgreSQLUUID(as_uuid=True), nullable=False)
    ordinal: Mapped[int] = mapped_column(Integer(), nullable=False)
    relative_time_ms: Mapped[int | None] = mapped_column(Integer())
    pose_version_id: Mapped[UUID | None] = mapped_column(PostgreSQLUUID(as_uuid=True))
    expression_version_id: Mapped[UUID | None] = mapped_column(PostgreSQLUUID(as_uuid=True))
    action_note: Mapped[str] = mapped_column(Text(), nullable=False, default="")


class AnimeCharacterCostumeDesign(Base, StableRecord):
    __tablename__ = "anime_character_costume_designs"
    __table_args__ = (
        CheckConstraint("revision >= 1", name="ck_anime_character_costume_designs_revision"),
        CheckConstraint(
            "status IN ('DRAFT', 'ACTIVE', 'ARCHIVED')",
            name="ck_anime_character_costume_designs_status",
        ),
        ForeignKeyConstraint(
            ["organization_id", "project_id", "character_asset_id"],
            ["assets.organization_id", "assets.project_id", "assets.id"],
            name="fk_anime_character_costume_designs_asset_scope",
            ondelete="RESTRICT",
        ),
        UniqueConstraint(
            "organization_id",
            "project_id",
            "id",
            name="uq_anime_character_costume_designs_scope_id",
        ),
        ForeignKeyConstraint(
            ["id", "current_version_id"],
            [
                "anime_character_costume_design_versions.costume_design_id",
                "anime_character_costume_design_versions.id",
            ],
            name="fk_anime_character_costume_designs_current_version",
            ondelete="RESTRICT",
            use_alter=True,
            deferrable=True,
            initially="DEFERRED",
        ),
    )
    character_asset_id: Mapped[UUID] = mapped_column(PostgreSQLUUID(as_uuid=True), nullable=False)
    name: Mapped[str] = mapped_column(String(160), nullable=False)


class AnimeCharacterCostumeDesignVersion(Base, ImmutableVersion):
    __tablename__ = "anime_character_costume_design_versions"
    __table_args__ = (
        CheckConstraint("version_no >= 1", name="ck_anime_costume_design_versions_no"),
        UniqueConstraint(
            "costume_design_id",
            "version_no",
            name="uq_anime_costume_design_versions_number",
        ),
        UniqueConstraint(
            "costume_design_id",
            "id",
            name="uq_anime_costume_design_versions_parent_id",
        ),
        UniqueConstraint(
            "organization_id",
            "project_id",
            "id",
            name="uq_anime_costume_design_versions_scope_id",
        ),
        ForeignKeyConstraint(
            ["organization_id", "project_id", "costume_design_id"],
            [
                "anime_character_costume_designs.organization_id",
                "anime_character_costume_designs.project_id",
                "anime_character_costume_designs.id",
            ],
            name="fk_anime_costume_design_versions_parent_scope",
            ondelete="RESTRICT",
        ),
        ForeignKeyConstraint(
            ["organization_id", "project_id", "character_asset_id"],
            ["assets.organization_id", "assets.project_id", "assets.id"],
            name="fk_anime_costume_design_versions_asset_scope",
            ondelete="RESTRICT",
        ),
        ForeignKeyConstraint(
            ["organization_id", "project_id", "character_asset_id", "source_asset_version_id"],
            [
                "asset_versions.organization_id",
                "asset_versions.project_id",
                "asset_versions.asset_id",
                "asset_versions.id",
            ],
            name="fk_anime_costume_design_versions_source_scope",
            ondelete="RESTRICT",
        ),
        ForeignKeyConstraint(
            ["organization_id", "project_id", "character_asset_id", "variant_version_id"],
            [
                "asset_variant_versions.organization_id",
                "asset_variant_versions.project_id",
                "asset_variant_versions.asset_id",
                "asset_variant_versions.id",
            ],
            name="fk_anime_costume_design_versions_variant_scope",
            ondelete="RESTRICT",
        ),
        ForeignKeyConstraint(
            [
                "organization_id",
                "project_id",
                "character_asset_id",
                "outfit_version_id",
            ],
            [
                "character_outfit_versions.organization_id",
                "character_outfit_versions.project_id",
                "character_outfit_versions.character_asset_id",
                "character_outfit_versions.id",
            ],
            name="fk_anime_costume_design_versions_outfit_scope",
            ondelete="RESTRICT",
        ),
        ForeignKeyConstraint(
            ["organization_id", "project_id", "style_bible_version_id"],
            [
                "anime_style_bible_versions.organization_id",
                "anime_style_bible_versions.project_id",
                "anime_style_bible_versions.id",
            ],
            name="fk_anime_costume_design_versions_style_scope",
            ondelete="RESTRICT",
        ),
    )
    costume_design_id: Mapped[UUID] = mapped_column(PostgreSQLUUID(as_uuid=True), nullable=False)
    character_asset_id: Mapped[UUID] = mapped_column(PostgreSQLUUID(as_uuid=True), nullable=False)
    source_asset_version_id: Mapped[UUID] = mapped_column(
        PostgreSQLUUID(as_uuid=True), nullable=False
    )
    variant_version_id: Mapped[UUID] = mapped_column(PostgreSQLUUID(as_uuid=True), nullable=False)
    outfit_version_id: Mapped[UUID | None] = mapped_column(PostgreSQLUUID(as_uuid=True))
    style_bible_version_id: Mapped[UUID] = mapped_column(
        PostgreSQLUUID(as_uuid=True), nullable=False
    )
    display_name: Mapped[str] = mapped_column(String(160), nullable=False)
    description: Mapped[str] = mapped_column(Text(), nullable=False, default="")
    color_notes: Mapped[str] = mapped_column(Text(), nullable=False, default="")
    material_notes: Mapped[str] = mapped_column(Text(), nullable=False, default="")
    fold_notes: Mapped[str] = mapped_column(Text(), nullable=False, default="")
    continuity_notes: Mapped[str] = mapped_column(Text(), nullable=False, default="")


class AnimeSceneDesign(Base, StableRecord):
    __tablename__ = "anime_scene_designs"
    __table_args__ = (
        CheckConstraint("revision >= 1", name="ck_anime_scene_designs_revision"),
        CheckConstraint(
            "status IN ('DRAFT', 'ACTIVE', 'ARCHIVED')",
            name="ck_anime_scene_designs_status",
        ),
        UniqueConstraint("scene_asset_id", "name", name="uq_anime_scene_designs_asset_name"),
        UniqueConstraint(
            "organization_id", "project_id", "id", name="uq_anime_scene_designs_scope_id"
        ),
        ForeignKeyConstraint(
            ["organization_id", "project_id", "scene_asset_id"],
            ["assets.organization_id", "assets.project_id", "assets.id"],
            name="fk_anime_scene_designs_asset_scope",
            ondelete="RESTRICT",
        ),
        ForeignKeyConstraint(
            ["id", "current_version_id"],
            ["anime_scene_design_versions.design_id", "anime_scene_design_versions.id"],
            name="fk_anime_scene_designs_current_version",
            ondelete="RESTRICT",
            use_alter=True,
            deferrable=True,
            initially="DEFERRED",
        ),
    )
    scene_asset_id: Mapped[UUID] = mapped_column(PostgreSQLUUID(as_uuid=True), nullable=False)
    name: Mapped[str] = mapped_column(String(160), nullable=False)


class AnimeSceneDesignVersion(Base, ImmutableVersion):
    __tablename__ = "anime_scene_design_versions"
    __table_args__ = (
        CheckConstraint("version_no >= 1", name="ck_anime_scene_design_versions_no"),
        UniqueConstraint("design_id", "version_no", name="uq_anime_scene_design_versions_number"),
        UniqueConstraint("design_id", "id", name="uq_anime_scene_design_versions_parent_id"),
        UniqueConstraint(
            "organization_id", "project_id", "id", name="uq_anime_scene_design_versions_scope_id"
        ),
        UniqueConstraint(
            "organization_id",
            "project_id",
            "scene_asset_id",
            "id",
            name="uq_anime_scene_design_versions_scope_scene_id",
        ),
        ForeignKeyConstraint(
            ["organization_id", "project_id", "design_id"],
            [
                "anime_scene_designs.organization_id",
                "anime_scene_designs.project_id",
                "anime_scene_designs.id",
            ],
            name="fk_anime_scene_design_versions_parent_scope",
            ondelete="RESTRICT",
        ),
        ForeignKeyConstraint(
            ["organization_id", "project_id", "scene_asset_id", "source_asset_version_id"],
            [
                "asset_versions.organization_id",
                "asset_versions.project_id",
                "asset_versions.asset_id",
                "asset_versions.id",
            ],
            name="fk_anime_scene_design_versions_source_scope",
            ondelete="RESTRICT",
        ),
        ForeignKeyConstraint(
            ["organization_id", "project_id", "style_bible_version_id"],
            [
                "anime_style_bible_versions.organization_id",
                "anime_style_bible_versions.project_id",
                "anime_style_bible_versions.id",
            ],
            name="fk_anime_scene_design_versions_style_scope",
            ondelete="RESTRICT",
        ),
    )
    design_id: Mapped[UUID] = mapped_column(PostgreSQLUUID(as_uuid=True), nullable=False)
    scene_asset_id: Mapped[UUID] = mapped_column(PostgreSQLUUID(as_uuid=True), nullable=False)
    source_asset_version_id: Mapped[UUID] = mapped_column(
        PostgreSQLUUID(as_uuid=True), nullable=False
    )
    style_bible_version_id: Mapped[UUID] = mapped_column(
        PostgreSQLUUID(as_uuid=True), nullable=False
    )
    display_name: Mapped[str] = mapped_column(String(160), nullable=False)
    perspective: Mapped[str] = mapped_column(Text(), nullable=False, default="")
    color_notes: Mapped[str] = mapped_column(Text(), nullable=False, default="")
    material_notes: Mapped[str] = mapped_column(Text(), nullable=False, default="")
    time_notes: Mapped[str] = mapped_column(Text(), nullable=False, default="")
    composition_rules: Mapped[str] = mapped_column(Text(), nullable=False, default="")
    continuity_notes: Mapped[str] = mapped_column(Text(), nullable=False, default="")


class AnimeSceneLayer(Base):
    __tablename__ = "anime_scene_layers"
    __table_args__ = (
        CheckConstraint(
            "layer_role IN ('BACKGROUND', 'MIDGROUND', 'FOREGROUND', 'CHARACTER', "
            "'EFFECT', 'TEXT', 'OTHER')",
            name="ck_anime_scene_layers_role",
        ),
        CheckConstraint("ordinal >= 0", name="ck_anime_scene_layers_ordinal"),
        UniqueConstraint(
            "scene_design_version_id",
            "ordinal",
            name="uq_anime_scene_layers_ordinal",
        ),
        UniqueConstraint(
            "organization_id",
            "project_id",
            "id",
            name="uq_anime_scene_layers_scope_id",
        ),
        ForeignKeyConstraint(
            ["organization_id", "project_id", "scene_asset_id"],
            ["assets.organization_id", "assets.project_id", "assets.id"],
            name="fk_anime_scene_layers_asset_scope",
            ondelete="RESTRICT",
        ),
        ForeignKeyConstraint(
            [
                "organization_id",
                "project_id",
                "scene_asset_id",
                "scene_design_version_id",
            ],
            [
                "anime_scene_design_versions.organization_id",
                "anime_scene_design_versions.project_id",
                "anime_scene_design_versions.scene_asset_id",
                "anime_scene_design_versions.id",
            ],
            name="fk_anime_scene_layers_version_scope",
            ondelete="RESTRICT",
        ),
    )
    id: Mapped[UUID] = mapped_column(PostgreSQLUUID(as_uuid=True), primary_key=True, default=uuid4)
    organization_id: Mapped[UUID] = mapped_column(PostgreSQLUUID(as_uuid=True), nullable=False)
    project_id: Mapped[UUID] = mapped_column(PostgreSQLUUID(as_uuid=True), nullable=False)
    scene_asset_id: Mapped[UUID] = mapped_column(PostgreSQLUUID(as_uuid=True), nullable=False)
    scene_design_version_id: Mapped[UUID] = mapped_column(
        PostgreSQLUUID(as_uuid=True), nullable=False
    )
    layer_role: Mapped[str] = mapped_column(String(20), nullable=False)
    ordinal: Mapped[int] = mapped_column(Integer(), nullable=False)
    description: Mapped[str] = mapped_column(Text(), nullable=False, default="")
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), nullable=False
    )


class AnimePropDesign(Base, StableRecord):
    __tablename__ = "anime_prop_designs"
    __table_args__ = (
        CheckConstraint("revision >= 1", name="ck_anime_prop_designs_revision"),
        CheckConstraint(
            "status IN ('DRAFT', 'ACTIVE', 'ARCHIVED')",
            name="ck_anime_prop_designs_status",
        ),
        UniqueConstraint("prop_asset_id", "name", name="uq_anime_prop_designs_asset_name"),
        UniqueConstraint(
            "organization_id", "project_id", "id", name="uq_anime_prop_designs_scope_id"
        ),
        ForeignKeyConstraint(
            ["organization_id", "project_id", "prop_asset_id"],
            ["assets.organization_id", "assets.project_id", "assets.id"],
            name="fk_anime_prop_designs_asset_scope",
            ondelete="RESTRICT",
        ),
        ForeignKeyConstraint(
            ["id", "current_version_id"],
            ["anime_prop_design_versions.design_id", "anime_prop_design_versions.id"],
            name="fk_anime_prop_designs_current_version",
            ondelete="RESTRICT",
            use_alter=True,
            deferrable=True,
            initially="DEFERRED",
        ),
    )
    prop_asset_id: Mapped[UUID] = mapped_column(PostgreSQLUUID(as_uuid=True), nullable=False)
    name: Mapped[str] = mapped_column(String(160), nullable=False)


class AnimePropDesignVersion(Base, ImmutableVersion):
    __tablename__ = "anime_prop_design_versions"
    __table_args__ = (
        CheckConstraint("version_no >= 1", name="ck_anime_prop_design_versions_no"),
        UniqueConstraint("design_id", "version_no", name="uq_anime_prop_design_versions_number"),
        UniqueConstraint("design_id", "id", name="uq_anime_prop_design_versions_parent_id"),
        UniqueConstraint(
            "organization_id", "project_id", "id", name="uq_anime_prop_design_versions_scope_id"
        ),
        UniqueConstraint(
            "organization_id",
            "project_id",
            "prop_asset_id",
            "id",
            name="uq_anime_prop_design_versions_scope_prop_id",
        ),
        ForeignKeyConstraint(
            ["organization_id", "project_id", "design_id"],
            [
                "anime_prop_designs.organization_id",
                "anime_prop_designs.project_id",
                "anime_prop_designs.id",
            ],
            name="fk_anime_prop_design_versions_parent_scope",
            ondelete="RESTRICT",
        ),
        ForeignKeyConstraint(
            ["organization_id", "project_id", "prop_asset_id", "source_asset_version_id"],
            [
                "asset_versions.organization_id",
                "asset_versions.project_id",
                "asset_versions.asset_id",
                "asset_versions.id",
            ],
            name="fk_anime_prop_design_versions_source_scope",
            ondelete="RESTRICT",
        ),
        ForeignKeyConstraint(
            ["organization_id", "project_id", "style_bible_version_id"],
            [
                "anime_style_bible_versions.organization_id",
                "anime_style_bible_versions.project_id",
                "anime_style_bible_versions.id",
            ],
            name="fk_anime_prop_design_versions_style_scope",
            ondelete="RESTRICT",
        ),
    )
    design_id: Mapped[UUID] = mapped_column(PostgreSQLUUID(as_uuid=True), nullable=False)
    prop_asset_id: Mapped[UUID] = mapped_column(PostgreSQLUUID(as_uuid=True), nullable=False)
    source_asset_version_id: Mapped[UUID] = mapped_column(
        PostgreSQLUUID(as_uuid=True), nullable=False
    )
    style_bible_version_id: Mapped[UUID] = mapped_column(
        PostgreSQLUUID(as_uuid=True), nullable=False
    )
    display_name: Mapped[str] = mapped_column(String(160), nullable=False)
    appearance: Mapped[str] = mapped_column(Text(), nullable=False, default="")
    material_notes: Mapped[str] = mapped_column(Text(), nullable=False, default="")
    color_notes: Mapped[str] = mapped_column(Text(), nullable=False, default="")
    scale_notes: Mapped[str] = mapped_column(Text(), nullable=False, default="")
    time_notes: Mapped[str] = mapped_column(Text(), nullable=False, default="")
    continuity_notes: Mapped[str] = mapped_column(Text(), nullable=False, default="")


class AnimeMediaBinding(Base):
    __tablename__ = "anime_media_bindings"
    __table_args__ = (
        CheckConstraint(
            "(model_sheet_view_id IS NOT NULL)::integer + "
            "(character_design_version_id IS NOT NULL)::integer + "
            "(expression_version_id IS NOT NULL)::integer + "
            "(pose_version_id IS NOT NULL)::integer + "
            "(action_keyframe_id IS NOT NULL)::integer + "
            "(costume_design_version_id IS NOT NULL)::integer + "
            "(scene_design_version_id IS NOT NULL)::integer + "
            "(scene_layer_id IS NOT NULL)::integer + "
            "(prop_design_version_id IS NOT NULL)::integer + "
            "(panel_version_id IS NOT NULL)::integer = 1",
            name="ck_anime_media_bindings_exactly_one_target",
        ),
        CheckConstraint("ordinal >= 0", name="ck_anime_media_bindings_ordinal"),
        ForeignKeyConstraint(
            ["organization_id", "project_id", "media_id"],
            ["media_assets.organization_id", "media_assets.project_id", "media_assets.id"],
            name="fk_anime_media_bindings_media_scope",
            ondelete="RESTRICT",
        ),
        ForeignKeyConstraint(
            ["organization_id", "project_id", "model_sheet_view_id"],
            [
                "anime_character_model_sheet_views.organization_id",
                "anime_character_model_sheet_views.project_id",
                "anime_character_model_sheet_views.id",
            ],
            name="fk_anime_media_bindings_model_sheet_scope",
            ondelete="RESTRICT",
        ),
        ForeignKeyConstraint(
            ["organization_id", "project_id", "character_design_version_id"],
            [
                "anime_character_design_versions.organization_id",
                "anime_character_design_versions.project_id",
                "anime_character_design_versions.id",
            ],
            name="fk_anime_media_bindings_character_design_scope",
            ondelete="RESTRICT",
        ),
        ForeignKeyConstraint(
            ["organization_id", "project_id", "expression_version_id"],
            [
                "anime_character_expression_versions.organization_id",
                "anime_character_expression_versions.project_id",
                "anime_character_expression_versions.id",
            ],
            name="fk_anime_media_bindings_expression_scope",
            ondelete="RESTRICT",
        ),
        ForeignKeyConstraint(
            ["organization_id", "project_id", "pose_version_id"],
            [
                "anime_character_pose_versions.organization_id",
                "anime_character_pose_versions.project_id",
                "anime_character_pose_versions.id",
            ],
            name="fk_anime_media_bindings_pose_scope",
            ondelete="RESTRICT",
        ),
        ForeignKeyConstraint(
            ["organization_id", "project_id", "action_keyframe_id"],
            [
                "anime_character_action_keyframes.organization_id",
                "anime_character_action_keyframes.project_id",
                "anime_character_action_keyframes.id",
            ],
            name="fk_anime_media_bindings_keyframe_scope",
            ondelete="RESTRICT",
        ),
        ForeignKeyConstraint(
            ["organization_id", "project_id", "costume_design_version_id"],
            [
                "anime_character_costume_design_versions.organization_id",
                "anime_character_costume_design_versions.project_id",
                "anime_character_costume_design_versions.id",
            ],
            name="fk_anime_media_bindings_costume_scope",
            ondelete="RESTRICT",
        ),
        ForeignKeyConstraint(
            ["organization_id", "project_id", "scene_design_version_id"],
            [
                "anime_scene_design_versions.organization_id",
                "anime_scene_design_versions.project_id",
                "anime_scene_design_versions.id",
            ],
            name="fk_anime_media_bindings_scene_scope",
            ondelete="RESTRICT",
        ),
        ForeignKeyConstraint(
            ["organization_id", "project_id", "scene_layer_id"],
            [
                "anime_scene_layers.organization_id",
                "anime_scene_layers.project_id",
                "anime_scene_layers.id",
            ],
            name="fk_anime_media_bindings_scene_layer_scope",
            ondelete="RESTRICT",
        ),
        ForeignKeyConstraint(
            ["organization_id", "project_id", "prop_design_version_id"],
            [
                "anime_prop_design_versions.organization_id",
                "anime_prop_design_versions.project_id",
                "anime_prop_design_versions.id",
            ],
            name="fk_anime_media_bindings_prop_scope",
            ondelete="RESTRICT",
        ),
        ForeignKeyConstraint(
            ["organization_id", "project_id", "panel_version_id"],
            [
                "motion_comic_panel_versions.organization_id",
                "motion_comic_panel_versions.project_id",
                "motion_comic_panel_versions.id",
            ],
            name="fk_anime_media_bindings_panel_scope",
            ondelete="RESTRICT",
        ),
        Index(
            "uq_anime_media_bindings_view_media_role",
            "model_sheet_view_id",
            "media_id",
            "role",
            unique=True,
            postgresql_where=text("model_sheet_view_id IS NOT NULL"),
        ),
        Index(
            "uq_anime_media_bindings_design_media_role",
            "character_design_version_id",
            "media_id",
            "role",
            unique=True,
            postgresql_where=text("character_design_version_id IS NOT NULL"),
        ),
    )
    id: Mapped[UUID] = mapped_column(PostgreSQLUUID(as_uuid=True), primary_key=True, default=uuid4)
    organization_id: Mapped[UUID] = mapped_column(PostgreSQLUUID(as_uuid=True), nullable=False)
    project_id: Mapped[UUID] = mapped_column(PostgreSQLUUID(as_uuid=True), nullable=False)
    model_sheet_view_id: Mapped[UUID | None] = mapped_column(PostgreSQLUUID(as_uuid=True))
    character_design_version_id: Mapped[UUID | None] = mapped_column(PostgreSQLUUID(as_uuid=True))
    expression_version_id: Mapped[UUID | None] = mapped_column(PostgreSQLUUID(as_uuid=True))
    pose_version_id: Mapped[UUID | None] = mapped_column(PostgreSQLUUID(as_uuid=True))
    action_keyframe_id: Mapped[UUID | None] = mapped_column(PostgreSQLUUID(as_uuid=True))
    costume_design_version_id: Mapped[UUID | None] = mapped_column(PostgreSQLUUID(as_uuid=True))
    scene_design_version_id: Mapped[UUID | None] = mapped_column(PostgreSQLUUID(as_uuid=True))
    scene_layer_id: Mapped[UUID | None] = mapped_column(PostgreSQLUUID(as_uuid=True))
    prop_design_version_id: Mapped[UUID | None] = mapped_column(PostgreSQLUUID(as_uuid=True))
    panel_version_id: Mapped[UUID | None] = mapped_column(PostgreSQLUUID(as_uuid=True))
    media_id: Mapped[UUID] = mapped_column(PostgreSQLUUID(as_uuid=True), nullable=False)
    media_sha256: Mapped[str] = mapped_column(String(64), nullable=False)
    role: Mapped[str] = mapped_column(String(80), nullable=False, default="REFERENCE")
    ordinal: Mapped[int] = mapped_column(Integer(), nullable=False, default=0)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), nullable=False
    )


class AnimationTimeline(Base, StableRecord):
    __tablename__ = "animation_timelines"
    __table_args__ = (
        CheckConstraint("revision >= 1", name="ck_animation_timelines_revision"),
        CheckConstraint(
            "status IN ('DRAFT', 'ACTIVE', 'ARCHIVED')",
            name="ck_animation_timelines_status",
        ),
        ForeignKeyConstraint(
            ["organization_id", "project_id", "episode_id"],
            ["episodes.organization_id", "episodes.project_id", "episodes.id"],
            name="fk_animation_timelines_episode_scope",
            ondelete="RESTRICT",
        ),
        ForeignKeyConstraint(
            ["organization_id", "project_id", "character_design_id"],
            [
                "anime_character_designs.organization_id",
                "anime_character_designs.project_id",
                "anime_character_designs.id",
            ],
            name="fk_animation_timelines_character_design_scope",
            ondelete="RESTRICT",
        ),
        UniqueConstraint(
            "organization_id", "project_id", "id", name="uq_animation_timelines_scope_id"
        ),
        ForeignKeyConstraint(
            ["id", "current_version_id"],
            [
                "animation_timeline_versions.timeline_id",
                "animation_timeline_versions.id",
            ],
            name="fk_animation_timelines_current_version",
            ondelete="RESTRICT",
            use_alter=True,
            deferrable=True,
            initially="DEFERRED",
        ),
    )
    episode_id: Mapped[UUID | None] = mapped_column(PostgreSQLUUID(as_uuid=True))
    character_design_id: Mapped[UUID | None] = mapped_column(PostgreSQLUUID(as_uuid=True))
    name: Mapped[str] = mapped_column(String(160), nullable=False)


class AnimationTimelineVersion(Base, ImmutableVersion):
    __tablename__ = "animation_timeline_versions"
    __table_args__ = (
        CheckConstraint("version_no >= 1", name="ck_animation_timeline_versions_no"),
        CheckConstraint("duration_ms >= 0", name="ck_animation_timeline_versions_duration"),
        UniqueConstraint("timeline_id", "version_no", name="uq_animation_timeline_versions_number"),
        UniqueConstraint("timeline_id", "id", name="uq_animation_timeline_versions_parent_id"),
        UniqueConstraint(
            "organization_id", "project_id", "id", name="uq_animation_timeline_versions_scope_id"
        ),
        ForeignKeyConstraint(
            ["organization_id", "project_id", "timeline_id"],
            [
                "animation_timelines.organization_id",
                "animation_timelines.project_id",
                "animation_timelines.id",
            ],
            name="fk_animation_timeline_versions_parent_scope",
            ondelete="RESTRICT",
        ),
        ForeignKeyConstraint(
            ["organization_id", "project_id", "episode_id"],
            ["episodes.organization_id", "episodes.project_id", "episodes.id"],
            name="fk_animation_timeline_versions_episode_scope",
            ondelete="RESTRICT",
        ),
        ForeignKeyConstraint(
            ["organization_id", "project_id", "character_design_id"],
            [
                "anime_character_designs.organization_id",
                "anime_character_designs.project_id",
                "anime_character_designs.id",
            ],
            name="fk_animation_timeline_versions_character_design_scope",
            ondelete="RESTRICT",
        ),
    )
    timeline_id: Mapped[UUID] = mapped_column(PostgreSQLUUID(as_uuid=True), nullable=False)
    episode_id: Mapped[UUID | None] = mapped_column(PostgreSQLUUID(as_uuid=True))
    character_design_id: Mapped[UUID | None] = mapped_column(PostgreSQLUUID(as_uuid=True))
    title: Mapped[str] = mapped_column(String(160), nullable=False)
    duration_ms: Mapped[int] = mapped_column(Integer(), nullable=False, default=0)
    frame_rate: Mapped[str] = mapped_column(String(40), nullable=False, default="")
    notes: Mapped[str] = mapped_column(Text(), nullable=False, default="")


class AnimationTrack(Base):
    __tablename__ = "animation_tracks"
    __table_args__ = (
        CheckConstraint(
            "track_type IN ('CHARACTER', 'CAMERA', 'AUDIO', 'EFFECT', 'TEXT', 'PROP', 'OTHER')",
            name="ck_animation_tracks_type",
        ),
        CheckConstraint("ordinal >= 0", name="ck_animation_tracks_ordinal"),
        UniqueConstraint("timeline_version_id", "ordinal", name="uq_animation_tracks_ordinal"),
        UniqueConstraint("timeline_version_id", "id", name="uq_animation_tracks_version_id"),
        UniqueConstraint(
            "organization_id",
            "project_id",
            "timeline_version_id",
            "id",
            name="uq_animation_tracks_scope_version_id",
        ),
        ForeignKeyConstraint(
            ["organization_id", "project_id", "timeline_version_id"],
            [
                "animation_timeline_versions.organization_id",
                "animation_timeline_versions.project_id",
                "animation_timeline_versions.id",
            ],
            name="fk_animation_tracks_version_scope",
            ondelete="RESTRICT",
        ),
    )
    id: Mapped[UUID] = mapped_column(PostgreSQLUUID(as_uuid=True), primary_key=True, default=uuid4)
    organization_id: Mapped[UUID] = mapped_column(PostgreSQLUUID(as_uuid=True), nullable=False)
    project_id: Mapped[UUID] = mapped_column(PostgreSQLUUID(as_uuid=True), nullable=False)
    timeline_version_id: Mapped[UUID] = mapped_column(PostgreSQLUUID(as_uuid=True), nullable=False)
    track_type: Mapped[str] = mapped_column(String(20), nullable=False)
    name: Mapped[str] = mapped_column(String(160), nullable=False)
    ordinal: Mapped[int] = mapped_column(Integer(), nullable=False)
    notes: Mapped[str] = mapped_column(Text(), nullable=False, default="")


class AnimationEvent(Base):
    __tablename__ = "animation_events"
    __table_args__ = (
        CheckConstraint(
            "start_ms >= 0 AND end_ms >= start_ms",
            name="ck_animation_events_range",
        ),
        CheckConstraint("ordinal >= 0", name="ck_animation_events_ordinal"),
        UniqueConstraint("track_id", "ordinal", name="uq_animation_events_ordinal"),
        ForeignKeyConstraint(
            ["organization_id", "project_id", "timeline_version_id", "track_id"],
            [
                "animation_tracks.organization_id",
                "animation_tracks.project_id",
                "animation_tracks.timeline_version_id",
                "animation_tracks.id",
            ],
            name="fk_animation_events_track_scope",
            ondelete="RESTRICT",
        ),
        ForeignKeyConstraint(
            ["organization_id", "project_id", "character_action_version_id"],
            [
                "anime_character_action_versions.organization_id",
                "anime_character_action_versions.project_id",
                "anime_character_action_versions.id",
            ],
            name="fk_animation_events_action_scope",
            ondelete="RESTRICT",
        ),
        ForeignKeyConstraint(
            ["organization_id", "project_id", "expression_version_id"],
            [
                "anime_character_expression_versions.organization_id",
                "anime_character_expression_versions.project_id",
                "anime_character_expression_versions.id",
            ],
            name="fk_animation_events_expression_scope",
            ondelete="RESTRICT",
        ),
        ForeignKeyConstraint(
            ["organization_id", "project_id", "pose_version_id"],
            [
                "anime_character_pose_versions.organization_id",
                "anime_character_pose_versions.project_id",
                "anime_character_pose_versions.id",
            ],
            name="fk_animation_events_pose_scope",
            ondelete="RESTRICT",
        ),
        ForeignKeyConstraint(
            ["organization_id", "project_id", "media_id"],
            ["media_assets.organization_id", "media_assets.project_id", "media_assets.id"],
            name="fk_animation_events_media_scope",
            ondelete="RESTRICT",
        ),
    )
    id: Mapped[UUID] = mapped_column(PostgreSQLUUID(as_uuid=True), primary_key=True, default=uuid4)
    organization_id: Mapped[UUID] = mapped_column(PostgreSQLUUID(as_uuid=True), nullable=False)
    project_id: Mapped[UUID] = mapped_column(PostgreSQLUUID(as_uuid=True), nullable=False)
    timeline_version_id: Mapped[UUID] = mapped_column(PostgreSQLUUID(as_uuid=True), nullable=False)
    track_id: Mapped[UUID] = mapped_column(PostgreSQLUUID(as_uuid=True), nullable=False)
    ordinal: Mapped[int] = mapped_column(Integer(), nullable=False)
    event_type: Mapped[str] = mapped_column(String(80), nullable=False)
    start_ms: Mapped[int] = mapped_column(Integer(), nullable=False)
    end_ms: Mapped[int] = mapped_column(Integer(), nullable=False)
    character_action_version_id: Mapped[UUID | None] = mapped_column(PostgreSQLUUID(as_uuid=True))
    expression_version_id: Mapped[UUID | None] = mapped_column(PostgreSQLUUID(as_uuid=True))
    pose_version_id: Mapped[UUID | None] = mapped_column(PostgreSQLUUID(as_uuid=True))
    media_id: Mapped[UUID | None] = mapped_column(PostgreSQLUUID(as_uuid=True))
    description: Mapped[str] = mapped_column(Text(), nullable=False, default="")


class MotionComicPanel(Base, StableRecord):
    __tablename__ = "motion_comic_panels"
    __table_args__ = (
        CheckConstraint("revision >= 1", name="ck_motion_comic_panels_revision"),
        CheckConstraint(
            "status IN ('DRAFT', 'ACTIVE', 'ARCHIVED')",
            name="ck_motion_comic_panels_status",
        ),
        CheckConstraint("panel_order >= 0", name="ck_motion_comic_panels_order"),
        ForeignKeyConstraint(
            ["organization_id", "project_id", "episode_id"],
            ["episodes.organization_id", "episodes.project_id", "episodes.id"],
            name="fk_motion_comic_panels_episode_scope",
            ondelete="RESTRICT",
        ),
        UniqueConstraint(
            "organization_id", "project_id", "id", name="uq_motion_comic_panels_scope_id"
        ),
        ForeignKeyConstraint(
            ["id", "current_version_id"],
            [
                "motion_comic_panel_versions.panel_id",
                "motion_comic_panel_versions.id",
            ],
            name="fk_motion_comic_panels_current_version",
            ondelete="RESTRICT",
            use_alter=True,
            deferrable=True,
            initially="DEFERRED",
        ),
    )
    episode_id: Mapped[UUID | None] = mapped_column(PostgreSQLUUID(as_uuid=True))
    name: Mapped[str] = mapped_column(String(160), nullable=False)
    panel_order: Mapped[int] = mapped_column(Integer(), nullable=False, default=0)


class MotionComicPanelVersion(Base, ImmutableVersion):
    __tablename__ = "motion_comic_panel_versions"
    __table_args__ = (
        CheckConstraint("version_no >= 1", name="ck_motion_comic_panel_versions_no"),
        UniqueConstraint("panel_id", "version_no", name="uq_motion_comic_panel_versions_number"),
        UniqueConstraint("panel_id", "id", name="uq_motion_comic_panel_versions_parent_id"),
        UniqueConstraint(
            "organization_id", "project_id", "id", name="uq_motion_comic_panel_versions_scope_id"
        ),
        UniqueConstraint(
            "organization_id",
            "project_id",
            "panel_id",
            "id",
            name="uq_motion_comic_panel_versions_scope_panel_id",
        ),
        ForeignKeyConstraint(
            ["organization_id", "project_id", "panel_id"],
            [
                "motion_comic_panels.organization_id",
                "motion_comic_panels.project_id",
                "motion_comic_panels.id",
            ],
            name="fk_motion_comic_panel_versions_parent_scope",
            ondelete="RESTRICT",
        ),
    )
    panel_id: Mapped[UUID] = mapped_column(PostgreSQLUUID(as_uuid=True), nullable=False)
    composition: Mapped[str] = mapped_column(Text(), nullable=False, default="")
    reading_rhythm: Mapped[str] = mapped_column(Text(), nullable=False, default="")
    enter_direction: Mapped[str] = mapped_column(String(80), nullable=False, default="")
    exit_direction: Mapped[str] = mapped_column(String(80), nullable=False, default="")
    camera_hint: Mapped[str] = mapped_column(Text(), nullable=False, default="")
    subtitle_hint: Mapped[str] = mapped_column(Text(), nullable=False, default="")
    sound_hint: Mapped[str] = mapped_column(Text(), nullable=False, default="")
    crop_x: Mapped[int] = mapped_column(Integer(), nullable=False, default=0)
    crop_y: Mapped[int] = mapped_column(Integer(), nullable=False, default=0)
    crop_width: Mapped[int | None] = mapped_column(Integer())
    crop_height: Mapped[int | None] = mapped_column(Integer())
    transition: Mapped[str] = mapped_column(String(80), nullable=False, default="")


class PanelReferenceCommon:
    id: Mapped[UUID] = mapped_column(PostgreSQLUUID(as_uuid=True), primary_key=True, default=uuid4)
    organization_id: Mapped[UUID] = mapped_column(PostgreSQLUUID(as_uuid=True), nullable=False)
    project_id: Mapped[UUID] = mapped_column(PostgreSQLUUID(as_uuid=True), nullable=False)
    panel_version_id: Mapped[UUID] = mapped_column(PostgreSQLUUID(as_uuid=True), nullable=False)
    role: Mapped[str] = mapped_column(String(80), nullable=False, default="REFERENCE")
    ordinal: Mapped[int] = mapped_column(Integer(), nullable=False, default=0)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), nullable=False
    )


class MotionComicPanelCharacterRef(Base, PanelReferenceCommon):
    __tablename__ = "motion_comic_panel_character_refs"
    __table_args__ = (
        CheckConstraint("ordinal >= 0", name="ck_motion_comic_panel_character_refs_ordinal"),
        UniqueConstraint(
            "panel_version_id",
            "character_design_version_id",
            name="uq_motion_comic_panel_character_refs_target",
        ),
        ForeignKeyConstraint(
            ["organization_id", "project_id", "panel_version_id"],
            [
                "motion_comic_panel_versions.organization_id",
                "motion_comic_panel_versions.project_id",
                "motion_comic_panel_versions.id",
            ],
            name="fk_motion_comic_panel_character_refs_panel_scope",
            ondelete="RESTRICT",
        ),
        ForeignKeyConstraint(
            ["organization_id", "project_id", "character_design_version_id"],
            [
                "anime_character_design_versions.organization_id",
                "anime_character_design_versions.project_id",
                "anime_character_design_versions.id",
            ],
            name="fk_motion_comic_panel_character_refs_target_scope",
            ondelete="RESTRICT",
        ),
    )
    character_design_version_id: Mapped[UUID] = mapped_column(
        PostgreSQLUUID(as_uuid=True), nullable=False
    )


class MotionComicPanelSceneRef(Base, PanelReferenceCommon):
    __tablename__ = "motion_comic_panel_scene_refs"
    __table_args__ = (
        CheckConstraint("ordinal >= 0", name="ck_motion_comic_panel_scene_refs_ordinal"),
        UniqueConstraint(
            "panel_version_id",
            "scene_design_version_id",
            name="uq_motion_comic_panel_scene_refs_target",
        ),
        ForeignKeyConstraint(
            ["organization_id", "project_id", "panel_version_id"],
            [
                "motion_comic_panel_versions.organization_id",
                "motion_comic_panel_versions.project_id",
                "motion_comic_panel_versions.id",
            ],
            name="fk_motion_comic_panel_scene_refs_panel_scope",
            ondelete="RESTRICT",
        ),
        ForeignKeyConstraint(
            ["organization_id", "project_id", "scene_design_version_id"],
            [
                "anime_scene_design_versions.organization_id",
                "anime_scene_design_versions.project_id",
                "anime_scene_design_versions.id",
            ],
            name="fk_motion_comic_panel_scene_refs_target_scope",
            ondelete="RESTRICT",
        ),
    )
    scene_design_version_id: Mapped[UUID] = mapped_column(
        PostgreSQLUUID(as_uuid=True), nullable=False
    )


class MotionComicPanelPropRef(Base, PanelReferenceCommon):
    __tablename__ = "motion_comic_panel_prop_refs"
    __table_args__ = (
        CheckConstraint("ordinal >= 0", name="ck_motion_comic_panel_prop_refs_ordinal"),
        UniqueConstraint(
            "panel_version_id",
            "prop_design_version_id",
            name="uq_motion_comic_panel_prop_refs_target",
        ),
        ForeignKeyConstraint(
            ["organization_id", "project_id", "panel_version_id"],
            [
                "motion_comic_panel_versions.organization_id",
                "motion_comic_panel_versions.project_id",
                "motion_comic_panel_versions.id",
            ],
            name="fk_motion_comic_panel_prop_refs_panel_scope",
            ondelete="RESTRICT",
        ),
        ForeignKeyConstraint(
            ["organization_id", "project_id", "prop_design_version_id"],
            [
                "anime_prop_design_versions.organization_id",
                "anime_prop_design_versions.project_id",
                "anime_prop_design_versions.id",
            ],
            name="fk_motion_comic_panel_prop_refs_target_scope",
            ondelete="RESTRICT",
        ),
    )
    prop_design_version_id: Mapped[UUID] = mapped_column(
        PostgreSQLUUID(as_uuid=True), nullable=False
    )


def _enforce_professional_scope_contracts() -> None:
    prefixes = ("live_action_", "anime_", "animation_", "motion_comic_")
    for table_name, table in Base.metadata.tables.items():
        if not table_name.startswith(prefixes):
            continue
        constraint_names = {constraint.name for constraint in table.constraints}
        has_scope_unique = any(
            isinstance(constraint, UniqueConstraint)
            and tuple(column.name for column in constraint.columns)
            == ("organization_id", "project_id", "id")
            for constraint in table.constraints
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
        if f"fk_{table_name}_org_project_scope" not in constraint_names:
            table.append_constraint(
                ForeignKeyConstraint(
                    ["organization_id", "project_id"],
                    ["projects.organization_id", "projects.id"],
                    name=f"fk_{table_name}_org_project_scope",
                    ondelete="RESTRICT",
                )
            )


_enforce_professional_scope_contracts()
