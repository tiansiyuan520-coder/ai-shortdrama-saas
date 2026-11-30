import os
from pathlib import Path
from uuid import uuid4

import pytest
from sqlalchemy.exc import IntegrityError
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker

from app.application.common import utcnow
from app.core.config import Settings
from app.domain.story_content import source_content_digest
from app.infrastructure.database import Database
from app.infrastructure.database_models import (
    DEFAULT_ORGANIZATION_ID,
    Asset,
    CharacterBible,
    Episode,
    Project,
    Script,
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

pytestmark = pytest.mark.integration


def settings_for(tmp_path: Path) -> Settings:
    return Settings(
        environment="test",
        database_url=os.environ["TEST_DATABASE_URL"],
        database_pool_size=4,
        media_root=str(tmp_path / "media"),
    )


async def expect_integrity_error(
    session_factory: async_sessionmaker[AsyncSession],
    row: object,
) -> None:
    async with session_factory() as session:
        session.add(row)
        with pytest.raises(IntegrityError):
            await session.commit()


@pytest.mark.skipif(
    not os.getenv("TEST_DATABASE_URL"),
    reason="TEST_DATABASE_URL is not configured",
)
async def test_story_scope_constraints_and_version_schema(tmp_path: Path) -> None:
    database = Database(settings_for(tmp_path))
    try:
        async with database.session_factory() as session:
            project_one = Project(
                organization_id=DEFAULT_ORGANIZATION_ID,
                name="故事完整性一",
            )
            project_two = Project(
                organization_id=DEFAULT_ORGANIZATION_ID,
                name="故事完整性二",
            )
            session.add_all([project_one, project_two])
            await session.flush()

            document_one = SourceDocument(
                organization_id=project_one.organization_id,
                project_id=project_one.id,
                title="源文一",
                source_kind="PLAIN_TEXT",
                display_language="zh-CN",
                status="ACTIVE",
                revision=1,
            )
            document_two = SourceDocument(
                organization_id=project_two.organization_id,
                project_id=project_two.id,
                title="源文二",
                source_kind="PLAIN_TEXT",
                display_language="zh-CN",
                status="ACTIVE",
                revision=1,
            )
            session.add_all([document_one, document_two])
            await session.flush()
            version_one = SourceVersion(
                organization_id=project_one.organization_id,
                project_id=project_one.id,
                source_document_id=document_one.id,
                version_no=1,
                title="源文一",
                source_kind="PLAIN_TEXT",
                format="PLAIN_TEXT",
                encoding="UTF-8",
                normalizer_version="source-nfc-lf-v1",
                parser_version="paragraphs-v1",
                text_content="第一段",
                content_digest=source_content_digest("第一段"),
                parse_outcome="PARSED",
                warning_summary="",
                error_summary="",
                created_by="integrity",
            )
            version_two = SourceVersion(
                organization_id=project_two.organization_id,
                project_id=project_two.id,
                source_document_id=document_two.id,
                version_no=1,
                title="源文二",
                source_kind="PLAIN_TEXT",
                format="PLAIN_TEXT",
                encoding="UTF-8",
                normalizer_version="source-nfc-lf-v1",
                parser_version="paragraphs-v1",
                text_content="第二段",
                content_digest=source_content_digest("第二段"),
                parse_outcome="PARSED",
                warning_summary="",
                error_summary="",
                created_by="integrity",
            )
            session.add_all([version_one, version_two])
            await session.flush()
            document_one.current_version_id = version_one.id
            document_two.current_version_id = version_two.id

            story_bible_two = StoryBible(
                organization_id=project_two.organization_id,
                project_id=project_two.id,
                revision=1,
                status="DRAFT",
            )
            session.add(story_bible_two)
            await session.flush()
            story_version_two = StoryBibleVersion(
                organization_id=project_two.organization_id,
                project_id=project_two.id,
                story_bible_id=story_bible_two.id,
                version_no=1,
                content_digest="1" * 64,
                basis_digest="2" * 64,
                created_by="integrity",
            )
            session.add(story_version_two)

            asset_one = Asset(
                organization_id=project_one.organization_id,
                project_id=project_one.id,
                asset_type="character",
                name="角色一",
            )
            asset_two = Asset(
                organization_id=project_two.organization_id,
                project_id=project_two.id,
                asset_type="character",
                name="角色二",
            )
            session.add_all([asset_one, asset_two])

            script_two = Script(
                organization_id=project_two.organization_id,
                project_id=project_two.id,
                title="剧本二",
                description="",
                content="",
                status="draft",
                current_revision=1,
            )
            session.add(script_two)
            await session.flush()
            episode_two = Episode(
                organization_id=project_two.organization_id,
                project_id=project_two.id,
                script_id=script_two.id,
                episode_no=1,
                order_index=0,
                title="第二集",
                summary="",
                content="",
                duration_seconds=90,
                status="draft",
            )
            session.add(episode_two)
            await session.flush()
            structured_two = StructuredScript(
                organization_id=project_two.organization_id,
                project_id=project_two.id,
                episode_id=episode_two.id,
                legacy_script_id=script_two.id,
                revision=1,
                status="DRAFT",
            )
            session.add(structured_two)
            await session.flush()
            structured_version_two = StructuredScriptVersion(
                organization_id=project_two.organization_id,
                project_id=project_two.id,
                structured_script_id=structured_two.id,
                episode_id=episode_two.id,
                version_no=1,
                legacy_script_id=script_two.id,
                legacy_script_revision_no=1,
                format_tier="STRUCTURED",
                schema_version=1,
                content_digest="3" * 64,
                basis_digest="4" * 64,
                created_by="integrity",
                created_at=utcnow(),
            )
            session.add(structured_version_two)
            await session.commit()

            project_one_id = project_one.id
            project_two_id = project_two.id
            version_two_id = version_two.id
            story_version_two_id = story_version_two.id
            asset_two_id = asset_two.id
            structured_version_two_id = structured_version_two.id

        await expect_integrity_error(
            database.session_factory,
            SourceAnchor(
                organization_id=DEFAULT_ORGANIZATION_ID,
                project_id=project_one_id,
                source_version_id=version_two_id,
                paragraph_index=0,
                paragraph_path="p1",
                start_codepoint=0,
                end_codepoint=3,
                snippet="第二段",
                anchor_digest="5" * 64,
                prefix_hash="6" * 64,
                suffix_hash="7" * 64,
                validation_status="VALID",
            ),
        )
        await expect_integrity_error(
            database.session_factory,
            StoryRuleItem(
                organization_id=DEFAULT_ORGANIZATION_ID,
                project_id=project_one_id,
                story_bible_version_id=story_version_two_id,
                rule_type="WORLD",
                ordinal=0,
                text="跨项目规则",
            ),
        )
        await expect_integrity_error(
            database.session_factory,
            CharacterBible(
                organization_id=DEFAULT_ORGANIZATION_ID,
                project_id=project_one_id,
                asset_id=asset_two_id,
                revision=1,
                status="DRAFT",
            ),
        )
        await expect_integrity_error(
            database.session_factory,
            ScriptScene(
                organization_id=DEFAULT_ORGANIZATION_ID,
                project_id=project_one_id,
                structured_script_version_id=structured_version_two_id,
                scene_key=uuid4(),
                scene_order=0,
                heading="跨项目场景",
                location_text="",
                interior_exterior="",
                time_text="",
            ),
        )

        for model in (
            SourceVersion,
            StoryBibleVersion,
            StructuredScriptVersion,
            ScriptScene,
        ):
            assert "current" not in model.__table__.columns
            assert "is_current" not in model.__table__.columns
        assert project_two_id is not None
    finally:
        await database.dispose()
