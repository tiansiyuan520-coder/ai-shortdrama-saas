import os
from collections.abc import AsyncIterator
from contextlib import asynccontextmanager
from datetime import UTC, datetime, timedelta
from hashlib import sha256
from pathlib import Path
from typing import Any
from uuid import UUID

import pytest
from httpx import ASGITransport, AsyncClient
from sqlalchemy import func, select, update

from app.application.agent_tools import ToolContext, ToolExecutionError
from app.application.agent_worker import AgentRunWorker
from app.core.config import Settings
from app.infrastructure.database import Database
from app.infrastructure.database_models import (
    DEFAULT_ORGANIZATION_ID,
    AgentApproval,
    AgentInvocationBusinessLink,
    AgentToolInvocation,
    Script,
)
from app.infrastructure.production_governance_models import Prompt, ReviewDecision
from app.infrastructure.pydantic_ai_runtime import AgentRuntimeError
from app.main import create_app
from app.schemas.agent import AgentDecision, AgentRuntimeResult, AgentToolCall

pytestmark = pytest.mark.integration


class NoopCache:
    async def check(self) -> float:
        return 1.0

    async def aclose(self) -> None:
        return None


class ScriptedRuntime:
    """Test-only runtime for persistence and approval behavior, never a phase acceptance model."""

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
        prior = request.prior_results
        tools = [item["tool"] for item in prior]
        decision: AgentDecision
        if "project.get_context" not in tools:
            decision = AgentDecision(
                kind="tool_call",
                plan_summary="读取当前项目上下文。",
                tool_call=AgentToolCall(
                    tool_id="project.get_context",
                    tool_version=1,
                    arguments={},
                ),
            )
        elif "script.create_draft" not in tools:
            decision = AgentDecision(
                kind="tool_call",
                plan_summary="创建剧本草稿，等待人工审批。",
                tool_call=AgentToolCall(
                    tool_id="script.create_draft",
                    tool_version=1,
                    arguments={
                        "title": "逆光追凶",
                        "description": "三集都市悬疑短剧",
                        "content": "林夏在一场雨夜旧案中追查失踪的录音笔。",
                    },
                ),
            )
        elif sum(tool == "episode.create_draft" for tool in tools) < 3:
            episode_no = sum(tool == "episode.create_draft" for tool in tools) + 1
            script_result = next(
                item["result"] for item in prior if item["tool"] == "script.create_draft"
            )
            decision = AgentDecision(
                kind="tool_call",
                plan_summary=f"创建第 {episode_no} 集分集草稿。",
                tool_call=AgentToolCall(
                    tool_id="episode.create_draft",
                    tool_version=1,
                    arguments={
                        "script_id": script_result["id"],
                        "title": ["雨夜重启", "旧报真相", "逆光追凶"][episode_no - 1],
                        "summary": f"第 {episode_no} 集梗概",
                        "content": f"第 {episode_no} 集真实分集草稿",
                        "duration_seconds": 90,
                    },
                ),
            )
        elif "asset.create_character" not in tools:
            decision = AgentDecision(
                kind="tool_call",
                plan_summary="从剧本中提取主要角色并创建角色资产。",
                tool_call=AgentToolCall(
                    tool_id="asset.create_character",
                    tool_version=1,
                    arguments={
                        "name": "林夏",
                        "role": "主角",
                        "summary": "追查旧案的记者",
                        "personality": "冷静执着",
                        "appearance": "黑色风衣，短发",
                        "background": "曾因报道事故离开新闻行业",
                    },
                ),
            )
        elif "workflow.get_state" not in tools:
            decision = AgentDecision(
                kind="tool_call",
                plan_summary="读取当前工作流结构，准备创建剧本引用节点。",
                tool_call=AgentToolCall(
                    tool_id="workflow.get_state",
                    tool_version=1,
                    arguments={},
                ),
            )
        elif "canvas.create_reference_node" not in tools:
            workflow_result = next(
                item["result"] for item in prior if item["tool"] == "workflow.get_state"
            )
            script_result = next(
                item["result"] for item in prior if item["tool"] == "script.create_draft"
            )
            decision = AgentDecision(
                kind="tool_call",
                plan_summary="通过 Canvas Command Service 创建剧本业务引用节点。",
                tool_call=AgentToolCall(
                    tool_id="canvas.create_reference_node",
                    tool_version=1,
                    arguments={
                        "workflow_id": workflow_result["workflow"]["id"],
                        "ref_kind": "script",
                        "ref_id": script_result["id"],
                        "name": f"剧本 · {script_result['title']}",
                        "position_x": 120,
                        "position_y": 80,
                    },
                ),
            )
        else:
            decision = AgentDecision(
                kind="complete",
                plan_summary="真实业务写入与画布引用已完成。",
                message="已创建 1 个剧本、3 个分集、角色资产林夏和 1 个画布剧本引用节点。",
            )
        return AgentRuntimeResult(
            decision=decision,
            model_name="test-only-runtime",
            input_tokens=20,
            output_tokens=10,
            duration_ms=1,
            plan={"summary": decision.plan_summary},
        )


