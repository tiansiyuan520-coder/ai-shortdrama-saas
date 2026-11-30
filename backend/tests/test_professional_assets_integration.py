import asyncio
import os
from collections.abc import AsyncIterator
from contextlib import asynccontextmanager
from pathlib import Path
from uuid import UUID

import pytest
from httpx import ASGITransport, AsyncClient
from sqlalchemy import update
from sqlalchemy.exc import DBAPIError

from app.core.config import Settings
from app.infrastructure.database import Database
from app.infrastructure.professional_models import (
    AnimeCharacterActionVersion,
    LiveActionCharacterProfileVersion,
)
from app.main import create_app

pytestmark = pytest.mark.integration


class NoopCache:
    async def check(self) -> float:
        return 1.0

    async def aclose(self) -> None:
        return None


@asynccontextmanager
async def professional_client(settings: Settings) -> AsyncIterator[AsyncClient]:
    database = Database(settings)
    app = create_app(settings=settings, database=database, cache=NoopCache())  # type: ignore[arg-type]
    async with app.router.lifespan_context(app):
        transport = ASGITransport(app=app)
        async with AsyncClient(
            transport=transport,
            base_url="http://professional",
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


async def set_production_type(
    client: AsyncClient,
    project_id: str,
    production_type: str,
) -> None:
    route = "REFERENCE_VIDEO" if production_type == "LIVE_ACTION" else "STORYBOARD"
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


async def create_episode(client: AsyncClient, project_id: str) -> str:
    script = await client.post(
        f"/api/v1/projects/{project_id}/scripts",
        json={"title": "专业资产", "description": "", "content": "正文", "status": "draft"},
    )
    assert script.status_code == 201, script.text
    episode = await client.post(
        f"/api/v1/projects/{project_id}/episodes",
        json={
            "script_id": script.json()["id"],
            "title": "第一集",
            "summary": "",
            "content": "正文",
            "duration_seconds": 90,
            "status": "draft",
        },
    )
    assert episode.status_code == 201, episode.text
    return episode.json()["id"]


async def upload_media(client: AsyncClient, project_id: str, name: str) -> dict:
    response = await client.post(
        f"/api/v1/projects/{project_id}/media",
        files={"file": (name, b"\x89PNG\r\n\x1a\nprofessional", "image/png")},
        data={"display_name": name},
    )
    assert response.status_code == 201, response.text
    return response.json()


@pytest.mark.skipif(
    not os.getenv("TEST_DATABASE_URL"),
    reason="TEST_DATABASE_URL is not configured",
)
async def test_live_action_professional_assets_and_integrity(tmp_path: Path) -> None:
    async with professional_client(settings_for(tmp_path)) as client:
        project_id = await create_project(client, "真专业资产")
        character = await create_asset(client, project_id, "character", "林砚")
        scene = await create_asset(client, project_id, "scene", "雨夜档案室")
        media = await upload_media(client, project_id, "定妆参考.png")
        episode_id = await create_episode(client, project_id)

        gate = await client.get(
            f"/api/v1/projects/{project_id}/professional/live/character-profiles"
        )
        assert gate.status_code == 409
        assert gate.json()["error"]["code"] == "PRODUCTION_TYPE_MISMATCH"

        await set_production_type(client, project_id, "LIVE_ACTION")
        profile = await client.post(
            f"/api/v1/projects/{project_id}/professional/live/character-profiles",
            json={"asset_id": character["id"], "name": "林砚表演档案"},
        )
        assert profile.status_code == 201, profile.text
        profile_id = profile.json()["id"]
        version = await client.post(
            f"/api/v1/projects/{project_id}/professional/live/character-profiles/"
            f"{profile_id}/versions",
            json={
                "source_asset_version_id": character["current_version_id"],
                "performance_tone": "克制、警觉",
                "speech_rhythm": "短句，停顿明确",
                "voice_description": "低而清晰",
                "portrait_authorization_status": "PENDING",
                "portrait_authorization_note": "制作提示，需完成演员确认",
                "make_current": True,
                "base_revision": 1,
                "expected_current_version_id": None,
                "media": [{"media_id": media["id"], "role": "MAKEUP", "ordinal": 0}],
            },
        )
        assert version.status_code == 201, version.text
        assert version.json()["content_digest"] != version.json()["basis_digest"]
        assert version.json()["media"][0]["media_sha256"] == media["sha256"]
        profile_after = await client.get(
            f"/api/v1/projects/{project_id}/professional/live/character-profiles/{profile_id}"
        )
        assert profile_after.json()["revision"] == 2
        assert profile_after.json()["current_version_id"] == version.json()["id"]

        historical = await client.post(
            f"/api/v1/projects/{project_id}/professional/live/character-profiles/"
            f"{profile_id}/versions",
            json={
                "source_asset_version_id": character["current_version_id"],
                "portrait_authorization_status": "APPROVED",
                "portrait_authorization_note": "新版本才可调整授权状态",
                "make_current": False,
            },
        )
        assert historical.status_code == 201, historical.text
        assert historical.json()["version_no"] == 2

        async def activate() -> int:
            return (
                await client.post(
                    f"/api/v1/projects/{project_id}/professional/live/character-profiles/"
                    f"{profile_id}/versions/{historical.json()['id']}/activate",
                    json={
                        "base_revision": 2,
                        "expected_current_version_id": version.json()["id"],
                    },
                )
            ).status_code

        assert sorted(await asyncio.gather(activate(), activate())) == [200, 409]

        database: Database = client._transport.app.state.database  # type: ignore[attr-defined]
        async with database.session_factory() as session:
            with pytest.raises(DBAPIError, match="professional immutable"):
                await session.execute(
                    update(LiveActionCharacterProfileVersion)
                    .where(LiveActionCharacterProfileVersion.id == UUID(version.json()["id"]))
                    .values(performance_tone="in-place mutation")
                )
                await session.commit()
            await session.rollback()

        wardrobe = await client.post(
            f"/api/v1/projects/{project_id}/professional/live/wardrobes",
            json={"asset_id": character["id"], "name": "雨夜大衣"},
        )
        assert wardrobe.status_code == 201, wardrobe.text
        wardrobe_version = await client.post(
            f"/api/v1/projects/{project_id}/professional/live/wardrobes/"
            f"{wardrobe.json()['id']}/versions",
            json={
                "source_asset_version_id": character["current_version_id"],
                "display_name": "雨夜大衣",
                "continuity_note": "左袖雨水污损",
                "damage_state": "湿润",
                "make_current": True,
                "base_revision": 1,
                "expected_current_version_id": None,
            },
        )
        assert wardrobe_version.status_code == 201, wardrobe_version.text

        scene_profile = await client.post(
            f"/api/v1/projects/{project_id}/professional/live/scene-profiles",
            json={"asset_id": scene["id"], "name": "档案室制作档案"},
        )
        assert scene_profile.status_code == 201, scene_profile.text
        scene_version = await client.post(
            f"/api/v1/projects/{project_id}/professional/live/scene-profiles/"
            f"{scene_profile.json()['id']}/versions",
            json={
                "source_asset_version_id": scene["current_version_id"],
                "production_mode": "STUDIO",
                "location": "旧档案室棚景",
                "weather": "人工雨",
                "lighting_plan": "冷色侧逆光",
                "make_current": True,
                "base_revision": 1,
                "expected_current_version_id": None,
            },
        )
        assert scene_version.status_code == 201, scene_version.text

        camera = await client.post(
            f"/api/v1/projects/{project_id}/professional/live/camera-setups",
            json={"asset_id": scene["id"], "name": "档案室机位 A"},
        )
        assert camera.status_code == 201, camera.text
        camera_version = await client.post(
            f"/api/v1/projects/{project_id}/professional/live/camera-setups/"
            f"{camera.json()['id']}/versions",
            json={
                "source_scene_asset_version_id": scene["current_version_id"],
                "shot_size": "中景",
                "angle": "平视",
                "lens_range": "35-50mm",
                "movement": "缓慢推近",
                "make_current": True,
                "base_revision": 1,
                "expected_current_version_id": None,
            },
        )
        assert camera_version.status_code == 201, camera_version.text

        note = await client.post(
            f"/api/v1/projects/{project_id}/professional/live/performance-notes",
            json={"asset_id": character["id"], "name": "发现缺页表演笔记"},
        )
        assert note.status_code == 201, note.text
        note_version = await client.post(
            f"/api/v1/projects/{project_id}/professional/live/performance-notes/"
            f"{note.json()['id']}/versions",
            json={
                "source_asset_version_id": character["current_version_id"],
                "valid_from_episode_id": episode_id,
                "valid_to_episode_id": episode_id,
                "action_beats": "翻页，停顿，抬眼",
                "emotion": "警觉",
                "make_current": True,
                "base_revision": 1,
                "expected_current_version_id": None,
            },
        )
        assert note_version.status_code == 201, note_version.text

        delete_media = await client.delete(f"/api/v1/media/{media['id']}")
        assert delete_media.status_code == 409
        assert delete_media.json()["error"]["code"] == "MEDIA_IN_USE"

        other_live = await create_project(client, "另一真人项目")
        await set_production_type(client, other_live, "LIVE_ACTION")
        cross_project = await client.get(
            f"/api/v1/projects/{other_live}/professional/live/character-profiles/{profile_id}"
        )
        assert cross_project.status_code == 404

        bad_source = await client.post(
            f"/api/v1/projects/{project_id}/professional/live/camera-setups/"
            f"{camera.json()['id']}/versions",
            json={
                "source_scene_asset_version_id": scene["current_version_id"],
                "shot_size": "特写",
            },
        )
        assert bad_source.status_code == 201
        await client.delete(f"/api/v1/projects/{project_id}")
        after_delete = await client.get(
            f"/api/v1/projects/{project_id}/professional/live/character-profiles"
        )
        assert after_delete.status_code == 404
        assert after_delete.json()["error"]["code"] == "PROJECT_NOT_FOUND"
        await client.delete(f"/api/v1/projects/{other_live}")


@pytest.mark.skipif(
    not os.getenv("TEST_DATABASE_URL"),
    reason="TEST_DATABASE_URL is not configured",
)
async def test_anime_professional_assets_timeline_and_motion_panel(tmp_path: Path) -> None:
    async with professional_client(settings_for(tmp_path)) as client:
        project_id = await create_project(client, "2D专业资产")
        await set_production_type(client, project_id, "ANIME_2D")
        character = await create_asset(client, project_id, "character", "沈禾")
        scene = await create_asset(client, project_id, "scene", "天台")
        prop = await create_asset(client, project_id, "prop", "旧钥匙")
        media = await upload_media(client, project_id, "三视图参考.png")
        episode_id = await create_episode(client, project_id)

        bible = await client.post(f"/api/v1/projects/{project_id}/professional/anime/style-bible")
        assert bible.status_code == 201, bible.text
        style_version = await client.post(
            f"/api/v1/projects/{project_id}/professional/anime/style-bible/versions",
            json={
                "line_style": "干净主线，局部粗细变化",
                "color_palette": "冷青与暖橙对比",
                "shadow_style": "两段赛璐璐阴影",
                "consistency_rules": "眼睛高光方向一致",
                "make_current": True,
                "base_revision": 1,
                "expected_current_version_id": None,
            },
        )
        assert style_version.status_code == 201, style_version.text

        design = await client.post(
            f"/api/v1/projects/{project_id}/professional/anime/character-designs",
            json={"asset_id": character["id"], "name": "沈禾标准设计"},
        )
        assert design.status_code == 201, design.text
        design_version = await client.post(
            f"/api/v1/projects/{project_id}/professional/anime/character-designs/"
            f"{design.json()['id']}/versions",
            json={
                "source_asset_version_id": character["current_version_id"],
                "style_bible_version_id": style_version.json()["id"],
                "concept": "克制的高中生侦探",
                "silhouette": "短外套形成清晰三角轮廓",
                "make_current": True,
                "base_revision": 1,
                "expected_current_version_id": None,
                "media": [{"media_id": media["id"], "role": "DESIGN", "ordinal": 0}],
            },
        )
        assert design_version.status_code == 201, design_version.text

        model_sheet = await client.post(
            f"/api/v1/projects/{project_id}/professional/anime/model-sheets",
            json={
                "design_version_id": design_version.json()["id"],
                "title": "沈禾三视图",
                "views": [
                    {
                        "view_type": "FRONT",
                        "ordinal": 0,
                        "illustration_note": "正面全身",
                        "media": [{"media_id": media["id"], "role": "FRONT", "ordinal": 0}],
                    },
                    {
                        "view_type": "SIDE",
                        "ordinal": 1,
                        "illustration_note": "侧面比例",
                    },
                ],
            },
        )
        assert model_sheet.status_code == 201, model_sheet.text
        assert [view["view_type"] for view in model_sheet.json()["views"]] == [
            "FRONT",
            "SIDE",
        ]
        assert model_sheet.json()["views"][0]["media"][0]["media_sha256"] == media["sha256"]

        expression = await client.post(
            f"/api/v1/projects/{project_id}/professional/anime/expressions",
            json={
                "character_asset_id": character["id"],
                "design_id": design.json()["id"],
                "name": "警觉",
            },
        )
        assert expression.status_code == 201, expression.text
        expression_version = await client.post(
            f"/api/v1/projects/{project_id}/professional/anime/expressions/"
            f"{expression.json()['id']}/versions",
            json={
                "character_design_version_id": design_version.json()["id"],
                "display_name": "警觉",
                "eye_change": "瞳孔收紧",
                "make_current": True,
                "base_revision": 1,
                "expected_current_version_id": None,
            },
        )
        assert expression_version.status_code == 201, expression_version.text

        pose = await client.post(
            f"/api/v1/projects/{project_id}/professional/anime/poses",
            json={
                "character_asset_id": character["id"],
                "design_id": design.json()["id"],
                "name": "侧身回望",
            },
        )
        assert pose.status_code == 201, pose.text
        pose_version = await client.post(
            f"/api/v1/projects/{project_id}/professional/anime/poses/{pose.json()['id']}/versions",
            json={
                "character_design_version_id": design_version.json()["id"],
                "display_name": "侧身回望",
                "body_rotation": "躯干转向 45 度",
                "make_current": True,
                "base_revision": 1,
                "expected_current_version_id": None,
            },
        )
        assert pose_version.status_code == 201, pose_version.text

        action = await client.post(
            f"/api/v1/projects/{project_id}/professional/anime/actions",
            json={
                "character_asset_id": character["id"],
                "design_id": design.json()["id"],
                "name": "回身开锁",
            },
        )
        assert action.status_code == 201, action.text
        action_version = await client.post(
            f"/api/v1/projects/{project_id}/professional/anime/actions/"
            f"{action.json()['id']}/versions",
            json={
                "character_design_version_id": design_version.json()["id"],
                "display_name": "回身开锁",
                "duration_ms": 1800,
                "make_current": True,
                "base_revision": 1,
                "expected_current_version_id": None,
                "keyframes": [
                    {
                        "ordinal": 0,
                        "relative_time_ms": 0,
                        "pose_version_id": pose_version.json()["id"],
                        "expression_version_id": expression_version.json()["id"],
                        "action_note": "回身",
                    },
                    {
                        "ordinal": 1,
                        "relative_time_ms": 1200,
                        "action_note": "插入钥匙",
                        "media": [{"media_id": media["id"], "role": "KEYFRAME", "ordinal": 0}],
                    },
                ],
            },
        )
        assert action_version.status_code == 201, action_version.text
        assert len(action_version.json()["keyframes"]) == 2

        scene_design = await client.post(
            f"/api/v1/projects/{project_id}/professional/anime/scene-designs",
            json={"asset_id": scene["id"], "name": "天台夜景设计"},
        )
        assert scene_design.status_code == 201, scene_design.text
        scene_version = await client.post(
            f"/api/v1/projects/{project_id}/professional/anime/scene-designs/"
            f"{scene_design.json()['id']}/versions",
            json={
                "source_asset_version_id": scene["current_version_id"],
                "style_bible_version_id": style_version.json()["id"],
                "display_name": "天台夜景设计",
                "perspective": "三点透视",
                "make_current": True,
                "base_revision": 1,
                "expected_current_version_id": None,
                "layers": [
                    {
                        "layer_role": "BACKGROUND",
                        "ordinal": 0,
                        "description": "城市天际线",
                    },
                    {
                        "layer_role": "FOREGROUND",
                        "ordinal": 1,
                        "description": "栏杆前景",
                    },
                ],
            },
        )
        assert scene_version.status_code == 201, scene_version.text

        prop_design = await client.post(
            f"/api/v1/projects/{project_id}/professional/anime/prop-designs",
            json={"asset_id": prop["id"], "name": "旧钥匙设计"},
        )
        assert prop_design.status_code == 201, prop_design.text
        prop_version = await client.post(
            f"/api/v1/projects/{project_id}/professional/anime/prop-designs/"
            f"{prop_design.json()['id']}/versions",
            json={
                "source_asset_version_id": prop["current_version_id"],
                "style_bible_version_id": style_version.json()["id"],
                "display_name": "旧钥匙设计",
                "material_notes": "黄铜氧化",
                "make_current": True,
                "base_revision": 1,
                "expected_current_version_id": None,
            },
        )
        assert prop_version.status_code == 201, prop_version.text

        timeline = await client.post(
            f"/api/v1/projects/{project_id}/professional/anime/timelines",
            json={
                "name": "第一集角色线",
                "episode_id": episode_id,
                "character_design_id": design.json()["id"],
            },
        )
        assert timeline.status_code == 201, timeline.text
        timeline_version = await client.post(
            f"/api/v1/projects/{project_id}/professional/anime/timelines/"
            f"{timeline.json()['id']}/versions",
            json={
                "episode_id": episode_id,
                "character_design_id": design.json()["id"],
                "title": "回身开锁",
                "duration_ms": 2000,
                "frame_rate": "24fps",
                "make_current": True,
                "base_revision": 1,
                "expected_current_version_id": None,
                "tracks": [
                    {
                        "track_type": "CHARACTER",
                        "name": "沈禾动作",
                        "ordinal": 0,
                        "events": [
                            {
                                "event_type": "ACTION",
                                "start_ms": 0,
                                "end_ms": 1800,
                                "ordinal": 0,
                                "character_action_version_id": action_version.json()["id"],
                                "expression_version_id": expression_version.json()["id"],
                                "pose_version_id": pose_version.json()["id"],
                                "description": "回身开锁",
                            }
                        ],
                    }
                ],
            },
        )
        assert timeline_version.status_code == 201, timeline_version.text
        assert timeline_version.json()["tracks"][0]["events"][0]["event_type"] == "ACTION"

        refreshed = await client.get(
            f"/api/v1/projects/{project_id}/professional/anime/timelines/"
            f"{timeline.json()['id']}/versions"
        )
        assert refreshed.status_code == 200
        assert refreshed.json()[0]["content_digest"] == timeline_version.json()["content_digest"]

        database: Database = client._transport.app.state.database  # type: ignore[attr-defined]
        async with database.session_factory() as session:
            with pytest.raises(Exception, match="professional immutable"):
                await session.execute(
                    update(AnimeCharacterActionVersion)
                    .where(AnimeCharacterActionVersion.id == UUID(action_version.json()["id"]))
                    .values(display_name="原地修改")
                )
                await session.commit()
            await session.rollback()

        bad_keyframe = await client.post(
            f"/api/v1/projects/{project_id}/professional/anime/actions/"
            f"{action.json()['id']}/versions",
            json={
                "character_design_version_id": design_version.json()["id"],
                "display_name": "错误关键帧",
                "keyframes": [{"ordinal": 0}, {"ordinal": 0}],
            },
        )
        assert bad_keyframe.status_code == 422

        motion_project = await create_project(client, "动态漫专业资产")
        await set_production_type(client, motion_project, "MOTION_COMIC")
        panel = await client.post(
            f"/api/v1/projects/{motion_project}/professional/motion-comic/panels",
            json={"name": "第一格", "episode_id": None, "panel_order": 0},
        )
        assert panel.status_code == 201, panel.text
        panel_version = await client.post(
            f"/api/v1/projects/{motion_project}/professional/motion-comic/panels/"
            f"{panel.json()['id']}/versions",
            json={
                "composition": "人物在右，钥匙在左下",
                "reading_rhythm": "由左至右",
                "enter_direction": "LEFT",
                "exit_direction": "RIGHT",
                "make_current": True,
                "base_revision": 1,
                "expected_current_version_id": None,
            },
        )
        assert panel_version.status_code == 201, panel_version.text

        cross_design = await client.post(
            f"/api/v1/projects/{motion_project}/professional/motion-comic/panels/"
            f"{panel.json()['id']}/versions",
            json={"character_design_versions": [{"id": design_version.json()["id"], "ordinal": 0}]},
        )
        assert cross_design.status_code == 404

        await client.delete(f"/api/v1/projects/{project_id}")
        await client.delete(f"/api/v1/projects/{motion_project}")
