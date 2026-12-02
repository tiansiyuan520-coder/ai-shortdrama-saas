from datetime import datetime
from uuid import UUID, uuid4

from sqlalchemy import (
    BigInteger,
    Boolean,
    CheckConstraint,
    DateTime,
    Float,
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
        UniqueConstraint("organization_id", "id", name="uq_projects_organization_id_id"),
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
    recycle_purged_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))


class Script(Base, TimestampMixin):
    __tablename__ = "scripts"
    __table_args__ = (
        CheckConstraint(
            "status IN ('draft', 'writing', 'review', 'final', 'archived')",
            name="ck_scripts_status",
        ),
        UniqueConstraint("organization_id", "project_id", "id", name="uq_scripts_scope_id"),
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
        UniqueConstraint("organization_id", "project_id", "id", name="uq_episodes_scope_id"),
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
        UniqueConstraint(
            "organization_id",
            "project_id",
            "id",
            name="uq_media_assets_scope_id",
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
        UniqueConstraint("organization_id", "project_id", "id", name="uq_assets_scope_id"),
        ForeignKeyConstraint(
            ["id", "current_version_id"],
            ["asset_versions.asset_id", "asset_versions.id"],
            name="fk_assets_current_version",
            ondelete="RESTRICT",
            use_alter=True,
            deferrable=True,
            initially="DEFERRED",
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
    current_version_id: Mapped[UUID | None] = mapped_column(PostgreSQLUUID(as_uuid=True))
    revision: Mapped[int] = mapped_column(Integer(), nullable=False, default=1)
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
        UniqueConstraint("organization_id", "project_id", "id", name="uq_workflows_scope_id"),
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
            "('project', 'script', 'episode', 'character', 'scene', 'prop', "
            "'shot', 'storyboard', 'media', 'task')",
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


class AgentDefinition(Base, TimestampMixin):
    __tablename__ = "agent_definitions"
    __table_args__ = (
        UniqueConstraint(
            "organization_id", "project_id", "slug", name="uq_agent_definitions_scope_slug"
        ),
        Index("ix_agent_definitions_project", "organization_id", "project_id", "active"),
    )

    id: Mapped[UUID] = mapped_column(PostgreSQLUUID(as_uuid=True), primary_key=True, default=uuid4)
    organization_id: Mapped[UUID] = mapped_column(
        PostgreSQLUUID(as_uuid=True), nullable=False, default=DEFAULT_ORGANIZATION_ID
    )
    project_id: Mapped[UUID] = mapped_column(
        PostgreSQLUUID(as_uuid=True),
        ForeignKey("projects.id", ondelete="RESTRICT"),
        nullable=False,
    )
    slug: Mapped[str] = mapped_column(String(80), nullable=False)
    name: Mapped[str] = mapped_column(String(120), nullable=False)
    description: Mapped[str] = mapped_column(Text(), nullable=False, default="")
    active: Mapped[bool] = mapped_column(Boolean(), nullable=False, default=True)


class AgentDefinitionVersion(Base):
    __tablename__ = "agent_definition_versions"
    __table_args__ = (
        UniqueConstraint("definition_id", "version", name="uq_agent_definition_versions_number"),
        Index("ix_agent_definition_versions_definition", "definition_id", "version"),
    )

    id: Mapped[UUID] = mapped_column(PostgreSQLUUID(as_uuid=True), primary_key=True, default=uuid4)
    organization_id: Mapped[UUID] = mapped_column(
        PostgreSQLUUID(as_uuid=True), nullable=False, default=DEFAULT_ORGANIZATION_ID
    )
    project_id: Mapped[UUID] = mapped_column(
        PostgreSQLUUID(as_uuid=True),
        ForeignKey("projects.id", ondelete="RESTRICT"),
        nullable=False,
    )
    definition_id: Mapped[UUID] = mapped_column(
        PostgreSQLUUID(as_uuid=True),
        ForeignKey("agent_definitions.id", ondelete="RESTRICT"),
        nullable=False,
    )
    version: Mapped[int] = mapped_column(Integer(), nullable=False)
    system_prompt: Mapped[str] = mapped_column(Text(), nullable=False)
    skill_allowlist: Mapped[list[str]] = mapped_column(JSONB, nullable=False, default=list)
    tool_scope: Mapped[list[str]] = mapped_column(JSONB, nullable=False, default=list)
    model_policy: Mapped[dict[str, object]] = mapped_column(JSONB, nullable=False, default=dict)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), nullable=False
    )


class AgentSession(Base, TimestampMixin):
    __tablename__ = "agent_sessions"
    __table_args__ = (
        CheckConstraint(
            "status IN ('created', 'active', 'idle', 'closed', 'archived')",
            name="ck_agent_sessions_status",
        ),
        CheckConstraint("budget_limit_tokens >= 0", name="ck_agent_sessions_budget"),
        CheckConstraint(
            "production_type IN ('LIVE_ACTION', 'ANIME_2D', 'ANIME_3D', "
            "'MOTION_COMIC', 'UNSPECIFIED')",
            name="ck_agent_sessions_production_type",
        ),
        CheckConstraint(
            "generation_route IN ('UNSPECIFIED', 'STORYBOARD', 'REFERENCE_VIDEO')",
            name="ck_agent_sessions_generation_route",
        ),
        CheckConstraint(
            "capability_status IN ('READY', 'SCHEMA_ONLY', 'UNAVAILABLE')",
            name="ck_agent_sessions_capability_status",
        ),
        UniqueConstraint(
            "organization_id",
            "project_id",
            "id",
            name="uq_agent_sessions_organization_project_id",
        ),
        Index("ix_agent_sessions_project_updated", "organization_id", "project_id", "updated_at"),
    )

    id: Mapped[UUID] = mapped_column(PostgreSQLUUID(as_uuid=True), primary_key=True, default=uuid4)
    organization_id: Mapped[UUID] = mapped_column(
        PostgreSQLUUID(as_uuid=True), nullable=False, default=DEFAULT_ORGANIZATION_ID
    )
    project_id: Mapped[UUID] = mapped_column(
        PostgreSQLUUID(as_uuid=True),
        ForeignKey("projects.id", ondelete="RESTRICT"),
        nullable=False,
    )
    user_ref: Mapped[str] = mapped_column(String(120), nullable=False, default="development-user")
    definition_version_id: Mapped[UUID] = mapped_column(
        PostgreSQLUUID(as_uuid=True),
        ForeignKey("agent_definition_versions.id", ondelete="RESTRICT"),
        nullable=False,
    )
    profile_slug: Mapped[str] = mapped_column(String(80), nullable=False)
    production_type: Mapped[str] = mapped_column(String(30), nullable=False, default="UNSPECIFIED")
    generation_route: Mapped[str] = mapped_column(String(30), nullable=False, default="UNSPECIFIED")
    capability_status: Mapped[str] = mapped_column(
        String(30), nullable=False, default="UNAVAILABLE"
    )
    title: Mapped[str] = mapped_column(String(200), nullable=False, default="新对话")
    status: Mapped[str] = mapped_column(String(20), nullable=False, default="created")
    model_policy: Mapped[dict[str, object]] = mapped_column(JSONB, nullable=False, default=dict)
    tool_scope_snapshot: Mapped[list[str]] = mapped_column(JSONB, nullable=False, default=list)
    skill_allowlist: Mapped[list[str]] = mapped_column(JSONB, nullable=False, default=list)
    budget_limit_tokens: Mapped[int] = mapped_column(BigInteger(), nullable=False, default=100_000)


class AgentSessionContext(Base):
    __tablename__ = "agent_session_contexts"
    __table_args__ = (
        CheckConstraint(
            "target_type IN ('SCRIPT', 'EPISODE', 'SCENE', 'SHOT', 'STORYBOARD', "
            "'ASSET', 'PROMPT', 'ARTIFACT', 'PRODUCTION_TASK', 'MEDIA', "
            "'CANVAS', 'CANVAS_NODE')",
            name="ck_agent_session_contexts_type",
        ),
        CheckConstraint(
            "role IN ('PRIMARY', 'REFERENCE')",
            name="ck_agent_session_contexts_role",
        ),
        CheckConstraint("ordinal >= 0", name="ck_agent_session_contexts_ordinal"),
        UniqueConstraint(
            "session_id",
            "target_type",
            "target_id",
            "role",
            name="uq_agent_session_contexts_target",
        ),
        ForeignKeyConstraint(
            ["organization_id", "project_id", "session_id"],
            ["agent_sessions.organization_id", "agent_sessions.project_id", "agent_sessions.id"],
            name="fk_agent_session_contexts_session_scope",
            ondelete="RESTRICT",
        ),
        ForeignKeyConstraint(
            ["organization_id", "project_id"],
            ["projects.organization_id", "projects.id"],
            name="fk_agent_session_contexts_project_scope",
            ondelete="RESTRICT",
        ),
        Index("ix_agent_session_contexts_session", "session_id", "ordinal"),
    )

    id: Mapped[UUID] = mapped_column(PostgreSQLUUID(as_uuid=True), primary_key=True, default=uuid4)
    organization_id: Mapped[UUID] = mapped_column(
        PostgreSQLUUID(as_uuid=True), nullable=False, default=DEFAULT_ORGANIZATION_ID
    )
    project_id: Mapped[UUID] = mapped_column(PostgreSQLUUID(as_uuid=True), nullable=False)
    session_id: Mapped[UUID] = mapped_column(PostgreSQLUUID(as_uuid=True), nullable=False)
    target_type: Mapped[str] = mapped_column(String(30), nullable=False)
    target_id: Mapped[UUID] = mapped_column(PostgreSQLUUID(as_uuid=True), nullable=False)
    target_version_id: Mapped[UUID | None] = mapped_column(PostgreSQLUUID(as_uuid=True))
    role: Mapped[str] = mapped_column(String(20), nullable=False, default="REFERENCE")
    ordinal: Mapped[int] = mapped_column(Integer(), nullable=False, default=0)
    label: Mapped[str] = mapped_column(String(240), nullable=False)
    route: Mapped[str] = mapped_column(String(500), nullable=False)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), nullable=False
    )


