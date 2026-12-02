from __future__ import annotations

import os
from collections.abc import AsyncIterator
from contextlib import asynccontextmanager
from pathlib import Path
from typing import Any
from uuid import UUID, uuid4

import pytest
from httpx import ASGITransport, AsyncClient
from pydantic import ValidationError
from sqlalchemy import select

from app.application import agent_media_tools
from app.application.agent_tools import ToolContext, ToolExecutionError
from app.application.agent_worker import AgentRunWorker
from app.application.production_worker import ProductionWorker
from app.core.config import Settings
from app.domain import node_registry
from app.infrastructure.database import Database
from app.infrastructure.database_models import (
    DEFAULT_ORGANIZATION_ID,
    AgentRunContextSnapshot,
    ProductionTask,
    WorkflowNode,
    WorkflowNodeConfig,
)
from app.infrastructure.media_generation_models import MediaGenerationJob
from app.main import create_app
from app.schemas.agent import AgentDecision, AgentRuntimeResult, AgentToolCall

pytestmark = pytest.mark.integration


class NoopCache:
    async def check(self) -> float:
        return 1.0

    async def aclose(self) -> None:
        return None


class CanvasCreateNodeRuntime:
    """Test runtime exercising read -> approval-gated create_reference_node -> complete."""

    def __init__(self, workflow_id: UUID, ref_kind: str, ref_id: UUID, node_name: str) -> None:
        self.workflow_id = workflow_id
        self.ref_kind = ref_kind
        self.ref_id = ref_id
        self.node_name = node_name

    async def decide(
        self,
        request: Any,
        *,
        cancellation: Any,
        event_handler: Any = None,
    ) -> AgentRuntimeResult:
        assert cancellation.is_cancelled() is False
        if event_handler:
            await event_handler("model.started", {"test_runtime": True})
        prior_tools = [item["tool"] for item in request.prior_results]
        if "canvas.get_state" not in prior_tools:
            decision = AgentDecision(
                kind="tool_call",
                plan_summary="先读取当前画布状态摘要。",
                tool_call=AgentToolCall(
                    tool_id="canvas.get_state",
                    tool_version=1,
                    arguments={"workflow_id": str(self.workflow_id)},
                ),
            )
        elif "canvas.create_reference_node" not in prior_tools:
            state_res = next(
                item["result"]
                for item in request.prior_results
                if item["tool"] == "canvas.get_state"
            )
            base_rev = int(state_res["workflow"]["revision"])
            decision = AgentDecision(
                kind="tool_call",
                plan_summary="将当前业务对象添加到画布作为引用节点，等待人工确认。",
                tool_call=AgentToolCall(
                    tool_id="canvas.create_reference_node",
                    tool_version=1,
                    arguments={
                        "workflow_id": str(self.workflow_id),
                        "ref_kind": self.ref_kind,
                        "ref_id": str(self.ref_id),
                        "name": self.node_name,
                        "base_revision": base_rev,
                    },
                ),
            )
        else:
            created = next(
                item["result"]
                for item in request.prior_results
                if item["tool"] == "canvas.create_reference_node"
            )
            decision = AgentDecision(
                kind="complete",
                plan_summary="已完成画布引用节点创建。",
                message=(
                    f"已在画布创建引用节点（{self.node_name}），节点 ID：{created['node_id']}。"
                ),
            )
        return AgentRuntimeResult(
            decision=decision,
            model_name="test-canvas-runtime",
            input_tokens=40,
            output_tokens=20,
            duration_ms=5,
            plan={"summary": decision.plan_summary},
        )


class CanvasMediaRequestRuntime:
    """Test runtime exercising read-only media planning -> approval-gated canvas video request."""

    def __init__(self, workflow_id: UUID, node_id: UUID) -> None:
        self.workflow_id = workflow_id
        self.node_id = node_id

    async def decide(
        self,
        request: Any,
        *,
        cancellation: Any,
        event_handler: Any = None,
    ) -> AgentRuntimeResult:
        assert cancellation.is_cancelled() is False
        if event_handler:
            await event_handler("model.started", {"test_runtime": "canvas-media"})
        prior_tools = [item["tool"] for item in request.prior_results]
        if "media.plan_canvas_generation" not in prior_tools:
            decision = AgentDecision(
                kind="tool_call",
                plan_summary="先读取画布节点的服务端生成计划。",
                tool_call=AgentToolCall(
                    tool_id="media.plan_canvas_generation",
                    tool_version=1,
                    arguments={
                        "workflow_id": str(self.workflow_id),
                        "node_id": str(self.node_id),
                        "media_type": "VIDEO",
                    },
                ),
            )
        elif "media.request_canvas_video" not in prior_tools:
            plan = next(
                item["result"]
                for item in request.prior_results
                if item["tool"] == "media.plan_canvas_generation"
            )
            decision = AgentDecision(
                kind="tool_call",
                plan_summary="按服务端计划创建视频任务，等待人工确认。",
                tool_call=AgentToolCall(
                    tool_id="media.request_canvas_video",
                    tool_version=1,
                    arguments={
                        "workflow_id": str(self.workflow_id),
                        "node_id": str(self.node_id),
                        "goal": "雨夜仓库中的镜头缓慢推进，保持角色连续性",
                        "model_id": plan["default_model_id"],
                        "generation_mode": "TEXT_TO_VIDEO",
                        "width": 960,
                        "height": 540,
                        "duration_seconds": 5,
                        "fps": 30,
                        "audio_enabled": True,
                        "video_count": 1,
                        "output_format": "mp4",
                    },
                ),
            )
        else:
            generated = next(
                item["result"]
                for item in request.prior_results
                if item["tool"] == "media.request_canvas_video"
            )
            decision = AgentDecision(
                kind="complete",
                plan_summary="视频生成任务已进入真实持久化队列。",
                message=(
                    f"已创建视频任务 {generated['job_id']}，当前状态 {generated['status']}，"
                    f"费用状态 {generated['cost_status']}；画布任务节点 "
                    f"{generated['canvas_node_id']} 已持久化。"
                ),
            )
        return AgentRuntimeResult(
            decision=decision,
            model_name="test-canvas-media-runtime",
            input_tokens=40,
            output_tokens=20,
            duration_ms=5,
            plan={"summary": decision.plan_summary},
        )


def _test_settings(tmp_path: Path) -> Settings:
    return Settings(
        environment="test",
        database_url=os.environ["TEST_DATABASE_URL"],
        redis_url=os.environ.get("TEST_REDIS_URL", "redis://127.0.0.1:6379/1"),
        storage_root=str(tmp_path / "storage"),
        agent_provider="openai",
        agent_model="gpt-4o-mini",
        agent_api_key="",
        agent_approval_ttl_seconds=300,
    )


