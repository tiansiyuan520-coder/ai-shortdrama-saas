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

from app.infrastructure.database_models import Base, TimestampMixin


class SourceDocument(Base, TimestampMixin):
    __tablename__ = "source_documents"
    __table_args__ = (
        CheckConstraint(
            "source_kind IN ('IDEA', 'PLAIN_TEXT', 'MARKDOWN')",
            name="ck_source_documents_kind",
        ),
        CheckConstraint(
            "status IN ('DRAFT', 'ACTIVE', 'ARCHIVED')",
            name="ck_source_documents_status",
        ),
        CheckConstraint("revision >= 1", name="ck_source_documents_revision"),
        UniqueConstraint(
            "organization_id", "project_id", "id", name="uq_source_documents_scope_id"
        ),
        ForeignKeyConstraint(
            ["organization_id", "project_id"],
            ["projects.organization_id", "projects.id"],
            name="fk_source_documents_project_scope",
            ondelete="RESTRICT",
        ),
        ForeignKeyConstraint(
            ["id", "current_version_id"],
            ["source_versions.source_document_id", "source_versions.id"],
            name="fk_source_documents_current_version",
            ondelete="RESTRICT",
            use_alter=True,
            deferrable=True,
            initially="DEFERRED",
        ),
        Index("ix_source_documents_project_updated", "organization_id", "project_id", "updated_at"),
    )

    id: Mapped[UUID] = mapped_column(PostgreSQLUUID(as_uuid=True), primary_key=True, default=uuid4)
    organization_id: Mapped[UUID] = mapped_column(PostgreSQLUUID(as_uuid=True), nullable=False)
    project_id: Mapped[UUID] = mapped_column(
        PostgreSQLUUID(as_uuid=True),
        ForeignKey("projects.id", ondelete="RESTRICT"),
        nullable=False,
    )
    title: Mapped[str] = mapped_column(String(180), nullable=False)
    source_kind: Mapped[str] = mapped_column(String(20), nullable=False)
    display_language: Mapped[str] = mapped_column(String(20), nullable=False, default="zh-CN")
    status: Mapped[str] = mapped_column(String(20), nullable=False, default="DRAFT")
    current_version_id: Mapped[UUID | None] = mapped_column(PostgreSQLUUID(as_uuid=True))
    revision: Mapped[int] = mapped_column(Integer(), nullable=False, default=1)


class SourceVersion(Base):
    __tablename__ = "source_versions"
    __table_args__ = (
        CheckConstraint(
            "source_kind IN ('IDEA', 'PLAIN_TEXT', 'MARKDOWN')",
            name="ck_source_versions_kind",
        ),
        CheckConstraint(
            "parse_outcome IN ('PARSED', 'EMPTY', 'FAILED')",
            name="ck_source_versions_parse_outcome",
        ),
        CheckConstraint(
            "octet_length(text_content) <= 10485760",
            name="ck_source_versions_text_size",
        ),
        UniqueConstraint(
            "source_document_id",
            "version_no",
            name="uq_source_versions_document_number",
        ),
        UniqueConstraint(
            "source_document_id",
            "id",
            name="uq_source_versions_document_id",
        ),
        UniqueConstraint("organization_id", "project_id", "id", name="uq_source_versions_scope_id"),
        ForeignKeyConstraint(
            ["organization_id", "project_id"],
            ["projects.organization_id", "projects.id"],
            name="fk_source_versions_project_scope",
            ondelete="RESTRICT",
        ),
        ForeignKeyConstraint(
            ["organization_id", "project_id", "source_document_id"],
            [
                "source_documents.organization_id",
                "source_documents.project_id",
                "source_documents.id",
            ],
            name="fk_source_versions_document_scope",
            ondelete="RESTRICT",
        ),
        Index(
            "ix_source_versions_document_number",
            "source_document_id",
            "version_no",
        ),
    )

    id: Mapped[UUID] = mapped_column(PostgreSQLUUID(as_uuid=True), primary_key=True, default=uuid4)
    organization_id: Mapped[UUID] = mapped_column(PostgreSQLUUID(as_uuid=True), nullable=False)
    project_id: Mapped[UUID] = mapped_column(
        PostgreSQLUUID(as_uuid=True),
        ForeignKey("projects.id", ondelete="RESTRICT"),
        nullable=False,
    )
    source_document_id: Mapped[UUID] = mapped_column(
        PostgreSQLUUID(as_uuid=True),
        ForeignKey("source_documents.id", ondelete="RESTRICT"),
        nullable=False,
    )
    version_no: Mapped[int] = mapped_column(Integer(), nullable=False)
    title: Mapped[str] = mapped_column(String(180), nullable=False)
    source_kind: Mapped[str] = mapped_column(String(20), nullable=False)
    format: Mapped[str] = mapped_column(String(20), nullable=False)
    encoding: Mapped[str] = mapped_column(String(20), nullable=False, default="UTF-8")
    normalizer_version: Mapped[str] = mapped_column(
        String(40), nullable=False, default="source-nfc-lf-v1"
    )
    parser_version: Mapped[str] = mapped_column(String(40), nullable=False, default="paragraphs-v1")
    text_content: Mapped[str] = mapped_column(Text(), nullable=False)
    content_digest: Mapped[str] = mapped_column(String(64), nullable=False)
    parse_outcome: Mapped[str] = mapped_column(String(20), nullable=False, default="PARSED")
    warning_summary: Mapped[str] = mapped_column(Text(), nullable=False, default="")
    error_summary: Mapped[str] = mapped_column(Text(), nullable=False, default="")
    created_by: Mapped[str] = mapped_column(String(120), nullable=False, default="development-user")
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), nullable=False
    )


