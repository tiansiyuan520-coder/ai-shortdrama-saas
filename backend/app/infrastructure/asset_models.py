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
    text,
)
from sqlalchemy.dialects.postgresql import JSONB
from sqlalchemy.dialects.postgresql import UUID as PostgreSQLUUID
from sqlalchemy.orm import Mapped, mapped_column

from app.infrastructure.database_models import Base, TimestampMixin


class AssetVersion(Base):
    __tablename__ = "asset_versions"
    __table_args__ = (
        CheckConstraint("version_no >= 1", name="ck_asset_versions_number"),
        CheckConstraint(
            "status IN ('draft', 'active', 'archived')",
            name="ck_asset_versions_status",
        ),
        UniqueConstraint("asset_id", "version_no", name="uq_asset_versions_asset_number"),
        UniqueConstraint("asset_id", "id", name="uq_asset_versions_asset_id"),
        UniqueConstraint("organization_id", "project_id", "id", name="uq_asset_versions_scope_id"),
        UniqueConstraint(
            "organization_id",
            "project_id",
            "asset_id",
            "id",
            name="uq_asset_versions_scope_asset_id",
        ),
        ForeignKeyConstraint(
            ["organization_id", "project_id"],
            ["projects.organization_id", "projects.id"],
            name="fk_asset_versions_project_scope",
            ondelete="RESTRICT",
        ),
        ForeignKeyConstraint(
            ["organization_id", "project_id", "asset_id"],
            ["assets.organization_id", "assets.project_id", "assets.id"],
            name="fk_asset_versions_asset_scope",
            ondelete="RESTRICT",
        ),
        Index("ix_asset_versions_asset_number", "asset_id", "version_no"),
    )

    id: Mapped[UUID] = mapped_column(PostgreSQLUUID(as_uuid=True), primary_key=True, default=uuid4)
    organization_id: Mapped[UUID] = mapped_column(PostgreSQLUUID(as_uuid=True), nullable=False)
    project_id: Mapped[UUID] = mapped_column(
        PostgreSQLUUID(as_uuid=True),
        ForeignKey("projects.id", ondelete="RESTRICT"),
        nullable=False,
    )
    asset_id: Mapped[UUID] = mapped_column(
        PostgreSQLUUID(as_uuid=True),
        ForeignKey("assets.id", ondelete="RESTRICT"),
        nullable=False,
    )
    version_no: Mapped[int] = mapped_column(Integer(), nullable=False)
    display_name: Mapped[str] = mapped_column(String(160), nullable=False)
    summary: Mapped[str] = mapped_column(Text(), nullable=False, default="")
    description: Mapped[str] = mapped_column(Text(), nullable=False, default="")
    alias_summary: Mapped[str] = mapped_column(Text(), nullable=False, default="")
    status: Mapped[str] = mapped_column(String(20), nullable=False, default="draft")
    content_digest: Mapped[str] = mapped_column(String(64), nullable=False)
    basis_digest: Mapped[str] = mapped_column(String(64), nullable=False)
    created_by: Mapped[str] = mapped_column(String(120), nullable=False, default="development-user")
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), nullable=False
    )


class CharacterAssetVersionDetail(Base):
    __tablename__ = "character_asset_version_details"
    __table_args__ = (
        ForeignKeyConstraint(
            ["organization_id", "project_id", "asset_version_id"],
            [
                "asset_versions.organization_id",
                "asset_versions.project_id",
                "asset_versions.id",
            ],
            name="fk_character_asset_version_details_version_scope",
            ondelete="RESTRICT",
        ),
    )

    organization_id: Mapped[UUID] = mapped_column(PostgreSQLUUID(as_uuid=True), nullable=False)
    project_id: Mapped[UUID] = mapped_column(PostgreSQLUUID(as_uuid=True), nullable=False)
    asset_version_id: Mapped[UUID] = mapped_column(
        PostgreSQLUUID(as_uuid=True),
        ForeignKey("asset_versions.id", ondelete="RESTRICT"),
        primary_key=True,
    )
    gender: Mapped[str] = mapped_column(String(60), nullable=False, default="")
    age_description: Mapped[str] = mapped_column(String(120), nullable=False, default="")
    personality: Mapped[str] = mapped_column(Text(), nullable=False, default="")
    appearance: Mapped[str] = mapped_column(Text(), nullable=False, default="")
    background: Mapped[str] = mapped_column(Text(), nullable=False, default="")
    role: Mapped[str] = mapped_column(String(120), nullable=False, default="")


