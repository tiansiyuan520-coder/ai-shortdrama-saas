from datetime import datetime
from uuid import UUID, uuid4

from sqlalchemy import (
    BigInteger,
    CheckConstraint,
    DateTime,
    Float,
    ForeignKey,
    Index,
    Integer,
    String,
    Text,
    UniqueConstraint,
    func,
)
from sqlalchemy.dialects.postgresql import JSONB
from sqlalchemy.dialects.postgresql import UUID as PostgreSQLUUID
from sqlalchemy.orm import DeclarativeBase, Mapped, mapped_column

DEFAULT_ORGANIZATION_ID = UUID("00000000-0000-0000-0000-000000000001")


class Base(DeclarativeBase):
    pass


class ServiceMetadata(Base):
    """Technical metadata only; never a substitute for business domain tables."""

    __tablename__ = "service_metadata"

    key: Mapped[str] = mapped_column(String(100), primary_key=True)
    value: Mapped[str] = mapped_column(Text())
    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())


class TimestampMixin:
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), nullable=False
    )
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        server_default=func.now(),
        onupdate=func.now(),
        nullable=False,
    )


class Project(Base, TimestampMixin):
    __tablename__ = "projects"
    __table_args__ = (
        CheckConstraint(
            "status IN ('planning', 'in_production', 'completed', 'archived')",
            name="ck_projects_status",
        ),
        Index("ix_projects_org_status", "organization_id", "status"),
    )

    id: Mapped[UUID] = mapped_column(PostgreSQLUUID(as_uuid=True), primary_key=True, default=uuid4)
    organization_id: Mapped[UUID] = mapped_column(
        PostgreSQLUUID(as_uuid=True), nullable=False, default=DEFAULT_ORGANIZATION_ID
    )
    name: Mapped[str] = mapped_column(String(160), nullable=False)
    description: Mapped[str] = mapped_column(Text(), nullable=False, default="")
    cover_media_id: Mapped[UUID | None] = mapped_column(
        PostgreSQLUUID(as_uuid=True),
        ForeignKey(
            "media_assets.id",
            name="fk_projects_cover_media",
            ondelete="SET NULL",
            use_alter=True,
        ),
    )
    project_type: Mapped[str] = mapped_column(String(40), nullable=False, default="drama")
    genre: Mapped[str] = mapped_column(String(120), nullable=False, default="")
    style: Mapped[str] = mapped_column(String(160), nullable=False, default="")
    target_audience: Mapped[str] = mapped_column(String(120), nullable=False, default="")
    planned_episode_count: Mapped[int] = mapped_column(Integer(), nullable=False, default=12)
    episode_duration_seconds: Mapped[int] = mapped_column(Integer(), nullable=False, default=90)
    status: Mapped[str] = mapped_column(String(30), nullable=False, default="planning")
    deleted_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))


class Script(Base, TimestampMixin):
    __tablename__ = "scripts"
    __table_args__ = (
        CheckConstraint(
            "status IN ('draft', 'writing', 'review', 'final', 'archived')",
            name="ck_scripts_status",
        ),
        Index("ix_scripts_project", "organization_id", "project_id"),
    )

    id: Mapped[UUID] = mapped_column(PostgreSQLUUID(as_uuid=True), primary_key=True, default=uuid4)
    organization_id: Mapped[UUID] = mapped_column(
        PostgreSQLUUID(as_uuid=True), nullable=False, default=DEFAULT_ORGANIZATION_ID
    )
    project_id: Mapped[UUID] = mapped_column(
        PostgreSQLUUID(as_uuid=True),
        ForeignKey("projects.id", ondelete="CASCADE"),
        nullable=False,
    )
    title: Mapped[str] = mapped_column(String(160), nullable=False)
    description: Mapped[str] = mapped_column(Text(), nullable=False, default="")
    content: Mapped[str] = mapped_column(Text(), nullable=False, default="")
    status: Mapped[str] = mapped_column(String(30), nullable=False, default="draft")
    current_revision: Mapped[int] = mapped_column(Integer(), nullable=False, default=1)
    deleted_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))


