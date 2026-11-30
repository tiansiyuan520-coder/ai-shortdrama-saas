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
    UniqueConstraint,
    func,
)
from sqlalchemy.dialects.postgresql import UUID as PostgreSQLUUID
from sqlalchemy.orm import Mapped, mapped_column

from app.infrastructure.database_models import Base


class ExportScopedColumns:
    id: Mapped[UUID] = mapped_column(PostgreSQLUUID(as_uuid=True), primary_key=True, default=uuid4)
    organization_id: Mapped[UUID] = mapped_column(PostgreSQLUUID(as_uuid=True), nullable=False)
    project_id: Mapped[UUID] = mapped_column(
        PostgreSQLUUID(as_uuid=True),
        ForeignKey("projects.id", ondelete="RESTRICT"),
        nullable=False,
    )


class ProductionExport(Base, ExportScopedColumns):
    __tablename__ = "production_exports"
    __table_args__ = (
        CheckConstraint(
            "status IN ('ACTIVE', 'ARCHIVED')",
            name="ck_production_exports_status",
        ),
        CheckConstraint("revision >= 1", name="ck_production_exports_revision"),
        UniqueConstraint(
            "organization_id",
            "project_id",
            "id",
            name="uq_production_exports_scope_id",
        ),
        UniqueConstraint(
            "organization_id",
            "project_id",
            "name",
            name="uq_production_exports_project_name",
        ),
        ForeignKeyConstraint(
            ["organization_id", "project_id"],
            ["projects.organization_id", "projects.id"],
            name="fk_production_exports_project_scope",
            ondelete="RESTRICT",
        ),
        ForeignKeyConstraint(
            ["organization_id", "project_id", "id", "current_version_id"],
            [
                "production_export_versions.organization_id",
                "production_export_versions.project_id",
                "production_export_versions.export_id",
                "production_export_versions.id",
            ],
            name="fk_production_exports_current_version",
            ondelete="RESTRICT",
            use_alter=True,
            deferrable=True,
            initially="DEFERRED",
        ),
        Index(
            "ix_production_exports_project_created",
            "organization_id",
            "project_id",
            "created_at",
        ),
    )

    name: Mapped[str] = mapped_column(String(160), nullable=False)
    status: Mapped[str] = mapped_column(String(20), nullable=False, default="ACTIVE")
    revision: Mapped[int] = mapped_column(Integer(), nullable=False, default=1)
    current_version_id: Mapped[UUID | None] = mapped_column(PostgreSQLUUID(as_uuid=True))
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), nullable=False
    )
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        server_default=func.now(),
        onupdate=func.now(),
        nullable=False,
    )


class ProductionExportVersion(Base, ExportScopedColumns):
    __tablename__ = "production_export_versions"
    __table_args__ = (
        CheckConstraint("version_no >= 1", name="ck_production_export_versions_no"),
        CheckConstraint(
            "manifest_schema_version >= 1",
            name="ck_production_export_versions_manifest_schema",
        ),
        CheckConstraint(
            "item_count >= 1 AND item_count <= 1000",
            name="ck_production_export_versions_item_count",
        ),
        CheckConstraint(
            "total_bytes >= 0",
            name="ck_production_export_versions_total_bytes",
        ),
        CheckConstraint(
            "export_digest ~ '^[0-9a-f]{64}$'",
            name="ck_production_export_versions_export_digest",
        ),
        CheckConstraint(
            "basis_digest ~ '^[0-9a-f]{64}$'",
            name="ck_production_export_versions_basis_digest",
        ),
        CheckConstraint(
            "request_digest ~ '^[0-9a-f]{64}$'",
            name="ck_production_export_versions_request_digest",
        ),
        UniqueConstraint(
            "export_id",
            "version_no",
            name="uq_production_export_versions_export_no",
        ),
        UniqueConstraint(
            "project_id",
            "idempotency_key",
            name="uq_production_export_versions_project_idempotency",
        ),
        UniqueConstraint(
            "organization_id",
            "project_id",
            "export_id",
            "id",
            name="uq_production_export_versions_parent_id",
        ),
        UniqueConstraint(
            "organization_id",
            "project_id",
            "id",
            name="uq_production_export_versions_scope_id",
        ),
        ForeignKeyConstraint(
            ["organization_id", "project_id", "export_id"],
            [
                "production_exports.organization_id",
                "production_exports.project_id",
                "production_exports.id",
            ],
            name="fk_production_export_versions_export_scope",
            ondelete="RESTRICT",
        ),
        ForeignKeyConstraint(
            ["organization_id", "project_id", "zip_media_id"],
            ["media_assets.organization_id", "media_assets.project_id", "media_assets.id"],
            name="fk_production_export_versions_zip_media",
            ondelete="RESTRICT",
        ),
        Index(
            "ix_production_export_versions_export_created",
            "export_id",
            "created_at",
        ),
    )

    export_id: Mapped[UUID] = mapped_column(PostgreSQLUUID(as_uuid=True), nullable=False)
    version_no: Mapped[int] = mapped_column(Integer(), nullable=False)
    manifest_schema_version: Mapped[int] = mapped_column(Integer(), nullable=False, default=1)
    application_version: Mapped[str] = mapped_column(String(40), nullable=False)
    content_schema_version: Mapped[str] = mapped_column(String(80), nullable=False)
    export_digest: Mapped[str] = mapped_column(String(64), nullable=False)
    basis_digest: Mapped[str] = mapped_column(String(64), nullable=False)
    zip_media_id: Mapped[UUID] = mapped_column(PostgreSQLUUID(as_uuid=True), nullable=False)
    item_count: Mapped[int] = mapped_column(Integer(), nullable=False)
    total_bytes: Mapped[int] = mapped_column(Integer(), nullable=False)
    generated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)
    idempotency_key: Mapped[str] = mapped_column(String(120), nullable=False)
    request_digest: Mapped[str] = mapped_column(String(64), nullable=False)
    created_by: Mapped[str] = mapped_column(String(120), nullable=False)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), nullable=False
    )