@asynccontextmanager
async def _client_and_app(tmp_path: Path) -> AsyncIterator[tuple[AsyncClient, Any, Settings]]:
    settings = _test_settings(tmp_path)
    database = Database(settings)
    app = create_app(settings=settings, database=database, cache=NoopCache())
    try:
        async with AsyncClient(
            transport=ASGITransport(app=app),
            base_url="http://testserver",
        ) as client:
            yield client, app, settings
    finally:
        await database.dispose()


@asynccontextmanager
async def _client_and_app_with(
    settings: Settings,
) -> AsyncIterator[tuple[AsyncClient, Any, Settings]]:
    database = Database(settings)
    app = create_app(settings=settings, database=database, cache=NoopCache())
    try:
        async with AsyncClient(
            transport=ASGITransport(app=app),
            base_url="http://testserver",
            timeout=40,
        ) as client:
            yield client, app, settings
    finally:
        await database.dispose()


async def _upload_media(client: AsyncClient, project_id: str, name: str) -> dict[str, Any]:
    response = await client.post(
        f"/api/v1/projects/{project_id}/media",
        files={"file": (name, b"\x89PNG\r\n\x1a\ncanvas-agent", "image/png")},
        data={"display_name": name},
    )
    assert response.status_code == 201, response.text
    return response.json()


async def _seed_project_with_shot_and_canvas(client: AsyncClient) -> dict[str, Any]:
    project_res = await client.post(
        "/api/v1/projects",
        json={"name": f"画布V1项目-{uuid4().hex[:6]}", "production_type": "LIVE_ACTION"},
    )
    assert project_res.status_code == 201, project_res.text
    project_id = project_res.json()["id"]

    script_res = await client.post(
        f"/api/v1/projects/{project_id}/scripts",
        json={"title": "第一季主剧本", "description": "悬疑主线", "content": "雨夜开场"},
    )
    assert script_res.status_code == 201, script_res.text
    script_id = script_res.json()["id"]

    ep_res = await client.post(
        f"/api/v1/projects/{project_id}/episodes",
        json={"script_id": script_id, "title": "雨夜失踪", "summary": "第1集", "content": "开场"},
    )
    assert ep_res.status_code == 201, ep_res.text
    episode_id = ep_res.json()["id"]

    char_res = await client.post(
        f"/api/v1/projects/{project_id}/assets",
        json={"asset_type": "character", "name": "林夏", "summary": "女刑警"},
    )
    assert char_res.status_code == 201, char_res.text
    character_id = char_res.json()["id"]

    scene_res = await client.post(
        f"/api/v1/projects/{project_id}/scenes",
        json={"episode_id": episode_id, "name": "旧仓库"},
    )
    assert scene_res.status_code == 201, scene_res.text
    scene_id = scene_res.json()["id"]

    shot_res = await client.post(
        f"/api/v1/projects/{project_id}/shots",
        json={
            "episode_id": episode_id,
            "scene_id": scene_id,
            "name": "镜头03",
        },
    )
    assert shot_res.status_code == 201, shot_res.text
    shot_id = shot_res.json()["id"]

    shot_ver_res = await client.post(
        f"/api/v1/projects/{project_id}/shots/{shot_id}/versions",
        json={
            "visual_action": "林夏推开铁门，雨声倾盆",
            "shot_size": "CLOSE_UP",
            "action_source_note": "开场雨夜剧本第1场",
        },
    )
    assert shot_ver_res.status_code == 201, shot_ver_res.text
    shot_ver_id = shot_ver_res.json()["id"]
    activate_res = await client.post(
        f"/api/v1/projects/{project_id}/shots/{shot_id}/versions/{shot_ver_id}/activate",
        json={"base_revision": 1, "expected_current_version_id": None},
    )
    assert activate_res.status_code == 200, activate_res.text

    sb_res = await client.post(
        f"/api/v1/projects/{project_id}/storyboards",
        json={"episode_id": episode_id, "name": "分镜板A"},
    )
    assert sb_res.status_code == 201, sb_res.text
    storyboard_id = sb_res.json()["id"]
    sb_ver_res = await client.post(
        f"/api/v1/projects/{project_id}/storyboards/{storyboard_id}/versions",
        json={
            "title": "分镜板A",
            "summary": "雨夜旧仓库镜头编排",
            "panels": [],
            "make_current": True,
            "base_revision": 1,
            "expected_current_version_id": None,
        },
    )
    assert sb_ver_res.status_code == 201, sb_ver_res.text
    storyboard_version_id = sb_ver_res.json()["id"]

    media = await _upload_media(client, project_id, "雨夜参考.png")

    wf_res = await client.post(
        f"/api/v1/projects/{project_id}/workflows",
        json={"name": "主创作画布", "description": "第一集主画布"},
    )
    assert wf_res.status_code == 201
    workflow_id = wf_res.json()["id"]

    # Add a shot node and storyboard node onto the canvas
    shot_node_id = str(uuid4())
    sb_node_id = str(uuid4())
    save_res = await client.put(
        f"/api/v1/workflows/{workflow_id}/canvas",
        json={
            "base_revision": 1,
            "client_sequence": 1,
            "idempotency_key": f"seed-{uuid4().hex[:12]}",
            "viewport": {"x": 0, "y": 0, "zoom": 1},
            "nodes": [
                {
                    "id": shot_node_id,
                    "node_type_id": "business.shot",
                    "node_type_version": 1,
                    "name": "镜头03",
                    "position": {"x": 100, "y": 120},
                    "width": 260,
                    "height": 140,
                    "z_index": 0,
                    "parent_node_id": None,
                    "business_ref": {"kind": "shot", "id": shot_id},
                },
                {
                    "id": sb_node_id,
                    "node_type_id": "business.storyboard",
                    "node_type_version": 1,
                    "name": "分镜板A",
                    "position": {"x": 420, "y": 120},
                    "width": 260,
                    "height": 140,
                    "z_index": 0,
                    "parent_node_id": None,
                    "business_ref": {"kind": "storyboard", "id": storyboard_id},
                },
            ],
            "node_configs": [
                {"node_id": shot_node_id, "parameters": {}, "schema_version": 1},
                {"node_id": sb_node_id, "parameters": {}, "schema_version": 1},
            ],
            "edges": [],
        },
    )
    assert save_res.status_code == 200, save_res.text

    return {
        "project_id": project_id,
        "script_id": script_id,
        "episode_id": episode_id,
        "character_id": character_id,
        "shot_id": shot_id,
        "shot_version_id": shot_ver_id,
        "storyboard_id": storyboard_id,
        "storyboard_version_id": storyboard_version_id,
        "media_id": media["id"],
        "workflow_id": workflow_id,
        "shot_node_id": shot_node_id,
        "sb_node_id": sb_node_id,
    }


