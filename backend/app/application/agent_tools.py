from __future__ import annotations

import asyncio
import json
from collections.abc import Awaitable, Callable
from dataclasses import dataclass
from hashlib import sha256
from typing import Any
from uuid import UUID, uuid4

from pydantic import BaseModel, ConfigDict, Field, ValidationError
from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.application import assets as asset_service
from app.application import episodes as episode_service
from app.application import scripts as script_service
from app.application import workflows as workflow_service
from app.application.common import get_project_or_404
from app.core.config import Settings
from app.core.errors import ApiError
from app.domain import node_registry
from app.infrastructure.database_models import (
    Asset,
    Episode,
    Script,
    Workflow,
)
from app.schemas.agent import (
    AuditLevel,
    ExecutionMode,
    IdempotencyMode,
    RiskLevel,
    ToolCategory,
    ToolManifestRead,
)
from app.schemas.studio import (
    AssetCreate,
    AssetType,
    EpisodeCreate,
    ScriptCreate,
)
from app.schemas.workflows import (
    BusinessReferenceInput,
    BusinessRefKind,
    Viewport,
    WorkflowCanvasSave,
    WorkflowEdgeWrite,
    WorkflowNodeConfigWrite,
    WorkflowNodeWrite,
)


@dataclass(frozen=True)
class ToolContext:
    session: AsyncSession
    settings: Settings
    organization_id: UUID
    project_id: UUID
    run_id: UUID
    session_id: UUID
    user_ref: str
    profile_slug: str
    production_type: str = "UNSPECIFIED"
    generation_route: str = "UNSPECIFIED"
    capability_status: str = "UNAVAILABLE"
    idempotency_key: str = ""


class ToolExecutionError(RuntimeError):
    def __init__(self, code: str, message: str) -> None:
        super().__init__(message)
        self.code = code
        self.message = message


@dataclass(frozen=True)
class ToolResult:
    content: dict[str, Any]
    digest: str
    business_links: tuple[ToolBusinessLink, ...] = ()


@dataclass(frozen=True)
class ToolBusinessLink:
    target_type: str
    target_id: UUID
    action: str
    label: str
    route: str
    target_version_id: UUID | None = None


ToolHandler = Callable[[ToolContext, BaseModel], Awaitable[dict[str, Any]]]
ApprovalSummaryHandler = Callable[[ToolContext, BaseModel], Awaitable[str]]


@dataclass(frozen=True)
class RegisteredTool:
    manifest: ToolManifestRead
    input_model: type[BaseModel]
    handler: ToolHandler
    approval_summary: ApprovalSummaryHandler | None = None


class EmptyInput(BaseModel):
    model_config = ConfigDict(extra="forbid")


class ScriptListInput(BaseModel):
    model_config = ConfigDict(extra="forbid")
    limit: int = Field(default=20, ge=1, le=100)


class EpisodeListInput(BaseModel):
    model_config = ConfigDict(extra="forbid")
    script_id: UUID | None = None


class AssetListInput(BaseModel):
    model_config = ConfigDict(extra="forbid")
    asset_type: AssetType | None = None


class WorkflowStateInput(BaseModel):
    model_config = ConfigDict(extra="forbid")
    workflow_id: UUID | None = None


class ScriptDraftInput(BaseModel):
    model_config = ConfigDict(extra="forbid")
    title: str = Field(min_length=1, max_length=160)
    description: str = Field(default="", max_length=20_000)
    content: str = Field(default="", max_length=2_000_000)


class EpisodeDraftInput(BaseModel):
    model_config = ConfigDict(extra="forbid")
    script_id: UUID
    title: str = Field(min_length=1, max_length=180)
    summary: str = Field(default="", max_length=20_000)
    content: str = Field(default="", max_length=2_000_000)
    duration_seconds: int | None = Field(default=None, ge=1, le=7200)


class CharacterCreateInput(BaseModel):
    model_config = ConfigDict(extra="forbid")
    name: str = Field(min_length=1, max_length=160)
    aliases: str = Field(default="", max_length=1_000)
    summary: str = Field(default="", max_length=20_000)
    description: str = Field(default="", max_length=50_000)
    gender: str = Field(default="", max_length=60)
    age_description: str = Field(default="", max_length=120)
    personality: str = Field(default="", max_length=10_000)
    appearance: str = Field(default="", max_length=20_000)
    background: str = Field(default="", max_length=20_000)
    role: str = Field(default="", max_length=120)


