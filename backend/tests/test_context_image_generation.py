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
from app.domain.media_generation import (
    DownloadedImage,
    ImageGenerationCommand,
    ProviderImageOutput,
    ProviderImageResult,
    ProviderUsage,
)
from app.infrastructure.asset_models import AssetMediaBinding
from app.infrastructure.database import Database
from app.infrastructure.database_models import ProductionTask
from app.infrastructure.media_generation_models import (
    MediaCandidateAdoption,
    MediaGenerationJob,
    MediaProviderModel,
)
from app.infrastructure.production_governance_models import (
    Prompt,
    PromptReferenceSlot,
    PromptVersion,
)
from app.main import create_app
from app.schemas.media_generation import ContextImageGenerationJobCreate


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


class NoopCache:
    async def check(self) -> float:
        return 1.0

    async def aclose(self) -> None:
        return None


class StandInImageProvider:
    """Deterministic test stand-in ONLY for automated pytest; never exposed to production API."""

    provider_key = "ark"
    model_key = "test-image-model"
    endpoint_url = "https://ark.test/api/v3/images/generations"
    configured = True
    capabilities = {"media_type": "IMAGE"}

    def __init__(self, width: int, height: int) -> None:
        self.width = width
        self.height = height
        self.calls = 0

    async def generate_image(self, command: ImageGenerationCommand) -> ProviderImageResult:
        self.calls += 1
        return ProviderImageResult(
            provider_request_id=f"req-test-standin-{self.calls:03d}",
            http_status=200,
            duration_ms=850,
            model=self.model_key,
            output=ProviderImageOutput(
                url="https://images.example.com/candidate.png",
                width=self.width,
                height=self.height,
                output_format="png",
            ),
            usage=ProviderUsage(
                generated_images=1,
                input_images=0,
                input_tokens=120,
                output_tokens=1024,
                total_tokens=1144,
            ),
        )


class StandInDownloader:
    def __init__(self, data: bytes) -> None:
        self.data = data

    async def download(self, url: str) -> DownloadedImage:
        return DownloadedImage(
            data=self.data,
            mime_type="image/png",
            final_url=url,
            duration_ms=110,
        )


@asynccontextmanager
async def context_image_client(settings: Settings) -> AsyncIterator[tuple[AsyncClient, Database]]:
    database = Database(settings)
    app = create_app(settings=settings, database=database, cache=NoopCache())  # type: ignore[arg-type]
    async with app.router.lifespan_context(app):
        transport = ASGITransport(app=app)
        async with AsyncClient(
            transport=transport,
            base_url="http://context-image-generation",
            timeout=30,
        ) as client:
            yield client, database


def test_context_image_schema_forbids_client_provider_fields() -> None:
    base = {
        "target_type": "ASSET",
        "target_id": str(uuid4()),
        "target_version_id": str(uuid4()),
        "purpose": "CHARACTER_CONCEPT",
        "goal": "生成雨夜女律师定妆图",
        "width": 2048,
        "height": 2048,
    }
    for forbidden_key, forbidden_val in [
        ("provider_key", "ark"),
        ("base_url", "https://evil.example"),
        ("api_key", "secret"),
        ("endpoint_url", "https://evil.example/v1"),
    ]:
        with pytest.raises(ValidationError):
            ContextImageGenerationJobCreate.model_validate({**base, forbidden_key: forbidden_val})


def test_context_image_schema_rejects_duplicate_reference_pairs_and_invalid_count() -> None:
    media_id = str(uuid4())
    base = {
        "target_type": "ASSET",
        "target_id": str(uuid4()),
        "target_version_id": str(uuid4()),
        "purpose": "CHARACTER_EXPRESSION",
        "goal": "生成角色表情参考",
        "width": 2048,
        "height": 2048,
    }
    with pytest.raises(ValidationError):
        ContextImageGenerationJobCreate.model_validate(
            {
                **base,
                "references": [
                    {"media_id": media_id, "usage": "CHARACTER"},
                    {"media_id": media_id, "usage": "CHARACTER"},
                ],
            }
        )
    with pytest.raises(ValidationError):
        ContextImageGenerationJobCreate.model_validate({**base, "count": 2})


