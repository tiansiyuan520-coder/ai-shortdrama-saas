from datetime import datetime
from typing import Any, Literal
from uuid import UUID

from pydantic import BaseModel, ConfigDict, Field, model_validator

from app.schemas.production import CanvasTaskProjectionRead

ExecutionStatus = Literal["idle", "not_executable"]
NodeDataType = Literal[
    "string",
    "number",
    "boolean",
    "object",
    "array",
    "image",
    "video",
    "audio",
    "file",
    "media",
    "project",
    "script",
    "episode",
    "character",
    "scene",
    "prop",
    "shot",
    "storyboard",
    "task",
]
PortDirection = Literal["input", "output"]
BusinessRefKind = Literal[
    "project",
    "script",
    "episode",
    "character",
    "scene",
    "prop",
    "shot",
    "storyboard",
    "task",
    "media",
]
WorkflowIssueSeverity = Literal["error", "warning"]
CyclePolicy = Literal["forbid", "allow_future"]


class WorkflowModel(BaseModel):
    model_config = ConfigDict(from_attributes=True, str_strip_whitespace=True)


class Position(WorkflowModel):
    x: float = Field(ge=-1_000_000, le=1_000_000)
    y: float = Field(ge=-1_000_000, le=1_000_000)


class Viewport(WorkflowModel):
    x: float = Field(default=0, ge=-1_000_000, le=1_000_000)
    y: float = Field(default=0, ge=-1_000_000, le=1_000_000)
    zoom: float = Field(default=1, ge=0.05, le=4)


class WorkflowCreate(WorkflowModel):
    name: str = Field(min_length=1, max_length=160)
    description: str = Field(default="", max_length=20_000)


class WorkflowUpdate(WorkflowModel):
    name: str | None = Field(default=None, min_length=1, max_length=160)
    description: str | None = Field(default=None, max_length=20_000)


class WorkflowCopy(WorkflowModel):
    name: str | None = Field(default=None, min_length=1, max_length=160)


class WorkflowRead(WorkflowModel):
    id: UUID
    project_id: UUID
    name: str
    description: str
    schema_version: int
    viewport: Viewport
    revision: int
    last_save_client_sequence: int
    node_count: int
    edge_count: int
    created_at: datetime
    updated_at: datetime


class WorkflowListRead(WorkflowModel):
    items: list[WorkflowRead]
    total: int


class BusinessReferenceInput(WorkflowModel):
    kind: BusinessRefKind
    id: UUID


class BusinessReferenceRead(WorkflowModel):
    kind: BusinessRefKind
    id: UUID
    resolved: bool
    label: str


class CanvasGenerationProjectionRead(WorkflowModel):
    job_id: UUID
    task_id: UUID
    output_id: UUID | None = None
    media_type: Literal["IMAGE", "VIDEO"]
    model_key: str
    model_display_name: str
    provider_key: str
    width: int | None = None
    height: int | None = None
    duration_seconds: int | None = None
    fps: int | None = None
    audio_enabled: bool | None = None
    status: str
    simulation_only: bool
    cost_status: str
    adoption_status: Literal["ADOPTED", "REJECTED", "PENDING"] = "PENDING"
    adoption_role: str | None = None


class CanvasGenerationSourceRead(WorkflowModel):
    source_node_id: UUID
    source_node_name: str
    source_version_label: str | None = None
    relation_label: str


class CanvasBusinessProjectionRead(WorkflowModel):
    target_type: str
    target_id: UUID
    name: str
    business_type_label: str
    version_label: str | None = None
    version_id: UUID | None = None
    status: str | None = None
    thumbnail_url: str | None = None
    output_count: int = 0
    route: str | None = None
    episode_id: UUID | None = None
    episode_label: str | None = None
    generation: CanvasGenerationProjectionRead | None = None


class WorkflowNodeWrite(WorkflowModel):
    id: UUID
    node_type_id: str = Field(min_length=1, max_length=120)
    node_type_version: int = Field(ge=1)
    name: str = Field(min_length=1, max_length=160)
    position: Position
    width: float = Field(default=260, ge=120, le=1600)
    height: float = Field(default=120, ge=60, le=1200)
    z_index: int = Field(default=0, ge=-100, le=100)
    parent_node_id: UUID | None = None
    business_ref: BusinessReferenceInput | None = None


class WorkflowNodeRead(WorkflowNodeWrite):
    workflow_id: UUID
    business_ref: BusinessReferenceRead | None = None
    business_projection: CanvasBusinessProjectionRead | None = None
    generation_source: CanvasGenerationSourceRead | None = None
    task_projection: CanvasTaskProjectionRead | None = None
    execution_status: ExecutionStatus
    revision: int
    created_at: datetime
    updated_at: datetime


class WorkflowNodeConfigWrite(WorkflowModel):
    node_id: UUID
    parameters: dict[str, Any] = Field(default_factory=dict)
    input_config: dict[str, Any] = Field(default_factory=dict)
    output_config: dict[str, Any] = Field(default_factory=dict)
    text_content: str = Field(default="", max_length=32_768)
    schema_version: int = Field(default=1, ge=1)


class WorkflowNodeConfigRead(WorkflowNodeConfigWrite):
    workflow_id: UUID
    config_revision: int
    created_at: datetime
    updated_at: datetime


