import asyncio
import os
import struct
import zlib
from collections.abc import AsyncIterator
from contextlib import asynccontextmanager
from pathlib import Path
from uuid import UUID, uuid4

import pytest
from httpx import ASGITransport, AsyncClient
from pydantic import ValidationError
from sqlalchemy import func, select

from app.application.production_worker import ProductionWorker
from app.core.config import Settings
from app.infrastructure.database import Database
from app.infrastructure.database_models import ProductionTask
from app.infrastructure.media_generation_models import (
    MediaCandidateAdoption,
    MediaGenerationJob,
    MediaProviderModel,
    TargetVideoBinding,
)
from app.infrastructure.production_governance_models import Prompt, PromptVersion
from app.main import create_app
from app.schemas.media_generation import ContextVideoGenerationJobCreate


def _png(width: int = 8, height: int = 8) -> bytes:
    rows = b"".join(b"\x00" + (b"\x4f\x8f\xff\xff" * width) for _ in range(height))

    def chunk(kind: bytes, data: bytes) -> bytes:
        return (
            struct.pack(">I", len(data))
            + kind
            + data
            + struct.pack(">I", zlib.crc32(kind + data) & 0xFFFFFFFF)
        )

    return (
        b"\x89PNG\r\n\x1a\n"
        + chunk(b"IHDR", struct.pack(">IIBBBBB", width, height, 8, 6, 0, 0, 0))
        + chunk(b"IDAT", zlib.compress(rows, 9))
        + chunk(b"IEND", b"")
    )


def _settings(tmp_path: Path, **overrides: object) -> Settings:
    values: dict[str, object] = {
        "environment": "test",
        "media_root": str(tmp_path / "media"),
        "enable_dev_simulated_video": True,
        "production_worker_poll_seconds": 0.1,
        "production_worker_lease_seconds": 30,
        "production_worker_heartbeat_seconds": 1,
        "production_worker_backoff_seconds": 0,
    }
    values.update(overrides)
    return Settings(**values)


class NoopCache:
    async def check(self) -> float:
        return 1.0

    async def aclose(self) -> None:
        return None


@asynccontextmanager
async def context_video_client(settings: Settings) -> AsyncIterator[tuple[AsyncClient, Database]]:
    database = Database(settings)
    app = create_app(
        settings=settings,
        database=database,
        cache=NoopCache(),  # type: ignore[arg-type]
    )
    async with app.router.lifespan_context(app):
        transport = ASGITransport(app=app)
        async with AsyncClient(
            transport=transport,
            base_url="http://context-video-generation",
            timeout=30,
        ) as client:
            yield client, database


def test_context_video_schema_forbids_client_provider_and_billing_fields() -> None:
    base = {
        "target_type": "SHOT",
        "target_id": str(uuid4()),
        "target_version_id": str(uuid4()),
        "purpose": "SHOT_VIDEO_CLIP",
        "generation_mode": "TEXT_TO_VIDEO",
        "goal": "雨夜走廊推进镜头",
        "width": 960,
        "height": 540,
        "duration_seconds": 5,
        "fps": 30,
        "audio_enabled": True,
        "video_count": 1,
        "output_format": "mp4",
    }
    for forbidden_key, forbidden_val in [
        ("provider_key", "kling"),
        ("base_url", "https://evil.example"),
        ("api_key", "secret"),
        ("endpoint_url", "https://evil.example/v1"),
        ("provider_cost_minor", 100),
    ]:
        with pytest.raises(ValidationError):
            ContextVideoGenerationJobCreate.model_validate({**base, forbidden_key: forbidden_val})


def test_context_video_schema_rejects_unsupported_target_type() -> None:
    with pytest.raises(ValidationError):
        ContextVideoGenerationJobCreate.model_validate(
            {
                "target_type": "ASSET",
                "target_id": str(uuid4()),
                "target_version_id": str(uuid4()),
                "purpose": "SHOT_VIDEO_CLIP",
                "goal": "不支持资产直接生视频",
            }
        )


