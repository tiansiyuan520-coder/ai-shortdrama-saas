import os
from collections.abc import AsyncIterator
from contextlib import asynccontextmanager
from pathlib import Path
from uuid import UUID, uuid4

import pytest
from httpx import ASGITransport, AsyncClient
from sqlalchemy import func, select, text
from sqlalchemy.exc import DBAPIError

from app.core.config import Settings
from app.infrastructure.database import Database
from app.infrastructure.production_governance_models import ArtifactStaleEvent
from app.main import create_app

pytestmark = pytest.mark.integration


class NoopCache:
    async def check(self) -> float:
        return 1.0

    async def aclose(self) -> None:
        return None


@asynccontextmanager
async def governance_client(settings: Settings) -> AsyncIterator[AsyncClient]:
    database = Database(settings)
    app = create_app(settings=settings, database=database, cache=NoopCache())  # type: ignore[arg-type]
    async with app.router.lifespan_context(app):
        transport = ASGITransport(app=app)
        async with AsyncClient(
            transport=transport,
            base_url="http://governance",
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
        json={"name": name, "content_mode": "drama", "planned_episode_count": 1},
    )
    assert response.status_code == 201, response.text
    return response.json()["id"]


async def set_production(client: AsyncClient, project_id: str) -> None:
    response = await client.patch(
        f"/api/v1/projects/{project_id}/production-profile",
        json={
            "base_revision": 1,
            "production_type": "LIVE_ACTION",
            "generation_route": "STORYBOARD",
            "capability_status": "READY",
        },
    )
    assert response.status_code == 200, response.text


async def create_script_episode_asset(
    client: AsyncClient,
    project_id: str,
    suffix: str,
) -> tuple[dict, dict, dict]:
    script = await client.post(
        f"/api/v1/projects/{project_id}/scripts",
        json={"title": f"剧本{suffix}", "description": "", "content": "正文", "status": "draft"},
    )
    assert script.status_code == 201, script.text
    episode = await client.post(
        f"/api/v1/projects/{project_id}/episodes",
        json={
            "script_id": script.json()["id"],
            "title": f"第一集{suffix}",
            "summary": "",
            "content": "正文",
            "duration_seconds": 90,
            "status": "draft",
        },
    )
    assert episode.status_code == 201, episode.text
    asset = await client.post(
        f"/api/v1/projects/{project_id}/assets",
        json={"asset_type": "character", "name": f"角色{suffix}"},
    )
    assert asset.status_code == 201, asset.text
    return script.json(), episode.json(), asset.json()


def structured_payload(
    speaker_id: str,
    label: str,
    *,
    make_current: bool,
    base_revision: int | None = None,
    current_version_id: str | None = None,
) -> dict:
    return {
        "format_tier": "STRUCTURED",
        "schema_version": 1,
        "make_current": make_current,
        "base_revision": base_revision,
        "expected_current_version_id": current_version_id,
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
                        "text": f"{label}：角色翻开卷宗",
                        "lines": [
                            {
                                "line_key": str(uuid4()),
                                "line_order": 0,
                                "line_type": "ACTION",
                                "speaker_asset_id": speaker_id,
                                "text": f"{label}：角色翻开卷宗",
                            }
                        ],
                    }
                ],
            }
        ],
    }


async def create_structured_version(
    client: AsyncClient,
    project_id: str,
    episode_id: str,
    speaker_id: str,
    label: str,
    *,
    make_current: bool,
    base_revision: int | None = None,
    current_version_id: str | None = None,
) -> dict:
    response = await client.post(
        f"/api/v1/episodes/{episode_id}/structured-script/versions",
        params={"project_id": project_id},
        json=structured_payload(
            speaker_id,
            label,
            make_current=make_current,
            base_revision=base_revision,
            current_version_id=current_version_id,
        ),
    )
    assert response.status_code == 201, response.text
    return response.json()


async def create_prompt_version(
    client: AsyncClient,
    project_id: str,
    prompt_id: str,
    structured: dict,
    instruction: str,
) -> dict:
    response = await client.post(
        f"/api/v1/prompts/{prompt_id}/versions",
        params={"project_id": project_id},
        json={
            "instruction": instruction,
            "negative_prompt": "不得修改人物服装",
            "schema_version": 1,
            "make_current": True,
            "base_revision": 1,
            "expected_current_version_id": None,
            "references": [
                {
                    "slot_key": "script",
                    "role": "SOURCE",
                    "source_type": "STRUCTURED_SCRIPT_VERSION",
                    "source_id": structured["structured_script_id"],
                    "source_version_id": structured["id"],
                    "required": True,
                    "ordinal": 0,
                }
            ],
            "constraints": [
                {
                    "constraint_type": "CONTINUITY",
                    "text": "保持雨夜湿衣状态",
                    "ordinal": 0,
                }
            ],
        },
    )
    assert response.status_code == 201, response.text
    return response.json()


