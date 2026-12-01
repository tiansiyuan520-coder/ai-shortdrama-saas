import type {
  ImageModelCapabilities,
  MediaGenerationOutput,
  MediaGenerationStatus,
  MediaProviderUsage,
} from "../media-generation/types";

export type ContextImageTargetType = "ASSET" | "SCENE" | "STORYBOARD" | "SHOT";

export type ContextImagePurpose =
  | "CHARACTER_CONCEPT"
  | "CHARACTER_TURNAROUND"
  | "CHARACTER_EXPRESSION"
  | "CHARACTER_COSTUME"
  | "SCENE_CONCEPT"
  | "SCENE_ATMOSPHERE"
  | "SCENE_COMPOSITION"
  | "PROP_CONCEPT"
  | "PROP_MATERIAL"
  | "STORYBOARD_STILL"
  | "SHOT_FIRST_FRAME"
  | "SHOT_LAST_FRAME";

export type CandidateAdoptionRole =
  | "CHARACTER_CONCEPT"
  | "CHARACTER_TURNAROUND"
  | "CHARACTER_EXPRESSION"
  | "CHARACTER_COSTUME"
  | "SCENE_REFERENCE"
  | "PROP_REFERENCE"
  | "STORYBOARD_STILL"
  | "SHOT_FIRST_FRAME"
  | "SHOT_LAST_FRAME";

export type ContextImageReferenceUsage =
  "CHARACTER" | "STYLE" | "SCENE" | "COMPOSITION" | "ACTION" | "CAMERA";

export type ContextImageQuality = "PREVIEW" | "STANDARD" | "HIGH";

export type ContextImageReferenceInput = {
  media_id: string;
  usage: ContextImageReferenceUsage;
};

export type ContextImageReferenceRead = {
  slot_key: string;
  media_id: string;
  usage: ContextImageReferenceUsage;
  display_name: string | null;
  ordinal: number;
  source_content_digest: string;
};

export type ContextImageModel = {
  id: string;
  provider_key: string;
  model_key: string;
  display_name: string;
  verification_status: string;
  capability_snapshot: ImageModelCapabilities;
  pricing_status: string;
  enabled: boolean;
  project_enabled: boolean;
  provider_configured: boolean;
  default: boolean;
  available: boolean;
  unavailable_reason: string | null;
};

export type ContextImageCapability = {
  models: ContextImageModel[];
  total_models: number;
  default_model_id: string | null;
  cost_status: "LEDGER_UNAVAILABLE";
  cost_note: string;
  estimated_time_note: string;
  supported_purposes: ContextImagePurpose[];
  supported_reference_usages: ContextImageReferenceUsage[];
};

export type MediaCandidateAdoption = {
  id: string;
  project_id: string;
  job_id: string;
  output_id: string;
  media_id: string;
  artifact_id: string;
  artifact_version_id: string;
  target_type: ContextImageTargetType;
  target_id: string;
  target_version_id: string;
  adoption_role: CandidateAdoptionRole;
  status: "ADOPTED" | "REJECTED";
  asset_media_binding_id: string | null;
  idempotency_key: string;
  note: string;
  acted_by: string;
  acted_at: string;
  content_url: string;
  created_at: string;
  updated_at: string;
  target_video_binding_id?: string | null;
};

export type MediaCandidateAdoptionList = {
  items: MediaCandidateAdoption[];
  total: number;
};

export type ContextImageJob = {
  id: string;
  project_id: string;
  production_task_id: string;
  prompt_id: string;
  prompt_version_id: string;
  target_type: ContextImageTargetType;
  target_id: string;
  target_version_id: string;
  purpose: string;
  quality: string;
  goal: string;
  provider_key: string;
  provider_model_id: string | null;
  model_key: string;
  display_name: string;
  capability_snapshot: Record<string, unknown>;
  requested_size: string;
  width: number;
  height: number;
  seed: number | null;
  image_count: number;
  idempotency_key: string;
  request_digest: string;
  status: MediaGenerationStatus;
  provider_request_id: string | null;
  cost_status: string;
  estimated_time_note: string;
  error_class: string | null;
  error_code: string | null;
  error_summary: string | null;
  requested_by: string;
  submitted_at: string | null;
  completed_at: string | null;
  references: ContextImageReferenceRead[];
  outputs: MediaGenerationOutput[];
  usage: MediaProviderUsage[];
  adoptions: MediaCandidateAdoption[];
  created_at: string;
  updated_at: string;
};

export type ContextImageJobList = {
  items: ContextImageJob[];
  total: number;
};

export const CONTEXT_IMAGE_PURPOSE_LABELS: Record<ContextImagePurpose, string> = {
  CHARACTER_CONCEPT: "角色定妆图",
  CHARACTER_TURNAROUND: "角色三视图",
  CHARACTER_EXPRESSION: "表情参考",
  CHARACTER_COSTUME: "服装/造型参考",
  SCENE_CONCEPT: "场景概念图",
  SCENE_ATMOSPHERE: "场景气氛图",
  SCENE_COMPOSITION: "场景构图参考",
  PROP_CONCEPT: "道具图",
  PROP_MATERIAL: "材质与外观参考",
  STORYBOARD_STILL: "分镜静帧",
  SHOT_FIRST_FRAME: "镜头首帧",
  SHOT_LAST_FRAME: "镜头尾帧",
};

export const CANDIDATE_ADOPTION_ROLE_LABELS: Record<CandidateAdoptionRole, string> = {
  CHARACTER_CONCEPT: "角色定妆图",
  CHARACTER_TURNAROUND: "角色三视图",
  CHARACTER_EXPRESSION: "角色表情参考",
  CHARACTER_COSTUME: "角色服装/造型参考",
  SCENE_REFERENCE: "场景正式参考",
  PROP_REFERENCE: "道具正式参考",
  STORYBOARD_STILL: "分镜静帧",
  SHOT_FIRST_FRAME: "镜头首帧候选",
  SHOT_LAST_FRAME: "镜头尾帧候选",
};

export const CONTEXT_IMAGE_REFERENCE_USAGE_LABELS: Record<ContextImageReferenceUsage, string> = {
  CHARACTER: "人物",
  STYLE: "画风",
  SCENE: "场景",
  COMPOSITION: "构图",
  ACTION: "动作",
  CAMERA: "镜头",
};

export const CONTEXT_IMAGE_QUALITY_LABELS: Record<ContextImageQuality, string> = {
  PREVIEW: "快速预览",
  STANDARD: "标准质量",
  HIGH: "高质量",
};

export const CONTEXT_IMAGE_TARGET_LABELS: Record<ContextImageTargetType, string> = {
  ASSET: "资产对象",
  SCENE: "场景",
  STORYBOARD: "分镜",
  SHOT: "镜头",
};
