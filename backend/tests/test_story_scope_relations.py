import asyncio
import os
from collections.abc import AsyncIterator
from contextlib import asynccontextmanager
from pathlib import Path
from uuid import UUID

import pytest
from httpx import ASGITransport, AsyncClient
from sqlalchemy import func, select

from app.application import episode_outlines
from app.core.config import Settings
from app.core.errors import ApiError
from app.infrastructure.database import Database
from app.infrastructure.database_models import (
    CharacterBible,
    CharacterBibleVersion,
    CharacterRelationship,
    CharacterRelationshipVersion,
    EpisodeOutline,
    EpisodeOutlineSource,
    EpisodeOutlineVersion,
    SourceVersion,
    StoryBible,
    StoryBibleVersion,
    StructuredScript,
    StructuredScriptVersion,
)
from app.main import create_app
from app.schemas.story_content import EpisodeOutlineVersionCreate

pytestmark = pytest.mark.integration


class NoopCache:
    async def check(self) -> float:
        return 1.0

    async def aclose(self) -> None:
        return None


@asynccontextmanager
async def story_client(settings: Settings) -> AsyncIterator[AsyncClient]:
    database = Database(settings)
    app = create_app(settings=settings, database=database, cache=NoopCache())  # type: ignore[arg-type]
    async with app.router.lifespan_context(app):
        transport = ASGITransport(app=app)
        async with AsyncClient(
            transport=transport, base_url="http://relations", timeout=30
        ) as client:
            yield client


def settings_for(tmp_path: Path) -> Settings:
    return Settings(
        environment="test",
        database_url=os.environ["TEST_DATABASE_URL"],
        database_pool_size=4,
        media_root=str(tmp_path / "media"),
    )


async def create_project(client: AsyncClient, name: str) -> str:
    response = await client.post(
        "/api/v1/projects",
        json={"name": name, "content_mode": "drama", "planned_episode_count": 2},
    )
    assert response.status_code == 201, response.text
    return response.json()["id"]


async def create_script_episode(
    client: AsyncClient,
    project_id: str,
    *,
    title: str,
    content: str,
) -> tuple[str, str]:
    script = await client.post(
        f"/api/v1/projects/{project_id}/scripts",
        json={"title": title, "description": "", "content": content, "status": "draft"},
    )
    assert script.status_code == 201, script.text
    script_id = script.json()["id"]
    episode = await client.post(
        f"/api/v1/projects/{project_id}/episodes",
        json={
            "script_id": script_id,
            "title": title,
            "summary": "",
            "content": content,
            "duration_seconds": 90,
            "status": "draft",
        },
    )
    assert episode.status_code == 201, episode.text
    return script_id, episode.json()["id"]


async def create_source_and_anchor(client: AsyncClient, project_id: str) -> tuple[str, str, dict]:
    source = await client.post(
        f"/api/v1/projects/{project_id}/source-documents",
        json={
            "title": "关系校验源文",
            "source_kind": "PLAIN_TEXT",
            "text_content": "第一集区间\n\n第二集区间",
        },
    )
    assert source.status_code == 201, source.text
    source_document_id = source.json()["id"]
    versions = await client.get(
        f"/api/v1/source-documents/{source_document_id}/versions",
        params={"project_id": project_id},
    )
    source_version_id = versions.json()[0]["id"]
    anchors = (
        await client.get(
            f"/api/v1/source-versions/{source_version_id}/anchors",
            params={"project_id": project_id},
        )
    ).json()
    return source_document_id, source_version_id, anchors[0]


async def create_outline(
    client: AsyncClient,
    project_id: str,
    episode_id: str,
    source_version_id: str,
    anchor: dict,
) -> dict:
    response = await client.post(
        f"/api/v1/episodes/{episode_id}/outline/versions",
        params={"project_id": project_id},
        json={
            "title": "关系校验大纲",
            "sources": [
                {
                    "source_version_id": source_version_id,
                    "start_codepoint": anchor["start_codepoint"],
                    "end_codepoint": anchor["end_codepoint"],
                    "anchor_digest": anchor["anchor_digest"],
                    "ordinal": 0,
                }
            ],
            "make_current": True,
            "base_revision": 1,
            "expected_current_version_id": None,
        },
    )
    assert response.status_code == 201, response.text
    return response.json()