class CanvasReferenceNodeInput(BaseModel):
    model_config = ConfigDict(extra="forbid")
    workflow_id: UUID
    ref_kind: BusinessRefKind
    ref_id: UUID
    name: str = Field(min_length=1, max_length=160)
    position_x: float | None = Field(default=None, ge=-1_000_000, le=1_000_000)
    position_y: float | None = Field(default=None, ge=-1_000_000, le=1_000_000)


class McpEchoInput(BaseModel):
    model_config = ConfigDict(extra="forbid")
    message: str = Field(default="", max_length=2_000)


def _manifest(
    tool_id: str,
    name: str,
    description: str,
    category: ToolCategory,
    input_model: type[BaseModel],
    *,
    required_scopes: list[str],
    risk_level: RiskLevel = "low",
    approval_policy: str = "never",
    timeout_seconds: float = 10,
    idempotency: IdempotencyMode = "none",
    execution_mode: ExecutionMode = "in_process",
    audit_level: AuditLevel = "basic",
) -> ToolManifestRead:
    return ToolManifestRead(
        tool_id=tool_id,
        version=1,
        name=name,
        description=description,
        category=category,
        input_schema=input_model.model_json_schema(),
        output_schema={"type": "object"},
        required_scopes=required_scopes,
        risk_level=risk_level,
        approval_policy=approval_policy,
        timeout_seconds=timeout_seconds,
        retry_policy={"max_retries": 0 if category in {"write", "external"} else 1},
        idempotency=idempotency,
        execution_mode=execution_mode,
        audit_level=audit_level,
        enabled=True,
    )


def _digest_json(value: Any) -> str:
    canonical = json.dumps(value, ensure_ascii=False, sort_keys=True, separators=(",", ":"))
    return sha256(canonical.encode("utf-8")).hexdigest()


def _safe_summary(value: dict[str, Any], max_chars: int = 4_000) -> dict[str, Any]:
    encoded = json.dumps(value, ensure_ascii=False, separators=(",", ":"))
    if len(encoded) <= max_chars:
        return value
    return {
        "truncated": True,
        "digest": _digest_json(value),
        "preview": encoded[:max_chars],
    }


def _safe_argument_value(value: Any, depth: int = 0) -> Any:
    if depth >= 4:
        return "…"
    if isinstance(value, str):
        return value[:500]
    if isinstance(value, dict):
        return {
            str(key): _safe_argument_value(item, depth + 1)
            for key, item in list(value.items())[:30]
        }
    if isinstance(value, list):
        return {
            "count": len(value),
            "items": [_safe_argument_value(item, depth + 1) for item in value[:5]],
        }
    return value


async def _project_context(ctx: ToolContext, _: BaseModel) -> dict[str, Any]:
    project = await get_project_or_404(ctx.session, ctx.project_id)
    counts: dict[str, int] = {}
    for key, model in (
        ("scripts", Script),
        ("episodes", Episode),
        ("assets", Asset),
        ("workflows", Workflow),
    ):
        counts[key] = int(
            await ctx.session.scalar(
                select(func.count())
                .select_from(model)
                .where(
                    model.organization_id == ctx.organization_id,
                    model.project_id == ctx.project_id,
                    model.deleted_at.is_(None),
                )
            )
            or 0
        )
    return {
        "id": str(project.id),
        "name": project.name,
        "description": project.description[:4_000],
        "project_type": project.project_type,
        "genre": project.genre,
        "style": project.style,
        "target_audience": project.target_audience,
        "planned_episode_count": project.planned_episode_count,
        "episode_duration_seconds": project.episode_duration_seconds,
        "status": project.status,
        "counts": counts,
    }


async def _script_list(ctx: ToolContext, raw: BaseModel) -> dict[str, Any]:
    payload = ScriptListInput.model_validate(raw)
    items, total = await script_service.list_scripts(ctx.session, ctx.project_id)
    return {
        "total": total,
        "items": [
            {
                "id": str(item.id),
                "title": item.title,
                "description": item.description[:1_000],
                "status": item.status,
                "current_revision": item.current_revision,
                "content_excerpt": item.content[:2_000],
                "updated_at": item.updated_at.isoformat(),
            }
            for item in items[: payload.limit]
        ],
    }


async def _episode_list(ctx: ToolContext, raw: BaseModel) -> dict[str, Any]:
    payload = EpisodeListInput.model_validate(raw)
    items, total = await episode_service.list_episodes(
        ctx.session, ctx.project_id, payload.script_id
    )
    return {
        "total": total,
        "items": [
            {
                "id": str(item.id),
                "script_id": str(item.script_id),
                "episode_no": item.episode_no,
                "title": item.title,
                "summary": item.summary[:2_000],
                "content_excerpt": item.content[:1_000],
                "status": item.status,
                "duration_seconds": item.duration_seconds,
            }
            for item in items
        ],
    }


