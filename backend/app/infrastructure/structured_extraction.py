from __future__ import annotations

import json
from dataclasses import dataclass
from time import perf_counter
from typing import TypeVar

from pydantic import BaseModel
from pydantic_ai import Agent, UsageLimits
from pydantic_ai.models.openai import OpenAIChatModel
from pydantic_ai.providers.deepseek import DeepSeekProvider
from pydantic_ai.providers.openai import OpenAIProvider

from app.core.config import Settings
from app.infrastructure.pydantic_ai_runtime import AgentRuntimeError
from app.schemas.completeness import (
    ContinuityScanDraftCreate,
    ScriptParseDraftCreate,
    StructuredScriptRewriteOutput,
)

OutputT = TypeVar("OutputT", bound=BaseModel)


@dataclass(frozen=True)
class StructuredExtractionResult:
    output: BaseModel
    model_name: str
    input_tokens: int
    output_tokens: int
    duration_ms: int


class StructuredExtractionAdapter:
    def __init__(self, settings: Settings) -> None:
        self.settings = settings

    def _model(self) -> OpenAIChatModel:
        if not self.settings.agent_provider_configured:
            raise AgentRuntimeError("MODEL_PROVIDER_NOT_CONFIGURED", "未配置真实文本模型")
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
        return OpenAIChatModel(self.settings.agent_model, provider=provider)

    async def run(
        self,
        output_type: type[OutputT],
        *,
        system_prompt: str,
        payload: dict[str, object],
        model_settings: dict[str, object] | None = None,
    ) -> StructuredExtractionResult:
        started = perf_counter()
        effective_settings: dict[str, object] = {
            "temperature": 0.1,
            **(
                {"thinking": self.settings.agent_thinking_enabled}
                if self.settings.normalized_agent_provider == "deepseek"
                else {}
            ),
        }
        if model_settings:
            for key in ("temperature", "max_tokens", "top_p"):
                if key in model_settings and model_settings[key] is not None:
                    effective_settings[key] = model_settings[key]
        try:
            result = await Agent(
                self._model(),
                output_type=output_type,
                system_prompt=system_prompt,
                retries=2,
            ).run(
                json.dumps(payload, ensure_ascii=False, separators=(",", ":")),
                model_settings=effective_settings,
                usage_limits=UsageLimits(total_tokens_limit=100_000),
                timeout=self.settings.agent_runtime_timeout_seconds,
            )
        except AgentRuntimeError:
            raise
        except Exception as exc:
            raise AgentRuntimeError(
                "MODEL_PROVIDER_ERROR", f"模型 Provider 调用失败：{type(exc).__name__}"
            ) from exc
        usage = getattr(result, "usage", None)
        return StructuredExtractionResult(
            output=result.output,
            model_name=self.settings.agent_model,
            input_tokens=int(getattr(usage, "input_tokens", 0) or 0),
            output_tokens=int(getattr(usage, "output_tokens", 0) or 0),
            duration_ms=round((perf_counter() - started) * 1000),
        )

    async def parse_script(self, payload: dict[str, object]) -> StructuredExtractionResult:
        return await self.run(
            ScriptParseDraftCreate,
            system_prompt=(
                "你是受控剧本结构提取器。只输出 JSON Schema 要求的结构。"
                "所有 source_excerpt 必须逐字来自输入剧本。"
                "人物只能使用 name_hint，不得发明 Asset UUID。每一幕包含可追溯 blocks/lines。"
            ),
            payload=payload,
        )

    async def scan_continuity(self, payload: dict[str, object]) -> StructuredExtractionResult:
        return await self.run(
            ContinuityScanDraftCreate,
            system_prompt=(
                "你是短剧连续性审校器。只报告输入对象之间可证实的服装、伤势、道具、离场、知情、时间、"
                "地点、空间、镜头方向和外观冲突。"
                "evidence_ids 只能使用输入中给出的 Scene/Shot UUID。"
                "没有问题时 findings 返回空数组。"
            ),
            payload=payload,
        )

    async def rewrite_structured_script(
        self, payload: dict[str, object]
    ) -> StructuredExtractionResult:
        return await self.run(
            StructuredScriptRewriteOutput,
            system_prompt=(
                "你是受控剧本局部重写器。只修改输入 target 允许的剧本 Line 文本；"
                "target_line_id 必须来自输入 allowed_lines，不得返回其他 UUID。"
                "只有 target_type=SCENE 时才可提供 scene_heading。"
                "保持人物、事实、场次和来源锚点不变，不做整剧重写。"
            ),
            payload=payload,
        )

    async def render_plain_screenplay(
        self,
        output_type: type[OutputT],
        *,
        system_prompt: str,
        payload: dict[str, object],
        model_settings: dict[str, object] | None = None,
    ) -> StructuredExtractionResult:
        return await self.run(
            output_type,
            system_prompt=(
                system_prompt + " 剧本正文必须是纯文本镜头剧本：场景标题、动作描写、"
                "“角色名：台词”逐行书写，不要输出 JSON、Markdown 或结构对象。"
            ),
            payload=payload,
            model_settings=model_settings,
        )