class MissingProviderRuntime:
    async def decide(self, request: Any, *, cancellation: Any, event_handler: Any = None) -> Any:
        if event_handler:
            await event_handler("model.started", {"provider_configured": False})
        raise AgentRuntimeError(
            "MODEL_PROVIDER_NOT_CONFIGURED",
            "未配置真实文本模型",
        )


class ScopeDeniedRuntime:
    def __init__(self, tool_id: str) -> None:
        self.tool_id = tool_id

    async def decide(
        self,
        request: Any,
        *,
        cancellation: Any,
        event_handler: Any = None,
    ) -> AgentRuntimeResult:
        assert cancellation.is_cancelled() is False
        if event_handler:
            await event_handler("model.started", {"scope_test": True})
        return AgentRuntimeResult(
            decision=AgentDecision(
                kind="tool_call",
                plan_summary=f"尝试越权调用 {self.tool_id}。",
                tool_call=AgentToolCall(
                    tool_id=self.tool_id,
                    tool_version=1,
                    arguments={},
                ),
            ),
            model_name="scope-test-runtime",
            input_tokens=1,
            output_tokens=1,
            duration_ms=1,
            plan={"scope_test": request.profile_slug},
        )


class SingleWriteRuntime:
    async def decide(
        self,
        request: Any,
        *,
        cancellation: Any,
        event_handler: Any = None,
    ) -> AgentRuntimeResult:
        assert cancellation.is_cancelled() is False
        if event_handler:
            await event_handler("model.started", {"single_write_test": True})
        if any(item["tool"] == "script.create_draft" for item in request.prior_results):
            decision = AgentDecision(
                kind="complete",
                plan_summary="写操作已完成。",
                message="已完成一次真实剧本草稿写入。",
            )
        else:
            decision = AgentDecision(
                kind="tool_call",
                plan_summary="创建一个需要审批的剧本草稿。",
                tool_call=AgentToolCall(
                    tool_id="script.create_draft",
                    tool_version=1,
                    arguments={
                        "title": "Worker 重启幂等测试",
                        "description": "只允许创建一个剧本",
                        "content": "真实 PostgreSQL 持久化验证。",
                    },
                ),
            )
        return AgentRuntimeResult(
            decision=decision,
            model_name="single-write-test-runtime",
            input_tokens=20,
            output_tokens=10,
            duration_ms=1,
            plan={"summary": decision.plan_summary},
        )


@asynccontextmanager
async def agent_client(
    settings: Settings,
    database: Database,
    runtime: ScriptedRuntime,
) -> AsyncIterator[AsyncClient]:
    app = create_app(
        settings=settings,
        database=database,
        cache=NoopCache(),  # type: ignore[arg-type]
        agent_runtime=runtime,
    )
    async with app.router.lifespan_context(app):
        transport = ASGITransport(app=app)
        async with AsyncClient(transport=transport, base_url="http://agent", timeout=30) as client:
            yield client


def settings_for(tmp_path: Path) -> Settings:
    return Settings(
        environment="test",
        database_url=os.environ["TEST_DATABASE_URL"],
        database_pool_size=1,
        media_root=str(tmp_path / "media"),
        agent_heartbeat_seconds=5,
        agent_lease_seconds=30,
        agent_provider="openai",
        agent_model="",
        agent_base_url="",
        agent_api_key="",
        agent_thinking_enabled=False,
    )