async def _asset_list(ctx: ToolContext, raw: BaseModel) -> dict[str, Any]:
    payload = AssetListInput.model_validate(raw)
    items, total = await asset_service.list_assets(ctx.session, ctx.project_id, payload.asset_type)
    return {
        "total": total,
        "items": [
            {
                "id": str(item.id),
                "asset_type": item.asset_type,
                "name": item.name,
                "aliases": item.aliases,
                "summary": item.summary[:2_000],
                "description": item.description[:2_000],
                "status": item.status,
                "role": item.role,
                "gender": item.gender,
                "age_description": item.age_description,
                "personality": item.personality[:1_000],
                "appearance": item.appearance[:1_000],
                "background": item.background[:1_000],
                "scene_type": item.scene_type,
                "location": item.location,
                "prop_type": item.prop_type,
            }
            for item in items
        ],
    }


async def _workflow_state(ctx: ToolContext, raw: BaseModel) -> dict[str, Any]:
    payload = WorkflowStateInput.model_validate(raw)
    if payload.workflow_id is None:
        listing = await workflow_service.list_workflows(ctx.session, ctx.project_id)
        if not listing.items:
            return {"workflow": None, "nodes": [], "edges": [], "validation": None}
        workflow_id = listing.items[0].id
    else:
        workflow_id = payload.workflow_id
    canvas = await workflow_service.read_canvas(
        ctx.session,
        workflow_id,
        node_offset=0,
        node_limit=500,
        edge_offset=0,
        edge_limit=1_000,
    )
    validation = await workflow_service.validate_workflow(ctx.session, workflow_id)
    return {
        "workflow": {
            "id": str(canvas.workflow.id),
            "name": canvas.workflow.name,
            "revision": canvas.workflow.revision,
            "node_total": canvas.node_total,
            "edge_total": canvas.edge_total,
        },
        "nodes": [
            {
                "id": str(node.id),
                "node_type_id": node.node_type_id,
                "name": node.name,
                "business_ref": (
                    {
                        "kind": node.business_ref.kind,
                        "id": str(node.business_ref.id),
                        "label": node.business_ref.label,
                        "resolved": node.business_ref.resolved,
                    }
                    if node.business_ref
                    else None
                ),
            }
            for node in canvas.nodes
        ],
        "edges": [
            {
                "id": str(edge.id),
                "source_node_id": str(edge.source_node_id),
                "target_node_id": str(edge.target_node_id),
                "data_type": edge.data_type,
            }
            for edge in canvas.edges
        ],
        "validation": {
            "valid": validation.valid,
            "issues": [issue.model_dump(mode="json") for issue in validation.issues[:50]],
        },
    }


async def _script_create(ctx: ToolContext, raw: BaseModel) -> dict[str, Any]:
    payload = ScriptDraftInput.model_validate(raw)
    result = await script_service.create_script(
        ctx.session,
        ctx.project_id,
        ScriptCreate(
            title=payload.title,
            description=payload.description,
            content=payload.content,
            status="draft",
        ),
    )
    return {
        **result.model_dump(mode="json"),
        "_business_links": [
            {
                "target_type": "SCRIPT",
                "target_id": str(result.id),
                "action": "CREATED",
                "label": result.title,
                "route": f"/projects/{ctx.project_id}/scripts",
            }
        ],
    }


async def _episode_create(ctx: ToolContext, raw: BaseModel) -> dict[str, Any]:
    payload = EpisodeDraftInput.model_validate(raw)
    result = await episode_service.create_episode(
        ctx.session,
        ctx.project_id,
        EpisodeCreate(
            script_id=payload.script_id,
            title=payload.title,
            summary=payload.summary,
            content=payload.content,
            duration_seconds=payload.duration_seconds,
            status="draft",
        ),
    )
    return {
        **result.model_dump(mode="json"),
        "_business_links": [
            {
                "target_type": "EPISODE",
                "target_id": str(result.id),
                "action": "CREATED",
                "label": f"EP{result.episode_no:02d} {result.title}",
                "route": f"/projects/{ctx.project_id}/episodes?episodeId={result.id}",
            }
        ],
    }