async def _create_video_project_context(client: AsyncClient, name: str) -> dict[str, str]:
    project = await client.post(
        "/api/v1/projects",
        json={
            "name": name,
            "content_mode": "drama",
            "production_type": "LIVE_ACTION",
            "planned_episode_count": 1,
        },
    )
    assert project.status_code == 201, project.text
    project_id = project.json()["id"]

    profile = await client.patch(
        f"/api/v1/projects/{project_id}/production-profile",
        json={
            "base_revision": 1,
            "production_type": "LIVE_ACTION",
            "generation_route": "STORYBOARD",
            "capability_status": "READY",
        },
    )
    assert profile.status_code == 200, profile.text

    script = await client.post(
        f"/api/v1/projects/{project_id}/scripts",
        json={"title": "4C 视频剧本", "description": "", "content": "正文", "status": "draft"},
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
    episode_id = episode.json()["id"]

    scene = await client.post(
        f"/api/v1/projects/{project_id}/scenes",
        json={"episode_id": episode_id, "name": "雨夜档案室", "scene_order": 0},
    )
    assert scene.status_code == 201, scene.text
    scene_id = scene.json()["id"]
    scene_ver = await client.post(
        f"/api/v1/projects/{project_id}/scenes/{scene_id}/versions",
        params={"project_id": project_id},
        json={
            "scene_order": 0,
            "title": "雨夜档案室",
            "dramatic_purpose": "发现证据",
            "summary": "雨夜档案室",
            "time_text": "夜",
            "location_text": "档案室",
            "interior_exterior": "INTERIOR",
            "conflict": "追踪",
            "turning_point": "证据现身",
            "entrance_state": "警觉",
            "exit_state": "震惊",
            "scene_assets": [],
            "characters": [],
            "props": [],
            "script_scenes": [],
            "make_current": True,
            "base_revision": 1,
            "expected_current_version_id": None,
        },
    )
    assert scene_ver.status_code == 201, scene_ver.text

    shot = await client.post(
        f"/api/v1/projects/{project_id}/shots",
        json={"episode_id": episode_id, "scene_id": scene_id, "name": "证据特写", "shot_order": 0},
    )
    assert shot.status_code == 201, shot.text
    shot_id = shot.json()["id"]
    shot_v1 = await client.post(
        f"/api/v1/projects/{project_id}/shots/{shot_id}/versions",
        json={
            "make_current": True,
            "base_revision": 1,
            "expected_current_version_id": None,
            "visual_action": "苏晚翻开旧档案，发现红色印章",
            "action_source_note": "第一集正文",
        },
    )
    assert shot_v1.status_code == 201, shot_v1.text

    storyboard = await client.post(
        f"/api/v1/projects/{project_id}/storyboards",
        json={"episode_id": episode_id, "name": "证据段分镜"},
    )
    assert storyboard.status_code == 201, storyboard.text
    storyboard_id = storyboard.json()["id"]
    storyboard_v1 = await client.post(
        f"/api/v1/projects/{project_id}/storyboards/{storyboard_id}/versions",
        json={
            "make_current": True,
            "base_revision": 1,
            "expected_current_version_id": None,
            "title": "证据段分镜",
            "range_start_ms": 0,
            "range_end_ms": 1000,
            "panels": [{"panel_order": 0, "shot_version_id": shot_v1.json()["id"]}],
        },
    )
    assert storyboard_v1.status_code == 201, storyboard_v1.text

    frame_1 = await client.post(
        f"/api/v1/projects/{project_id}/media",
        files={"file": ("first-frame.png", _png(), "image/png")},
        data={"display_name": "首帧图片"},
    )
    assert frame_1.status_code == 201, frame_1.text
    frame_2 = await client.post(
        f"/api/v1/projects/{project_id}/media",
        files={"file": ("last-frame.png", _png(), "image/png")},
        data={"display_name": "尾帧图片"},
    )
    assert frame_2.status_code == 201, frame_2.text

    return {
        "project_id": project_id,
        "shot_id": shot_id,
        "shot_v1_id": shot_v1.json()["id"],
        "storyboard_id": storyboard_id,
        "storyboard_v1_id": storyboard_v1.json()["id"],
        "frame_1_id": frame_1.json()["id"],
        "frame_2_id": frame_2.json()["id"],
    }


@pytest.mark.integration
@pytest.mark.skipif(not os.getenv("TEST_DATABASE_URL"), reason="TEST_DATABASE_URL missing")
async def test_context_video_generation_guards_simulation_cancel_retry_and_adoption(
    tmp_path: Path,
) -> None:
    settings = _settings(
        tmp_path,
        simulated_video_task_timeout_seconds=2,
        production_worker_heartbeat_seconds=1,
    )
    async with context_video_client(settings) as (client, database):
        proj_a = await _create_video_project_context(client, "4C 视频项目 A")
        proj_b = await _create_video_project_context(client, "4C 视频项目 B")
        project_id = proj_a["project_id"]

        # 1. Capability catalog: simulated_video enabled in test, real models disabled/unverified
        cap_resp = await client.get(
            f"/api/v1/projects/{project_id}/media/context-video-generation/capability"
        )
        assert cap_resp.status_code == 200, cap_resp.text
        cap = cap_resp.json()
        assert cap["simulation_enabled"] is True
        assert cap["external_video_provider_calls_allowed"] is False
        assert cap["estimated_time_note"] == "由 Provider 决定"
        sim_model = next(m for m in cap["models"] if m["simulation_only"])
        real_disabled = next(m for m in cap["models"] if not m["simulation_only"])
        assert sim_model["available"] is True
        assert real_disabled["available"] is False

        valid_payload = {
            "target_type": "SHOT",
            "target_id": proj_a["shot_id"],
            "target_version_id": proj_a["shot_v1_id"],
            "purpose": "SHOT_VIDEO_CLIP",
            "generation_mode": "FIRST_LAST_FRAME",
            "goal": "从首帧档案特写缓慢推近到尾帧红色印章",
            "first_frame_media_id": proj_a["frame_1_id"],
            "last_frame_media_id": proj_a["frame_2_id"],
            "width": 960,
            "height": 540,
            "duration_seconds": 5,
            "fps": 30,
            "audio_enabled": True,
            "video_count": 1,
            "output_format": "mp4",
            "model_id": sim_model["id"],
        }

        # 2. Insufficient permission -> 403
        unauth = await client.post(
            f"/api/v1/projects/{project_id}/media/context-video-generation/jobs",
            headers={"Idempotency-Key": "c4-unauth", "X-Actor-Ref": "uninvited-viewer"},
            json=valid_payload,
        )
        assert unauth.status_code == 403
        assert unauth.json()["error"]["code"] == "PROJECT_ACCESS_DENIED"

        # 3. Cross-project target / version / frame media rejected
        cross_cases = [
            (
                "target",
                {
                    **valid_payload,
                    "target_id": proj_b["shot_id"],
                    "target_version_id": proj_b["shot_v1_id"],
                },
            ),
            ("version", {**valid_payload, "target_version_id": proj_b["shot_v1_id"]}),
            ("frame", {**valid_payload, "first_frame_media_id": proj_b["frame_1_id"]}),
        ]
        for label, bad_payload in cross_cases:
            resp = await client.post(
                f"/api/v1/projects/{project_id}/media/context-video-generation/jobs",
                headers={"Idempotency-Key": f"c4-cross-{label}"},
                json=bad_payload,
            )
            assert resp.status_code == 404, f"{label}: {resp.text}"

        # 4. Disabled / unverified real video model fail-closed -> 409 MEDIA_MODEL_NOT_AVAILABLE
        real_resp = await client.post(
            f"/api/v1/projects/{project_id}/media/context-video-generation/jobs",
            headers={"Idempotency-Key": "c4-real-disabled"},
            json={**valid_payload, "model_id": real_disabled["id"]},
        )
        assert real_resp.status_code == 409
        assert real_resp.json()["error"]["code"] == "MEDIA_MODEL_NOT_AVAILABLE"

        # Image model rejected -> 409 MEDIA_MODEL_NOT_VIDEO
        async with database.session_factory() as db_session:
            img_model = await db_session.scalar(
                select(MediaProviderModel).where(MediaProviderModel.media_type == "IMAGE").limit(1)
            )
            img_model_id = str(img_model.id) if img_model is not None else None
        if img_model_id is not None:
            img_resp = await client.post(
                f"/api/v1/projects/{project_id}/media/context-video-generation/jobs",
                headers={"Idempotency-Key": "c4-img-model"},
                json={**valid_payload, "model_id": img_model_id},
            )
            assert img_resp.status_code == 409
            assert img_resp.json()["error"]["code"] == "MEDIA_MODEL_NOT_VIDEO"

        # 5. Non-current target version rejected -> 409 TARGET_VERSION_NOT_CURRENT
        shot_v2 = await client.post(
            f"/api/v1/projects/{project_id}/shots/{proj_a['shot_id']}/versions",
            json={
                "make_current": True,
                "base_revision": 2,
                "expected_current_version_id": proj_a["shot_v1_id"],
                "visual_action": "新版镜头动作",
                "action_source_note": "第一集正文",
            },
        )
        assert shot_v2.status_code == 201, shot_v2.text
        shot_v2_id = shot_v2.json()["id"]

        stale_ver = await client.post(
            f"/api/v1/projects/{project_id}/media/context-video-generation/jobs",
            headers={"Idempotency-Key": "c4-stale-ver"},
            json=valid_payload,
        )
        assert stale_ver.status_code == 409
        assert stale_ver.json()["error"]["code"] == "TARGET_VERSION_NOT_CURRENT"

        valid_payload = {**valid_payload, "target_version_id": shot_v2_id}

        # 6. Create + Idempotent repeat (zero duplicates) + reused key conflict
        created_1 = await client.post(
            f"/api/v1/projects/{project_id}/media/context-video-generation/jobs",
            headers={"Idempotency-Key": "c4-ok-001"},
            json=valid_payload,
        )
        assert created_1.status_code == 201, created_1.text
        job_1 = created_1.json()
        assert job_1["status"] == "QUEUED"
        assert job_1["simulation_only"] is True
        assert job_1["cost_status"] == "SIMULATED_NO_CHARGE"
        assert job_1["provider_request_id"] is None

        created_2 = await client.post(
            f"/api/v1/projects/{project_id}/media/context-video-generation/jobs",
            headers={"Idempotency-Key": "c4-ok-001"},
            json=valid_payload,
        )
        assert created_2.status_code == 201 and created_2.json()["id"] == job_1["id"]

        reused = await client.post(
            f"/api/v1/projects/{project_id}/media/context-video-generation/jobs",
            headers={"Idempotency-Key": "c4-ok-001"},
            json={**valid_payload, "goal": "修改后的不同视频描述"},
        )
        assert reused.status_code == 409
        assert reused.json()["error"]["code"] == "IDEMPOTENCY_KEY_REUSED"

        # 7. Cancel is terminal (retry on CANCELLED returns 409 MEDIA_VIDEO_RETRY_INVALID);
        #    retry is allowed only on FAILED / TIMED_OUT jobs.
        cancel_job = await client.post(
            f"/api/v1/projects/{project_id}/media/context-video-generation/jobs",
            headers={"Idempotency-Key": "c4-cancel-001"},
            json=valid_payload,
        )
        assert cancel_job.status_code == 201, cancel_job.text
        cancel_job_id = cancel_job.json()["id"]
        cancelled = await client.post(
            f"/api/v1/media/video-jobs/{cancel_job_id}/cancel",
            params={"project_id": project_id},
        )
        assert cancelled.status_code == 200 and cancelled.json()["status"] == "CANCELLED"

        retry_cancelled = await client.post(
            f"/api/v1/media/video-jobs/{cancel_job_id}/retry",
            params={"project_id": project_id},
            json={"reason": "已取消任务不允许重试"},
        )
        assert retry_cancelled.status_code == 409
        assert retry_cancelled.json()["error"]["code"] == "MEDIA_VIDEO_RETRY_INVALID"

        # 7b. Run job_1 through real timeout execution -> TIMED_OUT / FAILED, then retry -> QUEUED
        timeout_settings = _settings(
            tmp_path,
            simulated_video_delay_ms=3500,
            simulated_video_task_timeout_seconds=2,
            production_worker_heartbeat_seconds=1,
        )
        timeout_worker = ProductionWorker(database=database, settings=timeout_settings)
        assert (await timeout_worker.run_once(project_id=UUID(project_id))) is True

        timed_out_detail = await client.get(
            f"/api/v1/projects/{project_id}/media/context-video-generation/jobs/{job_1['id']}"
        )
        assert timed_out_detail.status_code == 200
        assert timed_out_detail.json()["status"] == "TIMED_OUT"
        assert timed_out_detail.json()["error_code"] == "TASK_TIMEOUT"

        retried = await client.post(
            f"/api/v1/media/video-jobs/{job_1['id']}/retry",
            params={"project_id": project_id},
            json={"reason": "超时失败任务人工重试"},
        )
        assert retried.status_code == 200 and retried.json()["status"] == "QUEUED"

        # 8. Wait past retry_task's 1s available_at backoff, then execute -> SIMULATED_SUCCEEDED
        await asyncio.sleep(1.1)
        worker = ProductionWorker(database=database, settings=settings)
        assert (await worker.run_once(project_id=UUID(project_id))) is True

        detail = await client.get(
            f"/api/v1/projects/{project_id}/media/context-video-generation/jobs/{job_1['id']}"
        )
        assert detail.status_code == 200, detail.text
        detail_json = detail.json()
        assert detail_json["status"] == "SIMULATED_SUCCEEDED"
        assert detail_json["simulation_only"] is True
        assert detail_json["provider_request_id"] is None
        assert len(detail_json["outputs"]) == 1
        output_id = detail_json["outputs"][0]["id"]

        # 9. Simulated video cannot be adopted as formal production video -> 409
        adopt_url = (
            f"/api/v1/projects/{project_id}/media/context-video-generation/"
            f"jobs/{job_1['id']}/outputs/{output_id}/adopt"
        )
        sim_adopt = await client.post(
            adopt_url,
            headers={"Idempotency-Key": "c4-sim-adopt"},
            json={
                "adoption_role": "SHOT_VIDEO_CLIP",
                "expected_target_version_id": shot_v2_id,
            },
        )
        assert sim_adopt.status_code == 409
        assert sim_adopt.json()["error"]["code"] == "SIMULATED_VIDEO_ADOPTION_FORBIDDEN"

        # 10. Verify real SUCCEEDED adoption: conflict, locked version, idempotency,
        #     and downstream TargetVideoBinding write.
        async with database.session_factory() as db_session:
            job_row = await db_session.get(MediaGenerationJob, UUID(job_1["id"]))
            assert job_row is not None
            job_row.provider_key = "ark"
            job_row.status = "SUCCEEDED"
            await db_session.commit()

        review_response = await client.post(
            f"/api/v1/projects/{project_id}/reviews",
            json={
                "target_type": "SHOT_VERSION",
                "target_id": proj_a["shot_id"],
                "target_version_id": shot_v2_id,
                "review_type": "SHOT_VERSION_REVIEW",
                "decision": "APPROVED",
                "reviewer_ref": "reviewer",
                "reviewer_role": "director",
                "note": "测试审核锁定镜头",
            },
        )
        assert review_response.status_code == 201, review_response.text
        lock_response = await client.post(
            f"/api/v1/reviews/{review_response.json()['id']}/lock",
            params={"project_id": project_id},
            json={"locked_by": "reviewer", "reason": "测试审核锁定镜头"},
        )
        assert lock_response.status_code == 201, lock_response.text
        lock_id = lock_response.json()["id"]

        conflict = await client.post(
            adopt_url,
            headers={"Idempotency-Key": "c4-adopt-conflict"},
            json={
                "adoption_role": "SHOT_VIDEO_CLIP",
                "expected_target_version_id": proj_a["shot_v1_id"],
            },
        )
        assert conflict.status_code == 409
        assert conflict.json()["error"]["code"] == "TARGET_VERSION_CONFLICT"

        locked = await client.post(
            adopt_url,
            headers={"Idempotency-Key": "c4-adopt-locked"},
            json={
                "adoption_role": "SHOT_VIDEO_CLIP",
                "expected_target_version_id": shot_v2_id,
            },
        )
        assert locked.status_code == 409 and locked.json()["error"]["code"] == "CONTENT_LOCKED"

        unlock_response = await client.post(
            f"/api/v1/version-locks/{lock_id}/release",
            params={"project_id": project_id},
            json={"locked_by": "reviewer", "reason": "测试解除镜头审核锁"},
        )
        assert unlock_response.status_code == 200, unlock_response.text

        adopt_1 = await client.post(
            adopt_url,
            headers={"Idempotency-Key": "c4-adopt-ok"},
            json={
                "adoption_role": "SHOT_VIDEO_CLIP",
                "expected_target_version_id": shot_v2_id,
                "note": "采用为正式镜头视频片段",
            },
        )
        assert adopt_1.status_code == 201, adopt_1.text
        assert adopt_1.json()["target_video_binding_id"] is not None

        adopt_2 = await client.post(
            adopt_url,
            headers={"Idempotency-Key": "c4-adopt-ok"},
            json={
                "adoption_role": "SHOT_VIDEO_CLIP",
                "expected_target_version_id": shot_v2_id,
                "note": "采用为正式镜头视频片段",
            },
        )
        assert adopt_2.status_code == 201 and adopt_2.json()["id"] == adopt_1.json()["id"]

        listed = await client.get(
            f"/api/v1/projects/{project_id}/media/context-video-generation/adoptions",
            params={"target_type": "SHOT", "target_id": proj_a["shot_id"], "status": "ADOPTED"},
        )
        assert listed.status_code == 200 and listed.json()["total"] == 1

        bindings = await client.get(
            f"/api/v1/projects/{project_id}/media/context-video-generation/bindings",
            params={"target_type": "SHOT", "target_id": proj_a["shot_id"]},
        )
        assert bindings.status_code == 200 and bindings.json()["total"] == 1
        assert bindings.json()["items"][0]["id"] == adopt_1.json()["target_video_binding_id"]
        assert bindings.json()["items"][0]["is_active"] is True


@pytest.mark.integration
@pytest.mark.skipif(not os.getenv("TEST_DATABASE_URL"), reason="TEST_DATABASE_URL missing")
async def test_context_video_disabled_or_production_fail_closed_and_rollback(
    tmp_path: Path,
) -> None:
    disabled_settings = _settings(tmp_path, enable_dev_simulated_video=False)
    async with context_video_client(disabled_settings) as (client, database):
        proj = await _create_video_project_context(client, "4C 模拟关闭项目")
        resp = await client.post(
            f"/api/v1/projects/{proj['project_id']}/media/context-video-generation/jobs",
            headers={"Idempotency-Key": "c4-disabled-sim"},
            json={
                "target_type": "STORYBOARD",
                "target_id": proj["storyboard_id"],
                "target_version_id": proj["storyboard_v1_id"],
                "purpose": "STORYBOARD_VIDEO_PREVIEW",
                "generation_mode": "TEXT_TO_VIDEO",
                "goal": "模拟关闭时必须拒绝",
                "width": 960,
                "height": 540,
                "duration_seconds": 5,
                "fps": 30,
                "audio_enabled": True,
                "video_count": 1,
                "output_format": "mp4",
            },
        )
        assert resp.status_code == 503
        assert resp.json()["error"]["code"] == "MEDIA_SIMULATED_VIDEO_DISABLED"

        async with database.session_factory() as db_session:
            pid = UUID(proj["project_id"])
            for model_cls in (
                Prompt,
                PromptVersion,
                ProductionTask,
                MediaGenerationJob,
                MediaCandidateAdoption,
                TargetVideoBinding,
            ):
                cnt = await db_session.scalar(
                    select(func.count()).select_from(model_cls).where(model_cls.project_id == pid)
                )
                assert cnt == 0
