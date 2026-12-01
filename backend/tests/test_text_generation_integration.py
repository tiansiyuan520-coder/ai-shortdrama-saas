import json
import os
from collections.abc import AsyncIterator
from contextlib import asynccontextmanager
from pathlib import Path

import pytest
from httpx import ASGITransport, AsyncClient

from app.core.config import Settings
from app.infrastructure.database import Database
from app.infrastructure.structured_extraction import StructuredExtractionResult
from app.main import create_app
from app.schemas.text_generation import (
    CharacterCardOutput,
    ContinuityCheckOutput,
    EpisodeOutlineOutput,
    LocalRewriteOutput,
    ScriptDraftOutput,
    StoryboardBreakdownOutput,
    StoryDirectionCardOutput,
    TextGenerationRequest,
)

pytestmark = pytest.mark.integration


class NoopCache:
    async def check(self) -> float:
        return 1.0

    async def aclose(self) -> None:
        return None


class FakeExtraction:
    """Deterministic structured model stand-in for automated tests only."""

    def __init__(self) -> None:
        self.calls = 0
        self.next_error: Exception | None = None
        self.model_settings: list[dict[str, object] | None] = []
        self.script_json_content = False

    async def run(
        self,
        output_type,
        *,
        system_prompt,
        payload,
        model_settings=None,
    ):  # type: ignore[no-untyped-def]
        self.calls += 1
        self.model_settings.append(model_settings)
        if self.next_error is not None:
            error = self.next_error
            self.next_error = None
            raise error
        if output_type is StoryDirectionCardOutput:
            output = StoryDirectionCardOutput(
                premise="一名离婚女律师在旧城区接手拆迁案，发现对方律师是失联七年的初恋。",
                theme="重建信任",
                logline="一场拆迁官司让旧情人与旧伤一起回到法庭。",
                worldview="当代中国南方旧城区",
                core_conflict="职业底线与私人情感的正面冲突",
                narrative_voice="克制、锋利、留白",
                tone="都市情感",
                visual_premise="雨夜与旧楼灯光的冷暖对照",
            )
        elif output_type is CharacterCardOutput:
            output = CharacterCardOutput(
                role_function="主角",
                public_identity="执业十二年的离婚律师",
                private_identity="害怕再次被抛弃的人",
                age_context="35 岁",
                goal="赢下拆迁案并守住事务所",
                motivation="证明自己不需要任何人",
                flaw="用胜负掩盖脆弱",
                growth_arc="从控制到信任",
                key_experience="七年前的离开成为心结",
                secret="仍保留当年的求婚戒指",
                knowledge_rule="只知道公开卷宗信息",
                restriction_rule="不得越过职业伦理",
            )
        elif output_type is EpisodeOutlineOutput:
            output = EpisodeOutlineOutput(
                title="第一集 旧案重开",
                hook="开庭前夜，被告方换成了她最不想见的人。",
                summary="女主接下旧城区拆迁案，与初恋律师在庭前会议交锋。",
                core_event="第一场庭前会议",
                conflict="情感与立场的双重对立",
                climax="对方亮出她当年的履历瑕疵",
                ending_hook="她发现卷宗里有一张自己七年前的照片。",
                target_duration_seconds=90,
            )
        elif output_type is ScriptDraftOutput:
            content = (
                json.dumps(
                    {
                        "scene": {
                            "scene_no": "场景一",
                            "slug": "旧城区法院 走廊",
                            "time": "夜 内",
                            "location": "旧城区法院走廊",
                        },
                        "beats": [
                            {
                                "action": "灯管闪烁。苏晚停在拐角。",
                                "dialogue": [
                                    {
                                        "character": "苏晚",
                                        "line": "七年没见，你连一句开场白都省了。",
                                    },
                                    {
                                        "character": "江临",
                                        "line": "在法庭上，开场白值钱。",
                                    },
                                ],
                            }
                        ],
                    },
                    ensure_ascii=False,
                )
                if self.script_json_content
                else (
                    "场景一 旧城区法院 走廊 夜 内\n"
                    "灯管闪烁。苏晚抱紧卷宗，脚步停在拐角。\n"
                    "苏晚：七年没见，你连一句开场白都省了。\n"
                    "江临：在法庭上，开场白值钱。\n"
                )
            )
            output = ScriptDraftOutput(
                title="第一集 旧案重开",
                summary="庭前会议前的短场景",
                content=content,
            )
        elif output_type is ContinuityCheckOutput:
            output = ContinuityCheckOutput(findings=[])
        elif output_type is StoryboardBreakdownOutput:
            output = StoryboardBreakdownOutput(
                summary="走廊相遇拆为三个镜头",
                shots=[
                    {
                        "ordinal": 0,
                        "shot_size": "全景",
                        "camera_movement": "缓推",
                        "visual_action": "苏晚停在走廊拐角，灯管闪烁。",
                        "dialogue_summary": "",
                        "transition": "切",
                        "estimated_duration_ms": 3200,
                    },
                    {
                        "ordinal": 1,
                        "shot_size": "近景",
                        "camera_movement": "固定",
                        "visual_action": "江临从阴影里出现。",
                        "dialogue_summary": "在法庭上，开场白值钱。",
                        "transition": "切",
                        "estimated_duration_ms": 2800,
                    },
                ],
            )
        elif output_type is LocalRewriteOutput:
            output = LocalRewriteOutput(
                summary="加强台词对抗性",
                suggestions=[
                    {
                        "target_label": "苏晚对白",
                        "original_excerpt": "七年没见，你连一句开场白都省了。",
                        "suggested_text": "七年没见，你连一句开场白都懒得给？",
                        "rationale": "把陈述改为反问，更符合人物锋利语气。",
                    }
                ],
            )
        else:
            raise AssertionError(f"unexpected output type {output_type}")
        return StructuredExtractionResult(
            output=output,
            model_name="deepseek-chat",
            input_tokens=120,
            output_tokens=64,
            duration_ms=850,
        )