class AgentMessage(Base):
    __tablename__ = "agent_messages"
    __table_args__ = (
        CheckConstraint("role IN ('user', 'assistant', 'system')", name="ck_agent_messages_role"),
        Index("ix_agent_messages_session_created", "session_id", "created_at"),
    )

    id: Mapped[UUID] = mapped_column(PostgreSQLUUID(as_uuid=True), primary_key=True, default=uuid4)
    organization_id: Mapped[UUID] = mapped_column(
        PostgreSQLUUID(as_uuid=True), nullable=False, default=DEFAULT_ORGANIZATION_ID
    )
    project_id: Mapped[UUID] = mapped_column(
        PostgreSQLUUID(as_uuid=True),
        ForeignKey("projects.id", ondelete="RESTRICT"),
        nullable=False,
    )
    session_id: Mapped[UUID] = mapped_column(
        PostgreSQLUUID(as_uuid=True),
        ForeignKey("agent_sessions.id", ondelete="RESTRICT"),
        nullable=False,
    )
    run_id: Mapped[UUID | None] = mapped_column(
        PostgreSQLUUID(as_uuid=True),
        ForeignKey("agent_runs.id", ondelete="RESTRICT", use_alter=True),
    )
    role: Mapped[str] = mapped_column(String(20), nullable=False)
    content: Mapped[str] = mapped_column(Text(), nullable=False)
    content_digest: Mapped[str] = mapped_column(String(64), nullable=False)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), nullable=False
    )


class AgentRun(Base, TimestampMixin):
    __tablename__ = "agent_runs"
    __table_args__ = (
        CheckConstraint(
            "status IN ('queued', 'planning', 'running', 'waiting_approval', "
            "'waiting_user', 'completed', 'failed', 'cancelled')",
            name="ck_agent_runs_status",
        ),
        CheckConstraint("attempt_count >= 0", name="ck_agent_runs_attempt_count"),
        CheckConstraint("max_attempts >= 1", name="ck_agent_runs_max_attempts"),
        CheckConstraint("budget_limit_tokens >= 0", name="ck_agent_runs_budget"),
        UniqueConstraint(
            "organization_id",
            "project_id",
            "id",
            name="uq_agent_runs_organization_project_id",
        ),
        Index("ix_agent_runs_project_status", "organization_id", "project_id", "status"),
        Index("ix_agent_runs_session_created", "session_id", "created_at"),
        Index("ix_agent_runs_lease", "status", "available_at", "lease_expires_at"),
    )

    id: Mapped[UUID] = mapped_column(PostgreSQLUUID(as_uuid=True), primary_key=True, default=uuid4)
    organization_id: Mapped[UUID] = mapped_column(
        PostgreSQLUUID(as_uuid=True), nullable=False, default=DEFAULT_ORGANIZATION_ID
    )
    project_id: Mapped[UUID] = mapped_column(
        PostgreSQLUUID(as_uuid=True),
        ForeignKey("projects.id", ondelete="RESTRICT"),
        nullable=False,
    )
    session_id: Mapped[UUID] = mapped_column(
        PostgreSQLUUID(as_uuid=True),
        ForeignKey("agent_sessions.id", ondelete="RESTRICT"),
        nullable=False,
    )
    task_id: Mapped[UUID | None] = mapped_column(PostgreSQLUUID(as_uuid=True))
    parent_run_id: Mapped[UUID | None] = mapped_column(
        PostgreSQLUUID(as_uuid=True),
        ForeignKey("agent_runs.id", ondelete="RESTRICT"),
    )
    definition_version_id: Mapped[UUID] = mapped_column(
        PostgreSQLUUID(as_uuid=True),
        ForeignKey("agent_definition_versions.id", ondelete="RESTRICT"),
        nullable=False,
    )
    profile_slug: Mapped[str] = mapped_column(String(80), nullable=False)
    goal: Mapped[str] = mapped_column(Text(), nullable=False)
    status: Mapped[str] = mapped_column(String(30), nullable=False, default="queued")
    plan: Mapped[dict[str, object]] = mapped_column(JSONB, nullable=False, default=dict)
    result_summary: Mapped[str] = mapped_column(Text(), nullable=False, default="")
    model_policy: Mapped[dict[str, object]] = mapped_column(JSONB, nullable=False, default=dict)
    tool_scope_snapshot: Mapped[list[str]] = mapped_column(JSONB, nullable=False, default=list)
    budget_limit_tokens: Mapped[int] = mapped_column(BigInteger(), nullable=False, default=100_000)
    input_tokens: Mapped[int] = mapped_column(BigInteger(), nullable=False, default=0)
    output_tokens: Mapped[int] = mapped_column(BigInteger(), nullable=False, default=0)
    lease_owner: Mapped[str | None] = mapped_column(String(160))
    lease_expires_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    heartbeat_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    attempt_count: Mapped[int] = mapped_column(Integer(), nullable=False, default=0)
    max_attempts: Mapped[int] = mapped_column(Integer(), nullable=False, default=3)
    available_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), nullable=False
    )
    started_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    finished_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    cancel_requested_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))


