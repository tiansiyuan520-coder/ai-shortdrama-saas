import asyncio
import os
from collections.abc import AsyncIterator
from contextlib import asynccontextmanager
from pathlib import Path

import pytest
from httpx import ASGITransport, AsyncClient

from app.core.config import Settings
from app.infrastructure.database import Database
from app.main import create_app

pytestmark = pytest.mark.integration


class NoopCache:
    async def check(self) -> float:
        return 1.0

    async def aclose(self) -> None:
        return None


@asynccontextmanager
async def workspace_client(settings: Settings) -> AsyncIterator[AsyncClient]:
    database = Database(settings)
    app = create_app(settings=settings, database=database, cache=NoopCache())  # type: ignore[arg-type]
    async with app.router.lifespan_context(app):
        transport = ASGITransport(app=app)
        async with AsyncClient(transport=transport, base_url="http://workspace") as client:
            yield client


@pytest.mark.skipif(
    not os.getenv("TEST_DATABASE_URL"),
    reason="TEST_DATABASE_URL is not configured",
)
async def test_project_workspace_state_persists_and_rejects_cross_project(tmp_path: Path) -> None:
    settings = Settings(
        environment="test",
        database_url=os.environ["TEST_DATABASE_URL"],
        database_pool_size=1,
        media_root=str(tmp_path / "media"),
    )

    async with workspace_client(settings) as client:
        first = await client.post(
            "/api/v1/projects",
            json={
                "name": "工作空间状态 A",
                "project_type": "drama",
                "production_type": "LIVE_ACTION",
            },
        )
        assert first.status_code == 201, first.text
        first_id = first.json()["id"]

        second = await client.post(
            "/api/v1/projects",
            json={
                "name": "工作空间状态 B",
                "project_type": "drama",
                "production_type": "ANIME_2D",
            },
        )
        assert second.status_code == 201, second.text
        second_id = second.json()["id"]

        default = await client.get(f"/api/v1/projects/{first_id}/workspace-state")
        assert default.status_code == 200, default.text
        assert default.json()["workspace_mode"] == "STANDARD_WORKBENCH"
        assert default.json()["updated_at"] is None

        script = await client.post(
            f"/api/v1/projects/{first_id}/scripts",
            json={"title": "主剧本", "content": "正文", "status": "writing"},
        )
        assert script.status_code == 201, script.text
        script_id = script.json()["id"]
        episode = await client.post(
            f"/api/v1/projects/{first_id}/episodes",
            json={
                "script_id": script_id,
                "title": "第一集",
                "content": "第一集正文",
                "status": "draft",
            },
        )
        assert episode.status_code == 201, episode.text
        episode_id = episode.json()["id"]
        asset = await client.post(
            f"/api/v1/projects/{first_id}/assets",
            json={"asset_type": "character", "name": "林岚"},
        )
        assert asset.status_code == 201, asset.text
        asset_id = asset.json()["id"]
        workflow = await client.post(
            f"/api/v1/projects/{first_id}/workflows",
            json={"name": "主画布", "description": ""},
        )
        assert workflow.status_code == 201, workflow.text
        workflow_id = workflow.json()["id"]

        saved = await client.patch(
            f"/api/v1/projects/{first_id}/workspace-state",
            json={
                "workspace_mode": "AI_DIRECTOR",
                "current_script_id": script_id,
                "current_episode_id": episode_id,
                "current_asset_id": asset_id,
                "current_workflow_id": workflow_id,
            },
        )
        assert saved.status_code == 200, saved.text
        saved_body = saved.json()
        assert saved_body["workspace_mode"] == "AI_DIRECTOR"
        assert saved_body["current_episode_id"] == episode_id

        cross_project = await client.patch(
            f"/api/v1/projects/{first_id}/workspace-state",
            json={"current_episode_id": episode_id, "current_script_id": None},
        )
        assert cross_project.status_code == 200

        cross_project_script = await client.post(
            f"/api/v1/projects/{second_id}/scripts",
            json={"title": "项目 B 剧本", "content": "B", "status": "draft"},
        )
        assert cross_project_script.status_code == 201
        rejected = await client.patch(
            f"/api/v1/projects/{first_id}/workspace-state",
            json={"current_script_id": cross_project_script.json()["id"]},
        )
        assert rejected.status_code == 409, rejected.text
        assert rejected.json()["error"]["code"] == "WORKSPACE_REFERENCE_SCOPE_CONFLICT"

    async with workspace_client(settings) as client:
        persisted = await client.get(f"/api/v1/projects/{first_id}/workspace-state")
        assert persisted.status_code == 200
        assert persisted.json()["workspace_mode"] == "AI_DIRECTOR"
        assert persisted.json()["current_episode_id"] == episode_id