async def _create_project_with_character_and_media(
    client: AsyncClient, name: str
) -> dict[str, str]:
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

    asset = await client.post(
        f"/api/v1/projects/{project_id}/assets",
        json={
            "asset_type": "character",
            "name": "苏晚",
            "summary": "执业十二年的离婚律师",
            "description": "雨夜风衣造型",
            "status": "active",
        },
    )
    assert asset.status_code == 201, asset.text
    asset_data = asset.json()

    upload = await client.post(
        f"/api/v1/projects/{project_id}/media",
        files={"file": ("ref-character.png", _png(), "image/png")},
        data={"display_name": "苏晚参考图"},
    )
    assert upload.status_code == 201, upload.text

    return {
        "project_id": project_id,
        "asset_id": asset_data["id"],
        "asset_v1_id": asset_data["current_version_id"],
        "media_id": upload.json()["id"],
    }


async def _create_project_with_storyboard_targets(
    client: AsyncClient,
    name: str,
) -> dict[str, str]:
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
        json={"title": "4B 镜头目标剧本", "description": "", "content": "正文", "status": "draft"},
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
    scene_version = await client.post(
        f"/api/v1/projects/{project_id}/scenes/{scene_id}/versions",
        json={
            "make_current": True,
            "base_revision": 1,
            "expected_current_version_id": None,
            "scene_order": 0,
            "title": "雨夜档案室",
            "summary": "雨水敲击高窗，桌面散落旧档案",
        },
    )
    assert scene_version.status_code == 201, scene_version.text

    shot = await client.post(
        f"/api/v1/projects/{project_id}/shots",
        json={
            "episode_id": episode_id,
            "scene_id": scene_id,
            "name": "证据特写",
            "shot_order": 0,
        },
    )
    assert shot.status_code == 201, shot.text
    shot_id = shot.json()["id"]
    shot_version = await client.post(
        f"/api/v1/projects/{project_id}/shots/{shot_id}/versions",
        json={
            "make_current": True,
            "base_revision": 1,
            "expected_current_version_id": None,
            "visual_action": "苏晚翻开旧档案，发现红色印章",
            "action_source_note": "第一集正文",
        },
    )
    assert shot_version.status_code == 201, shot_version.text

    storyboard = await client.post(
        f"/api/v1/projects/{project_id}/storyboards",
        json={"episode_id": episode_id, "name": "证据段分镜"},
    )
    assert storyboard.status_code == 201, storyboard.text
    storyboard_id = storyboard.json()["id"]
    storyboard_version = await client.post(
        f"/api/v1/projects/{project_id}/storyboards/{storyboard_id}/versions",
        json={
            "make_current": True,
            "base_revision": 1,
            "expected_current_version_id": None,
            "title": "证据段分镜",
            "range_start_ms": 0,
            "range_end_ms": 1000,
            "panels": [{"panel_order": 0, "shot_version_id": shot_version.json()["id"]}],
        },
    )
    assert storyboard_version.status_code == 201, storyboard_version.text

    upload = await client.post(
        f"/api/v1/projects/{project_id}/media",
        files={"file": ("scene-reference.png", _png(), "image/png")},
        data={"display_name": "雨夜档案室参考图"},
    )
    assert upload.status_code == 201, upload.text

    return {
        "project_id": project_id,
        "scene_id": scene_id,
        "scene_version_id": scene_version.json()["id"],
        "shot_id": shot_id,
        "shot_version_id": shot_version.json()["id"],
        "storyboard_id": storyboard_id,
        "storyboard_version_id": storyboard_version.json()["id"],
        "media_id": upload.json()["id"],
    }