def action_scene(key: int = 1) -> dict:
    return {
        "scene_key": str(UUID(int=key)),
        "scene_order": 0,
        "heading": "内景 测试 日",
        "blocks": [
            {
                "block_key": str(UUID(int=key + 1)),
                "block_order": 0,
                "block_type": "ACTION",
                "text": "动作",
                "lines": [
                    {
                        "line_key": str(UUID(int=key + 2)),
                        "line_order": 0,
                        "line_type": "ACTION",
                        "text": "动作行",
                    }
                ],
            }
        ],
    }


@pytest.mark.skipif(
    not os.getenv("TEST_DATABASE_URL"),
    reason="TEST_DATABASE_URL is not configured",
)
async def test_soft_deleted_project_blocks_every_story_resource(tmp_path: Path) -> None:
    settings = settings_for(tmp_path)
    async with story_client(settings) as client:
        project_id = await create_project(client, "故事软删除全入口")
        character = await client.post(
            f"/api/v1/projects/{project_id}/assets",
            json={"asset_type": "character", "name": "角色甲"},
        )
        character_id = character.json()["id"]
        other_character = await client.post(
            f"/api/v1/projects/{project_id}/assets",
            json={"asset_type": "character", "name": "角色乙"},
        )
        other_character_id = other_character.json()["id"]
        script_id, episode_id = await create_script_episode(
            client,
            project_id,
            title="软删除分集",
            content="Legacy content",
        )
        source_document_id, source_version_id, anchor = await create_source_and_anchor(
            client,
            project_id,
        )
        story_version = await client.post(
            f"/api/v1/projects/{project_id}/story-bible/versions",
            json={
                "premise": "软删除故事",
                "make_current": True,
                "base_revision": 1,
                "expected_current_version_id": None,
            },
        )
        assert story_version.status_code == 201, story_version.text
        story_version_id = story_version.json()["id"]
        char_bible = await client.post(
            f"/api/v1/projects/{project_id}/character-bibles",
            json={"asset_id": character_id},
        )
        char_bible_id = char_bible.json()["id"]
        char_version = await client.post(
            f"/api/v1/character-bibles/{char_bible_id}/versions",
            params={"project_id": project_id},
            json={"role_function": "主角", "make_current": True, "base_revision": 1},
        )
        assert char_version.status_code == 201, char_version.text
        relationship = await client.post(
            f"/api/v1/projects/{project_id}/character-relationships",
            json={
                "from_character_asset_id": character_id,
                "to_character_asset_id": other_character_id,
                "relation_key": "soft-delete",
                "direction_type": "BIDIRECTIONAL",
            },
        )
        relationship_id = relationship.json()["id"]
        relationship_version = await client.post(
            f"/api/v1/character-relationships/{relationship_id}/versions",
            params={"project_id": project_id},
            json={
                "relation_type": "盟友",
                "make_current": True,
                "base_revision": 1,
            },
        )
        assert relationship_version.status_code == 201, relationship_version.text
        outline = await create_outline(
            client,
            project_id,
            episode_id,
            source_version_id,
            anchor,
        )
        structured = await client.post(
            f"/api/v1/episodes/{episode_id}/structured-script/versions",
            params={"project_id": project_id},
            json={
                "format_tier": "PLAIN_TEXT",
                "legacy_script_id": script_id,
                "make_current": True,
                "base_revision": 1,
                "expected_current_version_id": None,
            },
        )
        assert structured.status_code == 201, structured.text
        structured_version_id = structured.json()["id"]
        structured_stable = await client.get(
            f"/api/v1/episodes/{episode_id}/structured-script",
            params={"project_id": project_id},
        )
        structured_script_id = structured_stable.json()["id"]
        database: Database = client._transport.app.state.database  # type: ignore[attr-defined]

        async with database.session_factory() as session:
            before_versions = {
                "source": await session.scalar(select(func.count()).select_from(SourceVersion)),
                "story": await session.scalar(select(func.count()).select_from(StoryBibleVersion)),
                "character": await session.scalar(
                    select(func.count()).select_from(CharacterBibleVersion)
                ),
                "relationship": await session.scalar(
                    select(func.count()).select_from(CharacterRelationshipVersion)
                ),
                "outline": await session.scalar(
                    select(func.count()).select_from(EpisodeOutlineVersion)
                ),
                "structured": await session.scalar(
                    select(func.count()).select_from(StructuredScriptVersion)
                ),
            }
            outline_before = await session.get(EpisodeOutlineVersion, UUID(outline["id"]))
            structured_before = await session.get(
                StructuredScriptVersion,
                UUID(structured_version_id),
            )
            structured_parent_before = await session.get(
                StructuredScript,
                UUID(structured_script_id),
            )
            character_parent_before = await session.get(
                CharacterBible,
                UUID(char_bible_id),
            )
            relationship_parent_before = await session.get(
                CharacterRelationship,
                UUID(relationship_id),
            )
            story_parent_before = await session.get(
                StoryBible,
                UUID(story_version.json()["story_bible_id"]),
            )
            outline_parent_before = await session.get(
                EpisodeOutline,
                UUID(outline["episode_outline_id"]),
            )
            assert outline_before is not None
            assert structured_before is not None
            assert structured_parent_before is not None
            assert character_parent_before is not None
            assert relationship_parent_before is not None
            assert story_parent_before is not None
            assert outline_parent_before is not None
            character_revision_before = character_parent_before.revision
            character_current_before = character_parent_before.current_version_id
            relationship_revision_before = relationship_parent_before.revision
            relationship_current_before = relationship_parent_before.current_version_id
            story_revision_before = story_parent_before.revision
            story_current_before = story_parent_before.current_version_id
            outline_revision_before = outline_parent_before.revision
            outline_current_before = outline_parent_before.current_version_id
            structured_revision_before = structured_parent_before.revision
            structured_current_before = structured_parent_before.current_version_id

        deleted = await client.delete(f"/api/v1/projects/{project_id}")
        assert deleted.status_code == 204

        requests = [
            ("GET", f"/api/v1/source-documents/{source_document_id}", {"project_id": project_id}),
            (
                "GET",
                f"/api/v1/source-documents/{source_document_id}/versions",
                {"project_id": project_id},
            ),
            (
                "GET",
                f"/api/v1/source-versions/{source_version_id}/anchors",
                {"project_id": project_id},
            ),
            (
                "POST",
                f"/api/v1/source-documents/{source_document_id}/versions",
                {"project_id": project_id},
                {"text_content": "deleted project", "make_current": False},
            ),
            ("GET", f"/api/v1/projects/{project_id}/character-bibles", {}),
            ("GET", f"/api/v1/projects/{project_id}/story-bible", {}),
            ("GET", f"/api/v1/projects/{project_id}/story-bible/versions", {}),
            (
                "POST",
                f"/api/v1/projects/{project_id}/story-bible/versions",
                {},
                {"premise": "deleted"},
            ),
            (
                "POST",
                f"/api/v1/story-bible-versions/{story_version_id}/activate",
                {"project_id": project_id},
                {"base_revision": 1, "expected_current_version_id": None},
            ),
            (
                "POST",
                f"/api/v1/character-bibles/{char_bible_id}/versions",
                {"project_id": project_id},
                {"role_function": "deleted"},
            ),
            ("GET", f"/api/v1/projects/{project_id}/character-relationships", {}),
            (
                "POST",
                f"/api/v1/character-relationships/{relationship_id}/versions",
                {"project_id": project_id},
                {"relation_type": "deleted"},
            ),
            ("GET", f"/api/v1/episodes/{episode_id}/outline", {"project_id": project_id}),
            (
                "GET",
                f"/api/v1/episodes/{episode_id}/outline/versions",
                {"project_id": project_id},
            ),
            (
                "POST",
                f"/api/v1/episodes/{episode_id}/outline/versions",
                {"project_id": project_id},
                {"title": "deleted"},
            ),
            (
                "POST",
                f"/api/v1/episode-outline-versions/{outline['id']}/activate",
                {"project_id": project_id},
                {"base_revision": 1, "expected_current_version_id": None},
            ),
            (
                "GET",
                f"/api/v1/episodes/{episode_id}/structured-script",
                {"project_id": project_id},
            ),
            (
                "GET",
                f"/api/v1/episodes/{episode_id}/structured-script/versions",
                {"project_id": project_id},
            ),
            (
                "GET",
                f"/api/v1/structured-script-versions/{structured_version_id}",
                {"project_id": project_id},
            ),
            (
                "POST",
                f"/api/v1/episodes/{episode_id}/structured-script/versions",
                {"project_id": project_id},
                {"format_tier": "STRUCTURED", "scenes": []},
            ),
            (
                "POST",
                f"/api/v1/structured-script-versions/{structured_version_id}/activate",
                {"project_id": project_id},
                {"base_revision": 1, "expected_current_version_id": None},
            ),
        ]
        for item in requests:
            method, path, params = item[:3]
            body = item[3] if len(item) > 3 else None
            response = await client.request(method, path, params=params, json=body)
            assert response.status_code == 404, (method, path, response.text)
            assert response.json()["error"]["code"] == "PROJECT_NOT_FOUND"

        async with database.session_factory() as session:
            after_versions = {
                "source": await session.scalar(select(func.count()).select_from(SourceVersion)),
                "story": await session.scalar(select(func.count()).select_from(StoryBibleVersion)),
                "character": await session.scalar(
                    select(func.count()).select_from(CharacterBibleVersion)
                ),
                "relationship": await session.scalar(
                    select(func.count()).select_from(CharacterRelationshipVersion)
                ),
                "outline": await session.scalar(
                    select(func.count()).select_from(EpisodeOutlineVersion)
                ),
                "structured": await session.scalar(
                    select(func.count()).select_from(StructuredScriptVersion)
                ),
            }
            assert after_versions == before_versions
            outline_after = await session.get(EpisodeOutlineVersion, UUID(outline["id"]))
            structured_parent_after = await session.get(
                StructuredScript,
                UUID(structured_script_id),
            )
            character_parent_after = await session.get(
                CharacterBible,
                UUID(char_bible_id),
            )
            relationship_parent_after = await session.get(
                CharacterRelationship,
                UUID(relationship_id),
            )
            story_parent_after = await session.get(
                StoryBible,
                UUID(story_version.json()["story_bible_id"]),
            )
            outline_parent_after = await session.get(
                EpisodeOutline,
                UUID(outline["episode_outline_id"]),
            )
            assert outline_after is not None
            assert structured_parent_after is not None
            assert character_parent_after is not None
            assert relationship_parent_after is not None
            assert story_parent_after is not None
            assert outline_parent_after is not None
            assert character_parent_after.revision == character_revision_before
            assert character_parent_after.current_version_id == character_current_before
            assert relationship_parent_after.revision == relationship_revision_before
            assert relationship_parent_after.current_version_id == relationship_current_before
            assert story_parent_after.revision == story_revision_before
            assert story_parent_after.current_version_id == story_current_before
            assert outline_parent_after.revision == outline_revision_before
            assert outline_parent_after.current_version_id == outline_current_before
            assert structured_parent_after.revision == structured_revision_before
            assert structured_parent_after.current_version_id == structured_current_before