class AgentRunContextSnapshot(Base):
    __tablename__ = "agent_run_context_snapshots"
    __table_args__ = (
        CheckConstraint(
            "workspace_type IN ('CANVAS', 'STANDARD_WORKBENCH', 'DIRECTOR', 'AGENT_STUDIO')",
            name="ck_agent_run_context_snapshots_workspace_type",
        ),
        CheckConstraint(
            "canvas_revision IS NULL OR canvas_revision >= 1",
            name="ck_agent_run_context_snapshots_canvas_revision",
        ),
        CheckConstraint(
            "jsonb_typeof(context_manifest) = 'object'",
            name="ck_agent_run_context_snapshots_context_manifest_object",
        ),
        UniqueConstraint("run_id", name="uq_agent_run_context_snapshots_run"),
        ForeignKeyConstraint(
            ["organization_id", "project_id", "run_id"],
            ["agent_runs.organization_id", "agent_runs.project_id", "agent_runs.id"],
            name="fk_agent_run_context_snapshots_run_scope",
            ondelete="RESTRICT",
        ),
        ForeignKeyConstraint(
            ["organization_id", "project_id", "session_id"],
            ["agent_sessions.organization_id", "agent_sessions.project_id", "agent_sessions.id"],
            name="fk_agent_run_context_snapshots_session_scope",
            ondelete="RESTRICT",
        ),
        ForeignKeyConstraint(
            ["organization_id", "project_id"],
            ["projects.organization_id", "projects.id"],
            name="fk_agent_run_context_snapshots_project_scope",
            ondelete="RESTRICT",
        ),
        Index(
            "ix_agent_run_context_snapshots_project_workflow",
            "organization_id",
            "project_id",
            "workflow_id",
        ),
    )

    id: Mapped[UUID] = mapped_column(PostgreSQLUUID(as_uuid=True), primary_key=True, default=uuid4)
    organization_id: Mapped[UUID] = mapped_column(
        PostgreSQLUUID(as_uuid=True), nullable=False, default=DEFAULT_ORGANIZATION_ID
    )
    project_id: Mapped[UUID] = mapped_column(PostgreSQLUUID(as_uuid=True), nullable=False)
    session_id: Mapped[UUID] = mapped_column(PostgreSQLUUID(as_uuid=True), nullable=False)
    run_id: Mapped[UUID] = mapped_column(PostgreSQLUUID(as_uuid=True), nullable=False)
    workspace_type: Mapped[str] = mapped_column(String(40), nullable=False, default="CANVAS")
    episode_id: Mapped[UUID | None] = mapped_column(PostgreSQLUUID(as_uuid=True))
    workflow_id: Mapped[UUID | None] = mapped_column(PostgreSQLUUID(as_uuid=True))
    canvas_revision: Mapped[int | None] = mapped_column(Integer())
    selected_node_ids: Mapped[list[str]] = mapped_column(JSONB, nullable=False, default=list)
    selected_node_refs: Mapped[list[dict[str, object]]] = mapped_column(
        JSONB, nullable=False, default=list
    )
    explicit_contexts: Mapped[list[dict[str, object]]] = mapped_column(
        JSONB, nullable=False, default=list
    )
    context_manifest: Mapped[dict[str, object]] = mapped_column(JSONB, nullable=False, default=dict)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), nullable=False
    )


class AgentStep(Base):
    __tablename__ = "agent_steps"
    __table_args__ = (
        UniqueConstraint("run_id", "step_no", name="uq_agent_steps_run_number"),
        CheckConstraint(
            "step_type IN ('model_call', 'tool_call', 'approval', 'state', 'handoff')",
            name="ck_agent_steps_type",
        ),
        CheckConstraint(
            "status IN ('pending', 'running', 'succeeded', 'failed', 'skipped', 'cancelled')",
            name="ck_agent_steps_status",
        ),
        Index("ix_agent_steps_run_order", "run_id", "step_no"),
    )

    id: Mapped[UUID] = mapped_column(PostgreSQLUUID(as_uuid=True), primary_key=True, default=uuid4)
    organization_id: Mapped[UUID] = mapped_column(
        PostgreSQLUUID(as_uuid=True), nullable=False, default=DEFAULT_ORGANIZATION_ID
    )
    project_id: Mapped[UUID] = mapped_column(
        PostgreSQLUUID(as_uuid=True),
        ForeignKey("projects.id", ondelete="RESTRICT"),
        nullable=False,
    )
    run_id: Mapped[UUID] = mapped_column(
        PostgreSQLUUID(as_uuid=True),
        ForeignKey("agent_runs.id", ondelete="RESTRICT"),
        nullable=False,
    )
    step_no: Mapped[int] = mapped_column(Integer(), nullable=False)
    step_type: Mapped[str] = mapped_column(String(30), nullable=False)
    status: Mapped[str] = mapped_column(String(20), nullable=False, default="pending")
    input_digest: Mapped[str | None] = mapped_column(String(64))
    output_digest: Mapped[str | None] = mapped_column(String(64))
    input_summary: Mapped[dict[str, object]] = mapped_column(JSONB, nullable=False, default=dict)
    output_summary: Mapped[dict[str, object]] = mapped_column(JSONB, nullable=False, default=dict)
    model_name: Mapped[str | None] = mapped_column(String(160))
    input_tokens: Mapped[int] = mapped_column(BigInteger(), nullable=False, default=0)
    output_tokens: Mapped[int] = mapped_column(BigInteger(), nullable=False, default=0)
    duration_ms: Mapped[int] = mapped_column(BigInteger(), nullable=False, default=0)
    error_code: Mapped[str | None] = mapped_column(String(120))
    error_summary: Mapped[str | None] = mapped_column(String(500))
    retry_count: Mapped[int] = mapped_column(Integer(), nullable=False, default=0)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), nullable=False
    )
    started_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    finished_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))


class AgentToolInvocation(Base):
    __tablename__ = "agent_tool_invocations"
    __table_args__ = (
        UniqueConstraint(
            "run_id",
            "tool_id",
            "tool_version",
            "idempotency_key",
            name="uq_agent_tool_invocations_idempotency",
        ),
        UniqueConstraint(
            "organization_id",
            "project_id",
            "id",
            name="uq_agent_tool_invocations_organization_project_id",
        ),
        CheckConstraint(
            "status IN ('pending_approval', 'approved', 'running', 'succeeded', 'failed', "
            "'rejected', 'expired', 'cancelled')",
            name="ck_agent_tool_invocations_status",
        ),
        Index("ix_agent_tool_invocations_run", "run_id", "created_at"),
        Index("ix_agent_tool_invocations_tool", "tool_id", "tool_version"),
    )

    id: Mapped[UUID] = mapped_column(PostgreSQLUUID(as_uuid=True), primary_key=True, default=uuid4)
    organization_id: Mapped[UUID] = mapped_column(
        PostgreSQLUUID(as_uuid=True), nullable=False, default=DEFAULT_ORGANIZATION_ID
    )
    project_id: Mapped[UUID] = mapped_column(
        PostgreSQLUUID(as_uuid=True),
        ForeignKey("projects.id", ondelete="RESTRICT"),
        nullable=False,
    )
    run_id: Mapped[UUID] = mapped_column(
        PostgreSQLUUID(as_uuid=True),
        ForeignKey("agent_runs.id", ondelete="RESTRICT"),
        nullable=False,
    )
    step_id: Mapped[UUID] = mapped_column(
        PostgreSQLUUID(as_uuid=True),
        ForeignKey("agent_steps.id", ondelete="RESTRICT"),
        nullable=False,
    )
    tool_id: Mapped[str] = mapped_column(String(160), nullable=False)
    tool_version: Mapped[int] = mapped_column(Integer(), nullable=False)
    category: Mapped[str] = mapped_column(String(30), nullable=False)
    risk_level: Mapped[str] = mapped_column(String(30), nullable=False)
    args_digest: Mapped[str] = mapped_column(String(64), nullable=False)
    arguments: Mapped[dict[str, object]] = mapped_column(JSONB, nullable=False, default=dict)
    args_summary: Mapped[dict[str, object]] = mapped_column(JSONB, nullable=False, default=dict)
    status: Mapped[str] = mapped_column(String(30), nullable=False)
    approval_id: Mapped[UUID | None] = mapped_column(PostgreSQLUUID(as_uuid=True))
    idempotency_key: Mapped[str] = mapped_column(String(64), nullable=False)
    result_digest: Mapped[str | None] = mapped_column(String(64))
    result_summary: Mapped[dict[str, object]] = mapped_column(JSONB, nullable=False, default=dict)
    error_code: Mapped[str | None] = mapped_column(String(120))
    error_summary: Mapped[str | None] = mapped_column(String(500))
    duration_ms: Mapped[int] = mapped_column(BigInteger(), nullable=False, default=0)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), nullable=False
    )
    started_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    finished_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))