@pytest.mark.integration
@pytest.mark.skipif(not os.getenv("TEST_DATABASE_URL"), reason="TEST_DATABASE_URL missing")
async def test_context_image_generation_guards_idempotency_and_adoption_lifecycle(
    tmp_path: Path,
) -> None:
    settings = _settings(tmp_path)
    async with context_image_client(settings) as (client, database):
        proj_a = await _create_project_with_character_and_media(client, "4B 上下文图片项目 A")
        proj_b = await _create_project_with_character_and_media(client, "4B 上下文图片项目 B")
        project_id = proj_a["project_id"]

        # 1. Capability catalog
        cap_resp = await client.get(
            f"/api/v1/projects/{project_id}/media/context-image-generation/capability"
        )
        assert cap_resp.status_code == 200, cap_resp.text
        cap = cap_resp.json()
        assert cap["cost_status"] == "LEDGER_UNAVAILABLE"
        assert cap["estimated_time_note"] == "由 Provider 决定"
        assert cap["default_model_id"] is not None
        default_model = next(m for m in cap["models"] if m["id"] == cap["default_model_id"])
        assert default_model["available"] is True and default_model["enabled"] is True

        size_opt = default_model["capability_snapshot"]["size_options"][0]
        valid_payload = {
            "target_type": "ASSET",
            "target_id": proj_a["asset_id"],
            "target_version_id": proj_a["asset_v1_id"],
            "purpose": "CHARACTER_CONCEPT",
            "goal": "雨夜旧城区法院走廊，苏晚黑色风衣中景定妆图",
            "width": size_opt["width"],
            "height": size_opt["height"],
            "count": 1,
            "quality": "STANDARD",
            "output_format": "png",
            "model_id": cap["default_model_id"],
            "references": [{"media_id": proj_a["media_id"], "usage": "CHARACTER"}],
        }

        # 2. 403 insufficient role
        unauth = await client.post(
            f"/api/v1/projects/{project_id}/media/context-image-generation/jobs",
            headers={"Idempotency-Key": "b4-unauth-001", "X-Actor-Ref": "uninvited-viewer"},
            json=valid_payload,
        )
        assert unauth.status_code == 403
        assert unauth.json()["error"]["code"] == "PROJECT_ACCESS_DENIED"

        # 3. Cross-project target / version / reference rejected
        for label, bad_payload in [
            (
                "target",
                {
                    **valid_payload,
                    "target_id": proj_b["asset_id"],
                    "target_version_id": proj_b["asset_v1_id"],
                },
            ),
            ("version", {**valid_payload, "target_version_id": proj_b["asset_v1_id"]}),
            (
                "ref",
                {
                    **valid_payload,
                    "references": [{"media_id": proj_b["media_id"], "usage": "STYLE"}],
                },
            ),
        ]:
            resp = await client.post(
                f"/api/v1/projects/{project_id}/media/context-image-generation/jobs",
                headers={"Idempotency-Key": f"b4-cross-{label}-001"},
                json=bad_payload,
            )
            assert resp.status_code == 404, f"{label}: {resp.text}"

        # 4. Non-current target version rejected
        v2_resp = await client.post(
            f"/api/v1/assets/{proj_a['asset_id']}/versions",
            params={"project_id": project_id},
            json={
                "display_name": "苏晚 v2",
                "summary": "新版定妆描述",
                "description": "雨夜风衣与伞",
                "make_current": True,
                "base_revision": 1,
                "expected_current_version_id": proj_a["asset_v1_id"],
            },
        )
        assert v2_resp.status_code == 201, v2_resp.text
        asset_v2_id = v2_resp.json()["id"]

        stale = await client.post(
            f"/api/v1/projects/{project_id}/media/context-image-generation/jobs",
            headers={"Idempotency-Key": "b4-stale-ver-001"},
            json=valid_payload,
        )
        assert stale.status_code == 409
        assert stale.json()["error"]["code"] == "TARGET_VERSION_NOT_CURRENT"

        valid_payload = {**valid_payload, "target_version_id": asset_v2_id}

        # 5. Disabled / unverified / video model rejected
        async with database.session_factory() as db_session:
            disabled_model = MediaProviderModel(
                id=uuid4(),
                provider_key="ark",
                model_key=f"disabled-img-{uuid4().hex[:8]}",
                provider_model_key="disabled-img",
                display_name="禁用图片模型",
                media_type="IMAGE",
                enabled=False,
                verification_status="VERIFIED",
                capability_snapshot={
                    "media_type": "IMAGE",
                    "output_formats": ["png"],
                    "size_options": [size_opt],
                },
                pricing_status="UNPRICED",
            )
            unverified_model = MediaProviderModel(
                id=uuid4(),
                provider_key="ark",
                model_key=f"unverified-img-{uuid4().hex[:8]}",
                provider_model_key="unverified-img",
                display_name="未验证图片模型",
                media_type="IMAGE",
                enabled=True,
                verification_status="UNVERIFIED",
                capability_snapshot={
                    "media_type": "IMAGE",
                    "output_formats": ["png"],
                    "size_options": [size_opt],
                },
                pricing_status="UNPRICED",
            )
            video_model = await db_session.scalar(
                select(MediaProviderModel).where(MediaProviderModel.media_type == "VIDEO").limit(1)
            )
            db_session.add_all([disabled_model, unverified_model])
            await db_session.commit()
            disabled_id, unverified_id = str(disabled_model.id), str(unverified_model.id)
            video_id = str(video_model.id) if video_model is not None else None

        for label, mid, expected_code in [
            ("disabled", disabled_id, "MEDIA_MODEL_NOT_AVAILABLE"),
            ("unverified", unverified_id, "MEDIA_MODEL_NOT_AVAILABLE"),
        ]:
            resp = await client.post(
                f"/api/v1/projects/{project_id}/media/context-image-generation/jobs",
                headers={"Idempotency-Key": f"b4-model-{label}"},
                json={**valid_payload, "model_id": mid},
            )
            assert resp.status_code == 409 and resp.json()["error"]["code"] == expected_code

        if video_id is not None:
            vresp = await client.post(
                f"/api/v1/projects/{project_id}/media/context-image-generation/jobs",
                headers={"Idempotency-Key": "b4-model-video"},
                json={**valid_payload, "model_id": video_id},
            )
            assert vresp.status_code == 409
            assert vresp.json()["error"]["code"] == "MEDIA_MODEL_NOT_IMAGE"

        # 6. Create + Idempotent repeat (zero duplicate Prompt/Task/Job)
        created_1 = await client.post(
            f"/api/v1/projects/{project_id}/media/context-image-generation/jobs",
            headers={"Idempotency-Key": "b4-ok-001"},
            json=valid_payload,
        )
        assert created_1.status_code == 201, created_1.text
        job_id = created_1.json()["id"]

        created_2 = await client.post(
            f"/api/v1/projects/{project_id}/media/context-image-generation/jobs",
            headers={"Idempotency-Key": "b4-ok-001"},
            json=valid_payload,
        )
        assert created_2.status_code == 201 and created_2.json()["id"] == job_id

        reused = await client.post(
            f"/api/v1/projects/{project_id}/media/context-image-generation/jobs",
            headers={"Idempotency-Key": "b4-ok-001"},
            json={**valid_payload, "goal": "不同目标"},
        )
        assert reused.status_code == 409
        assert reused.json()["error"]["code"] == "IDEMPOTENCY_KEY_REUSED"

        # 7. Execute queued job via stand-in provider and verify Output + Usage.
        worker = ProductionWorker(
            database=database,
            settings=settings,
            image_provider=StandInImageProvider(size_opt["width"], size_opt["height"]),
            image_downloader=StandInDownloader(_png(size_opt["width"], size_opt["height"])),
        )
        processed = await worker.run_once()
        assert processed is True

        job_detail = await client.get(
            f"/api/v1/projects/{project_id}/media/context-image-generation/jobs/{job_id}"
        )
        assert job_detail.status_code == 200, job_detail.text
        detail_json = job_detail.json()
        assert detail_json["status"] == "SUCCEEDED", (
            detail_json["status"],
            detail_json.get("error_code"),
            detail_json.get("error_summary"),
        )
        assert len(detail_json["outputs"]) == 1
        assert len(detail_json["usage"]) == 1
        output_id = detail_json["outputs"][0]["id"]

        # 8. Adoption with wrong expected_target_version_id -> 409 TARGET_VERSION_CONFLICT
        conflict_adopt = await client.post(
            f"/api/v1/projects/{project_id}/media/context-image-generation/jobs/{job_id}/outputs/{output_id}/adopt",
            headers={"Idempotency-Key": "b4-adopt-conflict"},
            json={
                "adoption_role": "CHARACTER_CONCEPT",
                "expected_target_version_id": proj_a["asset_v1_id"],  # stale v1
            },
        )
        assert conflict_adopt.status_code == 409
        assert conflict_adopt.json()["error"]["code"] == "TARGET_VERSION_CONFLICT"

        # 9. Locked approved version cannot be overwritten -> 409 CONTENT_LOCKED
        review_resp = await client.post(
            f"/api/v1/projects/{project_id}/reviews",
            json={
                "target_type": "ASSET_VERSION",
                "target_id": proj_a["asset_id"],
                "target_version_id": asset_v2_id,
                "review_type": "ASSET",
                "decision": "APPROVED",
                "reviewer_ref": "reviewer",
                "reviewer_role": "DIRECTOR",
            },
        )
        assert review_resp.status_code == 201, review_resp.text
        lock_resp = await client.post(
            f"/api/v1/reviews/{review_resp.json()['id']}/lock",
            params={"project_id": project_id},
            json={"locked_by": "reviewer", "reason": "测试审核锁定"},
        )
        assert lock_resp.status_code == 201, lock_resp.text
        lock_id = lock_resp.json()["id"]

        locked_adopt = await client.post(
            f"/api/v1/projects/{project_id}/media/context-image-generation/jobs/{job_id}/outputs/{output_id}/adopt",
            headers={"Idempotency-Key": "b4-adopt-locked"},
            json={
                "adoption_role": "CHARACTER_CONCEPT",
                "expected_target_version_id": asset_v2_id,
            },
        )
        assert locked_adopt.status_code == 409
        assert locked_adopt.json()["error"]["code"] == "CONTENT_LOCKED"

        # Unlock version and adopt idempotently
        release_resp = await client.post(
            f"/api/v1/version-locks/{lock_id}/release",
            params={"project_id": project_id},
            json={"locked_by": "reviewer", "reason": "测试解除锁定"},
        )
        assert release_resp.status_code == 200, release_resp.text

        adopt_1 = await client.post(
            f"/api/v1/projects/{project_id}/media/context-image-generation/jobs/{job_id}/outputs/{output_id}/adopt",
            headers={"Idempotency-Key": "b4-adopt-001"},
            json={
                "adoption_role": "CHARACTER_CONCEPT",
                "expected_target_version_id": asset_v2_id,
                "note": "采用为苏晚正式定妆图",
            },
        )
        assert adopt_1.status_code == 201, adopt_1.text
        adopt_data = adopt_1.json()
        assert adopt_data["status"] == "ADOPTED"
        assert adopt_data["asset_media_binding_id"] is not None

        # Idempotent repeat returns same adoption ID and zero duplicate AssetMediaBinding
        adopt_2 = await client.post(
            f"/api/v1/projects/{project_id}/media/context-image-generation/jobs/{job_id}/outputs/{output_id}/adopt",
            headers={"Idempotency-Key": "b4-adopt-001"},
            json={
                "adoption_role": "CHARACTER_CONCEPT",
                "expected_target_version_id": asset_v2_id,
                "note": "采用为苏晚正式定妆图",
            },
        )
        assert adopt_2.status_code == 201 and adopt_2.json()["id"] == adopt_data["id"]

        # Verify persisted relation readable via adoptions API & AssetMediaBinding table
        adoptions_list = await client.get(
            f"/api/v1/projects/{project_id}/media/context-image-generation/adoptions",
            params={"target_type": "ASSET", "target_id": proj_a["asset_id"], "status": "ADOPTED"},
        )
        assert adoptions_list.status_code == 200
        assert adoptions_list.json()["total"] == 1
        assert adoptions_list.json()["items"][0]["id"] == adopt_data["id"]

        async with database.session_factory() as db_session:
            pid = UUID(project_id)
            assert (
                await db_session.scalar(
                    select(func.count())
                    .select_from(AssetMediaBinding)
                    .where(
                        AssetMediaBinding.project_id == pid,
                        AssetMediaBinding.asset_version_id == UUID(asset_v2_id),
                        AssetMediaBinding.role == "character_concept",
                    )
                )
            ) == 1
            assert (
                await db_session.scalar(
                    select(func.count())
                    .select_from(MediaCandidateAdoption)
                    .where(MediaCandidateAdoption.project_id == pid)
                )
            ) == 1

        # 10. Reject another role on same output -> persisted as REJECTED without mutating asset
        reject_resp = await client.post(
            f"/api/v1/projects/{project_id}/media/context-image-generation/jobs/{job_id}/outputs/{output_id}/reject",
            headers={"Idempotency-Key": "b4-reject-001"},
            json={"adoption_role": "CHARACTER_TURNAROUND", "reason": "角度不符合三视图要求"},
        )
        assert reject_resp.status_code == 201
        assert reject_resp.json()["status"] == "REJECTED"