def worker_for(
    settings: Settings, database: Database, app: Any, runtime: ScriptedRuntime
) -> AgentRunWorker:
    return AgentRunWorker(
        settings=settings,
        database=database,
        runtime=runtime,
        tool_registry=app.state.agent_tool_registry,
        skill_registry=app.state.agent_skill_registry,
    )


async def create_project(client: AsyncClient) -> dict[str, Any]:
    response = await client.post(
        "/api/v1/projects",
        json={
            "name": "Agent 第四阶段集成验收",
            "genre": "都市悬疑",
            "style": "冷峻电影感",
            "target_audience": "年轻观众",
            "planned_episode_count": 3,
            "episode_duration_seconds": 90,
            "status": "planning",
        },
    )
    assert response.status_code == 201, response.text
    return response.json()


@pytest.mark.skipif(
    not os.getenv("TEST_DATABASE_URL"),
    reason="TEST_DATABASE_URL is not configured",
)
async def test_agent_session_run_approvals_persistence_and_recovery(tmp_path: Path) -> None:
    settings = settings_for(tmp_path)
    database = Database(settings)
    runtime = ScriptedRuntime()
    try:
        async with agent_client(settings, database, runtime) as client:
            project = await create_project(client)
            project_id = project["id"]
            workflow_response = await client.post(
                f"/api/v1/projects/{project_id}/workflows",
                json={"name": "Agent 创作流程", "description": "画布引用节点验收"},
            )
            assert workflow_response.status_code == 201, workflow_response.text
            workflow_id = workflow_response.json()["id"]
            profiles = await client.get("/api/v1/agent-profiles")
            assert profiles.status_code == 200
            assert {item["slug"] for item in profiles.json()} == {
                "director",
                "writer",
                "visual_director",
                "reviewer",
            }
            assert all(item["provider_configured"] is False for item in profiles.json())

            created_session = await client.post(
                f"/api/v1/projects/{project_id}/agent-sessions",
                json={"profile_slug": "director", "title": "端到端结构测试"},
            )
            assert created_session.status_code == 201, created_session.text
            created_session_body = created_session.json()
            session_id = created_session_body["id"]
            assert created_session_body["model_policy"]["provider"] == "openai"
            assert created_session_body["model_policy"]["thinking_enabled"] is False

            posted = await client.post(
                f"/api/v1/agent-sessions/{session_id}/messages",
                json={
                    "content": "请基于当前项目，创建一个新剧本，规划 3 集内容，并提取主要角色。",
                    "skill_ids": ["short-drama-script-development", "episode-planning"],
                },
            )
            assert posted.status_code == 202, posted.text
            run_id = posted.json()["run"]["id"]

            app = client._transport.app  # type: ignore[attr-defined]
            terminal_status = ""
            for _ in range(30):
                worker = worker_for(settings, database, app, runtime)
                await worker.run_once()
                run_response = await client.get(f"/api/v1/agent-runs/{run_id}")
                run = run_response.json()
                terminal_status = run["status"]
                if terminal_status == "waiting_approval":
                    approvals = await client.get(
                        f"/api/v1/agent-approvals?status=pending&project_id={project_id}"
                    )
                    assert approvals.status_code == 200
                    assert len(approvals.json()) >= 1
                    approval = approvals.json()[0]
                    decided = await client.post(
                        f"/api/v1/agent-approvals/{approval['id']}/decide?project_id={project_id}",
                        json={"decision": "approved", "note": "集成测试批准真实业务写入"},
                    )
                    assert decided.status_code == 200, decided.text
                if terminal_status in {"completed", "failed", "cancelled"}:
                    break

            assert terminal_status == "completed", run
            messages = await client.get(f"/api/v1/agent-sessions/{session_id}/messages")
            assert messages.status_code == 200
            assert [item["role"] for item in messages.json()] == ["user", "assistant"]
            assert "3 个分集" in messages.json()[-1]["content"]

            scripts = await client.get(f"/api/v1/projects/{project_id}/scripts")
            script_rows = scripts.json()["items"]
            assert len(script_rows) == 1
            links = await client.get(
                f"/api/v1/agent-runs/{run_id}/business-links?project_id={project_id}"
            )
            assert links.status_code == 200, links.text
            assert any(
                item["target_type"] == "SCRIPT" and item["target_id"] == script_rows[0]["id"]
                for item in links.json()
            )
            episodes = await client.get(
                f"/api/v1/projects/{project_id}/episodes?script_id={script_rows[0]['id']}"
            )
            assert episodes.json()["total"] == 3
            assets = await client.get(f"/api/v1/projects/{project_id}/assets?asset_type=character")
            assert assets.json()["total"] == 1
            assert assets.json()["items"][0]["name"] == "林夏"

            canvas = await client.get(f"/api/v1/workflows/{workflow_id}/canvas")
            assert canvas.status_code == 200, canvas.text
            assert canvas.json()["node_total"] == 1
            node = canvas.json()["nodes"][0]
            assert node["node_type_id"] == "business.script"
            assert node["business_ref"]["id"] == script_rows[0]["id"]
            assert node["business_ref"]["resolved"] is True

            other_project = await client.post(
                "/api/v1/projects",
                json={"name": "跨项目拒绝测试", "planned_episode_count": 1},
            )
            other_project_id = other_project.json()["id"]
            other_workflow = await client.post(
                f"/api/v1/projects/{other_project_id}/workflows",
                json={"name": "其他项目工作流"},
            )
            async with database.session_factory() as db:
                cross_project_context = ToolContext(
                    session=db,
                    settings=settings,
                    organization_id=DEFAULT_ORGANIZATION_ID,
                    project_id=UUID(project_id),
                    run_id=UUID(run_id),
                    session_id=UUID(session_id),
                    user_ref="development-user",
                    profile_slug="director",
                )
                with pytest.raises(ToolExecutionError) as cross_project:
                    await app.state.agent_tool_registry.invoke(
                        "canvas.create_reference_node",
                        1,
                        {
                            "workflow_id": other_workflow.json()["id"],
                            "ref_kind": "script",
                            "ref_id": script_rows[0]["id"],
                            "name": "不应创建",
                        },
                        cross_project_context,
                    )
                assert cross_project.value.code == "TOOL_PROJECT_SCOPE_DENIED"
            other_canvas = await client.get(
                f"/api/v1/workflows/{other_workflow.json()['id']}/canvas"
            )
            assert other_canvas.json()["node_total"] == 0

            steps = await client.get(f"/api/v1/agent-runs/{run_id}/steps")
            events = await client.get(f"/api/v1/agent-runs/{run_id}/events")
            approvals = await client.get(
                f"/api/v1/agent-approvals?status=approved&project_id={project_id}"
            )
            assert {item["step_type"] for item in steps.json()} == {"model_call", "tool_call"}
            assert len(approvals.json()) == 6
            event_types = {item["event_type"] for item in events.json()}
            assert {
                "run.queued",
                "run.completed",
                "approval.approved",
                "tool.succeeded",
            } <= event_types

            persisted = await client.get(f"/api/v1/agent-runs/{run_id}")
            assert persisted.json()["input_tokens"] > 0
            assert persisted.json()["output_tokens"] > 0
    finally:
        await database.dispose()