class AgentInvocationBusinessLink(Base):
    __tablename__ = "agent_invocation_business_links"
    __table_args__ = (
        CheckConstraint(
            "target_type IN ('SCRIPT', 'EPISODE', 'SCENE', 'SHOT', 'STORYBOARD', "
            "'ASSET', 'PROMPT', 'ARTIFACT', 'PRODUCTION_TASK', 'MEDIA', "
            "'VERSION_LOCK', "
            "'REVIEW_DECISION', 'MOTION_PANEL', 'MOTION_SEQUENCE', 'ANIME_DESIGN', "
            "'ANIME_MODEL_SHEET', 'ANIME_STYLE_BIBLE', 'CANVAS', 'CANVAS_NODE', "
            "'STORY_BIBLE_VERSION', 'CHARACTER_BIBLE_VERSION', "
            "'CHARACTER_RELATIONSHIP_VERSION', 'EPISODE_OUTLINE_VERSION', "
            "'SCRIPT_PARSE_DRAFT', 'CONTINUITY_SCAN_DRAFT', "
            "'STRUCTURED_SCRIPT_VERSION', 'CONTINUITY_ISSUE')",
            name="ck_agent_invocation_business_links_type",
        ),
        CheckConstraint(
            "action IN ('CREATED', 'UPDATED', 'REFERENCED')",
            name="ck_agent_invocation_business_links_action",
        ),
        UniqueConstraint(
            "invocation_id",
            "target_type",
            "target_id",
            "target_version_id",
            "action",
            name="uq_agent_invocation_business_links_target",
        ),
        ForeignKeyConstraint(
            ["organization_id", "project_id", "invocation_id"],
            [
                "agent_tool_invocations.organization_id",
                "agent_tool_invocations.project_id",
                "agent_tool_invocations.id",
            ],
            name="fk_agent_invocation_business_links_invocation_scope",
            ondelete="RESTRICT",
        ),
        ForeignKeyConstraint(
            ["organization_id", "project_id", "run_id"],
            ["agent_runs.organization_id", "agent_runs.project_id", "agent_runs.id"],
            name="fk_agent_invocation_business_links_run_scope",
            ondelete="RESTRICT",
        ),
        ForeignKeyConstraint(
            ["organization_id", "project_id"],
            ["projects.organization_id", "projects.id"],
            name="fk_agent_invocation_business_links_project_scope",
            ondelete="RESTRICT",
        ),
        Index(
            "ix_agent_invocation_business_links_run",
            "run_id",
            "created_at",
        ),
    )

    id: Mapped[UUID] = mapped_column(PostgreSQLUUID(as_uuid=True), primary_key=True, default=uuid4)
    organization_id: Mapped[UUID] = mapped_column(
        PostgreSQLUUID(as_uuid=True), nullable=False, default=DEFAULT_ORGANIZATION_ID
    )
    project_id: Mapped[UUID] = mapped_column(PostgreSQLUUID(as_uuid=True), nullable=False)
    run_id: Mapped[UUID] = mapped_column(PostgreSQLUUID(as_uuid=True), nullable=False)
    invocation_id: Mapped[UUID] = mapped_column(PostgreSQLUUID(as_uuid=True), nullable=False)
    target_type: Mapped[str] = mapped_column(String(30), nullable=False)
    target_id: Mapped[UUID] = mapped_column(PostgreSQLUUID(as_uuid=True), nullable=False)
    target_version_id: Mapped[UUID | None] = mapped_column(PostgreSQLUUID(as_uuid=True))
    action: Mapped[str] = mapped_column(String(20), nullable=False)
    label: Mapped[str] = mapped_column(String(240), nullable=False)
    route: Mapped[str] = mapped_column(String(500), nullable=False)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), nullable=False
    )


class AgentSkillVersion(Base):
    __tablename__ = "agent_skill_versions"
    __table_args__ = (
        UniqueConstraint(
            "organization_id",
            "project_id",
            "skill_id",
            "version",
            name="uq_agent_skill_versions_scope_number",
        ),
        Index("ix_agent_skill_versions_project", "organization_id", "project_id", "skill_id"),
    )

    id: Mapped[UUID] = mapped_column(PostgreSQLUUID(as_uuid=True), primary_key=True, default=uuid4)
    organization_id: Mapped[UUID] = mapped_column(
        PostgreSQLUUID(as_uuid=True), nullable=False, default=DEFAULT_ORGANIZATION_ID
    )
    project_id: Mapped[UUID] = mapped_column(
        PostgreSQLUUID(as_uuid=True),
        ForeignKey("projects.id", ondelete="RESTRICT"),
        nullable=False,
    )
    skill_id: Mapped[str] = mapped_column(String(120), nullable=False)
    version: Mapped[str] = mapped_column(String(40), nullable=False)
    name: Mapped[str] = mapped_column(String(160), nullable=False)
    summary: Mapped[str] = mapped_column(Text(), nullable=False)
    content_digest: Mapped[str] = mapped_column(String(64), nullable=False)
    source: Mapped[str] = mapped_column(String(240), nullable=False)
    license: Mapped[str] = mapped_column(String(80), nullable=False)
    manifest: Mapped[dict[str, object]] = mapped_column(JSONB, nullable=False, default=dict)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), nullable=False
    )


class AgentApproval(Base):
    __tablename__ = "agent_approvals"
    __table_args__ = (
        CheckConstraint(
            "status IN ('pending', 'approved', 'rejected', 'expired', 'cancelled')",
            name="ck_agent_approvals_status",
        ),
        Index("ix_agent_approvals_pending", "status", "expires_at"),
        Index("ix_agent_approvals_project", "organization_id", "project_id", "status"),
    )

    id: Mapped[UUID] = mapped_column(PostgreSQLUUID(as_uuid=True), primary_key=True, default=uuid4)
    organization_id: Mapped[UUID] = mapped_column(
        PostgreSQLUUID(as_uuid=True), nullable=False, default=DEFAULT_ORGANIZATION_ID
    )
    project_id: Mapped[UUID] = mapped_column(
        PostgreSQLUUID(as_uuid=True),
        ForeignKey("projects.id", ondelete="RESTRICT"),
        nullable=False,
    )
    run_id: Mapped[UUID] = mapped_column(
        PostgreSQLUUID(as_uuid=True),
        ForeignKey("agent_runs.id", ondelete="RESTRICT"),
        nullable=False,
    )
    invocation_id: Mapped[UUID] = mapped_column(
        PostgreSQLUUID(as_uuid=True),
        ForeignKey("agent_tool_invocations.id", ondelete="RESTRICT"),
        nullable=False,
    )
    tool_id: Mapped[str] = mapped_column(String(160), nullable=False)
    tool_version: Mapped[int] = mapped_column(Integer(), nullable=False)
    requested_by: Mapped[str] = mapped_column(String(120), nullable=False)
    approver_ref: Mapped[str | None] = mapped_column(String(120))
    status: Mapped[str] = mapped_column(String(20), nullable=False, default="pending")
    risk_level: Mapped[str] = mapped_column(String(30), nullable=False)
    parameter_summary: Mapped[dict[str, object]] = mapped_column(
        JSONB, nullable=False, default=dict
    )
    impact_summary: Mapped[str] = mapped_column(Text(), nullable=False)
    expires_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)
    reason: Mapped[str | None] = mapped_column(String(500))
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), nullable=False
    )
    decided_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))


class AgentRunEvent(Base):
    __tablename__ = "agent_run_events"
    __table_args__ = (
        UniqueConstraint("run_id", "seq", name="uq_agent_run_events_run_seq"),
        Index("ix_agent_run_events_run_created", "run_id", "seq"),
        Index("ix_agent_run_events_project_created", "organization_id", "project_id", "created_at"),
    )

    id: Mapped[UUID] = mapped_column(PostgreSQLUUID(as_uuid=True), primary_key=True, default=uuid4)
    organization_id: Mapped[UUID] = mapped_column(
        PostgreSQLUUID(as_uuid=True), nullable=False, default=DEFAULT_ORGANIZATION_ID
    )
    project_id: Mapped[UUID] = mapped_column(
        PostgreSQLUUID(as_uuid=True),
        ForeignKey("projects.id", ondelete="RESTRICT"),
        nullable=False,
    )
    run_id: Mapped[UUID] = mapped_column(
        PostgreSQLUUID(as_uuid=True),
        ForeignKey("agent_runs.id", ondelete="RESTRICT"),
        nullable=False,
    )
    seq: Mapped[int] = mapped_column(Integer(), nullable=False)
    event_type: Mapped[str] = mapped_column(String(80), nullable=False)
    payload: Mapped[dict[str, object]] = mapped_column(JSONB, nullable=False, default=dict)
    actor_ref: Mapped[str] = mapped_column(String(120), nullable=False, default="agent-worker")
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), nullable=False
    )


