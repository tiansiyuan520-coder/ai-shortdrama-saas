from __future__ import annotations

import asyncio
import os
import socket
from collections.abc import AsyncIterator
from contextlib import asynccontextmanager
from datetime import timedelta
from hashlib import sha256
from time import perf_counter
from typing import Any
from uuid import UUID, uuid4

from sqlalchemy import func, or_, select, update
from sqlalchemy.ext.asyncio import AsyncSession

from app.application.agent_business_links import persist_business_links
from app.application.agent_context import AgentContextSnapshot, ContextProvider
from app.application.agent_policy import PolicyGate
from app.application.agent_service import append_event
from app.application.agent_tools import (
    ToolContext,
    ToolExecutionError,
    ToolRegistry,
)
from app.application.authorization import authorize_project_for_user
from app.application.common import utcnow
from app.core.config import Settings
from app.core.database_safety import is_test_database_url
from app.core.errors import ApiError
from app.domain.agent_runtime import (
    AgentRuntimePort,
    InvalidStateTransition,
    validate_run_transition,
    validate_step_transition,
)
from app.infrastructure.agent_skills import SkillRegistry
from app.infrastructure.database import Database
from app.infrastructure.database_models import (
    AgentApproval,
    AgentDefinitionVersion,
    AgentMessage,
    AgentRun,
    AgentSession,
    AgentStep,
    AgentToolInvocation,
)
from app.infrastructure.pydantic_ai_runtime import AgentRuntimeError, AgentRuntimePayload
from app.schemas.agent import AgentDecision


class _DBCancellationSignal:
    def __init__(self) -> None:
        self._cancelled = asyncio.Event()

    def cancel(self) -> None:
        self._cancelled.set()

    def is_cancelled(self) -> bool:
        return self._cancelled.is_set()