class ScriptRevision(Base):
    __tablename__ = "script_revisions"
    __table_args__ = (
        UniqueConstraint("script_id", "version_no", name="uq_script_revisions_version"),
        Index("ix_script_revisions_script", "script_id", "version_no"),
    )

    id: Mapped[UUID] = mapped_column(PostgreSQLUUID(as_uuid=True), primary_key=True, default=uuid4)
    organization_id: Mapped[UUID] = mapped_column(
        PostgreSQLUUID(as_uuid=True), nullable=False, default=DEFAULT_ORGANIZATION_ID
    )
    project_id: Mapped[UUID] = mapped_column(
        PostgreSQLUUID(as_uuid=True),
        ForeignKey("projects.id", ondelete="CASCADE"),
        nullable=False,
    )
    script_id: Mapped[UUID] = mapped_column(
        PostgreSQLUUID(as_uuid=True),
        ForeignKey("scripts.id", ondelete="CASCADE"),
        nullable=False,
    )
    version_no: Mapped[int] = mapped_column(Integer(), nullable=False)
    content: Mapped[str] = mapped_column(Text(), nullable=False)
    note: Mapped[str] = mapped_column(String(240), nullable=False, default="")
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), nullable=False
    )


class Episode(Base, TimestampMixin):
    __tablename__ = "episodes"
    __table_args__ = (
        CheckConstraint(
            "status IN ('draft', 'ready', 'review', 'final', 'archived')",
            name="ck_episodes_status",
        ),
        Index("ix_episodes_project_order", "organization_id", "project_id", "order_index"),
        Index("ix_episodes_script_order", "script_id", "order_index"),
    )

    id: Mapped[UUID] = mapped_column(PostgreSQLUUID(as_uuid=True), primary_key=True, default=uuid4)
    organization_id: Mapped[UUID] = mapped_column(
        PostgreSQLUUID(as_uuid=True), nullable=False, default=DEFAULT_ORGANIZATION_ID
    )
    project_id: Mapped[UUID] = mapped_column(
        PostgreSQLUUID(as_uuid=True),
        ForeignKey("projects.id", ondelete="CASCADE"),
        nullable=False,
    )
    script_id: Mapped[UUID] = mapped_column(
        PostgreSQLUUID(as_uuid=True),
        ForeignKey("scripts.id", ondelete="RESTRICT"),
        nullable=False,
    )
    episode_no: Mapped[int] = mapped_column(Integer(), nullable=False)
    order_index: Mapped[int] = mapped_column(Integer(), nullable=False)
    title: Mapped[str] = mapped_column(String(180), nullable=False)
    summary: Mapped[str] = mapped_column(Text(), nullable=False, default="")
    content: Mapped[str] = mapped_column(Text(), nullable=False, default="")
    duration_seconds: Mapped[int | None] = mapped_column(Integer())
    status: Mapped[str] = mapped_column(String(30), nullable=False, default="draft")
    deleted_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))


class MediaAsset(Base, TimestampMixin):
    __tablename__ = "media_assets"
    __table_args__ = (
        CheckConstraint(
            "media_kind IN ('image', 'video', 'audio', 'document', 'other')",
            name="ck_media_assets_kind",
        ),
        CheckConstraint(
            "status IN ('active', 'deleted')",
            name="ck_media_assets_status",
        ),
        Index("ix_media_assets_project_kind", "organization_id", "project_id", "media_kind"),
    )

    id: Mapped[UUID] = mapped_column(PostgreSQLUUID(as_uuid=True), primary_key=True, default=uuid4)
    organization_id: Mapped[UUID] = mapped_column(
        PostgreSQLUUID(as_uuid=True), nullable=False, default=DEFAULT_ORGANIZATION_ID
    )
    project_id: Mapped[UUID] = mapped_column(
        PostgreSQLUUID(as_uuid=True),
        ForeignKey("projects.id", ondelete="CASCADE"),
        nullable=False,
    )
    storage_key: Mapped[str] = mapped_column(String(500), nullable=False, unique=True)
    original_filename: Mapped[str] = mapped_column(String(255), nullable=False)
    display_name: Mapped[str] = mapped_column(String(240), nullable=False)
    media_kind: Mapped[str] = mapped_column(String(20), nullable=False)
    mime_type: Mapped[str] = mapped_column(String(160), nullable=False)
    size_bytes: Mapped[int] = mapped_column(BigInteger(), nullable=False)
    sha256: Mapped[str] = mapped_column(String(64), nullable=False)
    description: Mapped[str] = mapped_column(Text(), nullable=False, default="")
    status: Mapped[str] = mapped_column(String(20), nullable=False, default="active")
    deleted_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))


