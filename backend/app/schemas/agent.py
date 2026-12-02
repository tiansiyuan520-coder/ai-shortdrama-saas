from datetime import datetime
from typing import Any, Literal
from uuid import UUID

from pydantic import BaseModel, ConfigDict, Field, model_validator

RunStatus = Literal[
    "queued",
    "planning",
    "running",
    "waiting_approval",
    "waiting_user",
    "completed",
    "failed",
    "cancelled",
]
StepStatus = Literal["pending", "running", "succeeded", "failed", "skipped", "cancelled"]
StepType = Literal["model_call", "tool_call", "approval", "state", "handoff"]
ApprovalStatus = Literal["pending", "approved", "rejected", "expired", "cancelled"]
ToolCategory = Literal["read", "write", "costly", "destructive", "external", "compute"]
RiskLevel = Literal["low", "medium", "high", "critical"]
ExecutionMode = Literal["in_process", "isolated_worker", "external_mcp"]
AuditLevel = Literal["basic", "full"]
IdempotencyMode = Literal["required", "optional", "none"]


class AgentModel(BaseModel):
    model_config = ConfigDict(
        from_attributes=True,
        str_strip_whitespace=True,
        extra="forbid",
    )


class AgentProfileRead(AgentModel):
    slug: str
    name: str
    description: str
    version: int
    skill_allowlist: list[str]
    tool_scope: list[str]
    supported_production_types: list[str]
    capability_policy: str
    model_policy: dict[str, Any]
    provider_configured: bool


class ToolManifestRead(AgentModel):
    tool_id: str
    version: int
    name: str
    description: str
    category: ToolCategory
    input_schema: dict[str, Any]
    output_schema: dict[str, Any]
    required_scopes: list[str]
    risk_level: RiskLevel
    approval_policy: Literal["never", "always", "risk_based"]
    timeout_seconds: float = Field(gt=0, le=600)
    retry_policy: dict[str, Any]
    idempotency: IdempotencyMode
    execution_mode: ExecutionMode
    audit_level: AuditLevel
    enabled: bool


class AgentSkillRead(AgentModel):
    skill_id: str
    version: str
    name: str
    summary: str
    source: str
    license: str
    content_digest: str
    required_tool_ids: list[str]
    references: list[str]


class AgentContextSelection(AgentModel):
    target_type: Literal[
        "SCRIPT",
        "EPISODE",
        "SCENE",
        "SHOT",
        "STORYBOARD",
        "ASSET",
        "PROMPT",
        "ARTIFACT",
        "PRODUCTION_TASK",
        "MEDIA",
        "CANVAS",
        "CANVAS_NODE",
    ]
    target_id: UUID
    target_version_id: UUID | None = None
    role: Literal["PRIMARY", "REFERENCE"] = "REFERENCE"


class AgentRunCanvasContextInput(AgentModel):
    workspace_type: Literal["CANVAS", "STANDARD_WORKBENCH", "DIRECTOR", "AGENT_STUDIO"] = "CANVAS"
    episode_id: UUID | None = None
    workflow_id: UUID | None = None
    canvas_revision: int | None = Field(default=None, ge=1)
    selected_node_ids: list[UUID] = Field(default_factory=list, max_length=50)
    explicit_contexts: list[AgentContextSelection] = Field(default_factory=list, max_length=20)


class AgentRunContextSnapshotRead(AgentModel):
    id: UUID
    run_id: UUID
    session_id: UUID
    project_id: UUID
    workspace_type: str
    episode_id: UUID | None = None
    workflow_id: UUID | None = None
    canvas_revision: int | None = None
    selected_node_ids: list[str] = Field(default_factory=list)
    selected_node_refs: list[dict[str, Any]] = Field(default_factory=list)
    explicit_contexts: list[dict[str, Any]] = Field(default_factory=list)
    context_manifest: dict[str, Any] = Field(default_factory=dict)
    created_at: datetime


class AgentContextRead(AgentModel):
    target_type: str
    target_id: UUID
    target_version_id: UUID | None
    role: str
    ordinal: int
    label: str
    route: str


class AgentSessionCreate(AgentModel):
    profile_slug: str = Field(default="director", min_length=1, max_length=80)
    title: str = Field(default="新对话", min_length=1, max_length=200)
    budget_limit_tokens: int = Field(default=100_000, ge=1_000, le=10_000_000)
    context: list[AgentContextSelection] = Field(default_factory=list, max_length=20)


