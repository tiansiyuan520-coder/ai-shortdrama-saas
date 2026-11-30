import asyncio
import hashlib
import json
import os
import struct
import zlib
from collections.abc import AsyncIterator
from contextlib import asynccontextmanager
from pathlib import Path
from uuid import UUID

import httpx
import pytest
from httpx import ASGITransport, AsyncClient
from pydantic import ValidationError
from sqlalchemy import func, select

from app.application.production_worker import ProductionWorker
from app.core.config import Settings
from app.domain.media_generation import (
    DownloadedImage,
    ImageGenerationCommand,
    MediaProviderError,
    ProviderImageOutput,
    ProviderImageResult,
    ProviderUsage,
)
from app.infrastructure.database import Database
from app.infrastructure.media_generation_models import (
    MediaGenerationAttempt,
    MediaGenerationJob,
    MediaGenerationOutput,
    MediaProviderModel,
    ProjectImageModel,
)
from app.infrastructure.media_providers import (
    ArkImageProvider,
    BflImageProvider,
    DashScopeQwenImageProvider,
    SecureImageDownloader,
    TencentHunyuanImageProvider,
    validate_image_bytes,
)
from app.main import create_app
from app.schemas.media_generation import ImageGenerationJobCreate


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


def _provider_settings(tmp_path: Path, **overrides: object) -> Settings:
    values = {
        "environment": "test",
        "media_root": str(tmp_path / "media"),
        "media_provider": "ark",
        "ark_api_key": "test-key-never-returned",
        "ark_image_model": "test-image-model",
        "ark_api_base_url": "https://ark.test/api/v3",
        "ark_image_timeout_seconds": 5,
        "ark_image_download_timeout_seconds": 5,
        "ark_image_max_output_bytes": 2 * 1024 * 1024,
        "ark_image_max_width": 2880,
        "ark_image_max_height": 2880,
        "production_worker_poll_seconds": 0.1,
        "production_worker_lease_seconds": 30,
        "production_worker_heartbeat_seconds": 1,
        "production_worker_backoff_seconds": 0,
    }
    values.update(overrides)
    return Settings(**values)


class FakeProvider:
    provider_key = "ark"
    model_key = "test-image-model"
    endpoint_url = "https://ark.test/api/v3/images/generations"
    configured = True
    capabilities = {"media_type": "IMAGE"}

    def __init__(self, data: bytes, width: int, height: int) -> None:
        self.data = data
        self.width = width
        self.height = height
        self.calls = 0

    async def generate_image(self, command: ImageGenerationCommand) -> ProviderImageResult:
        self.calls += 1
        assert command.width == self.width
        assert command.height == self.height
        return ProviderImageResult(
            provider_request_id="request-real-shaped-001",
            http_status=200,
            duration_ms=1234,
            model="test-image-model",
            output=ProviderImageOutput(
                url="https://images.example.com/result.png",
                width=self.width,
                height=self.height,
                output_format="png",
            ),
            usage=ProviderUsage(
                generated_images=1,
                input_images=0,
                input_tokens=0,
                output_tokens=16384,
                total_tokens=16384,
            ),
        )


class FakeDownloader:
    def __init__(self, data: bytes, *, fail_first: bool = False) -> None:
        self.data = data
        self.fail_first = fail_first
        self.calls = 0

    async def download(self, url: str) -> DownloadedImage:
        self.calls += 1
        assert url == "https://images.example.com/result.png"
        if self.fail_first and self.calls == 1:
            raise MediaProviderError(
                "DOWNLOAD_FAILED",
                "MEDIA_DOWNLOAD_TIMEOUT",
                "图片下载超时",
                retryable=True,
            )
        return DownloadedImage(
            data=self.data,
            mime_type="image/png",
            final_url="https://cdn.example.com/final.png",
            duration_ms=321,
        )


class NoopCache:
    async def check(self) -> float:
        return 1.0

    async def aclose(self) -> None:
        return None