class Asset(Base, TimestampMixin):
    __tablename__ = "assets"
    __table_args__ = (
        CheckConstraint(
            "asset_type IN ('character', 'scene', 'prop')",
            name="ck_assets_type",
        ),
        CheckConstraint(
            "status IN ('draft', 'active', 'archived')",
            name="ck_assets_status",
        ),
        Index("ix_assets_project_type", "organization_id", "project_id", "asset_type"),
    )

    id: Mapped[UUID] = mapped_column(PostgreSQLUUID(as_uuid=True), primary_key=True, default=uuid4)
    organization_id: Mapped[UUID] = mapped_column(
        PostgreSQLUUID(as_uuid=True), nullable=False, default=DEFAULT_ORGANIZATION_ID
    )
    project_id: Mapped[UUID] = mapped_column(
        PostgreSQLUUID(as_uuid=True),
        ForeignKey("projects.id", ondelete="CASCADE"),
        nullable=False,
    )
    asset_type: Mapped[str] = mapped_column(String(20), nullable=False)
    name: Mapped[str] = mapped_column(String(160), nullable=False)
    aliases: Mapped[str] = mapped_column(Text(), nullable=False, default="")
    summary: Mapped[str] = mapped_column(Text(), nullable=False, default="")
    description: Mapped[str] = mapped_column(Text(), nullable=False, default="")
    status: Mapped[str] = mapped_column(String(20), nullable=False, default="draft")
    deleted_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))


class CharacterDetail(Base):
    __tablename__ = "asset_character_details"

    asset_id: Mapped[UUID] = mapped_column(
        PostgreSQLUUID(as_uuid=True),
        ForeignKey("assets.id", ondelete="CASCADE"),
        primary_key=True,
    )
    gender: Mapped[str] = mapped_column(String(60), nullable=False, default="")
    age_description: Mapped[str] = mapped_column(String(120), nullable=False, default="")
    personality: Mapped[str] = mapped_column(Text(), nullable=False, default="")
    appearance: Mapped[str] = mapped_column(Text(), nullable=False, default="")
    background: Mapped[str] = mapped_column(Text(), nullable=False, default="")
    role: Mapped[str] = mapped_column(String(120), nullable=False, default="")


class SceneDetail(Base):
    __tablename__ = "asset_scene_details"

    asset_id: Mapped[UUID] = mapped_column(
        PostgreSQLUUID(as_uuid=True),
        ForeignKey("assets.id", ondelete="CASCADE"),
        primary_key=True,
    )
    scene_type: Mapped[str] = mapped_column(String(80), nullable=False, default="")
    location: Mapped[str] = mapped_column(String(160), nullable=False, default="")
    time_atmosphere: Mapped[str] = mapped_column(String(160), nullable=False, default="")
    lighting_atmosphere: Mapped[str] = mapped_column(Text(), nullable=False, default="")
    style_description: Mapped[str] = mapped_column(Text(), nullable=False, default="")


class PropDetail(Base):
    __tablename__ = "asset_prop_details"

    asset_id: Mapped[UUID] = mapped_column(
        PostgreSQLUUID(as_uuid=True),
        ForeignKey("assets.id", ondelete="CASCADE"),
        primary_key=True,
    )
    prop_type: Mapped[str] = mapped_column(String(80), nullable=False, default="")
    appearance: Mapped[str] = mapped_column(Text(), nullable=False, default="")
    usage_status: Mapped[str] = mapped_column(String(80), nullable=False, default="")


class EpisodeAssetLink(Base):
    __tablename__ = "episode_asset_links"
    __table_args__ = (
        UniqueConstraint("episode_id", "asset_id", name="uq_episode_asset_link"),
        Index("ix_episode_asset_links_asset", "asset_id"),
    )

    id: Mapped[UUID] = mapped_column(PostgreSQLUUID(as_uuid=True), primary_key=True, default=uuid4)
    organization_id: Mapped[UUID] = mapped_column(
        PostgreSQLUUID(as_uuid=True), nullable=False, default=DEFAULT_ORGANIZATION_ID
    )
    project_id: Mapped[UUID] = mapped_column(
        PostgreSQLUUID(as_uuid=True),
        ForeignKey("projects.id", ondelete="CASCADE"),
        nullable=False,
    )
    episode_id: Mapped[UUID] = mapped_column(
        PostgreSQLUUID(as_uuid=True),
        ForeignKey("episodes.id", ondelete="CASCADE"),
        nullable=False,
    )
    asset_id: Mapped[UUID] = mapped_column(
        PostgreSQLUUID(as_uuid=True),
        ForeignKey("assets.id", ondelete="CASCADE"),
        nullable=False,
    )
    role: Mapped[str] = mapped_column(String(80), nullable=False, default="")
    note: Mapped[str] = mapped_column(Text(), nullable=False, default="")
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), nullable=False
    )


