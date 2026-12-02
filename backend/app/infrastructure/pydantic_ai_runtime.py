from __future__ import annotations

import asyncio
import json
from collections.abc import Awaitable, Callable
from dataclasses import dataclass
from time import perf_counter
from typing import Any

from pydantic_ai import Agent, CancellationToken, UsageLimits
from pydantic_ai.models.openai import OpenAIChatModel
from pydantic_ai.providers.deepseek import DeepSeekProvider
from pydantic_ai.providers.openai import OpenAIProvider

from app.core.config import Settings
from app.domain.agent_runtime import CancellationSignal
from app.schemas.agent import AgentDecision, AgentRuntimeResult


class AgentRuntimeError(RuntimeError):
    def __init__(self, code: str, message: str) -> None:
        super().__init__(message)
        self.code = code
        self.message = message


@dataclass(frozen=True)
class AgentRuntimePayload:
    goal: str
    system_prompt: str
    profile_slug: str
    project_context: dict[str, Any]
    selected_skills: list[dict[str, Any]]
    available_tools: list[dict[str, Any]]
    conversation: list[dict[str, Any]]
    prior_results: list[dict[str, Any]]
    model_policy: dict[str, Any]
    remaining_budget_tokens: int


class PydanticAIRuntimeAdapter:
    """PydanticAI is isolated here; domain and application code use AgentRuntimePort."""

    def __init__(self, settings: Settings) -> None:
        self.settings = settings

    def _build_model(self) -> OpenAIChatModel:
        if not self.settings.agent_provider_configured:
            raise AgentRuntimeError(
                "MODEL_PROVIDER_NOT_CONFIGURED",
                "未配置真实文本模型。请通过 AGENT_MODEL 与 AGENT_API_KEY 注入凭据。",
            )
        if self.settings.normalized_agent_provider == "deepseek":
            provider = DeepSeekProvider(
                api_key=self.settings.agent_api_key.get_secret_value(),
                base_url=self.settings.agent_base_url.strip() or None,
            )
        else:
            provider = OpenAIProvider(
                api_key=self.settings.agent_api_key.get_secret_value(),
                base_url=self.settings.agent_base_url.strip() or None,
            )
        return OpenAIChatModel(self.settings.agent_model.strip(), provider=provider)

    def _runtime_model_settings(self, request: AgentRuntimePayload) -> dict[str, Any]:
        settings: dict[str, Any] = {
            "temperature": float(request.model_policy.get("temperature", 0.2)),
        }
        if self.settings.normalized_agent_provider == "deepseek":
            settings["thinking"] = self.settings.agent_thinking_enabled
        return settings

    def _validate_model_snapshot(self, request: AgentRuntimePayload) -> None:
        if not self.settings.agent_provider_configured:
            raise AgentRuntimeError(
                "MODEL_PROVIDER_NOT_CONFIGURED",
                "未配置真实文本模型。请通过 AGENT_MODEL 与 AGENT_API_KEY 注入凭据。",
            )
        snapshot_provider = str(request.model_policy.get("provider", "")).strip().lower()
        snapshot_model = str(request.model_policy.get("model", "")).strip()
        snapshot_thinking = request.model_policy.get("thinking_enabled")
        if not snapshot_provider or not snapshot_model:
            raise AgentRuntimeError(
                "AGENT_MODEL_SNAPSHOT_MISSING",
                "Agent Run 缺少服务端模型快照，拒绝执行。",
            )
        if (
            snapshot_provider != self.settings.normalized_agent_provider
            or snapshot_model != self.settings.agent_model.strip()
            or (
                snapshot_thinking is not None
                and bool(snapshot_thinking) != self.settings.agent_thinking_enabled
            )
        ):
            raise AgentRuntimeError(
                "AGENT_MODEL_SNAPSHOT_MISMATCH",
                "Agent Run 的服务端模型快照与当前 Settings 不一致，请创建新 Session 后重试。",
            )

    @staticmethod
    def _prompt(request: AgentRuntimePayload) -> str:
        payload = {
            "profile": request.profile_slug,
            "goal": request.goal,
            "project_context": request.project_context,
            "selected_skills": request.selected_skills,
            "available_tools": request.available_tools,
            "conversation": request.conversation,
            "prior_tool_results": request.prior_results,
            "remaining_budget_tokens": request.remaining_budget_tokens,
        }
        return (
            "根据以下受控上下文决定下一步。只能选择 available_tools 中列出的 Tool，"
            "参数必须符合对应 input_schema。若信息足够并已完成业务目标，返回 complete。"
            "计划只写可观察的步骤，不写隐式思维链。\n\n"
            + json.dumps(payload, ensure_ascii=False, separators=(",", ":"))
        )

    async def decide(
        self,
        request: AgentRuntimePayload,
        *,
        cancellation: CancellationSignal,
        event_handler: Callable[[str, dict[str, Any]], Awaitable[None]] | None = None,
    ) -> AgentRuntimeResult:
        self._validate_model_snapshot(request)
        if event_handler:
            await event_handler("model.started", {"profile": request.profile_slug})
        started = perf_counter()
        token = CancellationToken()
        model_settings = self._runtime_model_settings(request)
        agent = Agent(
            self._build_model(),
            output_type=AgentDecision,
            system_prompt=request.system_prompt,
            retries=2,
        )
        max_steps = int(request.model_policy.get("max_steps", 16))
        run_task = asyncio.create_task(
            agent.run(
                self._prompt(request),
                model_settings=model_settings,
                usage_limits=UsageLimits(
                    request_limit=max_steps,
                    total_tokens_limit=max(1, request.remaining_budget_tokens),
                ),
                timeout=float(
                    request.model_policy.get(
                        "timeout_seconds", self.settings.agent_runtime_timeout_seconds
                    )
                ),
                cancellation_token=token,
            )
        )
        deadline = started + float(
            request.model_policy.get("timeout_seconds", self.settings.agent_runtime_timeout_seconds)
        )
        try:
            while True:
                if cancellation.is_cancelled():
                    token.cancel()
                remaining = deadline - perf_counter()
                if remaining <= 0:
                    token.cancel()
                    run_task.cancel()
                    raise AgentRuntimeError("MODEL_TIMEOUT", "模型调用超时")
                done, _ = await asyncio.wait({run_task}, timeout=min(0.5, remaining))
                if done:
                    break
            result = run_task.result()
        except asyncio.CancelledError as exc:
            raise AgentRuntimeError("MODEL_CANCELLED", "模型调用已取消") from exc
        except AgentRuntimeError:
            raise
        except Exception as exc:
            if cancellation.is_cancelled():
                raise AgentRuntimeError("MODEL_CANCELLED", "模型调用已取消") from exc
            raise AgentRuntimeError(
                "MODEL_PROVIDER_ERROR",
                f"模型 Provider 调用失败：{type(exc).__name__}",
            ) from exc
        finally:
            if not run_task.done():
                run_task.cancel()

        duration_ms = round((perf_counter() - started) * 1000)
        usage = getattr(result, "usage", None)
        input_tokens = int(getattr(usage, "input_tokens", 0) or 0)
        output_tokens = int(getattr(usage, "output_tokens", 0) or 0)
        response_payload = {
            "kind": result.output.kind,
            "has_tool_call": result.output.tool_call is not None,
        }
        if event_handler:
            await event_handler(
                "model.completed",
                {
                    "input_tokens": input_tokens,
                    "output_tokens": output_tokens,
                    "duration_ms": duration_ms,
                    "decision": response_payload,
                },
            )
        plan = {
            "summary": result.output.plan_summary,
            "next_action": response_payload,
        }
        return AgentRuntimeResult(
            decision=result.output,
            model_name=self.settings.agent_model.strip(),
            input_tokens=input_tokens,
            output_tokens=output_tokens,
            duration_ms=duration_ms,
            plan=plan,
        )
