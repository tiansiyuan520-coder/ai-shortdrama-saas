import os
from collections.abc import AsyncIterator
from contextlib import asynccontextmanager
from pathlib import Path
from uuid import UUID

import pytest
from httpx import ASGITransport, AsyncClient
from sqlalchemy import func, select

from app.application.agent_tools import ToolContext, ToolExecutionError, ToolRegistry
from app.application.production_worker import ProductionWorker
from app.core.config import Settings
from app.infrastructure.completeness_models import (
    MotionComicPanelDialogue,
    MotionComicPanelLayer,
    MotionComicPanelMotion,
)
from app.infrastructure.database import Database
from app.infrastructure.database_models import (
    AgentSession,
    ProductionTask,
)
from app.infrastructure.production_governance_models import (
    ProductionArtifact,
    Prompt,
    ReviewDecision,
)
from app.infrastructure.production_storyboard_models import (
    MotionComicSequence,
    MotionComicSequenceVersion,
    Scene,
    Shot,
    Storyboard,
    StoryEvent,
)
from app.infrastructure.professional_models import (
    AnimeCharacterDesign,
    AnimeCharacterDesignVersion,
    AnimeCharacterModelSheetVersion,
    AnimeStyleBible,
    AnimeStyleBibleVersion,
    MotionComicPanel,
    MotionComicPanelVersion,
)
from app.main import create_app

pytestmark = pytest.mark.integration


class NoopCache:
    async def check(self) -> float:
        return 1.0

    async def aclose(self) -> None:
        return None


@asynccontextmanager
async def agent_client(settings: Settings) -> AsyncIterator[AsyncClient]:
    database = Database(settings)
    app = create_app(settings=settings, database=database, cache=NoopCache())  # type: ignore[arg-type]
    async with app.router.lifespan_context(app):
        transport = ASGITransport(app=app)
        async with AsyncClient(
            transport=transport,
            base_url="http://agent-production",
            timeout=30,
        ) as client:
            yield client


def settings_for(tmp_path: Path) -> Settings:
    return Settings(
        environment="test",
        database_url=os.environ["TEST_DATABASE_URL"],
        database_pool_size=6,
        media_root=str(tmp_path / "media"),
        production_worker_poll_seconds=0.1,
        production_worker_lease_seconds=30,
        production_worker_heartbeat_seconds=1,
    )


async def create_project(
    client: AsyncClient,
    name: str,
    *,
    production_type: str,
    capability_status: str = "READY",
) -> dict[str, object]:
    project = await client.post(
        "/api/v1/projects",
        json={"name": name, "content_mode": "drama", "planned_episode_count": 1},
    )
    assert project.status_code == 201, project.text
    profile = await client.patch(
        f"/api/v1/projects/{project.json()['id']}/production-profile",
        json={
            "base_revision": 1,
            "production_type": production_type,
            "generation_route": "STORYBOARD",
            "capability_status": capability_status,
        },
    )
    assert profile.status_code == 200, profile.text
    return project.json()


async def create_episode_with_character(
    client: AsyncClient,
    project_id: str,
) -> tuple[dict[str, object], dict[str, object]]:
    script = await client.post(
        f"/api/v1/projects/{project_id}/scripts",
        json={"title": "Agent 第八批剧本", "description": "", "content": "正文", "status": "draft"},
    )
    assert script.status_code == 201, script.text
    episode = await client.post(
        f"/api/v1/projects/{project_id}/episodes",
        json={
            "script_id": script.json()["id"],
            "title": "第一集",
            "summary": "雨夜档案室",
            "content": "角色发现密卷",
            "duration_seconds": 90,
            "status": "draft",
        },
    )
    assert episode.status_code == 201, episode.text
    character = await client.post(
        f"/api/v1/projects/{project_id}/assets",
        json={"asset_type": "character", "name": "林夏"},
    )
    assert character.status_code == 201, character.text
    assert character.json()["current_version_id"]
    return episode.json(), character.json()