async def _character_create(ctx: ToolContext, raw: BaseModel) -> dict[str, Any]:
    payload = CharacterCreateInput.model_validate(raw)
    result = await asset_service.create_asset(
        ctx.session,
        ctx.project_id,
        AssetCreate(asset_type="character", status="active", **payload.model_dump()),
    )
    return {
        **result.model_dump(mode="json"),
        "_business_links": [
            {
                "target_type": "ASSET",
                "target_id": str(result.id),
                "target_version_id": (
                    str(result.current_version_id) if result.current_version_id else None
                ),
                "action": "CREATED",
                "label": result.name,
                "route": f"/projects/{ctx.project_id}/assets/{result.id}",
            }
        ],
    }


async def _canvas_create_reference_node(ctx: ToolContext, raw: BaseModel) -> dict[str, Any]:
    payload = CanvasReferenceNodeInput.model_validate(raw)
    canvas = await workflow_service.read_canvas(
        ctx.session,
        payload.workflow_id,
        node_offset=0,
        node_limit=5_000,
        edge_offset=0,
        edge_limit=10_000,
    )
    workflow = await workflow_service.get_workflow_or_404(ctx.session, payload.workflow_id)
    if workflow.organization_id != ctx.organization_id or workflow.project_id != ctx.project_id:
        raise ToolExecutionError("TOOL_PROJECT_SCOPE_DENIED", "工作流不属于当前项目")
    node_type_id = f"business.{payload.ref_kind}"
    definition = node_registry.get_node_definition(node_type_id)
    if definition is None:
        raise ToolExecutionError("TOOL_NODE_TYPE_INVALID", "业务引用节点类型不存在")
    node_id = uuid4()
    position_x = payload.position_x
    position_y = payload.position_y
    if position_x is None:
        position_x = max((item.position.x + item.width for item in canvas.nodes), default=0) + 80
    if position_y is None:
        position_y = 0
    nodes = [
        WorkflowNodeWrite(
            id=item.id,
            node_type_id=item.node_type_id,
            node_type_version=item.node_type_version,
            name=item.name,
            position=item.position,
            width=item.width,
            height=item.height,
            z_index=item.z_index,
            parent_node_id=item.parent_node_id,
            business_ref=(
                BusinessReferenceInput(kind=item.business_ref.kind, id=item.business_ref.id)
                if item.business_ref
                else None
            ),
        )
        for item in canvas.nodes
    ]
    configs = [
        WorkflowNodeConfigWrite(
            node_id=item.node_id,
            parameters=item.parameters,
            input_config=item.input_config,
            output_config=item.output_config,
            text_content=item.text_content,
            schema_version=item.schema_version,
        )
        for item in canvas.node_configs
    ]
    edges = [
        WorkflowEdgeWrite(
            id=item.id,
            source_node_id=item.source_node_id,
            source_port_id=item.source_port_id,
            target_node_id=item.target_node_id,
            target_port_id=item.target_port_id,
            edge_type=item.edge_type,
        )
        for item in canvas.edges
    ]
    nodes.append(
        WorkflowNodeWrite(
            id=node_id,
            node_type_id=node_type_id,
            node_type_version=definition.version,
            name=payload.name,
            position={"x": position_x, "y": position_y},
            business_ref=BusinessReferenceInput(kind=payload.ref_kind, id=payload.ref_id),
        )
    )
    configs.append(
        WorkflowNodeConfigWrite(
            node_id=node_id,
            parameters=definition.default_parameters,
            schema_version=1,
        )
    )
    saved = await workflow_service.save_canvas(
        ctx.session,
        payload.workflow_id,
        WorkflowCanvasSave(
            base_revision=canvas.workflow.revision,
            client_sequence=canvas.workflow.last_save_client_sequence + 1,
            idempotency_key=f"agent-{node_id}",
            viewport=Viewport.model_validate(canvas.workflow.viewport),
            nodes=nodes,
            node_configs=configs,
            edges=edges,
        ),
    )
    return {
        "workflow_id": str(saved.workflow_id),
        "workflow_revision": saved.revision,
        "node_id": str(node_id),
        "_business_links": [
            {
                "target_type": "CANVAS_NODE",
                "target_id": str(node_id),
                "action": "CREATED",
                "label": payload.name,
                "route": f"/projects/{ctx.project_id}/workflows/{payload.workflow_id}",
            }
        ],
    }