@asynccontextmanager
async def app_client(settings: Settings) -> AsyncIterator[AsyncClient]:
    database = Database(settings)
    app = create_app(settings=settings, database=database, cache=NoopCache())  # type: ignore[arg-type]
    async with app.router.lifespan_context(app):
        async with AsyncClient(
            transport=ASGITransport(app=app),
            base_url="http://text-generation",
            timeout=30,
        ) as client:
            yield client


def settings_for(tmp_path: Path, **overrides: object) -> Settings:
    values: dict[str, object] = {
        "environment": "test",
        "database_url": os.environ["TEST_DATABASE_URL"],
        "database_pool_size": 4,
        "media_root": str(tmp_path / "media"),
        "agent_provider": "deepseek",
        "agent_model": "deepseek-chat",
        "agent_api_key": "test-only-key",
    }
    values.update(overrides)
    return Settings(**values)  # type: ignore[arg-type]


async def create_project(client: AsyncClient, name: str) -> dict:
    response = await client.post(
        "/api/v1/projects",
        json={"name": name, "content_mode": "drama", "planned_episode_count": 1},
    )
    assert response.status_code == 201, response.text
    return response.json()


async def create_script_and_episode(client: AsyncClient, project_id: str) -> tuple[dict, dict]:
    script = await client.post(
        f"/api/v1/projects/{project_id}/scripts",
        json={"title": "主剧本", "content": ""},
    )
    assert script.status_code == 201, script.text
    episode = await client.post(
        f"/api/v1/projects/{project_id}/episodes",
        json={
            "script_id": script.json()["id"],
            "title": "第一集",
            "content": "苏晚走进法院走廊，遇到江临。",
        },
    )
    assert episode.status_code == 201, episode.text
    return script.json(), episode.json()


