import type {
  MediaGenerationOutput,
  MediaGenerationStatus,
  MediaProviderUsage,
  VideoGenerationMode,
  VideoModel,
} from "../media-generation/types";
import type { MediaCandidateAdoption } from "../context-image-generation/types";

export type ContextVideoTargetType = "SHOT" | "STORYBOARD";

export type ContextVideoPurpose = "SHOT_VIDEO_CLIP" | "STORYBOARD_VIDEO_PREVIEW";

export type VideoCandidateAdoptionRole = "SHOT_VIDEO_CLIP" | "STORYBOARD_VIDEO_PREVIEW";

export type ContextVideoCapability = {
  models: VideoModel[];
  total_models: number;
  default_model_id: string | null;
  simulation_enabled: boolean;
  production_blocked: boolean;
  external_video_provider_calls_allowed: boolean;
  cost_status: "LEDGER_UNAVAILABLE" | "SIMULATED_NO_CHARGE";
  cost_note: string;
  estimated_time_note: string;
  supported_target_types: ContextVideoTargetType[];
  supported_purposes: ContextVideoPurpose[];
  supported_generation_modes: VideoGenerationMode[];
  supported_parameters: string[];
};

export type ContextVideoJob = {
  id: string;
  project_id: string;
  production_task_id: string;
  prompt_id: string;
  prompt_version_id: string;
  target_type: ContextVideoTargetType;
  target_id: string;
  target_version_id: string;
  media_type: "VIDEO";
  purpose: string;
  generation_mode: VideoGenerationMode;
  goal: string;
  provider_key: string;
  provider_model_id: string | null;
  model_key: string;
  display_name: string;
  simulation_only: boolean;
  capability_snapshot: Record<string, unknown>;
  requested_size: string;
  width: number;
  height: number;
  duration_seconds: number;
  fps: number;
  audio_enabled: boolean;
  video_count: number;
  seed: number | null;
  output_format: string;
  first_frame_media_id: string | null;
  last_frame_media_id: string | null;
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
  outputs: MediaGenerationOutput[];
  usage: MediaProviderUsage[];
  adoptions: MediaCandidateAdoption[];
  created_at: string;
  updated_at: string;
};

export type ContextVideoJobList = {
  items: ContextVideoJob[];
  total: number;
};

export type TargetVideoBinding = {
  id: string;
  project_id: string;
  target_type: ContextVideoTargetType;
  target_id: string;
  target_version_id: string;
  binding_role: VideoCandidateAdoptionRole;
  media_asset_id: string;
  job_id: string;
  output_id: string;
  adoption_id: string;
  is_active: boolean;
  bound_by: string;
  bound_at: string;
  superseded_at: string | null;
  note: string | null;
  created_at: string;
  updated_at: string;
};

export type TargetVideoBindingList = {
  items: TargetVideoBinding[];
  total: number;
};

export const CONTEXT_VIDEO_PURPOSE_LABELS: Record<ContextVideoPurpose, string> = {
  SHOT_VIDEO_CLIP: "镜头视频片段",
  STORYBOARD_VIDEO_PREVIEW: "分镜动态预览",
};

export const VIDEO_GENERATION_MODE_LABELS: Record<VideoGenerationMode, string> = {
  TEXT_TO_VIDEO: "文生视频",
  IMAGE_TO_VIDEO: "图生视频（首帧）",
  FIRST_LAST_FRAME: "首尾帧视频",
};

export const VIDEO_ADOPTION_ROLE_LABELS: Record<VideoCandidateAdoptionRole, string> = {
  SHOT_VIDEO_CLIP: "正式镜头视频片段",
  STORYBOARD_VIDEO_PREVIEW: "正式分镜动态预览",
};