@pytest.mark.skipif(
    not os.getenv("TEST_DATABASE_URL"),
    reason="TEST_DATABASE_URL is not configured",
)
async def test_agent_approval_rejection_and_cancel_stop_next_steps(tmp_path: Path) -> None:
    settings = settings_for(tmp_path)
    database = Database(settings)
    runtime = ScriptedRuntime()
    try:
        async with agent_client(settings, database, runtime) as client:
            project = await create_project(client)
            project_id = project["id"]
            app = client._transport.app  # type: ignore[attr-defined]

            session_response = await client.post(
                f"/api/v1/projects/{project_id}/agent-sessions",
                json={"profile_slug": "director", "title": "审批拒绝测试"},
            )
            session_id = session_response.json()["id"]
            posted = await client.post(
                f"/api/v1/agent-sessions/{session_id}/messages",
                json={"content": "创建一个剧本并规划分集。"},
            )
            run_id = posted.json()["run"]["id"]
            for _ in range(4):
                await worker_for(settings, database, app, runtime).run_once()
                run = (await client.get(f"/api/v1/agent-runs/{run_id}")).json()
                if run["status"] == "waiting_approval":
                    break
            assert run["status"] == "waiting_approval"
            pending = await client.get(
                f"/api/v1/agent-approvals?status=pending&project_id={project_id}"
            )
            rejected = await client.post(
                f"/api/v1/agent-approvals/{pending.json()[0]['id']}/decide?project_id={project_id}",
                json={"decision": "rejected", "note": "验收拒绝路径"},
            )
            assert rejected.status_code == 200
            after_reject = await client.get(f"/api/v1/agent-runs/{run_id}")
            assert after_reject.json()["status"] == "cancelled"
            steps_after_reject = await client.get(f"/api/v1/agent-runs/{run_id}/steps")
            assert any(item["status"] == "skipped" for item in steps_after_reject.json())

            session_two = await client.post(
                f"/api/v1/projects/{project_id}/agent-sessions",
                json={"profile_slug": "director", "title": "取消测试"},
            )
            posted_two = await client.post(
                f"/api/v1/agent-sessions/{session_two.json()['id']}/messages",
                json={"content": "读取项目后等待。"},
            )
            run_two_id = posted_two.json()["run"]["id"]
            cancelled = await client.post(f"/api/v1/agent-runs/{run_two_id}/cancel")
            assert cancelled.status_code == 200
            assert cancelled.json()["status"] == "cancelled"
            assert await worker_for(settings, database, app, runtime).run_once() is False

            session_three = await client.post(
                f"/api/v1/projects/{project_id}/agent-sessions",
                json={"profile_slug": "director", "title": "审批超时测试"},
            )
            posted_three = await client.post(
                f"/api/v1/agent-sessions/{session_three.json()['id']}/messages",
                json={"content": "创建需要审批的剧本。"},
            )
            run_three_id = posted_three.json()["run"]["id"]
            for _ in range(4):
                await worker_for(settings, database, app, runtime).run_once()
                run_three = (await client.get(f"/api/v1/agent-runs/{run_three_id}")).json()
                if run_three["status"] == "waiting_approval":
                    break
            assert run_three["status"] == "waiting_approval"
            async with database.session_factory() as db:
                await db.execute(
                    update(AgentApproval)
                    .where(
                        AgentApproval.run_id == run_three_id,
                        AgentApproval.status == "pending",
                    )
                    .values(expires_at=datetime.now(UTC) - timedelta(seconds=1))
                )
                await db.commit()
            await worker_for(settings, database, app, runtime).expire_approvals()
            expired_run = await client.get(f"/api/v1/agent-runs/{run_three_id}")
            assert expired_run.json()["status"] == "failed"
            assert expired_run.json()["result_summary"] == "审批超时，Run 已停止。"
    finally:
        await database.dispose()


