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
async def studio_client(
    settings: Settings,
) -> AsyncIterator[AsyncClient]:
    database = Database(settings)
    app = create_app(settings=settings, database=database, cache=NoopCache())  # type: ignore[arg-type]
    async with app.router.lifespan_context(app):
        transport = ASGITransport(app=app)
        async with AsyncClient(transport=transport, base_url="http://studio") as client:
            yield client


@pytest.mark.skipif(
    not os.getenv("TEST_DATABASE_URL"),
    reason="TEST_DATABASE_URL is not configured",
)
async def test_full_studio_workflow_persists_and_cleans_relations(tmp_path: Path) -> None:
    settings = Settings(
        environment="test",
        database_url=os.environ["TEST_DATABASE_URL"],
        database_pool_size=1,
        media_root=str(tmp_path / "media"),
    )
    png = (
        b"\x89PNG\r\n\x1a\n\x00\x00\x00\rIHDR\x00\x00\x00\x01\x00\x00\x00\x01"
        b"\x08\x06\x00\x00\x00\x1f\x15\xc4\x89\x00\x00\x00\rIDAT\x08\xd7c\xf8\xcf"
        b"\xc0\xf0\x0f\x00\x05\x00\x01\xff\x89\x99=\x1d\x00\x00\x00\x00IEND\xaeB`\x82"
    )

    async with studio_client(settings) as client:
        created = await client.post(
            "/api/v1/projects",
            json={
                "name": "第六阶段验收项目",
                "description": "真实数据库工作台验收",
                "project_type": "drama",
                "genre": "都市悬疑",
                "style": "电影感",
                "target_audience": "年轻观众",
                "planned_episode_count": 24,
                "episode_duration_seconds": 120,
                "status": "planning",
            },
        )
        assert created.status_code == 201, created.text
        project = created.json()
        project_id = project["id"]

        detail = await client.get(f"/api/v1/projects/{project_id}")
        assert detail.status_code == 200
        assert detail.json()["name"] == "第六阶段验收项目"

        updated = await client.patch(
            f"/api/v1/projects/{project_id}",
            json={"status": "in_production", "style": "冷峻电影感"},
        )
        assert updated.status_code == 200
        assert updated.json()["status"] == "in_production"

    # A fresh application and database session must read the same data.
    async with studio_client(settings) as client:
        persisted = await client.get(f"/api/v1/projects/{project_id}")
        assert persisted.status_code == 200
        assert persisted.json()["style"] == "冷峻电影感"

        script_response = await client.post(
            f"/api/v1/projects/{project_id}/scripts",
            json={
                "title": "主剧本",
                "description": "验收剧本",
                "content": "第一版：雨夜相遇。",
                "status": "writing",
            },
        )
        assert script_response.status_code == 201, script_response.text
        script = script_response.json()
        script_id = script["id"]
        assert script["current_revision"] == 1

        saved = await client.post(
            f"/api/v1/scripts/{script_id}/save",
            json={
                "content": "第二版：雨夜相遇，旧案重启。",
                "note": "增加悬念",
                "status": "review",
            },
        )
        assert saved.status_code == 200
        assert saved.json()["current_revision"] == 2
        revisions = await client.get(f"/api/v1/scripts/{script_id}/revisions")
        assert revisions.status_code == 200
        assert [item["version_no"] for item in revisions.json()] == [2, 1]

        episode_ids: list[str] = []
        titles = ["雨夜相遇", "旧案重启", "真相逼近"]
        for title in titles:
            episode = await client.post(
                f"/api/v1/projects/{project_id}/episodes",
                json={
                    "script_id": script_id,
                    "title": title,
                    "summary": f"{title}梗概",
                    "content": f"{title}正文",
                    "duration_seconds": 90,
                    "status": "draft",
                },
            )
            assert episode.status_code == 201, episode.text
            episode_ids.append(episode.json()["id"])

        edited_episode = await client.patch(
            f"/api/v1/episodes/{episode_ids[0]}",
            json={"content": "雨夜相遇正文已修改", "status": "ready"},
        )
        assert edited_episode.status_code == 200
        assert edited_episode.json()["status"] == "ready"

        reordered = await client.post(
            f"/api/v1/projects/{project_id}/episodes/reorder",
            json={"ordered_ids": list(reversed(episode_ids))},
        )
        assert reordered.status_code == 200
        assert [item["id"] for item in reordered.json()] == list(reversed(episode_ids))

        deleted_episode = await client.delete(f"/api/v1/episodes/{episode_ids[2]}")
        assert deleted_episode.status_code == 204
        remaining = await client.get(f"/api/v1/projects/{project_id}/episodes")
        assert remaining.json()["total"] == 2

        character = await client.post(
            f"/api/v1/projects/{project_id}/assets",
            json={
                "asset_type": "character",
                "name": "林夏",
                "aliases": "夏夏",
                "summary": "调查旧案的记者",
                "gender": "女",
                "age_description": "28岁",
                "personality": "冷静、执着",
                "appearance": "黑色风衣，短发",
                "background": "曾因报道事故离开新闻行业",
                "role": "主角",
                "status": "active",
            },
        )
        scene = await client.post(
            f"/api/v1/projects/{project_id}/assets",
            json={
                "asset_type": "scene",
                "name": "旧报社",
                "scene_type": "室内",
                "location": "废弃报社三楼",
                "time_atmosphere": "深夜",
                "lighting_atmosphere": "冷蓝手电光",
                "style_description": "斑驳墙面与旧报纸",
                "status": "active",
            },
        )
        prop = await client.post(
            f"/api/v1/projects/{project_id}/assets",
            json={
                "asset_type": "prop",
                "name": "旧录音笔",
                "prop_type": "关键线索",
                "prop_appearance": "银色磨损录音笔",
                "usage_status": "待出现",
                "status": "active",
            },
        )
        assert character.status_code == scene.status_code == prop.status_code == 201
        character_id = character.json()["id"]
        scene_id = scene.json()["id"]
        prop_id = prop.json()["id"]

        character_edit = await client.patch(
            f"/api/v1/assets/{character_id}", json={"personality": "冷静、执着、克制"}
        )
        assert character_edit.status_code == 200
        assert character_edit.json()["personality"].startswith("冷静")
        scene_edit = await client.patch(
            f"/api/v1/assets/{scene_id}",
            json={"lighting_atmosphere": "冷蓝手电光与红色应急灯"},
        )
        assert scene_edit.status_code == 200
        assert "红色应急灯" in scene_edit.json()["lighting_atmosphere"]
        prop_edit = await client.patch(f"/api/v1/assets/{prop_id}", json={"usage_status": "已出现"})
        assert prop_edit.status_code == 200
        assert prop_edit.json()["usage_status"] == "已出现"

        upload = await client.post(
            f"/api/v1/projects/{project_id}/media",
            data={"display_name": "林夏参考图", "description": "角色正面参考"},
            files={"file": ("linxia.png", png, "image/png")},
        )
        assert upload.status_code == 201, upload.text
        media = upload.json()
        media_id = media["id"]
        assert media["media_kind"] == "image"
        assert len(media["sha256"]) == 64
        content = await client.get(f"/api/v1/media/{media_id}/content")
        assert content.status_code == 200
        assert content.content == png
        assert content.headers["content-type"].startswith("image/png")

        media_link = await client.post(
            f"/api/v1/assets/{character_id}/media",
            json={"media_id": media_id, "role": "reference"},
        )
        assert media_link.status_code == 201
        linked_asset = await client.get(f"/api/v1/assets/{character_id}")
        assert linked_asset.json()["reference_media"][0]["media_id"] == media_id

        episode_asset = await client.post(
            f"/api/v1/episodes/{episode_ids[0]}/assets",
            json={"asset_id": character_id, "role": "主角", "note": "全场出现"},
        )
        episode_scene = await client.post(
            f"/api/v1/episodes/{episode_ids[0]}/assets",
            json={"asset_id": scene_id, "role": "主场景", "note": ""},
        )
        episode_prop = await client.post(
            f"/api/v1/episodes/{episode_ids[0]}/assets",
            json={"asset_id": prop_id, "role": "线索", "note": ""},
        )
        episode_media = await client.post(
            f"/api/v1/episodes/{episode_ids[0]}/media",
            json={"media_id": media_id, "role": "reference"},
        )
        assert episode_asset.status_code == episode_scene.status_code == 201
        assert episode_prop.status_code == episode_media.status_code == 201

        cover = await client.patch(
            f"/api/v1/projects/{project_id}", json={"cover_media_id": media_id}
        )
        assert cover.status_code == 200
        assert cover.json()["cover_media_id"] == media_id

    async with studio_client(settings) as client:
        persisted_project = await client.get(f"/api/v1/projects/{project_id}")
        assert persisted_project.status_code == 200
        assert persisted_project.json()["cover_media_id"] == media_id
        persisted_episodes = await client.get(f"/api/v1/projects/{project_id}/episodes")
        assert persisted_episodes.json()["total"] == 2
        episode_assets = await client.get(f"/api/v1/episodes/{episode_ids[0]}/assets")
        assert {item["asset_id"] for item in episode_assets.json()} == {
            character_id,
            scene_id,
            prop_id,
        }
        episode_media = await client.get(f"/api/v1/episodes/{episode_ids[0]}/media")
        assert episode_media.json()[0]["media_id"] == media_id

        for asset_id in (character_id, scene_id, prop_id):
            response = await client.delete(f"/api/v1/assets/{asset_id}")
            assert response.status_code == 204
        deleted_asset = await client.get(f"/api/v1/assets/{character_id}")
        assert deleted_asset.status_code == 404

        deleted_media = await client.delete(f"/api/v1/media/{media_id}")
        assert deleted_media.status_code == 409
        assert deleted_media.json()["error"]["code"] == "MEDIA_IN_USE"
        assert (await client.get(f"/api/v1/media/{media_id}/content")).status_code == 200
        assert list((tmp_path / "media" / "project" / project_id).glob("*"))
        assert (await client.get(f"/api/v1/projects/{project_id}")).json()[
            "cover_media_id"
        ] == media_id

        deleted_project = await client.delete(f"/api/v1/projects/{project_id}")
        assert deleted_project.status_code == 204
        assert (await client.get(f"/api/v1/projects/{project_id}")).status_code == 404
        assert (await client.get(f"/api/v1/episodes/{episode_ids[0]}")).status_code == 404
        assert (await client.get(f"/api/v1/scripts/{script_id}")).status_code == 404

        recycle = await client.get("/api/v1/projects/recycle-bin")
        assert recycle.status_code == 200
        assert project_id in {item["id"] for item in recycle.json()["items"]}
        assert next(item for item in recycle.json()["items"] if item["id"] == project_id)[
            "deleted_at"
        ]

        restored = await client.post(f"/api/v1/projects/{project_id}/restore")
        assert restored.status_code == 200, restored.text
        assert restored.json()["deleted_at"] is None
        assert (await client.get(f"/api/v1/projects/{project_id}")).status_code == 200
        assert (await client.get(f"/api/v1/projects/{project_id}/episodes")).json()["total"] == 2
        assert (await client.get(f"/api/v1/scripts/{script_id}")).status_code == 200
        assert (await client.get(f"/api/v1/media/{media_id}/content")).status_code == 200
        recycle_after_restore = await client.get("/api/v1/projects/recycle-bin")
        assert project_id not in {item["id"] for item in recycle_after_restore.json()["items"]}

        assert (await client.delete(f"/api/v1/projects/{project_id}")).status_code == 204
        purged = await client.post(
            "/api/v1/projects/recycle-bin/purge",
            json={"project_ids": [project_id]},
        )
        assert purged.status_code == 200, purged.text
        assert purged.json()["purged_count"] == 1
        recycle_after_purge = await client.get("/api/v1/projects/recycle-bin")
        assert project_id not in {item["id"] for item in recycle_after_purge.json()["items"]}
        assert (await client.post(f"/api/v1/projects/{project_id}/restore")).status_code == 404
