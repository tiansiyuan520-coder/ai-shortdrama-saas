import asyncio
import os
from collections.abc import AsyncIterator
from contextlib import asynccontextmanager
from pathlib import Path
from uuid import uuid4

import pytest
from httpx import ASGITransport, AsyncClient
from sqlalchemy import select

from app.application.authorization import authorize_project_for_user
from app.core.config import Settings
from app.core.errors import ApiError
from app.infrastructure.completeness_models import (
    OrganizationMembership,
    ProjectMembership,
)
from app.infrastructure.database import Database
from app.infrastructure.database_models import Project
from app.infrastructure.structured_extraction import StructuredExtractionResult
from app.main import create_app
from app.schemas.completeness import (
    StructuredScriptRewriteOutput,
    StructuredScriptRewritePatch,
)

pytestmark = pytest.mark.integration


class NoopCache:
    async def check(self) -> float:
        return 1.0

    async def aclose(self) -> None:
        return None


@asynccontextmanager
async def app_client(settings: Settings) -> AsyncIterator[AsyncClient]:
    database = Database(settings)
    app = create_app(settings=settings, database=database, cache=NoopCache())  # type: ignore[arg-type]
    async with app.router.lifespan_context(app):
        async with AsyncClient(
            transport=ASGITransport(app=app),
            base_url="http://completeness",
            timeout=30,
        ) as client:
            yield client


def settings_for(tmp_path: Path, **overrides: object) -> Settings:
    return Settings(
        environment="test",
        database_url=os.environ["TEST_DATABASE_URL"],
        database_pool_size=4,
        media_root=str(tmp_path / "media"),
        **overrides,
    )


async def create_game_project(
    client: AsyncClient, production_type: str, *, actor: str = "development-user"
) -> dict:
    response = await client.post(
        "/api/v1/projects",
        headers={"X-Actor-Ref": actor},
        json={
            "name": f"{production_type} 完整性项目",
            "content_mode": "drama",
            "planned_episode_count": 1,
            "production_type": production_type,
        },
    )
    assert response.status_code == 201, response.text
    return response.json()


async def create_rewrite_source(
    client: AsyncClient,
    project_id: str,
) -> tuple[dict, dict, dict, dict]:
    script_response = await client.post(
        f"/api/v1/projects/{project_id}/scripts",
        json={
            "title": "局部重写源",
            "description": "",
            "content": "林夏：门外有人。",
            "status": "draft",
        },
    )
    assert script_response.status_code == 201, script_response.text
    script = script_response.json()
    episode_response = await client.post(
        f"/api/v1/projects/{project_id}/episodes",
        json={
            "script_id": script["id"],
            "title": "第一集",
            "summary": "",
            "content": "林夏：门外有人。",
            "duration_seconds": 90,
            "status": "draft",
        },
    )
    assert episode_response.status_code == 201, episode_response.text
    episode = episode_response.json()
    character_response = await client.post(
        f"/api/v1/projects/{project_id}/assets",
        json={"asset_type": "character", "name": "林夏"},
    )
    assert character_response.status_code == 201, character_response.text
    character = character_response.json()
    structured_response = await client.post(
        f"/api/v1/episodes/{episode['id']}/structured-script/versions",
        params={"project_id": project_id},
        json={
            "format_tier": "STRUCTURED",
            "legacy_script_id": script["id"],
            "legacy_script_revision_no": 1,
            "schema_version": 1,
            "make_current": True,
            "base_revision": 1,
            "expected_current_version_id": None,
            "scenes": [
                {
                    "scene_key": str(uuid4()),
                    "scene_order": 0,
                    "heading": "内景 - 走廊",
                    "location_text": "走廊",
                    "interior_exterior": "INTERIOR",
                    "time_text": "夜",
                    "blocks": [
                        {
                            "block_key": str(uuid4()),
                            "block_order": 0,
                            "block_type": "DIALOGUE",
                            "text": "林夏：门外有人。",
                            "lines": [
                                {
                                    "line_key": str(uuid4()),
                                    "line_order": 0,
                                    "line_type": "DIALOGUE",
                                    "speaker_asset_id": character["id"],
                                    "text": "门外有人。",
                                }
                            ],
                        }
                    ],
                }
            ],
        },
    )
    assert structured_response.status_code == 201, structured_response.text
    return script, episode, character, structured_response.json()


class RewriteExtractor:
    def __init__(self) -> None:
        self.calls = 0

    async def rewrite_structured_script(
        self,
        payload: dict[str, object],
    ) -> StructuredExtractionResult:
        self.calls += 1
        allowed = payload["allowed_lines"]
        assert isinstance(allowed, list)
        line = allowed[0]
        assert isinstance(line, dict)
        output = StructuredScriptRewriteOutput(
            summary="保留事实，让台词更克制。",
            patches=[
                StructuredScriptRewritePatch(
                    target_line_id=str(line["target_line_id"]),
                    text="外面像是有人。",
                )
            ],
        )
        return StructuredExtractionResult(
            output=output,
            model_name="fake-deepseek-rewrite",
            input_tokens=120,
            output_tokens=34,
            duration_ms=12,
        )