class AgentMcpConnection(Base, TimestampMixin):
    __tablename__ = "agent_mcp_connections"
    __table_args__ = (
        UniqueConstraint(
            "organization_id", "project_id", "name", name="uq_agent_mcp_connections_scope_name"
        ),
        CheckConstraint("transport IN ('stdio', 'http', 'sse')", name="ck_agent_mcp_transport"),
        CheckConstraint(
            "status IN ('enabled', 'disabled', 'unhealthy')", name="ck_agent_mcp_status"
        ),
        Index("ix_agent_mcp_connections_project", "organization_id", "project_id", "status"),
    )

    id: Mapped[UUID] = mapped_column(PostgreSQLUUID(as_uuid=True), primary_key=True, default=uuid4)
    organization_id: Mapped[UUID] = mapped_column(
        PostgreSQLUUID(as_uuid=True), nullable=False, default=DEFAULT_ORGANIZATION_ID
    )
    project_id: Mapped[UUID] = mapped_column(
        PostgreSQLUUID(as_uuid=True),
        ForeignKey("projects.id", ondelete="RESTRICT"),
        nullable=False,
    )
    name: Mapped[str] = mapped_column(String(120), nullable=False)
    transport: Mapped[str] = mapped_column(String(20), nullable=False)
    server_ref: Mapped[str] = mapped_column(String(240), nullable=False)
    allowed_tools: Mapped[list[str]] = mapped_column(JSONB, nullable=False, default=list)
    status: Mapped[str] = mapped_column(String(20), nullable=False, default="enabled")
    config: Mapped[dict[str, object]] = mapped_column(JSONB, nullable=False, default=dict)


class ProjectProductionProfile(Base, TimestampMixin):
    __tablename__ = "project_production_profiles"
    __table_args__ = (
        CheckConstraint(
            "production_type IN "
            "('LIVE_ACTION', 'ANIME_2D', 'ANIME_3D', 'MOTION_COMIC', 'UNSPECIFIED')",
            name="ck_project_production_profiles_type",
        ),
        CheckConstraint(
            "generation_route IN ('UNSPECIFIED', 'STORYBOARD', 'REFERENCE_VIDEO')",
            name="ck_project_production_profiles_route",
        ),
        CheckConstraint(
            "capability_status IN ('READY', 'SCHEMA_ONLY', 'UNAVAILABLE')",
            name="ck_project_production_profiles_capability",
        ),
        CheckConstraint(
            "status IN ('DRAFT', 'ACTIVE', 'BLOCKED', 'ARCHIVED')",
            name="ck_project_production_profiles_status",
        ),
        CheckConstraint(
            "production_type <> 'ANIME_3D' OR capability_status IN ('SCHEMA_ONLY', 'UNAVAILABLE')",
            name="ck_project_production_profiles_anime_3d_capability",
        ),
        CheckConstraint(
            "production_type <> 'UNSPECIFIED' OR capability_status = 'UNAVAILABLE'",
            name="ck_project_production_profiles_unspecified_capability",
        ),
        CheckConstraint(
            "production_type <> 'MOTION_COMIC' OR generation_route IN "
            "('UNSPECIFIED', 'STORYBOARD')",
            name="ck_project_production_profiles_motion_comic_route",
        ),
        CheckConstraint(
            "production_spec_version >= 1 AND revision >= 1",
            name="ck_project_production_profiles_versions",
        ),
        CheckConstraint(
            "pg_column_size(delivery_config) <= 16384",
            name="ck_project_production_profiles_delivery_size",
        ),
        UniqueConstraint("project_id", name="uq_project_production_profiles_project"),
        ForeignKeyConstraint(
            ["organization_id", "project_id"],
            ["projects.organization_id", "projects.id"],
            name="fk_project_production_profiles_project_scope",
            ondelete="RESTRICT",
        ),
        Index(
            "ix_project_production_profiles_scope",
            "organization_id",
            "project_id",
        ),
    )

    id: Mapped[UUID] = mapped_column(PostgreSQLUUID(as_uuid=True), primary_key=True, default=uuid4)
    organization_id: Mapped[UUID] = mapped_column(
        PostgreSQLUUID(as_uuid=True), nullable=False, default=DEFAULT_ORGANIZATION_ID
    )
    project_id: Mapped[UUID] = mapped_column(
        PostgreSQLUUID(as_uuid=True),
        ForeignKey("projects.id", ondelete="RESTRICT"),
        nullable=False,
    )
    production_type: Mapped[str] = mapped_column(String(30), nullable=False, default="UNSPECIFIED")
    generation_route: Mapped[str] = mapped_column(String(30), nullable=False, default="UNSPECIFIED")
    capability_status: Mapped[str] = mapped_column(
        String(30), nullable=False, default="UNAVAILABLE"
    )
    target_platform: Mapped[str] = mapped_column(String(120), nullable=False, default="")
    aspect_ratio: Mapped[str] = mapped_column(String(20), nullable=False, default="9:16")
    default_language: Mapped[str] = mapped_column(String(20), nullable=False, default="zh-CN")
    delivery_config: Mapped[dict[str, object]] = mapped_column(JSONB, nullable=False, default=dict)
    production_spec_version: Mapped[int] = mapped_column(Integer(), nullable=False, default=1)
    revision: Mapped[int] = mapped_column(Integer(), nullable=False, default=1)
    status: Mapped[str] = mapped_column(String(30), nullable=False, default="DRAFT")


class ProductionTask(Base, TimestampMixin):
    __tablename__ = "production_tasks"
    __table_args__ = (
        CheckConstraint(
            "status IN ('CREATED', 'QUEUED', 'RUNNING', 'WAITING_INPUT', "
            "'WAITING_APPROVAL', 'SUCCEEDED', 'FAILED', 'CANCELLED', 'BLOCKED')",
            name="ck_production_tasks_status",
        ),
        CheckConstraint(
            "data_origin IN ('USER', 'AGENT', 'IMPORT')",
            name="ck_production_tasks_data_origin",
        ),
        CheckConstraint(
            "priority >= 0 AND priority <= 100",
            name="ck_production_tasks_priority",
        ),
        CheckConstraint(
            "budget_limit_tokens >= 0 AND input_tokens >= 0 AND output_tokens >= 0",
            name="ck_production_tasks_tokens",
        ),
        CheckConstraint(
            "status <> 'FAILED' OR (error_code IS NOT NULL AND error_summary IS NOT NULL)",
            name="ck_production_tasks_failure_detail",
        ),
        CheckConstraint(
            "status <> 'BLOCKED' OR blocked_reason IS NOT NULL",
            name="ck_production_tasks_blocked_reason",
        ),
        CheckConstraint("revision >= 1", name="ck_production_tasks_revision"),
        CheckConstraint(
            "max_attempts >= 1 AND timeout_seconds >= 1",
            name="ck_production_tasks_runtime_limits",
        ),
        UniqueConstraint(
            "project_id", "idempotency_key", name="uq_production_tasks_project_idempotency"
        ),
        UniqueConstraint(
            "organization_id",
            "project_id",
            "id",
            name="uq_production_tasks_organization_project_id",
        ),
        ForeignKeyConstraint(
            ["organization_id", "project_id"],
            ["projects.organization_id", "projects.id"],
            name="fk_production_tasks_project_scope",
            ondelete="RESTRICT",
        ),
        ForeignKeyConstraint(
            ["id", "current_attempt_id"],
            ["production_task_attempts.task_id", "production_task_attempts.id"],
            name="fk_production_tasks_current_attempt",
            ondelete="RESTRICT",
            use_alter=True,
            deferrable=True,
            initially="DEFERRED",
        ),
        Index(
            "ix_production_tasks_scope_status",
            "organization_id",
            "project_id",
            "status",
        ),
        Index(
            "ix_production_tasks_claim",
            "project_id",
            "task_type",
            "status",
            "priority",
            "available_at",
        ),
    )

    id: Mapped[UUID] = mapped_column(PostgreSQLUUID(as_uuid=True), primary_key=True, default=uuid4)
    organization_id: Mapped[UUID] = mapped_column(
        PostgreSQLUUID(as_uuid=True), nullable=False, default=DEFAULT_ORGANIZATION_ID
    )
    project_id: Mapped[UUID] = mapped_column(
        PostgreSQLUUID(as_uuid=True),
        ForeignKey("projects.id", ondelete="RESTRICT"),
        nullable=False,
    )
    task_type: Mapped[str] = mapped_column(String(80), nullable=False)
    title: Mapped[str] = mapped_column(String(200), nullable=False)
    description: Mapped[str] = mapped_column(Text(), nullable=False, default="")
    target_type: Mapped[str] = mapped_column(String(40), nullable=False)
    target_id: Mapped[UUID] = mapped_column(PostgreSQLUUID(as_uuid=True), nullable=False)
    target_version_id: Mapped[UUID | None] = mapped_column(PostgreSQLUUID(as_uuid=True))
    status: Mapped[str] = mapped_column(String(30), nullable=False, default="CREATED")
    priority: Mapped[int] = mapped_column(Integer(), nullable=False, default=50)
    idempotency_key: Mapped[str] = mapped_column(String(120), nullable=False)
    request_digest: Mapped[str] = mapped_column(String(64), nullable=False)
    input_digest: Mapped[str | None] = mapped_column(String(64))
    current_attempt_id: Mapped[UUID | None] = mapped_column(PostgreSQLUUID(as_uuid=True))
    budget_limit_tokens: Mapped[int] = mapped_column(BigInteger(), nullable=False, default=0)
    input_tokens: Mapped[int] = mapped_column(BigInteger(), nullable=False, default=0)
    output_tokens: Mapped[int] = mapped_column(BigInteger(), nullable=False, default=0)
    output_digest: Mapped[str | None] = mapped_column(String(64))
    max_attempts: Mapped[int] = mapped_column(Integer(), nullable=False, default=3)
    timeout_seconds: Mapped[int] = mapped_column(Integer(), nullable=False, default=60)
    error_code: Mapped[str | None] = mapped_column(String(120))
    error_summary: Mapped[str | None] = mapped_column(String(500))
    blocked_reason: Mapped[str | None] = mapped_column(String(500))
    cancel_requested_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    data_origin: Mapped[str] = mapped_column(String(20), nullable=False, default="USER")
    created_by: Mapped[str] = mapped_column(String(120), nullable=False, default="development-user")
    available_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), nullable=False
    )
    deadline_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    started_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    finished_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    revision: Mapped[int] = mapped_column(Integer(), nullable=False, default=1)