class AgentRunWorker:
    def __init__(
        self,
        *,
        settings: Settings,
        database: Database,
        runtime: AgentRuntimePort,
        tool_registry: ToolRegistry,
        skill_registry: SkillRegistry,
    ) -> None:
        self.settings = settings
        test_database = is_test_database_url(settings.normalized_database_url)
        if settings.environment == "test" and not test_database:
            raise RuntimeError("测试环境 Agent Worker 必须连接名称包含 _test 的 PostgreSQL 数据库")
        if settings.environment != "test" and test_database:
            raise RuntimeError("非测试环境 Agent Worker 不得连接测试数据库")
        self.database = database
        self.runtime = runtime
        self.tool_registry = tool_registry
        self.skill_registry = skill_registry
        self.context_provider = ContextProvider(settings, skill_registry)
        self.policy_gate = PolicyGate()
        self.worker_id = f"{socket.gethostname()}:{os.getpid()}:{uuid4().hex[:8]}"

    async def run_forever(self) -> None:
        while True:
            processed = await self.run_once()
            if not processed:
                await asyncio.sleep(self.settings.agent_worker_poll_seconds)

    async def run_once(self) -> bool:
        await self.expire_approvals()
        run_id = await self.claim_next_run()
        if run_id is None:
            return False
        await self.process_run(run_id)
        return True

    async def expire_approvals(self) -> None:
        now = utcnow()
        async with self.database.session_factory() as session:
            approvals = list(
                (
                    await session.scalars(
                        select(AgentApproval)
                        .where(
                            AgentApproval.status == "pending",
                            AgentApproval.expires_at <= now,
                        )
                        .with_for_update(skip_locked=True)
                    )
                ).all()
            )
            for approval in approvals:
                run = await session.scalar(
                    select(AgentRun)
                    .where(AgentRun.id == approval.run_id, AgentRun.status == "waiting_approval")
                    .with_for_update()
                )
                invocation = await session.scalar(
                    select(AgentToolInvocation)
                    .where(AgentToolInvocation.id == approval.invocation_id)
                    .with_for_update()
                )
                if run is None or invocation is None:
                    continue
                approval.status = "expired"
                approval.decided_at = now
                approval.reason = "审批超时"
                invocation.status = "expired"
                invocation.finished_at = now
                invocation.error_code = "APPROVAL_EXPIRED"
                await session.execute(
                    update(AgentStep)
                    .where(AgentStep.id == invocation.step_id)
                    .values(status="skipped", finished_at=now, error_code="APPROVAL_EXPIRED")
                )
                validate_run_transition(run.status, "failed")
                run.status = "failed"
                run.finished_at = now
                run.result_summary = "审批超时，Run 已停止。"
                await append_event(
                    session,
                    run,
                    "approval.expired",
                    {"approval_id": str(approval.id), "invocation_id": str(invocation.id)},
                )
            await session.commit()

    async def claim_next_run(self, *, project_id: UUID | None = None) -> UUID | None:
        now = utcnow()
        async with self.database.session_factory() as session:
            statement = select(AgentRun).where(
                AgentRun.status.in_(["queued", "planning", "running"]),
                AgentRun.available_at <= now,
                or_(
                    AgentRun.lease_owner.is_(None),
                    AgentRun.lease_expires_at.is_(None),
                    AgentRun.lease_expires_at < now,
                ),
            )
            if project_id is not None:
                statement = statement.where(AgentRun.project_id == project_id)
            run = await session.scalar(
                statement.order_by(AgentRun.available_at.asc(), AgentRun.created_at.asc())
                .with_for_update(skip_locked=True)
                .limit(1)
            )
            if run is None:
                return None
            recovered = run.status in {"planning", "running"} and run.attempt_count > 0
            if recovered and run.attempt_count >= run.max_attempts:
                run.status = "failed"
                run.finished_at = now
                run.result_summary = "Agent Worker 尝试次数已耗尽。"
                await append_event(
                    session,
                    run,
                    "run.failed",
                    {"error_code": "AGENT_MAX_ATTEMPTS_EXCEEDED"},
                )
                await session.commit()
                return None
            if run.attempt_count == 0:
                run.attempt_count = 1
            elif recovered:
                run.attempt_count += 1
            run.lease_owner = self.worker_id
            run.heartbeat_at = now
            run.lease_expires_at = now + timedelta(seconds=self.settings.agent_lease_seconds)
            if recovered:
                await append_event(
                    session,
                    run,
                    "run.recovered",
                    {
                        "attempt_count": run.attempt_count,
                        "recovered_status": run.status,
                    },
                )
            await session.commit()
            return run.id

    async def process_run(self, run_id: UUID) -> None:
        signal = _DBCancellationSignal()
        async with self._heartbeat(run_id, signal):
            try:
                await self._process_claimed(run_id, signal)
            except AgentRuntimeError as exc:
                await self._fail_run(run_id, exc.code, exc.message)
            except ToolExecutionError as exc:
                await self._fail_run(run_id, exc.code, exc.message)
            except InvalidStateTransition as exc:
                await self._fail_run(run_id, "AGENT_INVALID_STATE", str(exc))
            except Exception as exc:
                await self._fail_run(
                    run_id,
                    "AGENT_WORKER_ERROR",
                    f"Agent Worker 执行失败：{type(exc).__name__}",
                )

    @asynccontextmanager
    async def _heartbeat(self, run_id: UUID, signal: _DBCancellationSignal) -> AsyncIterator[None]:
        async def beat() -> None:
            while True:
                await asyncio.sleep(self.settings.agent_heartbeat_seconds)
                async with self.database.session_factory() as session:
                    run = await session.get(AgentRun, run_id)
                    if run is None or run.status in {"completed", "failed", "cancelled"}:
                        signal.cancel()
                        return
                    if run.cancel_requested_at is not None:
                        signal.cancel()
                        return
                    if run.lease_owner != self.worker_id:
                        signal.cancel()
                        return
                    now = utcnow()
                    run.heartbeat_at = now
                    run.lease_expires_at = now + timedelta(
                        seconds=self.settings.agent_lease_seconds
                    )
                    await session.commit()

        task = asyncio.create_task(beat())
        try:
            yield
        finally:
            task.cancel()
            await asyncio.gather(task, return_exceptions=True)

    async def _load_run_for_lease(self, session: AsyncSession, run_id: UUID) -> AgentRun | None:
        run = await session.scalar(select(AgentRun).where(AgentRun.id == run_id).with_for_update())
        now = utcnow()
        if run is None:
            return None
        if run.status in {"completed", "failed", "cancelled"}:
            return None
        if run.cancel_requested_at is not None:
            return None
        if run.lease_owner != self.worker_id:
            return None
        if run.lease_expires_at is not None and run.lease_expires_at < now:
            return None
        return run

    async def _transition(
        self,
        session: AsyncSession,
        run: AgentRun,
        target: str,
        *,
        result_summary: str | None = None,
    ) -> None:
        previous = run.status
        validate_run_transition(previous, target)
        run.status = target
        now = utcnow()
        if run.started_at is None and target in {"planning", "running"}:
            run.started_at = now
        if target in {"completed", "failed", "cancelled"}:
            run.finished_at = now
        if result_summary is not None:
            run.result_summary = result_summary
        await append_event(
            session,
            run,
            "run.status_changed",
            {"from": previous, "to": target},
        )

    async def _process_claimed(self, run_id: UUID, signal: _DBCancellationSignal) -> None:
        pending = await self._load_pending_execution(run_id)
        if pending["kind"] == "approved_invocation":
            await self._prepare_status_for_resume(run_id, "running")
            await self._execute_invocation(UUID(pending["invocation_id"]), signal)
            return
        if pending["kind"] == "pending_tool":
            await self._handle_tool_request(run_id, pending["tool_call"])
            return
        if pending["kind"] == "pending_complete":
            await self._complete_run(run_id, str(pending["message"]))
            return
        if signal.is_cancelled():
            return
        await self._prepare_status_for_resume(run_id, "planning")
        context, run, agent_session, system_prompt = await self._load_context(run_id)
        if signal.is_cancelled():
            return
        model_step_id = await self._create_model_step(run, context)
        payload = AgentRuntimePayload(
            goal=run.goal,
            system_prompt=system_prompt,
            profile_slug=run.profile_slug,
            project_context=context.project_summary,
            selected_skills=context.selected_skills,
            available_tools=[
                manifest.model_dump(mode="json")
                for manifest in self.tool_registry.list_manifests(
                    allowed_ids=list(run.tool_scope_snapshot)
                )
            ],
            conversation=context.conversation,
            prior_results=context.prior_results,
            model_policy=run.model_policy,
            remaining_budget_tokens=max(
                1,
                run.budget_limit_tokens - run.input_tokens - run.output_tokens,
            ),
        )

        async def on_runtime_event(event_type: str, event_payload: dict[str, Any]) -> None:
            await self._event(run_id, event_type, event_payload, "agent-runtime")

        result = await self.runtime.decide(
            payload,
            cancellation=signal,
            event_handler=on_runtime_event,
        )
        await self._finish_model_step(
            run_id,
            model_step_id,
            result.model_name,
            result.input_tokens,
            result.output_tokens,
            result.duration_ms,
            result.decision,
            result.plan,
        )
        await self._handle_decision(run_id, model_step_id, result.decision, result.plan)

    async def _load_pending_execution(self, run_id: UUID) -> dict[str, Any]:
        async with self.database.session_factory() as session:
            run = await session.get(AgentRun, run_id)
            if run is None:
                return {"kind": "none"}
            approved = await session.scalar(
                select(AgentToolInvocation)
                .where(
                    AgentToolInvocation.run_id == run_id,
                    AgentToolInvocation.status == "approved",
                )
                .order_by(AgentToolInvocation.created_at.asc())
                .limit(1)
            )
            if approved is not None:
                return {"kind": "approved_invocation", "invocation_id": str(approved.id)}
            pending_call = run.plan.get("pending_tool_call")
            if isinstance(pending_call, dict):
                return {"kind": "pending_tool", "tool_call": pending_call}
            pending_complete = run.plan.get("pending_complete")
            if isinstance(pending_complete, dict):
                return {
                    "kind": "pending_complete",
                    "message": str(pending_complete.get("message", "")),
                }
            return {"kind": "none"}

    async def _prepare_status_for_resume(self, run_id: UUID, target: str) -> None:
        async with self.database.session_factory() as session:
            run = await self._load_run_for_lease(session, run_id)
            if run is None:
                return
            if run.status == target:
                return
            if target == "planning" and run.status in {"planning", "running"}:
                return
            if run.status != target:
                await self._transition(session, run, target)
            await session.commit()

    async def _load_context(
        self, run_id: UUID
    ) -> tuple[AgentContextSnapshot, AgentRun, AgentSession, str]:
        async with self.database.session_factory() as session:
            run = await session.get(AgentRun, run_id)
            if run is None:
                raise ToolExecutionError("AGENT_RUN_NOT_FOUND", "Agent Run 不存在")
            agent_session = await session.get(AgentSession, run.session_id)
            if agent_session is None:
                raise ToolExecutionError("AGENT_SESSION_NOT_FOUND", "Agent Session 不存在")
            try:
                await authorize_project_for_user(
                    session,
                    run.project_id,
                    agent_session.user_ref,
                    minimum_role="VIEWER",
                )
            except ApiError as exc:
                raise ToolExecutionError(exc.code, exc.message) from exc
            definition_version = await session.get(
                AgentDefinitionVersion, run.definition_version_id
            )
            if definition_version is None:
                raise ToolExecutionError("AGENT_DEFINITION_UNAVAILABLE", "Agent Definition 不存在")
            selected_skill_ids = [
                str(skill_id)
                for skill_id in run.plan.get("selected_skill_ids", [])
                if isinstance(skill_id, str)
            ]
            context = await self.context_provider.build(
                session, agent_session, run, selected_skill_ids
            )
            await session.commit()
            return context, run, agent_session, definition_version.system_prompt

    async def _next_step_no(self, session: AsyncSession, run_id: UUID) -> int:
        return (
            int(
                await session.scalar(
                    select(func.coalesce(func.max(AgentStep.step_no), 0)).where(
                        AgentStep.run_id == run_id
                    )
                )
                or 0
            )
            + 1
        )

    async def _create_model_step(self, run: AgentRun, context: AgentContextSnapshot) -> UUID:
        async with self.database.session_factory() as session:
            current = await self._load_run_for_lease(session, run.id)
            if current is None:
                raise ToolExecutionError("AGENT_LEASE_LOST", "Agent Run lease 已失效")
            model_steps = int(
                await session.scalar(
                    select(func.count())
                    .select_from(AgentStep)
                    .where(AgentStep.run_id == run.id, AgentStep.step_type == "model_call")
                )
                or 0
            )
            max_steps = int(run.model_policy.get("max_steps", 16))
            if model_steps >= max_steps:
                raise ToolExecutionError("AGENT_MAX_STEPS_EXCEEDED", "Agent Run 模型步数已耗尽")
            if current.status == "planning":
                await self._transition(session, current, "running")
            step = AgentStep(
                organization_id=run.organization_id,
                project_id=run.project_id,
                run_id=run.id,
                step_no=await self._next_step_no(session, run.id),
                step_type="model_call",
                status="running",
                input_summary={
                    "context_sources": context.sources,
                    "context_chars": context.approximate_chars,
                    "profile": run.profile_slug,
                },
                started_at=utcnow(),
            )
            session.add(step)
            await session.flush()
            await append_event(
                session,
                current,
                "step.started",
                {"step_id": str(step.id), "step_no": step.step_no, "step_type": "model_call"},
            )
            await session.commit()
            return step.id

    async def _finish_model_step(
        self,
        run_id: UUID,
        step_id: UUID,
        model_name: str,
        input_tokens: int,
        output_tokens: int,
        duration_ms: int,
        decision: AgentDecision,
        plan: dict[str, Any],
    ) -> None:
        async with self.database.session_factory() as session:
            run = await self._load_run_for_lease(session, run_id)
            step = await session.scalar(
                select(AgentStep).where(AgentStep.id == step_id).with_for_update()
            )
            if run is None or step is None:
                return
            validate_step_transition(step.status, "succeeded")
            step.status = "succeeded"
            step.model_name = model_name
            step.input_tokens = input_tokens
            step.output_tokens = output_tokens
            step.duration_ms = duration_ms
            step.output_digest = sha256(decision.model_dump_json().encode("utf-8")).hexdigest()
            step.output_summary = {
                "kind": decision.kind,
                "plan_summary": decision.plan_summary[:2_000],
                "message": decision.message[:2_000],
                "tool_id": decision.tool_call.tool_id if decision.tool_call else None,
            }
            step.finished_at = utcnow()
            run.input_tokens += input_tokens
            run.output_tokens += output_tokens
            run.plan = {**run.plan, **plan}
            await append_event(
                session,
                run,
                "step.succeeded",
                {
                    "step_id": str(step.id),
                    "step_no": step.step_no,
                    "step_type": "model_call",
                    "input_tokens": input_tokens,
                    "output_tokens": output_tokens,
                    "duration_ms": duration_ms,
                },
            )
            await session.commit()

    async def _completion_idempotency_key(
        self, run_id: UUID, step_id: UUID, tool_id: str, version: int
    ) -> str:
        return sha256(f"{run_id}:{step_id}:{tool_id}:{version}".encode()).hexdigest()

    async def _handle_decision(
        self,
        run_id: UUID,
        model_step_id: UUID,
        decision: AgentDecision,
        plan: dict[str, Any],
    ) -> None:
        if decision.kind == "complete":
            async with self.database.session_factory() as session:
                run = await self._load_run_for_lease(session, run_id)
                if run is None:
                    return
                run.plan = {
                    **run.plan,
                    "summary": decision.plan_summary,
                    "pending_complete": {"message": decision.message},
                }
                await session.commit()
            await self._complete_run(run_id, decision.message)
            return
        call = decision.tool_call
        if call is None:
            raise ToolExecutionError("AGENT_INVALID_DECISION", "Tool 决策缺少调用参数")
        arguments = call.arguments
        args_digest = self.tool_registry.args_digest(arguments)
        idempotency_key = await self._completion_idempotency_key(
            run_id, model_step_id, call.tool_id, call.tool_version
        )
        pending_call = {
            "origin_step_id": str(model_step_id),
            "tool_id": call.tool_id,
            "tool_version": call.tool_version,
            "arguments": arguments,
            "args_digest": args_digest,
            "idempotency_key": idempotency_key,
            "plan_summary": decision.plan_summary,
        }
        async with self.database.session_factory() as session:
            run = await self._load_run_for_lease(session, run_id)
            if run is None:
                return
            run.plan = {**run.plan, "pending_tool_call": pending_call}
            await session.commit()
        await self._handle_tool_request(run_id, pending_call)

    async def _handle_tool_request(self, run_id: UUID, pending_call: dict[str, Any]) -> None:
        tool_id = str(pending_call["tool_id"])
        tool_version = int(pending_call["tool_version"])
        arguments = pending_call.get("arguments")
        if not isinstance(arguments, dict):
            raise ToolExecutionError("TOOL_ARGUMENT_INVALID", "Tool 参数必须是对象")
        args_digest = str(pending_call["args_digest"])
        idempotency_key = str(pending_call["idempotency_key"])
        source_step_id = UUID(str(pending_call["origin_step_id"]))
        async with self.database.session_factory() as session:
            run = await self._load_run_for_lease(session, run_id)
            if run is None:
                return
            if tool_id not in run.tool_scope_snapshot:
                await self._fail_in_session(
                    session, run, "TOOL_SCOPE_DENIED", "Agent Profile 无权调用该 Tool"
                )
                await session.commit()
                return
            tool = self.tool_registry.resolve(tool_id, tool_version)
            validated_arguments = self.tool_registry.validate_arguments(
                tool_id,
                tool_version,
                arguments,
            )
            existing = await session.scalar(
                select(AgentToolInvocation).where(
                    AgentToolInvocation.run_id == run_id,
                    AgentToolInvocation.tool_id == tool_id,
                    AgentToolInvocation.tool_version == tool_version,
                    AgentToolInvocation.idempotency_key == idempotency_key,
                )
            )
            if existing is not None:
                if existing.args_digest != args_digest:
                    await self._fail_in_session(
                        session,
                        run,
                        "IDEMPOTENCY_KEY_REUSED",
                        "相同幂等键被用于不同 Tool 参数",
                    )
                    await session.commit()
                    return
                if existing.status == "succeeded":
                    run.plan = {
                        key: value for key, value in run.plan.items() if key != "pending_tool_call"
                    }
                    if run.status == "running":
                        await self._transition(session, run, "queued")
                    run.available_at = utcnow()
                    run.lease_owner = None
                    run.lease_expires_at = None
                    await session.commit()
                    return
                if existing.status in {"pending_approval", "approved", "running"}:
                    return
            session_root = await session.get(AgentSession, run.session_id)
            if session_root is None:
                raise ToolExecutionError("AGENT_SESSION_NOT_FOUND", "Agent Session 不存在")
            try:
                await authorize_project_for_user(
                    session,
                    run.project_id,
                    session_root.user_ref,
                    minimum_role="VIEWER",
                )
            except ApiError as exc:
                raise ToolExecutionError(exc.code, exc.message) from exc
            tool_context = ToolContext(
                session=session,
                settings=self.settings,
                organization_id=run.organization_id,
                project_id=run.project_id,
                run_id=run.id,
                session_id=session_root.id,
                user_ref=session_root.user_ref,
                profile_slug=run.profile_slug,
                production_type=session_root.production_type,
                generation_route=session_root.generation_route,
                capability_status=session_root.capability_status,
            )
            policy = self.policy_gate.authorize(tool, tool_context, arguments)
            default_impact_summary = (
                f"{tool.manifest.name}：{tool.manifest.description}"
                " 将写入或引用当前项目的真实业务对象；"
                + (
                    "该任务可能调用外部或本地 Provider，费用状态与参数以审批卡为准，"
                    "不会自动修改或覆盖正式/锁定版本。"
                    if tool.manifest.category == "costly"
                    else "本操作不增加外部媒体、GPU 或计费成本。"
                )
                + " 批准仅覆盖当前 Run 中这一条已声明调用，不扩大 Tool Scope。"
            )
            impact_summary = default_impact_summary
            if policy.outcome == "approval" and tool.approval_summary is not None:
                try:
                    impact_summary = await tool.approval_summary(
                        tool_context,
                        validated_arguments,
                    )
                except ToolExecutionError as exc:
                    await self._fail_in_session(session, run, exc.code, exc.message)
                    await session.commit()
                    return
            step = AgentStep(
                organization_id=run.organization_id,
                project_id=run.project_id,
                run_id=run.id,
                step_no=await self._next_step_no(session, run.id),
                step_type="tool_call",
                status="pending" if policy.outcome == "approval" else "running",
                input_digest=sha256(
                    f"{source_step_id}:{tool_id}:{tool_version}:{args_digest}".encode()
                ).hexdigest(),
                input_summary={
                    "tool_id": tool_id,
                    "tool_version": tool_version,
                    "category": tool.manifest.category,
                    "args_summary": self.tool_registry.safe_args_summary(arguments),
                    "policy": policy.outcome,
                },
                started_at=utcnow() if policy.outcome != "approval" else None,
            )
            session.add(step)
            await session.flush()
            invocation = AgentToolInvocation(
                organization_id=run.organization_id,
                project_id=run.project_id,
                run_id=run.id,
                step_id=step.id,
                tool_id=tool_id,
                tool_version=tool_version,
                category=tool.manifest.category,
                risk_level=tool.manifest.risk_level,
                args_digest=args_digest,
                arguments=arguments,
                args_summary=self.tool_registry.safe_args_summary(arguments),
                status="pending_approval" if policy.outcome == "approval" else "approved",
                idempotency_key=idempotency_key,
                started_at=utcnow() if policy.outcome == "allow" else None,
            )
            session.add(invocation)
            await session.flush()
            if policy.outcome == "deny":
                await self._fail_in_session(session, run, "POLICY_DENIED", policy.reason)
                invocation.status = "failed"
                invocation.error_code = "POLICY_DENIED"
                invocation.finished_at = utcnow()
                step.status = "failed"
                step.error_code = "POLICY_DENIED"
                step.finished_at = utcnow()
                await session.commit()
                return
            if policy.outcome == "approval":
                approval = AgentApproval(
                    organization_id=run.organization_id,
                    project_id=run.project_id,
                    run_id=run.id,
                    invocation_id=invocation.id,
                    tool_id=tool_id,
                    tool_version=tool_version,
                    requested_by=session_root.user_ref,
                    status="pending",
                    risk_level=tool.manifest.risk_level,
                    parameter_summary=self.tool_registry.safe_args_summary(arguments),
                    impact_summary=impact_summary,
                    expires_at=utcnow()
                    + timedelta(seconds=self.settings.agent_approval_ttl_seconds),
                )
                session.add(approval)
                await session.flush()
                invocation.approval_id = approval.id
                await self._transition(session, run, "waiting_approval")
                await append_event(
                    session,
                    run,
                    "approval.requested",
                    {
                        "approval_id": str(approval.id),
                        "invocation_id": str(invocation.id),
                        "tool_id": tool_id,
                        "risk_level": tool.manifest.risk_level,
                        "expires_at": approval.expires_at.isoformat(),
                    },
                )
                await session.commit()
                return
            await append_event(
                session,
                run,
                "tool.started",
                {
                    "invocation_id": str(invocation.id),
                    "step_id": str(step.id),
                    "tool_id": tool_id,
                    "category": tool.manifest.category,
                },
            )
            await session.commit()
            invocation_id = invocation.id
        await self._execute_invocation(invocation_id, _DBCancellationSignal())

    async def _execute_invocation(self, invocation_id: UUID, signal: _DBCancellationSignal) -> None:
        async with self.database.session_factory() as session:
            invocation = await session.scalar(
                select(AgentToolInvocation)
                .where(AgentToolInvocation.id == invocation_id)
                .with_for_update()
            )
            if invocation is None:
                return
            if invocation.status in {"succeeded", "failed", "rejected", "expired", "cancelled"}:
                return
            run = await self._load_run_for_lease(session, invocation.run_id)
            step = await session.scalar(
                select(AgentStep).where(AgentStep.id == invocation.step_id).with_for_update()
            )
            if run is None or step is None:
                return
            if step.status == "pending":
                validate_step_transition(step.status, "running")
                step.status = "running"
                step.started_at = utcnow()
            invocation.status = "running"
            invocation.started_at = invocation.started_at or utcnow()
            session_root = await session.get(AgentSession, run.session_id)
            if session_root is None:
                raise ToolExecutionError("AGENT_SESSION_NOT_FOUND", "Agent Session 不存在")
            arguments = dict(invocation.arguments)
            await session.commit()

        if signal.is_cancelled():
            await self._cancel_invocation(invocation_id, "RUN_CANCELLED")
            return
        tool_started = perf_counter()
        async with self.database.session_factory() as tool_session:
            run_for_context = await tool_session.get(AgentRun, run.id)
            if run_for_context is None:
                return
            try:
                await authorize_project_for_user(
                    tool_session,
                    run.project_id,
                    session_root.user_ref,
                    minimum_role="VIEWER",
                )
            except ApiError as exc:
                raise ToolExecutionError(exc.code, exc.message) from exc
            tool_context = ToolContext(
                session=tool_session,
                settings=self.settings,
                organization_id=run.organization_id,
                project_id=run.project_id,
                run_id=run.id,
                session_id=session_root.id,
                user_ref=session_root.user_ref,
                profile_slug=run.profile_slug,
                production_type=session_root.production_type,
                generation_route=session_root.generation_route,
                capability_status=session_root.capability_status,
                idempotency_key=invocation.idempotency_key,
            )
            try:
                result = await self.tool_registry.invoke(
                    invocation.tool_id,
                    invocation.tool_version,
                    arguments,
                    tool_context,
                )
                current = await tool_session.get(AgentRun, run.id)
                if current is not None and (
                    current.status == "cancelled"
                    or current.cancel_requested_at is not None
                    or signal.is_cancelled()
                ):
                    await tool_session.rollback()
                    await self._cancel_invocation(invocation_id, "RUN_CANCELLED")
                    return
                await tool_session.flush()
                completed_run = await self._load_run_for_lease(tool_session, run.id)
                if completed_run is None:
                    await tool_session.rollback()
                    return
                completed_step = await tool_session.scalar(
                    select(AgentStep).where(AgentStep.id == invocation.step_id).with_for_update()
                )
                completed_invocation = await tool_session.scalar(
                    select(AgentToolInvocation)
                    .where(AgentToolInvocation.id == invocation.id)
                    .with_for_update()
                )
                if completed_step is None or completed_invocation is None:
                    await tool_session.rollback()
                    return
                await persist_business_links(
                    tool_session,
                    organization_id=run.organization_id,
                    project_id=run.project_id,
                    run_id=run.id,
                    invocation_id=completed_invocation.id,
                    links=result.business_links,
                )
                now = utcnow()
                completed_invocation.status = "succeeded"
                completed_invocation.result_digest = result.digest
                completed_invocation.result_summary = result.content
                completed_invocation.finished_at = now
                completed_invocation.duration_ms = round((perf_counter() - tool_started) * 1000)
                if completed_step.status == "running":
                    validate_step_transition(completed_step.status, "succeeded")
                    completed_step.status = "succeeded"
                    completed_step.output_digest = result.digest
                    completed_step.output_summary = result.content
                    completed_step.finished_at = now
                completed_run.plan = {
                    key: value
                    for key, value in completed_run.plan.items()
                    if key != "pending_tool_call"
                }
                if completed_run.status == "running":
                    await self._transition(tool_session, completed_run, "queued")
                completed_run.available_at = now
                completed_run.lease_owner = None
                completed_run.lease_expires_at = None
                await append_event(
                    tool_session,
                    completed_run,
                    "tool.succeeded",
                    {
                        "invocation_id": str(completed_invocation.id),
                        "step_id": str(completed_step.id),
                        "tool_id": completed_invocation.tool_id,
                        "result_digest": result.digest,
                        "duration_ms": completed_invocation.duration_ms,
                    },
                )
                await tool_session.commit()
            except ToolExecutionError as exc:
                await tool_session.rollback()
                await self._fail_invocation(
                    invocation_id,
                    exc.code,
                    exc.message,
                    duration_ms=round((perf_counter() - tool_started) * 1000),
                )
            except Exception as exc:
                await tool_session.rollback()
                await self._fail_invocation(
                    invocation_id,
                    "TOOL_EXECUTION_FAILED",
                    f"Tool 执行失败：{type(exc).__name__}",
                    duration_ms=round((perf_counter() - tool_started) * 1000),
                )

    async def _fail_invocation(
        self,
        invocation_id: UUID,
        code: str,
        message: str,
        *,
        duration_ms: int = 0,
    ) -> None:
        async with self.database.session_factory() as session:
            invocation = await session.scalar(
                select(AgentToolInvocation)
                .where(AgentToolInvocation.id == invocation_id)
                .with_for_update()
            )
            if invocation is None:
                return
            run = await session.scalar(
                select(AgentRun).where(AgentRun.id == invocation.run_id).with_for_update()
            )
            step = await session.scalar(
                select(AgentStep).where(AgentStep.id == invocation.step_id).with_for_update()
            )
            now = utcnow()
            invocation.status = "failed"
            invocation.error_code = code
            invocation.error_summary = message[:500]
            invocation.finished_at = now
            invocation.duration_ms = duration_ms
            if step is not None and step.status in {"pending", "running"}:
                step.status = "failed"
                step.error_code = code
                step.error_summary = message[:500]
                step.finished_at = now
            if run is not None and run.status not in {"completed", "failed", "cancelled"}:
                await append_event(
                    session,
                    run,
                    "tool.failed",
                    {
                        "invocation_id": str(invocation.id),
                        "step_id": str(invocation.step_id),
                        "tool_id": invocation.tool_id,
                        "error_code": code,
                    },
                )
                await self._fail_in_session(session, run, code, message)
            await session.commit()

    async def _cancel_invocation(self, invocation_id: UUID, code: str) -> None:
        async with self.database.session_factory() as session:
            invocation = await session.get(AgentToolInvocation, invocation_id)
            if invocation is not None:
                invocation.status = "cancelled"
                invocation.error_code = code
                invocation.finished_at = utcnow()
                step = await session.get(AgentStep, invocation.step_id)
                if step is not None and step.status in {"pending", "running"}:
                    step.status = "cancelled"
                    step.error_code = code
                    step.finished_at = utcnow()
                await session.commit()

    async def _complete_run(self, run_id: UUID, message: str) -> None:
        async with self.database.session_factory() as session:
            run = await self._load_run_for_lease(session, run_id)
            if run is None:
                return
            assistant_message = AgentMessage(
                organization_id=run.organization_id,
                project_id=run.project_id,
                session_id=run.session_id,
                run_id=run.id,
                role="assistant",
                content=message,
                content_digest=sha256(message.encode("utf-8")).hexdigest(),
            )
            session.add(assistant_message)
            run.plan = {key: value for key, value in run.plan.items() if key != "pending_complete"}
            await self._transition(session, run, "completed", result_summary=message[:2_000])
            agent_session = await session.get(AgentSession, run.session_id)
            if agent_session is not None:
                agent_session.status = "idle"
            await append_event(
                session,
                run,
                "run.completed",
                {"message_id": str(assistant_message.id)},
            )
            await session.commit()

    async def _fail_run(self, run_id: UUID, code: str, summary: str) -> None:
        async with self.database.session_factory() as session:
            run = await session.scalar(
                select(AgentRun).where(AgentRun.id == run_id).with_for_update()
            )
            if run is None or run.status in {"completed", "failed", "cancelled"}:
                return
            if run.lease_owner != self.worker_id:
                return
            if run.lease_expires_at is not None and run.lease_expires_at < utcnow():
                return
            await self._fail_in_session(session, run, code, summary)
            await session.commit()

    async def _fail_in_session(
        self, session: AsyncSession, run: AgentRun, code: str, summary: str
    ) -> None:
        if run.status in {"completed", "failed", "cancelled"}:
            return
        active_steps = list(
            (
                await session.scalars(
                    select(AgentStep).where(
                        AgentStep.run_id == run.id,
                        AgentStep.status.in_(["pending", "running"]),
                    )
                )
            ).all()
        )
        now = utcnow()
        for step in active_steps:
            previous = step.status
            target = "failed" if previous == "running" else "skipped"
            validate_step_transition(previous, target)
            step.status = target
            step.error_code = code
            step.error_summary = summary[:500]
            step.finished_at = now
            await append_event(
                session,
                run,
                "step.failed" if target == "failed" else "step.skipped",
                {
                    "step_id": str(step.id),
                    "step_no": step.step_no,
                    "step_type": step.step_type,
                    "error_code": code,
                },
            )
        validate_run_transition(run.status, "failed")
        run.status = "failed"
        run.finished_at = now
        run.result_summary = summary[:2_000]
        await append_event(
            session,
            run,
            "run.failed",
            {"error_code": code, "error_summary": summary[:500]},
        )

    async def _event(
        self, run_id: UUID, event_type: str, payload: dict[str, Any], actor_ref: str
    ) -> None:
        async with self.database.session_factory() as session:
            run = await session.get(AgentRun, run_id)
            if run is None:
                return
            await append_event(session, run, event_type, payload, actor_ref=actor_ref)
            await session.commit()