class SourceAnchor(Base):
    __tablename__ = "source_anchors"
    __table_args__ = (
        CheckConstraint("paragraph_index >= 0", name="ck_source_anchors_index"),
        CheckConstraint(
            "start_codepoint >= 0 AND end_codepoint > start_codepoint",
            name="ck_source_anchors_range",
        ),
        CheckConstraint(
            "validation_status IN ('VALID', 'INVALID')",
            name="ck_source_anchors_status",
        ),
        CheckConstraint("octet_length(snippet) <= 4000", name="ck_source_anchors_snippet_size"),
        UniqueConstraint(
            "source_version_id",
            "paragraph_index",
            name="uq_source_anchors_version_paragraph",
        ),
        ForeignKeyConstraint(
            ["organization_id", "project_id"],
            ["projects.organization_id", "projects.id"],
            name="fk_source_anchors_project_scope",
            ondelete="RESTRICT",
        ),
        ForeignKeyConstraint(
            ["organization_id", "project_id", "source_version_id"],
            [
                "source_versions.organization_id",
                "source_versions.project_id",
                "source_versions.id",
            ],
            name="fk_source_anchors_version_scope",
            ondelete="RESTRICT",
        ),
        Index(
            "ix_source_anchors_version_range",
            "source_version_id",
            "start_codepoint",
            "end_codepoint",
        ),
    )

    id: Mapped[UUID] = mapped_column(PostgreSQLUUID(as_uuid=True), primary_key=True, default=uuid4)
    organization_id: Mapped[UUID] = mapped_column(PostgreSQLUUID(as_uuid=True), nullable=False)
    project_id: Mapped[UUID] = mapped_column(
        PostgreSQLUUID(as_uuid=True),
        ForeignKey("projects.id", ondelete="RESTRICT"),
        nullable=False,
    )
    source_version_id: Mapped[UUID] = mapped_column(
        PostgreSQLUUID(as_uuid=True),
        ForeignKey("source_versions.id", ondelete="RESTRICT"),
        nullable=False,
    )
    paragraph_index: Mapped[int] = mapped_column(Integer(), nullable=False)
    paragraph_path: Mapped[str] = mapped_column(String(80), nullable=False)
    start_codepoint: Mapped[int] = mapped_column(Integer(), nullable=False)
    end_codepoint: Mapped[int] = mapped_column(Integer(), nullable=False)
    snippet: Mapped[str] = mapped_column(Text(), nullable=False)
    anchor_digest: Mapped[str] = mapped_column(String(64), nullable=False)
    prefix_hash: Mapped[str] = mapped_column(String(64), nullable=False)
    suffix_hash: Mapped[str] = mapped_column(String(64), nullable=False)
    validation_status: Mapped[str] = mapped_column(String(20), nullable=False, default="VALID")
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), nullable=False
    )