class AssetMediaLink(Base):
    __tablename__ = "asset_media_links"
    __table_args__ = (
        UniqueConstraint("asset_id", "media_id", "role", name="uq_asset_media_link"),
        Index("ix_asset_media_links_media", "media_id"),
    )

    id: Mapped[UUID] = mapped_column(PostgreSQLUUID(as_uuid=True), primary_key=True, default=uuid4)
    organization_id: Mapped[UUID] = mapped_column(
        PostgreSQLUUID(as_uuid=True), nullable=False, default=DEFAULT_ORGANIZATION_ID
    )
    project_id: Mapped[UUID] = mapped_column(
        PostgreSQLUUID(as_uuid=True),
        ForeignKey("projects.id", ondelete="CASCADE"),
        nullable=False,
    )
    asset_id: Mapped[UUID] = mapped_column(
        PostgreSQLUUID(as_uuid=True),
        ForeignKey("assets.id", ondelete="CASCADE"),
        nullable=False,
    )
    media_id: Mapped[UUID] = mapped_column(
        PostgreSQLUUID(as_uuid=True),
        ForeignKey("media_assets.id", ondelete="CASCADE"),
        nullable=False,
    )
    role: Mapped[str] = mapped_column(String(80), nullable=False, default="reference")
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), nullable=False
    )


class EpisodeMediaLink(Base):
    __tablename__ = "episode_media_links"
    __table_args__ = (
        UniqueConstraint("episode_id", "media_id", "role", name="uq_episode_media_link"),
        Index("ix_episode_media_links_media", "media_id"),
    )

    id: Mapped[UUID] = mapped_column(PostgreSQLUUID(as_uuid=True), primary_key=True, default=uuid4)
    organization_id: Mapped[UUID] = mapped_column(
        PostgreSQLUUID(as_uuid=True), nullable=False, default=DEFAULT_ORGANIZATION_ID
    )
    project_id: Mapped[UUID] = mapped_column(
        PostgreSQLUUID(as_uuid=True),
        ForeignKey("projects.id", ondelete="CASCADE"),
        nullable=False,
    )
    episode_id: Mapped[UUID] = mapped_column(
        PostgreSQLUUID(as_uuid=True),
        ForeignKey("episodes.id", ondelete="CASCADE"),
        nullable=False,
    )
    media_id: Mapped[UUID] = mapped_column(
        PostgreSQLUUID(as_uuid=True),
        ForeignKey("media_assets.id", ondelete="CASCADE"),
        nullable=False,
    )
    role: Mapped[str] = mapped_column(String(80), nullable=False, default="reference")
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), nullable=False
    )


class Workflow(Base, TimestampMixin):
    __tablename__ = "workflows"
    __table_args__ = (
        CheckConstraint("revision >= 1", name="ck_workflows_revision_positive"),
        CheckConstraint("schema_version >= 1", name="ck_workflows_schema_version_positive"),
        CheckConstraint("current_version_no >= 0", name="ck_workflows_version_nonnegative"),
        Index("ix_workflows_project_updated", "organization_id", "project_id", "updated_at"),
    )

    id: Mapped[UUID] = mapped_column(PostgreSQLUUID(as_uuid=True), primary_key=True, default=uuid4)
    organization_id: Mapped[UUID] = mapped_column(
        PostgreSQLUUID(as_uuid=True), nullable=False, default=DEFAULT_ORGANIZATION_ID
    )
    project_id: Mapped[UUID] = mapped_column(
        PostgreSQLUUID(as_uuid=True),
        ForeignKey("projects.id", ondelete="CASCADE"),
        nullable=False,
    )
    name: Mapped[str] = mapped_column(String(160), nullable=False)
    description: Mapped[str] = mapped_column(Text(), nullable=False, default="")
    schema_version: Mapped[int] = mapped_column(Integer(), nullable=False, default=1)
    viewport: Mapped[dict[str, object]] = mapped_column(JSONB, nullable=False, default=dict)
    revision: Mapped[int] = mapped_column(Integer(), nullable=False, default=1)
    last_save_client_sequence: Mapped[int] = mapped_column(Integer(), nullable=False, default=0)
    last_save_idempotency_key: Mapped[str | None] = mapped_column(String(80))
    last_save_request_digest: Mapped[str | None] = mapped_column(String(64))
    current_version_no: Mapped[int] = mapped_column(Integer(), nullable=False, default=0)
    deleted_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))