@asynccontextmanager
async def media_client(settings: Settings) -> AsyncIterator[AsyncClient]:
    database = Database(settings)
    app = create_app(settings=settings, database=database, cache=NoopCache())  # type: ignore[arg-type]
    async with app.router.lifespan_context(app):
        transport = ASGITransport(app=app)
        async with AsyncClient(
            transport=transport,
            base_url="http://media-generation",
            timeout=30,
        ) as client:
            yield client


async def _create_image_target(
    client: AsyncClient,
) -> tuple[str, str, str, str]:
    project = await client.post(
        "/api/v1/projects",
        json={
            "name": "第六阶段 Ark 图片测试",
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
        json={"title": "图片剧本", "description": "", "content": "正文", "status": "draft"},
    )
    assert script.status_code == 201, script.text
    episode = await client.post(
        f"/api/v1/projects/{project_id}/episodes",
        json={
            "script_id": script.json()["id"],
            "title": "图片分集",
            "summary": "",
            "content": "正文",
            "duration_seconds": 90,
            "status": "draft",
        },
    )
    assert episode.status_code == 201, episode.text
    scene = await client.post(
        f"/api/v1/projects/{project_id}/scenes",
        json={"episode_id": episode.json()["id"], "name": "雨夜档案室", "scene_order": 0},
    )
    assert scene.status_code == 201, scene.text
    scene_id = scene.json()["id"]
    version = await client.post(
        f"/api/v1/projects/{project_id}/scenes/{scene_id}/versions",
        params={"project_id": project_id},
        json={
            "scene_order": 0,
            "title": "雨夜档案室",
            "dramatic_purpose": "发现关键证据",
            "summary": "雨夜中的档案室",
            "time_text": "夜",
            "location_text": "档案室",
            "interior_exterior": "INTERIOR",
            "conflict": "外部追踪",
            "turning_point": "证据出现",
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
    assert version.status_code == 201, version.text
    prompt = await client.post(
        f"/api/v1/projects/{project_id}/prompts",
        json={
            "name": "档案室概念图",
            "purpose": "SCENE_IMAGE",
            "target_type": "SCENE",
            "target_id": scene_id,
        },
    )
    assert prompt.status_code == 201, prompt.text
    prompt_version = await client.post(
        f"/api/v1/prompts/{prompt.json()['id']}/versions",
        params={"project_id": project_id},
        json={
            "instruction": "电影感雨夜档案室，冷色轮廓光，桌面散落旧档案",
            "negative_prompt": "低清晰度，文字水印",
            "adapter_key": "live-action-image-v1",
            "adapter_version": 1,
            "generation_purpose": "IMAGE",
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


@pytest.mark.anyio
async def test_ark_agent_plan_request_response_mapping_and_classification() -> None:
    async def success(request: httpx.Request) -> httpx.Response:
        assert str(request.url).startswith("https://ark.test/api/plan/v3/images/generations")
        assert request.url.path.endswith("/images/generations")
        payload = json.loads(request.content)
        assert payload["model"] == "doubao-seedream-5.0-flash"
        assert payload["size"] == "2048x2048"
        assert payload["seed"] == 7
        assert payload["response_format"] == "url"
        assert request.headers["authorization"].startswith("Bearer ")
        return httpx.Response(
            200,
            headers={"x-request-id": "ark-request-id-001"},
            json={
                "model": "doubao-seedream-5-0-flash",
                "created": 1784696685,
                "data": [
                    {
                        "url": "https://images.example.com/output.png",
                        "size": "2048x2048",
                        "output_format": "png",
                    }
                ],
                "usage": {
                    "generated_images": 1,
                    "input_images": 0,
                    "input_tokens": 0,
                    "output_tokens": 16384,
                    "total_tokens": 16384,
                },
            },
        )

    provider = ArkImageProvider(
        base_url="https://ark.test/api/plan/v3",
        model_key="doubao-seedream-5.0-flash",
        secret_provider=type(
            "Secrets",
            (),
            {"get_secret": lambda self, name: "dummy-key"},
        )(),
        timeout_seconds=5,
        watermark=False,
        client=httpx.AsyncClient(transport=httpx.MockTransport(success)),
    )
    result = await provider.generate_image(
        ImageGenerationCommand(
            prompt="雨夜档案室",
            negative_prompt="低清晰度",
            width=2048,
            height=2048,
            seed=7,
        )
    )
    assert result.provider_request_id == "ark-request-id-001"
    assert result.model == "doubao-seedream-5-0-flash"
    assert result.output.width == 2048
    assert result.output.height == 2048
    assert result.usage.generated_images == 1
    assert result.usage.output_tokens == 16384
    await provider.client.aclose()  # type: ignore[union-attr]


@pytest.mark.anyio
@pytest.mark.parametrize(
    ("status_code", "body", "classification", "submission_possible"),
    [
        (401, {"error": {"code": "AuthenticationError", "message": "bad key"}}, "AUTH", False),
        (402, {"error": {"code": "QuotaExceeded", "message": "no quota"}}, "QUOTA", False),
        (429, {"error": {"code": "RateLimit", "message": "slow down"}}, "RATE_LIMIT", False),
        (
            400,
            {
                "error": {
                    "code": "OutputImageSensitiveContentDetected",
                    "message": "sensitive content rejected",
                }
            },
            "MODERATION",
            False,
        ),
        (
            404,
            {"error": {"code": "ModelNotOpen", "message": "model has not activated"}},
            "AUTH",
            False,
        ),
        (
            503,
            {"error": {"code": "InternalServiceError", "message": "busy"}},
            "PROVIDER_UNAVAILABLE",
            True,
        ),
    ],
)
async def test_ark_error_classification(
    status_code: int,
    body: dict[str, object],
    classification: str,
    submission_possible: bool,
) -> None:
    async def response_handler(request: httpx.Request) -> httpx.Response:
        return httpx.Response(status_code, json=body, headers={"x-request-id": "req-error"})

    provider = ArkImageProvider(
        base_url="https://ark.test/api/v3",
        model_key="configured-image-model",
        secret_provider=type(
            "Secrets",
            (),
            {"get_secret": lambda self, name: "dummy-key"},
        )(),
        timeout_seconds=5,
        watermark=False,
        client=httpx.AsyncClient(transport=httpx.MockTransport(response_handler)),
    )
    with pytest.raises(MediaProviderError) as caught:
        await provider.generate_image(
            ImageGenerationCommand(
                prompt="test",
                negative_prompt="",
                width=2048,
                height=2048,
                seed=None,
            )
        )
    assert caught.value.classification == classification
    assert caught.value.submission_possible is submission_possible
    assert caught.value.request_id == "req-error"
    await provider.client.aclose()  # type: ignore[union-attr]


@pytest.mark.anyio
async def test_secure_download_rejects_private_scheme_and_redirect_escape() -> None:
    downloader = SecureImageDownloader(
        max_bytes=2048,
        timeout_seconds=5,
        client=httpx.AsyncClient(
            transport=httpx.MockTransport(
                lambda request: httpx.Response(
                    302,
                    headers={"location": "http://127.0.0.1/metadata"},
                )
            )
        ),
    )
    with pytest.raises(MediaProviderError) as caught:
        await downloader.download("https://example.com/image.png")
    assert caught.value.code in {
        "MEDIA_DOWNLOAD_SCHEME_REJECTED",
        "MEDIA_DOWNLOAD_PRIVATE_ADDRESS",
        "MEDIA_DOWNLOAD_HOST_REJECTED",
    }
    with pytest.raises(MediaProviderError):
        await downloader.download("http://example.com/image.png")
    with pytest.raises(MediaProviderError):
        await downloader.download("https://127.0.0.1/image.png")
    await downloader.client.aclose()  # type: ignore[union-attr]


@pytest.mark.anyio
async def test_secure_download_limits_and_image_header_validation() -> None:
    png = _png(32, 32)

    async def good(request: httpx.Request) -> httpx.Response:
        return httpx.Response(
            200,
            headers={"content-type": "image/png", "content-length": str(len(png))},
            content=png,
        )

    async def too_large(request: httpx.Request) -> httpx.Response:
        return httpx.Response(200, headers={"content-type": "image/png"}, content=b"x" * 2049)

    downloader = SecureImageDownloader(
        max_bytes=2048,
        timeout_seconds=5,
        client=httpx.AsyncClient(transport=httpx.MockTransport(good)),
    )
    downloaded = await downloader.download("https://example.com/image.png")
    validated = validate_image_bytes(
        downloaded.data,
        downloaded.mime_type,
        max_width=2880,
        max_height=2880,
    )
    assert (validated.width, validated.height) == (32, 32)
    assert validated.sha256 == hashlib.sha256(png).hexdigest()
    await downloader.client.aclose()  # type: ignore[union-attr]

    too_large_downloader = SecureImageDownloader(
        max_bytes=2048,
        timeout_seconds=5,
        client=httpx.AsyncClient(transport=httpx.MockTransport(too_large)),
    )
    with pytest.raises(MediaProviderError) as caught:
        await too_large_downloader.download("https://example.com/image.png")
    assert caught.value.code == "MEDIA_DOWNLOAD_TOO_LARGE"
    await too_large_downloader.client.aclose()  # type: ignore[union-attr]

    with pytest.raises(MediaProviderError):
        validate_image_bytes(
            b"not-an-image",
            "image/png",
            max_width=2880,
            max_height=2880,
        )


def test_image_job_schema_rejects_illegal_dimensions() -> None:
    with pytest.raises(ValidationError):
        ImageGenerationJobCreate(
            prompt_version_id=UUID(int=1),
            target_type="SCENE",
            target_id=UUID(int=2),
            target_version_id=UUID(int=3),
            width=32,
            height=32,
        )


@pytest.mark.anyio
async def test_dashscope_qwen_request_and_url_response() -> None:
    async def handler(request: httpx.Request) -> httpx.Response:
        assert request.url.path.endswith("/services/aigc/multimodal-generation/generation")
        body = json.loads(request.content)
        assert body["model"] == "qwen-image-2.0-pro"
        assert body["parameters"]["size"] == "2048*2048"
        assert body["parameters"]["n"] == 1
        assert body["parameters"]["prompt_extend"] is False
        return httpx.Response(
            200,
            json={
                "request_id": "dashscope-request-001",
                "output": {
                    "choices": [
                        {
                            "message": {
                                "content": [{"image": "https://dashscope.example.com/result.png"}]
                            }
                        }
                    ]
                },
                "usage": {"image_count": 1, "width": 2048, "height": 2048},
            },
        )

    provider = DashScopeQwenImageProvider(
        base_url="https://workspace.example.com/api/v1",
        model_key="qwen-image-2.0-pro",
        secret_provider=type(
            "Secrets",
            (),
            {"get_secret": lambda self, name: "dummy"},
        )(),
        timeout_seconds=5,
        client=httpx.AsyncClient(transport=httpx.MockTransport(handler)),
    )
    result = await provider.generate_image(
        ImageGenerationCommand(
            prompt="中文电影感场景",
            negative_prompt="低清晰度",
            width=2048,
            height=2048,
            seed=11,
            output_format="png",
        )
    )
    assert result.provider_request_id == "dashscope-request-001"
    assert result.output.url.startswith("https://")
    assert result.usage.generated_images == 1
    await provider.client.aclose()  # type: ignore[union-attr]


@pytest.mark.anyio
async def test_bfl_async_polling_and_trusted_url() -> None:
    async def handler(request: httpx.Request) -> httpx.Response:
        if request.method == "POST":
            return httpx.Response(
                200,
                json={
                    "id": "bfl-task-001",
                    "polling_url": "https://bfl-api.test/v1/get_result?id=bfl-task-001",
                },
            )
        return httpx.Response(
            200,
            json={
                "id": "bfl-task-001",
                "status": "Ready",
                "result": {"sample": "https://delivery.bfl.example/result.png"},
            },
        )

    provider = BflImageProvider(
        base_url="https://bfl-api.test/v1",
        model_key="flux-2-pro",
        secret_provider=type(
            "Secrets",
            (),
            {"get_secret": lambda self, name: "dummy"},
        )(),
        timeout_seconds=5,
        poll_seconds=0.01,
        client=httpx.AsyncClient(transport=httpx.MockTransport(handler)),
    )
    result = await provider.generate_image(
        ImageGenerationCommand(
            prompt="电影分镜概念图",
            negative_prompt="",
            width=1440,
            height=1024,
            seed=None,
            output_format="png",
        )
    )
    assert result.provider_request_id == "bfl-task-001"
    assert result.output.url == "https://delivery.bfl.example/result.png"
    await provider.client.aclose()  # type: ignore[union-attr]


@pytest.mark.anyio
async def test_tencent_hunyuan_request_mapping() -> None:
    async def handler(request: httpx.Request) -> httpx.Response:
        assert request.headers["x-tc-action"] == "TextToImageLite"
        assert request.headers["x-tc-version"] == "2022-12-29"
        assert request.headers["authorization"].startswith("TC3-HMAC-SHA256 Credential=")
        body = json.loads(request.content)
        assert body["Resolution"] == "1024:1024"
        assert body["LogoAdd"] == 0
        return httpx.Response(
            200,
            json={
                "Response": {
                    "ResultImage": "https://hunyuan.example.com/result.png",
                    "Seed": 1,
                    "RequestId": "tencent-request-001",
                }
            },
        )

    provider = TencentHunyuanImageProvider(
        base_url="https://aiart.test",
        model_key="TextToImageLite",
        region="ap-guangzhou",
        logo_add=False,
        secret_provider=type(
            "Secrets",
            (),
            {
                "get_secret": lambda self, name: (
                    "dummy-id" if name == "TENCENTCLOUD_SECRET_ID" else "dummy-key"
                )
            },
        )(),
        timeout_seconds=5,
        client=httpx.AsyncClient(transport=httpx.MockTransport(handler)),
    )
    result = await provider.generate_image(
        ImageGenerationCommand(
            prompt="竹林雨夜",
            negative_prompt="水印",
            width=1024,
            height=1024,
            seed=1,
            output_format="png",
        )
    )
    assert result.provider_request_id == "tencent-request-001"
    assert result.output.url.startswith("https://")
    await provider.client.aclose()  # type: ignore[union-attr]


@pytest.mark.integration
@pytest.mark.anyio
@pytest.mark.skipif(
    not os.getenv("TEST_DATABASE_URL"),
    reason="TEST_DATABASE_URL is not configured",
)
async def test_real_image_job_worker_persists_media_artifact_and_usage(
    tmp_path: Path,
) -> None:
    settings = _provider_settings(tmp_path)
    png = _png(2048, 2048)
    provider = FakeProvider(png, 2048, 2048)
    downloader = FakeDownloader(png)
    async with media_client(settings) as client:
        project_id, scene_id, scene_version_id, prompt_version_id = await _create_image_target(
            client
        )
        payload = {
            "prompt_version_id": prompt_version_id,
            "target_type": "SCENE",
            "target_id": scene_id,
            "target_version_id": scene_version_id,
            "width": 2048,
            "height": 2048,
            "seed": 7,
        }
        response = await client.post(
            f"/api/v1/projects/{project_id}/media/image-jobs",
            headers={"Idempotency-Key": "ark-image-test-001"},
            json=payload,
        )
        assert response.status_code == 201, response.text
        job = response.json()
        duplicate = await client.post(
            f"/api/v1/projects/{project_id}/media/image-jobs",
            headers={"Idempotency-Key": "ark-image-test-001"},
            json=payload,
        )
        assert duplicate.status_code == 201, duplicate.text
        assert duplicate.json()["id"] == job["id"]

        database: Database = client._transport.app.state.database  # type: ignore[attr-defined]
        worker = ProductionWorker(
            settings=settings,
            database=database,
            image_provider=provider,
            image_downloader=downloader,
        )
        assert await worker.run_once(project_id=UUID(project_id))

        final_job = await client.get(
            f"/api/v1/media/image-jobs/{job['id']}",
            params={"project_id": project_id},
        )
        assert final_job.status_code == 200, final_job.text
        assert final_job.json()["status"] == "SUCCEEDED"
        assert final_job.json()["provider_request_id"] == "request-real-shaped-001"

        outputs = await client.get(
            f"/api/v1/media/image-jobs/{job['id']}/outputs",
            params={"project_id": project_id},
        )
        assert outputs.status_code == 200, outputs.text
        output = outputs.json()[0]
        assert output["sha256"] == hashlib.sha256(png).hexdigest()
        assert (output["width"], output["height"]) == (2048, 2048)
        assert output["mime_type"] == "image/png"
        assert output["artifact_version_id"]

        usage_rows = await client.get(
            f"/api/v1/media/image-jobs/{job['id']}/usage",
            params={"project_id": project_id},
        )
        assert usage_rows.status_code == 200, usage_rows.text
        usage = usage_rows.json()[0]
        assert usage["generated_images"] == 1
        assert usage["output_tokens"] == 16384
        assert usage["total_tokens"] == 16384
        assert usage["cost_status"] == "UNPRICED"
        assert usage["output_id"] == output["id"]

        media_content = await client.get(f"/api/v1/media/{output['media_id']}/content")
        assert media_content.status_code == 200
        assert media_content.content == png
        assert media_content.headers["content-type"] == "image/png"
        delete_media = await client.delete(f"/api/v1/media/{output['media_id']}")
        assert delete_media.status_code == 409, delete_media.text
        assert delete_media.json()["error"]["code"] == "MEDIA_IN_USE"

        artifact_versions = await client.get(
            f"/api/v1/artifacts/{output['artifact_id']}/versions",
            params={"project_id": project_id},
        )
        assert artifact_versions.status_code == 200, artifact_versions.text
        artifact_version = artifact_versions.json()[0]
        assert artifact_version["media"][0]["media_id"] == output["media_id"]
        assert artifact_version["inputs"][0]["source_type"] == "PROMPT_VERSION"
        assert artifact_version["inputs"][0]["source_version_id"] == prompt_version_id

        async with database.session_factory() as session:
            job_count = await session.scalar(
                select(func.count())
                .select_from(MediaGenerationJob)
                .where(MediaGenerationJob.project_id == UUID(project_id))
            )
            output_count = await session.scalar(
                select(func.count())
                .select_from(MediaGenerationOutput)
                .where(MediaGenerationOutput.project_id == UUID(project_id))
            )
            attempt_count = await session.scalar(
                select(func.count())
                .select_from(MediaGenerationAttempt)
                .where(MediaGenerationAttempt.project_id == UUID(project_id))
            )
            assert job_count == 1
            assert output_count == 1
            assert attempt_count == 1

        restarted_worker = ProductionWorker(
            settings=settings,
            database=database,
            image_provider=provider,
            image_downloader=downloader,
        )
        assert await restarted_worker.run_once(project_id=UUID(project_id)) is False
        refreshed = await client.get(
            f"/api/v1/media/image-jobs/{job['id']}",
            params={"project_id": project_id},
        )
        assert refreshed.json()["status"] == "SUCCEEDED"
        assert provider.calls == 1

        second = await client.post(
            f"/api/v1/projects/{project_id}/media/image-jobs",
            headers={"Idempotency-Key": "ark-image-artifact-reuse"},
            json={**payload, "seed": 8},
        )
        assert second.status_code == 201, second.text
        assert await worker.run_once(project_id=UUID(project_id))
        second_outputs = await client.get(
            f"/api/v1/media/image-jobs/{second.json()['id']}/outputs",
            params={"project_id": project_id},
        )
        assert second_outputs.status_code == 200, second_outputs.text
        second_output = second_outputs.json()[0]
        assert second_output["artifact_id"] == output["artifact_id"]
        assert second_output["artifact_version_id"] != output["artifact_version_id"]
        assert provider.calls == 2
        await client.delete(f"/api/v1/projects/{project_id}")


@pytest.mark.integration
@pytest.mark.anyio
@pytest.mark.skipif(
    not os.getenv("TEST_DATABASE_URL"),
    reason="TEST_DATABASE_URL is not configured",
)
async def test_download_failure_retry_does_not_resubmit_provider(
    tmp_path: Path,
) -> None:
    settings = _provider_settings(tmp_path)
    png = _png(2048, 2048)
    provider = FakeProvider(png, 2048, 2048)
    downloader = FakeDownloader(png, fail_first=True)
    async with media_client(settings) as client:
        project_id, scene_id, scene_version_id, prompt_version_id = await _create_image_target(
            client
        )
        response = await client.post(
            f"/api/v1/projects/{project_id}/media/image-jobs",
            headers={"Idempotency-Key": "ark-download-retry"},
            json={
                "prompt_version_id": prompt_version_id,
                "target_type": "SCENE",
                "target_id": scene_id,
                "target_version_id": scene_version_id,
                "width": 2048,
                "height": 2048,
            },
        )
        assert response.status_code == 201, response.text
        job = response.json()
        database: Database = client._transport.app.state.database  # type: ignore[attr-defined]
        worker = ProductionWorker(
            settings=settings,
            database=database,
            image_provider=provider,
            image_downloader=downloader,
        )
        assert await worker.run_once(project_id=UUID(project_id))
        failed = await client.get(
            f"/api/v1/media/image-jobs/{job['id']}",
            params={"project_id": project_id},
        )
        assert failed.json()["status"] == "DOWNLOAD_FAILED"
        assert failed.json()["provider_request_id"] == "request-real-shaped-001"

        retry = await client.post(
            f"/api/v1/media/image-jobs/{job['id']}/retry-download",
            params={"project_id": project_id},
            json={"reason": "重试真实结果下载"},
        )
        assert retry.status_code == 200, retry.text
        await asyncio.sleep(1.1)
        assert await worker.run_once(project_id=UUID(project_id))
        completed = await client.get(
            f"/api/v1/media/image-jobs/{job['id']}",
            params={"project_id": project_id},
        )
        assert completed.json()["status"] == "SUCCEEDED"
        assert provider.calls == 1
        assert downloader.calls == 2
        await client.delete(f"/api/v1/projects/{project_id}")


@pytest.mark.integration
@pytest.mark.anyio
@pytest.mark.skipif(
    not os.getenv("TEST_DATABASE_URL"),
    reason="TEST_DATABASE_URL is not configured",
)
async def test_image_model_registry_selection_snapshot_and_negative_gates(
    tmp_path: Path,
) -> None:
    settings = _provider_settings(tmp_path)
    png = _png(2048, 2048)
    provider = FakeProvider(png, 2048, 2048)
    async with media_client(settings) as client:
        project_id, scene_id, scene_version_id, prompt_version_id = await _create_image_target(
            client
        )
        models_response = await client.get(f"/api/v1/projects/{project_id}/media/image-models")
        assert models_response.status_code == 200, models_response.text
        model_list = models_response.json()
        assert model_list["total"] >= 3
        default_model = next(item for item in model_list["items"] if item["default"])
        assert default_model["model_key"] == "doubao-seedream-5.0-flash"
        pro_model = next(
            item for item in model_list["items"] if item["model_key"] == "doubao-seedream-5.0-pro"
        )
        flash_model = next(
            item for item in model_list["items"] if item["model_key"] == "doubao-seedream-5.0-flash"
        )

        payload = {
            "prompt_version_id": prompt_version_id,
            "target_type": "SCENE",
            "target_id": scene_id,
            "target_version_id": scene_version_id,
            "model_id": pro_model["id"],
            "width": 2048,
            "height": 2048,
            "seed": 17,
            "output_format": "png",
        }
        created = await client.post(
            f"/api/v1/projects/{project_id}/media/image-jobs",
            headers={"Idempotency-Key": "model-registry-snapshot"},
            json=payload,
        )
        assert created.status_code == 201, created.text
        job = created.json()
        assert job["provider_model_id"] == pro_model["id"]
        assert job["provider_key"] == "ark"
        assert job["model_key"] == "doubao-seedream-5.0-pro"
        assert job["capability_snapshot"]["provider_model_key"] == "doubao-seedream-5.0-pro"

        conflict = await client.post(
            f"/api/v1/projects/{project_id}/media/image-jobs",
            headers={"Idempotency-Key": "model-registry-snapshot"},
            json={**payload, "model_id": flash_model["id"]},
        )
        assert conflict.status_code == 409, conflict.text
        assert conflict.json()["error"]["code"] == "IDEMPOTENCY_KEY_REUSED"

        second = await client.post(
            "/api/v1/projects",
            json={
                "name": "模型项目隔离",
                "content_mode": "drama",
                "production_type": "LIVE_ACTION",
                "planned_episode_count": 1,
            },
        )
        assert second.status_code == 201, second.text
        second_project_id = second.json()["id"]
        database: Database = client._transport.app.state.database  # type: ignore[attr-defined]
        async with database.session_factory() as session:
            binding = await session.scalar(
                select(ProjectImageModel).where(
                    ProjectImageModel.project_id == UUID(second_project_id),
                    ProjectImageModel.provider_model_id == UUID(pro_model["id"]),
                )
            )
            assert binding is not None
            binding.enabled = False
            await session.commit()

        denied = await client.post(
            f"/api/v1/projects/{second_project_id}/media/image-jobs",
            headers={"Idempotency-Key": "cross-project-model"},
            json={**payload, "model_id": pro_model["id"]},
        )
        assert denied.status_code == 409, denied.text
        assert denied.json()["error"]["code"] == "MEDIA_MODEL_NOT_AVAILABLE"

        unknown = await client.post(
            f"/api/v1/projects/{second_project_id}/media/image-jobs",
            headers={"Idempotency-Key": "unknown-model"},
            json={**payload, "model_id": str(UUID(int=999))},
        )
        assert unknown.status_code == 409, unknown.text
        assert unknown.json()["error"]["code"] == "MEDIA_MODEL_NOT_AVAILABLE"

        async with database.session_factory() as session:
            model = await session.scalar(
                select(MediaProviderModel).where(MediaProviderModel.id == UUID(pro_model["id"]))
            )
            assert model is not None
            model.verification_status = "UNVERIFIED"
            await session.commit()
        unverified = await client.post(
            f"/api/v1/projects/{project_id}/media/image-jobs",
            headers={"Idempotency-Key": "unverified-model"},
            json={**payload, "model_id": pro_model["id"]},
        )
        assert unverified.status_code == 409, unverified.text
        assert unverified.json()["error"]["code"] == "MEDIA_MODEL_NOT_AVAILABLE"
        assert provider.calls == 0

        async with database.session_factory() as session:
            model = await session.scalar(
                select(MediaProviderModel).where(MediaProviderModel.id == UUID(pro_model["id"]))
            )
            assert model is not None
            model.verification_status = "VERIFIED"
            await session.commit()

        cancelled = await client.post(
            f"/api/v1/media/image-jobs/{job['id']}/cancel",
            params={"project_id": project_id},
        )
        assert cancelled.status_code == 200, cancelled.text
        await client.delete(f"/api/v1/projects/{project_id}")
        await client.delete(f"/api/v1/projects/{second_project_id}")