class ProductionExportItem(Base, ExportScopedColumns):
    __tablename__ = "production_export_items"
    __table_args__ = (
        CheckConstraint("ordinal >= 0", name="ck_production_export_items_ordinal"),
        CheckConstraint("size_bytes >= 0", name="ck_production_export_items_size"),
        CheckConstraint(
            "char_length(sha256) = 64",
            name="ck_production_export_items_sha256",
        ),
        CheckConstraint(
            "source_content_digest ~ '^[0-9a-f]{64}$'",
            name="ck_production_export_items_source_digest",
        ),
        CheckConstraint(
            "source_type IN ("
            "'STRUCTURED_SCRIPT_VERSION', 'ASSET_VERSION', 'ASSET_VARIANT_VERSION', "
            "'CHARACTER_STATE_VERSION', 'CHARACTER_OUTFIT_VERSION', 'SCENE_VERSION', "
            "'SHOT_VERSION', 'STORYBOARD_VERSION', 'PROMPT_VERSION', "
            "'PRODUCTION_ARTIFACT_VERSION', 'MEDIA')",
            name="ck_production_export_items_source_type",
        ),
        CheckConstraint(
            "relative_path NOT LIKE '/%' AND relative_path NOT LIKE '%..%' "
            "AND relative_path NOT LIKE '%\\%'",
            name="ck_production_export_items_safe_path",
        ),
        UniqueConstraint(
            "export_version_id",
            "ordinal",
            name="uq_production_export_items_version_ordinal",
        ),
        UniqueConstraint(
            "export_version_id",
            "relative_path",
            name="uq_production_export_items_version_path",
        ),
        UniqueConstraint(
            "organization_id",
            "project_id",
            "id",
            name="uq_production_export_items_scope_id",
        ),
        ForeignKeyConstraint(
            ["organization_id", "project_id", "export_version_id"],
            [
                "production_export_versions.organization_id",
                "production_export_versions.project_id",
                "production_export_versions.id",
            ],
            name="fk_production_export_items_version_scope",
            ondelete="RESTRICT",
        ),
        ForeignKeyConstraint(
            ["organization_id", "project_id", "media_id"],
            ["media_assets.organization_id", "media_assets.project_id", "media_assets.id"],
            name="fk_production_export_items_media_scope",
            ondelete="RESTRICT",
        ),
        Index(
            "ix_production_export_items_version_ordinal",
            "export_version_id",
            "ordinal",
        ),
    )

    export_version_id: Mapped[UUID] = mapped_column(PostgreSQLUUID(as_uuid=True), nullable=False)
    ordinal: Mapped[int] = mapped_column(Integer(), nullable=False)
    relative_path: Mapped[str] = mapped_column(String(500), nullable=False)
    source_type: Mapped[str] = mapped_column(String(40), nullable=False)
    source_id: Mapped[UUID] = mapped_column(PostgreSQLUUID(as_uuid=True), nullable=False)
    source_version_id: Mapped[UUID] = mapped_column(PostgreSQLUUID(as_uuid=True), nullable=False)
    media_id: Mapped[UUID | None] = mapped_column(PostgreSQLUUID(as_uuid=True))
    source_content_digest: Mapped[str] = mapped_column(String(64), nullable=False)
    sha256: Mapped[str] = mapped_column(String(64), nullable=False)
    mime_type: Mapped[str] = mapped_column(String(160), nullable=False)
    size_bytes: Mapped[int] = mapped_column(Integer(), nullable=False)
