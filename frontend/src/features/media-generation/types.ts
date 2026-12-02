export type ImageProviderCapabilities = {
  provider_key: string;
  configured: boolean;
  model_key: string;
  endpoint_url: string;
  credential_status: "CONFIGURED" | "BLOCKED_PROVIDER_CREDENTIALS";
  capabilities: Record<string, unknown>;
  limits: {
    min_pixels: number;
    max_pixels: number;
    min_aspect: number;
    max_aspect: number;
    configured_max_width: number;
    configured_max_height: number;
    max_output_bytes: number;
    max_active_jobs_per_project: number;
    daily_job_limit_per_project: number;
  };
};

export type ImageModelSizeOption = {
  label: string;
  width: number;
  height: number;
};

export type ImageModelCapabilities = {
  media_type?: string;
  input_modalities?: string[];
  reference_images?: boolean;
  reference_images_max?: number;
  supports_edit?: boolean;
  supports_text_rendering?: boolean;
  supports_transparent_background?: boolean;
  seed_supported?: boolean;
  image_count?: number;
  output_formats?: string[];
  watermark?: { default?: boolean; configurable?: boolean };
  pricing_note?: string;
  size_options?: ImageModelSizeOption[];
};

export type ImageModel = {
  id: string;
  provider_key: string;
  model_key: string;
  provider_model_key: string;
  endpoint_url: string;
  display_name: string;
  verification_status: string;
  capability_snapshot: ImageModelCapabilities;
  pricing_status: string;
  default: boolean;
  provider_configured: boolean;
};

export type ImageModelList = {
  items: ImageModel[];
  total: number;
  default_model_id: string | null;
};

export type VideoGenerationMode = "TEXT_TO_VIDEO" | "IMAGE_TO_VIDEO" | "FIRST_LAST_FRAME";

export type VideoModelCapabilities = {
  media_type: "VIDEO";
  generation_modes: VideoGenerationMode[];
  input_modalities: string[];
  size_options: ImageModelSizeOption[];
  duration_options_seconds: number[];
  fps_options: number[];
  audio_options: boolean[];
  video_count_options: number[];
  seed_supported: boolean;
  output_formats: string[];
  reference_images: boolean;
  supports_first_last_frames: boolean;
  pricing_note: string;
  real_provider: boolean;
  simulation_only: boolean;
  external_network_required: boolean;
  capability_verified: boolean;
  fixture?: {
    name: string;
    source_url: string;
    license: string;
    sha256: string;
    usage: string;
  };
};

export type VideoModel = {
  id: string;
  provider_key: string;
  model_key: string;
  provider_model_key: string;
  endpoint_url: string;
  display_name: string;
  verification_status: string;
  capability_snapshot: VideoModelCapabilities;
  pricing_status: string;
  enabled: boolean;
  project_enabled: boolean;
  provider_configured: boolean;
  default: boolean;
  available: boolean;
  simulation_only: boolean;
  unavailable_reason: string | null;
};

export type VideoModelList = {
  items: VideoModel[];
  total: number;
  default_model_id: string | null;
};

export type VideoCapabilities = {
  simulation_enabled: boolean;
  environment: string;
  production_blocked: boolean;
  simulated_provider_key: string;
  simulated_model_key: string;
  simulated_endpoint_url: string;
  simulation_verification_status: string;
  simulation_pricing_status: string;
  external_video_provider_calls_allowed: boolean;
  supported_parameters: string[];
  real_video_providers: {
    provider_key: string;
    enabled: boolean;
    verification_status: string;
    external_network_required: boolean;
    unavailable_reason: string | null;
  }[];
};

export type MediaGenerationStatus =
  | "QUEUED"
  | "SUBMITTING"
  | "SUBMITTED"
  | "DOWNLOADING"
  | "COMMITTING"
  | "SIMULATING"
  | "SUCCEEDED"
  | "SIMULATED_SUCCEEDED"
  | "FAILED"
  | "DOWNLOAD_FAILED"
  | "TIMED_OUT"
  | "CANCELLED";

export type ImageGenerationJob = {
  id: string;
  project_id: string;
  production_task_id: string;
  prompt_id: string;
  prompt_version_id: string;
  target_type: string;
  target_id: string;
  target_version_id: string;
  provider_key: string;
  provider_model_id: string | null;
  model_key: string;
  endpoint_url: string;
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
  error_class: string | null;
  error_code: string | null;
  error_summary: string | null;
  requested_by: string;
  submitted_at: string | null;
  completed_at: string | null;
  revision: number;
  created_at: string;
  updated_at: string;
};