async def create_artifact(
    client: AsyncClient,
    project_id: str,
    episode_id: str,
    name: str,
) -> dict:
    response = await client.post(
        f"/api/v1/projects/{project_id}/artifacts",
        json={
            "name": name,
            "artifact_type": "MANIFEST",
            "target_type": "EPISODE",
            "target_id": episode_id,
        },
    )
    assert response.status_code == 201, response.text
    return response.json()


async def create_artifact_version(
    client: AsyncClient,
    project_id: str,
    artifact: dict,
    *,
    structured: dict | None = None,
) -> dict:
    inputs = []
    if structured is not None:
        inputs = [
            {
                "source_type": "STRUCTURED_SCRIPT_VERSION",
                "source_id": structured["structured_script_id"],
                "source_version_id": structured["id"],
                "role": "SCRIPT",
                "ordinal": 0,
            }
        ]
    response = await client.post(
        f"/api/v1/artifacts/{artifact['id']}/versions",
        params={"project_id": project_id},
        json={
            "payload_type": "MANIFEST",
            "payload": {"label": artifact["name"]},
            "payload_schema_version": 1,
            "summary": f"{artifact['name']} 的受控清单",
            "inputs": inputs,
            "media": [],
            "make_current": True,
            "base_revision": 1,
            "expected_current_version_id": None,
        },
    )
    assert response.status_code == 201, response.text
    return response.json()


async def add_edge(
    client: AsyncClient,
    project_id: str,
    *,
    upstream_artifact_version_id: str,
    downstream_artifact_version_id: str,
    relation_type: str,
) -> dict:
    response = await client.post(
        f"/api/v1/projects/{project_id}/artifact-dependency-edges",
        json={
            "upstream_artifact_version_id": upstream_artifact_version_id,
            "downstream_artifact_version_id": downstream_artifact_version_id,
            "relation_type": relation_type,
            "ordinal": 0,
        },
    )
    assert response.status_code == 201, response.text
    return response.json()