class StoryBible(Base, TimestampMixin):
    __tablename__ = "story_bibles"
    __table_args__ = (
        CheckConstraint("revision >= 1", name="ck_story_bibles_revision"),
        CheckConstraint(
            "status IN ('DRAFT', 'ACTIVE', 'ARCHIVED')",
            name="ck_story_bibles_status",
        ),
        UniqueConstraint("project_id", name="uq_story_bibles_project"),
        UniqueConstraint("organization_id", "project_id", "id", name="uq_story_bibles_scope_id"),
        ForeignKeyConstraint(
            ["organization_id", "project_id"],
            ["projects.organization_id", "projects.id"],
            name="fk_story_bibles_project_scope",
            ondelete="RESTRICT",
        ),
        ForeignKeyConstraint(
            ["id", "current_version_id"],
            ["story_bible_versions.story_bible_id", "story_bible_versions.id"],
            name="fk_story_bibles_current_version",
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
    current_version_id: Mapped[UUID | None] = mapped_column(PostgreSQLUUID(as_uuid=True))
    revision: Mapped[int] = mapped_column(Integer(), nullable=False, default=1)
    status: Mapped[str] = mapped_column(String(20), nullable=False, default="DRAFT")


class StoryBibleVersion(Base):
    __tablename__ = "story_bible_versions"
    __table_args__ = (
        UniqueConstraint(
            "story_bible_id",
            "version_no",
            name="uq_story_bible_versions_number",
        ),
        UniqueConstraint("story_bible_id", "id", name="uq_story_bible_versions_parent_id"),
        UniqueConstraint(
            "organization_id",
            "project_id",
            "id",
            name="uq_story_bible_versions_scope_id",
        ),
        ForeignKeyConstraint(
            ["organization_id", "project_id"],
            ["projects.organization_id", "projects.id"],
            name="fk_story_bible_versions_project_scope",
            ondelete="RESTRICT",
        ),
        ForeignKeyConstraint(
            ["organization_id", "project_id", "story_bible_id"],
            [
                "story_bibles.organization_id",
                "story_bibles.project_id",
                "story_bibles.id",
            ],
            name="fk_story_bible_versions_parent_scope",
            ondelete="RESTRICT",
        ),
        ForeignKeyConstraint(
            ["organization_id", "project_id", "source_version_id"],
            [
                "source_versions.organization_id",
                "source_versions.project_id",
                "source_versions.id",
            ],
            name="fk_story_bible_versions_source_scope",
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
    story_bible_id: Mapped[UUID] = mapped_column(
        PostgreSQLUUID(as_uuid=True),
        ForeignKey("story_bibles.id", ondelete="RESTRICT"),
        nullable=False,
    )
    version_no: Mapped[int] = mapped_column(Integer(), nullable=False)
    premise: Mapped[str] = mapped_column(Text(), nullable=False, default="")
    theme: Mapped[str] = mapped_column(Text(), nullable=False, default="")
    logline: Mapped[str] = mapped_column(Text(), nullable=False, default="")
    worldview: Mapped[str] = mapped_column(Text(), nullable=False, default="")
    core_conflict: Mapped[str] = mapped_column(Text(), nullable=False, default="")
    narrative_voice: Mapped[str] = mapped_column(Text(), nullable=False, default="")
    tone: Mapped[str] = mapped_column(Text(), nullable=False, default="")
    visual_premise: Mapped[str] = mapped_column(Text(), nullable=False, default="")
    source_version_id: Mapped[UUID | None] = mapped_column(PostgreSQLUUID(as_uuid=True))
    content_digest: Mapped[str] = mapped_column(String(64), nullable=False)
    basis_digest: Mapped[str] = mapped_column(String(64), nullable=False)
    created_by: Mapped[str] = mapped_column(String(120), nullable=False, default="development-user")
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), nullable=False
    )


class StoryRuleItem(Base):
    __tablename__ = "story_rule_items"
    __table_args__ = (
        CheckConstraint(
            "rule_type IN ('WORLD', 'NARRATIVE', 'TONE', 'CONTINUITY', 'LEGAL')",
            name="ck_story_rule_items_type",
        ),
        CheckConstraint("ordinal >= 0", name="ck_story_rule_items_ordinal"),
        UniqueConstraint(
            "story_bible_version_id",
            "ordinal",
            name="uq_story_rule_items_version_ordinal",
        ),
        ForeignKeyConstraint(
            ["organization_id", "project_id"],
            ["projects.organization_id", "projects.id"],
            name="fk_story_rule_items_project_scope",
            ondelete="RESTRICT",
        ),
        ForeignKeyConstraint(
            ["organization_id", "project_id", "story_bible_version_id"],
            [
                "story_bible_versions.organization_id",
                "story_bible_versions.project_id",
                "story_bible_versions.id",
            ],
            name="fk_story_rule_items_version_scope",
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
    story_bible_version_id: Mapped[UUID] = mapped_column(
        PostgreSQLUUID(as_uuid=True),
        ForeignKey("story_bible_versions.id", ondelete="RESTRICT"),
        nullable=False,
    )
    rule_type: Mapped[str] = mapped_column(String(20), nullable=False)
    ordinal: Mapped[int] = mapped_column(Integer(), nullable=False)
    text: Mapped[str] = mapped_column(Text(), nullable=False)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), nullable=False
    )


class CharacterBible(Base, TimestampMixin):
    __tablename__ = "character_bibles"
    __table_args__ = (
        CheckConstraint("revision >= 1", name="ck_character_bibles_revision"),
        CheckConstraint(
            "status IN ('DRAFT', 'ACTIVE', 'ARCHIVED')",
            name="ck_character_bibles_status",
        ),
        UniqueConstraint(
            "project_id",
            "asset_id",
            name="uq_character_bibles_project_asset",
        ),
        UniqueConstraint(
            "organization_id",
            "project_id",
            "id",
            name="uq_character_bibles_scope_id",
        ),
        ForeignKeyConstraint(
            ["organization_id", "project_id"],
            ["projects.organization_id", "projects.id"],
            name="fk_character_bibles_project_scope",
            ondelete="RESTRICT",
        ),
        ForeignKeyConstraint(
            ["organization_id", "project_id", "asset_id"],
            ["assets.organization_id", "assets.project_id", "assets.id"],
            name="fk_character_bibles_asset_scope",
            ondelete="RESTRICT",
        ),
        ForeignKeyConstraint(
            ["id", "current_version_id"],
            ["character_bible_versions.character_bible_id", "character_bible_versions.id"],
            name="fk_character_bibles_current_version",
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
    asset_id: Mapped[UUID] = mapped_column(
        PostgreSQLUUID(as_uuid=True),
        ForeignKey("assets.id", ondelete="RESTRICT"),
        nullable=False,
    )
    current_version_id: Mapped[UUID | None] = mapped_column(PostgreSQLUUID(as_uuid=True))
    revision: Mapped[int] = mapped_column(Integer(), nullable=False, default=1)
    status: Mapped[str] = mapped_column(String(20), nullable=False, default="DRAFT")


class CharacterBibleVersion(Base):
    __tablename__ = "character_bible_versions"
    __table_args__ = (
        UniqueConstraint(
            "character_bible_id",
            "version_no",
            name="uq_character_bible_versions_number",
        ),
        UniqueConstraint(
            "character_bible_id",
            "id",
            name="uq_character_bible_versions_parent_id",
        ),
        UniqueConstraint(
            "organization_id",
            "project_id",
            "id",
            name="uq_character_bible_versions_scope_id",
        ),
        ForeignKeyConstraint(
            ["organization_id", "project_id"],
            ["projects.organization_id", "projects.id"],
            name="fk_character_bible_versions_project_scope",
            ondelete="RESTRICT",
        ),
        ForeignKeyConstraint(
            ["organization_id", "project_id", "character_bible_id"],
            [
                "character_bibles.organization_id",
                "character_bibles.project_id",
                "character_bibles.id",
            ],
            name="fk_character_bible_versions_parent_scope",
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
    character_bible_id: Mapped[UUID] = mapped_column(
        PostgreSQLUUID(as_uuid=True),
        ForeignKey("character_bibles.id", ondelete="RESTRICT"),
        nullable=False,
    )
    version_no: Mapped[int] = mapped_column(Integer(), nullable=False)
    role_function: Mapped[str] = mapped_column(Text(), nullable=False, default="")
    public_identity: Mapped[str] = mapped_column(Text(), nullable=False, default="")
    private_identity: Mapped[str] = mapped_column(Text(), nullable=False, default="")
    age_context: Mapped[str] = mapped_column(Text(), nullable=False, default="")
    goal: Mapped[str] = mapped_column(Text(), nullable=False, default="")
    motivation: Mapped[str] = mapped_column(Text(), nullable=False, default="")
    flaw: Mapped[str] = mapped_column(Text(), nullable=False, default="")
    growth_arc: Mapped[str] = mapped_column(Text(), nullable=False, default="")
    key_experience: Mapped[str] = mapped_column(Text(), nullable=False, default="")
    secret: Mapped[str] = mapped_column(Text(), nullable=False, default="")
    knowledge_rule: Mapped[str] = mapped_column(Text(), nullable=False, default="")
    restriction_rule: Mapped[str] = mapped_column(Text(), nullable=False, default="")
    content_digest: Mapped[str] = mapped_column(String(64), nullable=False)
    basis_digest: Mapped[str] = mapped_column(String(64), nullable=False)
    created_by: Mapped[str] = mapped_column(String(120), nullable=False, default="development-user")
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), nullable=False
    )


class CharacterRelationship(Base, TimestampMixin):
    __tablename__ = "character_relationships"
    __table_args__ = (
        CheckConstraint(
            "direction_type IN ('DIRECTED', 'BIDIRECTIONAL')",
            name="ck_character_relationships_direction",
        ),
        CheckConstraint(
            "status IN ('DRAFT', 'ACTIVE', 'ARCHIVED')",
            name="ck_character_relationships_status",
        ),
        CheckConstraint("revision >= 1", name="ck_character_relationships_revision"),
        CheckConstraint(
            "from_character_asset_id <> to_character_asset_id",
            name="ck_character_relationships_no_self",
        ),
        UniqueConstraint(
            "project_id",
            "relation_key",
            name="uq_character_relationships_project_key",
        ),
        UniqueConstraint(
            "organization_id",
            "project_id",
            "id",
            name="uq_character_relationships_scope_id",
        ),
        ForeignKeyConstraint(
            ["organization_id", "project_id"],
            ["projects.organization_id", "projects.id"],
            name="fk_character_relationships_project_scope",
            ondelete="RESTRICT",
        ),
        ForeignKeyConstraint(
            ["organization_id", "project_id", "from_character_asset_id"],
            ["assets.organization_id", "assets.project_id", "assets.id"],
            name="fk_character_relationships_from_scope",
            ondelete="RESTRICT",
        ),
        ForeignKeyConstraint(
            ["organization_id", "project_id", "to_character_asset_id"],
            ["assets.organization_id", "assets.project_id", "assets.id"],
            name="fk_character_relationships_to_scope",
            ondelete="RESTRICT",
        ),
        ForeignKeyConstraint(
            ["id", "current_version_id"],
            [
                "character_relationship_versions.character_relationship_id",
                "character_relationship_versions.id",
            ],
            name="fk_character_relationships_current_version",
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
    from_character_asset_id: Mapped[UUID] = mapped_column(
        PostgreSQLUUID(as_uuid=True),
        ForeignKey("assets.id", ondelete="RESTRICT"),
        nullable=False,
    )
    to_character_asset_id: Mapped[UUID] = mapped_column(
        PostgreSQLUUID(as_uuid=True),
        ForeignKey("assets.id", ondelete="RESTRICT"),
        nullable=False,
    )
    relation_key: Mapped[str] = mapped_column(String(80), nullable=False)
    direction_type: Mapped[str] = mapped_column(String(20), nullable=False)
    current_version_id: Mapped[UUID | None] = mapped_column(PostgreSQLUUID(as_uuid=True))
    revision: Mapped[int] = mapped_column(Integer(), nullable=False, default=1)
    status: Mapped[str] = mapped_column(String(20), nullable=False, default="DRAFT")


class CharacterRelationshipVersion(Base):
    __tablename__ = "character_relationship_versions"
    __table_args__ = (
        UniqueConstraint(
            "character_relationship_id",
            "version_no",
            name="uq_character_relationship_versions_number",
        ),
        UniqueConstraint(
            "character_relationship_id",
            "id",
            name="uq_character_relationship_versions_parent_id",
        ),
        UniqueConstraint(
            "organization_id",
            "project_id",
            "id",
            name="uq_character_relationship_versions_scope_id",
        ),
        CheckConstraint(
            "intensity >= 0 AND intensity <= 100",
            name="ck_character_relationship_versions_intensity",
        ),
        ForeignKeyConstraint(
            ["organization_id", "project_id"],
            ["projects.organization_id", "projects.id"],
            name="fk_character_relationship_versions_project_scope",
            ondelete="RESTRICT",
        ),
        ForeignKeyConstraint(
            ["organization_id", "project_id", "character_relationship_id"],
            [
                "character_relationships.organization_id",
                "character_relationships.project_id",
                "character_relationships.id",
            ],
            name="fk_character_relationship_versions_parent_scope",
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
    character_relationship_id: Mapped[UUID] = mapped_column(
        PostgreSQLUUID(as_uuid=True),
        ForeignKey("character_relationships.id", ondelete="RESTRICT"),
        nullable=False,
    )
    version_no: Mapped[int] = mapped_column(Integer(), nullable=False)
    relation_type: Mapped[str] = mapped_column(String(120), nullable=False)
    summary: Mapped[str] = mapped_column(Text(), nullable=False, default="")
    public_summary: Mapped[str] = mapped_column(Text(), nullable=False, default="")
    private_truth: Mapped[str] = mapped_column(Text(), nullable=False, default="")
    intensity: Mapped[int] = mapped_column(Integer(), nullable=False, default=50)
    start_event_ref: Mapped[str] = mapped_column(Text(), nullable=False, default="")
    end_event_ref: Mapped[str] = mapped_column(Text(), nullable=False, default="")
    content_digest: Mapped[str] = mapped_column(String(64), nullable=False)
    created_by: Mapped[str] = mapped_column(String(120), nullable=False, default="development-user")
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), nullable=False
    )


class EpisodeOutline(Base, TimestampMixin):
    __tablename__ = "episode_outlines"
    __table_args__ = (
        CheckConstraint("revision >= 1", name="ck_episode_outlines_revision"),
        CheckConstraint(
            "status IN ('DRAFT', 'ACTIVE', 'ARCHIVED')",
            name="ck_episode_outlines_status",
        ),
        UniqueConstraint("episode_id", name="uq_episode_outlines_episode"),
        UniqueConstraint(
            "organization_id", "project_id", "id", name="uq_episode_outlines_scope_id"
        ),
        ForeignKeyConstraint(
            ["organization_id", "project_id"],
            ["projects.organization_id", "projects.id"],
            name="fk_episode_outlines_project_scope",
            ondelete="RESTRICT",
        ),
        ForeignKeyConstraint(
            ["organization_id", "project_id", "episode_id"],
            ["episodes.organization_id", "episodes.project_id", "episodes.id"],
            name="fk_episode_outlines_episode_scope",
            ondelete="RESTRICT",
        ),
        ForeignKeyConstraint(
            ["id", "current_version_id"],
            ["episode_outline_versions.episode_outline_id", "episode_outline_versions.id"],
            name="fk_episode_outlines_current_version",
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
    episode_id: Mapped[UUID] = mapped_column(
        PostgreSQLUUID(as_uuid=True),
        ForeignKey("episodes.id", ondelete="RESTRICT"),
        nullable=False,
    )
    current_version_id: Mapped[UUID | None] = mapped_column(PostgreSQLUUID(as_uuid=True))
    revision: Mapped[int] = mapped_column(Integer(), nullable=False, default=1)
    status: Mapped[str] = mapped_column(String(20), nullable=False, default="DRAFT")


class EpisodeOutlineVersion(Base):
    __tablename__ = "episode_outline_versions"
    __table_args__ = (
        UniqueConstraint(
            "episode_outline_id",
            "version_no",
            name="uq_episode_outline_versions_number",
        ),
        UniqueConstraint(
            "episode_outline_id",
            "id",
            name="uq_episode_outline_versions_parent_id",
        ),
        UniqueConstraint(
            "organization_id",
            "project_id",
            "id",
            name="uq_episode_outline_versions_scope_id",
        ),
        CheckConstraint(
            "target_duration_seconds IS NULL OR target_duration_seconds > 0",
            name="ck_episode_outline_versions_duration",
        ),
        ForeignKeyConstraint(
            ["organization_id", "project_id"],
            ["projects.organization_id", "projects.id"],
            name="fk_episode_outline_versions_project_scope",
            ondelete="RESTRICT",
        ),
        ForeignKeyConstraint(
            ["organization_id", "project_id", "episode_outline_id"],
            [
                "episode_outlines.organization_id",
                "episode_outlines.project_id",
                "episode_outlines.id",
            ],
            name="fk_episode_outline_versions_parent_scope",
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
    episode_outline_id: Mapped[UUID] = mapped_column(
        PostgreSQLUUID(as_uuid=True),
        ForeignKey("episode_outlines.id", ondelete="RESTRICT"),
        nullable=False,
    )
    version_no: Mapped[int] = mapped_column(Integer(), nullable=False)
    title: Mapped[str] = mapped_column(String(180), nullable=False)
    hook: Mapped[str] = mapped_column(Text(), nullable=False, default="")
    summary: Mapped[str] = mapped_column(Text(), nullable=False, default="")
    core_event: Mapped[str] = mapped_column(Text(), nullable=False, default="")
    conflict: Mapped[str] = mapped_column(Text(), nullable=False, default="")
    climax: Mapped[str] = mapped_column(Text(), nullable=False, default="")
    ending_hook: Mapped[str] = mapped_column(Text(), nullable=False, default="")
    target_duration_seconds: Mapped[int | None] = mapped_column(Integer())
    content_digest: Mapped[str] = mapped_column(String(64), nullable=False)
    basis_digest: Mapped[str] = mapped_column(String(64), nullable=False)
    created_by: Mapped[str] = mapped_column(String(120), nullable=False, default="development-user")
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), nullable=False
    )


class EpisodeOutlineCharacter(Base):
    __tablename__ = "episode_outline_characters"
    __table_args__ = (
        CheckConstraint("ordinal >= 0", name="ck_episode_outline_characters_ordinal"),
        UniqueConstraint(
            "episode_outline_version_id",
            "character_asset_id",
            name="uq_episode_outline_characters_asset",
        ),
        UniqueConstraint(
            "episode_outline_version_id",
            "ordinal",
            name="uq_episode_outline_characters_ordinal",
        ),
        ForeignKeyConstraint(
            ["organization_id", "project_id"],
            ["projects.organization_id", "projects.id"],
            name="fk_episode_outline_characters_project_scope",
            ondelete="RESTRICT",
        ),
        ForeignKeyConstraint(
            ["organization_id", "project_id", "episode_outline_version_id"],
            [
                "episode_outline_versions.organization_id",
                "episode_outline_versions.project_id",
                "episode_outline_versions.id",
            ],
            name="fk_episode_outline_characters_version_scope",
            ondelete="RESTRICT",
        ),
        ForeignKeyConstraint(
            ["organization_id", "project_id", "character_asset_id"],
            ["assets.organization_id", "assets.project_id", "assets.id"],
            name="fk_episode_outline_characters_asset_scope",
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
    episode_outline_version_id: Mapped[UUID] = mapped_column(
        PostgreSQLUUID(as_uuid=True),
        ForeignKey("episode_outline_versions.id", ondelete="RESTRICT"),
        nullable=False,
    )
    character_asset_id: Mapped[UUID] = mapped_column(
        PostgreSQLUUID(as_uuid=True),
        ForeignKey("assets.id", ondelete="RESTRICT"),
        nullable=False,
    )
    role_in_episode: Mapped[str] = mapped_column(String(120), nullable=False, default="")
    ordinal: Mapped[int] = mapped_column(Integer(), nullable=False)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), nullable=False
    )


class EpisodeOutlineSource(Base):
    __tablename__ = "episode_outline_sources"
    __table_args__ = (
        CheckConstraint("ordinal >= 0", name="ck_episode_outline_sources_ordinal"),
        CheckConstraint(
            "start_codepoint >= 0 AND end_codepoint > start_codepoint",
            name="ck_episode_outline_sources_range",
        ),
        UniqueConstraint(
            "episode_outline_version_id",
            "ordinal",
            name="uq_episode_outline_sources_ordinal",
        ),
        ForeignKeyConstraint(
            ["organization_id", "project_id"],
            ["projects.organization_id", "projects.id"],
            name="fk_episode_outline_sources_project_scope",
            ondelete="RESTRICT",
        ),
        ForeignKeyConstraint(
            ["organization_id", "project_id", "episode_outline_version_id"],
            [
                "episode_outline_versions.organization_id",
                "episode_outline_versions.project_id",
                "episode_outline_versions.id",
            ],
            name="fk_episode_outline_sources_version_scope",
            ondelete="RESTRICT",
        ),
        ForeignKeyConstraint(
            ["organization_id", "project_id", "source_version_id"],
            [
                "source_versions.organization_id",
                "source_versions.project_id",
                "source_versions.id",
            ],
            name="fk_episode_outline_sources_source_scope",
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
    episode_outline_version_id: Mapped[UUID] = mapped_column(
        PostgreSQLUUID(as_uuid=True),
        ForeignKey("episode_outline_versions.id", ondelete="RESTRICT"),
        nullable=False,
    )
    source_version_id: Mapped[UUID] = mapped_column(
        PostgreSQLUUID(as_uuid=True),
        ForeignKey("source_versions.id", ondelete="RESTRICT"),
        nullable=False,
    )
    start_codepoint: Mapped[int] = mapped_column(Integer(), nullable=False)
    end_codepoint: Mapped[int] = mapped_column(Integer(), nullable=False)
    anchor_digest: Mapped[str] = mapped_column(String(64), nullable=False)
    ordinal: Mapped[int] = mapped_column(Integer(), nullable=False)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), nullable=False
    )


class StructuredScript(Base, TimestampMixin):
    __tablename__ = "structured_scripts"
    __table_args__ = (
        CheckConstraint("revision >= 1", name="ck_structured_scripts_revision"),
        CheckConstraint(
            "status IN ('DRAFT', 'ACTIVE', 'ARCHIVED')",
            name="ck_structured_scripts_status",
        ),
        UniqueConstraint("episode_id", name="uq_structured_scripts_episode"),
        UniqueConstraint(
            "organization_id",
            "project_id",
            "id",
            name="uq_structured_scripts_scope_id",
        ),
        ForeignKeyConstraint(
            ["organization_id", "project_id"],
            ["projects.organization_id", "projects.id"],
            name="fk_structured_scripts_project_scope",
            ondelete="RESTRICT",
        ),
        ForeignKeyConstraint(
            ["organization_id", "project_id", "episode_id"],
            ["episodes.organization_id", "episodes.project_id", "episodes.id"],
            name="fk_structured_scripts_episode_scope",
            ondelete="RESTRICT",
        ),
        ForeignKeyConstraint(
            ["organization_id", "project_id", "legacy_script_id"],
            ["scripts.organization_id", "scripts.project_id", "scripts.id"],
            name="fk_structured_scripts_legacy_script_scope",
            ondelete="RESTRICT",
        ),
        ForeignKeyConstraint(
            ["id", "current_version_id"],
            [
                "structured_script_versions.structured_script_id",
                "structured_script_versions.id",
            ],
            name="fk_structured_scripts_current_version",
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
    episode_id: Mapped[UUID] = mapped_column(
        PostgreSQLUUID(as_uuid=True),
        ForeignKey("episodes.id", ondelete="RESTRICT"),
        nullable=False,
    )
    legacy_script_id: Mapped[UUID | None] = mapped_column(
        PostgreSQLUUID(as_uuid=True),
        ForeignKey("scripts.id", ondelete="RESTRICT"),
    )
    current_version_id: Mapped[UUID | None] = mapped_column(PostgreSQLUUID(as_uuid=True))
    revision: Mapped[int] = mapped_column(Integer(), nullable=False, default=1)
    status: Mapped[str] = mapped_column(String(20), nullable=False, default="DRAFT")


class StructuredScriptVersion(Base):
    __tablename__ = "structured_script_versions"
    __table_args__ = (
        CheckConstraint(
            "format_tier IN ('PLAIN_TEXT', 'STRUCTURED')",
            name="ck_structured_script_versions_tier",
        ),
        CheckConstraint("schema_version >= 1", name="ck_structured_script_versions_schema"),
        UniqueConstraint(
            "structured_script_id",
            "version_no",
            name="uq_structured_script_versions_number",
        ),
        UniqueConstraint(
            "structured_script_id",
            "id",
            name="uq_structured_script_versions_parent_id",
        ),
        UniqueConstraint(
            "organization_id",
            "project_id",
            "id",
            name="uq_structured_script_versions_scope_id",
        ),
        ForeignKeyConstraint(
            ["organization_id", "project_id"],
            ["projects.organization_id", "projects.id"],
            name="fk_structured_script_versions_project_scope",
            ondelete="RESTRICT",
        ),
        ForeignKeyConstraint(
            ["organization_id", "project_id", "structured_script_id"],
            [
                "structured_scripts.organization_id",
                "structured_scripts.project_id",
                "structured_scripts.id",
            ],
            name="fk_structured_script_versions_parent_scope",
            ondelete="RESTRICT",
        ),
        ForeignKeyConstraint(
            ["organization_id", "project_id", "episode_id"],
            ["episodes.organization_id", "episodes.project_id", "episodes.id"],
            name="fk_structured_script_versions_episode_scope",
            ondelete="RESTRICT",
        ),
        ForeignKeyConstraint(
            ["organization_id", "project_id", "legacy_script_id"],
            ["scripts.organization_id", "scripts.project_id", "scripts.id"],
            name="fk_structured_script_versions_legacy_scope",
            ondelete="RESTRICT",
        ),
        ForeignKeyConstraint(
            ["organization_id", "project_id", "source_version_id"],
            [
                "source_versions.organization_id",
                "source_versions.project_id",
                "source_versions.id",
            ],
            name="fk_structured_script_versions_source_scope",
            ondelete="RESTRICT",
        ),
        ForeignKeyConstraint(
            ["organization_id", "project_id", "outline_version_id"],
            [
                "episode_outline_versions.organization_id",
                "episode_outline_versions.project_id",
                "episode_outline_versions.id",
            ],
            name="fk_structured_script_versions_outline_scope",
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
    structured_script_id: Mapped[UUID] = mapped_column(
        PostgreSQLUUID(as_uuid=True),
        ForeignKey("structured_scripts.id", ondelete="RESTRICT"),
        nullable=False,
    )
    episode_id: Mapped[UUID] = mapped_column(
        PostgreSQLUUID(as_uuid=True),
        ForeignKey("episodes.id", ondelete="RESTRICT"),
        nullable=False,
    )
    version_no: Mapped[int] = mapped_column(Integer(), nullable=False)
    legacy_script_id: Mapped[UUID | None] = mapped_column(PostgreSQLUUID(as_uuid=True))
    legacy_script_revision_no: Mapped[int | None] = mapped_column(Integer())
    format_tier: Mapped[str] = mapped_column(String(20), nullable=False)
    source_version_id: Mapped[UUID | None] = mapped_column(PostgreSQLUUID(as_uuid=True))
    outline_version_id: Mapped[UUID | None] = mapped_column(PostgreSQLUUID(as_uuid=True))
    schema_version: Mapped[int] = mapped_column(Integer(), nullable=False, default=1)
    content_digest: Mapped[str] = mapped_column(String(64), nullable=False)
    basis_digest: Mapped[str] = mapped_column(String(64), nullable=False)
    created_by: Mapped[str] = mapped_column(String(120), nullable=False, default="development-user")
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), nullable=False
    )


class ScriptScene(Base):
    __tablename__ = "script_scenes"
    __table_args__ = (
        CheckConstraint("scene_order >= 0", name="ck_script_scenes_order"),
        CheckConstraint(
            "source_start_codepoint IS NULL OR source_end_codepoint > source_start_codepoint",
            name="ck_script_scenes_source_range",
        ),
        UniqueConstraint(
            "structured_script_version_id",
            "scene_order",
            name="uq_script_scenes_version_order",
        ),
        UniqueConstraint(
            "structured_script_version_id",
            "scene_key",
            name="uq_script_scenes_version_key",
        ),
        UniqueConstraint(
            "structured_script_version_id",
            "id",
            name="uq_script_scenes_version_id",
        ),
        UniqueConstraint(
            "organization_id",
            "project_id",
            "structured_script_version_id",
            "id",
            name="uq_script_scenes_scope_version_id",
        ),
        ForeignKeyConstraint(
            ["organization_id", "project_id"],
            ["projects.organization_id", "projects.id"],
            name="fk_script_scenes_project_scope",
            ondelete="RESTRICT",
        ),
        ForeignKeyConstraint(
            ["organization_id", "project_id", "structured_script_version_id"],
            [
                "structured_script_versions.organization_id",
                "structured_script_versions.project_id",
                "structured_script_versions.id",
            ],
            name="fk_script_scenes_version_scope",
            ondelete="RESTRICT",
        ),
        ForeignKeyConstraint(
            ["organization_id", "project_id", "source_version_id"],
            [
                "source_versions.organization_id",
                "source_versions.project_id",
                "source_versions.id",
            ],
            name="fk_script_scenes_source_scope",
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
    structured_script_version_id: Mapped[UUID] = mapped_column(
        PostgreSQLUUID(as_uuid=True),
        ForeignKey("structured_script_versions.id", ondelete="RESTRICT"),
        nullable=False,
    )
    scene_key: Mapped[UUID] = mapped_column(PostgreSQLUUID(as_uuid=True), nullable=False)
    scene_order: Mapped[int] = mapped_column(Integer(), nullable=False)
    heading: Mapped[str] = mapped_column(String(240), nullable=False)
    location_text: Mapped[str] = mapped_column(String(240), nullable=False, default="")
    interior_exterior: Mapped[str] = mapped_column(String(20), nullable=False, default="")
    time_text: Mapped[str] = mapped_column(String(120), nullable=False, default="")
    source_version_id: Mapped[UUID | None] = mapped_column(PostgreSQLUUID(as_uuid=True))
    source_start_codepoint: Mapped[int | None] = mapped_column(Integer())
    source_end_codepoint: Mapped[int | None] = mapped_column(Integer())
    source_anchor_digest: Mapped[str | None] = mapped_column(String(64))
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), nullable=False
    )


class ScriptBlock(Base):
    __tablename__ = "script_blocks"
    __table_args__ = (
        CheckConstraint(
            "block_type IN ('ACTION', 'DIALOGUE', 'NARRATION', 'VOICE_OVER', "
            "'TRANSITION', 'SFX', 'NOTE')",
            name="ck_script_blocks_type",
        ),
        CheckConstraint("block_order >= 0", name="ck_script_blocks_order"),
        CheckConstraint(
            "source_start_codepoint IS NULL OR source_end_codepoint > source_start_codepoint",
            name="ck_script_blocks_source_range",
        ),
        UniqueConstraint(
            "structured_script_version_id",
            "script_scene_id",
            "block_order",
            name="uq_script_blocks_scene_order",
        ),
        UniqueConstraint(
            "structured_script_version_id",
            "block_key",
            name="uq_script_blocks_version_key",
        ),
        UniqueConstraint(
            "structured_script_version_id",
            "id",
            name="uq_script_blocks_version_id",
        ),
        ForeignKeyConstraint(
            ["organization_id", "project_id"],
            ["projects.organization_id", "projects.id"],
            name="fk_script_blocks_project_scope",
            ondelete="RESTRICT",
        ),
        ForeignKeyConstraint(
            ["organization_id", "project_id", "structured_script_version_id"],
            [
                "structured_script_versions.organization_id",
                "structured_script_versions.project_id",
                "structured_script_versions.id",
            ],
            name="fk_script_blocks_version_scope",
            ondelete="RESTRICT",
        ),
        ForeignKeyConstraint(
            ["structured_script_version_id", "script_scene_id"],
            ["script_scenes.structured_script_version_id", "script_scenes.id"],
            name="fk_script_blocks_scene_parent",
            ondelete="RESTRICT",
        ),
        ForeignKeyConstraint(
            ["organization_id", "project_id", "source_version_id"],
            [
                "source_versions.organization_id",
                "source_versions.project_id",
                "source_versions.id",
            ],
            name="fk_script_blocks_source_scope",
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
    structured_script_version_id: Mapped[UUID] = mapped_column(
        PostgreSQLUUID(as_uuid=True),
        ForeignKey("structured_script_versions.id", ondelete="RESTRICT"),
        nullable=False,
    )
    script_scene_id: Mapped[UUID] = mapped_column(
        PostgreSQLUUID(as_uuid=True),
        ForeignKey("script_scenes.id", ondelete="RESTRICT"),
        nullable=False,
    )
    block_key: Mapped[UUID] = mapped_column(PostgreSQLUUID(as_uuid=True), nullable=False)
    block_order: Mapped[int] = mapped_column(Integer(), nullable=False)
    block_type: Mapped[str] = mapped_column(String(20), nullable=False)
    text: Mapped[str] = mapped_column(Text(), nullable=False)
    source_version_id: Mapped[UUID | None] = mapped_column(PostgreSQLUUID(as_uuid=True))
    source_start_codepoint: Mapped[int | None] = mapped_column(Integer())
    source_end_codepoint: Mapped[int | None] = mapped_column(Integer())
    source_anchor_digest: Mapped[str | None] = mapped_column(String(64))
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), nullable=False
    )


class ScriptLine(Base):
    __tablename__ = "script_lines"
    __table_args__ = (
        CheckConstraint(
            "line_type IN ('DIALOGUE', 'ACTION', 'NARRATION', 'VOICE_OVER', 'OTHER')",
            name="ck_script_lines_type",
        ),
        CheckConstraint("line_order >= 0", name="ck_script_lines_order"),
        CheckConstraint(
            "estimated_duration_ms IS NULL OR estimated_duration_ms >= 0",
            name="ck_script_lines_duration",
        ),
        CheckConstraint(
            "source_start_codepoint IS NULL OR source_end_codepoint > source_start_codepoint",
            name="ck_script_lines_source_range",
        ),
        UniqueConstraint(
            "structured_script_version_id",
            "script_block_id",
            "line_order",
            name="uq_script_lines_block_order",
        ),
        UniqueConstraint(
            "structured_script_version_id",
            "line_key",
            name="uq_script_lines_version_key",
        ),
        UniqueConstraint(
            "structured_script_version_id",
            "id",
            name="uq_script_lines_version_id",
        ),
        UniqueConstraint(
            "organization_id",
            "project_id",
            "structured_script_version_id",
            "id",
            name="uq_script_lines_scope_version_id",
        ),
        ForeignKeyConstraint(
            ["organization_id", "project_id"],
            ["projects.organization_id", "projects.id"],
            name="fk_script_lines_project_scope",
            ondelete="RESTRICT",
        ),
        ForeignKeyConstraint(
            ["organization_id", "project_id", "structured_script_version_id"],
            [
                "structured_script_versions.organization_id",
                "structured_script_versions.project_id",
                "structured_script_versions.id",
            ],
            name="fk_script_lines_version_scope",
            ondelete="RESTRICT",
        ),
        ForeignKeyConstraint(
            ["structured_script_version_id", "script_block_id"],
            ["script_blocks.structured_script_version_id", "script_blocks.id"],
            name="fk_script_lines_block_parent",
            ondelete="RESTRICT",
        ),
        ForeignKeyConstraint(
            ["organization_id", "project_id", "speaker_asset_id"],
            ["assets.organization_id", "assets.project_id", "assets.id"],
            name="fk_script_lines_speaker_scope",
            ondelete="RESTRICT",
        ),
        ForeignKeyConstraint(
            ["organization_id", "project_id", "source_version_id"],
            [
                "source_versions.organization_id",
                "source_versions.project_id",
                "source_versions.id",
            ],
            name="fk_script_lines_source_scope",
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
    structured_script_version_id: Mapped[UUID] = mapped_column(
        PostgreSQLUUID(as_uuid=True),
        ForeignKey("structured_script_versions.id", ondelete="RESTRICT"),
        nullable=False,
    )
    script_block_id: Mapped[UUID] = mapped_column(
        PostgreSQLUUID(as_uuid=True),
        ForeignKey("script_blocks.id", ondelete="RESTRICT"),
        nullable=False,
    )
    line_key: Mapped[UUID] = mapped_column(PostgreSQLUUID(as_uuid=True), nullable=False)
    line_order: Mapped[int] = mapped_column(Integer(), nullable=False)
    line_type: Mapped[str] = mapped_column(String(20), nullable=False)
    speaker_asset_id: Mapped[UUID | None] = mapped_column(
        PostgreSQLUUID(as_uuid=True),
        ForeignKey("assets.id", ondelete="RESTRICT"),
    )
    text: Mapped[str] = mapped_column(Text(), nullable=False)
    estimated_duration_ms: Mapped[int | None] = mapped_column(Integer())
    source_version_id: Mapped[UUID | None] = mapped_column(PostgreSQLUUID(as_uuid=True))
    source_start_codepoint: Mapped[int | None] = mapped_column(Integer())
    source_end_codepoint: Mapped[int | None] = mapped_column(Integer())
    source_anchor_digest: Mapped[str | None] = mapped_column(String(64))
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), nullable=False
    )
