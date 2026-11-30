from datetime import datetime
from uuid import UUID, uuid4

from sqlalchemy import (
    BigInteger,
    Boolean,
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


class StyleCatalogStyle(Base):
    """Stable visual-style identity shared by immutable catalog versions."""

    __tablename__ = "style_catalog_styles"
    __table_args__ = (
        CheckConstraint(
            "production_type IN ('LIVE_ACTION', 'ANIME_2D', 'ANIME_3D', 'MOTION_COMIC')",
            name="ck_style_catalog_styles_production_type",
        ),
        CheckConstraint(
            "status IN ('ACTIVE', 'ARCHIVED')",
            name="ck_style_catalog_styles_status",
        ),
        CheckConstraint("display_order >= 0", name="ck_style_catalog_styles_order"),
        UniqueConstraint("style_key", name="uq_style_catalog_styles_key"),
        Index(
            "ix_style_catalog_styles_type_status",
            "production_type",
            "status",
            "display_order",
        ),
    )

    id: Mapped[UUID] = mapped_column(PostgreSQLUUID(as_uuid=True), primary_key=True, default=uuid4)
    style_key: Mapped[str] = mapped_column(String(80), nullable=False)
    production_type: Mapped[str] = mapped_column(String(30), nullable=False)
    current_version_id: Mapped[UUID | None] = mapped_column(
        PostgreSQLUUID(as_uuid=True),
        ForeignKey(
            "style_catalog_versions.id",
            name="fk_style_catalog_styles_current_version",
            ondelete="RESTRICT",
            use_alter=True,
        ),
    )
    status: Mapped[str] = mapped_column(String(20), nullable=False, default="ACTIVE")
    display_order: Mapped[int] = mapped_column(Integer(), nullable=False, default=0)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), nullable=False
    )


class StyleCatalogVersion(Base):
    """Immutable presentation and generation guidance for one visual style."""

    __tablename__ = "style_catalog_versions"
    __table_args__ = (
        CheckConstraint("version_no >= 1", name="ck_style_catalog_versions_version_no"),
        CheckConstraint(
            "sample_status IN ('DEVELOPMENT_SAMPLE', 'SAMPLE_PENDING')",
            name="ck_style_catalog_versions_sample_status",
        ),
        CheckConstraint(
            "commercial_clearance_status IN ('PENDING_REVIEW', 'CLEARED', 'RESTRICTED')",
            name="ck_style_catalog_versions_clearance",
        ),
        CheckConstraint(
            "content_digest ~ '^[0-9a-f]{64}$'",
            name="ck_style_catalog_versions_digest",
        ),
        UniqueConstraint(
            "style_id",
            "version_no",
            name="uq_style_catalog_versions_number",
        ),
        UniqueConstraint(
            "style_id",
            "id",
            name="uq_style_catalog_versions_identity",
        ),
        Index("ix_style_catalog_versions_style", "style_id", "version_no"),
    )

    id: Mapped[UUID] = mapped_column(PostgreSQLUUID(as_uuid=True), primary_key=True, default=uuid4)
    style_id: Mapped[UUID] = mapped_column(
        PostgreSQLUUID(as_uuid=True),
        ForeignKey("style_catalog_styles.id", ondelete="RESTRICT"),
        nullable=False,
    )
    version_no: Mapped[int] = mapped_column(Integer(), nullable=False, default=1)
    name: Mapped[str] = mapped_column(String(120), nullable=False)
    one_line_description: Mapped[str] = mapped_column(String(240), nullable=False)
    color_palette: Mapped[str] = mapped_column(String(240), nullable=False)
    lighting: Mapped[str] = mapped_column(String(240), nullable=False)
    materials: Mapped[str] = mapped_column(String(240), nullable=False)
    character_proportion: Mapped[str] = mapped_column(String(240), nullable=False)
    camera_language: Mapped[str] = mapped_column(String(240), nullable=False)
    render_features: Mapped[str] = mapped_column(String(320), nullable=False)
    recommendation_reason: Mapped[str] = mapped_column(String(240), nullable=False)
    ai_recommended: Mapped[bool] = mapped_column(Boolean(), nullable=False, default=False)
    beginner_friendly: Mapped[bool] = mapped_column(Boolean(), nullable=False, default=False)
    popular: Mapped[bool] = mapped_column(Boolean(), nullable=False, default=False)
    sample_status: Mapped[str] = mapped_column(
        String(30), nullable=False, default="DEVELOPMENT_SAMPLE"
    )
    sample_verification_note: Mapped[str] = mapped_column(Text(), nullable=False)
    commercial_clearance_status: Mapped[str] = mapped_column(
        String(30), nullable=False, default="PENDING_REVIEW"
    )
    content_digest: Mapped[str] = mapped_column(String(64), nullable=False)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), nullable=False
    )