@pytest.mark.skipif(
    not os.getenv("TEST_DATABASE_URL"),
    reason="TEST_DATABASE_URL is not configured",
)
async def test_structured_legacy_and_outline_must_match_current_episode(tmp_path: Path) -> None:
    settings = settings_for(tmp_path)
    async with story_client(settings) as client:
        project_id = await create_project(client, "剧本关系校验")
        other_project_id = await create_project(client, "跨项目关系校验")
        script_one, episode_one = await create_script_episode(
            client,
            project_id,
            title="第一集",
            content="第一集 Legacy",
        )
        script_two, episode_two = await create_script_episode(
            client,
            project_id,
            title="第二集",
            content="第二集 Legacy",
        )
        other_script, other_episode = await create_script_episode(
            client,
            other_project_id,
            title="跨项目集",
            content="跨项目 Legacy",
        )
        _, source_version_one, anchor_one = await create_source_and_anchor(client, project_id)
        _, other_source_version, other_anchor = await create_source_and_anchor(
            client,
            other_project_id,
        )
        outline_two = await create_outline(
            client,
            project_id,
            episode_two,
            source_version_one,
            anchor_one,
        )
        outline_other = await create_outline(
            client,
            other_project_id,
            other_episode,
            other_source_version,
            other_anchor,
        )

        valid_plain = await client.post(
            f"/api/v1/episodes/{episode_one}/structured-script/versions",
            params={"project_id": project_id},
            json={
                "format_tier": "PLAIN_TEXT",
                "legacy_script_id": script_one,
                "make_current": True,
                "base_revision": 1,
                "expected_current_version_id": None,
            },
        )
        assert valid_plain.status_code == 201, valid_plain.text
        current_plain = valid_plain.json()

        wrong_episode_script = await client.post(
            f"/api/v1/episodes/{episode_one}/structured-script/versions",
            params={"project_id": project_id},
            json={"format_tier": "PLAIN_TEXT", "legacy_script_id": script_two},
        )
        assert wrong_episode_script.status_code == 422
        assert wrong_episode_script.json()["error"]["code"] == "STRUCTURED_SCRIPT_LEGACY_MISMATCH"

        cross_project_script = await client.post(
            f"/api/v1/episodes/{episode_one}/structured-script/versions",
            params={"project_id": project_id},
            json={"format_tier": "PLAIN_TEXT", "legacy_script_id": other_script},
        )
        assert cross_project_script.status_code == 404

        missing_plain_legacy = await client.post(
            f"/api/v1/episodes/{episode_one}/structured-script/versions",
            params={"project_id": project_id},
            json={"format_tier": "PLAIN_TEXT"},
        )
        assert missing_plain_legacy.status_code == 422
        assert missing_plain_legacy.json()["error"]["code"] == "STRUCTURED_SCRIPT_INVALID"

        invalid_revision = await client.post(
            f"/api/v1/episodes/{episode_one}/structured-script/versions",
            params={"project_id": project_id},
            json={
                "format_tier": "PLAIN_TEXT",
                "legacy_script_id": script_one,
                "legacy_script_revision_no": 99,
            },
        )
        assert invalid_revision.status_code == 422

        revision_without_script = await client.post(
            f"/api/v1/episodes/{episode_one}/structured-script/versions",
            params={"project_id": project_id},
            json={"format_tier": "PLAIN_TEXT", "legacy_script_revision_no": 1},
        )
        assert revision_without_script.status_code == 422

        structured_without_legacy = await client.post(
            f"/api/v1/episodes/{episode_one}/structured-script/versions",
            params={"project_id": project_id},
            json={"format_tier": "STRUCTURED", "scenes": [action_scene(11)]},
        )
        assert structured_without_legacy.status_code == 201, structured_without_legacy.text

        structured_with_legacy = await client.post(
            f"/api/v1/episodes/{episode_one}/structured-script/versions",
            params={"project_id": project_id},
            json={
                "format_tier": "STRUCTURED",
                "legacy_script_id": script_one,
                "scenes": [action_scene(21)],
            },
        )
        assert structured_with_legacy.status_code == 201, structured_with_legacy.text

        wrong_outline = await client.post(
            f"/api/v1/episodes/{episode_one}/structured-script/versions",
            params={"project_id": project_id},
            json={
                "format_tier": "STRUCTURED",
                "outline_version_id": outline_two["id"],
                "scenes": [action_scene(31)],
            },
        )
        assert wrong_outline.status_code == 422
        assert wrong_outline.json()["error"]["code"] == "STRUCTURED_SCRIPT_OUTLINE_MISMATCH"

        cross_project_outline = await client.post(
            f"/api/v1/episodes/{episode_one}/structured-script/versions",
            params={"project_id": project_id},
            json={
                "format_tier": "STRUCTURED",
                "outline_version_id": outline_other["id"],
                "scenes": [action_scene(41)],
            },
        )
        assert cross_project_outline.status_code == 404

        database: Database = client._transport.app.state.database  # type: ignore[attr-defined]
        structured_script = await client.get(
            f"/api/v1/episodes/{episode_one}/structured-script",
            params={"project_id": project_id},
        )
        stable_id = structured_script.json()["id"]
        async with database.session_factory() as session:
            next_no = (
                int(
                    await session.scalar(
                        select(
                            func.coalesce(func.max(StructuredScriptVersion.version_no), 0)
                        ).where(StructuredScriptVersion.structured_script_id == UUID(stable_id))
                    )
                    or 0
                )
                + 1
            )
            bad_legacy = StructuredScriptVersion(
                organization_id=None,
                project_id=UUID(project_id),
                structured_script_id=UUID(stable_id),
                episode_id=UUID(episode_one),
                version_no=next_no,
                legacy_script_id=UUID(script_two),
                legacy_script_revision_no=1,
                format_tier="PLAIN_TEXT",
                schema_version=1,
                content_digest="a" * 64,
                basis_digest="b" * 64,
                created_by="test",
            )
            # ORM does not allow a null organization for persisted rows; copy from parent.
            parent = await session.get(StructuredScript, UUID(stable_id))
            assert parent is not None
            bad_legacy.organization_id = parent.organization_id
            session.add(bad_legacy)
            bad_outline = StructuredScriptVersion(
                organization_id=parent.organization_id,
                project_id=UUID(project_id),
                structured_script_id=UUID(stable_id),
                episode_id=UUID(episode_one),
                version_no=next_no + 1,
                legacy_script_id=UUID(script_one),
                legacy_script_revision_no=1,
                format_tier="PLAIN_TEXT",
                outline_version_id=UUID(outline_two["id"]),
                schema_version=1,
                content_digest="c" * 64,
                basis_digest="d" * 64,
                created_by="test",
            )
            session.add(bad_outline)
            await session.commit()
            bad_legacy_id = bad_legacy.id
            bad_outline_id = bad_outline.id

        bad_legacy_activation = await client.post(
            f"/api/v1/structured-script-versions/{bad_legacy_id}/activate",
            params={"project_id": project_id},
            json={
                "base_revision": structured_script.json()["revision"],
                "expected_current_version_id": current_plain["id"],
            },
        )
        assert bad_legacy_activation.status_code == 422
        assert bad_legacy_activation.json()["error"]["code"] == "STRUCTURED_SCRIPT_LEGACY_MISMATCH"
        bad_outline_activation = await client.post(
            f"/api/v1/structured-script-versions/{bad_outline_id}/activate",
            params={"project_id": project_id},
            json={
                "base_revision": structured_script.json()["revision"],
                "expected_current_version_id": current_plain["id"],
            },
        )
        assert bad_outline_activation.status_code == 422
        assert (
            bad_outline_activation.json()["error"]["code"] == "STRUCTURED_SCRIPT_OUTLINE_MISMATCH"
        )
        await client.delete(f"/api/v1/projects/{project_id}")
        await client.delete(f"/api/v1/projects/{other_project_id}")