@pytest.mark.skipif(
    not os.getenv("TEST_DATABASE_URL"),
    reason="TEST_DATABASE_URL is not configured",
)
async def test_agent_idempotency_and_lease_competition(tmp_path: Path) -> None:
    settings = settings_for(tmp_path)
    database = Database(settings)
    runtime = ScriptedRuntime()
    try:
        async with agent_client(settings, database, runtime) as client:
            project = await create_project(client)
            project_id = project["id"]
            app = client._transport.app  # type: ignore[attr-defined]
            session_response = await client.post(
                f"/api/v1/projects/{project_id}/agent-sessions",
                json={"profile_slug": "director", "title": "幂等与租约测试"},
            )
            session_id = session_response.json()["id"]
            first = await client.post(
                f"/api/v1/agent-sessions/{session_id}/messages",
                json={"content": "第一个持久 Run"},
            )
            second = await client.post(
                f"/api/v1/agent-sessions/{session_id}/messages",
                json={"content": "第二个持久 Run"},
            )
            first_run_id = first.json()["run"]["id"]
            second_run_id = second.json()["run"]["id"]

            worker_one = worker_for(settings, database, app, runtime)
            worker_two = worker_for(settings, database, app, runtime)
            project_uuid = UUID(project_id)
            claimed_one = await worker_one.claim_next_run(project_id=project_uuid)
            claimed_two = await worker_two.claim_next_run(project_id=project_uuid)
            assert {str(claimed_one), str(claimed_two)} == {
                first_run_id,
                second_run_id,
            }
            first_run_uuid = UUID(first_run_id)

            registry = app.state.agent_tool_registry
            first_call = {
                "origin_step_id": "00000000-0000-0000-0000-000000000101",
                "tool_id": "script.list",
                "tool_version": 1,
                "arguments": {"limit": 1},
                "args_digest": registry.args_digest({"limit": 1}),
                "idempotency_key": sha256(b"stable-idempotency").hexdigest(),
                "plan_summary": "测试幂等",
            }
            await worker_one._handle_tool_request(first_run_uuid, first_call)
            same_content_worker = worker_for(settings, database, app, runtime)
            assert await same_content_worker.claim_next_run(project_id=project_uuid)
            await same_content_worker._handle_tool_request(first_run_uuid, first_call)

            async with database.session_factory() as db:
                invocation_count = await db.scalar(
                    select(func.count())
                    .select_from(AgentToolInvocation)
                    .where(
                        AgentToolInvocation.run_id == first_run_id,
                        AgentToolInvocation.tool_id == "script.list",
                    )
                )
            assert invocation_count == 1

            changed_content_worker = worker_for(settings, database, app, runtime)
            assert await changed_content_worker.claim_next_run(project_id=project_uuid)
            changed_call = {
                **first_call,
                "arguments": {"limit": 2},
                "args_digest": registry.args_digest({"limit": 2}),
            }
            await changed_content_worker._handle_tool_request(first_run_uuid, changed_call)
            failed_run = await client.get(f"/api/v1/agent-runs/{first_run_id}")
            assert failed_run.json()["status"] == "failed"
            assert "相同幂等键" in failed_run.json()["result_summary"]

            await client.post(f"/api/v1/agent-runs/{second_run_id}/cancel")
    finally:
        await database.dispose()


