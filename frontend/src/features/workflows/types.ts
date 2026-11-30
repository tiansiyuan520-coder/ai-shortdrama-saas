import type { ProductionTaskStatus } from "../tasks/types";

export type WorkflowIssueSeverity = "error" | "warning";
export type CyclePolicy = "forbid" | "allow_future";
export type BusinessRefKind =
  "project" | "script" | "episode" | "character" | "scene" | "prop" | "media" | "task";
export type NodeDataType =
  | "string"
  | "number"
  | "boolean"
  | "object"
  | "array"
  | "image"
  | "video"
  | "audio"
  | "file"
  | "media"
  | "project"
  | "script"
  | "episode"
  | "character"
  | "scene"
  | "prop"
  | "task";

export type Viewport = { x: number; y: number; zoom: number };
export type Position = { x: number; y: number };

export type Workflow = {
  id: string;
  project_id: string;
  name: string;
  description: string;
  schema_version: number;
  viewport: Viewport;
  revision: number;
  last_save_client_sequence: number;
  node_count: number;
  edge_count: number;
  created_at: string;
  updated_at: string;
};

export type PortDefinition = {
  id: string;
  name: string;
  direction: "input" | "output";
  data_type: NodeDataType;
  required: boolean;
  multiple: boolean;
  default: unknown;
  description: string;
  schema: Record<string, unknown>;
};

export type NodeDefinition = {
  id: string;
  name: string;
  category_id: string;
  description: string;
  icon: string;
  version: number;
  inputs: PortDefinition[];
  outputs: PortDefinition[];
  parameter_schema: JsonSchema;
  default_parameters: Record<string, unknown>;
  display_config: Record<string, unknown>;
  business_ref_kind: BusinessRefKind | null;
  reference_required: boolean;
  cycle_policy: CyclePolicy;
  max_config_bytes: number;
};

export type NodeCategory = {
  id: string;
  name: string;
  description: string;
};

export type JsonSchema = {
  type?: string;
  properties?: Record<string, JsonSchema>;
  required?: string[];
  additionalProperties?: boolean;
  enum?: unknown[];
  const?: unknown;
  minimum?: number;
  maximum?: number;
  minLength?: number;
  maxLength?: number;
  minItems?: number;
  maxItems?: number;
  items?: JsonSchema;
  default?: unknown;
};

export type BusinessReference = {
  kind: BusinessRefKind;
  id: string;
  resolved: boolean;
  label: string;
};

export type WorkbookTaskProjection = {
  node_id: string;
  task_id: string;
  task_type: string;
  title: string;
  status: ProductionTaskStatus;
  latest_event_seq: number | null;
  latest_event_type: string | null;
  updated_at: string;
  route: string;
};

export type WorkflowNode = {
  id: string;
  workflow_id: string;
  node_type_id: string;
  node_type_version: number;
  name: string;
  position: Position;
  width: number;
  height: number;
  z_index: number;
  parent_node_id: string | null;
  business_ref: BusinessReference | null;
  task_projection?: WorkbookTaskProjection | null;
  execution_status: "idle" | "not_executable";
  revision: number;
  created_at: string;
  updated_at: string;
};

export type WorkflowNodeInput = Omit<
  WorkflowNode,
  | "workflow_id"
  | "business_ref"
  | "task_projection"
  | "execution_status"
  | "revision"
  | "created_at"
  | "updated_at"
> & {
  business_ref: { kind: BusinessRefKind; id: string } | null;
};

export type WorkflowNodeConfig = {
  node_id: string;
  workflow_id: string;
  parameters: Record<string, unknown>;
  input_config: Record<string, unknown>;
  output_config: Record<string, unknown>;
  text_content: string;
  schema_version: number;
  config_revision: number;
  created_at: string;
  updated_at: string;
};

export type WorkflowNodeConfigInput = Omit<
  WorkflowNodeConfig,
  "workflow_id" | "config_revision" | "created_at" | "updated_at"
>;

export type WorkflowEdge = {
  id: string;
  workflow_id: string;
  source_node_id: string;
  source_port_id: string;
  target_node_id: string;
  target_port_id: string;
  edge_type: "flow" | "dependency" | "reference";
  data_type: NodeDataType;
  created_at: string;
};

export type WorkflowEdgeInput = Pick<
  WorkflowEdge,
  "id" | "source_node_id" | "source_port_id" | "target_node_id" | "target_port_id" | "edge_type"
>;

export type WorkflowCanvasPage = {
  workflow: Workflow;
  nodes: WorkflowNode[];
  node_configs: WorkflowNodeConfig[];
  edges: WorkflowEdge[];
  node_offset: number;
  node_total: number;
  edge_offset: number;
  edge_total: number;
};

export type WorkflowCanvasData = {
  workflow: Workflow;
  nodes: WorkflowNode[];
  node_configs: WorkflowNodeConfig[];
  edges: WorkflowEdge[];
};

export type WorkflowCanvasSave = {
  base_revision: number;
  client_sequence: number;
  idempotency_key: string;
  viewport: Viewport;
  nodes: WorkflowNodeInput[];
  node_configs: WorkflowNodeConfigInput[];
  edges: WorkflowEdgeInput[];
};

export type WorkflowSaveResult = {
  workflow_id: string;
  revision: number;
  client_sequence: number;
  node_count: number;
  edge_count: number;
  saved_at: string;
};

export type WorkflowIssue = {
  code: string;
  severity: WorkflowIssueSeverity;
  message: string;
  node_id: string | null;
  edge_id: string | null;
  path: string | null;
};

export type WorkflowValidation = {
  valid: boolean;
  revision: number;
  issues: WorkflowIssue[];
};

export type WorkflowVersion = {
  id: string;
  workflow_id: string;
  version_no: number;
  summary: string;
  base_revision: number;
  restored_from_version: number | null;
  operator_ref: string | null;
  restore_reason: string | null;
  created_at: string;
};

export type WorkflowVersionDetail = WorkflowVersion & {
  snapshot: Record<string, unknown>;
};

export type WorkflowRestoreResult = {
  workflow: Workflow;
  restored_version: number;
  new_version_no: number;
};

export type BusinessOption = {
  kind: BusinessRefKind;
  id: string;
  label: string;
  meta: string;
};

export type GraphState = {
  nodes: WorkflowNode[];
  configs: WorkflowNodeConfig[];
  edges: WorkflowEdge[];
};

export const BUSINESS_REF_LABELS: Record<BusinessRefKind, string> = {
  project: "项目",
  script: "剧本",
  episode: "分集",
  character: "角色",
  scene: "场景",
  prop: "道具",
  media: "素材",
  task: "任务",
};