async def generate(
    client: AsyncClient,
    project_id: str,
    *,
    task_type: str,
    target_type: str,
    target_id: str,
    goal: str,
    key: str,
    quality: str = "FAST",
) -> dict:
    response = await client.post(
        f"/api/v1/projects/{project_id}/text-generation/drafts/generate",
        headers={"Idempotency-Key": key},
        json={
            "task_type": task_type,
            "target_type": target_type,
            "target_id": target_id,
            "goal": goal,
            "quality": quality,
        },
    )
    assert response.status_code == 201, response.text
    return response.json()


@pytest.mark.skipif(not os.getenv("TEST_DATABASE_URL"), reason="TEST_DATABASE_URL missing")
async def test_story_outline_script_accept_chain(tmp_path: Path) -> None:
    settings = settings_for(tmp_path)
    async with app_client(settings) as client:
        extractor = FakeExtraction()
        client._transport.app.state.structured_extraction = extractor  # type: ignore[attr-defined]
        project = await create_project(client, "文本生成闭环项目")
        project_id = project["id"]
        script, episode = await create_script_and_episode(client, project_id)

        story = await generate(
            client,
            project_id,
            task_type="STORY_DIRECTION_CARD",
            target_type="PROJECT",
            target_id=project_id,
            goal="围绕旧城区拆迁案与失联初恋写一个都市情感短剧方向",
            key="story-001",
        )
        assert story["status"] == "DRAFT"
        assert story["revision"]["model_name"] == "deepseek-chat"
        assert story["revision"]["structured_payload"]["premise"].startswith("一名离婚女律师")
        assert story["accept_mode"] == "STORY_BIBLE_VERSION"
        assert story["impact"]["episodes"] == 1
        assert extractor.model_settings[-1] == {"temperature": 0.35, "max_tokens": 3000}

        edited = await client.post(
            f"/api/v1/projects/{project_id}/text-generation/drafts/{story['id']}/revise",
            json={
                "structured_payload": {
                    **story["revision"]["structured_payload"],
                    "theme": "重建信任（人工修订）",
                },
                "note": "补充主题",
            },
        )
        assert edited.status_code == 200, edited.text
        edited_body = edited.json()
        assert edited_body["current_revision_no"] == 2
        assert edited_body["revision"]["origin"] == "USER_EDIT"
        assert "重建信任" in edited_body["revision"]["diff_vs_previous"]

        accepted = await client.post(
            f"/api/v1/projects/{project_id}/text-generation/drafts/{story['id']}/accept",
            json={"expected_revision_no": 2},
        )
        assert accepted.status_code == 200, accepted.text
        accepted_body = accepted.json()
        assert accepted_body["accepted_version_type"] == "STORY_BIBLE_VERSION"
        assert accepted_body["accepted_version_id"]

        repeat = await client.post(
            f"/api/v1/projects/{project_id}/text-generation/drafts/{story['id']}/accept",
            json={"expected_revision_no": 2},
        )
        assert repeat.status_code == 200, repeat.text
        assert repeat.json()["already_applied"] is True
        assert repeat.json()["accepted_version_id"] == accepted_body["accepted_version_id"]

        bible_versions = await client.get(f"/api/v1/projects/{project_id}/story-bible/versions")
        assert bible_versions.status_code == 200, bible_versions.text
        rows = bible_versions.json()
        assert len(rows) == 1
        assert rows[0]["theme"] == "重建信任（人工修订）"

        outline = await generate(
            client,
            project_id,
            task_type="EPISODE_OUTLINE",
            target_type="EPISODE",
            target_id=episode["id"],
            goal="把旧案与初恋冲突拆成第一集大纲",
            key="outline-001",
        )
        assert outline["revision"]["diff_vs_previous"]
        outline_accept = await client.post(
            f"/api/v1/projects/{project_id}/text-generation/drafts/{outline['id']}/accept",
            json={"expected_revision_no": outline["current_revision_no"]},
        )
        assert outline_accept.status_code == 200, outline_accept.text
        assert outline_accept.json()["accepted_version_type"] == "EPISODE_OUTLINE_VERSION"

        outline_versions = await client.get(
            f"/api/v1/episodes/{episode['id']}/outline/versions?project_id={project_id}"
        )
        assert outline_versions.status_code == 200, outline_versions.text
        assert outline_versions.json()[0]["title"] == "第一集 旧案重开"

        script_draft = await generate(
            client,
            project_id,
            task_type="SCRIPT_DRAFT",
            target_type="EPISODE",
            target_id=episode["id"],
            goal="写出庭前会议前走廊相遇的剧本草稿",
            key="script-001",
        )
        script_accept = await client.post(
            f"/api/v1/projects/{project_id}/text-generation/drafts/{script_draft['id']}/accept",
            json={"expected_revision_no": script_draft["current_revision_no"]},
        )
        assert script_accept.status_code == 200, script_accept.text
        assert script_accept.json()["accepted_version_type"] == "SCRIPT_REVISION"

        script_after = await client.get(f"/api/v1/scripts/{script['id']}")
        assert script_after.status_code == 200, script_after.text
        assert script_after.json()["current_revision"] == 2
        revisions = await client.get(f"/api/v1/scripts/{script['id']}/revisions")
        assert revisions.status_code == 200, revisions.text
        assert "江临" in revisions.json()[0]["content"]

        listed = await client.get(f"/api/v1/projects/{project_id}/text-generation/drafts")
        assert listed.status_code == 200, listed.text
        assert listed.json()["total"] == 3
        assert {item["status"] for item in listed.json()["items"]} == {"ACCEPTED"}