@pytest.mark.skipif(
    not os.getenv("TEST_DATABASE_URL"),
    reason="TEST_DATABASE_URL is not configured",
)
async def test_prompt_review_lock_continuity_and_multilevel_stale(tmp_path: Path) -> None:
    async with governance_client(settings_for(tmp_path)) as client:
        project_id = await create_project(client, "第六批治理链")
        await set_production(client, project_id)
        script, episode, character = await create_script_episode_asset(client, project_id, "甲")
        structured_v1 = await create_structured_version(
            client,
            project_id,
            episode["id"],
            character["id"],
            "甲",
            make_current=True,
            base_revision=1,
        )

        prompt = await client.post(
            f"/api/v1/projects/{project_id}/prompts",
            json={
                "name": "甲镜头提示词",
                "purpose": "SHOT_IMAGE",
                "target_type": "EPISODE",
                "target_id": episode["id"],
            },
        )
        assert prompt.status_code == 201, prompt.text
        prompt_v1 = await create_prompt_version(
            client, project_id, prompt.json()["id"], structured_v1, "雨夜档案室，冷色轮廓光"
        )
        assert (
            prompt_v1["references"][0]["source_content_digest"] == structured_v1["content_digest"]
        )

        forged_digest = await client.post(
            f"/api/v1/projects/{project_id}/reviews",
            json={
                "target_type": "STRUCTURED_SCRIPT_VERSION",
                "target_id": structured_v1["structured_script_id"],
                "target_version_id": structured_v1["id"],
                "target_content_digest": "f" * 64,
                "target_basis_digest": structured_v1["basis_digest"],
                "review_type": "SCRIPT",
                "decision": "APPROVED",
                "reviewer_ref": "reviewer-a",
                "reviewer_role": "DIRECTOR",
            },
        )
        assert forged_digest.status_code == 422, forged_digest.text

        approved = await client.post(
            f"/api/v1/projects/{project_id}/reviews",
            json={
                "target_type": "STRUCTURED_SCRIPT_VERSION",
                "target_id": structured_v1["structured_script_id"],
                "target_version_id": structured_v1["id"],
                "review_type": "SCRIPT",
                "decision": "APPROVED",
                "reviewer_ref": "reviewer-a",
                "reviewer_role": "DIRECTOR",
                "evidence": [
                    {
                        "source_type": "PROMPT_VERSION",
                        "source_id": prompt.json()["id"],
                        "source_version_id": prompt_v1["id"],
                        "role": "PROMPT",
                        "ordinal": 0,
                    }
                ],
            },
        )
        assert approved.status_code == 201, approved.text
        review = approved.json()
        assert review["target_content_digest"] == structured_v1["content_digest"]
        assert review["target_basis_digest"] == structured_v1["basis_digest"]

        lock = await client.post(
            f"/api/v1/reviews/{review['id']}/lock",
            params={"project_id": project_id},
            json={"locked_by": "director-a", "reason": "剧本定稿"},
        )
        assert lock.status_code == 201, lock.text

        locked_edit = await client.post(
            f"/api/v1/episodes/{episode['id']}/structured-script/versions",
            params={"project_id": project_id},
            json=structured_payload(
                character["id"],
                "锁定后编辑",
                make_current=True,
                base_revision=2,
                current_version_id=structured_v1["id"],
            ),
        )
        assert locked_edit.status_code == 409, locked_edit.text
        assert locked_edit.json()["error"]["code"] == "CONTENT_LOCKED"

        superseded = await client.post(
            f"/api/v1/projects/{project_id}/reviews",
            json={
                "target_type": "STRUCTURED_SCRIPT_VERSION",
                "target_id": structured_v1["structured_script_id"],
                "target_version_id": structured_v1["id"],
                "review_type": "SCRIPT",
                "decision": "CHANGES_REQUESTED",
                "reviewer_ref": "reviewer-b",
                "reviewer_role": "DIRECTOR",
                "supersedes_review_id": review["id"],
            },
        )
        assert superseded.status_code == 201, superseded.text
        stale_lock = await client.post(
            f"/api/v1/reviews/{review['id']}/lock",
            params={"project_id": project_id},
            json={"locked_by": "director-a", "reason": "旧审核不能锁"},
        )
        assert stale_lock.status_code == 409, stale_lock.text
        assert stale_lock.json()["error"]["code"] == "REVIEW_SUPERSEDED"

        issue = await client.post(
            f"/api/v1/projects/{project_id}/continuity-issues",
            json={
                "episode_id": episode["id"],
                "issue_type": "COSTUME",
                "severity": "HIGH",
                "description": "角色衣角在雨夜状态前后不一致",
                "source_version_type": "STRUCTURED_SCRIPT_VERSION",
                "source_version_id": structured_v1["id"],
                "downstream_version_type": "PROMPT_VERSION",
                "downstream_version_id": prompt_v1["id"],
                "evidence": [
                    {
                        "source_type": "STRUCTURED_SCRIPT_VERSION",
                        "source_id": structured_v1["structured_script_id"],
                        "source_version_id": structured_v1["id"],
                        "role": "SOURCE",
                        "ordinal": 0,
                    }
                ],
            },
        )
        assert issue.status_code == 201, issue.text
        issue_id = issue.json()["id"]
        resolved = await client.post(
            f"/api/v1/continuity-issues/{issue_id}/status",
            params={"project_id": project_id},
            json={
                "status": "RESOLVED",
                "actor_ref": "continuity-editor",
                "note": "已统一为雨夜湿衣",
            },
        )
        assert resolved.status_code == 200, resolved.text
        assert resolved.json()["resolved_by"] == "continuity-editor"
        events = await client.get(
            f"/api/v1/continuity-issues/{issue_id}/events",
            params={"project_id": project_id},
        )
        assert events.status_code == 200, events.text
        assert [row["status"] for row in events.json()] == ["OPEN", "RESOLVED"]

        artifact_a = await create_artifact(client, project_id, episode["id"], "源清单")
        version_a = await create_artifact_version(
            client, project_id, artifact_a, structured=structured_v1
        )
        artifact_b = await create_artifact(client, project_id, episode["id"], "二级清单")
        version_b = await create_artifact_version(client, project_id, artifact_b)
        artifact_c = await create_artifact(client, project_id, episode["id"], "三级清单")
        version_c = await create_artifact_version(client, project_id, artifact_c)
        artifact_d = await create_artifact(client, project_id, episode["id"], "四级清单")
        version_d = await create_artifact_version(client, project_id, artifact_d)

        business_edge = await client.post(
            f"/api/v1/projects/{project_id}/artifact-dependency-edges",
            json={
                "upstream_business_type": "STRUCTURED_SCRIPT_VERSION",
                "upstream_business_id": structured_v1["structured_script_id"],
                "upstream_business_version_id": structured_v1["id"],
                "downstream_artifact_version_id": version_a["id"],
                "relation_type": "SCRIPT_TO_MANIFEST",
                "ordinal": 0,
            },
        )
        assert business_edge.status_code == 201, business_edge.text
        await add_edge(
            client,
            project_id,
            upstream_artifact_version_id=version_a["id"],
            downstream_artifact_version_id=version_b["id"],
            relation_type="MANIFEST_TO_SHOT",
        )
        await add_edge(
            client,
            project_id,
            upstream_artifact_version_id=version_b["id"],
            downstream_artifact_version_id=version_c["id"],
            relation_type="SHOT_TO_STORYBOARD",
        )
        await add_edge(
            client,
            project_id,
            upstream_artifact_version_id=version_c["id"],
            downstream_artifact_version_id=version_d["id"],
            relation_type="STORYBOARD_TO_EXPORT",
        )
        cycle = await client.post(
            f"/api/v1/projects/{project_id}/artifact-dependency-edges",
            json={
                "upstream_artifact_version_id": version_d["id"],
                "downstream_artifact_version_id": version_a["id"],
                "relation_type": "EXPORT_TO_SOURCE",
                "ordinal": 0,
            },
        )
        assert cycle.status_code == 409, cycle.text
        assert cycle.json()["error"]["code"] == "ARTIFACT_DEPENDENCY_CYCLE"

        released = await client.post(
            f"/api/v1/version-locks/{lock.json()['id']}/release",
            params={"project_id": project_id},
            json={"locked_by": "producer-a", "reason": "受控修订"},
        )
        assert released.status_code == 200, released.text
        structured_v2 = await create_structured_version(
            client,
            project_id,
            episode["id"],
            character["id"],
            "乙",
            make_current=True,
            base_revision=2,
            current_version_id=structured_v1["id"],
        )

        artifacts = await client.get(f"/api/v1/projects/{project_id}/artifacts")
        assert artifacts.status_code == 200, artifacts.text
        assert [item["currency_status"] for item in artifacts.json()] == [
            "STALE",
            "STALE",
            "STALE",
            "STALE",
        ]

        database: Database = client._transport.app.state.database  # type: ignore[attr-defined]
        async with database.session_factory() as session:
            stale_rows = list(
                (
                    await session.scalars(
                        select(ArtifactStaleEvent)
                        .where(
                            ArtifactStaleEvent.project_id == UUID(project_id),
                            ArtifactStaleEvent.source_version_id == UUID(structured_v2["id"]),
                        )
                        .order_by(ArtifactStaleEvent.propagation_depth)
                    )
                ).all()
            )
            assert [row.propagation_depth for row in stale_rows] == [1, 2, 3, 4]

        repeated = await client.post(
            f"/api/v1/projects/{project_id}/stale-propagation",
            json={
                "trigger_type": "BUSINESS_VERSION",
                "source_type": "STRUCTURED_SCRIPT_VERSION",
                "source_version_id": structured_v2["id"],
                "actor_ref": "replay-check",
            },
        )
        assert repeated.status_code == 200, repeated.text
        assert repeated.json() == []
        async with database.session_factory() as session:
            event_count = await session.scalar(
                select(func.count())
                .select_from(ArtifactStaleEvent)
                .where(ArtifactStaleEvent.project_id == UUID(project_id))
            )
            assert event_count == 4

        reactivated = await client.post(
            f"/api/v1/structured-script-versions/{structured_v1['id']}/activate",
            params={"project_id": project_id},
            json={
                "base_revision": 3,
                "expected_current_version_id": structured_v2["id"],
            },
        )
        assert reactivated.status_code == 200, reactivated.text

        for artifact in (artifact_a, artifact_b, artifact_c, artifact_d):
            recalculated = await client.post(
                f"/api/v1/artifacts/{artifact['id']}/recalculate",
                params={"project_id": project_id},
                json={"actor_ref": "continuity-editor"},
            )
            assert recalculated.status_code == 200, recalculated.text
            assert recalculated.json()["currency_status"] == "CURRENT"

        prompts = await client.get(f"/api/v1/projects/{project_id}/prompts")
        issues = await client.get(f"/api/v1/projects/{project_id}/continuity-issues")
        assert prompts.status_code == 200 and prompts.json()[0]["current_version_id"]
        assert issues.status_code == 200 and issues.json()[0]["status"] == "RESOLVED"

        deleted = await client.delete(f"/api/v1/projects/{project_id}")
        assert deleted.status_code == 204, deleted.text
        hidden = await client.get(
            f"/api/v1/prompts/{prompt.json()['id']}", params={"project_id": project_id}
        )
        assert hidden.status_code == 404