async def tool_context(
    database: Database,
    session_id: UUID,
) -> tuple[ToolContext, UUID, UUID, str, str]:
    session = database.session_factory()
    agent_session = await session.get(AgentSession, session_id)
    if agent_session is None:
        raise RuntimeError("AgentSession missing")
    run = AgentSession
    del run
    context = ToolContext(
        session=session,
        settings=Settings(environment="test"),
        organization_id=agent_session.organization_id,
        project_id=agent_session.project_id,
        run_id=agent_session.id,
        session_id=agent_session.id,
        user_ref=agent_session.user_ref,
        profile_slug=agent_session.profile_slug,
        production_type=agent_session.production_type,
        generation_route=agent_session.generation_route,
        capability_status=agent_session.capability_status,
    )
    return (
        context,
        agent_session.project_id,
        agent_session.id,
        agent_session.production_type,
        agent_session.generation_route,
    )


@pytest.mark.skipif(
    not os.getenv("TEST_DATABASE_URL"),
    reason="TEST_DATABASE_URL is not configured",
)
async def test_live_action_tool_chain_runs_real_business_and_tasks(tmp_path: Path) -> None:
    settings = settings_for(tmp_path)
    async with agent_client(settings) as client:
        project = await create_project(client, "第八批真人事具链", production_type="LIVE_ACTION")
        project_id = str(project["id"])
        episode, character = await create_episode_with_character(client, project_id)
        session = await client.post(
            f"/api/v1/projects/{project_id}/agent-sessions",
            json={
                "profile_slug": "director",
                "title": "真人单集非媒体制作",
                "context": [
                    {
                        "target_type": "EPISODE",
                        "target_id": episode["id"],
                        "role": "PRIMARY",
                    },
                    {
                        "target_type": "ASSET",
                        "target_id": character["id"],
                        "role": "REFERENCE",
                    },
                ],
            },
        )
        assert session.status_code == 201, session.text
        session_body = session.json()
        assert session_body["production_type"] == "LIVE_ACTION"
        assert session_body["capability_status"] == "READY"
        assert {item["target_type"] for item in session_body["context"]} == {"EPISODE", "ASSET"}
        database: Database = client._transport.app.state.database  # type: ignore[attr-defined]
        context, _, session_id, _, _ = await tool_context(database, UUID(session_body["id"]))
        registry: ToolRegistry = client._transport.app.state.agent_tool_registry

        story_args = {
            "episode_id": episode["id"],
            "scene_title": "雨夜档案室",
            "scene_summary": "林夏进入档案室寻找密卷。",
            "dramatic_purpose": "发现关键线索",
            "time_text": "夜",
            "location_text": "档案室",
            "interior_exterior": "INTERIOR",
            "conflict": "门外脚步声逼近",
            "turning_point": "发现密卷",
            "characters": [
                {
                    "character_asset_id": character["id"],
                    "character_asset_version_id": character["current_version_id"],
                }
            ],
            "event_title": "发现密卷",
            "event_type": "REVELATION",
            "event_summary": "林夏从暗格取出密卷。",
            "trigger_reason": "寻找失踪档案",
            "outcome": "确认密卷存在",
            "hook": "卷首出现自己的名字",
            "shots": [
                {
                    "name": "林夏推开档案室门",
                    "shot_size": "全景",
                    "angle": "平视",
                    "camera_position": "门外",
                    "movement": "缓慢推入",
                    "duration_ms": 2500,
                    "visual_action": "林夏推门，雨光落在档案柜上。",
                    "dialogue_summary": "",
                    "sound_design": "雨声与脚步",
                    "transition": "直切",
                    "action_source_note": "分集正文：角色进入档案室。",
                },
                {
                    "name": "发现密卷特写",
                    "shot_size": "特写",
                    "angle": "俯拍",
                    "camera_position": "手部上方",
                    "movement": "轻微下压",
                    "duration_ms": 2200,
                    "visual_action": "林夏抽出密卷，指尖停住。",
                    "dialogue_summary": "林夏：怎么会是我的名字？",
                    "sound_design": "纸张摩擦",
                    "transition": "淡出",
                    "action_source_note": "分集正文：角色发现密卷。",
                },
            ],
            "storyboard_title": "真人档案室分镜",
            "storyboard_summary": "两镜建立发现密卷动作。",
            "panels": [
                {
                    "composition": "门框与档案柜形成纵深。",
                    "action_description": "推门进入",
                    "dialogue_hint": "",
                    "sound_hint": "雨声",
                    "transition_hint": "直切",
                    "duration_ms": 2500,
                },
                {
                    "composition": "手部与密卷占画面中心。",
                    "action_description": "抽出密卷",
                    "dialogue_hint": "惊讶低语",
                    "sound_hint": "纸张摩擦",
                    "transition_hint": "淡出",
                    "duration_ms": 2200,
                },
            ],
        }
        story = await registry.invoke("production.create_storyboard_bundle", 1, story_args, context)
        await context.session.commit()
        shot_v1 = story.content["shots"][0]
        prompt = await registry.invoke(
            "prompt.create_version",
            1,
            {
                "prompt_name": "真人档案室镜头提示词",
                "purpose": "SHOT_IMAGE",
                "target_type": "SHOT",
                "target_id": shot_v1["shot_id"],
                "instruction": "雨夜档案室，冷色轮廓光，电影质感，非媒体生产。",
                "negative_prompt": "不生成视频，不添加未授权标识",
                "references": [
                    {
                        "slot_key": "shot",
                        "role": "SHOT",
                        "source_type": "SHOT_VERSION",
                        "source_id": shot_v1["shot_id"],
                        "source_version_id": shot_v1["shot_version_id"],
                        "ordinal": 0,
                    },
                    {
                        "slot_key": "scene",
                        "role": "SCENE",
                        "source_type": "SCENE_VERSION",
                        "source_id": story.content["scene_id"],
                        "source_version_id": story.content["scene_version_id"],
                        "ordinal": 1,
                    },
                ],
                "constraints": [
                    {"constraint_type": "CONTENT", "text": "本阶段仅文本制作资料", "ordinal": 0}
                ],
            },
            context,
        )
        await context.session.commit()
        review = await registry.invoke(
            "review.approve_and_lock",
            1,
            {
                "target_type": "PROMPT_VERSION",
                "target_id": prompt.content["prompt_id"],
                "target_version_id": prompt.content["prompt_version_id"],
                "note": "非媒体制作链工具集成验收",
                "evidence": [
                    {
                        "role": "SHOT",
                        "source_type": "SHOT_VERSION",
                        "source_id": shot_v1["shot_id"],
                        "source_version_id": shot_v1["shot_version_id"],
                        "ordinal": 0,
                    }
                ],
            },
            context,
        )
        await context.session.commit()
        artifact = await registry.invoke(
            "artifact.record_version",
            1,
            {
                "name": "真人单集非媒体清单",
                "episode_id": episode["id"],
                "summary": "Prompt 与分镜的受控非媒体 Basis",
                "payload": {"scope": "single-episode", "media_generated": False},
                "inputs": [
                    {
                        "source_type": "PROMPT_VERSION",
                        "source_id": prompt.content["prompt_id"],
                        "source_version_id": prompt.content["prompt_version_id"],
                        "role": "PROMPT",
                        "ordinal": 0,
                    },
                    {
                        "source_type": "STORYBOARD_VERSION",
                        "source_id": story.content["storyboard_id"],
                        "source_version_id": story.content["storyboard_version_id"],
                        "role": "STORYBOARD",
                        "ordinal": 1,
                    },
                ],
            },
            context,
        )
        await context.session.commit()
        scheduled = await registry.invoke(
            "production.schedule_checks",
            1,
            {
                "prompt_id": prompt.content["prompt_id"],
                "prompt_version_id": prompt.content["prompt_version_id"],
                "lock_id": review.content["lock_id"],
                "artifact_id": artifact.content["artifact_id"],
                "max_attempts": 2,
                "timeout_seconds": 30,
            },
            context,
        )
        await context.session.commit()
        task_ids = [UUID(item["task_id"]) for item in scheduled.content["tasks"]]
        worker = ProductionWorker(settings=settings, database=database)
        for _ in range(3):
            assert await worker.run_once(project_id=UUID(project_id))
        async with database.session_factory() as verify:
            tasks = list(
                (
                    await verify.scalars(
                        select(ProductionTask).where(ProductionTask.id.in_(task_ids))
                    )
                ).all()
            )
            assert {task.status for task in tasks} == {"SUCCEEDED"}
            assert (
                await verify.scalar(
                    select(func.count())
                    .select_from(Scene)
                    .where(Scene.project_id == UUID(project_id))
                )
                == 1
            )
            assert (
                await verify.scalar(
                    select(func.count())
                    .select_from(StoryEvent)
                    .where(StoryEvent.project_id == UUID(project_id))
                )
                == 1
            )
            assert (
                await verify.scalar(
                    select(func.count())
                    .select_from(Shot)
                    .where(Shot.project_id == UUID(project_id))
                )
                == 2
            )
            assert (
                await verify.scalar(
                    select(func.count())
                    .select_from(Storyboard)
                    .where(Storyboard.project_id == UUID(project_id))
                )
                == 1
            )
            assert (
                await verify.scalar(
                    select(func.count())
                    .select_from(Prompt)
                    .where(Prompt.project_id == UUID(project_id))
                )
                == 1
            )
            assert (
                await verify.scalar(
                    select(func.count())
                    .select_from(ReviewDecision)
                    .where(ReviewDecision.project_id == UUID(project_id))
                )
                == 1
            )
            assert (
                await verify.scalar(
                    select(func.count())
                    .select_from(ProductionArtifact)
                    .where(ProductionArtifact.project_id == UUID(project_id))
                )
                == 1
            )

        workflow = await client.post(
            f"/api/v1/projects/{project_id}/workflows",
            json={"name": "Agent 任务画布", "description": ""},
        )
        await registry.invoke(
            "canvas.create_reference_node",
            1,
            {
                "workflow_id": workflow.json()["id"],
                "ref_kind": "task",
                "ref_id": scheduled.content["tasks"][0]["task_id"],
                "name": "Agent 创建的生产任务",
            },
            context,
        )
        await context.session.commit()
        await context.session.close()

        await client.delete(f"/api/v1/projects/{project_id}")