@pytest.mark.skipif(
    not os.getenv("TEST_DATABASE_URL"),
    reason="TEST_DATABASE_URL is not configured",
)
async def test_outline_overlap_is_serialized_across_sessions(tmp_path: Path) -> None:
    settings = settings_for(tmp_path)
    async with story_client(settings) as client:
        project_id = await create_project(client, "Outline 并发重叠")
        _, episode_one = await create_script_episode(
            client,
            project_id,
            title="并发一",
            content="并发一",
        )
        _, episode_two = await create_script_episode(
            client,
            project_id,
            title="并发二",
            content="并发二",
        )
        _, source_version_id, anchor = await create_source_and_anchor(client, project_id)
        await client.get(
            f"/api/v1/episodes/{episode_one}/outline",
            params={"project_id": project_id},
        )
        await client.get(
            f"/api/v1/episodes/{episode_two}/outline",
            params={"project_id": project_id},
        )
        database: Database = client._transport.app.state.database  # type: ignore[attr-defined]
        payload = EpisodeOutlineVersionCreate(
            title="并发大纲",
            sources=[
                {
                    "source_version_id": source_version_id,
                    "start_codepoint": anchor["start_codepoint"],
                    "end_codepoint": anchor["end_codepoint"],
                    "anchor_digest": anchor["anchor_digest"],
                    "ordinal": 0,
                }
            ],
            make_current=True,
            base_revision=1,
            expected_current_version_id=None,
        )

        async def attempt(episode_id: str) -> str:
            async with database.session_factory() as session:
                try:
                    await episode_outlines.create_outline_version(
                        session,
                        UUID(episode_id),
                        UUID(project_id),
                        payload,
                    )
                    await session.commit()
                    return "ok"
                except ApiError as exc:
                    await session.rollback()
                    return exc.code

        outcomes = await asyncio.gather(attempt(episode_one), attempt(episode_two))
        assert sorted(outcomes) == ["OUTLINE_SOURCE_OVERLAP", "ok"]

        async with database.session_factory() as session:
            current_overlap_count = await session.scalar(
                select(func.count())
                .select_from(EpisodeOutlineSource)
                .join(
                    EpisodeOutlineVersion,
                    EpisodeOutlineVersion.id == EpisodeOutlineSource.episode_outline_version_id,
                )
                .join(
                    EpisodeOutline,
                    EpisodeOutline.id == EpisodeOutlineVersion.episode_outline_id,
                )
                .where(
                    EpisodeOutlineVersion.project_id == UUID(project_id),
                    EpisodeOutline.current_version_id == EpisodeOutlineVersion.id,
                    EpisodeOutlineSource.source_version_id == UUID(source_version_id),
                )
            )
            winner_count = await session.scalar(
                select(func.count())
                .select_from(EpisodeOutline)
                .where(
                    EpisodeOutline.project_id == UUID(project_id),
                    EpisodeOutline.current_version_id.is_not(None),
                )
            )
            assert winner_count == 1
            assert current_overlap_count == 1

        await client.delete(f"/api/v1/projects/{project_id}")