async def test_business_shot_storyboard_nodes_and_readonly_projection(tmp_path: Path) -> None:
    assert node_registry.get_node_definition("business.shot") is not None
    assert node_registry.get_node_definition("business.storyboard") is not None

    async with _client_and_app(tmp_path) as (client, app, _settings):
        data = await _seed_project_with_shot_and_canvas(client)
        canvas_res = await client.get(f"/api/v1/workflows/{data['workflow_id']}/canvas")
        assert canvas_res.status_code == 200
        body = canvas_res.json()
        nodes_by_id = {node["id"]: node for node in body["nodes"]}
        shot_node = nodes_by_id[data["shot_node_id"]]
        assert shot_node["node_type_id"] == "business.shot"
        assert shot_node["business_ref"]["resolved"] is True
        proj = shot_node["business_projection"]
        assert proj is not None
        assert proj["target_type"] == "SHOT"
        assert proj["business_type_label"] == "镜头"
        assert proj["version_label"] == "v1"
        assert proj["episode_label"] == "EP01"

        sb_node = nodes_by_id[data["sb_node_id"]]
        assert sb_node["business_projection"]["target_type"] == "STORYBOARD"
        assert sb_node["business_projection"]["business_type_label"] == "分镜"
        assert sb_node["business_projection"]["version_label"] == "v1"
        assert sb_node["business_projection"]["version_id"] == data["storyboard_version_id"]

        # Verify projection is read-only and never persisted onto workflow_nodes
        async with app.state.database.session_factory() as db_session:
            row = await db_session.get(WorkflowNode, UUID(data["shot_node_id"]))
            assert row is not None
            assert row.ref_type == "shot"
            assert not hasattr(row, "business_projection")


async def test_canvas_context_scope_isolation_and_immutable_run_snapshot(tmp_path: Path) -> None:
    async with _client_and_app(tmp_path) as (client, app, _settings):
        p1 = await _seed_project_with_shot_and_canvas(client)
        p2 = await _seed_project_with_shot_and_canvas(client)

        # Second workflow in same project p1 for cross-canvas node test
        wf2_res = await client.post(
            f"/api/v1/projects/{p1['project_id']}/workflows",
            json={"name": "第二张画布", "description": ""},
        )
        assert wf2_res.status_code == 201
        wf2_id = wf2_res.json()["id"]

        # 1. Valid CANVAS & CANVAS_NODE session contexts succeed
        sess_res = await client.post(
            f"/api/v1/projects/{p1['project_id']}/agent-sessions",
            json={
                "profile_slug": "director",
                "title": "画布协作",
                "context": [
                    {"target_type": "CANVAS", "target_id": p1["workflow_id"], "role": "PRIMARY"},
                    {
                        "target_type": "CANVAS_NODE",
                        "target_id": p1["shot_node_id"],
                        "role": "REFERENCE",
                    },
                ],
            },
        )
        assert sess_res.status_code == 201, sess_res.text
        session_id = sess_res.json()["id"]
        assert len(sess_res.json()["context"]) == 2

        # 2. Cross-project CANVAS rejected
        cross_canvas = await client.post(
            f"/api/v1/projects/{p1['project_id']}/agent-sessions",
            json={
                "profile_slug": "director",
                "context": [{"target_type": "CANVAS", "target_id": p2["workflow_id"]}],
            },
        )
        assert cross_canvas.status_code == 404

        # Client-owned model or Provider fields are rejected instead of silently ignored.
        client_model_override = await client.post(
            f"/api/v1/projects/{p1['project_id']}/agent-sessions",
            json={
                "profile_slug": "director",
                "agent_model": "attacker-selected-model",
                "provider_api_key": "attacker-secret",
            },
        )
        assert client_model_override.status_code == 422

        # 3. Cross-project CANVAS_NODE rejected
        cross_node = await client.post(
            f"/api/v1/projects/{p1['project_id']}/agent-sessions",
            json={
                "profile_slug": "director",
                "context": [{"target_type": "CANVAS_NODE", "target_id": p2["shot_node_id"]}],
            },
        )
        assert cross_node.status_code == 404

        # 4. Cross-canvas selected node in message canvas_context rejected
        cross_wf_msg = await client.post(
            f"/api/v1/agent-sessions/{session_id}/messages",
            json={
                "content": "读取另一个画布的节点",
                "canvas_context": {
                    "workspace_type": "CANVAS",
                    "workflow_id": wf2_id,
                    "selected_node_ids": [p1["shot_node_id"]],
                },
            },
        )
        assert cross_wf_msg.status_code == 400
        assert cross_wf_msg.json()["error"]["code"] == "CANVAS_NODE_WORKFLOW_MISMATCH"

        # 5. Disallowed skill rejected
        bad_skill = await client.post(
            f"/api/v1/agent-sessions/{session_id}/messages",
            json={
                "content": "使用未授权技能",
                "skill_ids": ["non-existent-skill"],
            },
        )
        assert bad_skill.status_code == 400
        assert bad_skill.json()["error"]["code"] == "AGENT_SKILL_NOT_ALLOWED"

        # 6. Immutable Run context snapshot: Run 1 selects shot_node, Run 2 selects sb_node
        run1_res = await client.post(
            f"/api/v1/agent-sessions/{session_id}/messages",
            json={
                "content": "基于镜头03分析",
                "skill_ids": ["episode-planning"],
                "canvas_context": {
                    "workspace_type": "CANVAS",
                    "episode_id": p1["episode_id"],
                    "workflow_id": p1["workflow_id"],
                    "canvas_revision": 2,
                    "selected_node_ids": [p1["shot_node_id"]],
                },
            },
        )
        assert run1_res.status_code == 202, run1_res.text
        run1_id = run1_res.json()["run"]["id"]
        assert run1_res.json()["run"]["context_snapshot"]["selected_node_ids"] == [
            p1["shot_node_id"]
        ]

        run2_res = await client.post(
            f"/api/v1/agent-sessions/{session_id}/messages",
            json={
                "content": "切换到分镜板A",
                "canvas_context": {
                    "workspace_type": "CANVAS",
                    "episode_id": p1["episode_id"],
                    "workflow_id": p1["workflow_id"],
                    "canvas_revision": 2,
                    "selected_node_ids": [p1["sb_node_id"]],
                },
            },
        )
        assert run2_res.status_code == 202
        run2_id = run2_res.json()["run"]["id"]

        # Verify Run 1 snapshot is untouched after Run 2 changes selection
        snap1_res = await client.get(f"/api/v1/agent-runs/{run1_id}/context-snapshot")
        snap2_res = await client.get(f"/api/v1/agent-runs/{run2_id}/context-snapshot")
        assert snap1_res.status_code == 200
        assert snap2_res.status_code == 200
        assert snap1_res.json()["selected_node_ids"] == [p1["shot_node_id"]]
        assert snap2_res.json()["selected_node_ids"] == [p1["sb_node_id"]]
        manifest1 = snap1_res.json()["context_manifest"]
        assert manifest1["profile"]["slug"] == "director"
        assert manifest1["selected_skill_ids"] == ["episode-planning"]
        assert "canvas.get_state" in manifest1["tool_scope_snapshot"]
        assert manifest1["canvas"]["revision"] == 2

        async with app.state.database.session_factory() as db_session:
            db_snap = await db_session.scalar(
                select(AgentRunContextSnapshot).where(
                    AgentRunContextSnapshot.run_id == UUID(run1_id)
                )
            )
            assert db_snap is not None
            assert db_snap.selected_node_ids == [p1["shot_node_id"]]