class SceneAssetVersionDetail(Base):
    __tablename__ = "scene_asset_version_details"
    __table_args__ = (
        ForeignKeyConstraint(
            ["organization_id", "project_id", "asset_version_id"],
            [
                "asset_versions.organization_id",
                "asset_versions.project_id",
                "asset_versions.id",
            ],
            name="fk_scene_asset_version_details_version_scope",
            ondelete="RESTRICT",
        ),
    )

    organization_id: Mapped[UUID] = mapped_column(PostgreSQLUUID(as_uuid=True), nullable=False)
    project_id: Mapped[UUID] = mapped_column(PostgreSQLUUID(as_uuid=True), nullable=False)
    asset_version_id: Mapped[UUID] = mapped_column(
        PostgreSQLUUID(as_uuid=True),
        ForeignKey("asset_versions.id", ondelete="RESTRICT"),
        primary_key=True,
    )
    scene_type: Mapped[str] = mapped_column(String(80), nullable=False, default="")
    location: Mapped[str] = mapped_column(String(160), nullable=False, default="")
    time_atmosphere: Mapped[str] = mapped_column(String(160), nullable=False, default="")
    lighting_atmosphere: Mapped[str] = mapped_column(Text(), nullable=False, default="")
    style_description: Mapped[str] = mapped_column(Text(), nullable=False, default="")


class PropAssetVersionDetail(Base):
    __tablename__ = "prop_asset_version_details"
    __table_args__ = (
        ForeignKeyConstraint(
            ["organization_id", "project_id", "asset_version_id"],
            [
                "asset_versions.organization_id",
                "asset_versions.project_id",
                "asset_versions.id",
            ],
            name="fk_prop_asset_version_details_version_scope",
            ondelete="RESTRICT",
        ),
    )

    organization_id: Mapped[UUID] = mapped_column(PostgreSQLUUID(as_uuid=True), nullable=False)
    project_id: Mapped[UUID] = mapped_column(PostgreSQLUUID(as_uuid=True), nullable=False)
    asset_version_id: Mapped[UUID] = mapped_column(
        PostgreSQLUUID(as_uuid=True),
        ForeignKey("asset_versions.id", ondelete="RESTRICT"),
        primary_key=True,
    )
    prop_type: Mapped[str] = mapped_column(String(80), nullable=False, default="")
    appearance: Mapped[str] = mapped_column(Text(), nullable=False, default="")
    usage_status: Mapped[str] = mapped_column(String(80), nullable=False, default="")


class AssetAlias(Base):
    __tablename__ = "asset_aliases"
    __table_args__ = (
        CheckConstraint("length(normalized_alias) >= 1", name="ck_asset_aliases_normalized"),
        UniqueConstraint(
            "asset_id",
            "normalized_alias",
            "locale",
            name="uq_asset_aliases_asset_normalized_locale",
        ),
        UniqueConstraint("organization_id", "project_id", "id", name="uq_asset_aliases_scope_id"),
        ForeignKeyConstraint(
            ["organization_id", "project_id"],
            ["projects.organization_id", "projects.id"],
            name="fk_asset_aliases_project_scope",
            ondelete="RESTRICT",
        ),
        ForeignKeyConstraint(
            ["organization_id", "project_id", "asset_id"],
            ["assets.organization_id", "assets.project_id", "assets.id"],
            name="fk_asset_aliases_asset_scope",
            ondelete="RESTRICT",
        ),
        Index("ix_asset_aliases_asset", "asset_id", "locale"),
    )

    id: Mapped[UUID] = mapped_column(PostgreSQLUUID(as_uuid=True), primary_key=True, default=uuid4)
    organization_id: Mapped[UUID] = mapped_column(PostgreSQLUUID(as_uuid=True), nullable=False)
    project_id: Mapped[UUID] = mapped_column(
        PostgreSQLUUID(as_uuid=True),
        ForeignKey("projects.id", ondelete="RESTRICT"),
        nullable=False,
    )
    asset_id: Mapped[UUID] = mapped_column(
        PostgreSQLUUID(as_uuid=True),
        ForeignKey("assets.id", ondelete="RESTRICT"),
        nullable=False,
    )
    alias: Mapped[str] = mapped_column(String(240), nullable=False)
    normalized_alias: Mapped[str] = mapped_column(String(240), nullable=False)
    locale: Mapped[str] = mapped_column(String(20), nullable=False, default="zh-CN")
    source: Mapped[str] = mapped_column(String(30), nullable=False, default="USER")
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), nullable=False
    )


