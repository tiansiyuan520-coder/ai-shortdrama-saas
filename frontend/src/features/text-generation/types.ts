export type TextGenerationTaskType =
  | "STORY_DIRECTION_CARD"
  | "CHARACTER_CARD"
  | "EPISODE_OUTLINE"
  | "SCRIPT_DRAFT"
  | "STORYBOARD_BREAKDOWN"
  | "CONTINUITY_CHECK"
  | "LOCAL_REWRITE";

export type TextGenerationTargetType =
  "PROJECT" | "SCRIPT" | "EPISODE" | "ASSET" | "STORYBOARD" | "SHOT";

export type TextGenerationQuality = "FAST" | "DEEP";

export type TextGenerationTaskProfile = {
  key: string;
  label: string;
  quality: TextGenerationQuality;
  description: string;
};

export type TextGenerationCostStatus = {
  status: string;
  currency: string | null;
  amount_minor: number | null;
  note: string;
};

export type TextGenerationCapability = {
  available: boolean;
  unavailable_reason: string | null;
  auto_model: boolean;
  task_profiles: TextGenerationTaskProfile[];
  supported_task_types: string[];
  cost: TextGenerationCostStatus;
};

export type TextGenerationRevision = {
  id: string;
  revision_no: number;
  origin: "MODEL" | "USER_EDIT";
  task_profile: string;
  input_summary: string;
  context_refs: Record<string, unknown>;
  source_version_id: string | null;
  structured_payload: Record<string, unknown>;
  diff_vs_previous: string;
  model_name: string;
  provider: string;
  input_tokens: number;
  output_tokens: number;
  duration_ms: number;
  request_id: string | null;
  status: string;
  error_code: string | null;
  error_summary: string | null;
  created_at: string;
};

export type TextGenerationImpact = {
  target_type: string;
  episodes: number;
  scenes: number;
  shots: number;
  storyboards: number;
  prompts: number;
  artifacts: number;
  note: string;
};

export type TextGenerationDraft = {
  id: string;
  project_id: string;
  task_type: TextGenerationTaskType;
  target_type: TextGenerationTargetType;
  target_id: string;
  status: "DRAFT" | "ACCEPTED" | "REJECTED";
  current_revision_no: number;
  accepted_version_id: string | null;
  accepted_version_type: string | null;
  accept_mode: string;
  request_digest: string;
  created_by: string;
  created_at: string;
  updated_at: string;
  accepted_at: string | null;
  impact: TextGenerationImpact;
  revision: TextGenerationRevision;
  revisions: TextGenerationRevision[];
};

export type TextGenerationDraftList = {
  items: TextGenerationDraft[];
  total: number;
};

export type TextGenerationAcceptResult = {
  draft_id: string;
  status: string;
  accepted_version_id: string | null;
  accepted_version_type: string | null;
  impact: TextGenerationImpact;
  already_applied: boolean;
};

export type TextGenerationGenerateInput = {
  taskType: TextGenerationTaskType;
  targetType: TextGenerationTargetType;
  targetId: string;
  goal: string;
  quality: TextGenerationQuality;
  sourceVersionId?: string | null;
};

export const TEXT_GENERATION_TASK_LABELS: Record<TextGenerationTaskType, string> = {
  STORY_DIRECTION_CARD: "故事方向卡",
  CHARACTER_CARD: "人物角色卡",
  EPISODE_OUTLINE: "分集大纲",
  SCRIPT_DRAFT: "剧本草稿",
  STORYBOARD_BREAKDOWN: "分镜拆解",
  CONTINUITY_CHECK: "连贯性检查",
  LOCAL_REWRITE: "局部改写建议",
};

export const TEXT_GENERATION_DRAFT_STATUS_LABELS: Record<string, string> = {
  DRAFT: "待确认草稿",
  ACCEPTED: "已接受为正式版本",
  REJECTED: "已放弃",
};

export const TEXT_GENERATION_ACCEPT_MODE_LABELS: Record<string, string> = {
  STORY_BIBLE_VERSION: "故事圣经新版本",
  CHARACTER_BIBLE_VERSION: "角色圣经新版本",
  EPISODE_OUTLINE_VERSION: "分集大纲新版本",
  SCRIPT_REVISION: "剧本新修订",
  PREVIEW_ONLY: "仅预览，不写入正式业务版本",
};
