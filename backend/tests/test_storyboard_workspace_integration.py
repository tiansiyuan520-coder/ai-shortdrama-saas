import asyncio
import os
from collections.abc import AsyncIterator
from contextlib import asynccontextmanager
from pathlib import Path
from uuid import UUID, uuid4

import pytest
from httpx import ASGITransport, AsyncClient
from sqlalchemy import update
from sqlalchemy.exc import DBAPIError

from app.core.config import Settings
from app.infrastructure.database import Database
from app.infrastructure.production_storyboard_models import (
    SceneVersion,
    StoryboardPanel,
)
from app.main import create_app

pytestmark = pytest.mark.integration


class NoopCache:
    async def check(self) -> float:
        return 1.0

    async def aclose(self) -> None:
        return None


@asynccontextmanager
async def storyboard_client(settings: Settings) -> AsyncIterator[AsyncClient]:
    database = Database(settings)
    app = create_app(settings=settings, database=database, cache=NoopCache())  # type: ignore[arg-type]
    async with app.router.lifespan_context(app):
        transport = ASGITransport(app=app)
        async with AsyncClient(
            transport=transport,
            base_url="http://storyboard",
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
        json={"name": name, "content_mode": "drama", "planned_episode_count": 2},
    )
    assert response.status_code == 201, response.text
    return response.json()["id"]


async def set_production(
    client: AsyncClient,
    project_id: str,
    production_type: str,
    route: str,
) -> None:
    response = await client.patch(
        f"/api/v1/projects/{project_id}/production-profile",
        json={
            "base_revision": 1,
            "production_type": production_type,
            "generation_route": route,
            "capability_status": "READY",
        },
    )
    assert response.status_code == 200, response.text


async def create_asset(
    client: AsyncClient,
    project_id: str,
    asset_type: str,
    name: str,
) -> dict:
    response = await client.post(
        f"/api/v1/projects/{project_id}/assets",
        json={"asset_type": asset_type, "name": name},
    )
    assert response.status_code == 201, response.text
    return response.json()


async def create_script_episode(
    client: AsyncClient,
    project_id: str,
    title: str,
) -> tuple[dict, dict]:
    script = await client.post(
        f"/api/v1/projects/{project_id}/scripts",
        json={"title": title, "description": "", "content": "正文", "status": "draft"},
    )
    assert script.status_code == 201, script.text
    episode = await client.post(
        f"/api/v1/projects/{project_id}/episodes",
        json={
            "script_id": script.json()["id"],
            "title": title,
            "summary": "",
            "content": "正文",
            "duration_seconds": 90,
            "status": "draft",
        },
    )
    assert episode.status_code == 201, episode.text
    return script.json(), episode.json()


async def create_structured_script(
    client: AsyncClient,
    project_id: str,
    episode_id: str,
    speaker_id: str,
    label: str,
    *,
    make_current: bool = True,
    base_revision: int = 1,
    expected_current_version_id: str | None = None,
) -> dict:
    response = await client.post(
        f"/api/v1/episodes/{episode_id}/structured-script/versions",
        params={"project_id": project_id},
        json={
            "format_tier": "STRUCTURED",
            "schema_version": 1,
            "make_current": make_current,
            "base_revision": base_revision,
            "expected_current_version_id": expected_current_version_id,
            "scenes": [
                {
                    "scene_key": str(uuid4()),
                    "scene_order": 0,
                    "heading": f"内景 - {label}",
                    "location_text": label,
                    "interior_exterior": "INTERIOR",
                    "time_text": "夜",
                    "blocks": [
                        {
                            "block_key": str(uuid4()),
                            "block_order": 0,
                            "block_type": "ACTION",
                            "text": "角色打开旧档案",
                            "lines": [
                                {
                                    "line_key": str(uuid4()),
                                    "line_order": 0,
                                    "line_type": "ACTION",
                                    "speaker_asset_id": speaker_id,
                                    "text": "角色打开旧档案",
                                }
                            ],
                        }
                    ],
                }
            ],
        },
    )
    assert response.status_code == 201, response.text
    return response.json()


async def upload_media(client: AsyncClient, project_id: str, name: str) -> dict:
    response = await client.post(
        f"/api/v1/projects/{project_id}/media",
        files={"file": (name, b"\x89PNG\r\n\x1a\nbatch5", "image/png")},
        data={"display_name": name},
    )
    assert response.status_code == 201, response.text
    return response.json()