@pytest.mark.skipif(
    not os.getenv("TEST_DATABASE_URL"),
    reason="TEST_DATABASE_URL is not configured",
)
async def test_anime_motion_3d_and_context_scope(tmp_path: Path) -> None:
    settings = settings_for(tmp_path)
    async with agent_client(settings) as client:
        anime = await create_project(client, "第八批 2D 单集", production_type="ANIME_2D")
        anime_id = str(anime["id"])
        episode, character = await create_episode_with_character(client, anime_id)
        session = await client.post(
            f"/api/v1/projects/{anime_id}/agent-sessions",
            json={
                "profile_slug": "visual_director",
                "title": "2D 单集非媒体制作",
                "context": [
                    {"target_type": "EPISODE", "target_id": episode["id"]},
                    {"target_type": "ASSET", "target_id": character["id"]},
                ],
            },
        )
        assert session.status_code == 201, session.text
        database: Database = client._transport.app.state.database  # type: ignore[attr-defined]
        context, _, _, _, _ = await tool_context(database, UUID(session.json()["id"]))
        registry: ToolRegistry = client._transport.app.state.agent_tool_registry
        design = await registry.invoke(
            "anime.create_character_design",
            1,
            {
                "character_asset_id": character["id"],
                "source_asset_version_id": character["current_version_id"],
                "design_name": "林夏 2D 设计",
                "line_style": "干净线条",
                "color_palette": "冷青与暗红",
                "proportion_rules": "七头身",
                "concept": "冷静调查者的雨夜造型",
                "silhouette": "长外套修长轮廓",
                "proportions": "七头身",
                "line_language": "清晰勾线",
                "color_notes": "冷色阴影",
                "expression_notes": "克制警觉",
                "costume_notes": "黑色长外套",
                "consistency_notes": "保持发梢和领口形状",
                "views": [
                    {"view_type": "FRONT", "ordinal": 0, "illustration_note": "正面"},
                    {"view_type": "THREE_QUARTER", "ordinal": 1, "illustration_note": "三分之四"},
                    {"view_type": "SIDE", "ordinal": 2, "illustration_note": "侧面"},
                ],
            },
            context,
        )
        await context.session.commit()
        assert design.content["design_version_id"]
        async with database.session_factory() as verify:
            assert (
                await verify.scalar(
                    select(func.count())
                    .select_from(AnimeStyleBible)
                    .where(AnimeStyleBible.project_id == UUID(anime_id))
                )
                == 1
            )
            assert (
                await verify.scalar(
                    select(func.count())
                    .select_from(AnimeStyleBibleVersion)
                    .where(AnimeStyleBibleVersion.project_id == UUID(anime_id))
                )
                >= 1
            )
            assert (
                await verify.scalar(
                    select(func.count())
                    .select_from(AnimeCharacterDesign)
                    .where(AnimeCharacterDesign.project_id == UUID(anime_id))
                )
                == 1
            )
            assert (
                await verify.scalar(
                    select(func.count())
                    .select_from(AnimeCharacterDesignVersion)
                    .where(AnimeCharacterDesignVersion.project_id == UUID(anime_id))
                )
                >= 1
            )
            assert (
                await verify.scalar(
                    select(func.count())
                    .select_from(AnimeCharacterModelSheetVersion)
                    .where(AnimeCharacterModelSheetVersion.project_id == UUID(anime_id))
                )
                >= 1
            )

        motion = await create_project(client, "第八批动态漫", production_type="MOTION_COMIC")
        motion_id = str(motion["id"])
        motion_episode, _ = await create_episode_with_character(client, motion_id)
        motion_session = await client.post(
            f"/api/v1/projects/{motion_id}/agent-sessions",
            json={
                "profile_slug": "visual_director",
                "title": "动态漫最小 Tool",
                "context": [{"target_type": "EPISODE", "target_id": motion_episode["id"]}],
            },
        )
        motion_context, _, _, _, _ = await tool_context(database, UUID(motion_session.json()["id"]))
        panel_result = await registry.invoke(
            "motion_comic.create_panel",
            1,
            {
                "episode_id": motion_episode["id"],
                "name": "雨夜密卷 Panel",
                "composition": "门缝光线照在密卷上",
                "reading_rhythm": "短停顿后翻页",
                "enter_direction": "从右进入",
                "exit_direction": "向左离场",
                "sound_hint": "雨声",
                "crop_x": 10,
                "crop_y": 20,
                "crop_width": 800,
                "crop_height": 1200,
                "transition": "PANEL_CUT",
                "dialogues": [
                    {
                        "bubble_type": "SPEECH",
                        "text": "怎么会是我的名字？",
                        "x": 40,
                        "y": 30,
                        "width": 240,
                        "height": 100,
                        "ordinal": 0,
                    }
                ],
                "layers": [
                    {
                        "layer_type": "BACKGROUND",
                        "note": "雨夜档案架",
                        "ordinal": 0,
                    },
                    {
                        "layer_type": "FOREGROUND",
                        "note": "密卷前景",
                        "ordinal": 1,
                    },
                ],
                "motions": [
                    {
                        "motion_type": "PUSH",
                        "start_ms": 0,
                        "end_ms": 1200,
                        "amount": 12,
                        "direction": "IN",
                        "note": "缓慢推近",
                        "ordinal": 0,
                    }
                ],
            },
            motion_context,
        )
        await motion_context.session.commit()
        sequence_result = await registry.invoke(
            "motion_comic.create_sequence",
            1,
            {
                "episode_id": motion_episode["id"],
                "name": "雨夜密卷 Sequence",
                "title": "密卷展开",
                "reading_order": "RIGHT_TO_LEFT",
                "section_summary": "从门缝光线过渡到密卷特写",
                "panels": [
                    {
                        "panel_id": panel_result.content["panel_id"],
                        "panel_version_id": panel_result.content["panel_version_id"],
                        "panel_order": 0,
                        "reading_note": "短停顿后进入下一格",
                    }
                ],
            },
            motion_context,
        )
        await motion_context.session.commit()
        assert sequence_result.content["sequence_version_id"]
        assert any(link.target_type == "MOTION_SEQUENCE" for link in sequence_result.business_links)
        async with database.session_factory() as verify:
            assert (
                await verify.scalar(
                    select(func.count())
                    .select_from(MotionComicPanel)
                    .where(MotionComicPanel.project_id == UUID(motion_id))
                )
                == 1
            )
            assert (
                await verify.scalar(
                    select(func.count())
                    .select_from(MotionComicPanelDialogue)
                    .where(MotionComicPanelDialogue.project_id == UUID(motion_id))
                )
                == 1
            )
            assert (
                await verify.scalar(
                    select(func.count())
                    .select_from(MotionComicPanelLayer)
                    .where(MotionComicPanelLayer.project_id == UUID(motion_id))
                )
                == 2
            )
            assert (
                await verify.scalar(
                    select(func.count())
                    .select_from(MotionComicPanelMotion)
                    .where(MotionComicPanelMotion.project_id == UUID(motion_id))
                )
                == 1
            )
            assert (
                await verify.scalar(
                    select(func.count())
                    .select_from(MotionComicSequence)
                    .where(MotionComicSequence.project_id == UUID(motion_id))
                )
                == 1
            )
            assert (
                await verify.scalar(
                    select(func.count())
                    .select_from(MotionComicSequenceVersion)
                    .where(MotionComicSequenceVersion.project_id == UUID(motion_id))
                )
                == 1
            )
            assert (
                await verify.scalar(
                    select(func.count())
                    .select_from(MotionComicPanelVersion)
                    .where(MotionComicPanelVersion.project_id == UUID(motion_id))
                )
                == 1
            )

        anime_3d = await create_project(
            client,
            "第八批 3D 门禁",
            production_type="ANIME_3D",
            capability_status="SCHEMA_ONLY",
        )
        anime_3d_id = str(anime_3d["id"])
        blocker_episode, blocker_character = await create_episode_with_character(
            client, anime_3d_id
        )
        octx, _, _, _, _ = await tool_context(
            database,
            UUID(
                (
                    await client.post(
                        f"/api/v1/projects/{anime_3d_id}/agent-sessions",
                        json={
                            "profile_slug": "director",
                            "title": "3D 不可用门禁",
                            "context": [
                                {"target_type": "EPISODE", "target_id": blocker_episode["id"]}
                            ],
                        },
                    )
                ).json()["id"]
            ),
        )
        with pytest.raises(ToolExecutionError) as unavailable:
            await registry.invoke(
                "production.create_storyboard_bundle",
                1,
                {
                    "episode_id": blocker_episode["id"],
                    "scene_title": "禁用场景",
                    "scene_summary": "不得创建",
                    "characters": [
                        {
                            "character_asset_id": blocker_character["id"],
                            "character_asset_version_id": blocker_character["current_version_id"],
                        }
                    ],
                    "event_title": "禁用事件",
                    "event_summary": "不得创建",
                    "shots": [
                        {
                            "name": "禁用镜头",
                            "visual_action": "不得创建",
                            "action_source_note": "3D 未开放",
                        }
                    ],
                    "storyboard_title": "禁用分镜",
                    "panels": [{"composition": "不得创建"}],
                },
                octx,
            )
        assert unavailable.value.code == "CAPABILITY_UNAVAILABLE"
        await octx.session.close()
        async with database.session_factory() as verify:
            assert (
                await verify.scalar(
                    select(func.count())
                    .select_from(Scene)
                    .where(Scene.project_id == UUID(anime_3d_id))
                )
                == 0
            )

        cross_context = await client.post(
            f"/api/v1/projects/{anime_id}/agent-sessions",
            json={
                "profile_slug": "visual_director",
                "title": "跨项目上下文",
                "context": [{"target_type": "EPISODE", "target_id": motion_episode["id"]}],
            },
        )
        assert cross_context.status_code == 404

        await client.delete(f"/api/v1/projects/{anime_id}")
        await client.delete(f"/api/v1/projects/{motion_id}")
        await client.delete(f"/api/v1/projects/{anime_3d_id}")