class AssetVariant(Base, TimestampMixin):
    __tablename__ = "asset_variants"
    __table_args__ = (
        CheckConstraint(
            "variant_type IN ('COSTUME', 'AGE', 'INJURY', 'WEATHER', 'STATE', "
            "'PRODUCT_CONFIGURATION')",
            name="ck_asset_variants_type",
        ),
        CheckConstraint(
            "status IN ('DRAFT', 'ACTIVE', 'ARCHIVED')",
            name="ck_asset_variants_status",
        ),
        CheckConstraint("revision >= 1", name="ck_asset_variants_revision"),
        UniqueConstraint("organization_id", "project_id", "id", name="uq_asset_variants_scope_id"),
        ForeignKeyConstraint(
            ["organization_id", "project_id"],
            ["projects.organization_id", "projects.id"],
            name="fk_asset_variants_project_scope",
            ondelete="RESTRICT",
        ),
        ForeignKeyConstraint(
            ["organization_id", "project_id", "asset_id"],
            ["assets.organization_id", "assets.project_id", "assets.id"],
            name="fk_asset_variants_asset_scope",
            ondelete="RESTRICT",
        ),
        ForeignKeyConstraint(
            ["id", "current_version_id"],
            ["asset_variant_versions.variant_id", "asset_variant_versions.id"],
            name="fk_asset_variants_current_version",
            ondelete="RESTRICT",
            use_alter=True,
            deferrable=True,
            initially="DEFERRED",
        ),
        Index("ix_asset_variants_asset", "asset_id", "variant_type"),
    )

    id: Mapped[UUID] = mapped_column(PostgreSQLUUID(as_uuid=True), primary_key=True, default=uuid4)
    organization_id: Mapped[UUID] = mapped_column(PostgreSQLUUID(as_uuid=True), nullable=False)
    project_id: Mapped[UUID] = mapped_column(
        PostgreSQLUUID(as_uuid=True),
        ForeignKey("projects.id", ondelete="RESTRICT"),
        nullable=False,
    )
    asset_id: Mapped[UUID] = mapped_column(
        PostgreSQLUUID(as_uuid=True),
        ForeignKey("assets.id", ondelete="RESTRICT"),
        nullable=False,
    )
    variant_type: Mapped[str] = mapped_column(String(30), nullable=False)
    name: Mapped[str] = mapped_column(String(160), nullable=False)
    status: Mapped[str] = mapped_column(String(20), nullable=False, default="DRAFT")
    current_version_id: Mapped[UUID | None] = mapped_column(PostgreSQLUUID(as_uuid=True))
    revision: Mapped[int] = mapped_column(Integer(), nullable=False, default=1)