class WorkflowNode(Base, TimestampMixin):
    __tablename__ = "workflow_nodes"
    __table_args__ = (
        CheckConstraint("node_type_version >= 1", name="ck_workflow_nodes_type_version_positive"),
        CheckConstraint("node_revision >= 1", name="ck_workflow_nodes_revision_positive"),
        CheckConstraint("width > 0 AND height > 0", name="ck_workflow_nodes_positive_size"),
        CheckConstraint(
            "ref_type IS NULL OR ref_type IN "
            "('project', 'script', 'episode', 'character', 'scene', 'prop', 'media')",
            name="ck_workflow_nodes_ref_kind",
        ),
        Index("ix_workflow_nodes_workflow", "workflow_id", "deleted_at"),
        Index("ix_workflow_nodes_ref", "ref_type", "ref_id"),
    )

    id: Mapped[UUID] = mapped_column(PostgreSQLUUID(as_uuid=True), primary_key=True, default=uuid4)
    organization_id: Mapped[UUID] = mapped_column(
        PostgreSQLUUID(as_uuid=True), nullable=False, default=DEFAULT_ORGANIZATION_ID
    )
    project_id: Mapped[UUID] = mapped_column(
        PostgreSQLUUID(as_uuid=True),
        ForeignKey("projects.id", ondelete="CASCADE"),
        nullable=False,
    )
    workflow_id: Mapped[UUID] = mapped_column(
        PostgreSQLUUID(as_uuid=True),
        ForeignKey("workflows.id", ondelete="CASCADE"),
        nullable=False,
    )
    node_type_id: Mapped[str] = mapped_column(String(120), nullable=False)
    node_type_version: Mapped[int] = mapped_column(Integer(), nullable=False)
    name: Mapped[str] = mapped_column(String(160), nullable=False)
    position_x: Mapped[float] = mapped_column(Float(), nullable=False, default=0)
    position_y: Mapped[float] = mapped_column(Float(), nullable=False, default=0)
    width: Mapped[float] = mapped_column(Float(), nullable=False, default=260)
    height: Mapped[float] = mapped_column(Float(), nullable=False, default=120)
    z_index: Mapped[int] = mapped_column(Integer(), nullable=False, default=0)
    parent_node_id: Mapped[UUID | None] = mapped_column(
        PostgreSQLUUID(as_uuid=True),
        ForeignKey("workflow_nodes.id", ondelete="SET NULL", use_alter=True),
    )
    ref_type: Mapped[str | None] = mapped_column(String(20))
    ref_id: Mapped[UUID | None] = mapped_column(PostgreSQLUUID(as_uuid=True))
    node_revision: Mapped[int] = mapped_column(Integer(), nullable=False, default=1)
    deleted_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))


class WorkflowNodeConfig(Base, TimestampMixin):
    __tablename__ = "workflow_node_configs"
    __table_args__ = (
        CheckConstraint("schema_version >= 1", name="ck_workflow_node_configs_schema_version"),
        CheckConstraint("config_revision >= 1", name="ck_workflow_node_configs_revision"),
        CheckConstraint(
            "pg_column_size(parameters) + pg_column_size(input_config) + "
            "pg_column_size(output_config) <= 65536 + length(text_content)",
            name="ck_workflow_node_configs_size",
        ),
        Index("ix_workflow_node_configs_workflow", "workflow_id"),
    )

    node_id: Mapped[UUID] = mapped_column(
        PostgreSQLUUID(as_uuid=True),
        ForeignKey("workflow_nodes.id", ondelete="CASCADE"),
        primary_key=True,
    )
    organization_id: Mapped[UUID] = mapped_column(
        PostgreSQLUUID(as_uuid=True), nullable=False, default=DEFAULT_ORGANIZATION_ID
    )
    project_id: Mapped[UUID] = mapped_column(
        PostgreSQLUUID(as_uuid=True),
        ForeignKey("projects.id", ondelete="CASCADE"),
        nullable=False,
    )
    workflow_id: Mapped[UUID] = mapped_column(
        PostgreSQLUUID(as_uuid=True),
        ForeignKey("workflows.id", ondelete="CASCADE"),
        nullable=False,
    )
    parameters: Mapped[dict[str, object]] = mapped_column(JSONB, nullable=False, default=dict)
    input_config: Mapped[dict[str, object]] = mapped_column(JSONB, nullable=False, default=dict)
    output_config: Mapped[dict[str, object]] = mapped_column(JSONB, nullable=False, default=dict)
    text_content: Mapped[str] = mapped_column(Text(), nullable=False, default="")
    schema_version: Mapped[int] = mapped_column(Integer(), nullable=False, default=1)
    config_revision: Mapped[int] = mapped_column(Integer(), nullable=False, default=1)
    deleted_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))