class StyleCatalogMedia(Base):
    """Versioned web derivative with source and authorization audit metadata."""

    __tablename__ = "style_catalog_media"
    __table_args__ = (
        CheckConstraint(
            "media_role IN ('COVER', 'CHARACTER', 'SCENE', 'ATMOSPHERE')",
            name="ck_style_catalog_media_role",
        ),
        CheckConstraint("ordinal >= 0", name="ck_style_catalog_media_ordinal"),
        CheckConstraint("width > 0 AND height > 0", name="ck_style_catalog_media_dimensions"),
        CheckConstraint("size_bytes > 0", name="ck_style_catalog_media_size"),
        CheckConstraint(
            "sha256 ~ '^[0-9a-f]{64}$'",
            name="ck_style_catalog_media_sha256",
        ),
        CheckConstraint(
            "rights_status IN "
            "('USER_PROVIDED_PROTOTYPE_COMMERCIAL_CLEARANCE_PENDING', "
            "'CLEARED', 'RESTRICTED')",
            name="ck_style_catalog_media_rights",
        ),
        UniqueConstraint(
            "style_version_id",
            "media_role",
            "ordinal",
            name="uq_style_catalog_media_slot",
        ),
        Index("ix_style_catalog_media_version", "style_version_id", "media_role", "ordinal"),
    )

    id: Mapped[UUID] = mapped_column(PostgreSQLUUID(as_uuid=True), primary_key=True, default=uuid4)
    style_version_id: Mapped[UUID] = mapped_column(
        PostgreSQLUUID(as_uuid=True),
        ForeignKey("style_catalog_versions.id", ondelete="RESTRICT"),
        nullable=False,
    )
    media_role: Mapped[str] = mapped_column(String(20), nullable=False)
    ordinal: Mapped[int] = mapped_column(Integer(), nullable=False, default=0)
    content_url: Mapped[str] = mapped_column(String(500), nullable=False)
    preview_url: Mapped[str] = mapped_column(String(500), nullable=False)
    alt_text: Mapped[str] = mapped_column(String(240), nullable=False)
    width: Mapped[int] = mapped_column(Integer(), nullable=False)
    height: Mapped[int] = mapped_column(Integer(), nullable=False)
    size_bytes: Mapped[int] = mapped_column(BigInteger(), nullable=False)
    sha256: Mapped[str] = mapped_column(String(64), nullable=False)
    source_reference: Mapped[str] = mapped_column(String(500), nullable=False)
    source_sha256: Mapped[str] = mapped_column(String(64), nullable=False)
    rights_status: Mapped[str] = mapped_column(String(60), nullable=False)
    usage_note: Mapped[str] = mapped_column(String(500), nullable=False)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), nullable=False
    )


class StyleCatalogGenre(Base):
    __tablename__ = "style_catalog_genres"

    genre_key: Mapped[str] = mapped_column(String(40), primary_key=True)
    label: Mapped[str] = mapped_column(String(80), nullable=False)
    display_order: Mapped[int] = mapped_column(Integer(), nullable=False, default=0)