class ProductionTaskAttempt(Base):
    __tablename__ = "production_task_attempts"
    __table_args__ = (
        CheckConstraint(
            "status IN ('CREATED', 'RUNNING', 'SUCCEEDED', 'FAILED', 'CANCELLED')",
            name="ck_production_task_attempts_status",
        ),
        CheckConstraint("attempt_no >= 1", name="ck_production_task_attempts_no"),
        CheckConstraint(
            "input_tokens >= 0 AND output_tokens >= 0",
            name="ck_production_task_attempts_tokens",
        ),
        CheckConstraint(
            "pg_column_size(checkpoint) <= 16384",
            name="ck_production_task_attempts_checkpoint_size",
        ),
        UniqueConstraint("task_id", "attempt_no", name="uq_production_task_attempts_task_number"),
        UniqueConstraint("task_id", "id", name="uq_production_task_attempts_task_id"),
        UniqueConstraint(
            "organization_id",
            "project_id",
            "id",
            name="uq_production_task_attempts_scope_id",
        ),
        ForeignKeyConstraint(
            ["organization_id", "project_id", "task_id"],
            [
                "production_tasks.organization_id",
                "production_tasks.project_id",
                "production_tasks.id",
            ],
            name="fk_production_task_attempts_task_scope",
            ondelete="RESTRICT",
        ),
        Index(
            "ix_production_task_attempts_active",
            "task_id",
            unique=True,
            postgresql_where=text("status IN ('CREATED', 'RUNNING')"),
        ),
        Index("ix_production_task_attempts_lease", "status", "lease_expires_at"),
    )

    id: Mapped[UUID] = mapped_column(PostgreSQLUUID(as_uuid=True), primary_key=True, default=uuid4)
    organization_id: Mapped[UUID] = mapped_column(
        PostgreSQLUUID(as_uuid=True), nullable=False, default=DEFAULT_ORGANIZATION_ID
    )
    project_id: Mapped[UUID] = mapped_column(
        PostgreSQLUUID(as_uuid=True),
        ForeignKey("projects.id", ondelete="RESTRICT"),
        nullable=False,
    )
    task_id: Mapped[UUID] = mapped_column(
        PostgreSQLUUID(as_uuid=True),
        ForeignKey("production_tasks.id", ondelete="RESTRICT"),
        nullable=False,
    )
    attempt_no: Mapped[int] = mapped_column(Integer(), nullable=False)
    status: Mapped[str] = mapped_column(String(30), nullable=False, default="CREATED")
    executor_key: Mapped[str] = mapped_column(String(120), nullable=False)
    executor_version: Mapped[int] = mapped_column(Integer(), nullable=False, default=1)
    lease_owner: Mapped[str | None] = mapped_column(String(160))
    lease_expires_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    heartbeat_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    checkpoint: Mapped[dict[str, object]] = mapped_column(JSONB, nullable=False, default=dict)
    checkpoint_schema_version: Mapped[int] = mapped_column(Integer(), nullable=False, default=1)
    input_digest: Mapped[str | None] = mapped_column(String(64))
    output_digest: Mapped[str | None] = mapped_column(String(64))
    input_tokens: Mapped[int] = mapped_column(BigInteger(), nullable=False, default=0)
    output_tokens: Mapped[int] = mapped_column(BigInteger(), nullable=False, default=0)
    error_code: Mapped[str | None] = mapped_column(String(120))
    error_summary: Mapped[str | None] = mapped_column(String(500))
    cancel_requested_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    started_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    finished_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), nullable=False
    )
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        server_default=func.now(),
        onupdate=func.now(),
        nullable=False,
    )


class ProductionTaskDependency(Base):
    __tablename__ = "production_task_dependencies"
    __table_args__ = (
        CheckConstraint(
            "dependency_type IN ('FINISH_TO_START', 'INPUT_VERSION', 'APPROVAL')",
            name="ck_production_task_dependencies_type",
        ),
        CheckConstraint(
            "task_id <> depends_on_task_id",
            name="ck_production_task_dependencies_no_self",
        ),
        UniqueConstraint(
            "task_id",
            "depends_on_task_id",
            "dependency_type",
            name="uq_production_task_dependencies_edge",
        ),
        UniqueConstraint(
            "organization_id",
            "project_id",
            "id",
            name="uq_production_task_dependencies_scope_id",
        ),
        ForeignKeyConstraint(
            ["organization_id", "project_id", "task_id"],
            [
                "production_tasks.organization_id",
                "production_tasks.project_id",
                "production_tasks.id",
            ],
            name="fk_production_task_dependencies_task_scope",
            ondelete="RESTRICT",
        ),
        ForeignKeyConstraint(
            ["organization_id", "project_id", "depends_on_task_id"],
            [
                "production_tasks.organization_id",
                "production_tasks.project_id",
                "production_tasks.id",
            ],
            name="fk_production_task_dependencies_depends_on_scope",
            ondelete="RESTRICT",
        ),
        Index(
            "ix_production_task_dependencies_scope",
            "organization_id",
            "project_id",
        ),
    )

    id: Mapped[UUID] = mapped_column(PostgreSQLUUID(as_uuid=True), primary_key=True, default=uuid4)
    organization_id: Mapped[UUID] = mapped_column(
        PostgreSQLUUID(as_uuid=True), nullable=False, default=DEFAULT_ORGANIZATION_ID
    )
    project_id: Mapped[UUID] = mapped_column(
        PostgreSQLUUID(as_uuid=True),
        ForeignKey("projects.id", ondelete="RESTRICT"),
        nullable=False,
    )
    task_id: Mapped[UUID] = mapped_column(
        PostgreSQLUUID(as_uuid=True),
        ForeignKey("production_tasks.id", ondelete="RESTRICT"),
        nullable=False,
    )
    depends_on_task_id: Mapped[UUID] = mapped_column(
        PostgreSQLUUID(as_uuid=True),
        ForeignKey("production_tasks.id", ondelete="RESTRICT"),
        nullable=False,
    )
    dependency_type: Mapped[str] = mapped_column(String(30), nullable=False)
    required: Mapped[bool] = mapped_column(Boolean(), nullable=False, default=True)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), nullable=False
    )