class AgentSessionRead(AgentModel):
    id: UUID
    project_id: UUID
    user_ref: str
    profile_slug: str
    title: str
    status: str
    model_policy: dict[str, Any]
    tool_scope_snapshot: list[str]
    skill_allowlist: list[str]
    budget_limit_tokens: int
    production_type: str
    generation_route: str
    capability_status: str
    context: list[AgentContextRead] = Field(default_factory=list)
    created_at: datetime
    updated_at: datetime


class AgentSessionListRead(AgentModel):
    items: list[AgentSessionRead]
    total: int


class AgentMessageCreate(AgentModel):
    content: str = Field(min_length=1, max_length=50_000)
    skill_ids: list[str] = Field(default_factory=list, max_length=10)
    canvas_context: AgentRunCanvasContextInput | None = None


class AgentMessageRead(AgentModel):
    id: UUID
    session_id: UUID
    run_id: UUID | None
    role: str
    content: str
    created_at: datetime


class AgentRunRead(AgentModel):
    id: UUID
    project_id: UUID
    session_id: UUID
    parent_run_id: UUID | None
    profile_slug: str
    goal: str
    status: RunStatus
    plan: dict[str, Any]
    result_summary: str
    model_policy: dict[str, Any]
    tool_scope_snapshot: list[str]
    input_tokens: int
    output_tokens: int
    attempt_count: int
    created_at: datetime
    updated_at: datetime
    started_at: datetime | None
    finished_at: datetime | None
    cancel_requested_at: datetime | None
    context_snapshot: AgentRunContextSnapshotRead | None = None


class AgentMessagePostRead(AgentModel):
    message: AgentMessageRead
    run: AgentRunRead


class AgentStepRead(AgentModel):
    id: UUID
    run_id: UUID
    step_no: int
    step_type: StepType
    status: StepStatus
    input_summary: dict[str, Any]
    output_summary: dict[str, Any]
    model_name: str | None
    input_tokens: int
    output_tokens: int
    duration_ms: int
    error_code: str | None
    error_summary: str | None
    retry_count: int
    created_at: datetime
    started_at: datetime | None
    finished_at: datetime | None


class AgentRunEventRead(AgentModel):
    id: UUID
    run_id: UUID
    seq: int
    event_type: str
    payload: dict[str, Any]
    actor_ref: str
    created_at: datetime


class AgentBusinessLinkRead(AgentModel):
    id: UUID
    run_id: UUID
    invocation_id: UUID
    target_type: str
    target_id: UUID
    target_version_id: UUID | None
    action: Literal["CREATED", "UPDATED", "REFERENCED"]
    label: str
    route: str
    created_at: datetime


class AgentApprovalRead(AgentModel):
    id: UUID
    project_id: UUID
    run_id: UUID
    invocation_id: UUID
    tool_id: str
    tool_version: int
    requested_by: str
    approver_ref: str | None
    status: ApprovalStatus
    risk_level: RiskLevel
    parameter_summary: dict[str, Any]
    impact_summary: str
    expires_at: datetime
    reason: str | None
    created_at: datetime
    decided_at: datetime | None


class AgentApprovalDecision(AgentModel):
    decision: Literal["approved", "rejected"]
    note: str = Field(default="", max_length=500)


class AgentMcpConnectionRead(AgentModel):
    id: UUID
    project_id: UUID
    name: str
    transport: str
    server_ref: str
    allowed_tools: list[str]
    status: str
    created_at: datetime
    updated_at: datetime


class AgentMcpTestRead(AgentModel):
    connected: bool
    tools: list[str] = Field(default_factory=list)
    call_result: Any = None
    error_code: str | None = None
    error_summary: str | None = None
    duration_ms: int = 0


class AgentToolCall(AgentModel):
    tool_id: str = Field(min_length=1, max_length=160)
    tool_version: int = Field(ge=1)
    arguments: dict[str, Any] = Field(default_factory=dict)


class AgentDecision(AgentModel):
    kind: Literal["tool_call", "complete"]
    plan_summary: str = Field(default="", max_length=5_000)
    message: str = Field(default="", max_length=20_000)
    tool_call: AgentToolCall | None = None

    @model_validator(mode="after")
    def validate_action_payload(self) -> "AgentDecision":
        if self.kind == "tool_call" and self.tool_call is None:
            raise ValueError("tool_call action requires tool_call payload")
        if self.kind == "complete" and not self.message.strip():
            raise ValueError("complete action requires a user-facing message")
        return self


class AgentRuntimeResult(AgentModel):
    decision: AgentDecision
    model_name: str
    input_tokens: int = 0
    output_tokens: int = 0
    duration_ms: int = 0
    plan: dict[str, Any] = Field(default_factory=dict)