@pytest.mark.skipif(not os.getenv("TEST_DATABASE_URL"), reason="TEST_DATABASE_URL missing")
async def test_text_generation_authorization_source_scope_and_deep_profile(
    tmp_path: Path,
) -> None:
    settings = settings_for(tmp_path)
    async with app_client(settings) as client:
        extractor = FakeExtraction()
        client._transport.app.state.structured_extraction = extractor  # type: ignore[attr-defined]
        project = await create_project(client, "文本生成权限项目")
        other = await create_project(client, "文本生成来源项目")
        _script, episode = await create_script_and_episode(client, project["id"])

        other_source = await client.post(
            f"/api/v1/projects/{other['id']}/source-documents",
            json={
                "title": "另一项目源文",
                "source_kind": "PLAIN_TEXT",
                "text_content": "这段源文不属于目标项目。",
            },
        )
        assert other_source.status_code == 201, other_source.text
        other_version = await client.get(
            f"/api/v1/source-documents/{other_source.json()['id']}/versions",
            params={"project_id": other["id"]},
        )
        assert other_version.status_code == 200, other_version.text
        other_version_id = other_version.json()[0]["id"]

        cross_source = await client.post(
            f"/api/v1/projects/{project['id']}/text-generation/drafts/generate",
            headers={"Idempotency-Key": "source-scope-001"},
            json={
                "task_type": "STORY_DIRECTION_CARD",
                "target_type": "PROJECT",
                "target_id": project["id"],
                "goal": "使用跨项目源文",
                "source_version_id": other_version_id,
            },
        )
        assert cross_source.status_code == 409, cross_source.text
        assert (
            cross_source.json()["error"]["code"] == "TEXT_GENERATION_SOURCE_VERSION_SCOPE_CONFLICT"
        )

        source = await client.post(
            f"/api/v1/projects/{project['id']}/source-documents",
            json={
                "title": "当前项目旧版源文",
                "source_kind": "PLAIN_TEXT",
                "text_content": "旧版源文：雨夜档案。",
            },
        )
        assert source.status_code == 201, source.text
        source_versions = await client.get(
            f"/api/v1/source-documents/{source.json()['id']}/versions",
            params={"project_id": project["id"]},
        )
        assert source_versions.status_code == 200, source_versions.text
        source_version_id = source_versions.json()[0]["id"]

        draft = await client.post(
            f"/api/v1/projects/{project['id']}/text-generation/drafts/generate",
            headers={"Idempotency-Key": "source-valid-001"},
            json={
                "task_type": "STORY_DIRECTION_CARD",
                "target_type": "PROJECT",
                "target_id": project["id"],
                "goal": "基于指定旧版源文生成",
                "source_version_id": source_version_id,
                "quality": "DEEP",
            },
        )
        assert draft.status_code == 201, draft.text
        assert draft.json()["revision"]["source_version_id"] == source_version_id
        assert extractor.model_settings[-1] == {"temperature": 0.15, "max_tokens": 6000}

        uninvited = {"X-Actor-Ref": "uninvited-user"}
        draft_id = draft.json()["id"]
        attempts = [
            ("get", f"/api/v1/projects/{project['id']}/text-generation/drafts/{draft_id}", None),
            (
                "post",
                f"/api/v1/projects/{project['id']}/text-generation/drafts/{draft_id}/regenerate",
                {"quality": "FAST"},
            ),
            (
                "post",
                f"/api/v1/projects/{project['id']}/text-generation/drafts/{draft_id}/revise",
                {"structured_payload": draft.json()["revision"]["structured_payload"], "note": "x"},
            ),
            (
                "post",
                f"/api/v1/projects/{project['id']}/text-generation/drafts/{draft_id}/accept",
                {},
            ),
            (
                "post",
                f"/api/v1/projects/{project['id']}/text-generation/drafts/{draft_id}/reject",
                {"reason": "x"},
            ),
        ]
        for method, path, body in attempts:
            response = await client.request(method, path, headers=uninvited, json=body)
            assert response.status_code == 403, response.text
            assert response.json()["error"]["code"] == "PROJECT_ACCESS_DENIED"

        still_draft = await client.get(
            f"/api/v1/projects/{project['id']}/text-generation/drafts/{draft_id}"
        )
        assert still_draft.status_code == 200
        assert still_draft.json()["status"] == "DRAFT"