class AssetVariantVersion(Base):
    __tablename__ = "asset_variant_versions"
    __table_args__ = (
        CheckConstraint("version_no >= 1", name="ck_asset_variant_versions_number"),
        CheckConstraint(
            "attributes_schema_version >= 1",
            name="ck_asset_variant_versions_schema",
        ),
        CheckConstraint(
            "pg_column_size(attributes) <= 16384",
            name="ck_asset_variant_versions_attributes_size",
        ),
        UniqueConstraint(
            "variant_id",
            "version_no",
            name="uq_asset_variant_versions_variant_number",
        ),
        UniqueConstraint("variant_id", "id", name="uq_asset_variant_versions_variant_id"),
        UniqueConstraint(
            "organization_id",
            "project_id",
            "id",
            name="uq_asset_variant_versions_scope_id",
        ),
        UniqueConstraint(
            "organization_id",
            "project_id",
            "asset_id",
            "id",
            name="uq_asset_variant_versions_scope_asset_id",
        ),
        ForeignKeyConstraint(
            ["organization_id", "project_id"],
            ["projects.organization_id", "projects.id"],
            name="fk_asset_variant_versions_project_scope",
            ondelete="RESTRICT",
        ),
        ForeignKeyConstraint(
            ["organization_id", "project_id", "variant_id"],
            [
                "asset_variants.organization_id",
                "asset_variants.project_id",
                "asset_variants.id",
            ],
            name="fk_asset_variant_versions_variant_scope",
            ondelete="RESTRICT",
        ),
        ForeignKeyConstraint(
            ["organization_id", "project_id", "asset_id"],
            ["assets.organization_id", "assets.project_id", "assets.id"],
            name="fk_asset_variant_versions_asset_scope",
            ondelete="RESTRICT",
        ),
        ForeignKeyConstraint(
            ["organization_id", "project_id", "asset_id", "source_asset_version_id"],
            [
                "asset_versions.organization_id",
                "asset_versions.project_id",
                "asset_versions.asset_id",
                "asset_versions.id",
            ],
            name="fk_asset_variant_versions_source_asset_version_scope",
            ondelete="RESTRICT",
        ),
    )

    id: Mapped[UUID] = mapped_column(PostgreSQLUUID(as_uuid=True), primary_key=True, default=uuid4)
    organization_id: Mapped[UUID] = mapped_column(PostgreSQLUUID(as_uuid=True), nullable=False)
    project_id: Mapped[UUID] = mapped_column(
        PostgreSQLUUID(as_uuid=True),
        ForeignKey("projects.id", ondelete="RESTRICT"),
        nullable=False,
    )
    variant_id: Mapped[UUID] = mapped_column(
        PostgreSQLUUID(as_uuid=True),
        ForeignKey("asset_variants.id", ondelete="RESTRICT"),
        nullable=False,
    )
    asset_id: Mapped[UUID] = mapped_column(
        PostgreSQLUUID(as_uuid=True),
        ForeignKey("assets.id", ondelete="RESTRICT"),
        nullable=False,
    )
    version_no: Mapped[int] = mapped_column(Integer(), nullable=False)
    display_name: Mapped[str] = mapped_column(String(160), nullable=False)
    description: Mapped[str] = mapped_column(Text(), nullable=False, default="")
    attributes: Mapped[dict[str, object]] = mapped_column(JSONB, nullable=False, default=dict)
    attributes_schema_version: Mapped[int] = mapped_column(Integer(), nullable=False, default=1)
    source_asset_version_id: Mapped[UUID] = mapped_column(
        PostgreSQLUUID(as_uuid=True),
        nullable=False,
    )
    content_digest: Mapped[str] = mapped_column(String(64), nullable=False)
    basis_digest: Mapped[str] = mapped_column(String(64), nullable=False)
    created_by: Mapped[str] = mapped_column(String(120), nullable=False, default="development-user")
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), nullable=False
    )


