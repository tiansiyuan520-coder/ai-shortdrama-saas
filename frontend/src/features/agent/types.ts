export type AgentRunStatus =
  | "queued"
  | "planning"
  | "running"
  | "waiting_approval"
  | "waiting_user"
  | "completed"
  | "failed"
  | "cancelled";

export type AgentStepStatus =
  "pending" | "running" | "succeeded" | "failed" | "skipped" | "cancelled";

export type AgentProfile = {
  slug: string;
  name: string;
  description: string;
  version: number;
  skill_allowlist: string[];
  tool_scope: string[];
  supported_production_types: string[];
  capability_policy: string;
  model_policy: Record<string, unknown>;
  provider_configured: boolean;
};

export type AgentContext = {
  target_type: string;
  target_id: string;
  target_version_id: string | null;
  role: "PRIMARY" | "REFERENCE";
  ordinal: number;
  label: string;
  route: string;
};

export type AgentSession = {
  id: string;
  project_id: string;
  user_ref: string;
  profile_slug: string;
  title: string;
  status: string;
  model_policy: Record<string, unknown>;
  tool_scope_snapshot: string[];
  skill_allowlist: string[];
  budget_limit_tokens: number;
  production_type: string;
  generation_route: string;
  capability_status: string;
  context: AgentContext[];
  created_at: string;
  updated_at: string;
};

export type AgentSessionList = {
  items: AgentSession[];
  total: number;
};

export type AgentMessage = {
  id: string;
  session_id: string;
  run_id: string | null;
  role: "user" | "assistant" | "system";
  content: string;
  created_at: string;
};

export type AgentRun = {
  id: string;
  project_id: string;
  session_id: string;
  parent_run_id: string | null;
  profile_slug: string;
  goal: string;
  status: AgentRunStatus;
  plan: Record<string, unknown>;
  result_summary: string;
  model_policy: Record<string, unknown>;
  tool_scope_snapshot: string[];
  input_tokens: number;
  output_tokens: number;
  attempt_count: number;
  created_at: string;
  updated_at: string;
  started_at: string | null;
  finished_at: string | null;
  cancel_requested_at: string | null;
  context_snapshot?: AgentRunContextSnapshot | null;
};

export type AgentStep = {
  id: string;
  run_id: string;
  step_no: number;
  step_type: "model_call" | "tool_call" | "approval" | "state" | "handoff";
  status: AgentStepStatus;
  input_summary: Record<string, unknown>;
  output_summary: Record<string, unknown>;
  model_name: string | null;
  input_tokens: number;
  output_tokens: number;
  duration_ms: number;
  error_code: string | null;
  error_summary: string | null;
  retry_count: number;
  created_at: string;
  started_at: string | null;
  finished_at: string | null;
};

export type AgentRunEvent = {
  id: string;
  run_id: string;
  seq: number;
  event_type: string;
  payload: Record<string, unknown>;
  actor_ref: string;
  created_at: string;
};

export type AgentBusinessLink = {
  id: string;
  run_id: string;
  invocation_id: string;
  target_type: string;
  target_id: string;
  target_version_id: string | null;
  action: "CREATED" | "UPDATED" | "REFERENCED";
  label: string;
  route: string;
  created_at: string;
};

export type AgentApproval = {
  id: string;
  project_id: string;
  run_id: string;
  invocation_id: string;
  tool_id: string;
  tool_version: number;
  requested_by: string;
  approver_ref: string | null;
  status: "pending" | "approved" | "rejected" | "expired" | "cancelled";
  risk_level: string;
  parameter_summary: Record<string, unknown>;
  impact_summary: string;
  expires_at: string;
  reason: string | null;
  created_at: string;
  decided_at: string | null;
};

export type ToolManifest = {
  tool_id: string;
  version: number;
  name: string;
  description: string;
  category: "read" | "write" | "costly" | "destructive" | "external" | "compute";
  input_schema: Record<string, unknown>;
  output_schema: Record<string, unknown>;
  required_scopes: string[];
  risk_level: string;
  approval_policy: string;
  timeout_seconds: number;
  retry_policy: Record<string, unknown>;
  idempotency: string;
  execution_mode: string;
  audit_level: string;
  enabled: boolean;
};

export type AgentContextSelection = {
  target_type:
    | "SCRIPT"
    | "EPISODE"
    | "SCENE"
    | "SHOT"
    | "STORYBOARD"
    | "ASSET"
    | "PROMPT"
    | "ARTIFACT"
    | "PRODUCTION_TASK"
    | "MEDIA"
    | "CANVAS"
    | "CANVAS_NODE";
  target_id: string;
  target_version_id?: string | null;
  role?: "PRIMARY" | "REFERENCE";
};

export type AgentRunCanvasContextInput = {
  workspace_type?: "CANVAS" | "STANDARD_WORKBENCH" | "DIRECTOR" | "AGENT_STUDIO";
  episode_id?: string | null;
  workflow_id?: string | null;
  canvas_revision?: number | null;
  selected_node_ids?: string[];
  explicit_contexts?: AgentContextSelection[];
};

export type AgentRunContextSnapshot = {
  id: string;
  run_id: string;
  session_id: string;
  project_id: string;
  workspace_type: string;
  episode_id: string | null;
  workflow_id: string | null;
  canvas_revision: number | null;
  selected_node_ids: string[];
  selected_node_refs: Array<Record<string, unknown>>;
  explicit_contexts: Array<Record<string, unknown>>;
  context_manifest: Record<string, unknown>;
  created_at: string;
};

export type AgentSkill = {
  skill_id: string;
  version: string;
  name: string;
  summary: string;
  source: string;
  license: string;
  content_digest: string;
  required_tool_ids: string[];
  references: string[];
};

export type AgentMcpConnection = {
  id: string;
  project_id: string;
  name: string;
  transport: string;
  server_ref: string;
  allowed_tools: string[];
  status: string;
  created_at: string;
  updated_at: string;
};

export type AgentMcpTest = {
  connected: boolean;
  tools: string[];
  call_result: unknown;
  error_code: string | null;
  error_summary: string | null;
  duration_ms: number;
};