@pytest.mark.skipif(
    not os.getenv("TEST_DATABASE_URL"),
    reason="TEST_DATABASE_URL is not configured",
)
async def test_scene_event_shot_storyboard_and_sequence_workspace(
    tmp_path: Path,
) -> None:
    async with storyboard_client(settings_for(tmp_path)) as client:
        project_id = await create_project(client, "第五批分镜工作台")
        await set_production(client, project_id, "ANIME_2D", "STORYBOARD")
        character = await create_asset(client, project_id, "character", "沈禾")
        scene_asset = await create_asset(client, project_id, "scene", "旧档案室")
        prop_asset = await create_asset(client, project_id, "prop", "旧卷宗")
        script, episode = await create_script_episode(client, project_id, "第一集")
        structured = await create_structured_script(
            client,
            project_id,
            episode["id"],
            character["id"],
            "旧档案室",
        )
        structured_revision = await client.get(
            f"/api/v1/episodes/{episode['id']}/structured-script",
            params={"project_id": project_id},
        )
        assert structured_revision.status_code == 200, structured_revision.text
        structured_second = await create_structured_script(
            client,
            project_id,
            episode["id"],
            character["id"],
            "旧档案室修订",
            make_current=True,
            base_revision=structured_revision.json()["revision"],
            expected_current_version_id=structured["id"],
        )
        script_diff = await client.get(
            "/api/v1/structured-script-versions/diff",
            params={
                "project_id": project_id,
                "from_version_id": structured["id"],
                "to_version_id": structured_second["id"],
            },
        )
        assert script_diff.status_code == 200, script_diff.text
        assert script_diff.json()["added_lines"] == 1
        assert script_diff.json()["removed_lines"] == 1
        assert "旧档案室修订" in script_diff.json()["unified_diff"]
        outline_responses = await asyncio.gather(
            client.get(
                f"/api/v1/episodes/{episode['id']}/outline",
                params={"project_id": project_id},
            ),
            client.get(
                f"/api/v1/episodes/{episode['id']}/outline/versions",
                params={"project_id": project_id},
            ),
        )
        assert [response.status_code for response in outline_responses] == [200, 200]
        script_scene = structured["scenes"][0]
        script_line = script_scene["blocks"][0]["lines"][0]
        media = await upload_media(client, project_id, "分镜参考.png")

        state = await client.post(
            f"/api/v1/assets/{character['id']}/states",
            params={"project_id": project_id},
            json={"name": "雨夜进入档案室"},
        )
        assert state.status_code == 201, state.text
        state_version = await client.post(
            f"/api/v1/character-states/{state.json()['id']}/versions",
            params={"project_id": project_id},
            json={
                "emotion_state": "警觉",
                "physical_state": "衣角潮湿",
                "make_current": True,
                "base_revision": 1,
                "expected_current_version_id": None,
            },
        )
        assert state_version.status_code == 201, state_version.text

        scene_one = await client.post(
            f"/api/v1/projects/{project_id}/scenes",
            json={"episode_id": episode["id"], "name": "雨夜档案室", "scene_order": 0},
        )
        assert scene_one.status_code == 201, scene_one.text
        scene_two = await client.post(
            f"/api/v1/projects/{project_id}/scenes",
            json={"episode_id": episode["id"], "name": "走廊", "scene_order": 1},
        )
        assert scene_two.status_code == 201, scene_two.text

        scene_version = await client.post(
            f"/api/v1/projects/{project_id}/scenes/{scene_one.json()['id']}/versions",
            json={
                "scene_order": 0,
                "title": "雨夜发现缺页",
                "dramatic_purpose": "让主角发现卷宗被篡改",
                "summary": "沈禾进入档案室并发现缺页。",
                "location_text": "旧档案室",
                "interior_exterior": "INTERIOR",
                "entrance_state": "只知道档案缺失",
                "exit_state": "确认有人提前取走关键页",
                "make_current": True,
                "base_revision": 1,
                "expected_current_version_id": None,
                "scene_assets": [
                    {
                        "scene_asset_id": scene_asset["id"],
                        "asset_version_id": scene_asset["current_version_id"],
                        "role": "PRIMARY",
                        "ordinal": 0,
                    }
                ],
                "characters": [
                    {
                        "character_asset_id": character["id"],
                        "character_asset_version_id": character["current_version_id"],
                        "character_state_version_id": state_version.json()["id"],
                        "role": "PROTAGONIST",
                        "ordinal": 0,
                    }
                ],
                "props": [
                    {
                        "prop_asset_id": prop_asset["id"],
                        "asset_version_id": prop_asset["current_version_id"],
                        "role": "CLUE",
                        "ordinal": 0,
                    }
                ],
                "script_scenes": [
                    {
                        "structured_script_version_id": structured["id"],
                        "script_scene_id": script_scene["id"],
                        "ordinal": 0,
                    }
                ],
            },
        )
        assert scene_version.status_code == 201, scene_version.text
        assert scene_version.json()["characters"][0]["character_state_version_id"]
        assert scene_version.json()["script_scenes"][0]["script_scene_id"] == script_scene["id"]

        scene_history = await client.post(
            f"/api/v1/projects/{project_id}/scenes/{scene_one.json()['id']}/versions",
            json={
                "scene_order": 0,
                "title": "雨夜发现缺页（备选）",
                "make_current": False,
            },
        )
        assert scene_history.status_code == 201, scene_history.text

        async def activate_scene() -> int:
            return (
                await client.post(
                    f"/api/v1/projects/{project_id}/scenes/{scene_one.json()['id']}/"
                    f"versions/{scene_history.json()['id']}/activate",
                    json={
                        "base_revision": 2,
                        "expected_current_version_id": scene_version.json()["id"],
                    },
                )
            ).status_code

        assert sorted(await asyncio.gather(activate_scene(), activate_scene())) == [200, 409]

        ordered = await client.post(
            f"/api/v1/projects/{project_id}/episodes/{episode['id']}/scenes/reorder",
            json={"ordered_ids": [scene_two.json()["id"], scene_one.json()["id"]]},
        )
        assert ordered.status_code == 200, ordered.text
        assert [row["name"] for row in ordered.json()] == ["走廊", "雨夜档案室"]

        incomplete_order = await client.post(
            f"/api/v1/projects/{project_id}/episodes/{episode['id']}/scenes/reorder",
            json={"ordered_ids": [scene_one.json()["id"]]},
        )
        assert incomplete_order.status_code == 422
        assert incomplete_order.json()["error"]["code"] == "ORDER_SET_MISMATCH"

        event = await client.post(
            f"/api/v1/projects/{project_id}/story-events",
            json={
                "episode_id": episode["id"],
                "scene_id": scene_one.json()["id"],
                "name": "发现缺页",
                "event_order": 0,
            },
        )
        assert event.status_code == 201, event.text
        event_version = await client.post(
            f"/api/v1/projects/{project_id}/story-events/{event.json()['id']}/versions",
            json={
                "scene_id": scene_one.json()["id"],
                "title": "发现缺页",
                "event_type": "REVELATION",
                "summary": "沈禾确认卷宗被提前动过。",
                "trigger_reason": "翻页时发现缺页",
                "outcome": "调查方向转向档案管理员",
                "hook": "门外出现脚步声",
                "state_before_digest": "a" * 64,
                "state_after_digest": "b" * 64,
                "participants": [
                    {
                        "character_asset_id": character["id"],
                        "character_asset_version_id": character["current_version_id"],
                        "character_state_version_id": state_version.json()["id"],
                        "role": "PROTAGONIST",
                        "knowledge_before": "不知道缺页",
                        "knowledge_after": "确认有人取走关键页",
                        "action_decision": "前往管理员办公室",
                        "prop_ownership_state": "持有旧卷宗",
                        "ordinal": 0,
                    }
                ],
                "script_lines": [
                    {
                        "structured_script_version_id": structured["id"],
                        "script_line_id": script_line["id"],
                        "role": "SOURCE",
                        "ordinal": 0,
                    }
                ],
                "make_current": True,
                "base_revision": 1,
                "expected_current_version_id": None,
            },
        )
        assert event_version.status_code == 201, event_version.text
        event_two = await client.post(
            f"/api/v1/projects/{project_id}/story-events",
            json={
                "episode_id": episode["id"],
                "scene_id": scene_two.json()["id"],
                "name": "门外脚步",
                "event_order": 1,
            },
        )
        assert event_two.status_code == 201, event_two.text
        reordered_events = await client.post(
            f"/api/v1/projects/{project_id}/episodes/{episode['id']}/story-events/reorder",
            json={"ordered_ids": [event_two.json()["id"], event.json()["id"]]},
        )
        assert reordered_events.status_code == 200, reordered_events.text
        assert [row["name"] for row in reordered_events.json()] == ["门外脚步", "发现缺页"]

        shot_one = await client.post(
            f"/api/v1/projects/{project_id}/shots",
            json={
                "episode_id": episode["id"],
                "scene_id": scene_one.json()["id"],
                "name": "S01 缺页特写",
                "shot_order": 0,
            },
        )
        assert shot_one.status_code == 201, shot_one.text
        shot_two = await client.post(
            f"/api/v1/projects/{project_id}/shots",
            json={
                "episode_id": episode["id"],
                "scene_id": scene_one.json()["id"],
                "name": "S02 回身",
                "shot_order": 1,
            },
        )
        assert shot_two.status_code == 201, shot_two.text
        shot_version_one = await client.post(
            f"/api/v1/projects/{project_id}/shots/{shot_one.json()['id']}/versions",
            json={
                "shot_size": "特写",
                "angle": "俯视",
                "camera_position": "档案桌上方",
                "movement": "缓慢推近",
                "duration_ms": 1200,
                "visual_action": "缺页边缘被放大",
                "script_lines": [
                    {
                        "structured_script_version_id": structured["id"],
                        "script_line_id": script_line["id"],
                        "role": "SOURCE",
                        "ordinal": 0,
                    }
                ],
                "asset_refs": [
                    {
                        "asset_id": character["id"],
                        "asset_version_id": character["current_version_id"],
                        "character_state_version_id": state_version.json()["id"],
                        "role": "SUBJECT",
                        "ordinal": 0,
                    },
                    {
                        "asset_id": prop_asset["id"],
                        "asset_version_id": prop_asset["current_version_id"],
                        "role": "PROP",
                        "ordinal": 1,
                    },
                ],
                "make_current": True,
                "base_revision": 1,
                "expected_current_version_id": None,
            },
        )
        assert shot_version_one.status_code == 201, shot_version_one.text
        shot_version_two = await client.post(
            f"/api/v1/projects/{project_id}/shots/{shot_two.json()['id']}/versions",
            json={
                "shot_size": "中景",
                "angle": "平视",
                "movement": "角色回身",
                "duration_ms": 900,
                "visual_action": "沈禾迅速回头",
                "action_source_note": "剧本无台词动作：回身看向门口",
                "continuity_refs": [
                    {
                        "related_shot_id": shot_one.json()["id"],
                        "relation_type": "MATCH_ACTION",
                        "ordinal": 0,
                        "note": "缺页特写后接回身",
                    }
                ],
                "make_current": True,
                "base_revision": 1,
                "expected_current_version_id": None,
            },
        )
        assert shot_version_two.status_code == 201, shot_version_two.text
        assert shot_version_one.json()["production_type"] == "ANIME_2D"
        assert shot_version_one.json()["generation_route"] == "STORYBOARD"
        reordered_shots = await client.post(
            f"/api/v1/projects/{project_id}/episodes/{episode['id']}/shots/reorder",
            json={"ordered_ids": [shot_two.json()["id"], shot_one.json()["id"]]},
        )
        assert reordered_shots.status_code == 200, reordered_shots.text
        assert [row["name"] for row in reordered_shots.json()] == [
            "S02 回身",
            "S01 缺页特写",
        ]
        current_shots = await client.get(
            f"/api/v1/projects/{project_id}/shots",
            params={"episode_id": episode["id"]},
        )
        assert current_shots.status_code == 200, current_shots.text
        current_by_id = {row["id"]: row for row in current_shots.json()}
        shot_one_current = current_by_id[shot_one.json()["id"]]
        shot_two_current = current_by_id[shot_two.json()["id"]]
        copied = await client.post(
            f"/api/v1/shots/{shot_one.json()['id']}/copy",
            params={"project_id": project_id},
        )
        assert copied.status_code == 200, copied.text
        assert copied.json()["script_lines"][0]["script_line_id"] == script_line["id"]
        split = await client.post(
            f"/api/v1/shots/{shot_one.json()['id']}/split",
            params={"project_id": project_id},
            json={
                "split_at_ms": 600,
                "base_revision": shot_one_current["revision"],
                "expected_current_version_id": shot_one_current["current_version_id"],
            },
        )
        assert split.status_code == 200, split.text
        assert split.json()["duration_ms"] == 600
        assert split.json()["script_lines"][0]["script_line_id"] == script_line["id"]
        merged = await client.post(
            f"/api/v1/shots/{shot_one.json()['id']}/merge",
            params={"project_id": project_id},
            json={
                "target_shot_id": shot_two_current["id"],
                "base_revision": shot_one_current["revision"],
                "expected_current_version_id": shot_one_current["current_version_id"],
            },
        )
        assert merged.status_code == 200, merged.text
        assert merged.json()["duration_ms"] == 2100
        assert merged.json()["script_lines"][0]["script_line_id"] == script_line["id"]
        stale_split = await client.post(
            f"/api/v1/shots/{shot_one.json()['id']}/split",
            params={"project_id": project_id},
            json={
                "split_at_ms": 600,
                "base_revision": shot_one_current["revision"] - 1,
                "expected_current_version_id": shot_one_current["current_version_id"],
            },
        )
        assert stale_split.status_code == 409
        assert stale_split.json()["error"]["code"] == "REVISION_CONFLICT"
        duplicate_shot_order = await client.post(
            f"/api/v1/projects/{project_id}/episodes/{episode['id']}/shots/reorder",
            json={"ordered_ids": [shot_two.json()["id"], shot_two.json()["id"]]},
        )
        assert duplicate_shot_order.status_code == 422

        missing_source = await client.post(
            f"/api/v1/projects/{project_id}/shots/{shot_one.json()['id']}/versions",
            json={"shot_size": "远景", "make_current": False},
        )
        assert missing_source.status_code == 422

        storyboard = await client.post(
            f"/api/v1/projects/{project_id}/storyboards",
            json={"episode_id": episode["id"], "name": "第一集分镜"},
        )
        assert storyboard.status_code == 201, storyboard.text
        storyboard_version = await client.post(
            f"/api/v1/projects/{project_id}/storyboards/{storyboard.json()['id']}/versions",
            json={
                "title": "第一集主分镜",
                "aspect_ratio": "9:16",
                "layout_template": "SINGLE_COLUMN",
                "range_start_ms": 0,
                "range_end_ms": 5000,
                "summary": "缺页与回身",
                "panels": [
                    {
                        "panel_order": 0,
                        "shot_version_id": shot_version_one.json()["id"],
                        "composition": "卷宗居中，手部前景",
                        "action_description": "翻开卷宗",
                        "duration_ms": 1200,
                        "rhythm_hint": "停顿",
                        "media": [{"media_id": media["id"], "role": "REFERENCE", "ordinal": 0}],
                    },
                    {
                        "panel_order": 1,
                        "shot_version_id": shot_version_two.json()["id"],
                        "composition": "半身回身",
                        "action_description": "回看门口",
                        "duration_ms": 900,
                    },
                ],
                "make_current": True,
                "base_revision": 1,
                "expected_current_version_id": None,
            },
        )
        assert storyboard_version.status_code == 201, storyboard_version.text
        assert storyboard_version.json()["panels"][0]["media"][0]["media_sha256"] == media["sha256"]

        delete_media = await client.delete(f"/api/v1/media/{media['id']}")
        assert delete_media.status_code == 409
        assert delete_media.json()["error"]["code"] == "MEDIA_IN_USE"
        archive_scene = await client.delete(
            f"/api/v1/projects/{project_id}/scenes/{scene_one.json()['id']}"
        )
        assert archive_scene.status_code == 409
        assert archive_scene.json()["error"]["code"] == "SCENE_IN_USE"
        archive_shot = await client.delete(
            f"/api/v1/projects/{project_id}/shots/{shot_one.json()['id']}"
        )
        assert archive_shot.status_code == 409
        assert archive_shot.json()["error"]["code"] == "SHOT_IN_USE"

        other_project = await create_project(client, "第五批跨项目引用")
        other_character = await create_asset(client, other_project, "character", "其他项目角色")
        other_media = await upload_media(client, other_project, "跨项目参考.png")
        cross_character = await client.post(
            f"/api/v1/projects/{project_id}/scenes/{scene_two.json()['id']}/versions",
            json={
                "scene_order": 1,
                "title": "跨项目角色",
                "characters": [
                    {
                        "character_asset_id": other_character["id"],
                        "character_asset_version_id": other_character["current_version_id"],
                        "role": "INVALID",
                        "ordinal": 0,
                    }
                ],
            },
        )
        assert cross_character.status_code == 404
        assert cross_character.json()["error"]["code"] == "ASSET_NOT_FOUND"
        cross_media = await client.post(
            f"/api/v1/projects/{project_id}/storyboards/{storyboard.json()['id']}/versions",
            json={
                "title": "跨项目媒体",
                "range_end_ms": 1000,
                "panels": [
                    {
                        "panel_order": 0,
                        "media": [
                            {"media_id": other_media["id"], "role": "REFERENCE", "ordinal": 0}
                        ],
                    }
                ],
            },
        )
        assert cross_media.status_code == 404
        assert cross_media.json()["error"]["code"] == "MEDIA_NOT_FOUND"
        await client.delete(f"/api/v1/projects/{other_project}")

        database: Database = client._transport.app.state.database  # type: ignore[attr-defined]
        async with database.session_factory() as session:
            with pytest.raises(DBAPIError, match="storyboard immutable"):
                await session.execute(
                    update(SceneVersion)
                    .where(SceneVersion.id == UUID(scene_version.json()["id"]))
                    .values(title="原地修改")
                )
                await session.commit()
            await session.rollback()
        async with database.session_factory() as session:
            panel_id = UUID(storyboard_version.json()["panels"][0]["id"])
            with pytest.raises(DBAPIError, match="storyboard immutable"):
                await session.execute(
                    update(StoryboardPanel)
                    .where(StoryboardPanel.id == panel_id)
                    .values(composition="原地修改")
                )
                await session.commit()
            await session.rollback()

        motion_project = await create_project(client, "第五批动态漫编排")
        await set_production(client, motion_project, "MOTION_COMIC", "STORYBOARD")
        motion_script, motion_episode = await create_script_episode(
            client, motion_project, "动态漫第一集"
        )
        panel = await client.post(
            f"/api/v1/projects/{motion_project}/professional/motion-comic/panels",
            json={
                "name": "第一格",
                "episode_id": motion_episode["id"],
                "panel_order": 0,
            },
        )
        assert panel.status_code == 201, panel.text
        panel_version = await client.post(
            f"/api/v1/projects/{motion_project}/professional/motion-comic/panels/"
            f"{panel.json()['id']}/versions",
            json={
                "composition": "人物在右",
                "reading_rhythm": "停留 1 秒",
                "crop_x": 20,
                "crop_y": 30,
                "crop_width": 720,
                "crop_height": 1080,
                "transition": "PANEL_CUT",
                "dialogues": [
                    {
                        "bubble_type": "THOUGHT",
                        "text": "这页是谁改的？",
                        "x": 40,
                        "y": 60,
                        "width": 260,
                        "height": 110,
                        "ordinal": 0,
                    }
                ],
                "layers": [
                    {"layer_type": "BACKGROUND", "note": "雨夜档案架", "ordinal": 0},
                    {"layer_type": "CHARACTER", "note": "沈禾", "ordinal": 1},
                ],
                "motions": [
                    {
                        "motion_type": "LOCAL_ACTION",
                        "start_ms": 100,
                        "end_ms": 900,
                        "amount": 8,
                        "direction": "RIGHT",
                        "note": "手指翻页",
                        "ordinal": 0,
                    }
                ],
                "make_current": True,
                "base_revision": 1,
                "expected_current_version_id": None,
            },
        )
        assert panel_version.status_code == 201, panel_version.text
        assert panel_version.json()["crop_width"] == 720
        assert len(panel_version.json()["dialogues"]) == 1
        assert len(panel_version.json()["layers"]) == 2
        assert panel_version.json()["motions"][0]["motion_type"] == "LOCAL_ACTION"
        sequence = await client.post(
            f"/api/v1/projects/{motion_project}/motion-comic-sequences",
            json={"episode_id": motion_episode["id"], "name": "第一段阅读"},
        )
        assert sequence.status_code == 201, sequence.text
        sequence_version = await client.post(
            f"/api/v1/projects/{motion_project}/motion-comic-sequences/"
            f"{sequence.json()['id']}/versions",
            json={
                "title": "第一段阅读",
                "reading_order": "LEFT_TO_RIGHT",
                "section_summary": "从门口推进到卷宗",
                "panels": [
                    {
                        "panel_id": panel.json()["id"],
                        "panel_version_id": panel_version.json()["id"],
                        "panel_order": 0,
                        "reading_note": "首格",
                    }
                ],
                "make_current": True,
                "base_revision": 1,
                "expected_current_version_id": None,
            },
        )
        assert sequence_version.status_code == 201, sequence_version.text
        duplicate_panels = await client.post(
            f"/api/v1/projects/{motion_project}/motion-comic-sequences/"
            f"{sequence.json()['id']}/versions",
            json={
                "title": "错误重复编排",
                "panels": [
                    {
                        "panel_id": panel.json()["id"],
                        "panel_version_id": panel_version.json()["id"],
                        "panel_order": 0,
                    },
                    {
                        "panel_id": panel.json()["id"],
                        "panel_version_id": panel_version.json()["id"],
                        "panel_order": 1,
                    },
                ],
            },
        )
        assert duplicate_panels.status_code == 422

        unspecified_project = await create_project(client, "第五批未指定制作类型")
        unspecified_scene = await client.post(
            f"/api/v1/projects/{unspecified_project}/scenes",
            json={"episode_id": motion_episode["id"], "name": "不应创建"},
        )
        assert unspecified_scene.status_code == 409
        assert unspecified_scene.json()["error"]["code"] == "PRODUCTION_TYPE_MISMATCH"
        await client.delete(f"/api/v1/projects/{unspecified_project}")

        anime_3d_project = await create_project(client, "第五批3D门禁")
        three_d = await client.patch(
            f"/api/v1/projects/{anime_3d_project}/production-profile",
            json={
                "base_revision": 1,
                "production_type": "ANIME_3D",
                "generation_route": "STORYBOARD",
                "capability_status": "SCHEMA_ONLY",
            },
        )
        assert three_d.status_code == 200, three_d.text
        forbidden_scene = await client.post(
            f"/api/v1/projects/{anime_3d_project}/scenes",
            json={"episode_id": motion_episode["id"], "name": "3D 不应创建"},
        )
        assert forbidden_scene.status_code == 409
        assert forbidden_scene.json()["error"]["code"] == "PRODUCTION_TYPE_MISMATCH"
        await client.delete(f"/api/v1/projects/{anime_3d_project}")

        route_gate_project = await create_project(client, "第五批缺少生成路线")
        await set_production(client, route_gate_project, "ANIME_2D", "STORYBOARD")
        _route_gate_script, route_gate_episode = await create_script_episode(
            client, route_gate_project, "路线门禁"
        )
        route_profile = await client.get(
            f"/api/v1/projects/{route_gate_project}/production-profile"
        )
        no_route = await client.patch(
            f"/api/v1/projects/{route_gate_project}/production-profile",
            json={
                "base_revision": route_profile.json()["revision"],
                "generation_route": "UNSPECIFIED",
            },
        )
        assert no_route.status_code == 200, no_route.text
        route_scene = await client.post(
            f"/api/v1/projects/{route_gate_project}/scenes",
            json={"episode_id": route_gate_episode["id"], "name": "路线测试场景"},
        )
        assert route_scene.status_code == 201, route_scene.text
        route_shot = await client.post(
            f"/api/v1/projects/{route_gate_project}/shots",
            json={
                "episode_id": route_gate_episode["id"],
                "scene_id": route_scene.json()["id"],
                "name": "不允许的 Shot",
            },
        )
        assert route_shot.status_code == 409
        assert route_shot.json()["error"]["code"] == "GENERATION_ROUTE_REQUIRED"
        await client.delete(f"/api/v1/projects/{route_gate_project}")

        await client.delete(f"/api/v1/projects/{project_id}")
        after_delete = await client.get(
            f"/api/v1/projects/{project_id}/scenes/{scene_one.json()['id']}"
        )
        assert after_delete.status_code == 404
        assert after_delete.json()["error"]["code"] == "PROJECT_NOT_FOUND"
        await client.delete(f"/api/v1/projects/{motion_project}")