class AssetMediaBinding(Base):
    __tablename__ = "asset_media_bindings"
    __table_args__ = (
        CheckConstraint(
            "(asset_version_id IS NOT NULL)::integer + "
            "(asset_variant_version_id IS NOT NULL)::integer = 1",
            name="ck_asset_media_bindings_exactly_one_version",
        ),
        CheckConstraint("ordinal >= 0", name="ck_asset_media_bindings_ordinal"),
        ForeignKeyConstraint(
            ["organization_id", "project_id"],
            ["projects.organization_id", "projects.id"],
            name="fk_asset_media_bindings_project_scope",
            ondelete="RESTRICT",
        ),
        ForeignKeyConstraint(
            ["organization_id", "project_id", "asset_version_id"],
            [
                "asset_versions.organization_id",
                "asset_versions.project_id",
                "asset_versions.id",
            ],
            name="fk_asset_media_bindings_asset_version_scope",
            ondelete="RESTRICT",
        ),
        ForeignKeyConstraint(
            ["organization_id", "project_id", "asset_variant_version_id"],
            [
                "asset_variant_versions.organization_id",
                "asset_variant_versions.project_id",
                "asset_variant_versions.id",
            ],
            name="fk_asset_media_bindings_variant_version_scope",
            ondelete="RESTRICT",
        ),
        ForeignKeyConstraint(
            ["organization_id", "project_id", "media_id"],
            ["media_assets.organization_id", "media_assets.project_id", "media_assets.id"],
            name="fk_asset_media_bindings_media_scope",
            ondelete="RESTRICT",
        ),
        Index(
            "uq_asset_media_bindings_version_media_role",
            "asset_version_id",
            "media_id",
            "role",
            unique=True,
            postgresql_where=text("asset_version_id IS NOT NULL"),
        ),
        Index(
            "uq_asset_media_bindings_variant_media_role",
            "asset_variant_version_id",
            "media_id",
            "role",
            unique=True,
            postgresql_where=text("asset_variant_version_id IS NOT NULL"),
        ),
        Index("ix_asset_media_bindings_media", "media_id"),
    )

    id: Mapped[UUID] = mapped_column(PostgreSQLUUID(as_uuid=True), primary_key=True, default=uuid4)
    organization_id: Mapped[UUID] = mapped_column(PostgreSQLUUID(as_uuid=True), nullable=False)
    project_id: Mapped[UUID] = mapped_column(
        PostgreSQLUUID(as_uuid=True),
        ForeignKey("projects.id", ondelete="RESTRICT"),
        nullable=False,
    )
    asset_version_id: Mapped[UUID | None] = mapped_column(
        PostgreSQLUUID(as_uuid=True),
        ForeignKey("asset_versions.id", ondelete="RESTRICT"),
    )
    asset_variant_version_id: Mapped[UUID | None] = mapped_column(
        PostgreSQLUUID(as_uuid=True),
        ForeignKey("asset_variant_versions.id", ondelete="RESTRICT"),
    )
    media_id: Mapped[UUID] = mapped_column(
        PostgreSQLUUID(as_uuid=True),
        ForeignKey("media_assets.id", ondelete="RESTRICT"),
        nullable=False,
    )
    role: Mapped[str] = mapped_column(String(80), nullable=False, default="REFERENCE")
    ordinal: Mapped[int] = mapped_column(Integer(), nullable=False, default=0)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), nullable=False
    )


class CharacterState(Base, TimestampMixin):
    __tablename__ = "character_states"
    __table_args__ = (
        CheckConstraint(
            "status IN ('DRAFT', 'ACTIVE', 'ARCHIVED')",
            name="ck_character_states_status",
        ),
        CheckConstraint("revision >= 1", name="ck_character_states_revision"),
        UniqueConstraint(
            "character_asset_id",
            "name",
            name="uq_character_states_character_name",
        ),
        UniqueConstraint(
            "organization_id",
            "project_id",
            "id",
            name="uq_character_states_scope_id",
        ),
        ForeignKeyConstraint(
            ["organization_id", "project_id"],
            ["projects.organization_id", "projects.id"],
            name="fk_character_states_project_scope",
            ondelete="RESTRICT",
        ),
        ForeignKeyConstraint(
            ["organization_id", "project_id", "character_asset_id"],
            ["assets.organization_id", "assets.project_id", "assets.id"],
            name="fk_character_states_character_scope",
            ondelete="RESTRICT",
        ),
        ForeignKeyConstraint(
            ["id", "current_version_id"],
            ["character_state_versions.state_id", "character_state_versions.id"],
            name="fk_character_states_current_version",
            ondelete="RESTRICT",
            use_alter=True,
            deferrable=True,
            initially="DEFERRED",
        ),
    )

    id: Mapped[UUID] = mapped_column(PostgreSQLUUID(as_uuid=True), primary_key=True, default=uuid4)
    organization_id: Mapped[UUID] = mapped_column(PostgreSQLUUID(as_uuid=True), nullable=False)
    project_id: Mapped[UUID] = mapped_column(
        PostgreSQLUUID(as_uuid=True),
        ForeignKey("projects.id", ondelete="RESTRICT"),
        nullable=False,
    )
    character_asset_id: Mapped[UUID] = mapped_column(
        PostgreSQLUUID(as_uuid=True),
        ForeignKey("assets.id", ondelete="RESTRICT"),
        nullable=False,
    )
    name: Mapped[str] = mapped_column(String(160), nullable=False)
    status: Mapped[str] = mapped_column(String(20), nullable=False, default="DRAFT")
    current_version_id: Mapped[UUID | None] = mapped_column(PostgreSQLUUID(as_uuid=True))
    revision: Mapped[int] = mapped_column(Integer(), nullable=False, default=1)


