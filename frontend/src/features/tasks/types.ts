export type ProductionTaskStatus =
  | "CREATED"
  | "QUEUED"
  | "RUNNING"
  | "WAITING_INPUT"
  | "WAITING_APPROVAL"
  | "SUCCEEDED"
  | "FAILED"
  | "CANCELLED"
  | "BLOCKED";

export type ProductionTask = {
  id: string;
  project_id: string;
  task_type: string;
  title: string;
  description: string;
  target_type: string;
  target_id: string;
  target_version_id: string | null;
  status: ProductionTaskStatus;
  priority: number;
  idempotency_key: string;
  request_digest: string;
  input_digest: string | null;
  current_attempt_id: string | null;
  budget_limit_tokens: number;
  input_tokens: number;
  output_tokens: number;
  output_digest: string | null;
  max_attempts: number;
  timeout_seconds: number;
  error_code: string | null;
  error_summary: string | null;
  blocked_reason: string | null;
  cancel_requested_at: string | null;
  data_origin: "USER" | "AGENT" | "IMPORT";
  created_by: string;
  available_at: string;
  deadline_at: string | null;
  started_at: string | null;
  finished_at: string | null;
  revision: number;
  created_at: string;
  updated_at: string;
};

export type ProductionTaskList = {
  items: ProductionTask[];
  total: number;
};

export type ProductionTaskEvent = {
  id: string;
  task_id: string;
  seq: number;
  event_type: string;
  payload: Record<string, unknown>;
  actor_ref: string;
  created_at: string;
};

export type ProductionTaskAttempt = {
  id: string;
  task_id: string;
  attempt_no: number;
  status: "CREATED" | "RUNNING" | "SUCCEEDED" | "FAILED" | "CANCELLED";
  executor_key: string;
  executor_version: number;
  lease_expires_at: string | null;
  heartbeat_at: string | null;
  checkpoint_schema_version: number;
  input_digest: string | null;
  output_digest: string | null;
  input_tokens: number;
  output_tokens: number;
  error_code: string | null;
  error_summary: string | null;
  cancel_requested_at: string | null;
  started_at: string | null;
  finished_at: string | null;
  created_at: string;
  updated_at: string;
};

export type ProductionTaskCheckpoint = {
  id: string;
  task_id: string;
  attempt_id: string;
  seq: number;
  phase: string;
  state: Record<string, unknown>;
  checkpoint_schema_version: number;
  state_digest: string;
  created_at: string;
};

export type ProductionTaskDependency = {
  id: string;
  project_id: string;
  task_id: string;
  depends_on_task_id: string;
  dependency_type: "FINISH_TO_START" | "INPUT_VERSION" | "APPROVAL";
  required: boolean;
  created_at: string;
};

export type ProductionTaskBlocker = {
  id: string;
  project_id: string;
  task_id: string;
  dependency_id: string;
  blocker_type: "FINISH_TO_START" | "INPUT_VERSION" | "APPROVAL";
  blocked_by_task_id: string | null;
  source_type: string | null;
  source_id: string | null;
  source_version_id: string | null;
  reason: string;
  status: "ACTIVE" | "RELEASED";
  computed_at: string;
  released_at: string | null;
};

export type CanvasTaskProjection = {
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

export type ProductionTaskCreateInput = {
  task_type: string;
  title: string;
  description?: string;
  target_type: string;
  target_id: string;
  target_version_id?: string | null;
  priority?: number;
  budget_limit_tokens?: number;
  max_attempts?: number;
  timeout_seconds?: number;
  available_at?: string | null;
  deadline_at?: string | null;
};

export const PRODUCTION_TASK_STATUS_LABELS: Record<ProductionTaskStatus, string> = {
  CREATED: "已创建",
  QUEUED: "排队中",
  RUNNING: "运行中",
  WAITING_INPUT: "等待输入",
  WAITING_APPROVAL: "等待审批",
  SUCCEEDED: "已成功",
  FAILED: "已失败",
  CANCELLED: "已取消",
  BLOCKED: "已阻塞",
};

export const PRODUCTION_TASK_TYPE_LABELS: Record<string, string> = {
  PROMPT_VALIDATE: "Prompt 校验",
  STALE_PROPAGATE: "Stale 传播",
  ARTIFACT_RECURRENCY_CHECK: "Artifact 重算",
  GOVERNANCE_VALIDATE: "治理一致性校验",
  MEDIA_IMAGE_GENERATE: "AI 图片生成",
  MEDIA_VIDEO_GENERATE: "本地模拟视频生成",
  GENERIC: "通用任务",
};

export const PRODUCTION_DEPENDENCY_LABELS: Record<string, string> = {
  FINISH_TO_START: "完成后启动",
  INPUT_VERSION: "输入版本一致",
  APPROVAL: "有效审核",
};
