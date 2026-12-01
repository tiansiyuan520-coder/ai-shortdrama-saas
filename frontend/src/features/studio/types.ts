export type ProjectStatus = "planning" | "in_production" | "completed" | "archived";
export type ProjectType = "drama" | "narration" | "ad";
export type ProductionType = "LIVE_ACTION" | "ANIME_2D" | "ANIME_3D" | "MOTION_COMIC";
export type WorkspaceMode = "OVERVIEW" | "AI_DIRECTOR" | "STANDARD_WORKBENCH" | "CANVAS";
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
  deleted_at: string | null;
  production_type: ProductionType | "UNSPECIFIED";
  capability_status: "READY" | "SCHEMA_ONLY" | "UNAVAILABLE";
};

export type ProjectInput = Omit<
  Project,
  "id" | "created_at" | "updated_at" | "deleted_at" | "capability_status" | "production_type"
> & { production_type: ProductionType };

export type ProjectCreateInput = ProjectInput & {
  style_id?: string | null;
  genre_key?: string | null;
};

export type ProjectWorkspaceState = {
  project_id: string;
  workspace_mode: WorkspaceMode;
  current_script_id: string | null;
  current_episode_id: string | null;
  current_asset_id: string | null;
  current_storyboard_id: string | null;
  current_shot_id: string | null;
  current_workflow_id: string | null;
  updated_at: string | null;
};

export type ProjectWorkspaceStateUpdate = Partial<
  Pick<
    ProjectWorkspaceState,
    | "workspace_mode"
    | "current_script_id"
    | "current_episode_id"
    | "current_asset_id"
    | "current_storyboard_id"
    | "current_shot_id"
    | "current_workflow_id"
  >
>;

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
  current_version_id: string | null;
  current_version_no: number | null;
  revision: number;
  legacy: boolean;
  content_digest: string | null;
  basis_digest: string | null;
  created_at: string;
  updated_at: string;
};

export type AssetVersionDetail = {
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
};

export type AssetMediaBinding = {
  id: string;
  asset_version_id: string | null;
  asset_variant_version_id: string | null;
  media_id: string;
  display_name: string;
  media_kind: MediaKind;
  role: string;
  ordinal: number;
  content_url: string;
  created_at: string;
};

export type AssetVersion = {
  id: string;
  project_id: string;
  asset_id: string;
  asset_type: AssetType;
  version_no: number;
  display_name: string;
  summary: string;
  description: string;
  alias_summary: string;
  status: AssetStatus;
  content_digest: string;
  basis_digest: string;
  detail: AssetVersionDetail;
  media_bindings: AssetMediaBinding[];
  created_by: string;
  created_at: string;
};

export type AssetAlias = {
  id: string;
  asset_id: string;
  alias: string;
  normalized_alias: string;
  locale: string;
  source: string;
  created_at: string;
};

export type AssetVariantType =
  "COSTUME" | "AGE" | "INJURY" | "WEATHER" | "STATE" | "PRODUCT_CONFIGURATION";

export type AssetVariant = {
  id: string;
  project_id: string;
  asset_id: string;
  variant_type: AssetVariantType;
  name: string;
  status: "DRAFT" | "ACTIVE" | "ARCHIVED";
  current_version_id: string | null;
  revision: number;
  created_at: string;
  updated_at: string;
};

export type AssetVariantVersion = {
  id: string;
  project_id: string;
  asset_id: string;
  variant_id: string;
  version_no: number;
  display_name: string;
  description: string;
  attributes: Record<string, unknown>;
  attributes_schema_version: number;
  source_asset_version_id: string;
  source_asset_version_no: number;
  source_asset_version_digest: string;
  media_bindings: AssetMediaBinding[];
  content_digest: string;
  basis_digest: string;
  created_by: string;
  created_at: string;
};

export type CharacterState = {
  id: string;
  project_id: string;
  character_asset_id: string;
  name: string;
  status: "DRAFT" | "ACTIVE" | "ARCHIVED";
  current_version_id: string | null;
  revision: number;
  created_at: string;
  updated_at: string;
};

export type CharacterStateVersion = {
  id: string;
  project_id: string;
  character_asset_id: string;
  state_id: string;
  version_no: number;
  age_description: string;
  injury_state: string;
  emotion_state: string;
  knowledge_state: string;
  physical_state: string;
  valid_from_episode_id: string | null;
  valid_to_episode_id: string | null;
  reason: string;
  content_digest: string;
  created_by: string;
  created_at: string;
};

export type CharacterOutfit = {
  id: string;
  project_id: string;
  character_asset_id: string;
  name: string;
  status: "DRAFT" | "ACTIVE" | "ARCHIVED";
  current_version_id: string | null;
  revision: number;
  created_at: string;
  updated_at: string;
};

export type CharacterOutfitVersion = {
  id: string;
  project_id: string;
  character_asset_id: string;
  outfit_id: string;
  version_no: number;
  display_name: string;
  description: string;
  asset_variant_version_id: string | null;
  content_digest: string;
  created_by: string;
  created_at: string;
};

export type CharacterStateOutfitLink = {
  id: string;
  character_asset_id: string;
  character_state_version_id: string;
  character_outfit_version_id: string;
  outfit_display_name: string;
  role: string;
  ordinal: number;
  created_at: string;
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

export const PRODUCTION_TYPE_LABELS: Record<ProductionType, string> = {
  LIVE_ACTION: "AI 真人短剧",
  ANIME_2D: "2D 动漫短剧",
  ANIME_3D: "3D 动漫短剧",
  MOTION_COMIC: "动态漫短剧",
};

export const PRODUCTION_TYPE_HINTS: Record<ProductionType, string> = {
  LIVE_ACTION: "真人表演、造型与实拍质感",
  ANIME_2D: "二维角色、场景与赛璐璐风格",
  ANIME_3D: "真实 3D 渲染能力开放前仅保留项目结构",
  MOTION_COMIC: "漫画分格、局部动作与镜头运动",
};

export const WORKSPACE_MODE_LABELS: Record<WorkspaceMode, string> = {
  OVERVIEW: "项目概览",
  AI_DIRECTOR: "AI 导演",
  STANDARD_WORKBENCH: "制作台",
  CANVAS: "无限画布",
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