class CharacterStateVersion(Base):
    __tablename__ = "character_state_versions"
    __table_args__ = (
        CheckConstraint("version_no >= 1", name="ck_character_state_versions_number"),
        UniqueConstraint("state_id", "version_no", name="uq_character_state_versions_number"),
        UniqueConstraint("state_id", "id", name="uq_character_state_versions_state_id"),
        UniqueConstraint(
            "organization_id",
            "project_id",
            "character_asset_id",
            "id",
            name="uq_character_state_versions_scope_character_id",
        ),
        ForeignKeyConstraint(
            ["organization_id", "project_id"],
            ["projects.organization_id", "projects.id"],
            name="fk_character_state_versions_project_scope",
            ondelete="RESTRICT",
        ),
        ForeignKeyConstraint(
            ["organization_id", "project_id", "state_id"],
            [
                "character_states.organization_id",
                "character_states.project_id",
                "character_states.id",
            ],
            name="fk_character_state_versions_state_scope",
            ondelete="RESTRICT",
        ),
        ForeignKeyConstraint(
            ["organization_id", "project_id", "character_asset_id"],
            ["assets.organization_id", "assets.project_id", "assets.id"],
            name="fk_character_state_versions_character_scope",
            ondelete="RESTRICT",
        ),
        ForeignKeyConstraint(
            ["organization_id", "project_id", "valid_from_episode_id"],
            ["episodes.organization_id", "episodes.project_id", "episodes.id"],
            name="fk_character_state_versions_from_episode_scope",
            ondelete="RESTRICT",
        ),
        ForeignKeyConstraint(
            ["organization_id", "project_id", "valid_to_episode_id"],
            ["episodes.organization_id", "episodes.project_id", "episodes.id"],
            name="fk_character_state_versions_to_episode_scope",
            ondelete="RESTRICT",
        ),
    )

    id: Mapped[UUID] = mapped_column(PostgreSQLUUID(as_uuid=True), primary_key=True, default=uuid4)
    organization_id: Mapped[UUID] = mapped_column(PostgreSQLUUID(as_uuid=True), nullable=False)
    project_id: Mapped[UUID] = mapped_column(
        PostgreSQLUUID(as_uuid=True),
        ForeignKey("projects.id", ondelete="RESTRICT"),
        nullable=False,
    )
    state_id: Mapped[UUID] = mapped_column(
        PostgreSQLUUID(as_uuid=True),
        ForeignKey("character_states.id", ondelete="RESTRICT"),
        nullable=False,
    )
    character_asset_id: Mapped[UUID] = mapped_column(
        PostgreSQLUUID(as_uuid=True),
        ForeignKey("assets.id", ondelete="RESTRICT"),
        nullable=False,
    )
    version_no: Mapped[int] = mapped_column(Integer(), nullable=False)
    age_description: Mapped[str] = mapped_column(String(120), nullable=False, default="")
    injury_state: Mapped[str] = mapped_column(Text(), nullable=False, default="")
    emotion_state: Mapped[str] = mapped_column(Text(), nullable=False, default="")
    knowledge_state: Mapped[str] = mapped_column(Text(), nullable=False, default="")
    physical_state: Mapped[str] = mapped_column(Text(), nullable=False, default="")
    valid_from_episode_id: Mapped[UUID | None] = mapped_column(PostgreSQLUUID(as_uuid=True))
    valid_to_episode_id: Mapped[UUID | None] = mapped_column(PostgreSQLUUID(as_uuid=True))
    reason: Mapped[str] = mapped_column(Text(), nullable=False, default="")
    content_digest: Mapped[str] = mapped_column(String(64), nullable=False)
    basis_digest: Mapped[str] = mapped_column(String(64), nullable=False)
    created_by: Mapped[str] = mapped_column(String(120), nullable=False, default="development-user")
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), nullable=False
    )