async def test_canvas_at_mentions_current_outputs_other_canvas_and_project_media(
    tmp_path: Path,
) -> None:
    async with _client_and_app(tmp_path) as (client, app, settings):
        p1 = await _seed_project_with_shot_and_canvas(client)
        p2 = await _seed_project_with_shot_and_canvas(client)

        wf2_res = await client.post(
            f"/api/v1/projects/{p1['project_id']}/workflows",
            json={"name": "第二张叙事画布", "description": ""},
        )
        assert wf2_res.status_code == 201
        wf2_id = wf2_res.json()["id"]
        other_node_id = str(uuid4())
        wf2_save = await client.put(
            f"/api/v1/workflows/{wf2_id}/canvas",
            json={
                "base_revision": 1,
                "client_sequence": 1,
                "idempotency_key": f"seed-wf2-{uuid4().hex[:12]}",
                "viewport": {"x": 0, "y": 0, "zoom": 1},
                "nodes": [
                    {
                        "id": other_node_id,
                        "node_type_id": "business.shot",
                        "node_type_version": 1,
                        "name": "另一画布镜头",
                        "position": {"x": 100, "y": 100},
                        "width": 260,
                        "height": 140,
                        "z_index": 0,
                        "parent_node_id": None,
                        "business_ref": {"kind": "shot", "id": p1["shot_id"]},
                    }
                ],
                "node_configs": [{"node_id": other_node_id, "parameters": {}, "schema_version": 1}],
                "edges": [],
            },
        )
        assert wf2_save.status_code == 200, wf2_save.text

        session_res = await client.post(
            f"/api/v1/projects/{p1['project_id']}/agent-sessions",
            json={
                "profile_slug": "director",
                "context": [
                    {"target_type": "CANVAS", "target_id": p1["workflow_id"], "role": "PRIMARY"},
                    {"target_type": "MEDIA", "target_id": p1["media_id"], "role": "REFERENCE"},
                ],
            },
        )
        assert session_res.status_code == 201, session_res.text
        session_id = session_res.json()["id"]
        assert [item["target_type"] for item in session_res.json()["context"]] == [
            "CANVAS",
            "MEDIA",
        ]

        # This is the exact browser shape for @ references: CANVAS_NODE carries no
        # target_version_id. The Run snapshot owns the validated business version.
        message_res = await client.post(
            f"/api/v1/agent-sessions/{session_id}/messages",
            json={
                "content": "引用当前镜头、分镜、另一画布节点和项目图片分析",
                "canvas_context": {
                    "workspace_type": "CANVAS",
                    "episode_id": p1["episode_id"],
                    "workflow_id": p1["workflow_id"],
                    "canvas_revision": 2,
                    "selected_node_ids": [p1["shot_node_id"], p1["sb_node_id"]],
                    "explicit_contexts": [
                        {"target_type": "CANVAS_NODE", "target_id": p1["shot_node_id"]},
                        {"target_type": "CANVAS_NODE", "target_id": p1["sb_node_id"]},
                        {"target_type": "CANVAS_NODE", "target_id": other_node_id},
                        {"target_type": "MEDIA", "target_id": p1["media_id"]},
                    ],
                },
            },
        )
        assert message_res.status_code == 202, message_res.text
        snapshot = message_res.json()["run"]["context_snapshot"]
        assert snapshot["selected_node_ids"] == [p1["shot_node_id"], p1["sb_node_id"]]
        assert {
            item["node_id"]: item["target_version_id"] for item in snapshot["selected_node_refs"]
        } == {
            p1["shot_node_id"]: p1["shot_version_id"],
            p1["sb_node_id"]: p1["storyboard_version_id"],
        }
        selected_statuses = {
            item["node_id"]: (item["business_type_label"], item["business_status"])
            for item in snapshot["selected_node_refs"]
        }
        assert selected_statuses[p1["shot_node_id"]][0] == "镜头"
        assert selected_statuses[p1["shot_node_id"]][1]
        assert selected_statuses[p1["sb_node_id"]][0] == "分镜"
        assert selected_statuses[p1["sb_node_id"]][1]
        manifest = snapshot["context_manifest"]
        assert manifest["schema_version"] == 1
        assert manifest["project"]["id"] == p1["project_id"]
        assert manifest["episode"]["id"] == p1["episode_id"]
        assert manifest["canvas"]["id"] == p1["workflow_id"]
        assert manifest["canvas"]["revision"] == 2
        assert manifest["profile"]["slug"] == "director"
        assert manifest["selected_skill_ids"] == []
        assert "canvas.get_state" in manifest["tool_scope_snapshot"]
        assert manifest["model_policy"]["model"]
        assert any(item["id"] == wf2_id for item in manifest["other_canvases"])
        assert any(
            item["target_id"] == other_node_id for item in manifest["other_canvas_references"]
        )
        assert any(item["target_id"] == p1["media_id"] for item in manifest["project_media"])
        explicit = snapshot["explicit_contexts"]
        assert len(explicit) == 4
        assert all(
            item["target_version_id"] is None
            for item in explicit
            if item["target_type"] == "CANVAS_NODE"
        )
        assert any(
            item["target_type"] == "MEDIA" and item["target_id"] == p1["media_id"]
            for item in explicit
        )

        # Cross-project media and canvas-node references still fail closed.
        cross_media = await client.post(
            f"/api/v1/agent-sessions/{session_id}/messages",
            json={
                "content": "引用外部项目素材",
                "canvas_context": {
                    "workspace_type": "CANVAS",
                    "workflow_id": p1["workflow_id"],
                    "explicit_contexts": [{"target_type": "MEDIA", "target_id": p2["media_id"]}],
                },
            },
        )
        assert cross_media.status_code == 404
        cross_node = await client.post(
            f"/api/v1/agent-sessions/{session_id}/messages",
            json={
                "content": "引用外部项目节点",
                "canvas_context": {
                    "workspace_type": "CANVAS",
                    "workflow_id": p1["workflow_id"],
                    "explicit_contexts": [
                        {"target_type": "CANVAS_NODE", "target_id": p2["shot_node_id"]}
                    ],
                },
            },
        )
        assert cross_node.status_code == 404

        # The read tool exposes bounded, validated outputs without returning a media blob.
        output_wf_res = await client.post(
            f"/api/v1/projects/{p1['project_id']}/workflows",
            json={"name": "输出读取画布", "description": ""},
        )
        assert output_wf_res.status_code == 201
        output_wf_id = output_wf_res.json()["id"]
        media_node_id = str(uuid4())
        text_node_id = str(uuid4())
        output_save = await client.put(
            f"/api/v1/workflows/{output_wf_id}/canvas",
            json={
                "base_revision": 1,
                "client_sequence": 1,
                "idempotency_key": f"output-seed-{uuid4().hex[:12]}",
                "viewport": {"x": 0, "y": 0, "zoom": 1},
                "nodes": [
                    {
                        "id": media_node_id,
                        "node_type_id": "business.media",
                        "node_type_version": 1,
                        "name": "雨夜参考.png",
                        "position": {"x": 100, "y": 100},
                        "width": 260,
                        "height": 140,
                        "z_index": 0,
                        "parent_node_id": None,
                        "business_ref": {"kind": "media", "id": p1["media_id"]},
                    },
                    {
                        "id": text_node_id,
                        "node_type_id": "data.text",
                        "node_type_version": 1,
                        "name": "导演备注",
                        "position": {"x": 420, "y": 100},
                        "width": 260,
                        "height": 140,
                        "z_index": 0,
                        "parent_node_id": None,
                        "business_ref": None,
                    },
                ],
                "node_configs": [
                    {"node_id": media_node_id, "parameters": {}, "schema_version": 1},
                    {
                        "node_id": text_node_id,
                        "parameters": {},
                        "text_content": "只返回这段受控片段，不返回完整剧本文本。",
                        "schema_version": 1,
                    },
                ],
                "edges": [],
            },
        )
        assert output_save.status_code == 200, output_save.text

        registry = app.state.agent_tool_registry
        async with app.state.database.session_factory() as db_session:
            tool_ctx = ToolContext(
                session=db_session,
                settings=settings,
                organization_id=DEFAULT_ORGANIZATION_ID,
                project_id=UUID(p1["project_id"]),
                run_id=UUID(message_res.json()["run"]["id"]),
                session_id=UUID(session_id),
                user_ref="development-user",
                profile_slug="director",
            )
            media_outputs = await registry.invoke(
                "canvas.get_node_outputs",
                1,
                {
                    "workflow_id": output_wf_id,
                    "node_id": media_node_id,
                    "offset": 0,
                    "limit": 1,
                },
                tool_ctx,
            )
            assert media_outputs.content["total"] == 1
            assert media_outputs.content["items"][0]["output_type"] == "MEDIA"
            assert media_outputs.content["items"][0]["content_route"].endswith("/content")
            assert "provider_url" not in media_outputs.content["items"][0]

            text_outputs = await registry.invoke(
                "canvas.get_node_outputs",
                1,
                {"workflow_id": output_wf_id, "node_id": text_node_id, "limit": 1},
                tool_ctx,
            )
            assert text_outputs.content["items"][0]["output_type"] == "TEXT_FRAGMENT"
            assert (
                text_outputs.content["items"][0]["summary"]
                == "只返回这段受控片段，不返回完整剧本文本。"
            )

            with pytest.raises(ToolExecutionError) as cross_output_exc:
                await registry.invoke(
                    "canvas.get_node_outputs",
                    1,
                    {"workflow_id": p2["workflow_id"], "node_id": p2["shot_node_id"]},
                    tool_ctx,
                )
            assert cross_output_exc.value.code == "TOOL_PROJECT_SCOPE_DENIED"