export type VideoGenerationJob = {
  id: string;
  project_id: string;
  production_task_id: string;
  prompt_id: string;
  prompt_version_id: string;
  target_type: string;
  target_id: string;
  target_version_id: string;
  media_type: "VIDEO";
  generation_mode: VideoGenerationMode;
  provider_key: string;
  provider_model_id: string | null;
  model_key: string;
  endpoint_url: string;
  capability_snapshot: Record<string, unknown>;
  requested_size: string;
  width: number;
  height: number;
  seed: number | null;
  image_count: number;
  video_count: number;
  duration_seconds: number;
  fps: number;
  audio_enabled: boolean;
  first_frame_media_id: string | null;
  last_frame_media_id: string | null;
  output_format: string;
  idempotency_key: string;
  request_digest: string;
  status: MediaGenerationStatus;
  provider_request_id: string | null;
  error_class: string | null;
  error_code: string | null;
  error_summary: string | null;
  requested_by: string;
  submitted_at: string | null;
  completed_at: string | null;
  revision: number;
  created_at: string;
  updated_at: string;
};

export type MediaGenerationAttempt = {
  id: string;
  project_id: string;
  job_id: string;
  production_task_attempt_id: string;
  attempt_no: number;
  status: string;
  provider_request_id: string | null;
  http_status: number | null;
  error_class: string | null;
  error_code: string | null;
  error_summary: string | null;
  submission_possible: boolean;
  request_digest: string;
  response_digest: string | null;
  duration_ms: number | null;
  started_at: string;
  submitted_at: string | null;
  downloaded_at: string | null;
  finished_at: string | null;
  created_at: string;
  updated_at: string;
};

export type MediaGenerationEvent = {
  id: string;
  job_id: string;
  attempt_id: string | null;
  seq: number;
  event_type: string;
  payload: Record<string, unknown>;
  actor_ref: string;
  created_at: string;
};

export type MediaGenerationOutput = {
  id: string;
  job_id: string;
  attempt_id: string;
  media_id: string;
  artifact_id: string;
  artifact_version_id: string;
  output_index: number;
  media_type: "IMAGE" | "VIDEO";
  mime_type: string;
  output_format: string;
  size_bytes: number;
  sha256: string;
  width: number;
  height: number;
  duration_ms: number | null;
  fps: number | null;
  audio_enabled: boolean | null;
  background: string | null;
  provider_url: string;
  download_final_url: string;
  content_url: string;
  created_at: string;
};

export type MediaProviderUsage = {
  id: string;
  job_id: string;
  attempt_id: string;
  output_id: string | null;
  provider_key: string;
  model_key: string;
  media_type: "IMAGE" | "VIDEO";
  generated_images: number;
  generated_videos: number;
  input_images: number;
  input_tokens: number;
  output_tokens: number;
  total_tokens: number;
  width: number;
  height: number;
  duration_ms: number | null;
  fps: number | null;
  audio_enabled: boolean | null;
  execution_ms: number;
  cost_status: string;
  currency: string | null;
  provider_cost_minor: number | null;
  created_at: string;
};

export const MEDIA_GENERATION_STATUS_LABELS: Record<MediaGenerationStatus, string> = {
  QUEUED: "已排队",
  SUBMITTING: "提交 Provider",
  SUBMITTED: "Provider 已接收",
  DOWNLOADING: "下载真实结果",
  COMMITTING: "校验并提交",
  SIMULATING: "本地模拟执行",
  SUCCEEDED: "已成功",
  SIMULATED_SUCCEEDED: "模拟成功（非真实生成）",
  FAILED: "已失败",
  DOWNLOAD_FAILED: "下载失败",
  TIMED_OUT: "已超时",
  CANCELLED: "已取消",
};

export const MEDIA_EVENT_LABELS: Record<string, string> = {
  queued: "任务已排队",
  submitting: "开始提交 Provider",
  submitted: "Provider 已返回 request id",
  downloading: "开始安全下载",
  committing: "校验图片并提交版本",
  succeeded: "素材与结果版本已提交",
  download_failed: "保留 Provider 结果，下载失败",
  failed: "真实调用失败",
  cancelled: "任务已取消",
  retry_queued: "人工确认后重新排队",
  download_retry_queued: "仅重试下载",
  simulated_queued: "模拟任务已排队",
  simulation_started: "开始本地模拟",
  simulation_fixture_validated: "本地 fixture 已验证",
  simulated_succeeded: "模拟完成（未调用真实视频 Provider）",
};