@pytest.mark.skipif(
    not os.getenv("TEST_DATABASE_URL"),
    reason="TEST_DATABASE_URL is not configured",
)
async def test_project_workspace_rejects_storyboard_shot_chain_and_episode_switch(
    tmp_path: Path,
) -> None:
    settings = Settings(
        environment="test",
        database_url=os.environ["TEST_DATABASE_URL"],
        database_pool_size=5,
        media_root=str(tmp_path / "media"),
    )
    async with workspace_client(settings) as client:
        project = await client.post(
            "/api/v1/projects",
            json={
                "name": "分镜镜头链验收",
                "project_type": "drama",
                "production_type": "LIVE_ACTION",
            },
        )
        assert project.status_code == 201, project.text
        project_id = project.json()["id"]

        script_a = await client.post(
            f"/api/v1/projects/{project_id}/scripts",
            json={"title": "剧本 A", "content": "A", "status": "writing"},
        )
        assert script_a.status_code == 201, script_a.text
        script_a_id = script_a.json()["id"]
        script_b = await client.post(
            f"/api/v1/projects/{project_id}/scripts",
            json={"title": "剧本 B", "content": "B", "status": "writing"},
        )
        assert script_b.status_code == 201, script_b.text
        script_b_id = script_b.json()["id"]

        episode_a1 = await client.post(
            f"/api/v1/projects/{project_id}/episodes",
            json={
                "script_id": script_a_id,
                "title": "A1",
                "content": "A1 正文",
                "status": "draft",
            },
        )
        assert episode_a1.status_code == 201, episode_a1.text
        episode_a1_id = episode_a1.json()["id"]
        episode_a2 = await client.post(
            f"/api/v1/projects/{project_id}/episodes",
            json={
                "script_id": script_a_id,
                "title": "A2",
                "content": "A2 正文",
                "status": "draft",
            },
        )
        assert episode_a2.status_code == 201, episode_a2.text
        episode_a2_id = episode_a2.json()["id"]
        episode_b1 = await client.post(
            f"/api/v1/projects/{project_id}/episodes",
            json={
                "script_id": script_b_id,
                "title": "B1",
                "content": "B1 正文",
                "status": "draft",
            },
        )
        assert episode_b1.status_code == 201, episode_b1.text
        episode_b1_id = episode_b1.json()["id"]

        scene = await client.post(
            f"/api/v1/projects/{project_id}/scenes",
            json={"episode_id": episode_a1_id, "name": "主场景", "scene_order": 0},
        )
        assert scene.status_code == 201, scene.text
        scene_id = scene.json()["id"]
        scene_version = await client.post(
            f"/api/v1/projects/{project_id}/scenes/{scene_id}/versions",
            json={
                "make_current": True,
                "base_revision": 1,
                "expected_current_version_id": None,
                "scene_order": 0,
                "title": "主场景",
            },
        )
        assert scene_version.status_code == 201, scene_version.text

        async def create_shot(name: str) -> tuple[str, str]:
            stable = await client.post(
                f"/api/v1/projects/{project_id}/shots",
                json={
                    "episode_id": episode_a1_id,
                    "scene_id": scene_id,
                    "name": name,
                    "shot_order": 0 if name == "镜头一" else 1,
                },
            )
            assert stable.status_code == 201, stable.text
            stable_id = stable.json()["id"]
            version = await client.post(
                f"/api/v1/projects/{project_id}/shots/{stable_id}/versions",
                json={
                    "make_current": True,
                    "base_revision": 1,
                    "expected_current_version_id": None,
                    "action_source_note": f"{name}动作来源",
                    "visual_action": name,
                },
            )
            assert version.status_code == 201, version.text
            return stable_id, version.json()["id"]

        shot_a, shot_version_a = await create_shot("镜头一")
        shot_other, shot_version_other = await create_shot("镜头二")
        storyboard = await client.post(
            f"/api/v1/projects/{project_id}/storyboards",
            json={"episode_id": episode_a1_id, "name": "主分镜"},
        )
        assert storyboard.status_code == 201, storyboard.text
        storyboard_id = storyboard.json()["id"]
        storyboard_version = await client.post(
            f"/api/v1/projects/{project_id}/storyboards/{storyboard_id}/versions",
            json={
                "make_current": True,
                "base_revision": 1,
                "expected_current_version_id": None,
                "title": "主分镜",
                "range_start_ms": 0,
                "range_end_ms": 1000,
                "panels": [{"panel_order": 0, "shot_version_id": shot_version_a}],
            },
        )
        assert storyboard_version.status_code == 201, storyboard_version.text

        valid = await client.patch(
            f"/api/v1/projects/{project_id}/workspace-state",
            json={
                "workspace_mode": "STANDARD_WORKBENCH",
                "current_script_id": script_a_id,
                "current_episode_id": episode_a1_id,
                "current_storyboard_id": storyboard_id,
                "current_shot_id": shot_a,
            },
        )
        assert valid.status_code == 200, valid.text

        shot_not_in_storyboard = await client.patch(
            f"/api/v1/projects/{project_id}/workspace-state",
            json={"current_shot_id": shot_other},
        )
        assert shot_not_in_storyboard.status_code == 409, shot_not_in_storyboard.text
        assert shot_not_in_storyboard.json()["error"]["code"] == "WORKSPACE_CONTEXT_CONFLICT"

        episode_switch_with_old_timeline = await client.patch(
            f"/api/v1/projects/{project_id}/workspace-state",
            json={
                "current_script_id": script_b_id,
                "current_episode_id": episode_b1_id,
            },
        )
        assert episode_switch_with_old_timeline.status_code == 409
        assert (
            episode_switch_with_old_timeline.json()["error"]["message"]
            == "当前分镜与当前分集不属于同一业务链"
        )

        same_script_new_episode_with_old_timeline = await client.patch(
            f"/api/v1/projects/{project_id}/workspace-state",
            json={"current_episode_id": episode_a2_id},
        )
        assert same_script_new_episode_with_old_timeline.status_code == 409

        persisted = await client.get(f"/api/v1/projects/{project_id}/workspace-state")
        assert persisted.status_code == 200
        assert persisted.json()["current_shot_id"] == shot_a