class WorkflowEdgeWrite(WorkflowModel):
    id: UUID
    source_node_id: UUID
    source_port_id: str = Field(min_length=1, max_length=120)
    target_node_id: UUID
    target_port_id: str = Field(min_length=1, max_length=120)
    edge_type: Literal["flow", "dependency", "reference"] = "dependency"


class WorkflowGenerationReferenceSync(WorkflowModel):
    source_node_id: UUID
    job_ids: list[UUID] = Field(min_length=1, max_length=100)
    base_revision: int | None = Field(default=None, ge=1)


class WorkflowGenerationReferenceRead(WorkflowModel):
    node_id: UUID
    reference_kind: Literal["task", "media"]
    job_id: UUID
    task_id: UUID
    output_id: UUID | None = None
    media_id: UUID | None = None
    name: str


class WorkflowGenerationReferenceSyncRead(WorkflowModel):
    workflow_id: UUID
    workflow_revision: int
    changed: bool
    idempotent_replay: bool = False
    items: list[WorkflowGenerationReferenceRead] = Field(default_factory=list)


class WorkflowEdgeRead(WorkflowEdgeWrite):
    workflow_id: UUID
    data_type: NodeDataType
    created_at: datetime


class WorkflowCanvasSave(WorkflowModel):
    base_revision: int = Field(ge=1)
    client_sequence: int = Field(ge=1)
    idempotency_key: str = Field(min_length=1, max_length=80)
    viewport: Viewport = Field(default_factory=Viewport)
    nodes: list[WorkflowNodeWrite] = Field(default_factory=list, max_length=5_000)
    node_configs: list[WorkflowNodeConfigWrite] = Field(default_factory=list, max_length=5_000)
    edges: list[WorkflowEdgeWrite] = Field(default_factory=list, max_length=10_000)

    @model_validator(mode="after")
    def reject_duplicate_ids(self) -> "WorkflowCanvasSave":
        node_ids = {node.id for node in self.nodes}
        if len(node_ids) != len(self.nodes):
            raise ValueError("节点 ID 必须唯一")
        edge_ids = {edge.id for edge in self.edges}
        if len(edge_ids) != len(self.edges):
            raise ValueError("连接 ID 必须唯一")
        config_node_ids = {config.node_id for config in self.node_configs}
        if len(config_node_ids) != len(self.node_configs):
            raise ValueError("每个节点只能有一份配置")
        if config_node_ids != node_ids:
            raise ValueError("节点与节点配置必须一一对应")
        return self


class WorkflowCanvasRead(WorkflowModel):
    workflow: WorkflowRead
    nodes: list[WorkflowNodeRead]
    node_configs: list[WorkflowNodeConfigRead]
    edges: list[WorkflowEdgeRead]
    node_offset: int
    node_total: int
    edge_offset: int
    edge_total: int


class WorkflowSaveRead(WorkflowModel):
    workflow_id: UUID
    revision: int
    client_sequence: int
    node_count: int
    edge_count: int
    saved_at: datetime


class WorkflowIssue(WorkflowModel):
    code: str
    severity: WorkflowIssueSeverity
    message: str
    node_id: UUID | None = None
    edge_id: UUID | None = None
    path: str | None = None


class WorkflowValidationRead(WorkflowModel):
    valid: bool
    revision: int
    issues: list[WorkflowIssue]


class WorkflowVersionCreate(WorkflowModel):
    summary: str = Field(min_length=1, max_length=240)


class WorkflowVersionRead(WorkflowModel):
    id: UUID
    workflow_id: UUID
    version_no: int
    summary: str
    base_revision: int
    restored_from_version: int | None
    operator_ref: str | None
    restore_reason: str | None
    created_at: datetime


class WorkflowVersionDetailRead(WorkflowVersionRead):
    snapshot: dict[str, Any]


class WorkflowRestoreRead(WorkflowModel):
    workflow: WorkflowRead
    restored_version: int
    new_version_no: int


class WorkflowRestoreRequest(WorkflowModel):
    base_revision: int = Field(ge=1)
    reason: str = Field(min_length=1, max_length=240)


class NodeCategoryRead(WorkflowModel):
    id: str
    name: str
    description: str


class PortDefinitionRead(WorkflowModel):
    id: str
    name: str
    direction: PortDirection
    data_type: NodeDataType
    required: bool
    multiple: bool
    default: Any = None
    description: str
    schema_: dict[str, Any] = Field(default_factory=dict, alias="schema")

    model_config = ConfigDict(populate_by_name=True)


class NodeDefinitionRead(WorkflowModel):
    id: str
    name: str
    category_id: str
    description: str
    icon: str
    version: int
    inputs: list[PortDefinitionRead]
    outputs: list[PortDefinitionRead]
    parameter_schema: dict[str, Any]
    default_parameters: dict[str, Any]
    display_config: dict[str, Any]
    business_ref_kind: BusinessRefKind | None
    reference_required: bool
    cycle_policy: CyclePolicy
    max_config_bytes: int = Field(ge=1024, le=1_048_576)


class NodeCategoryListRead(WorkflowModel):
    items: list[NodeCategoryRead]
    total: int


class NodeDefinitionListRead(WorkflowModel):
    items: list[NodeDefinitionRead]
    total: int


class ParameterValidationRequest(WorkflowModel):
    parameters: dict[str, Any] = Field(default_factory=dict)


class ParameterValidationRead(WorkflowModel):
    valid: bool
    issues: list[WorkflowIssue]