@pytest.mark.integration
@pytest.mark.skipif(not os.getenv("TEST_DATABASE_URL"), reason="TEST_DATABASE_URL missing")
async def test_scene_storyboard_and_shot_candidate_adoptions_are_persisted(
    tmp_path: Path,
) -> None:
    settings = _settings(tmp_path)
    async with context_image_client(settings) as (client, database):
        target = await _create_project_with_storyboard_targets(
            client,
            "4B 场景分镜镜头采用关系",
        )
        project_id = target["project_id"]
        capability = (
            await client.get(
                f"/api/v1/projects/{project_id}/media/context-image-generation/capability"
            )
        ).json()
        default_model = next(
            model for model in capability["models"] if model["id"] == capability["default_model_id"]
        )
        size_option = default_model["capability_snapshot"]["size_options"][0]
        provider = StandInImageProvider(size_option["width"], size_option["height"])
        worker = ProductionWorker(
            database=database,
            settings=settings,
            image_provider=provider,
            image_downloader=StandInDownloader(_png(size_option["width"], size_option["height"])),
        )

        cases = [
            (
                "SCENE",
                "scene_id",
                "scene_version_id",
                "SCENE_ATMOSPHERE",
                "SCENE_REFERENCE",
            ),
            (
                "STORYBOARD",
                "storyboard_id",
                "storyboard_version_id",
                "STORYBOARD_STILL",
                "STORYBOARD_STILL",
            ),
            (
                "SHOT",
                "shot_id",
                "shot_version_id",
                "SHOT_FIRST_FRAME",
                "SHOT_FIRST_FRAME",
            ),
        ]
        for index, (target_type, target_key, version_key, purpose, adoption_role) in enumerate(
            cases
        ):
            payload = {
                "target_type": target_type,
                "target_id": target[target_key],
                "target_version_id": target[version_key],
                "purpose": purpose,
                "goal": f"生成{target_type}候选图",
                "width": size_option["width"],
                "height": size_option["height"],
                "count": 1,
                "quality": "STANDARD",
                "output_format": "png",
                "model_id": capability["default_model_id"],
                "references": [{"media_id": target["media_id"], "usage": "SCENE"}],
            }
            created = await client.post(
                f"/api/v1/projects/{project_id}/media/context-image-generation/jobs",
                headers={"Idempotency-Key": f"b4-target-{index}"},
                json=payload,
            )
            assert created.status_code == 201, created.text
            job_id = created.json()["id"]
            assert await worker.run_once() is True

            detail = await client.get(
                f"/api/v1/projects/{project_id}/media/context-image-generation/jobs/{job_id}"
            )
            assert detail.status_code == 200, detail.text
            output_id = detail.json()["outputs"][0]["id"]

            mismatch = await client.post(
                f"/api/v1/projects/{project_id}/media/context-image-generation/"
                f"jobs/{job_id}/outputs/{output_id}/reject",
                headers={"Idempotency-Key": f"b4-target-mismatch-{index}"},
                json={
                    "adoption_role": "CHARACTER_CONCEPT",
                    "reason": "错误用途必须被拒",
                },
            )
            assert mismatch.status_code == 422, mismatch.text
            assert mismatch.json()["error"]["code"] == "ADOPTION_ROLE_MISMATCH"

            adopted = await client.post(
                f"/api/v1/projects/{project_id}/media/context-image-generation/"
                f"jobs/{job_id}/outputs/{output_id}/adopt",
                headers={"Idempotency-Key": f"b4-target-adopt-{index}"},
                json={
                    "adoption_role": adoption_role,
                    "expected_target_version_id": target[version_key],
                    "note": f"{target_type} 正式采用",
                },
            )
            assert adopted.status_code == 201, adopted.text
            assert adopted.json()["target_type"] == target_type
            assert adopted.json()["target_version_id"] == target[version_key]

        persisted = await client.get(
            f"/api/v1/projects/{project_id}/media/context-image-generation/adoptions",
            params={"status": "ADOPTED"},
        )
        assert persisted.status_code == 200, persisted.text
        assert persisted.json()["total"] == 3
        assert {row["target_type"] for row in persisted.json()["items"]} == {
            "SCENE",
            "STORYBOARD",
            "SHOT",
        }

        async with database.session_factory() as db_session:
            assert (
                await db_session.scalar(
                    select(func.count())
                    .select_from(MediaCandidateAdoption)
                    .where(
                        MediaCandidateAdoption.project_id == UUID(project_id),
                        MediaCandidateAdoption.status == "ADOPTED",
                    )
                )
            ) == 3