async def _mcp_echo(ctx: ToolContext, raw: BaseModel) -> dict[str, Any]:
    payload = McpEchoInput.model_validate(raw)
    from app.infrastructure.agent_mcp import mcp_test_worker

    project = await get_project_or_404(ctx.session, ctx.project_id)
    message = payload.message or project.name
    result = await mcp_test_worker(
        server_ref="app.agent.mcp_test_server",
        allowed_tools=["echo_project"],
        timeout_seconds=ctx.settings.agent_mcp_worker_timeout_seconds,
        call_tool="echo_project",
        call_arguments={"project_name": message[:500]},
    )
    if not result.connected:
        raise ToolExecutionError(
            result.error_code or "MCP_UNAVAILABLE", result.error_summary or "MCP 不可用"
        )
    return {
        "trust": "untrusted_external",
        "connection": "local-development-whitelist",
        "result": result.call_result,
    }


class ToolRegistry:
    def __init__(self, settings: Settings) -> None:
        self.settings = settings
        self._tools: dict[str, RegisteredTool] = {
            "project.get_context": RegisteredTool(
                _manifest(
                    "project.get_context",
                    "读取项目上下文",
                    "读取当前项目摘要、风格、集数与关键业务状态。",
                    "read",
                    EmptyInput,
                    required_scopes=["project:read"],
                ),
                EmptyInput,
                _project_context,
            ),
            "script.list": RegisteredTool(
                _manifest(
                    "script.list",
                    "列出剧本",
                    "列出当前项目剧本及有限正文摘要。",
                    "read",
                    ScriptListInput,
                    required_scopes=["script:read"],
                ),
                ScriptListInput,
                _script_list,
            ),
            "episode.list": RegisteredTool(
                _manifest(
                    "episode.list",
                    "列出分集",
                    "按剧本或项目列出分集摘要。",
                    "read",
                    EpisodeListInput,
                    required_scopes=["episode:read"],
                ),
                EpisodeListInput,
                _episode_list,
            ),
            "asset.list": RegisteredTool(
                _manifest(
                    "asset.list",
                    "列出资产",
                    "按角色、场景或道具列出当前项目结构化资产。",
                    "read",
                    AssetListInput,
                    required_scopes=["asset:read"],
                ),
                AssetListInput,
                _asset_list,
            ),
            "workflow.get_state": RegisteredTool(
                _manifest(
                    "workflow.get_state",
                    "读取工作流状态",
                    "读取当前工作流节点、边和结构校验摘要。",
                    "read",
                    WorkflowStateInput,
                    required_scopes=["workflow:read"],
                    timeout_seconds=20,
                ),
                WorkflowStateInput,
                _workflow_state,
            ),
            "script.create_draft": RegisteredTool(
                _manifest(
                    "script.create_draft",
                    "创建剧本草稿",
                    "通过剧本 Use Case 创建真实剧本及初始版本。",
                    "write",
                    ScriptDraftInput,
                    required_scopes=["script:write"],
                    risk_level="medium",
                    approval_policy="always",
                    timeout_seconds=15,
                    idempotency="required",
                    audit_level="full",
                ),
                ScriptDraftInput,
                _script_create,
            ),
            "episode.create_draft": RegisteredTool(
                _manifest(
                    "episode.create_draft",
                    "创建分集草稿",
                    "通过分集 Use Case 在真实剧本下创建分集。",
                    "write",
                    EpisodeDraftInput,
                    required_scopes=["episode:write"],
                    risk_level="medium",
                    approval_policy="always",
                    timeout_seconds=15,
                    idempotency="required",
                    audit_level="full",
                ),
                EpisodeDraftInput,
                _episode_create,
            ),
            "asset.create_character": RegisteredTool(
                _manifest(
                    "asset.create_character",
                    "创建角色资产",
                    "通过资产 Use Case 创建结构化角色档案。",
                    "write",
                    CharacterCreateInput,
                    required_scopes=["asset:write"],
                    risk_level="medium",
                    approval_policy="always",
                    timeout_seconds=15,
                    idempotency="required",
                    audit_level="full",
                ),
                CharacterCreateInput,
                _character_create,
            ),
            "canvas.create_reference_node": RegisteredTool(
                _manifest(
                    "canvas.create_reference_node",
                    "创建画布引用节点",
                    "通过工作流命令服务创建当前项目业务引用节点。",
                    "write",
                    CanvasReferenceNodeInput,
                    required_scopes=["workflow:write"],
                    risk_level="medium",
                    approval_policy="always",
                    timeout_seconds=30,
                    idempotency="required",
                    audit_level="full",
                ),
                CanvasReferenceNodeInput,
                _canvas_create_reference_node,
            ),
            "mcp.local.echo_project": RegisteredTool(
                _manifest(
                    "mcp.local.echo_project",
                    "本地 MCP 回显",
                    "经独立 Worker 调用开发白名单本地 MCP 测试工具。",
                    "external",
                    McpEchoInput,
                    required_scopes=["mcp:call"],
                    risk_level="high",
                    approval_policy="always",
                    timeout_seconds=20,
                    idempotency="required",
                    execution_mode="external_mcp",
                    audit_level="full",
                ),
                McpEchoInput,
                _mcp_echo,
            ),
        }
        from app.application.agent_canvas_tools import register_canvas_tools
        from app.application.agent_media_tools import register_media_tools
        from app.application.agent_production_tools import register_production_tools

        register_production_tools(self._tools, self.settings)
        register_canvas_tools(self._tools, self.settings)
        register_media_tools(self._tools, self.settings)

    def list_manifests(self, *, allowed_ids: list[str] | None = None) -> list[ToolManifestRead]:
        return [
            tool.manifest
            for tool_id, tool in self._tools.items()
            if allowed_ids is None or tool_id in allowed_ids
        ]

    def resolve(self, tool_id: str, version: int) -> RegisteredTool:
        tool = self._tools.get(tool_id)
        if tool is None:
            raise ToolExecutionError("TOOL_NOT_REGISTERED", "Tool 未注册")
        if tool.manifest.version != version:
            raise ToolExecutionError("TOOL_VERSION_NOT_FOUND", "Tool 版本不存在")
        if not tool.manifest.enabled:
            raise ToolExecutionError("TOOL_DISABLED", "Tool 已停用")
        return tool

    def validate_arguments(
        self, tool_id: str, version: int, arguments: dict[str, Any]
    ) -> BaseModel:
        tool = self.resolve(tool_id, version)
        try:
            return tool.input_model.model_validate(arguments)
        except ValidationError as exc:
            safe_errors = [
                {"location": list(error["loc"]), "message": error["msg"], "type": error["type"]}
                for error in exc.errors()
            ]
            raise ToolExecutionError(
                "TOOL_ARGUMENT_INVALID", json.dumps(safe_errors, ensure_ascii=False)
            ) from exc

    async def invoke(
        self, tool_id: str, version: int, arguments: dict[str, Any], ctx: ToolContext
    ) -> ToolResult:
        tool = self.resolve(tool_id, version)
        validated = self.validate_arguments(tool_id, version, arguments)
        try:
            async with asyncio.timeout(tool.manifest.timeout_seconds):
                content = await tool.handler(ctx, validated)
        except TimeoutError as exc:
            raise ToolExecutionError("TOOL_TIMEOUT", "Tool 执行超时") from exc
        except ApiError as exc:
            raise ToolExecutionError(exc.code, exc.message) from exc
        except ToolExecutionError:
            raise
        except Exception as exc:
            raise ToolExecutionError(
                "TOOL_EXECUTION_FAILED", f"Tool 执行失败：{type(exc).__name__}"
            ) from exc
        raw_links = content.pop("_business_links", [])
        encoded = json.dumps(content, ensure_ascii=False, separators=(",", ":"))
        if len(encoded) > self.settings.agent_tool_result_max_chars:
            content = {
                "truncated": True,
                "digest": _digest_json(content),
                "preview": encoded[: self.settings.agent_tool_result_max_chars],
            }
        business_links: list[ToolBusinessLink] = []
        if isinstance(raw_links, list):
            for item in raw_links:
                if not isinstance(item, dict):
                    continue
                try:
                    business_links.append(
                        ToolBusinessLink(
                            target_type=str(item["target_type"]).upper(),
                            target_id=UUID(str(item["target_id"])),
                            target_version_id=(
                                UUID(str(item["target_version_id"]))
                                if item.get("target_version_id")
                                else None
                            ),
                            action=str(item.get("action") or "CREATED").upper(),
                            label=str(item["label"])[:240],
                            route=str(item["route"])[:500],
                        )
                    )
                except (KeyError, ValueError):
                    continue
        return ToolResult(
            content=content,
            digest=_digest_json(content),
            business_links=tuple(business_links),
        )

    @staticmethod
    def args_digest(arguments: dict[str, Any]) -> str:
        return _digest_json(arguments)

    @staticmethod
    def safe_args_summary(arguments: dict[str, Any]) -> dict[str, Any]:
        summary = {str(key): _safe_argument_value(value) for key, value in arguments.items()}
        return _safe_summary(summary)