class CharacterOutfit(Base, TimestampMixin):
    __tablename__ = "character_outfits"
    __table_args__ = (
        CheckConstraint(
            "status IN ('DRAFT', 'ACTIVE', 'ARCHIVED')",
            name="ck_character_outfits_status",
        ),
        CheckConstraint("revision >= 1", name="ck_character_outfits_revision"),
        UniqueConstraint(
            "character_asset_id",
            "name",
            name="uq_character_outfits_character_name",
        ),
        UniqueConstraint(
            "organization_id",
            "project_id",
            "id",
            name="uq_character_outfits_scope_id",
        ),
        ForeignKeyConstraint(
            ["organization_id", "project_id"],
            ["projects.organization_id", "projects.id"],
            name="fk_character_outfits_project_scope",
            ondelete="RESTRICT",
        ),
        ForeignKeyConstraint(
            ["organization_id", "project_id", "character_asset_id"],
            ["assets.organization_id", "assets.project_id", "assets.id"],
            name="fk_character_outfits_character_scope",
            ondelete="RESTRICT",
        ),
        ForeignKeyConstraint(
            ["id", "current_version_id"],
            ["character_outfit_versions.outfit_id", "character_outfit_versions.id"],
            name="fk_character_outfits_current_version",
            ondelete="RESTRICT",
            use_alter=True,
            deferrable=True,
            initially="DEFERRED",
        ),
    )

    id: Mapped[UUID] = mapped_column(PostgreSQLUUID(as_uuid=True), primary_key=True, default=uuid4)
    organization_id: Mapped[UUID] = mapped_column(PostgreSQLUUID(as_uuid=True), nullable=False)
    project_id: Mapped[UUID] = mapped_column(
        PostgreSQLUUID(as_uuid=True),
        ForeignKey("projects.id", ondelete="RESTRICT"),
        nullable=False,
    )
    character_asset_id: Mapped[UUID] = mapped_column(
        PostgreSQLUUID(as_uuid=True),
        ForeignKey("assets.id", ondelete="RESTRICT"),
        nullable=False,
    )
    name: Mapped[str] = mapped_column(String(160), nullable=False)
    status: Mapped[str] = mapped_column(String(20), nullable=False, default="DRAFT")
    current_version_id: Mapped[UUID | None] = mapped_column(PostgreSQLUUID(as_uuid=True))
    revision: Mapped[int] = mapped_column(Integer(), nullable=False, default=1)


