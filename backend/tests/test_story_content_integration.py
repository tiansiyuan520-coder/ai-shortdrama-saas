import asyncio
import os
from collections.abc import AsyncIterator
from contextlib import asynccontextmanager
from pathlib import Path
from uuid import UUID, uuid4

import pytest
from httpx import ASGITransport, AsyncClient
from sqlalchemy import func, select

from app.core.config import Settings
from app.domain.story_content import source_content_digest
from app.infrastructure.database import Database
from app.infrastructure.database_models import StoryBible
from app.main import create_app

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
            transport=transport,
            base_url="http://story",
            timeout=30,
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
        json={"name": name, "content_mode": "drama", "planned_episode_count": 3},
    )
    assert response.status_code == 201, response.text
    return response.json()["id"]


async def create_character(client: AsyncClient, project_id: str, name: str) -> str:
    response = await client.post(
        f"/api/v1/projects/{project_id}/assets",
        json={"asset_type": "character", "name": name},
    )
    assert response.status_code == 201, response.text
    return response.json()["id"]


async def create_script_and_episode(
    client: AsyncClient,
    project_id: str,
    *,
    title: str,
    content: str,
) -> tuple[str, str]:
    script_response = await client.post(
        f"/api/v1/projects/{project_id}/scripts",
        json={"title": title, "description": "", "content": content, "status": "draft"},
    )
    assert script_response.status_code == 201, script_response.text
    script_id = script_response.json()["id"]
    episode_response = await client.post(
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
    assert episode_response.status_code == 201, episode_response.text
    return script_id, episode_response.json()["id"]


@pytest.mark.skipif(
    not os.getenv("TEST_DATABASE_URL"),
    reason="TEST_DATABASE_URL is not configured",
)
async def test_concurrent_story_bible_get_or_create_is_idempotent(tmp_path: Path) -> None:
    settings = settings_for(tmp_path)
    async with story_client(settings) as client:
        project_id = await create_project(client, "并发故事 Bible 初始化")
        responses = await asyncio.gather(
            *(client.get(f"/api/v1/projects/{project_id}/story-bible") for _ in range(20))
        )
        assert all(response.status_code == 200 for response in responses)
        assert len({response.json()["id"] for response in responses}) == 1

        database = Database(settings)
        async with database.session_factory() as session_scope:
            count = await session_scope.scalar(
                select(func.count())
                .select_from(StoryBible)
                .where(StoryBible.project_id == UUID(project_id))
            )
        await database.dispose()
        assert count == 1


@pytest.mark.skipif(
    not os.getenv("TEST_DATABASE_URL"),
    reason="TEST_DATABASE_URL is not configured",
)
async def test_source_versions_anchors_story_bible_and_scope(tmp_path: Path) -> None:
    settings = settings_for(tmp_path)
    async with story_client(settings) as client:
        project_id = await create_project(client, "源文与故事 Bible")
        other_project_id = await create_project(client, "另一个项目")

        unsupported = await client.post(
            f"/api/v1/projects/{project_id}/source-documents",
            json={
                "title": "PDF",
                "source_kind": "PDF",
                "text_content": "unsupported",
            },
        )
        assert unsupported.status_code == 422
        assert unsupported.json()["error"]["code"] == "SOURCE_FORMAT_UNSUPPORTED"
        too_large = await client.post(
            f"/api/v1/projects/{project_id}/source-documents",
            json={
                "title": "超大文本",
                "source_kind": "PLAIN_TEXT",
                "text_content": "x" * (10 * 1024 * 1024 + 1),
            },
        )
        assert too_large.status_code == 422
        assert too_large.json()["error"]["code"] == "CONTENT_TOO_LARGE"

        blank_bible = await client.get(f"/api/v1/projects/{project_id}/story-bible")
        assert blank_bible.status_code == 200
        assert blank_bible.json()["current_version_id"] is None
        assert blank_bible.json()["revision"] == 1
        assert (
            await client.get(f"/api/v1/projects/{project_id}/story-bible/versions")
        ).json() == []

        source_text_crlf = "第一段：雨夜\r\n\r\n第二段：卷宗\r\n\r\n第三段：签名"
        created = await client.post(
            f"/api/v1/projects/{project_id}/source-documents",
            json={
                "title": "回声档案源文",
                "source_kind": "markdown",
                "display_language": "zh-CN",
                "text_content": source_text_crlf,
            },
        )
        assert created.status_code == 201, created.text
        source_document = created.json()
        source_document_id = source_document["id"]
        assert source_document["current_version_id"] is not None
        assert source_document["revision"] == 1

        versions = await client.get(
            f"/api/v1/source-documents/{source_document_id}/versions",
            params={"project_id": project_id},
        )
        assert versions.status_code == 200
        first_version = versions.json()[0]
        assert "\r" not in first_version["text_content"]
        assert first_version["content_digest"] == source_content_digest(source_text_crlf)

        anchors = await client.get(
            f"/api/v1/source-versions/{first_version['id']}/anchors",
            params={"project_id": project_id},
        )
        assert anchors.status_code == 200
        assert len(anchors.json()) == 3
        assert anchors.json()[0]["start_codepoint"] == 0
        assert anchors.json()[2]["end_codepoint"] == len(first_version["text_content"])

        second_version = await client.post(
            f"/api/v1/source-documents/{source_document_id}/versions",
            params={"project_id": project_id},
            json={
                "title": "回声档案源文（规范化重存）",
                "text_content": source_text_crlf.replace("\r\n", "\n"),
                "make_current": True,
                "base_revision": 1,
                "expected_current_version_id": first_version["id"],
            },
        )
        assert second_version.status_code == 201, second_version.text
        assert second_version.json()["content_digest"] == first_version["content_digest"]
        source_after = await client.get(
            f"/api/v1/source-documents/{source_document_id}",
            params={"project_id": project_id},
        )
        assert source_after.json()["revision"] == 2

        story_version = await client.post(
            f"/api/v1/projects/{project_id}/story-bible/versions",
            json={
                "premise": "一名档案修复师发现旧案里有自己的签名。",
                "theme": "记忆与证据",
                "logline": "她必须在证词消失前找到真相。",
                "worldview": "当代都市，记忆并不总是可靠。",
                "core_conflict": "自我记忆与物证的矛盾。",
                "narrative_voice": "第三人称限知",
                "tone": "冷峻悬疑",
                "visual_premise": "雨夜、冷光、纸档案。",
                "source_version_id": second_version.json()["id"],
                "rules": [
                    {"rule_type": "WORLD", "ordinal": 0, "text": "无超自然能力。"},
                    {"rule_type": "NARRATIVE", "ordinal": 1, "text": "真相只在证据链完整时揭示。"},
                    {"rule_type": "CONTINUITY", "ordinal": 2, "text": "签名日期必须始终一致。"},
                ],
                "make_current": False,
            },
        )
        assert story_version.status_code == 201, story_version.text
        story_version_body = story_version.json()
        assert len(story_version_body["rules"]) == 3
        assert (await client.get(f"/api/v1/projects/{project_id}/story-bible")).json()[
            "current_version_id"
        ] is None

        duplicate_rules = await client.post(
            f"/api/v1/projects/{project_id}/story-bible/versions",
            json={
                "rules": [
                    {"rule_type": "WORLD", "ordinal": 0, "text": "A"},
                    {"rule_type": "TONE", "ordinal": 0, "text": "B"},
                ]
            },
        )
        assert duplicate_rules.status_code == 422
        assert duplicate_rules.json()["error"]["code"] == "STORY_BIBLE_RULE_INVALID"

        activated = await client.post(
            f"/api/v1/story-bible-versions/{story_version_body['id']}/activate",
            params={"project_id": project_id},
            json={"base_revision": 1, "expected_current_version_id": None},
        )
        assert activated.status_code == 200, activated.text
        current_conflict = await client.post(
            f"/api/v1/story-bible-versions/{story_version_body['id']}/activate",
            params={"project_id": project_id},
            json={"base_revision": 2, "expected_current_version_id": str(uuid4())},
        )
        assert current_conflict.status_code == 409
        assert current_conflict.json()["error"]["code"] == "CURRENT_VERSION_CONFLICT"
        stale = await client.post(
            f"/api/v1/story-bible-versions/{story_version_body['id']}/activate",
            params={"project_id": project_id},
            json={"base_revision": 1, "expected_current_version_id": None},
        )
        assert stale.status_code == 409
        assert stale.json()["error"]["code"] == "REVISION_CONFLICT"

        cross_scope = await client.get(
            f"/api/v1/source-documents/{source_document_id}",
            params={"project_id": other_project_id},
        )
        assert cross_scope.status_code == 404
        await client.delete(f"/api/v1/projects/{project_id}")
        await client.delete(f"/api/v1/projects/{other_project_id}")


@pytest.mark.skipif(
    not os.getenv("TEST_DATABASE_URL"),
    reason="TEST_DATABASE_URL is not configured",
)
async def test_character_bibles_relationships_and_scope(tmp_path: Path) -> None:
    settings = settings_for(tmp_path)
    async with story_client(settings) as client:
        project_id = await create_project(client, "角色 Bible")
        other_project_id = await create_project(client, "角色越界")
        lin = await create_character(client, project_id, "林砚")
        chen = await create_character(client, project_id, "陈默")
        other_character = await create_character(client, other_project_id, "外部角色")
        scene_response = await client.post(
            f"/api/v1/projects/{project_id}/assets",
            json={"asset_type": "scene", "name": "档案室"},
        )
        assert scene_response.status_code == 201

        invalid_asset = await client.post(
            f"/api/v1/projects/{project_id}/character-bibles",
            json={"asset_id": scene_response.json()["id"]},
        )
        assert invalid_asset.status_code == 422
        assert invalid_asset.json()["error"]["code"] == "CHARACTER_BIBLE_ASSET_INVALID"

        bible_ids: list[str] = []
        for asset_id, name in ((lin, "调查者"), (chen, "刑警")):
            response = await client.post(
                f"/api/v1/projects/{project_id}/character-bibles",
                json={"asset_id": asset_id},
            )
            assert response.status_code == 201, response.text
            bible_ids.append(response.json()["id"])
            version = await client.post(
                f"/api/v1/character-bibles/{response.json()['id']}/versions",
                params={"project_id": project_id},
                json={
                    "role_function": name,
                    "public_identity": name,
                    "private_identity": "隐藏身份",
                    "age_context": "成年",
                    "goal": "找到真相",
                    "motivation": "自我保护",
                    "flaw": "过度怀疑",
                    "growth_arc": "学会信任",
                    "key_experience": "旧案",
                    "secret": "拥有未说出的证词",
                    "knowledge_rule": "不知道对方秘密",
                    "restriction_rule": "不主动撒谎",
                    "make_current": True,
                    "base_revision": 1,
                    "expected_current_version_id": None,
                },
            )
            assert version.status_code == 201, version.text

        duplicate_bible = await client.post(
            f"/api/v1/projects/{project_id}/character-bibles",
            json={"asset_id": lin},
        )
        assert duplicate_bible.status_code == 409

        self_relationship = await client.post(
            f"/api/v1/projects/{project_id}/character-relationships",
            json={
                "from_character_asset_id": lin,
                "to_character_asset_id": lin,
                "relation_key": "self",
                "direction_type": "DIRECTED",
            },
        )
        assert self_relationship.status_code == 422

        cross_asset = await client.post(
            f"/api/v1/projects/{project_id}/character-relationships",
            json={
                "from_character_asset_id": lin,
                "to_character_asset_id": other_character,
                "relation_key": "cross",
                "direction_type": "DIRECTED",
            },
        )
        assert cross_asset.status_code == 404

        relationship = await client.post(
            f"/api/v1/projects/{project_id}/character-relationships",
            json={
                "from_character_asset_id": lin,
                "to_character_asset_id": chen,
                "relation_key": "trust",
                "direction_type": "BIDIRECTIONAL",
            },
        )
        assert relationship.status_code == 201, relationship.text
        relationship_id = relationship.json()["id"]
        reverse_duplicate = await client.post(
            f"/api/v1/projects/{project_id}/character-relationships",
            json={
                "from_character_asset_id": chen,
                "to_character_asset_id": lin,
                "relation_key": "trust-reverse",
                "direction_type": "BIDIRECTIONAL",
            },
        )
        assert reverse_duplicate.status_code == 409
        relation_version = await client.post(
            f"/api/v1/character-relationships/{relationship_id}/versions",
            params={"project_id": project_id},
            json={
                "relation_type": "互相试探",
                "summary": "两人互相隐瞒。",
                "intensity": 70,
                "make_current": True,
                "base_revision": 1,
                "expected_current_version_id": None,
            },
        )
        assert relation_version.status_code == 201, relation_version.text

        directed_a = await client.post(
            f"/api/v1/projects/{project_id}/character-relationships",
            json={
                "from_character_asset_id": lin,
                "to_character_asset_id": chen,
                "relation_key": "lin-to-chen",
                "direction_type": "DIRECTED",
            },
        )
        directed_b = await client.post(
            f"/api/v1/projects/{project_id}/character-relationships",
            json={
                "from_character_asset_id": chen,
                "to_character_asset_id": lin,
                "relation_key": "chen-to-lin",
                "direction_type": "DIRECTED",
            },
        )
        assert directed_a.status_code == 201
        assert directed_b.status_code == 201
        listed = await client.get(f"/api/v1/projects/{project_id}/character-bibles")
        assert listed.json()["total"] == 2
        await client.delete(f"/api/v1/projects/{project_id}")
        await client.delete(f"/api/v1/projects/{other_project_id}")


@pytest.mark.skipif(
    not os.getenv("TEST_DATABASE_URL"),
    reason="TEST_DATABASE_URL is not configured",
)
async def test_rule_and_relationship_digests_normalize_enums(tmp_path: Path) -> None:
    settings = settings_for(tmp_path)
    async with story_client(settings) as client:
        project_id = await create_project(client, "摘要规范化")
        base_fields = {
            "premise": "同一故事",
            "rules": [
                {"rule_type": "world", "ordinal": 0, "text": "规则一"},
                {"rule_type": "narrative", "ordinal": 1, "text": "规则二"},
            ],
        }
        first = await client.post(
            f"/api/v1/projects/{project_id}/story-bible/versions",
            json=base_fields,
        )
        second = await client.post(
            f"/api/v1/projects/{project_id}/story-bible/versions",
            json={
                **base_fields,
                "rules": [
                    {"rule_type": "WORLD", "ordinal": 0, "text": "规则一"},
                    {"rule_type": "NARRATIVE", "ordinal": 1, "text": "规则二"},
                ],
            },
        )
        assert first.status_code == 201, first.text
        assert second.status_code == 201, second.text
        assert first.json()["content_digest"] == second.json()["content_digest"]

        first_character = await create_character(client, project_id, "角色一")
        second_character = await create_character(client, project_id, "角色二")
        relationship_digests: list[str] = []
        for index, direction in enumerate(("directed", "bidirectional")):
            relationship = await client.post(
                f"/api/v1/projects/{project_id}/character-relationships",
                json={
                    "from_character_asset_id": first_character,
                    "to_character_asset_id": second_character,
                    "relation_key": f"digest-{index}",
                    "direction_type": direction,
                },
            )
            assert relationship.status_code == 201, relationship.text
            assert relationship.json()["direction_type"] == direction.upper()
            version = await client.post(
                f"/api/v1/character-relationships/{relationship.json()['id']}/versions",
                params={"project_id": project_id},
                json={
                    "relation_type": "同一关系内容",
                    "summary": "同一摘要",
                    "intensity": 50,
                },
            )
            assert version.status_code == 201, version.text
            relationship_digests.append(version.json()["content_digest"])
        assert relationship_digests[0] != relationship_digests[1]
        await client.delete(f"/api/v1/projects/{project_id}")


@pytest.mark.skipif(
    not os.getenv("TEST_DATABASE_URL"),
    reason="TEST_DATABASE_URL is not configured",
)
async def test_outline_overlap_and_structured_script_roundtrip(tmp_path: Path) -> None:
    settings = settings_for(tmp_path)
    async with story_client(settings) as client:
        project_id = await create_project(client, "大纲与结构剧本")
        other_project_id = await create_project(client, "跨项目访问")
        lin = await create_character(client, project_id, "林砚")
        chen = await create_character(client, project_id, "陈默")
        script_id, episode_one_id = await create_script_and_episode(
            client,
            project_id,
            title="第一集",
            content="旧文本第一集正文，不得被结构化流程改写。",
        )
        _, episode_two_id = await create_script_and_episode(
            client,
            project_id,
            title="第二集",
            content="第二集旧文本。",
        )
        _, episode_three_id = await create_script_and_episode(
            client,
            project_id,
            title="第三集",
            content="第三集旧文本。",
        )
        source_response = await client.post(
            f"/api/v1/projects/{project_id}/source-documents",
            json={
                "title": "分集源文",
                "source_kind": "PLAIN_TEXT",
                "text_content": "第一集区间\n\n第二集区间\n\n第三集区间",
            },
        )
        assert source_response.status_code == 201, source_response.text
        source_document_id = source_response.json()["id"]
        version_response = await client.get(
            f"/api/v1/source-documents/{source_document_id}/versions",
            params={"project_id": project_id},
        )
        source_version_id = version_response.json()[0]["id"]
        anchors = (
            await client.get(
                f"/api/v1/source-versions/{source_version_id}/anchors",
                params={"project_id": project_id},
            )
        ).json()

        outline_one = await client.post(
            f"/api/v1/episodes/{episode_one_id}/outline/versions",
            params={"project_id": project_id},
            json={
                "title": "第一集大纲",
                "summary": "林砚发现签名。",
                "characters": [
                    {"character_asset_id": lin, "role_in_episode": "主角", "ordinal": 0},
                    {"character_asset_id": chen, "role_in_episode": "刑警", "ordinal": 1},
                ],
                "sources": [
                    {
                        "source_version_id": source_version_id,
                        "start_codepoint": anchors[0]["start_codepoint"],
                        "end_codepoint": anchors[0]["end_codepoint"],
                        "anchor_digest": anchors[0]["anchor_digest"],
                        "ordinal": 0,
                    }
                ],
                "make_current": True,
                "base_revision": 1,
                "expected_current_version_id": None,
            },
        )
        assert outline_one.status_code == 201, outline_one.text
        outline_one_v2 = await client.post(
            f"/api/v1/episodes/{episode_one_id}/outline/versions",
            params={"project_id": project_id},
            json={
                "title": "第一集大纲（修订）",
                "summary": "林砚确认签名日期。",
                "characters": [
                    {"character_asset_id": lin, "role_in_episode": "主角", "ordinal": 0}
                ],
                "sources": [
                    {
                        "source_version_id": source_version_id,
                        "start_codepoint": anchors[0]["start_codepoint"],
                        "end_codepoint": anchors[0]["end_codepoint"],
                        "anchor_digest": anchors[0]["anchor_digest"],
                        "ordinal": 0,
                    }
                ],
                "make_current": True,
                "base_revision": 2,
                "expected_current_version_id": outline_one.json()["id"],
            },
        )
        assert outline_one_v2.status_code == 201, outline_one_v2.text

        overlap = await client.post(
            f"/api/v1/episodes/{episode_two_id}/outline/versions",
            params={"project_id": project_id},
            json={
                "title": "第二集大纲",
                "sources": [
                    {
                        "source_version_id": source_version_id,
                        "start_codepoint": anchors[0]["start_codepoint"],
                        "end_codepoint": anchors[0]["end_codepoint"],
                        "anchor_digest": anchors[0]["anchor_digest"],
                        "ordinal": 0,
                    }
                ],
                "make_current": True,
                "base_revision": 1,
                "expected_current_version_id": None,
            },
        )
        assert overlap.status_code == 409
        assert overlap.json()["error"]["code"] == "OUTLINE_SOURCE_OVERLAP"

        invalid_anchor = await client.post(
            f"/api/v1/episodes/{episode_two_id}/outline/versions",
            params={"project_id": project_id},
            json={
                "title": "无效锚点",
                "sources": [
                    {
                        "source_version_id": source_version_id,
                        "start_codepoint": anchors[1]["start_codepoint"] + 1,
                        "end_codepoint": anchors[1]["end_codepoint"],
                        "anchor_digest": anchors[1]["anchor_digest"],
                        "ordinal": 0,
                    }
                ],
            },
        )
        assert invalid_anchor.status_code == 422
        assert invalid_anchor.json()["error"]["code"] == "SOURCE_ANCHOR_INVALID"

        outline_two = await client.post(
            f"/api/v1/episodes/{episode_two_id}/outline/versions",
            params={"project_id": project_id},
            json={
                "title": "第二集大纲",
                "sources": [
                    {
                        "source_version_id": source_version_id,
                        "start_codepoint": anchors[1]["start_codepoint"],
                        "end_codepoint": anchors[1]["end_codepoint"],
                        "anchor_digest": anchors[1]["anchor_digest"],
                        "ordinal": 0,
                    }
                ],
                "make_current": True,
                "base_revision": 1,
                "expected_current_version_id": None,
            },
        )
        assert outline_two.status_code == 201, outline_two.text

        no_source_outline = await client.post(
            f"/api/v1/episodes/{episode_three_id}/outline/versions",
            params={"project_id": project_id},
            json={
                "title": "原创大纲",
                "make_current": True,
                "base_revision": 1,
                "expected_current_version_id": None,
            },
        )
        assert no_source_outline.status_code == 201, no_source_outline.text

        plain = await client.post(
            f"/api/v1/episodes/{episode_one_id}/structured-script/versions",
            params={"project_id": project_id},
            json={
                "format_tier": "PLAIN_TEXT",
                "legacy_script_id": script_id,
                "make_current": True,
                "base_revision": 1,
                "expected_current_version_id": None,
            },
        )
        assert plain.status_code == 201, plain.text
        plain_body = plain.json()
        assert plain_body["plain_text"] == "旧文本第一集正文，不得被结构化流程改写。"
        assert plain_body["scenes"] == []

        invalid_plain = await client.post(
            f"/api/v1/episodes/{episode_one_id}/structured-script/versions",
            params={"project_id": project_id},
            json={
                "format_tier": "PLAIN_TEXT",
                "scenes": [{"scene_key": str(UUID(int=1)), "scene_order": 0, "heading": "非法"}],
            },
        )
        assert invalid_plain.status_code == 422
        assert invalid_plain.json()["error"]["code"] == "STRUCTURED_SCRIPT_INVALID"
        empty_structured = await client.post(
            f"/api/v1/episodes/{episode_one_id}/structured-script/versions",
            params={"project_id": project_id},
            json={"format_tier": "STRUCTURED", "scenes": []},
        )
        assert empty_structured.status_code == 422
        assert empty_structured.json()["error"]["code"] == "STRUCTURED_SCRIPT_INVALID"
        duplicate_line_key = await client.post(
            f"/api/v1/episodes/{episode_one_id}/structured-script/versions",
            params={"project_id": project_id},
            json={
                "format_tier": "STRUCTURED",
                "scenes": [
                    {
                        "scene_key": str(UUID(int=51)),
                        "scene_order": 0,
                        "heading": "重复行键",
                        "blocks": [
                            {
                                "block_key": str(UUID(int=52)),
                                "block_order": 0,
                                "block_type": "ACTION",
                                "text": "动作",
                                "lines": [
                                    {
                                        "line_key": str(UUID(int=53)),
                                        "line_order": 0,
                                        "line_type": "ACTION",
                                        "text": "第一行",
                                    },
                                    {
                                        "line_key": str(UUID(int=53)),
                                        "line_order": 1,
                                        "line_type": "ACTION",
                                        "text": "重复键",
                                    },
                                ],
                            }
                        ],
                    }
                ],
            },
        )
        assert duplicate_line_key.status_code == 422
        assert duplicate_line_key.json()["error"]["code"] == "STRUCTURED_SCRIPT_INVALID"

        scene_one = {
            "scene_key": str(UUID(int=11)),
            "scene_order": 0,
            "heading": "内景 档案室 夜",
            "location_text": "档案室",
            "interior_exterior": "INT",
            "time_text": "夜",
            "source_version_id": source_version_id,
            "start_codepoint": anchors[0]["start_codepoint"],
            "end_codepoint": anchors[0]["end_codepoint"],
            "anchor_digest": anchors[0]["anchor_digest"],
        }
        scene_two = {
            "scene_key": str(UUID(int=12)),
            "scene_order": 1,
            "heading": "外景 警局门口 雨",
            "location_text": "警局门口",
            "interior_exterior": "EXT",
            "time_text": "雨夜",
        }
        blocks = [
            {
                "block_key": str(UUID(int=21)),
                "block_order": 0,
                "block_type": "ACTION",
                "text": "林砚翻开旧卷宗。",
                "lines": [
                    {
                        "line_key": str(UUID(int=31)),
                        "line_order": 0,
                        "line_type": "ACTION",
                        "text": "纸页在冷光下发亮。",
                    }
                ],
            },
            {
                "block_key": str(UUID(int=22)),
                "block_order": 1,
                "block_type": "DIALOGUE",
                "text": "林砚发现签名。",
                "lines": [
                    {
                        "line_key": str(UUID(int=32)),
                        "line_order": 0,
                        "line_type": "DIALOGUE",
                        "speaker_asset_id": lin,
                        "text": "这是我的名字。",
                        "estimated_duration_ms": 1800,
                    }
                ],
            },
        ]
        scene_one["blocks"] = blocks
        scene_two["blocks"] = [
            {
                "block_key": str(UUID(int=23)),
                "block_order": 0,
                "block_type": "ACTION",
                "text": "陈默在雨里等候。",
                "lines": [
                    {
                        "line_key": str(UUID(int=33)),
                        "line_order": 0,
                        "line_type": "ACTION",
                        "text": "雨滴砸在台阶上。",
                    }
                ],
            },
            {
                "block_key": str(UUID(int=24)),
                "block_order": 1,
                "block_type": "DIALOGUE",
                "text": "两人对峙。",
                "lines": [
                    {
                        "line_key": str(UUID(int=34)),
                        "line_order": 0,
                        "line_type": "DIALOGUE",
                        "speaker_asset_id": chen,
                        "text": "你不该继续查。",
                        "estimated_duration_ms": 1600,
                    }
                ],
            },
        ]
        structured = await client.post(
            f"/api/v1/episodes/{episode_one_id}/structured-script/versions",
            params={"project_id": project_id},
            json={
                "format_tier": "STRUCTURED",
                "legacy_script_id": script_id,
                "source_version_id": source_version_id,
                "outline_version_id": outline_one_v2.json()["id"],
                "scenes": [scene_one, scene_two],
                "make_current": True,
                "base_revision": 2,
                "expected_current_version_id": plain_body["id"],
            },
        )
        assert structured.status_code == 201, structured.text
        structured_body = structured.json()
        assert len(structured_body["scenes"]) == 2
        assert sum(len(scene["blocks"]) for scene in structured_body["scenes"]) == 4
        assert (
            sum(
                len(block["lines"])
                for scene in structured_body["scenes"]
                for block in scene["blocks"]
            )
            == 4
        )

        versions_before_invalid = await client.get(
            f"/api/v1/episodes/{episode_one_id}/structured-script/versions",
            params={"project_id": project_id},
        )
        invalid_speaker = await client.post(
            f"/api/v1/episodes/{episode_one_id}/structured-script/versions",
            params={"project_id": project_id},
            json={
                "format_tier": "STRUCTURED",
                "scenes": [
                    {
                        "scene_key": str(UUID(int=41)),
                        "scene_order": 0,
                        "heading": "非法角色",
                        "blocks": [
                            {
                                "block_key": str(UUID(int=42)),
                                "block_order": 0,
                                "block_type": "DIALOGUE",
                                "text": "非法",
                                "lines": [
                                    {
                                        "line_key": str(UUID(int=43)),
                                        "line_order": 0,
                                        "line_type": "DIALOGUE",
                                        "speaker_asset_id": (
                                            await client.post(
                                                f"/api/v1/projects/{project_id}/assets",
                                                json={"asset_type": "scene", "name": "不是角色"},
                                            )
                                        ).json()["id"],
                                        "text": "不存在",
                                    }
                                ],
                            }
                        ],
                    }
                ],
            },
        )
        assert invalid_speaker.status_code == 422
        assert invalid_speaker.json()["error"]["code"] == "SCRIPT_SPEAKER_INVALID"
        versions_after_invalid = await client.get(
            f"/api/v1/episodes/{episode_one_id}/structured-script/versions",
            params={"project_id": project_id},
        )
        assert len(versions_after_invalid.json()) == len(versions_before_invalid.json())

        activate_plain = await client.post(
            f"/api/v1/structured-script-versions/{plain_body['id']}/activate",
            params={"project_id": project_id},
            json={
                "base_revision": 3,
                "expected_current_version_id": structured_body["id"],
            },
        )
        assert activate_plain.status_code == 200, activate_plain.text
        activate_structured = await client.post(
            f"/api/v1/structured-script-versions/{structured_body['id']}/activate",
            params={"project_id": project_id},
            json={
                "base_revision": 4,
                "expected_current_version_id": plain_body["id"],
            },
        )
        assert activate_structured.status_code == 200, activate_structured.text

        legacy = await client.get(f"/api/v1/scripts/{script_id}")
        assert legacy.json()["content"] == "旧文本第一集正文，不得被结构化流程改写。"
        cross_structured = await client.get(
            f"/api/v1/structured-script-versions/{structured_body['id']}",
            params={"project_id": other_project_id},
        )
        assert cross_structured.status_code == 404

        await client.delete(f"/api/v1/projects/{project_id}")
        await client.delete(f"/api/v1/projects/{other_project_id}")