@pytest.mark.skipif(
    not os.getenv("TEST_DATABASE_URL"),
    reason="TEST_DATABASE_URL is not configured",
)
async def test_profile_scope_denies_forbidden_tools_without_side_effects(tmp_path: Path) -> None:
    settings = settings_for(tmp_path)
    database = Database(settings)
    try:
        for profile_slug, denied_tool in (
            ("writer", "review.approve_and_lock"),
            ("reviewer", "prompt.create_version"),
        ):
            async with agent_client(settings, database, ScriptedRuntime()) as client:
                project = await create_project(client)
                project_id = project["id"]
                app = client._transport.app  # type: ignore[attr-defined]
                session_response = await client.post(
                    f"/api/v1/projects/{project_id}/agent-sessions",
                    json={"profile_slug": profile_slug, "title": f"{profile_slug} 越权拒绝"},
                )
                session_id = session_response.json()["id"]
                posted = await client.post(
                    f"/api/v1/agent-sessions/{session_id}/messages",
                    json={"content": f"尝试调用被禁止的 {denied_tool}。"},
                )
                run_id = posted.json()["run"]["id"]
                worker = AgentRunWorker(
                    settings=settings,
                    database=database,
                    runtime=ScopeDeniedRuntime(denied_tool),  # type: ignore[arg-type]
                    tool_registry=app.state.agent_tool_registry,
                    skill_registry=app.state.agent_skill_registry,
                )
                await worker.run_once()
                run = (await client.get(f"/api/v1/agent-runs/{run_id}")).json()
                assert run["status"] == "failed"
                assert "无权调用该 Tool" in run["result_summary"]
                async with database.session_factory() as verify:
                    assert (
                        await verify.scalar(
                            select(func.count())
                            .select_from(ReviewDecision)
                            .where(ReviewDecision.project_id == UUID(project_id))
                        )
                        == 0
                    )
                    assert (
                        await verify.scalar(
                            select(func.count())
                            .select_from(Prompt)
                            .where(Prompt.project_id == UUID(project_id))
                        )
                        == 0
                    )
                await client.delete(f"/api/v1/projects/{project_id}")
    finally:
        await database.dispose()