class CharacterOutfitVersion(Base):
    __tablename__ = "character_outfit_versions"
    __table_args__ = (
        CheckConstraint("version_no >= 1", name="ck_character_outfit_versions_number"),
        UniqueConstraint("outfit_id", "version_no", name="uq_character_outfit_versions_number"),
        UniqueConstraint("outfit_id", "id", name="uq_character_outfit_versions_outfit_id"),
        UniqueConstraint(
            "organization_id",
            "project_id",
            "character_asset_id",
            "id",
            name="uq_character_outfit_versions_scope_character_id",
        ),
        ForeignKeyConstraint(
            ["organization_id", "project_id"],
            ["projects.organization_id", "projects.id"],
            name="fk_character_outfit_versions_project_scope",
            ondelete="RESTRICT",
        ),
        ForeignKeyConstraint(
            ["organization_id", "project_id", "outfit_id"],
            [
                "character_outfits.organization_id",
                "character_outfits.project_id",
                "character_outfits.id",
            ],
            name="fk_character_outfit_versions_outfit_scope",
            ondelete="RESTRICT",
        ),
        ForeignKeyConstraint(
            ["organization_id", "project_id", "character_asset_id"],
            ["assets.organization_id", "assets.project_id", "assets.id"],
            name="fk_character_outfit_versions_character_scope",
            ondelete="RESTRICT",
        ),
        ForeignKeyConstraint(
            [
                "organization_id",
                "project_id",
                "character_asset_id",
                "asset_variant_version_id",
            ],
            [
                "asset_variant_versions.organization_id",
                "asset_variant_versions.project_id",
                "asset_variant_versions.asset_id",
                "asset_variant_versions.id",
            ],
            name="fk_character_outfit_versions_variant_scope",
            ondelete="RESTRICT",
        ),
    )

    id: Mapped[UUID] = mapped_column(PostgreSQLUUID(as_uuid=True), primary_key=True, default=uuid4)
    organization_id: Mapped[UUID] = mapped_column(PostgreSQLUUID(as_uuid=True), nullable=False)
    project_id: Mapped[UUID] = mapped_column(
        PostgreSQLUUID(as_uuid=True),
        ForeignKey("projects.id", ondelete="RESTRICT"),
        nullable=False,
    )
    outfit_id: Mapped[UUID] = mapped_column(
        PostgreSQLUUID(as_uuid=True),
        ForeignKey("character_outfits.id", ondelete="RESTRICT"),
        nullable=False,
    )
    character_asset_id: Mapped[UUID] = mapped_column(
        PostgreSQLUUID(as_uuid=True),
        ForeignKey("assets.id", ondelete="RESTRICT"),
        nullable=False,
    )
    version_no: Mapped[int] = mapped_column(Integer(), nullable=False)
    display_name: Mapped[str] = mapped_column(String(160), nullable=False)
    description: Mapped[str] = mapped_column(Text(), nullable=False, default="")
    asset_variant_version_id: Mapped[UUID | None] = mapped_column(PostgreSQLUUID(as_uuid=True))
    content_digest: Mapped[str] = mapped_column(String(64), nullable=False)
    basis_digest: Mapped[str] = mapped_column(String(64), nullable=False)
    created_by: Mapped[str] = mapped_column(String(120), nullable=False, default="development-user")
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), nullable=False
    )


class CharacterStateOutfitLink(Base):
    __tablename__ = "character_state_outfit_links"
    __table_args__ = (
        CheckConstraint("ordinal >= 0", name="ck_character_state_outfit_links_ordinal"),
        UniqueConstraint(
            "character_state_version_id",
            "character_outfit_version_id",
            "role",
            name="uq_character_state_outfit_links_edge",
        ),
        ForeignKeyConstraint(
            ["organization_id", "project_id"],
            ["projects.organization_id", "projects.id"],
            name="fk_character_state_outfit_links_project_scope",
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
            name="fk_character_state_outfit_links_state_scope",
            ondelete="RESTRICT",
        ),
        ForeignKeyConstraint(
            [
                "organization_id",
                "project_id",
                "character_asset_id",
                "character_outfit_version_id",
            ],
            [
                "character_outfit_versions.organization_id",
                "character_outfit_versions.project_id",
                "character_outfit_versions.character_asset_id",
                "character_outfit_versions.id",
            ],
            name="fk_character_state_outfit_links_outfit_scope",
            ondelete="RESTRICT",
        ),
    )

    id: Mapped[UUID] = mapped_column(PostgreSQLUUID(as_uuid=True), primary_key=True, default=uuid4)
    organization_id: Mapped[UUID] = mapped_column(PostgreSQLUUID(as_uuid=True), nullable=False)
    project_id: Mapped[UUID] = mapped_column(
        PostgreSQLUUID(as_uuid=True),
        ForeignKey("projects.id", ondelete="RESTRICT"),
        nullable=False,
    )
    character_asset_id: Mapped[UUID] = mapped_column(PostgreSQLUUID(as_uuid=True), nullable=False)
    character_state_version_id: Mapped[UUID] = mapped_column(
        PostgreSQLUUID(as_uuid=True),
        ForeignKey("character_state_versions.id", ondelete="RESTRICT"),
        nullable=False,
    )
    character_outfit_version_id: Mapped[UUID] = mapped_column(
        PostgreSQLUUID(as_uuid=True),
        ForeignKey("character_outfit_versions.id", ondelete="RESTRICT"),
        nullable=False,
    )
    role: Mapped[str] = mapped_column(String(80), nullable=False, default="PRIMARY")
    ordinal: Mapped[int] = mapped_column(Integer(), nullable=False, default=0)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), nullable=False
    )
