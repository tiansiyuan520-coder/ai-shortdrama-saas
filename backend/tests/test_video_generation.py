import asyncio
import hashlib
import inspect
import struct
import zlib
from collections.abc import AsyncIterator
from contextlib import asynccontextmanager
from pathlib import Path
from uuid import UUID

import httpx
import pytest
from httpx import ASGITransport, AsyncClient
from sqlalchemy import select

from app.application import video_generation, video_models
from app.application.production_worker import ProductionWorker
from app.core.config import Settings
from app.infrastructure.database import Database
from app.infrastructure.database_models import Project
from app.infrastructure.media_generation_models import (
    MediaGenerationJob,
    MediaProviderModel,
)
from app.infrastructure.simulated_video import load_simulated_video_fixture
from app.main import create_app


def _png(width: int, height: int) -> bytes:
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


def _video_settings(tmp_path: Path, **overrides: object) -> Settings:
    values = {
        "environment": "test",
        "media_root": str(tmp_path / "media"),
        "enable_dev_simulated_video": True,
        "simulated_video_delay_ms": 0,
        "simulated_video_task_timeout_seconds": 30,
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
async def video_client(settings: Settings) -> AsyncIterator[AsyncClient]:
    database = Database(settings)
    app = create_app(settings=settings, database=database, cache=NoopCache())  # type: ignore[arg-type]
    async with app.router.lifespan_context(app):
        transport = ASGITransport(app=app)
        async with AsyncClient(
            transport=transport,
            base_url="http://video-generation",
            timeout=30,
        ) as client:
            yield client


async def _create_video_target(
    client: AsyncClient,
) -> tuple[str, str, str, str]:
    project = await client.post(
        "/api/v1/projects",
        json={
            "name": "第六阶段 C 模拟视频测试",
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
        json={"title": "视频剧本", "description": "", "content": "正文", "status": "draft"},
    )
    assert script.status_code == 201, script.text
    episode = await client.post(
        f"/api/v1/projects/{project_id}/episodes",
        json={
            "script_id": script.json()["id"],
            "title": "视频分集",
            "summary": "",
            "content": "正文",
            "duration_seconds": 90,
            "status": "draft",
        },
    )
    assert episode.status_code == 201, episode.text
    scene = await client.post(
        f"/api/v1/projects/{project_id}/scenes",
        json={"episode_id": episode.json()["id"], "name": "雨夜街道", "scene_order": 0},
    )
    assert scene.status_code == 201, scene.text
    scene_id = scene.json()["id"]
    version = await client.post(
        f"/api/v1/projects/{project_id}/scenes/{scene_id}/versions",
        params={"project_id": project_id},
        json={
            "scene_order": 0,
            "title": "雨夜街道",
            "dramatic_purpose": "追逐",
            "summary": "雨夜追逐",
            "time_text": "夜",
            "location_text": "街道",
            "interior_exterior": "EXTERIOR",
            "conflict": "追捕",
            "turning_point": "目标出现",
            "entrance_state": "紧张",
            "exit_state": "追击",
            "scene_assets": [],
            "characters": [],
            "props": [],
            "script_scenes": [],
            "make_current": True,
            "base_revision": 1,
            "expected_current_version_id": None,
        },
    )
    assert version.status_code == 201, version.text
    prompt = await client.post(
        f"/api/v1/projects/{project_id}/prompts",
        json={
            "name": "雨夜追逐视频",
            "purpose": "SCENE_VIDEO",
            "target_type": "SCENE",
            "target_id": scene_id,
        },
    )
    assert prompt.status_code == 201, prompt.text
    prompt_version = await client.post(
        f"/api/v1/prompts/{prompt.json()['id']}/versions",
        params={"project_id": project_id},
        json={
            "instruction": "电影感雨夜追逐，镜头稳定，人物动作连续",
            "negative_prompt": "水印，低清晰度",
            "adapter_key": "live-action-image-v1",
            "adapter_version": 1,
            "generation_purpose": "VIDEO",
            "schema_version": 1,
            "references": [],
            "constraints": [],
            "make_current": True,
            "base_revision": 1,
            "expected_current_version_id": None,
        },
    )
    assert prompt_version.status_code == 201, prompt_version.text
    return project_id, scene_id, version.json()["id"], prompt_version.json()["id"]


async def _upload_frame(client: AsyncClient, project_id: str, name: str) -> str:
    response = await client.post(
        f"/api/v1/projects/{project_id}/media",
        files={"file": (f"{name}.png", _png(32, 18), "image/png")},
        data={"display_name": name, "description": "视频首尾帧测试图片"},
    )
    assert response.status_code == 201, response.text
    return response.json()["id"]


def _simulated_model(model_list: dict[str, object]) -> dict[str, object]:
    return next(
        item
        for item in model_list["items"]  # type: ignore[index]
        if item["provider_key"] == "simulated_video"
    )


@pytest.mark.anyio
async def test_simulated_video_text_job_persists_fixture_and_restarts_without_duplicate(
    tmp_path: Path,
) -> None:
    assert "httpx" not in inspect.getsource(video_generation)
    settings = _video_settings(tmp_path)
    fixture = load_simulated_video_fixture()
    network_calls = 0
    original_transport = httpx.AsyncHTTPTransport.handle_async_request

    async def no_network(self: httpx.AsyncHTTPTransport, request: httpx.Request) -> httpx.Response:
        nonlocal network_calls
        network_calls += 1
        raise AssertionError("模拟视频测试禁止外部网络请求")

    httpx.AsyncHTTPTransport.handle_async_request = no_network
    try:
        async with video_client(settings) as client:
            project_id, scene_id, scene_version_id, prompt_version_id = await _create_video_target(
                client
            )
            models = await client.get(f"/api/v1/projects/{project_id}/media/video-models")
            assert models.status_code == 200, models.text
            model_list = models.json()
            assert model_list["total"] == 7
            model = next(
                item for item in model_list["items"] if item["provider_key"] == "simulated_video"
            )
            assert model["provider_key"] == "simulated_video"
            assert model["verification_status"] == "SIMULATED_ONLY"
            assert model["enabled"] is True
            assert model["project_enabled"] is True
            assert model["provider_configured"] is True
            assert model["simulation_only"] is True
            assert model["endpoint_url"] == "local://simulated-video/no-network"
            real_models = [
                item for item in model_list["items"] if item["provider_key"] != "simulated_video"
            ]
            assert len(real_models) == 6
            assert all(item["available"] is False for item in real_models)
            assert all(item["verification_status"] == "UNVERIFIED" for item in real_models)
            assert all(item["unavailable_reason"] for item in real_models)

            capabilities = await client.get(
                f"/api/v1/projects/{project_id}/media/video-capabilities"
            )
            assert capabilities.status_code == 200, capabilities.text
            capability_body = capabilities.json()
            assert capability_body["external_video_provider_calls_allowed"] is False
            assert all(not item["enabled"] for item in capability_body["real_video_providers"])

            payload = {
                "prompt_version_id": prompt_version_id,
                "target_type": "SCENE",
                "target_id": scene_id,
                "target_version_id": scene_version_id,
                "model_id": model["id"],
                "generation_mode": "TEXT_TO_VIDEO",
                "width": 960,
                "height": 540,
                "duration_seconds": 5,
                "fps": 30,
                "audio_enabled": True,
                "video_count": 1,
                "output_format": "mp4",
            }
            created = await client.post(
                f"/api/v1/projects/{project_id}/media/video-jobs",
                headers={"Idempotency-Key": "simulated-video-text-001"},
                json=payload,
            )
            assert created.status_code == 201, created.text
            job = created.json()
            assert job["status"] == "QUEUED"
            assert job["media_type"] == "VIDEO"
            assert job["provider_request_id"] is None
            assert job["capability_snapshot"]["simulation_only"] is True
            duplicate = await client.post(
                f"/api/v1/projects/{project_id}/media/video-jobs",
                headers={"Idempotency-Key": "simulated-video-text-001"},
                json=payload,
            )
            assert duplicate.status_code == 201
            assert duplicate.json()["id"] == job["id"]

            database: Database = client._transport.app.state.database  # type: ignore[attr-defined]
            worker = ProductionWorker(settings=settings, database=database)
            assert await worker.run_once(project_id=UUID(project_id))
            final_job = await client.get(
                f"/api/v1/media/video-jobs/{job['id']}",
                params={"project_id": project_id},
            )
            assert final_job.status_code == 200, final_job.text
            assert final_job.json()["status"] == "SIMULATED_SUCCEEDED", final_job.text
            assert final_job.json()["provider_request_id"] is None

            outputs = await client.get(
                f"/api/v1/media/video-jobs/{job['id']}/outputs",
                params={"project_id": project_id},
            )
            assert outputs.status_code == 200, outputs.text
            output = outputs.json()[0]
            assert output["media_type"] == "VIDEO"
            assert output["mime_type"] == "video/mp4"
            assert output["output_format"] == "mp4"
            assert output["width"] == 960
            assert output["height"] == 540
            assert output["duration_ms"] == 5055
            assert output["fps"] == 30
            assert output["audio_enabled"] is True
            assert output["size_bytes"] == len(fixture.data)
            assert output["sha256"] == hashlib.sha256(fixture.data).hexdigest()
            assert output["provider_url"].startswith("local://simulated-video/")

            content = await client.get(f"/api/v1/media/{output['media_id']}/content")
            assert content.status_code == 200
            assert content.headers["content-type"].startswith("video/mp4")
            assert content.content == fixture.data

            usage = await client.get(
                f"/api/v1/media/video-jobs/{job['id']}/usage",
                params={"project_id": project_id},
            )
            assert usage.status_code == 200, usage.text
            usage_row = usage.json()[0]
            assert usage_row["media_type"] == "VIDEO"
            assert usage_row["generated_videos"] == 1
            assert usage_row["generated_images"] == 0
            assert usage_row["cost_status"] == "SIMULATED_NO_CHARGE"
            assert usage_row["provider_cost_minor"] is None

            events = await client.get(
                f"/api/v1/media/video-jobs/{job['id']}/events",
                params={"project_id": project_id},
            )
            assert events.status_code == 200
            succeeded = events.json()[-1]
            assert succeeded["event_type"] == "simulated_succeeded"
            assert succeeded["payload"]["simulated"] is True
            assert succeeded["payload"]["real_provider_called"] is False

            restarted = ProductionWorker(settings=settings, database=database)
            assert await restarted.run_once(project_id=UUID(project_id)) is False
            attempts = await client.get(
                f"/api/v1/media/video-jobs/{job['id']}/attempts",
                params={"project_id": project_id},
            )
            assert attempts.status_code == 200
            assert len(attempts.json()) == 1
            refreshed = await client.get(f"/api/v1/projects/{project_id}/media/video-jobs")
            assert refreshed.json()["total"] == 1
            image_jobs = await client.get(f"/api/v1/projects/{project_id}/media/image-jobs")
            assert image_jobs.json()["total"] == 0
            assert network_calls == 0
            await client.delete(f"/api/v1/projects/{project_id}")
    finally:
        httpx.AsyncHTTPTransport.handle_async_request = original_transport


@pytest.mark.anyio
async def test_simulated_video_image_and_first_last_frame_capabilities(
    tmp_path: Path,
) -> None:
    settings = _video_settings(tmp_path)
    async with video_client(settings) as client:
        project_id, scene_id, scene_version_id, prompt_version_id = await _create_video_target(
            client
        )
        first = await _upload_frame(client, project_id, "首帧")
        last = await _upload_frame(client, project_id, "尾帧")
        models = (await client.get(f"/api/v1/projects/{project_id}/media/video-models")).json()
        model_id = _simulated_model(models)["id"]
        base = {
            "prompt_version_id": prompt_version_id,
            "target_type": "SCENE",
            "target_id": scene_id,
            "target_version_id": scene_version_id,
            "model_id": model_id,
            "width": 960,
            "height": 540,
            "duration_seconds": 5,
            "fps": 30,
            "audio_enabled": True,
            "video_count": 1,
            "output_format": "mp4",
        }
        image_to_video = await client.post(
            f"/api/v1/projects/{project_id}/media/video-jobs",
            headers={"Idempotency-Key": "simulated-video-image-001"},
            json={**base, "generation_mode": "IMAGE_TO_VIDEO", "first_frame_media_id": first},
        )
        assert image_to_video.status_code == 201, image_to_video.text
        assert image_to_video.json()["generation_mode"] == "IMAGE_TO_VIDEO"
        invalid_image = await client.post(
            f"/api/v1/projects/{project_id}/media/video-jobs",
            headers={"Idempotency-Key": "simulated-video-image-missing"},
            json={**base, "generation_mode": "IMAGE_TO_VIDEO"},
        )
        assert invalid_image.status_code == 422, invalid_image.text
        first_last = await client.post(
            f"/api/v1/projects/{project_id}/media/video-jobs",
            headers={"Idempotency-Key": "simulated-video-first-last-001"},
            json={
                **base,
                "generation_mode": "FIRST_LAST_FRAME",
                "first_frame_media_id": first,
                "last_frame_media_id": last,
            },
        )
        assert first_last.status_code == 201, first_last.text
        assert first_last.json()["first_frame_media_id"] == first
        assert first_last.json()["last_frame_media_id"] == last
        database: Database = client._transport.app.state.database  # type: ignore[attr-defined]
        worker = ProductionWorker(settings=settings, database=database)
        assert await worker.run_once(project_id=UUID(project_id))
        assert await worker.run_once(project_id=UUID(project_id))
        first_status = await client.get(
            f"/api/v1/media/video-jobs/{image_to_video.json()['id']}",
            params={"project_id": project_id},
        )
        second_status = await client.get(
            f"/api/v1/media/video-jobs/{first_last.json()['id']}",
            params={"project_id": project_id},
        )
        assert first_status.json()["status"] == "SIMULATED_SUCCEEDED", first_status.text
        assert second_status.json()["status"] == "SIMULATED_SUCCEEDED", second_status.text
        outputs = await client.get(
            f"/api/v1/media/video-jobs/{first_last.json()['id']}/outputs",
            params={"project_id": project_id},
        )
        assert outputs.json()[0]["media_type"] == "VIDEO"
        await client.delete(f"/api/v1/projects/{project_id}")


@pytest.mark.anyio
async def test_simulated_video_fail_closed_and_forged_inputs(
    tmp_path: Path,
) -> None:
    async with video_client(_video_settings(tmp_path, enable_dev_simulated_video=False)) as client:
        project_id, scene_id, scene_version_id, prompt_version_id = await _create_video_target(
            client
        )
        models = await client.get(f"/api/v1/projects/{project_id}/media/video-models")
        assert models.status_code == 200
        catalog = models.json()
        assert catalog["total"] == 6
        assert catalog["default_model_id"] is None
        assert all(item["available"] is False for item in catalog["items"])
        assert all(item["provider_key"] != "simulated_video" for item in catalog["items"])
        payload = {
            "prompt_version_id": prompt_version_id,
            "target_type": "SCENE",
            "target_id": scene_id,
            "target_version_id": scene_version_id,
            "generation_mode": "TEXT_TO_VIDEO",
            "width": 960,
            "height": 540,
            "duration_seconds": 5,
            "fps": 30,
            "audio_enabled": True,
            "video_count": 1,
            "output_format": "mp4",
        }
        disabled = await client.post(
            f"/api/v1/projects/{project_id}/media/video-jobs",
            headers={"Idempotency-Key": "video-disabled"},
            json=payload,
        )
        assert disabled.status_code == 503, disabled.text
        assert disabled.json()["error"]["code"] == "MEDIA_SIMULATED_VIDEO_DISABLED"
        await client.delete(f"/api/v1/projects/{project_id}")

    async with video_client(_video_settings(tmp_path)) as client:
        project_id, scene_id, scene_version_id, prompt_version_id = await _create_video_target(
            client
        )
        models = (await client.get(f"/api/v1/projects/{project_id}/media/video-models")).json()
        simulation_id = _simulated_model(models)["id"]
        database: Database = client._transport.app.state.database  # type: ignore[attr-defined]
        async with database.session_factory() as session:
            real_model = await session.scalar(
                select(MediaProviderModel).where(
                    MediaProviderModel.media_type == "VIDEO",
                    MediaProviderModel.provider_key == "ark",
                    MediaProviderModel.enabled.is_(False),
                    MediaProviderModel.verification_status == "UNVERIFIED",
                )
            )
            assert real_model is not None
            real_model_id = str(real_model.id)
        base = {
            "prompt_version_id": prompt_version_id,
            "target_type": "SCENE",
            "target_id": scene_id,
            "target_version_id": scene_version_id,
            "generation_mode": "TEXT_TO_VIDEO",
            "width": 960,
            "height": 540,
            "duration_seconds": 5,
            "fps": 30,
            "audio_enabled": True,
            "video_count": 1,
            "output_format": "mp4",
        }
        unknown = await client.post(
            f"/api/v1/projects/{project_id}/media/video-jobs",
            headers={"Idempotency-Key": "video-unknown"},
            json={**base, "model_id": str(UUID(int=999))},
        )
        assert unknown.status_code == 409, unknown.text
        real = await client.post(
            f"/api/v1/projects/{project_id}/media/video-jobs",
            headers={"Idempotency-Key": "video-real-disabled"},
            json={**base, "model_id": real_model_id},
        )
        assert real.status_code == 409, real.text
        forged_endpoint = await client.post(
            f"/api/v1/projects/{project_id}/media/video-jobs",
            headers={"Idempotency-Key": "video-forged-endpoint"},
            json={**base, "model_id": simulation_id, "endpoint_url": "https://evil.example"},
        )
        assert forged_endpoint.status_code == 422, forged_endpoint.text
        forged_provider = await client.post(
            f"/api/v1/projects/{project_id}/media/video-jobs",
            headers={"Idempotency-Key": "video-forged-provider"},
            json={**base, "provider_key": "ark"},
        )
        assert forged_provider.status_code == 422, forged_provider.text
        production_settings = _video_settings(
            tmp_path,
            environment="production",
            enable_dev_simulated_video=True,
        )
        database: Database = client._transport.app.state.database  # type: ignore[attr-defined]
        async with database.session_factory() as session:
            project = await session.get(Project, UUID(project_id))
            assert project is not None
            with pytest.raises(Exception) as caught:
                await video_models.resolve_project_video_model(
                    session,
                    project,
                    production_settings,
                    None,
                )
            assert getattr(caught.value, "code", "") == "SIMULATED_VIDEO_PRODUCTION_BLOCKED"
        await client.delete(f"/api/v1/projects/{project_id}")
    assert production_settings.simulated_video_enabled is False


@pytest.mark.anyio
async def test_simulated_video_cancel_timeout_and_failure_do_not_fake_success(
    tmp_path: Path,
) -> None:
    settings = _video_settings(tmp_path, simulated_video_delay_ms=2000)
    async with video_client(settings) as client:
        project_id, scene_id, scene_version_id, prompt_version_id = await _create_video_target(
            client
        )
        model = _simulated_model(
            (await client.get(f"/api/v1/projects/{project_id}/media/video-models")).json()
        )
        payload = {
            "prompt_version_id": prompt_version_id,
            "target_type": "SCENE",
            "target_id": scene_id,
            "target_version_id": scene_version_id,
            "model_id": model["id"],
            "generation_mode": "TEXT_TO_VIDEO",
            "width": 960,
            "height": 540,
            "duration_seconds": 5,
            "fps": 30,
            "audio_enabled": True,
            "video_count": 1,
            "output_format": "mp4",
        }
        cancelled_job = (
            await client.post(
                f"/api/v1/projects/{project_id}/media/video-jobs",
                headers={"Idempotency-Key": "video-cancel"},
                json=payload,
            )
        ).json()
        database: Database = client._transport.app.state.database  # type: ignore[attr-defined]
        worker = ProductionWorker(settings=settings, database=database)
        processing = asyncio.create_task(worker.run_once(project_id=UUID(project_id)))
        for _ in range(30):
            current = await client.get(
                f"/api/v1/media/video-jobs/{cancelled_job['id']}",
                params={"project_id": project_id},
            )
            if current.json()["status"] == "SIMULATING":
                break
            await asyncio.sleep(0.1)
        cancel_response = await client.post(
            f"/api/v1/media/video-jobs/{cancelled_job['id']}/cancel",
            params={"project_id": project_id},
        )
        assert cancel_response.status_code == 200, cancel_response.text
        await processing
        final = await client.get(
            f"/api/v1/media/video-jobs/{cancelled_job['id']}",
            params={"project_id": project_id},
        )
        assert final.json()["status"] == "CANCELLED"
        outputs = await client.get(
            f"/api/v1/media/video-jobs/{cancelled_job['id']}/outputs",
            params={"project_id": project_id},
        )
        assert outputs.json() == []

        timeout_settings = _video_settings(
            tmp_path,
            simulated_video_delay_ms=3000,
            simulated_video_task_timeout_seconds=1,
            production_worker_heartbeat_seconds=1,
        )
        async with video_client(timeout_settings) as timeout_client:
            (
                timeout_project,
                timeout_scene,
                timeout_version,
                timeout_prompt,
            ) = await _create_video_target(timeout_client)
            timeout_model = _simulated_model(
                (
                    await timeout_client.get(
                        f"/api/v1/projects/{timeout_project}/media/video-models"
                    )
                ).json()
            )
            timeout_payload = {
                **payload,
                "prompt_version_id": timeout_prompt,
                "target_id": timeout_scene,
                "target_version_id": timeout_version,
                "model_id": timeout_model["id"],
            }
            timeout_job = (
                await timeout_client.post(
                    f"/api/v1/projects/{timeout_project}/media/video-jobs",
                    headers={"Idempotency-Key": "video-timeout"},
                    json=timeout_payload,
                )
            ).json()
            timeout_database: Database = (
                timeout_client._transport.app.state.database  # type: ignore[attr-defined]
            )
            timeout_worker = ProductionWorker(
                settings=timeout_settings,
                database=timeout_database,
            )
            assert await timeout_worker.run_once(project_id=UUID(timeout_project))
            timeout_final = await timeout_client.get(
                f"/api/v1/media/video-jobs/{timeout_job['id']}",
                params={"project_id": timeout_project},
            )
            assert timeout_final.json()["status"] == "TIMED_OUT"
            assert timeout_final.json()["error_code"] == "TASK_TIMEOUT"
            timeout_outputs = await timeout_client.get(
                f"/api/v1/media/video-jobs/{timeout_job['id']}/outputs",
                params={"project_id": timeout_project},
            )
            assert timeout_outputs.json() == []
            retry_response = await timeout_client.post(
                f"/api/v1/media/video-jobs/{timeout_job['id']}/retry",
                params={"project_id": timeout_project},
                json={"reason": "显式重试超时的本地模拟任务"},
            )
            assert retry_response.status_code == 200, retry_response.text
            assert retry_response.json()["status"] == "QUEUED"
            fast_retry_settings = _video_settings(tmp_path)
            retry_worker = ProductionWorker(
                settings=fast_retry_settings,
                database=timeout_database,
            )
            await asyncio.sleep(1.1)
            assert await retry_worker.run_once(project_id=UUID(timeout_project))
            retry_final = await timeout_client.get(
                f"/api/v1/media/video-jobs/{timeout_job['id']}",
                params={"project_id": timeout_project},
            )
            assert retry_final.json()["status"] == "SIMULATED_SUCCEEDED"

            failed_payload = {
                **timeout_payload,
            }
            failed_job = (
                await timeout_client.post(
                    f"/api/v1/projects/{timeout_project}/media/video-jobs",
                    headers={"Idempotency-Key": "video-fixture-mismatch"},
                    json=failed_payload,
                )
            ).json()
            async with timeout_database.session_factory() as session:
                job_row = await session.scalar(
                    select(MediaGenerationJob).where(
                        MediaGenerationJob.id == UUID(failed_job["id"])
                    )
                )
                assert job_row is not None
                job_row.fps = 60
                await session.commit()
            fast_failure_settings = _video_settings(tmp_path)
            failure_worker = ProductionWorker(
                settings=fast_failure_settings,
                database=timeout_database,
            )
            assert await failure_worker.run_once(project_id=UUID(timeout_project))
            failed_final = await timeout_client.get(
                f"/api/v1/media/video-jobs/{failed_job['id']}",
                params={"project_id": timeout_project},
            )
            assert failed_final.json()["status"] == "FAILED"
            assert failed_final.json()["error_code"] == "SIMULATED_VIDEO_FIXTURE_MISMATCH"
            failed_outputs = await timeout_client.get(
                f"/api/v1/media/video-jobs/{failed_job['id']}/outputs",
                params={"project_id": timeout_project},
            )
            assert failed_outputs.json() == []
            await timeout_client.delete(f"/api/v1/projects/{timeout_project}")

        await client.delete(f"/api/v1/projects/{project_id}")


@pytest.mark.anyio
async def test_simulated_video_capability_validation_and_snapshot(
    tmp_path: Path,
) -> None:
    settings = _video_settings(tmp_path)
    async with video_client(settings) as client:
        project_id, scene_id, scene_version_id, prompt_version_id = await _create_video_target(
            client
        )
        model = _simulated_model(
            (await client.get(f"/api/v1/projects/{project_id}/media/video-models")).json()
        )
        base = {
            "prompt_version_id": prompt_version_id,
            "target_type": "SCENE",
            "target_id": scene_id,
            "target_version_id": scene_version_id,
            "model_id": model["id"],
            "generation_mode": "TEXT_TO_VIDEO",
            "width": 960,
            "height": 540,
            "duration_seconds": 5,
            "fps": 30,
            "audio_enabled": True,
            "video_count": 1,
            "output_format": "mp4",
        }
        created = await client.post(
            f"/api/v1/projects/{project_id}/media/video-jobs",
            headers={"Idempotency-Key": "video-snapshot"},
            json=base,
        )
        assert created.status_code == 201, created.text
        snapshot = created.json()["capability_snapshot"]
        assert snapshot["provider_model_key"] == "local-fixture-v1"
        assert snapshot["duration_seconds"] == 5
        assert snapshot["fps"] == 30
        assert snapshot["audio_enabled"] is True
        assert snapshot["video_count"] == 1
        assert snapshot["cost_status"] == "SIMULATED_NO_CHARGE"
        for variant, code in [
            ({"width": 1280}, "MEDIA_VIDEO_SIZE_UNSUPPORTED"),
            ({"duration_seconds": 10}, "MEDIA_VIDEO_DURATION_UNSUPPORTED"),
            ({"fps": 24}, "MEDIA_VIDEO_FPS_UNSUPPORTED"),
            ({"audio_enabled": False}, "MEDIA_VIDEO_AUDIO_UNSUPPORTED"),
            ({"video_count": 2}, "MEDIA_VIDEO_COUNT_UNSUPPORTED"),
            ({"seed": 7}, "MEDIA_VIDEO_SEED_UNSUPPORTED"),
            ({"output_format": "webm"}, "MEDIA_VIDEO_FORMAT_UNSUPPORTED"),
        ]:
            response = await client.post(
                f"/api/v1/projects/{project_id}/media/video-jobs",
                headers={"Idempotency-Key": f"video-invalid-{code}"},
                json={**base, **variant},
            )
            assert response.status_code == 422, response.text
            assert response.json()["error"]["code"] == code
        frame_id = await _upload_frame(client, project_id, "冲突请求首帧")
        conflict = await client.post(
            f"/api/v1/projects/{project_id}/media/video-jobs",
            headers={"Idempotency-Key": "video-snapshot"},
            json={
                **base,
                "generation_mode": "IMAGE_TO_VIDEO",
                "first_frame_media_id": frame_id,
            },
        )
        assert conflict.status_code == 409, conflict.text
        assert conflict.json()["error"]["code"] == "IDEMPOTENCY_KEY_REUSED"
        await client.delete(f"/api/v1/projects/{project_id}")
