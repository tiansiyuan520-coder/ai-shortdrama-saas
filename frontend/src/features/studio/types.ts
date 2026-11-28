export type ProjectStatus = "planning" | "in_production" | "completed" | "archived";
export type ProjectType = "drama" | "narration" | "ad";
export type ScriptStatus = "draft" | "writing" | "review" | "final" | "archived";
export type EpisodeStatus = "draft" | "ready" | "review" | "final" | "archived";
export type AssetType = "character" | "scene" | "prop";
export type AssetStatus = "draft" | "active" | "archived";
export type MediaKind = "image" | "video" | "audio" | "document" | "other";

export type Project = {
  id: string;
  name: string;
  description: string;
  cover_media_id: string | null;
  project_type: ProjectType;
  genre: string;
  style: string;
  target_audience: string;
  planned_episode_count: number;
  episode_duration_seconds: number;
  status: ProjectStatus;
  created_at: string;
  updated_at: string;
};

export type ProjectInput = Omit<Project, "id" | "created_at" | "updated_at">;

export type Script = {
  id: string;
  project_id: string;
  title: string;
  description: string;
  content: string;
  status: ScriptStatus;
  current_revision: number;
  created_at: string;
  updated_at: string;
};

export type ScriptRevision = {
  id: string;
  version_no: number;
  note: string;
  content: string;
  created_at: string;
};

export type Episode = {
  id: string;
  project_id: string;
  script_id: string;
  episode_no: number;
  order_index: number;
  title: string;
  summary: string;
  content: string;
  duration_seconds: number | null;
  status: EpisodeStatus;
  created_at: string;
  updated_at: string;
};

export type MediaReference = {
  media_id: string;
  display_name: string;
  media_kind: MediaKind;
  role: string;
  content_url: string;
};

export type EpisodeReference = {
  episode_id: string;
  title: string;
  episode_no: number;
  role: string;
};

export type StudioAsset = {
  id: string;
  project_id: string;
  asset_type: AssetType;
  name: string;
  aliases: string;
  summary: string;
  description: string;
  status: AssetStatus;
  gender: string;
  age_description: string;
  personality: string;
  appearance: string;
  background: string;
  role: string;
  scene_type: string;
  location: string;
  time_atmosphere: string;
  lighting_atmosphere: string;
  style_description: string;
  prop_type: string;
  prop_appearance: string;
  usage_status: string;
  reference_media: MediaReference[];
  episodes: EpisodeReference[];
  created_at: string;
  updated_at: string;
};

export type AssetInput = {
  asset_type: AssetType;
  name: string;
  aliases: string;
  summary: string;
  description: string;
  status: AssetStatus;
  gender: string;
  age_description: string;
  personality: string;
  appearance: string;
  background: string;
  role: string;
  scene_type: string;
  location: string;
  time_atmosphere: string;
  lighting_atmosphere: string;
  style_description: string;
  prop_type: string;
  prop_appearance: string;
  usage_status: string;
  reference_media_id: string | null;
};

export type MediaAsset = {
  id: string;
  project_id: string;
  original_filename: string;
  display_name: string;
  media_kind: MediaKind;
  mime_type: string;
  size_bytes: number;
  sha256: string;
  description: string;
  status: "active" | "deleted";
  content_url: string;
  created_at: string;
  updated_at: string;
};

export type EpisodeAssetLink = {
  asset_id: string;
  asset_type: AssetType;
  name: string;
  role: string;
  note: string;
};

export type EpisodeMediaLink = {
  media_id: string;
  display_name: string;
  media_kind: MediaKind;
  role: string;
  content_url: string;
};

export type ListResponse<T> = { items: T[]; total: number };

export const PROJECT_STATUS_LABELS: Record<ProjectStatus, string> = {
  planning: "筹备中",
  in_production: "制作中",
  completed: "已完成",
  archived: "已归档",
};

export const PROJECT_TYPE_LABELS: Record<ProjectType, string> = {
  drama: "剧情短剧",
  narration: "旁白解说",
  ad: "广告短片",
};

export const SCRIPT_STATUS_LABELS: Record<ScriptStatus, string> = {
  draft: "草稿",
  writing: "创作中",
  review: "评审中",
  final: "定稿",
  archived: "已归档",
};

export const EPISODE_STATUS_LABELS: Record<EpisodeStatus, string> = {
  draft: "草稿",
  ready: "待制作",
  review: "评审中",
  final: "已完成",
  archived: "已归档",
};

export const ASSET_STATUS_LABELS: Record<AssetStatus, string> = {
  draft: "草稿",
  active: "启用",
  archived: "已归档",
};

export const ASSET_TYPE_LABELS: Record<AssetType, string> = {
  character: "角色",
  scene: "场景",
  prop: "道具",
};

export const MEDIA_KIND_LABELS: Record<MediaKind, string> = {
  image: "图片",
  video: "视频",
  audio: "音频",
  document: "文档",
  other: "其他",
};