class OutOfScopeRewriteExtractor:
    async def rewrite_structured_script(
        self,
        _payload: dict[str, object],
    ) -> StructuredExtractionResult:
        output = StructuredScriptRewriteOutput(
            summary="越界模型输出",
            patches=[
                StructuredScriptRewritePatch(
                    target_line_id=str(uuid4()),
                    text="不允许写入的台词",
                )
            ],
        )
        return StructuredExtractionResult(
            output=output,
            model_name="fake-out-of-scope",
            input_tokens=80,
            output_tokens=20,
            duration_ms=8,
        )


def test_rewrite_output_allows_scene_heading_only_but_requires_a_change() -> None:
    heading_only = StructuredScriptRewriteOutput(
        summary="调整场景标题",
        scene_heading="内景 - 走廊（清晨）",
        patches=[],
    )
    assert heading_only.scene_heading == "内景 - 走廊（清晨）"
    with pytest.raises(ValueError, match="至少需要"):
        StructuredScriptRewriteOutput(summary="空输出", patches=[])


@pytest.mark.skipif(
    not os.getenv("TEST_DATABASE_URL"),
    reason="TEST_DATABASE_URL is not configured",
)
async def test_project_creation_conversion_and_access_isolation(tmp_path: Path) -> None:
    async with app_client(settings_for(tmp_path)) as client:
        for production_type, capability in (
            ("LIVE_ACTION", "READY"),
            ("ANIME_2D", "READY"),
            ("MOTION_COMIC", "READY"),
            ("ANIME_3D", "SCHEMA_ONLY"),
        ):
            project = await create_game_project(client, production_type)
            assert project["production_type"] == production_type
            assert project["capability_status"] == capability
            profile = await client.get(
                f"/api/v1/projects/{project['id']}/production-profile",
                headers={"X-Actor-Ref": "development-user"},
            )
            assert profile.status_code == 200
            assert profile.json()["production_type"] == production_type

        project = await create_game_project(client, "LIVE_ACTION")
        preview = await client.get(
            f"/api/v1/projects/{project['id']}/production-type-conversion-preview",
            params={"target_type": "ANIME_2D"},
        )
        assert preview.status_code == 200
        assert preview.json()["blocked"] is False
        converted = await client.post(
            f"/api/v1/projects/{project['id']}/production-type-conversion",
            json={
                "target_type": "ANIME_2D",
                "base_revision": preview.json()["profile_revision"],
                "expected_current_type": "LIVE_ACTION",
                "preview_digest": preview.json()["preview_digest"],
                "confirm": True,
            },
        )
        assert converted.status_code == 200, converted.text
        assert converted.json()["to_type"] == "ANIME_2D"

        await client.post(
            f"/api/v1/projects/{project['id']}/assets",
            json={"asset_type": "character", "name": "林夏"},
        )
        blocked = await client.get(
            f"/api/v1/projects/{project['id']}/production-type-conversion-preview",
            params={"target_type": "MOTION_COMIC"},
        )
        assert blocked.json()["blocked"] is True

        denied = await client.get(
            f"/api/v1/projects/{project['id']}",
            headers={"X-Actor-Ref": "uninvited-user"},
        )
        assert denied.status_code == 403
        denied_parse = await client.post(
            f"/api/v1/projects/{project['id']}/script-parse-drafts/generate",
            headers={
                "X-Actor-Ref": "uninvited-user",
                "Idempotency-Key": "denied-parse-model-call",
            },
            json={"episode_id": project["id"]},
        )
        assert denied_parse.status_code == 403
        denied_continuity = await client.post(
            f"/api/v1/projects/{project['id']}/continuity-scan-drafts/generate",
            params={"episode_id": project["id"]},
            headers={
                "X-Actor-Ref": "uninvited-user",
                "Idempotency-Key": "denied-continuity-model-call",
            },
        )
        assert denied_continuity.status_code == 403
        member = await client.post(
            f"/api/v1/projects/{project['id']}/memberships",
            json={"user_ref": "reviewer-user", "role": "REVIEWER"},
        )
        assert member.status_code == 201, member.text
        duplicate_member = await client.post(
            f"/api/v1/projects/{project['id']}/memberships",
            json={"user_ref": "reviewer-user", "role": "VIEWER"},
        )
        assert duplicate_member.status_code == 409
        assert duplicate_member.json()["error"]["code"] == "PROJECT_MEMBERSHIP_EXISTS"