@pytest.mark.skipif(not os.getenv("TEST_DATABASE_URL"), reason="TEST_DATABASE_URL missing")
async def test_reject_negative_scope_and_model_failure(tmp_path: Path) -> None:
    settings = settings_for(tmp_path)
    async with app_client(settings) as client:
        extractor = FakeExtraction()
        client._transport.app.state.structured_extraction = extractor  # type: ignore[attr-defined]
        project = await create_project(client, "文本生成负向项目A")
        other = await create_project(client, "文本生成负向项目B")
        project_id = project["id"]
        _script, episode = await create_script_and_episode(client, project["id"])

        rejected = await generate(
            client,
            project["id"],
            task_type="EPISODE_OUTLINE",
            target_type="EPISODE",
            target_id=episode["id"],
            goal="只为验证放弃，不产生正式版本",
            key="reject-001",
        )
        reject_resp = await client.post(
            f"/api/v1/projects/{project['id']}/text-generation/drafts/{rejected['id']}/reject",
            json={"reason": "方向不对"},
        )
        assert reject_resp.status_code == 200, reject_resp.text
        assert reject_resp.json()["status"] == "REJECTED"
        accept_rejected = await client.post(
            f"/api/v1/projects/{project['id']}/text-generation/drafts/{rejected['id']}/accept",
            json={},
        )
        assert accept_rejected.status_code == 409, accept_rejected.text
        assert accept_rejected.json()["error"]["code"] == "TEXT_GENERATION_DRAFT_REJECTED"
        versions = await client.get(
            f"/api/v1/episodes/{episode['id']}/outline/versions?project_id={project_id}"
        )
        assert versions.status_code == 200, versions.text
        assert versions.json() == []

        cross = await client.post(
            f"/api/v1/projects/{project['id']}/text-generation/drafts/generate",
            headers={"Idempotency-Key": "scope-001"},
            json={
                "task_type": "EPISODE_OUTLINE",
                "target_type": "EPISODE",
                "target_id": episode["id"],
                "goal": "尝试跨项目业务 ID",
            },
        )
        assert cross.status_code == 201, cross.text
        cross_accept = await client.post(
            f"/api/v1/projects/{other['id']}/text-generation/drafts/{cross.json()['id']}/accept",
            json={},
        )
        assert cross_accept.status_code == 404, cross_accept.text
        cross_list = await client.get(f"/api/v1/projects/{other['id']}/text-generation/drafts")
        assert cross_list.status_code == 200
        assert cross_list.json()["total"] == 0

        from app.infrastructure.pydantic_ai_runtime import AgentRuntimeError

        extractor.next_error = AgentRuntimeError("MODEL_TIMEOUT", "模型调用超时")
        failed = await client.post(
            f"/api/v1/projects/{project['id']}/text-generation/drafts/generate",
            headers={"Idempotency-Key": "failure-001"},
            json={
                "task_type": "SCRIPT_DRAFT",
                "target_type": "EPISODE",
                "target_id": episode["id"],
                "goal": "触发模型超时",
            },
        )
        assert failed.status_code == 503, failed.text
        assert failed.json()["error"]["code"] == "MODEL_TIMEOUT"
        after = await client.get(f"/api/v1/projects/{project['id']}/text-generation/drafts")
        assert all(
            item["task_type"] != "SCRIPT_DRAFT" or item["status"] != "ACCEPTED"
            for item in after.json()["items"]
        )

        unavailable_settings = settings_for(tmp_path, agent_model="", agent_api_key="")
        async with app_client(unavailable_settings) as offline:
            offline._transport.app.state.structured_extraction = extractor  # type: ignore[attr-defined]
            cap = await offline.get(f"/api/v1/projects/{project['id']}/text-generation/capability")
            assert cap.status_code == 200, cap.text
            assert cap.json()["available"] is False
            assert cap.json()["cost"]["status"] == "LEDGER_UNAVAILABLE"
            blocked = await offline.post(
                f"/api/v1/projects/{project['id']}/text-generation/drafts/generate",
                headers={"Idempotency-Key": "unavailable-001"},
                json={
                    "task_type": "EPISODE_OUTLINE",
                    "target_type": "EPISODE",
                    "target_id": episode["id"],
                    "goal": "模型不可用",
                },
            )
            assert blocked.status_code == 503, blocked.text
            assert blocked.json()["error"]["code"] == "TEXT_GENERATION_MODEL_UNAVAILABLE"


