from __future__ import annotations

import asyncio
import os
from typing import Any
from uuid import UUID

from app.application.agent_tools import ToolRegistry
from app.application.agent_worker import AgentRunWorker
from app.core.config import Settings
from app.core.logging import configure_logging
from app.infrastructure.agent_skills import SkillRegistry
from app.infrastructure.database import Database
from app.schemas.agent import AgentDecision, AgentRuntimeResult, AgentToolCall


class DeterministicCanvasMediaRuntime:
    """Browser acceptance runtime. It exercises real Tool policy/approval/audit, not an LLM."""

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
        if cancellation.is_cancelled():
            raise RuntimeError("cancelled")
        if event_handler:
            await event_handler("model.started", {"test_runtime": "canvas-media-browser"})
        prior_tools = [item["tool"] for item in request.prior_results]
        if "media.plan_canvas_generation" not in prior_tools:
            decision = AgentDecision(
                kind="tool_call",
                plan_summary="读取当前镜头节点的服务端视频生成计划。",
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
            if not plan.get("default_model_id"):
                raise RuntimeError("no available video model")
            decision = AgentDecision(
                kind="tool_call",
                plan_summary="按服务端目录创建当前镜头的视频任务，等待人工审批。",
                tool_call=AgentToolCall(
                    tool_id="media.request_canvas_video",
                    tool_version=1,
                    arguments={
                        "workflow_id": str(self.workflow_id),
                        "node_id": str(self.node_id),
                        "goal": "Agent 为雨夜旧仓库镜头创建动态预览，保持角色连续性",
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
                plan_summary="视频生成任务已经持久化。",
                message=(
                    f"已创建视频任务 {generated['job_id']}；当前状态 {generated['status']}；"
                    f"费用状态 {generated['cost_status']}。画布任务节点 "
                    f"{generated['canvas_node_id']} 可直接定位。"
                ),
            )
        return AgentRuntimeResult(
            decision=decision,
            model_name="deterministic-canvas-media-browser-runtime",
            input_tokens=40,
            output_tokens=20,
            duration_ms=5,
            plan={"summary": decision.plan_summary},
        )


async def main() -> None:
    settings = Settings()
    configure_logging(settings.log_level)
    database = Database(settings)
    worker = AgentRunWorker(
        settings=settings,
        database=database,
        runtime=DeterministicCanvasMediaRuntime(
            UUID(os.environ["CANVAS_MEDIA_WORKFLOW_ID"]),
            UUID(os.environ["CANVAS_MEDIA_NODE_ID"]),
        ),
        tool_registry=ToolRegistry(settings),
        skill_registry=SkillRegistry(),
    )
    try:
        await worker.run_forever()
    finally:
        await database.dispose()


if __name__ == "__main__":
    asyncio.run(main())