@pytest.mark.skipif(
    not os.getenv("TEST_DATABASE_URL"),
    reason="TEST_DATABASE_URL is not configured",
)
async def test_governance_database_negative_guards(tmp_path: Path) -> None:
    async with governance_client(settings_for(tmp_path)) as client:
        project_id = await create_project(client, "第六批数据库负向")
        await set_production(client, project_id)
        _, episode, character = await create_script_episode_asset(client, project_id, "负向")
        structured = await create_structured_version(
            client,
            project_id,
            episode["id"],
            character["id"],
            "负向",
            make_current=True,
            base_revision=1,
        )
        prompt = await client.post(
            f"/api/v1/projects/{project_id}/prompts",
            json={
                "name": "负向 Prompt",
                "purpose": "REVIEW_PREVIEW",
                "target_type": "EPISODE",
                "target_id": episode["id"],
            },
        )
        assert prompt.status_code == 201, prompt.text
        prompt_version = await create_prompt_version(
            client, project_id, prompt.json()["id"], structured, "不允许原地篡改"
        )
        approved = await client.post(
            f"/api/v1/projects/{project_id}/reviews",
            json={
                "target_type": "STRUCTURED_SCRIPT_VERSION",
                "target_id": structured["structured_script_id"],
                "target_version_id": structured["id"],
                "review_type": "SCRIPT",
                "decision": "APPROVED",
                "reviewer_ref": "reviewer-a",
                "reviewer_role": "DIRECTOR",
            },
        )
        assert approved.status_code == 201, approved.text
        review = approved.json()

        database: Database = client._transport.app.state.database  # type: ignore[attr-defined]
        with pytest.raises(DBAPIError):
            async with database.engine.begin() as connection:
                await connection.execute(
                    text("UPDATE prompt_versions SET instruction = 'tampered' WHERE id = :id"),
                    {"id": UUID(prompt_version["id"])},
                )

        with pytest.raises(DBAPIError):
            async with database.engine.begin() as connection:
                await connection.execute(
                    text(
                        """
                        INSERT INTO production_version_locks (
                            id, organization_id, project_id, target_type, target_id,
                            target_version_id, target_content_digest, target_basis_digest,
                            review_decision_id, status, locked_by, lock_reason
                        )
                        SELECT
                            :lock_id, organization_id, project_id, target_type, target_id,
                            target_version_id, :forged_digest, target_basis_digest,
                            id, 'ACTIVE', 'forger', 'forged digest'
                        FROM review_decisions WHERE id = :review_id
                        """
                    ),
                    {
                        "lock_id": uuid4(),
                        "forged_digest": "f" * 64,
                        "review_id": UUID(review["id"]),
                    },
                )

        with pytest.raises(DBAPIError):
            async with database.engine.begin() as connection:
                await connection.execute(
                    text(
                        """
                        INSERT INTO production_version_locks (
                            id, organization_id, project_id, target_type, target_id,
                            target_version_id, target_content_digest, target_basis_digest,
                            review_decision_id, status, locked_by, lock_reason
                        )
                        SELECT
                            :lock_id, organization_id, project_id, target_type, :wrong_target,
                            target_version_id, target_content_digest, target_basis_digest,
                            id, 'ACTIVE', 'forger', 'cross version lock'
                        FROM review_decisions WHERE id = :review_id
                        """
                    ),
                    {
                        "lock_id": uuid4(),
                        "wrong_target": uuid4(),
                        "review_id": UUID(review["id"]),
                    },
                )

        await client.delete(f"/api/v1/projects/{project_id}")