async def test_canvas_tools_approval_idempotency_conflict_move_and_arrange(tmp_path: Path) -> None:
    async with _client_and_app(tmp_path) as (client, app, settings):
        p1 = await _seed_project_with_shot_and_canvas(client)
        p2 = await _seed_project_with_shot_and_canvas(client)

        sess_res = await client.post(
            f"/api/v1/projects/{p1['project_id']}/agent-sessions",
            json={
                "profile_slug": "director",
                "title": "画布闭环会话",
                "context": [
                    {"target_type": "CANVAS", "target_id": p1["workflow_id"], "role": "PRIMARY"}
                ],
            },
        )
        assert sess_res.status_code == 201
        session_id = sess_res.json()["id"]

        # Start real message + run
        msg_res = await client.post(
            f"/api/v1/agent-sessions/{session_id}/messages",
            json={
                "content": "把角色林夏添加到当前画布作为引用节点",
                "canvas_context": {
                    "workspace_type": "CANVAS",
                    "episode_id": p1["episode_id"],
                    "workflow_id": p1["workflow_id"],
                    "canvas_revision": 2,
                    "selected_node_ids": [p1["shot_node_id"]],
                },
            },
        )
        assert msg_res.status_code == 202
        run_id = msg_res.json()["run"]["id"]

        worker = AgentRunWorker(
            settings=settings,
            database=app.state.database,
            runtime=CanvasCreateNodeRuntime(
                UUID(p1["workflow_id"]),
                "character",
                UUID(p1["character_id"]),
                "林夏（角色引用）",
            ),
            tool_registry=app.state.agent_tool_registry,
            skill_registry=app.state.agent_skill_registry,
        )

        p1_uuid = UUID(p1["project_id"])
        # Step 1: read canvas.get_state -> re-queue
        claimed_1 = await worker.claim_next_run(project_id=p1_uuid)
        assert claimed_1 == UUID(run_id)
        await worker.process_run(claimed_1)
        # Step 2: request canvas.create_reference_node -> waiting_approval
        claimed_2 = await worker.claim_next_run(project_id=p1_uuid)
        assert claimed_2 == UUID(run_id)
        await worker.process_run(claimed_2)

        run_check = await client.get(f"/api/v1/agent-runs/{run_id}")
        assert run_check.json()["status"] == "waiting_approval"

        approvals_res = await client.get(
            f"/api/v1/agent-approvals?status=pending&project_id={p1['project_id']}"
        )
        assert approvals_res.status_code == 200
        approvals = approvals_res.json()
        assert len(approvals) == 1
        assert approvals[0]["tool_id"] == "canvas.create_reference_node"

        # Approve!
        decide_res = await client.post(
            f"/api/v1/agent-approvals/{approvals[0]['id']}/decide?project_id={p1['project_id']}",
            json={"decision": "approved", "note": "确认添加到画布"},
        )
        assert decide_res.status_code == 200

        # Step 3: execute approved tool -> re-queue -> Step 4: complete
        claimed_3 = await worker.claim_next_run(project_id=p1_uuid)
        assert claimed_3 == UUID(run_id)
        await worker.process_run(claimed_3)
        claimed_4 = await worker.claim_next_run(project_id=p1_uuid)
        assert claimed_4 == UUID(run_id)
        await worker.process_run(claimed_4)

        run_done = await client.get(f"/api/v1/agent-runs/{run_id}")
        assert run_done.json()["status"] == "completed"

        links_res = await client.get(
            f"/api/v1/agent-runs/{run_id}/business-links?project_id={p1['project_id']}"
        )
        assert links_res.status_code == 200
        links = links_res.json()
        assert any(
            link["target_type"] == "CANVAS_NODE" and "?focusNodeId=" in link["route"]
            for link in links
        )
        created_node_id = next(
            link["target_id"] for link in links if link["target_type"] == "CANVAS_NODE"
        )

        # Verify canvas actually persisted the new node
        canvas_after = (await client.get(f"/api/v1/workflows/{p1['workflow_id']}/canvas")).json()
        assert canvas_after["workflow"]["revision"] == 3
        assert any(node["id"] == created_node_id for node in canvas_after["nodes"])

        # Direct tool invocation tests: pagination, auth, idempotency, conflict, move, arrange
        registry = app.state.agent_tool_registry
        with pytest.raises(ToolExecutionError) as exc_info:
            registry.resolve("canvas.delete_nodes", 1)
        assert exc_info.value.code == "TOOL_NOT_REGISTERED"

        async with app.state.database.session_factory() as db_session:
            tool_ctx = ToolContext(
                session=db_session,
                settings=settings,
                organization_id=DEFAULT_ORGANIZATION_ID,
                project_id=UUID(p1["project_id"]),
                run_id=UUID(run_id),
                session_id=UUID(session_id),
                user_ref="development-user",
                profile_slug="director",
                idempotency_key="idem-direct-test-001",
            )

            # Paginated list_nodes
            listed = await registry.invoke(
                "canvas.list_nodes",
                1,
                {"workflow_id": p1["workflow_id"], "offset": 0, "limit": 2},
                tool_ctx,
            )
            assert listed.content["total"] == 3
            assert len(listed.content["items"]) == 2
            assert listed.content["has_more"] is True

            node_detail = await registry.invoke(
                "canvas.get_node",
                1,
                {
                    "workflow_id": p1["workflow_id"],
                    "node_id": p1["shot_node_id"],
                },
                tool_ctx,
            )
            assert node_detail.content["business_detail"]["kind"] == "SHOT"
            assert (
                node_detail.content["business_detail"]["visual_action"] == "林夏推开铁门，雨声倾盆"
            )
            assert node_detail.content["business_detail"]["shot_size"] == "CLOSE_UP"

            # Cross-project read denied
            with pytest.raises(ToolExecutionError) as cross_exc:
                await registry.invoke(
                    "canvas.get_state",
                    1,
                    {"workflow_id": p2["workflow_id"]},
                    tool_ctx,
                )
            assert cross_exc.value.code == "TOOL_PROJECT_SCOPE_DENIED"

            # Revision conflict rejected (base_revision=1 when current is 3)
            with pytest.raises(ToolExecutionError) as rev_exc:
                await registry.invoke(
                    "canvas.create_reference_node",
                    1,
                    {
                        "workflow_id": p1["workflow_id"],
                        "ref_kind": "script",
                        "ref_id": p1["script_id"],
                        "name": "冲突剧本节点",
                        "base_revision": 1,
                        "idempotency_key": "idem-conflict-001",
                    },
                    tool_ctx,
                )
            assert rev_exc.value.code == "WORKFLOW_REVISION_CONFLICT"

            # Idempotent create_reference_node: same idempotency_key twice -> same node_id
            first_create = await registry.invoke(
                "canvas.create_reference_node",
                1,
                {
                    "workflow_id": p1["workflow_id"],
                    "ref_kind": "script",
                    "ref_id": p1["script_id"],
                    "name": "幂等剧本节点",
                    "base_revision": 3,
                    "idempotency_key": "idem-script-001",
                },
                tool_ctx,
            )
            await db_session.commit()
            second_create = await registry.invoke(
                "canvas.create_reference_node",
                1,
                {
                    "workflow_id": p1["workflow_id"],
                    "ref_kind": "script",
                    "ref_id": p1["script_id"],
                    "name": "幂等剧本节点",
                    "base_revision": 3,
                    "idempotency_key": "idem-script-001",
                },
                tool_ctx,
            )
            assert first_create.content["node_id"] == second_create.content["node_id"]
            assert second_create.content["idempotent_replay"] is True

            existing_reference = await registry.invoke(
                "canvas.create_reference_node",
                1,
                {
                    "workflow_id": p1["workflow_id"],
                    "ref_kind": "script",
                    "ref_id": p1["script_id"],
                    "name": "幂等剧本节点",
                    "base_revision": 3,
                    "idempotency_key": "idem-script-different-invocation",
                },
                tool_ctx,
            )
            assert existing_reference.content["node_id"] == first_create.content["node_id"]
            assert existing_reference.content["existing_business_reference"] is True

            # Move nodes persisted via Workflow Use Case
            moved = await registry.invoke(
                "canvas.move_nodes",
                1,
                {
                    "workflow_id": p1["workflow_id"],
                    "base_revision": 4,
                    "moves": [
                        {
                            "node_id": p1["shot_node_id"],
                            "position_x": 555,
                            "position_y": 333,
                        }
                    ],
                    "idempotency_key": "idem-move-001",
                },
                tool_ctx,
            )
            await db_session.commit()
            assert moved.content["workflow_revision"] == 5

            # Arrange canvas persisted via Workflow Use Case
            arranged = await registry.invoke(
                "canvas.arrange_canvas",
                1,
                {
                    "workflow_id": p1["workflow_id"],
                    "base_revision": 5,
                    "direction": "horizontal",
                    "idempotency_key": "idem-arrange-001",
                },
                tool_ctx,
            )
            await db_session.commit()
            assert arranged.content["workflow_revision"] == 6
            assert arranged.content["arranged_count"] == 4