@pytest.mark.skipif(
    not os.getenv("TEST_DATABASE_URL"),
    reason="TEST_DATABASE_URL is not configured",
)
async def test_write_tool_is_idempotent_across_worker_restart(tmp_path: Path) -> None:
    settings = settings_for(tmp_path)
    database = Database(settings)
    runtime = SingleWriteRuntime()
    try:
        async with agent_client(settings, database, ScriptedRuntime()) as client:
            project = await create_project(client)
            project_id = project["id"]
            app = client._transport.app  # type: ignore[attr-defined]
            session_response = await client.post(
                f"/api/v1/projects/{project_id}/agent-sessions",
                json={"profile_slug": "director", "title": "Worker 重启幂等"},
            )
            session_id = session_response.json()["id"]
            posted = await client.post(
                f"/api/v1/agent-sessions/{session_id}/messages",
                json={"content": "创建一个剧本草稿。"},
            )
            run_id = posted.json()["run"]["id"]
            run_uuid = UUID(run_id)
            project_uuid = UUID(project_id)

            await worker_for(settings, database, app, runtime).run_once()  # type: ignore[arg-type]
            run_before = (await client.get(f"/api/v1/agent-runs/{run_id}")).json()
            assert run_before["status"] == "waiting_approval"
            pending_call = run_before["plan"]["pending_tool_call"]
            pending = await client.get(
                f"/api/v1/agent-approvals?status=pending&project_id={project_id}"
            )
            approved = await client.post(
                f"/api/v1/agent-approvals/{pending.json()[0]['id']}/decide?project_id={project_id}",
                json={"decision": "approved", "note": "允许一次真实写入"},
            )
            assert approved.status_code == 200

            restarted_worker = worker_for(settings, database, app, runtime)  # type: ignore[arg-type]
            await restarted_worker.run_once()
            async with database.session_factory() as verify:
                script_count = await verify.scalar(
                    select(func.count())
                    .select_from(Script)
                    .where(Script.project_id == project_uuid)
                )
                link_count = await verify.scalar(
                    select(func.count())
                    .select_from(AgentInvocationBusinessLink)
                    .where(AgentInvocationBusinessLink.run_id == run_uuid)
                )
            assert script_count == 1
            assert link_count == 1

            replay_worker = worker_for(settings, database, app, runtime)  # type: ignore[arg-type]
            assert await replay_worker.claim_next_run(project_id=project_uuid) == run_uuid
            await replay_worker._handle_tool_request(run_uuid, pending_call)
            async with database.session_factory() as verify:
                assert (
                    await verify.scalar(
                        select(func.count())
                        .select_from(Script)
                        .where(Script.project_id == project_uuid)
                    )
                    == 1
                )
                assert (
                    await verify.scalar(
                        select(func.count())
                        .select_from(AgentInvocationBusinessLink)
                        .where(AgentInvocationBusinessLink.run_id == run_uuid)
                    )
                    == 1
                )
            await client.post(f"/api/v1/agent-runs/{run_id}/cancel")
            await client.delete(f"/api/v1/projects/{project_id}")
    finally:
        await database.dispose()


@pytest.mark.skipif(
    not os.getenv("TEST_DATABASE_URL"),
    reason="TEST_DATABASE_URL is not configured",
)
async def test_model_failure_does_not_leave_running_step(tmp_path: Path) -> None:
    settings = settings_for(tmp_path)
    database = Database(settings)
    runtime = MissingProviderRuntime()
    try:
        async with agent_client(settings, database, runtime) as client:  # type: ignore[arg-type]
            project = await create_project(client)
            project_id = project["id"]
            app = client._transport.app  # type: ignore[attr-defined]
            session_response = await client.post(
                f"/api/v1/projects/{project_id}/agent-sessions",
                json={"profile_slug": "director", "title": "模型失败状态测试"},
            )
            posted = await client.post(
                f"/api/v1/agent-sessions/{session_response.json()['id']}/messages",
                json={"content": "触发模型配置失败"},
            )
            run_id = posted.json()["run"]["id"]
            worker = AgentRunWorker(
                settings=settings,
                database=database,
                runtime=runtime,  # type: ignore[arg-type]
                tool_registry=app.state.agent_tool_registry,
                skill_registry=app.state.agent_skill_registry,
            )
            await worker.run_once()
            run = await client.get(f"/api/v1/agent-runs/{run_id}")
            steps = await client.get(f"/api/v1/agent-runs/{run_id}/steps")
            events = await client.get(f"/api/v1/agent-runs/{run_id}/events")
            assert run.json()["status"] == "failed"
            assert steps.json()[0]["status"] == "failed"
            assert steps.json()[0]["error_code"] == "MODEL_PROVIDER_NOT_CONFIGURED"
            assert "step.failed" in {item["event_type"] for item in events.json()}
    finally:
        await database.dispose()