class StyleCatalogVersionGenre(Base):
    __tablename__ = "style_catalog_version_genres"
    __table_args__ = (
        ForeignKeyConstraint(
            ["style_version_id"],
            ["style_catalog_versions.id"],
            name="fk_style_catalog_version_genres_version",
            ondelete="RESTRICT",
        ),
        ForeignKeyConstraint(
            ["genre_key"],
            ["style_catalog_genres.genre_key"],
            name="fk_style_catalog_version_genres_genre",
            ondelete="RESTRICT",
        ),
    )

    style_version_id: Mapped[UUID] = mapped_column(PostgreSQLUUID(as_uuid=True), primary_key=True)
    genre_key: Mapped[str] = mapped_column(String(40), primary_key=True)


class StyleCatalogVersionTag(Base):
    __tablename__ = "style_catalog_version_tags"
    __table_args__ = (
        CheckConstraint(
            "dimension IN "
            "('COLOR', 'LIGHTING', 'MATERIAL', 'PROPORTION', 'CAMERA', 'RENDER', 'TONE')",
            name="ck_style_catalog_version_tags_dimension",
        ),
        CheckConstraint("ordinal >= 0", name="ck_style_catalog_version_tags_ordinal"),
        Index("ix_style_catalog_version_tags_version", "style_version_id", "ordinal"),
    )

    style_version_id: Mapped[UUID] = mapped_column(
        PostgreSQLUUID(as_uuid=True),
        ForeignKey("style_catalog_versions.id", ondelete="RESTRICT"),
        primary_key=True,
    )
    dimension: Mapped[str] = mapped_column(String(30), primary_key=True)
    tag_key: Mapped[str] = mapped_column(String(80), primary_key=True)
    label: Mapped[str] = mapped_column(String(120), nullable=False)
    ordinal: Mapped[int] = mapped_column(Integer(), nullable=False, default=0)


class ProjectStyleSelection(Base):
    """Transactional project-to-style-version relation; one current selection per project."""

    __tablename__ = "project_style_selections"
    __table_args__ = (
        CheckConstraint(
            "production_type IN ('LIVE_ACTION', 'ANIME_2D', 'ANIME_3D', 'MOTION_COMIC')",
            name="ck_project_style_selections_type",
        ),
        UniqueConstraint(
            "organization_id",
            "project_id",
            name="uq_project_style_selections_project",
        ),
        UniqueConstraint(
            "organization_id",
            "project_id",
            "id",
            name="uq_project_style_selections_scope_id",
        ),
        ForeignKeyConstraint(
            ["organization_id", "project_id"],
            ["projects.organization_id", "projects.id"],
            name="fk_project_style_selections_project",
            ondelete="CASCADE",
        ),
        ForeignKeyConstraint(
            ["style_id", "style_version_id"],
            ["style_catalog_versions.style_id", "style_catalog_versions.id"],
            name="fk_project_style_selections_style_version",
            ondelete="RESTRICT",
        ),
        ForeignKeyConstraint(
            ["style_version_id", "genre_key"],
            [
                "style_catalog_version_genres.style_version_id",
                "style_catalog_version_genres.genre_key",
            ],
            name="fk_project_style_selections_version_genre",
            ondelete="RESTRICT",
        ),
        ForeignKeyConstraint(
            ["genre_key"],
            ["style_catalog_genres.genre_key"],
            name="fk_project_style_selections_genre",
            ondelete="RESTRICT",
        ),
        Index("ix_project_style_selections_style", "style_id", "style_version_id"),
    )

    id: Mapped[UUID] = mapped_column(PostgreSQLUUID(as_uuid=True), primary_key=True, default=uuid4)
    organization_id: Mapped[UUID] = mapped_column(PostgreSQLUUID(as_uuid=True), nullable=False)
    project_id: Mapped[UUID] = mapped_column(PostgreSQLUUID(as_uuid=True), nullable=False)
    style_id: Mapped[UUID] = mapped_column(PostgreSQLUUID(as_uuid=True), nullable=False)
    style_version_id: Mapped[UUID] = mapped_column(PostgreSQLUUID(as_uuid=True), nullable=False)
    production_type: Mapped[str] = mapped_column(String(30), nullable=False)
    genre_key: Mapped[str] = mapped_column(String(40), nullable=False)
    selected_by: Mapped[str] = mapped_column(String(120), nullable=False)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), nullable=False
    )
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        server_default=func.now(),
        onupdate=func.now(),
        nullable=False,
    )