async def test_canvas_media_request_requires_approval_and_returns_candidate_reference(
    tmp_path: Path,
) -> None:
    settings = Settings(
        environment="test",
        database_url=os.environ["TEST_DATABASE_URL"],
        redis_url=os.environ.get("TEST_REDIS_URL", "redis://127.0.0.1:6379/1"),
        media_root=str(tmp_path / "media"),
        enable_dev_simulated_video=True,
        simulated_video_delay_ms=0,
        simulated_video_task_timeout_seconds=20,
        production_worker_heartbeat_seconds=1,
        agent_provider="openai",
        agent_model="gpt-4o-mini",
        agent_api_key="",
        agent_approval_ttl_seconds=300,
    )
    async with _client_and_app_with(settings) as (client, app, _settings):
        data = await _seed_project_with_shot_and_canvas(client)
        project_id = UUID(data["project_id"])
        workflow_id = UUID(data["workflow_id"])
        shot_node_id = UUID(data["shot_node_id"])

        session_res = await client.post(
            f"/api/v1/projects/{data['project_id']}/agent-sessions",
            json={
                "profile_slug": "director",
                "title": "画布媒体生成",
                "context": [
                    {
                        "target_type": "CANVAS",
                        "target_id": data["workflow_id"],
                        "role": "PRIMARY",
                    },
                    {
                        "target_type": "CANVAS_NODE",
                        "target_id": data["shot_node_id"],
                        "role": "REFERENCE",
                    },
                ],
            },
        )
        assert session_res.status_code == 201, session_res.text
        session_id = session_res.json()["id"]

        message_res = await client.post(
            f"/api/v1/agent-sessions/{session_id}/messages",
            json={
                "content": "为当前镜头创建视频生成任务",
                "canvas_context": {
                    "workspace_type": "CANVAS",
                    "episode_id": data["episode_id"],
                    "workflow_id": data["workflow_id"],
                    "canvas_revision": 2,
                    "selected_node_ids": [data["shot_node_id"]],
                },
            },
        )
        assert message_res.status_code == 202, message_res.text
        run_id = UUID(message_res.json()["run"]["id"])

        worker = AgentRunWorker(
            settings=settings,
            database=app.state.database,
            runtime=CanvasMediaRequestRuntime(workflow_id, shot_node_id),
            tool_registry=app.state.agent_tool_registry,
            skill_registry=app.state.agent_skill_registry,
        )

        async with app.state.database.session_factory() as db_session:
            direct_ctx = ToolContext(
                session=db_session,
                settings=settings,
                organization_id=DEFAULT_ORGANIZATION_ID,
                project_id=project_id,
                run_id=run_id,
                session_id=UUID(session_id),
                user_ref="development-user",
                profile_slug="director",
            )
            direct_plan, _ = await agent_media_tools._build_video_plan(
                direct_ctx,
                workflow_id,
                shot_node_id,
            )
            assert direct_plan["default_model_id"]
            approval_payload = agent_media_tools.CanvasVideoRequestInput(
                workflow_id=workflow_id,
                node_id=shot_node_id,
                goal="雨夜仓库中的镜头缓慢推进，保持角色连续性",
                model_id=UUID(direct_plan["default_model_id"]),
                generation_mode="TEXT_TO_VIDEO",
                width=960,
                height=540,
                duration_seconds=5,
                fps=30,
                audio_enabled=True,
                video_count=1,
                output_format="mp4",
            )
            direct_summary = await agent_media_tools._approval_summary_video(
                direct_ctx,
                approval_payload,
            )
            assert "SIMULATED" in direct_summary
            assert "格式 MP4" in direct_summary
            image_summary = agent_media_tools._approval_text_image(
                agent_media_tools.CanvasImageRequestInput(
                    workflow_id=workflow_id,
                    node_id=shot_node_id,
                    goal="角色定妆图审批参数",
                    quality="HIGH",
                    output_format="webp",
                ),
                {
                    "source": {"name": "镜头03", "version_label": "v1"},
                    "selected_model": {
                        "display_name": "服务端图片模型",
                        "provider_key": "ark",
                    },
                    "purpose": "SHOT_FIRST_FRAME",
                    "cost_status": "LEDGER_UNAVAILABLE",
                },
            )
            assert "质量 HIGH" in image_summary
            assert "格式 WEBP" in image_summary
            image_plan, image_job = await agent_media_tools._build_image_plan(
                direct_ctx,
                workflow_id,
                shot_node_id,
            )
            assert image_plan["supported"] is False
            assert image_plan["default_model_id"] is None
            assert image_job is None
            with pytest.raises(ToolExecutionError) as image_gate:
                await agent_media_tools._request_image(
                    direct_ctx,
                    agent_media_tools.CanvasImageRequestInput(
                        workflow_id=workflow_id,
                        node_id=shot_node_id,
                        goal="缺少图片 Provider 时必须失败关闭",
                    ),
                )
            assert image_gate.value.code in {
                "MEDIA_MODEL_NOT_AVAILABLE",
                "MEDIA_PROVIDER_NOT_CONFIGURED",
            }
            disabled_video = next(
                model for model in direct_plan["models"] if not model["available"]
            )
            with pytest.raises(ToolExecutionError) as disabled_gate:
                await agent_media_tools._request_video(
                    direct_ctx,
                    agent_media_tools.CanvasVideoRequestInput(
                        workflow_id=workflow_id,
                        node_id=shot_node_id,
                        goal="未验证视频模型必须失败关闭",
                        model_id=UUID(disabled_video["id"]),
                    ),
                )
            assert disabled_gate.value.code == "MEDIA_MODEL_NOT_AVAILABLE"

        with pytest.raises(ValidationError):
            agent_media_tools.CanvasVideoRequestInput.model_validate(
                {
                    "workflow_id": str(workflow_id),
                    "node_id": str(shot_node_id),
                    "goal": "客户端不得传入 Provider 密钥",
                    "provider_key": "ark",
                    "api_key": "not-allowed",
                    "base_url": "https://invalid.example",
                }
            )

        async with app.state.database.session_factory() as db_session:
            job_count_before = await db_session.scalar(
                select(MediaGenerationJob.id).where(MediaGenerationJob.project_id == project_id)
            )
        assert job_count_before is None

        claimed = await worker.claim_next_run(project_id=project_id)
        if claimed != run_id:
            run_detail = (await client.get(f"/api/v1/agent-runs/{run_id}")).json()
            steps_detail = (await client.get(f"/api/v1/agent-runs/{run_id}/steps")).json()
            pytest.fail(f"计划步骤未重新排队：run={run_detail}, steps={steps_detail}")
        await worker.process_run(claimed)
        async with app.state.database.session_factory() as db_session:
            assert (
                await db_session.scalar(
                    select(MediaGenerationJob.id).where(MediaGenerationJob.project_id == project_id)
                )
            ) is None

        claimed = await worker.claim_next_run(project_id=project_id)
        if claimed != run_id:
            run_detail = (await client.get(f"/api/v1/agent-runs/{run_id}")).json()
            steps_detail = (await client.get(f"/api/v1/agent-runs/{run_id}/steps")).json()
            pytest.fail(f"媒体请求步骤未重新排队：run={run_detail}, steps={steps_detail}")
        await worker.process_run(claimed)
        run_waiting = (await client.get(f"/api/v1/agent-runs/{run_id}")).json()
        if run_waiting["status"] != "waiting_approval":
            steps_detail = (await client.get(f"/api/v1/agent-runs/{run_id}/steps")).json()
            pytest.fail(f"媒体请求未进入审批：run={run_waiting}, steps={steps_detail}")

        approvals = await client.get(
            f"/api/v1/agent-approvals?status=pending&project_id={data['project_id']}"
        )
        assert approvals.status_code == 200
        pending = approvals.json()
        assert len(pending) == 1
        assert pending[0]["tool_id"] == "media.request_canvas_video"
        assert "SIMULATED" in pending[0]["impact_summary"]
        assert "格式 MP4" in pending[0]["impact_summary"]
        assert data["shot_id"] not in pending[0]["impact_summary"]

        async with app.state.database.session_factory() as db_session:
            assert (
                await db_session.scalar(
                    select(MediaGenerationJob.id).where(MediaGenerationJob.project_id == project_id)
                )
            ) is None

        decision = await client.post(
            f"/api/v1/agent-approvals/{pending[0]['id']}/decide?project_id={data['project_id']}",
            json={"decision": "approved", "note": "确认创建模拟视频任务"},
        )
        assert decision.status_code == 200

        claimed = await worker.claim_next_run(project_id=project_id)
        assert claimed == run_id
        await worker.process_run(claimed)

        jobs_res = await client.get(
            f"/api/v1/projects/{data['project_id']}/media/context-video-generation/jobs"
        )
        assert jobs_res.status_code == 200
        jobs = jobs_res.json()["items"]
        if len(jobs) != 1:
            run_detail = (await client.get(f"/api/v1/agent-runs/{run_id}")).json()
            steps_detail = (await client.get(f"/api/v1/agent-runs/{run_id}/steps")).json()
            pytest.fail(f"审批后未创建任务：run={run_detail}, steps={steps_detail}")
        assert len(jobs) == 1
        job = jobs[0]
        assert job["status"] == "QUEUED"
        assert job["simulation_only"] is True
        assert job["cost_status"] == "SIMULATED_NO_CHARGE"

        canvas_after_request = (
            await client.get(f"/api/v1/workflows/{data['workflow_id']}/canvas")
        ).json()
        task_nodes = [
            node
            for node in canvas_after_request["nodes"]
            if node["node_type_id"] == "business.task"
            and node["business_ref"]["id"] == job["production_task_id"]
        ]
        assert len(task_nodes) == 1
        task_node_id = task_nodes[0]["id"]
        assert "镜头03" in task_nodes[0]["generation_source"]["relation_label"]
        configs = {item["node_id"]: item for item in canvas_after_request["node_configs"]}
        assert configs[task_node_id]["output_config"]["generation_source_node_id"] == str(
            shot_node_id
        )

        links_res = await client.get(
            f"/api/v1/agent-runs/{run_id}/business-links?project_id={data['project_id']}"
        )
        assert links_res.status_code == 200
        assert any(
            item["target_type"] == "CANVAS_NODE" and item["target_id"] == task_node_id
            for item in links_res.json()
        )

        claimed = await worker.claim_next_run(project_id=project_id)
        assert claimed == run_id
        await worker.process_run(claimed)
        run_done = (await client.get(f"/api/v1/agent-runs/{run_id}")).json()
        assert run_done["status"] == "completed"

        production_worker = ProductionWorker(database=app.state.database, settings=settings)
        assert await production_worker.run_once(project_id=project_id) is True

        job_detail = await client.get(
            f"/api/v1/projects/{data['project_id']}/media/context-video-generation/jobs/{job['id']}"
        )
        assert job_detail.status_code == 200
        completed_job = job_detail.json()
        assert completed_job["status"] == "SIMULATED_SUCCEEDED"
        assert len(completed_job["outputs"]) == 1
        output = completed_job["outputs"][0]

        sync_res = await client.post(
            f"/api/v1/projects/{data['project_id']}/workflows/{data['workflow_id']}"
            "/generation-references/sync",
            headers={"Idempotency-Key": "canvas-media-sync-001"},
            json={
                "source_node_id": data["shot_node_id"],
                "job_ids": [job["id"]],
            },
        )
        assert sync_res.status_code == 200, sync_res.text
        synced = sync_res.json()
        assert synced["changed"] is True
        candidate_items = [item for item in synced["items"] if item["reference_kind"] == "media"]
        assert len(candidate_items) == 1
        assert candidate_items[0]["media_id"] == output["media_id"]

        canvas_final = (await client.get(f"/api/v1/workflows/{data['workflow_id']}/canvas")).json()
        candidate_nodes = [
            node
            for node in canvas_final["nodes"]
            if node["node_type_id"] == "business.media"
            and node["business_ref"]["id"] == output["media_id"]
        ]
        assert len(candidate_nodes) == 1
        candidate = candidate_nodes[0]
        assert candidate["generation_source"]["relation_label"] == "来源：镜头03 v1"
        generation = candidate["business_projection"]["generation"]
        assert generation["job_id"] == job["id"]
        assert generation["media_type"] == "VIDEO"
        assert generation["status"] == "SIMULATED_SUCCEEDED"
        assert generation["simulation_only"] is True
        assert generation["adoption_status"] == "PENDING"
        assert candidate["business_projection"]["thumbnail_url"].endswith("/content")

        candidate_config = next(
            item for item in canvas_final["node_configs"] if item["node_id"] == candidate["id"]
        )
        assert candidate_config["output_config"]["generation_source_node_id"] == str(shot_node_id)
        assert candidate_config["output_config"]["generation_job_id"] == job["id"]
        assert candidate_config["output_config"]["generation_output_id"] == output["id"]

        replay = await client.post(
            f"/api/v1/projects/{data['project_id']}/workflows/{data['workflow_id']}"
            "/generation-references/sync",
            headers={"Idempotency-Key": "canvas-media-sync-002"},
            json={
                "source_node_id": data["shot_node_id"],
                "job_ids": [job["id"]],
            },
        )
        assert replay.status_code == 200
        assert replay.json()["changed"] is False
        assert replay.json()["workflow_revision"] == canvas_final["workflow"]["revision"]
        assert replay.json()["idempotent_replay"] is True

        async with app.state.database.session_factory() as db_session:
            assert await db_session.scalar(
                select(MediaGenerationJob.id).where(MediaGenerationJob.project_id == project_id)
            ) == UUID(job["id"])
            task = await db_session.scalar(
                select(ProductionTask).where(ProductionTask.id == UUID(job["production_task_id"]))
            )
            assert task is not None
            assert task.status == "SUCCEEDED"
            task_node_rows = list(
                (
                    await db_session.scalars(
                        select(WorkflowNode).where(
                            WorkflowNode.workflow_id == workflow_id,
                            WorkflowNode.ref_type == "task",
                        )
                    )
                ).all()
            )
            assert len(task_node_rows) == 1
            task_config = await db_session.scalar(
                select(WorkflowNodeConfig).where(WorkflowNodeConfig.node_id == UUID(task_node_id))
            )
            assert task_config is not None