class ProductionTaskEvent(Base):
    __tablename__ = "production_task_events"
    __table_args__ = (
        UniqueConstraint("task_id", "seq", name="uq_production_task_events_task_seq"),
        CheckConstraint("seq >= 1", name="ck_production_task_events_seq"),
        CheckConstraint(
            "pg_column_size(payload) <= 16384",
            name="ck_production_task_events_payload_size",
        ),
        ForeignKeyConstraint(
            ["organization_id", "project_id", "task_id"],
            [
                "production_tasks.organization_id",
                "production_tasks.project_id",
                "production_tasks.id",
            ],
            name="fk_production_task_events_task_scope",
            ondelete="RESTRICT",
        ),
        Index("ix_production_task_events_task_seq", "task_id", "seq"),
        Index(
            "ix_production_task_events_scope_created",
            "organization_id",
            "project_id",
            "created_at",
        ),
    )

    id: Mapped[UUID] = mapped_column(PostgreSQLUUID(as_uuid=True), primary_key=True, default=uuid4)
    organization_id: Mapped[UUID] = mapped_column(
        PostgreSQLUUID(as_uuid=True), nullable=False, default=DEFAULT_ORGANIZATION_ID
    )
    project_id: Mapped[UUID] = mapped_column(
        PostgreSQLUUID(as_uuid=True),
        ForeignKey("projects.id", ondelete="RESTRICT"),
        nullable=False,
    )
    task_id: Mapped[UUID] = mapped_column(
        PostgreSQLUUID(as_uuid=True),
        ForeignKey("production_tasks.id", ondelete="RESTRICT"),
        nullable=False,
    )
    seq: Mapped[int] = mapped_column(Integer(), nullable=False)
    event_type: Mapped[str] = mapped_column(String(100), nullable=False)
    payload: Mapped[dict[str, object]] = mapped_column(JSONB, nullable=False, default=dict)
    actor_ref: Mapped[str] = mapped_column(String(120), nullable=False, default="development-user")
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), nullable=False
    )


class ProductionTaskBlocker(Base):
    __tablename__ = "production_task_blockers"
    __table_args__ = (
        CheckConstraint(
            "blocker_type IN ('FINISH_TO_START', 'INPUT_VERSION', 'APPROVAL')",
            name="ck_production_task_blockers_type",
        ),
        CheckConstraint(
            "status IN ('ACTIVE', 'RELEASED')",
            name="ck_production_task_blockers_status",
        ),
        UniqueConstraint(
            "organization_id",
            "project_id",
            "id",
            name="uq_production_task_blockers_scope_id",
        ),
        UniqueConstraint(
            "task_id",
            "dependency_id",
            name="uq_production_task_blockers_dependency",
        ),
        ForeignKeyConstraint(
            ["organization_id", "project_id", "task_id"],
            [
                "production_tasks.organization_id",
                "production_tasks.project_id",
                "production_tasks.id",
            ],
            name="fk_production_task_blockers_task_scope",
            ondelete="RESTRICT",
        ),
        ForeignKeyConstraint(
            ["organization_id", "project_id", "dependency_id"],
            [
                "production_task_dependencies.organization_id",
                "production_task_dependencies.project_id",
                "production_task_dependencies.id",
            ],
            name="fk_production_task_blockers_dependency_scope",
            ondelete="RESTRICT",
        ),
        ForeignKeyConstraint(
            ["organization_id", "project_id"],
            ["projects.organization_id", "projects.id"],
            name="fk_production_task_blockers_project_scope",
            ondelete="RESTRICT",
        ),
        Index(
            "ix_production_task_blockers_task_status",
            "task_id",
            "status",
        ),
        Index(
            "ix_production_task_blockers_scope_status",
            "organization_id",
            "project_id",
            "status",
        ),
    )

    id: Mapped[UUID] = mapped_column(PostgreSQLUUID(as_uuid=True), primary_key=True, default=uuid4)
    organization_id: Mapped[UUID] = mapped_column(
        PostgreSQLUUID(as_uuid=True), nullable=False, default=DEFAULT_ORGANIZATION_ID
    )
    project_id: Mapped[UUID] = mapped_column(
        PostgreSQLUUID(as_uuid=True),
        nullable=False,
    )
    task_id: Mapped[UUID] = mapped_column(
        PostgreSQLUUID(as_uuid=True),
        nullable=False,
    )
    dependency_id: Mapped[UUID] = mapped_column(PostgreSQLUUID(as_uuid=True), nullable=False)
    blocker_type: Mapped[str] = mapped_column(String(30), nullable=False)
    blocked_by_task_id: Mapped[UUID | None] = mapped_column(PostgreSQLUUID(as_uuid=True))
    source_type: Mapped[str | None] = mapped_column(String(40))
    source_id: Mapped[UUID | None] = mapped_column(PostgreSQLUUID(as_uuid=True))
    source_version_id: Mapped[UUID | None] = mapped_column(PostgreSQLUUID(as_uuid=True))
    reason: Mapped[str] = mapped_column(String(500), nullable=False)
    status: Mapped[str] = mapped_column(String(20), nullable=False, default="ACTIVE")
    computed_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), nullable=False
    )
    released_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))


class ProductionTaskCheckpoint(Base):
    __tablename__ = "production_task_checkpoints"
    __table_args__ = (
        CheckConstraint("seq >= 1", name="ck_production_task_checkpoints_seq"),
        CheckConstraint(
            "checkpoint_schema_version >= 1",
            name="ck_production_task_checkpoints_schema",
        ),
        CheckConstraint(
            "pg_column_size(state) <= 16384",
            name="ck_production_task_checkpoints_size",
        ),
        CheckConstraint(
            "state_digest ~ '^[0-9a-f]{64}$'",
            name="ck_production_task_checkpoints_digest",
        ),
        UniqueConstraint(
            "attempt_id",
            "seq",
            name="uq_production_task_checkpoints_attempt_seq",
        ),
        UniqueConstraint(
            "organization_id",
            "project_id",
            "id",
            name="uq_production_task_checkpoints_scope_id",
        ),
        ForeignKeyConstraint(
            ["organization_id", "project_id", "task_id"],
            [
                "production_tasks.organization_id",
                "production_tasks.project_id",
                "production_tasks.id",
            ],
            name="fk_production_task_checkpoints_task_scope",
            ondelete="RESTRICT",
        ),
        ForeignKeyConstraint(
            ["organization_id", "project_id", "attempt_id"],
            [
                "production_task_attempts.organization_id",
                "production_task_attempts.project_id",
                "production_task_attempts.id",
            ],
            name="fk_production_task_checkpoints_attempt_scope",
            ondelete="RESTRICT",
        ),
        ForeignKeyConstraint(
            ["organization_id", "project_id"],
            ["projects.organization_id", "projects.id"],
            name="fk_production_task_checkpoints_project_scope",
            ondelete="RESTRICT",
        ),
        Index(
            "ix_production_task_checkpoints_attempt_seq",
            "attempt_id",
            "seq",
        ),
        Index(
            "ix_production_task_checkpoints_task_created",
            "task_id",
            "created_at",
        ),
    )

    id: Mapped[UUID] = mapped_column(PostgreSQLUUID(as_uuid=True), primary_key=True, default=uuid4)
    organization_id: Mapped[UUID] = mapped_column(
        PostgreSQLUUID(as_uuid=True), nullable=False, default=DEFAULT_ORGANIZATION_ID
    )
    project_id: Mapped[UUID] = mapped_column(
        PostgreSQLUUID(as_uuid=True),
        nullable=False,
    )
    task_id: Mapped[UUID] = mapped_column(
        PostgreSQLUUID(as_uuid=True),
        nullable=False,
    )
    attempt_id: Mapped[UUID] = mapped_column(
        PostgreSQLUUID(as_uuid=True),
        nullable=False,
    )
    seq: Mapped[int] = mapped_column(Integer(), nullable=False)
    phase: Mapped[str] = mapped_column(String(80), nullable=False)
    state: Mapped[dict[str, object]] = mapped_column(JSONB, nullable=False, default=dict)
    checkpoint_schema_version: Mapped[int] = mapped_column(Integer(), nullable=False, default=1)
    state_digest: Mapped[str] = mapped_column(String(64), nullable=False)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), nullable=False
    )