@pytest.mark.skipif(not os.getenv("TEST_DATABASE_URL"), reason="TEST_DATABASE_URL missing")
async def test_idempotency_character_and_preview_only_modes(tmp_path: Path) -> None:
    settings = settings_for(tmp_path)
    async with app_client(settings) as client:
        extractor = FakeExtraction()
        client._transport.app.state.structured_extraction = extractor  # type: ignore[attr-defined]
        project = await create_project(client, "文本生成幂等项目")
        project_id = project["id"]
        asset = await client.post(
            f"/api/v1/projects/{project_id}/assets",
            json={"asset_type": "character", "name": "苏晚", "description": "离婚律师"},
        )
        assert asset.status_code == 201, asset.text
        payload = TextGenerationRequest(
            task_type="CHARACTER_CARD",
            target_type="ASSET",
            target_id=asset.json()["id"],
            goal="补全女主的角色卡",
        )
        body = {
            "task_type": payload.task_type,
            "target_type": payload.target_type,
            "target_id": str(payload.target_id),
            "goal": payload.goal,
        }
        first = await client.post(
            f"/api/v1/projects/{project_id}/text-generation/drafts/generate",
            headers={"Idempotency-Key": "character-001"},
            json=body,
        )
        assert first.status_code == 201, first.text
        calls_after_first = extractor.calls
        second = await client.post(
            f"/api/v1/projects/{project_id}/text-generation/drafts/generate",
            headers={"Idempotency-Key": "character-001"},
            json=body,
        )
        assert second.status_code == 201, second.text
        assert second.json()["id"] == first.json()["id"]
        assert extractor.calls == calls_after_first

        reused = await client.post(
            f"/api/v1/projects/{project_id}/text-generation/drafts/generate",
            headers={"Idempotency-Key": "character-001"},
            json={**body, "goal": "不同的目标"},
        )
        assert reused.status_code == 409, reused.text
        assert reused.json()["error"]["code"] == "IDEMPOTENCY_KEY_REUSED"

        accepted = await client.post(
            f"/api/v1/projects/{project_id}/text-generation/drafts/{first.json()['id']}/accept",
            json={"expected_revision_no": 1},
        )
        assert accepted.status_code == 200, accepted.text
        assert accepted.json()["accepted_version_type"] == "CHARACTER_BIBLE_VERSION"
        bibles = await client.get(f"/api/v1/projects/{project_id}/character-bibles")
        assert bibles.status_code == 200, bibles.text
        bible = bibles.json()["items"][0]
        versions = await client.get(
            f"/api/v1/character-bibles/{bible['id']}/versions?project_id={project_id}"
        )
        assert versions.status_code == 200, versions.text
        assert versions.json()[0]["role_function"] == "主角"

        _script, episode = await create_script_and_episode(client, project_id)
        breakdown = await generate(
            client,
            project_id,
            task_type="STORYBOARD_BREAKDOWN",
            target_type="EPISODE",
            target_id=episode["id"],
            goal="把第一集走廊相遇拆成镜头",
            key="storyboard-001",
        )
        preview = await client.post(
            f"/api/v1/projects/{project_id}/text-generation/drafts/{breakdown['id']}/accept",
            json={},
        )
        assert preview.status_code == 409, preview.text
        assert preview.json()["error"]["code"] == "TEXT_GENERATION_ACCEPT_NOT_SUPPORTED"

        mismatch = await client.post(
            f"/api/v1/projects/{project_id}/text-generation/drafts/generate",
            headers={"Idempotency-Key": "mismatch-001"},
            json={
                "task_type": "CHARACTER_CARD",
                "target_type": "EPISODE",
                "target_id": episode["id"],
                "goal": "错误的任务与目标组合",
            },
        )
        assert mismatch.status_code == 422, mismatch.text
        assert mismatch.json()["error"]["code"] == "TEXT_GENERATION_TASK_TARGET_MISMATCH"

        stale = await client.post(
            f"/api/v1/projects/{project_id}/text-generation/drafts/{first.json()['id']}/revise",
            json={"structured_payload": {"goal": "已接受后不能修改"}, "note": "x"},
        )
        assert stale.status_code == 409, stale.text