@pytest.mark.skipif(
    not os.getenv("TEST_DATABASE_URL"),
    reason="TEST_DATABASE_URL is not configured",
)
async def test_project_workspace_concurrent_first_write_is_idempotent(tmp_path: Path) -> None:
    settings = Settings(
        environment="test",
        database_url=os.environ["TEST_DATABASE_URL"],
        database_pool_size=5,
        media_root=str(tmp_path / "media"),
    )
    async with workspace_client(settings) as client:
        project = await client.post(
            "/api/v1/projects",
            json={
                "name": "并发首次写入",
                "project_type": "drama",
                "production_type": "MOTION_COMIC",
            },
        )
        assert project.status_code == 201, project.text
        project_id = project.json()["id"]
        responses = await asyncio.gather(
            client.patch(
                f"/api/v1/projects/{project_id}/workspace-state",
                json={"workspace_mode": "AI_DIRECTOR"},
            ),
            client.patch(
                f"/api/v1/projects/{project_id}/workspace-state",
                json={"workspace_mode": "CANVAS"},
            ),
        )
        assert [response.status_code for response in responses] == [200, 200]
        final = await client.get(f"/api/v1/projects/{project_id}/workspace-state")
        assert final.status_code == 200
        assert final.json()["workspace_mode"] in {"AI_DIRECTOR", "CANVAS"}