@pytest.mark.skipif(
    not os.getenv("TEST_DATABASE_URL"),
    reason="TEST_DATABASE_URL is not configured",
)
async def test_production_mode_rejects_anonymous_api(tmp_path: Path) -> None:
    settings = settings_for(tmp_path)
    settings.environment = "production"
    async with app_client(settings) as client:
        response = await client.get("/api/v1/projects")
        assert response.status_code == 401
        assert response.json()["error"]["code"] == "AUTHENTICATION_REQUIRED"
        forged = await client.get(
            "/api/v1/projects",
            headers={"X-Actor-Ref": "forged-production-owner"},
        )
        assert forged.status_code == 401
        assert forged.json()["error"]["code"] == "AUTHENTICATION_REQUIRED"


@pytest.mark.skipif(
    not os.getenv("TEST_DATABASE_URL"),
    reason="TEST_DATABASE_URL is not configured",
)
async def test_script_parse_draft_confirm_and_prompt_adapters(tmp_path: Path) -> None:
    async with app_client(settings_for(tmp_path)) as client:
        project = await create_game_project(client, "LIVE_ACTION")
        project_id = project["id"]
        script = await client.post(
            f"/api/v1/projects/{project_id}/scripts",
            json={
                "title": "解析测试",
                "description": "",
                "content": "雨夜，林夏进入档案室。\n林夏：这是谁的卷宗？",
                "status": "draft",
            },
        )
        assert script.status_code == 201, script.text
        episode = await client.post(
            f"/api/v1/projects/{project_id}/episodes",
            json={
                "script_id": script.json()["id"],
                "title": "第一集",
                "summary": "",
                "content": "雨夜，林夏进入档案室。\n林夏：这是谁的卷宗？",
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
        draft = await client.post(
            f"/api/v1/projects/{project_id}/script-parse-drafts",
            headers={"Idempotency-Key": "parse-draft-001"},
            json={
                "episode_id": episode.json()["id"],
                "script_revision_no": 1,
                "scenes": [
                    {
                        "heading": "档案室",
                        "location_text": "档案室",
                        "interior_exterior": "INTERIOR",
                        "time_text": "夜",
                        "source_excerpt": "雨夜，林夏进入档案室。",
                        "blocks": [
                            {
                                "block_type": "DIALOGUE",
                                "text": "林夏：这是谁的卷宗？",
                                "source_excerpt": "林夏：这是谁的卷宗？",
                                "lines": [
                                    {
                                        "line_type": "DIALOGUE",
                                        "speaker_name_hint": "林夏",
                                        "text": "这是谁的卷宗？",
                                        "source_excerpt": "林夏：这是谁的卷宗？",
                                    }
                                ],
                            }
                        ],
                    }
                ],
                "candidates": [{"candidate_type": "CHARACTER", "name_hint": "林夏"}],
            },
        )
        assert draft.status_code == 201, draft.text
        assert draft.json()["status"] == "DRAFT"
        reused_key = await client.post(
            f"/api/v1/projects/{project_id}/script-parse-drafts",
            headers={"Idempotency-Key": "parse-draft-001"},
            json={
                "episode_id": episode.json()["id"],
                "script_revision_no": 1,
                "scenes": [
                    {
                        "heading": "档案室",
                        "source_excerpt": "雨夜，林夏进入档案室。",
                        "blocks": [
                            {
                                "block_type": "ACTION",
                                "text": "林夏进入档案室。",
                                "source_excerpt": "林夏进入档案室。",
                                "lines": [
                                    {
                                        "line_type": "ACTION",
                                        "text": "林夏进入档案室。",
                                        "source_excerpt": "林夏进入档案室。",
                                    }
                                ],
                            }
                        ],
                    }
                ],
                "candidates": [],
            },
        )
        assert reused_key.status_code == 409
        assert reused_key.json()["error"]["code"] == "IDEMPOTENCY_KEY_REUSED"
        forged_candidate = await client.post(
            f"/api/v1/projects/{project_id}/script-parse-drafts",
            headers={"Idempotency-Key": "forged-candidate-001"},
            json={
                "episode_id": episode.json()["id"],
                "script_revision_no": 1,
                "scenes": [
                    {
                        "heading": "档案室",
                        "source_excerpt": "雨夜，林夏进入档案室。",
                        "blocks": [
                            {
                                "block_type": "ACTION",
                                "text": "林夏进入档案室。",
                                "source_excerpt": "林夏进入档案室。",
                                "lines": [
                                    {
                                        "line_type": "ACTION",
                                        "text": "林夏进入档案室。",
                                        "source_excerpt": "林夏进入档案室。",
                                    }
                                ],
                            }
                        ],
                    }
                ],
                "candidates": [
                    {
                        "candidate_type": "CHARACTER",
                        "name_hint": "林夏",
                        "matched_asset_id": project_id,
                        "unresolved": False,
                    }
                ],
            },
        )
        assert forged_candidate.status_code == 422
        assert forged_candidate.json()["error"]["code"] == "PARSE_DRAFT_ASSET_SCOPE_INVALID"
        confirmed = await client.post(
            f"/api/v1/projects/{project_id}/script-parse-drafts/{draft.json()['id']}/confirm",
            json={"base_revision": 1, "expected_current_version_id": None},
        )
        assert confirmed.status_code == 200, confirmed.text
        repeated_confirm = await client.post(
            f"/api/v1/projects/{project_id}/script-parse-drafts/{draft.json()['id']}/confirm",
            json={"base_revision": 1, "expected_current_version_id": None},
        )
        assert repeated_confirm.status_code == 409
        assert repeated_confirm.json()["error"]["code"] == "PARSE_DRAFT_NOT_EDITABLE"
        assert (
            confirmed.json()["scenes"][0]["blocks"][0]["lines"][0]["speaker_asset_id"]
            == (character.json()["id"])
        )
        adapters = await client.get("/api/v1/prompt-adapters")
        assert adapters.status_code == 200
        assert {item["production_type"] for item in adapters.json()} == {
            "LIVE_ACTION",
            "ANIME_2D",
            "MOTION_COMIC",
        }
        prompt = await client.post(
            f"/api/v1/projects/{project_id}/prompts",
            json={
                "name": "适配器测试",
                "purpose": "SHOT_IMAGE",
                "target_type": "ASSET",
                "target_id": character.json()["id"],
            },
        )
        assert prompt.status_code == 201, prompt.text
        version = await client.post(
            f"/api/v1/prompts/{prompt.json()['id']}/versions",
            params={"project_id": project_id},
            json={
                "instruction": "真人角色参考",
                "negative_prompt": "",
                "adapter_key": "live-action-image-v1",
                "adapter_version": 1,
                "generation_purpose": "IMAGE",
                "references": [
                    {
                        "slot_key": "character",
                        "role": "CHARACTER",
                        "source_type": "ASSET_VERSION",
                        "source_id": character.json()["id"],
                        "source_version_id": character.json()["current_version_id"],
                        "required": True,
                        "ordinal": 0,
                    }
                ],
                "constraints": [],
                "make_current": True,
                "base_revision": 1,
                "expected_current_version_id": None,
            },
        )
        assert version.status_code == 201, version.text
        assert version.json()["adapter_key"] == "live-action-image-v1"
        invalid_adapter = await client.post(
            f"/api/v1/prompts/{prompt.json()['id']}/versions",
            params={"project_id": project_id},
            json={
                "instruction": "错误适配器",
                "negative_prompt": "",
                "adapter_key": "anime-2d-image-v1",
                "adapter_version": 1,
                "generation_purpose": "IMAGE",
                "references": [
                    {
                        "slot_key": "character",
                        "role": "CHARACTER",
                        "source_type": "ASSET_VERSION",
                        "source_id": character.json()["id"],
                        "source_version_id": character.json()["current_version_id"],
                        "required": True,
                        "ordinal": 0,
                    }
                ],
                "constraints": [],
                "make_current": False,
            },
        )
        assert invalid_adapter.status_code == 422
        assert invalid_adapter.json()["error"]["code"] == "PROMPT_ADAPTER_TYPE_MISMATCH"
        invalid_task_ref = await client.post(
            f"/api/v1/prompts/{prompt.json()['id']}/versions",
            params={"project_id": project_id},
            json={
                "instruction": "跨项目任务引用",
                "negative_prompt": "",
                "adapter_key": "live-action-image-v1",
                "adapter_version": 1,
                "generation_purpose": "IMAGE",
                "generation_task_ref": project_id,
                "references": [],
                "constraints": [],
                "make_current": False,
            },
        )
        assert invalid_task_ref.status_code == 404
        assert invalid_task_ref.json()["error"]["code"] == "GENERATION_TASK_NOT_FOUND"


@pytest.mark.skipif(
    not os.getenv("TEST_DATABASE_URL"),
    reason="TEST_DATABASE_URL is not configured",
)
async def test_membership_chain_cross_org_disabled_and_worker_authorization(
    tmp_path: Path,
) -> None:
    async with app_client(settings_for(tmp_path)) as client:
        suffix = uuid4().hex[:8]
        owner_actor = f"new-org-owner-{suffix}"
        disabled_member_actor = f"disabled-member-{suffix}"
        cross_org_actor = f"cross-org-user-{suffix}"
        new_owner_project = await create_game_project(
            client,
            "LIVE_ACTION",
            actor=owner_actor,
        )
        database: Database = client._transport.app.state.database  # type: ignore[attr-defined]
        async with database.session_factory() as session:
            owner_project_row = await session.scalar(
                select(Project).where(Project.id == new_owner_project["id"])
            )
            assert owner_project_row is not None
            organization_membership = await session.scalar(
                select(OrganizationMembership).where(
                    OrganizationMembership.organization_id == owner_project_row.organization_id,
                    OrganizationMembership.user_ref == owner_actor,
                )
            )
            project_membership = await session.scalar(
                select(ProjectMembership).where(
                    ProjectMembership.project_id == new_owner_project["id"],
                    ProjectMembership.user_ref == owner_actor,
                    ProjectMembership.status == "ACTIVE",
                )
            )
            assert organization_membership is not None
            assert organization_membership.role == "OWNER"
            assert project_membership is not None
            assert project_membership.role == "OWNER"
            session.add(
                OrganizationMembership(
                    organization_id=owner_project_row.organization_id,
                    user_ref=disabled_member_actor,
                    role="VIEWER",
                    status="DISABLED",
                )
            )
            await session.commit()

        add_disabled_member = await client.post(
            f"/api/v1/projects/{new_owner_project['id']}/memberships",
            headers={"X-Actor-Ref": owner_actor},
            json={"user_ref": disabled_member_actor, "role": "VIEWER"},
        )
        assert add_disabled_member.status_code == 403
        assert add_disabled_member.json()["error"]["code"] == "ORGANIZATION_MEMBERSHIP_DISABLED"

        other_org = uuid4()
        async with database.session_factory() as session:
            other_project = Project(
                organization_id=other_org,
                name="跨组织隔离项目",
                project_type="drama",
            )
            session.add(other_project)
            await session.flush()
            session.add_all(
                [
                    OrganizationMembership(
                        organization_id=other_org,
                        user_ref=cross_org_actor,
                        role="OWNER",
                        status="ACTIVE",
                    ),
                    ProjectMembership(
                        organization_id=other_org,
                        project_id=other_project.id,
                        user_ref=cross_org_actor,
                        role="OWNER",
                        status="ACTIVE",
                    ),
                ]
            )
            await session.commit()
            other_project_id = other_project.id

        cross_headers = {"X-Actor-Ref": cross_org_actor}
        cross_get = await client.get(
            f"/api/v1/projects/{other_project_id}",
            headers=cross_headers,
        )
        assert cross_get.status_code == 200, cross_get.text
        assert cross_get.json()["id"] == str(other_project_id)
        cross_list = await client.get("/api/v1/projects", headers=cross_headers)
        assert cross_list.status_code == 200, cross_list.text
        assert str(other_project_id) in {item["id"] for item in cross_list.json()["items"]}
        default_org_owner_denied = await client.get(
            f"/api/v1/projects/{other_project_id}",
            headers={"X-Actor-Ref": owner_actor},
        )
        assert default_org_owner_denied.status_code == 403
        assert default_org_owner_denied.json()["error"]["code"] == "PROJECT_ACCESS_DENIED"

        async with database.session_factory() as session:
            organization_membership = await session.scalar(
                select(OrganizationMembership).where(
                    OrganizationMembership.organization_id == other_org,
                    OrganizationMembership.user_ref == cross_org_actor,
                )
            )
            assert organization_membership is not None
            organization_membership.status = "DISABLED"
            await session.commit()
        disabled_org_get = await client.get(
            f"/api/v1/projects/{other_project_id}",
            headers=cross_headers,
        )
        assert disabled_org_get.status_code == 403
        assert disabled_org_get.json()["error"]["code"] == "ORGANIZATION_MEMBERSHIP_DISABLED"
        disabled_org_list = await client.get("/api/v1/projects", headers=cross_headers)
        assert str(other_project_id) not in {
            item["id"] for item in disabled_org_list.json()["items"]
        }
        async with database.session_factory() as session:
            session.info["environment"] = "test"
            with pytest.raises(ApiError) as blocked:
                await authorize_project_for_user(
                    session,
                    other_project_id,
                    cross_org_actor,
                )
            assert blocked.value.code == "ORGANIZATION_MEMBERSHIP_DISABLED"

        async with database.session_factory() as session:
            organization_membership = await session.scalar(
                select(OrganizationMembership).where(
                    OrganizationMembership.organization_id == other_org,
                    OrganizationMembership.user_ref == cross_org_actor,
                )
            )
            project_membership = await session.scalar(
                select(ProjectMembership).where(
                    ProjectMembership.project_id == other_project_id,
                    ProjectMembership.user_ref == cross_org_actor,
                )
            )
            assert organization_membership is not None
            assert project_membership is not None
            organization_membership.status = "ACTIVE"
            project_membership.status = "DISABLED"
            await session.commit()
        disabled_project_get = await client.get(
            f"/api/v1/projects/{other_project_id}",
            headers=cross_headers,
        )
        assert disabled_project_get.status_code == 403
        assert disabled_project_get.json()["error"]["code"] == "PROJECT_MEMBERSHIP_DISABLED"


@pytest.mark.skipif(
    not os.getenv("TEST_DATABASE_URL"),
    reason="TEST_DATABASE_URL is not configured",
)
async def test_structured_script_rewrite_draft_delivery_and_guards(tmp_path: Path) -> None:
    async with app_client(settings_for(tmp_path)) as client:
        project = await create_game_project(client, "LIVE_ACTION")
        project_id = project["id"]
        script, episode, character, structured_v1 = await create_rewrite_source(
            client,
            project_id,
        )
        extractor = RewriteExtractor()
        client._transport.app.state.structured_extraction = extractor  # type: ignore[attr-defined]
        source_line = structured_v1["scenes"][0]["blocks"][0]["lines"][0]

        prompt = await client.post(
            f"/api/v1/projects/{project_id}/prompts",
            json={
                "name": "重写影响 Prompt",
                "purpose": "SHOT_IMAGE",
                "target_type": "EPISODE",
                "target_id": episode["id"],
            },
        )
        assert prompt.status_code == 201, prompt.text
        prompt_v1 = await client.post(
            f"/api/v1/prompts/{prompt.json()['id']}/versions",
            params={"project_id": project_id},
            json={
                "instruction": "走廊夜景",
                "make_current": True,
                "base_revision": 1,
                "expected_current_version_id": None,
                "references": [
                    {
                        "slot_key": "script",
                        "role": "SOURCE",
                        "source_type": "STRUCTURED_SCRIPT_VERSION",
                        "source_id": structured_v1["structured_script_id"],
                        "source_version_id": structured_v1["id"],
                        "ordinal": 0,
                    }
                ],
            },
        )
        assert prompt_v1.status_code == 201, prompt_v1.text

        artifact_a = await client.post(
            f"/api/v1/projects/{project_id}/artifacts",
            json={
                "name": "剧本产物",
                "artifact_type": "MANIFEST",
                "target_type": "EPISODE",
                "target_id": episode["id"],
            },
        )
        artifact_b = await client.post(
            f"/api/v1/projects/{project_id}/artifacts",
            json={
                "name": "下游产物",
                "artifact_type": "MANIFEST",
                "target_type": "EPISODE",
                "target_id": episode["id"],
            },
        )
        assert artifact_a.status_code == artifact_b.status_code == 201
        artifact_a_version = await client.post(
            f"/api/v1/artifacts/{artifact_a.json()['id']}/versions",
            params={"project_id": project_id},
            json={
                "payload_type": "MANIFEST",
                "payload": {"stage": "script"},
                "inputs": [
                    {
                        "source_type": "STRUCTURED_SCRIPT_VERSION",
                        "source_id": structured_v1["structured_script_id"],
                        "source_version_id": structured_v1["id"],
                        "role": "SCRIPT",
                        "ordinal": 0,
                    }
                ],
                "make_current": True,
                "base_revision": 1,
                "expected_current_version_id": None,
            },
        )
        artifact_b_version = await client.post(
            f"/api/v1/artifacts/{artifact_b.json()['id']}/versions",
            params={"project_id": project_id},
            json={
                "payload_type": "MANIFEST",
                "payload": {"stage": "downstream"},
                "make_current": True,
                "base_revision": 1,
                "expected_current_version_id": None,
            },
        )
        assert artifact_a_version.status_code == artifact_b_version.status_code == 201
        edge = await client.post(
            f"/api/v1/projects/{project_id}/artifact-dependency-edges",
            json={
                "upstream_artifact_version_id": artifact_a_version.json()["id"],
                "downstream_artifact_version_id": artifact_b_version.json()["id"],
                "relation_type": "DERIVED_FROM",
                "ordinal": 0,
            },
        )
        assert edge.status_code == 201, edge.text

        scene = await client.post(
            f"/api/v1/projects/{project_id}/scenes",
            json={"episode_id": episode["id"], "name": "走廊", "scene_order": 0},
        )
        assert scene.status_code == 201, scene.text
        scene_version = await client.post(
            f"/api/v1/projects/{project_id}/scenes/{scene.json()['id']}/versions",
            json={
                "scene_order": 0,
                "title": "门外有人",
                "summary": "林夏听到门外动静",
                "make_current": True,
                "base_revision": 1,
                "expected_current_version_id": None,
            },
        )
        assert scene_version.status_code == 201, scene_version.text
        shot = await client.post(
            f"/api/v1/projects/{project_id}/shots",
            json={
                "episode_id": episode["id"],
                "scene_id": scene.json()["id"],
                "name": "S01 门外有人",
                "shot_order": 0,
            },
        )
        assert shot.status_code == 201, shot.text
        shot_version = await client.post(
            f"/api/v1/projects/{project_id}/shots/{shot.json()['id']}/versions",
            json={
                "visual_action": "林夏看向门口",
                "duration_ms": 1000,
                "script_lines": [
                    {
                        "structured_script_version_id": structured_v1["id"],
                        "script_line_id": source_line["id"],
                        "role": "SOURCE",
                        "ordinal": 0,
                    }
                ],
                "make_current": True,
                "base_revision": 1,
                "expected_current_version_id": None,
            },
        )
        assert shot_version.status_code == 201, shot_version.text

        structured = await client.get(
            f"/api/v1/episodes/{episode['id']}/structured-script",
            params={"project_id": project_id},
        )
        assert structured.status_code == 200, structured.text
        current = structured.json()
        rewrite_payload = {
            "source_version_id": structured_v1["id"],
            "target_type": "DIALOGUE",
            "target_id": source_line["id"],
            "instruction": "让台词更克制，保留有人在外面的判断。",
        }

        async def generate_same_key() -> tuple[int, str]:
            response = await client.post(
                f"/api/v1/projects/{project_id}/structured-script-rewrite-drafts/generate",
                headers={"Idempotency-Key": "rewrite-concurrent-001"},
                json=rewrite_payload,
            )
            assert response.status_code == 201, response.text
            return response.status_code, response.json()["id"]

        first, second = await asyncio.gather(generate_same_key(), generate_same_key())
        assert first == second
        assert extractor.calls == 1
        versions_before_confirm = await client.get(
            f"/api/v1/episodes/{episode['id']}/structured-script/versions",
            params={"project_id": project_id},
        )
        assert versions_before_confirm.status_code == 200
        assert len(versions_before_confirm.json()) == 1
        replay = await client.post(
            f"/api/v1/projects/{project_id}/structured-script-rewrite-drafts/generate",
            headers={"Idempotency-Key": "rewrite-concurrent-001"},
            json={**rewrite_payload, "instruction": "不应接受的不同请求"},
        )
        assert replay.status_code == 409
        assert replay.json()["error"]["code"] == "IDEMPOTENCY_KEY_REUSED"
        assert extractor.calls == 1

        wrong_base = await client.post(
            f"/api/v1/projects/{project_id}/structured-script-rewrite-drafts/{first[1]}/confirm",
            json={
                "base_revision": 1,
                "expected_current_version_id": structured_v1["id"],
            },
        )
        assert wrong_base.status_code == 409
        assert wrong_base.json()["error"]["code"] == "REVISION_CONFLICT"
        confirmed = await client.post(
            f"/api/v1/projects/{project_id}/structured-script-rewrite-drafts/{first[1]}/confirm",
            json={
                "base_revision": current["revision"],
                "expected_current_version_id": structured_v1["id"],
            },
        )
        assert confirmed.status_code == 200, confirmed.text
        assert confirmed.json()["id"] != structured_v1["id"]
        assert confirmed.json()["scenes"][0]["blocks"][0]["lines"][0]["text"] == "外面像是有人。"
        repeated_confirm = await client.post(
            f"/api/v1/projects/{project_id}/structured-script-rewrite-drafts/{first[1]}/confirm",
            json={
                "base_revision": current["revision"] + 1,
                "expected_current_version_id": confirmed.json()["id"],
            },
        )
        assert repeated_confirm.status_code == 409
        assert (
            repeated_confirm.json()["error"]["code"]
            == "STRUCTURED_SCRIPT_REWRITE_DRAFT_NOT_EDITABLE"
        )

        diff = await client.get(
            "/api/v1/structured-script-versions/diff",
            params={
                "project_id": project_id,
                "from_version_id": structured_v1["id"],
                "to_version_id": confirmed.json()["id"],
            },
        )
        assert diff.status_code == 200, diff.text
        assert diff.json()["impact"] == {
            "source_version_id": structured_v1["id"],
            "shots": 1,
            "prompts": 1,
            "artifacts": 1,
            "downstream_artifacts": 1,
        }

        old_source = await client.post(
            f"/api/v1/projects/{project_id}/structured-script-rewrite-drafts/generate",
            headers={"Idempotency-Key": "rewrite-old-source-001"},
            json=rewrite_payload,
        )
        assert old_source.status_code == 409
        assert old_source.json()["error"]["code"] == "REWRITE_SOURCE_NOT_CURRENT"

        invalid_target = await client.post(
            f"/api/v1/projects/{project_id}/structured-script-rewrite-drafts/generate",
            headers={"Idempotency-Key": "rewrite-invalid-target-001"},
            json={
                **rewrite_payload,
                "source_version_id": confirmed.json()["id"],
                "target_id": str(uuid4()),
            },
        )
        assert invalid_target.status_code == 422
        assert invalid_target.json()["error"]["code"] == "REWRITE_TARGET_INVALID"

        other_project = await create_game_project(client, "LIVE_ACTION")
        other_character = await client.post(
            f"/api/v1/projects/{other_project['id']}/assets",
            json={"asset_type": "character", "name": "跨项目角色"},
        )
        assert other_character.status_code == 201
        cross_target = await client.post(
            f"/api/v1/projects/{project_id}/structured-script-rewrite-drafts/generate",
            headers={"Idempotency-Key": "rewrite-cross-target-001"},
            json={
                "source_version_id": confirmed.json()["id"],
                "target_type": "CHARACTER",
                "target_id": other_character.json()["id"],
                "instruction": "跨项目目标必须拒绝",
            },
        )
        assert cross_target.status_code == 422
        assert cross_target.json()["error"]["code"] == "REWRITE_TARGET_INVALID"

        client._transport.app.state.structured_extraction = OutOfScopeRewriteExtractor()  # type: ignore[attr-defined]
        forged_model_target = await client.post(
            f"/api/v1/projects/{project_id}/structured-script-rewrite-drafts/generate",
            headers={"Idempotency-Key": "rewrite-forged-model-target-001"},
            json={
                "source_version_id": confirmed.json()["id"],
                "target_type": "DIALOGUE",
                "target_id": confirmed.json()["scenes"][0]["blocks"][0]["lines"][0]["id"],
                "instruction": "模型不得返回目标范围外的 Line",
            },
        )
        assert forged_model_target.status_code == 422
        assert forged_model_target.json()["error"]["code"] == "REWRITE_TARGET_OUT_OF_SCOPE"
        client._transport.app.state.structured_extraction = extractor  # type: ignore[attr-defined]

        current_after = await client.get(
            f"/api/v1/episodes/{episode['id']}/structured-script",
            params={"project_id": project_id},
        )
        assert current_after.status_code == 200
        current_after = current_after.json()

        review = await client.post(
            f"/api/v1/projects/{project_id}/reviews",
            json={
                "target_type": "STRUCTURED_SCRIPT_VERSION",
                "target_id": confirmed.json()["structured_script_id"],
                "target_version_id": confirmed.json()["id"],
                "review_type": "SCRIPT",
                "decision": "APPROVED",
                "reviewer_ref": "reviewer",
                "reviewer_role": "DIRECTOR",
            },
        )
        assert review.status_code == 201, review.text
        lock = await client.post(
            f"/api/v1/reviews/{review.json()['id']}/lock",
            params={"project_id": project_id},
            json={"locked_by": "director", "reason": "剧本定稿"},
        )
        assert lock.status_code == 201, lock.text
        locked_rewrite = await client.post(
            f"/api/v1/projects/{project_id}/structured-script-rewrite-drafts/generate",
            headers={"Idempotency-Key": "rewrite-locked-001"},
            json={
                "source_version_id": confirmed.json()["id"],
                "target_type": "DIALOGUE",
                "target_id": confirmed.json()["scenes"][0]["blocks"][0]["lines"][0]["id"],
                "instruction": "锁定版本不得生成覆盖草稿",
            },
        )
        assert locked_rewrite.status_code == 409
        assert locked_rewrite.json()["error"]["code"] == "CONTENT_LOCKED"
        released = await client.post(
            f"/api/v1/version-locks/{lock.json()['id']}/release",
            params={"project_id": project_id},
            json={"locked_by": "director", "reason": "需要局部修订"},
        )
        assert released.status_code == 200, released.text

        stale_draft = await client.post(
            f"/api/v1/projects/{project_id}/structured-script-rewrite-drafts/generate",
            headers={"Idempotency-Key": "rewrite-stale-current-001"},
            json={
                "source_version_id": confirmed.json()["id"],
                "target_type": "DIALOGUE",
                "target_id": confirmed.json()["scenes"][0]["blocks"][0]["lines"][0]["id"],
                "instruction": "再克制一些",
            },
        )
        assert stale_draft.status_code == 201, stale_draft.text
        concurrent_version = await client.post(
            f"/api/v1/episodes/{episode['id']}/structured-script/versions",
            params={"project_id": project_id},
            json={
                "format_tier": "STRUCTURED",
                "legacy_script_id": script["id"],
                "legacy_script_revision_no": 1,
                "schema_version": 1,
                "scenes": [
                    {
                        "scene_key": str(uuid4()),
                        "scene_order": 0,
                        "heading": "内景 - 走廊（并发修订）",
                        "blocks": [
                            {
                                "block_key": str(uuid4()),
                                "block_order": 0,
                                "block_type": "ACTION",
                                "text": "林夏靠近门口。",
                                "lines": [
                                    {
                                        "line_key": str(uuid4()),
                                        "line_order": 0,
                                        "line_type": "ACTION",
                                        "text": "林夏靠近门口。",
                                    }
                                ],
                            }
                        ],
                    }
                ],
                "make_current": True,
                "base_revision": current_after["revision"],
                "expected_current_version_id": confirmed.json()["id"],
            },
        )
        assert concurrent_version.status_code == 201, concurrent_version.text
        stale_confirm = await client.post(
            f"/api/v1/projects/{project_id}/structured-script-rewrite-drafts/"
            f"{stale_draft.json()['id']}/confirm",
            json={
                "base_revision": current_after["revision"],
                "expected_current_version_id": confirmed.json()["id"],
            },
        )
        assert stale_confirm.status_code == 409
        assert stale_confirm.json()["error"]["code"] == "REVISION_CONFLICT"