@pytest.mark.skipif(not os.getenv("TEST_DATABASE_URL"), reason="TEST_DATABASE_URL missing")
async def test_regenerate_script_normalizes_structured_content(tmp_path: Path) -> None:
    settings = settings_for(tmp_path)
    async with app_client(settings) as client:
        extractor = FakeExtraction()
        client._transport.app.state.structured_extraction = extractor  # type: ignore[attr-defined]
        project = await create_project(client, "重新生成剧本收敛项目")
        script, episode = await create_script_and_episode(client, project["id"])
        draft = await generate(
            client,
            project["id"],
            task_type="SCRIPT_DRAFT",
            target_type="EPISODE",
            target_id=episode["id"],
            goal="生成走廊相遇剧本",
            key="script-regenerate-001",
        )
        extractor.script_json_content = True
        regenerated = await client.post(
            f"/api/v1/projects/{project['id']}/text-generation/drafts/{draft['id']}/regenerate",
            json={"quality": "DEEP"},
        )
        assert regenerated.status_code == 200, regenerated.text
        content = regenerated.json()["revision"]["structured_payload"]["content"]
        assert not content.lstrip().startswith("{")
        assert "苏晚：七年没见" in content
        assert extractor.model_settings[-1] == {"temperature": 0.15, "max_tokens": 6000}

        accepted = await client.post(
            f"/api/v1/projects/{project['id']}/text-generation/drafts/{draft['id']}/accept",
            json={"expected_revision_no": regenerated.json()["current_revision_no"]},
        )
        assert accepted.status_code == 200, accepted.text
        revisions = await client.get(f"/api/v1/scripts/{script['id']}/revisions")
        assert revisions.status_code == 200, revisions.text
        assert not revisions.json()[0]["content"].lstrip().startswith("{")