class AgentRunTaskLink(Base):
    __tablename__ = "agent_run_task_links"
    __table_args__ = (
        CheckConstraint(
            "relation_type IN ('CREATED', 'CONTROLS', 'REPORTED_BY')",
            name="ck_agent_run_task_links_relation",
        ),
        UniqueConstraint(
            "agent_run_id",
            "production_task_id",
            "relation_type",
            name="uq_agent_run_task_links_edge",
        ),
        ForeignKeyConstraint(
            ["organization_id", "project_id", "production_task_id"],
            [
                "production_tasks.organization_id",
                "production_tasks.project_id",
                "production_tasks.id",
            ],
            name="fk_agent_run_task_links_task_scope",
            ondelete="RESTRICT",
        ),
        ForeignKeyConstraint(
            ["organization_id", "project_id", "agent_run_id"],
            ["agent_runs.organization_id", "agent_runs.project_id", "agent_runs.id"],
            name="fk_agent_run_task_links_agent_run_scope",
            ondelete="RESTRICT",
        ),
        Index(
            "ix_agent_run_task_links_scope",
            "organization_id",
            "project_id",
        ),
    )

    id: Mapped[UUID] = mapped_column(PostgreSQLUUID(as_uuid=True), primary_key=True, default=uuid4)
    organization_id: Mapped[UUID] = mapped_column(
        PostgreSQLUUID(as_uuid=True), nullable=False, default=DEFAULT_ORGANIZATION_ID
    )
    project_id: Mapped[UUID] = mapped_column(
        PostgreSQLUUID(as_uuid=True),
        ForeignKey("projects.id", ondelete="RESTRICT"),
        nullable=False,
    )
    agent_run_id: Mapped[UUID] = mapped_column(
        PostgreSQLUUID(as_uuid=True),
        ForeignKey("agent_runs.id", ondelete="RESTRICT"),
        nullable=False,
    )
    production_task_id: Mapped[UUID] = mapped_column(
        PostgreSQLUUID(as_uuid=True),
        ForeignKey("production_tasks.id", ondelete="RESTRICT"),
        nullable=False,
    )
    relation_type: Mapped[str] = mapped_column(String(30), nullable=False)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), nullable=False
    )


# Imported last so every SQLAlchemy model participates in the shared metadata and the
# existing infrastructure import surface remains stable for application services.
from app.infrastructure.asset_models import (  # noqa: E402, F401
    AssetAlias,
    AssetMediaBinding,
    AssetVariant,
    AssetVariantVersion,
    AssetVersion,
    CharacterAssetVersionDetail,
    CharacterOutfit,
    CharacterOutfitVersion,
    CharacterState,
    CharacterStateOutfitLink,
    CharacterStateVersion,
    PropAssetVersionDetail,
    SceneAssetVersionDetail,
)
from app.infrastructure.completeness_models import (  # noqa: E402, F401
    ContinuityScanDraft,
    MotionComicPanelDialogue,
    MotionComicPanelLayer,
    MotionComicPanelMotion,
    OrganizationMembership,
    ProjectMembership,
    ProjectTypeConversionEvent,
    ScriptParseDraft,
    StructuredScriptRewriteDraft,
)
from app.infrastructure.media_generation_models import (  # noqa: E402, F401
    MediaGenerationAttempt,
    MediaGenerationEvent,
    MediaGenerationJob,
    MediaGenerationOutput,
    MediaProviderModel,
    MediaProviderUsage,
    ProjectImageModel,
)
from app.infrastructure.production_export_models import (  # noqa: E402, F401
    ProductionExport,
    ProductionExportItem,
    ProductionExportVersion,
)
from app.infrastructure.production_governance_models import (  # noqa: E402, F401
    ArtifactDependencyEdge,
    ArtifactInput,
    ArtifactMediaRef,
    ArtifactStaleEvent,
    ContinuityIssue,
    ContinuityIssueEvent,
    ContinuityIssueEvidenceRef,
    ProductionArtifact,
    ProductionArtifactVersion,
    ProductionVersionLock,
    ProductionVersionLockEvent,
    Prompt,
    PromptConstraint,
    PromptReferenceSlot,
    PromptVersion,
    ReviewDecision,
    ReviewEvidenceRef,
)
from app.infrastructure.production_storyboard_models import (  # noqa: E402, F401
    MotionComicSequence,
    MotionComicSequencePanel,
    MotionComicSequenceVersion,
    Scene,
    SceneAssetRef,
    SceneCharacterRef,
    ScenePropRef,
    SceneScriptLink,
    SceneVersion,
    Shot,
    ShotAssetRef,
    ShotContinuityRef,
    ShotScriptLineRef,
    ShotVersion,
    Storyboard,
    StoryboardPanel,
    StoryboardPanelMediaRef,
    StoryboardVersion,
    StoryEvent,
    StoryEventParticipant,
    StoryEventScriptLineRef,
    StoryEventVersion,
)
from app.infrastructure.professional_models import (  # noqa: E402, F401
    AnimationEvent,
    AnimationTimeline,
    AnimationTimelineVersion,
    AnimationTrack,
    AnimeCharacterAction,
    AnimeCharacterActionKeyframe,
    AnimeCharacterActionVersion,
    AnimeCharacterCostumeDesign,
    AnimeCharacterCostumeDesignVersion,
    AnimeCharacterDesign,
    AnimeCharacterDesignVersion,
    AnimeCharacterExpression,
    AnimeCharacterExpressionVersion,
    AnimeCharacterModelSheetVersion,
    AnimeCharacterModelSheetView,
    AnimeCharacterPose,
    AnimeCharacterPoseVersion,
    AnimeMediaBinding,
    AnimePropDesign,
    AnimePropDesignVersion,
    AnimeSceneDesign,
    AnimeSceneDesignVersion,
    AnimeSceneLayer,
    AnimeStyleBible,
    AnimeStyleBibleVersion,
    LiveActionCameraSetup,
    LiveActionCameraSetupVersion,
    LiveActionCharacterProfile,
    LiveActionCharacterProfileVersion,
    LiveActionMediaBinding,
    LiveActionPerformanceNote,
    LiveActionPerformanceNoteVersion,
    LiveActionSceneProfile,
    LiveActionSceneProfileVersion,
    LiveActionWardrobe,
    LiveActionWardrobeVersion,
    LiveActionWardrobeVersionOutfit,
    MotionComicPanel,
    MotionComicPanelCharacterRef,
    MotionComicPanelPropRef,
    MotionComicPanelSceneRef,
    MotionComicPanelVersion,
)
from app.infrastructure.story_models import (  # noqa: E402, F401
    CharacterBible,
    CharacterBibleVersion,
    CharacterRelationship,
    CharacterRelationshipVersion,
    EpisodeOutline,
    EpisodeOutlineCharacter,
    EpisodeOutlineSource,
    EpisodeOutlineVersion,
    ScriptBlock,
    ScriptLine,
    ScriptScene,
    SourceAnchor,
    SourceDocument,
    SourceVersion,
    StoryBible,
    StoryBibleVersion,
    StoryRuleItem,
    StructuredScript,
    StructuredScriptVersion,
)
from app.infrastructure.style_catalog_models import (  # noqa: E402, F401
    ProjectStyleSelection,
    StyleCatalogGenre,
    StyleCatalogMedia,
    StyleCatalogStyle,
    StyleCatalogVersion,
    StyleCatalogVersionGenre,
    StyleCatalogVersionTag,
)
from app.infrastructure.text_generation_models import (  # noqa: E402, F401
    TextGenerationDraft,
    TextGenerationDraftRevision,
)
from app.infrastructure.workspace_models import ProjectWorkspaceState  # noqa: E402, F401