class WorkflowEdge(Base):
    __tablename__ = "workflow_edges"
    __table_args__ = (
        CheckConstraint(
            "edge_type IN ('flow', 'dependency', 'reference')", name="ck_workflow_edges_type"
        ),
        Index("ix_workflow_edges_workflow", "workflow_id", "deleted_at"),
        Index(
            "ix_workflow_edges_active_ports",
            "workflow_id",
            "source_node_id",
            "source_port_id",
            "target_node_id",
            "target_port_id",
        ),
    )

    id: Mapped[UUID] = mapped_column(PostgreSQLUUID(as_uuid=True), primary_key=True, default=uuid4)
    organization_id: Mapped[UUID] = mapped_column(
        PostgreSQLUUID(as_uuid=True), nullable=False, default=DEFAULT_ORGANIZATION_ID
    )
    project_id: Mapped[UUID] = mapped_column(
        PostgreSQLUUID(as_uuid=True),
        ForeignKey("projects.id", ondelete="CASCADE"),
        nullable=False,
    )
    workflow_id: Mapped[UUID] = mapped_column(
        PostgreSQLUUID(as_uuid=True),
        ForeignKey("workflows.id", ondelete="CASCADE"),
        nullable=False,
    )
    source_node_id: Mapped[UUID] = mapped_column(
        PostgreSQLUUID(as_uuid=True),
        ForeignKey("workflow_nodes.id", ondelete="CASCADE"),
        nullable=False,
    )
    source_port_id: Mapped[str] = mapped_column(String(120), nullable=False)
    target_node_id: Mapped[UUID] = mapped_column(
        PostgreSQLUUID(as_uuid=True),
        ForeignKey("workflow_nodes.id", ondelete="CASCADE"),
        nullable=False,
    )
    target_port_id: Mapped[str] = mapped_column(String(120), nullable=False)
    edge_type: Mapped[str] = mapped_column(String(40), nullable=False, default="dependency")
    data_type: Mapped[str] = mapped_column(String(20), nullable=False)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), nullable=False
    )
    deleted_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))


class WorkflowVersion(Base):
    __tablename__ = "workflow_versions"
    __table_args__ = (
        UniqueConstraint("workflow_id", "version_no", name="uq_workflow_versions_number"),
        Index("ix_workflow_versions_workflow", "workflow_id", "version_no"),
    )

    id: Mapped[UUID] = mapped_column(PostgreSQLUUID(as_uuid=True), primary_key=True, default=uuid4)
    organization_id: Mapped[UUID] = mapped_column(
        PostgreSQLUUID(as_uuid=True), nullable=False, default=DEFAULT_ORGANIZATION_ID
    )
    project_id: Mapped[UUID] = mapped_column(
        PostgreSQLUUID(as_uuid=True),
        ForeignKey("projects.id", ondelete="CASCADE"),
        nullable=False,
    )
    workflow_id: Mapped[UUID] = mapped_column(
        PostgreSQLUUID(as_uuid=True),
        ForeignKey("workflows.id", ondelete="CASCADE"),
        nullable=False,
    )
    version_no: Mapped[int] = mapped_column(Integer(), nullable=False)
    summary: Mapped[str] = mapped_column(String(240), nullable=False)
    base_revision: Mapped[int] = mapped_column(Integer(), nullable=False)
    restored_from_version: Mapped[int | None] = mapped_column(Integer())
    operator_ref: Mapped[str | None] = mapped_column(String(80))
    restore_reason: Mapped[str | None] = mapped_column(String(240))
    snapshot: Mapped[dict[str, object]] = mapped_column(JSONB, nullable=False)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), nullable=False
    )
