from __future__ import annotations

from dataclasses import dataclass
from typing import Literal

from app.application.agent_tools import RegisteredTool, ToolContext


@dataclass(frozen=True)
class PolicyDecision:
    outcome: Literal["allow", "approval", "deny"]
    reason: str


class PolicyGate:
    """Development-era server policy. This is not a replacement for production RBAC/RLS."""

    _FORBIDDEN_ARGUMENT_KEYS = {
        "organization_id",
        "tenant_id",
        "project_id",
        "sql",
        "shell",
        "command",
        "path",
        "file_path",
        "api_key",
        "secret_key",
        "access_token",
        "refresh_token",
        "password",
    }

    def _contains_forbidden_key(self, value: object) -> bool:
        if isinstance(value, dict):
            for key, item in value.items():
                if str(key).lower() in self._FORBIDDEN_ARGUMENT_KEYS:
                    return True
                if self._contains_forbidden_key(item):
                    return True
        elif isinstance(value, list):
            return any(self._contains_forbidden_key(item) for item in value)
        return False

    def authorize(
        self,
        tool: RegisteredTool,
        tool_context: ToolContext,
        arguments: dict[str, object],
    ) -> PolicyDecision:
        if tool.manifest.category in {"destructive", "costly", "compute"}:
            return PolicyDecision("deny", "第四阶段未开放破坏性、高成本或算力操作")
        if self._contains_forbidden_key(arguments):
            return PolicyDecision("deny", "Tool 参数包含服务端保留的身份、路径或密钥字段")
        if tool.manifest.category == "read":
            return PolicyDecision("allow", "只读 Tool 允许在当前项目中使用")
        if tool.manifest.approval_policy == "always":
            return PolicyDecision("approval", "写操作或外部 Tool 必须经过持久化人工审批")
        return PolicyDecision("deny", "开发期默认拒绝未明确授权的 Tool")