@pytest.mark.integration
@pytest.mark.skipif(not os.getenv("TEST_DATABASE_URL"), reason="TEST_DATABASE_URL missing")
async def test_context_image_transaction_failure_leaves_zero_orphans(tmp_path: Path) -> None:
    settings = _settings(tmp_path)
    settings.media_max_active_jobs_per_project = 0
    async with context_image_client(settings) as (client, database):
        proj = await _create_project_with_character_and_media(client, "4B 事务回滚项目")
        project_id = proj["project_id"]

        cap = (
            await client.get(
                f"/api/v1/projects/{project_id}/media/context-image-generation/capability"
            )
        ).json()
        default_model = next(m for m in cap["models"] if m["id"] == cap["default_model_id"])
        size_opt = default_model["capability_snapshot"]["size_options"][0]

        failed = await client.post(
            f"/api/v1/projects/{project_id}/media/context-image-generation/jobs",
            headers={"Idempotency-Key": "b4-rollback-001"},
            json={
                "target_type": "ASSET",
                "target_id": proj["asset_id"],
                "target_version_id": proj["asset_v1_id"],
                "purpose": "CHARACTER_CONCEPT",
                "goal": "触发并发上限，验证事务回滚无孤立记录",
                "width": size_opt["width"],
                "height": size_opt["height"],
                "count": 1,
                "quality": "STANDARD",
                "output_format": "png",
                "model_id": cap["default_model_id"],
                "references": [{"media_id": proj["media_id"], "usage": "CHARACTER"}],
            },
        )
        assert failed.status_code == 429
        assert failed.json()["error"]["code"] == "MEDIA_PROJECT_CONCURRENCY_LIMIT"

        async with database.session_factory() as db_session:
            pid = UUID(project_id)
            for model in (
                Prompt,
                PromptVersion,
                PromptReferenceSlot,
                ProductionTask,
                MediaGenerationJob,
            ):
                count = await db_session.scalar(
                    select(func.count()).select_from(model).where(model.project_id == pid)
                )
                assert count == 0
