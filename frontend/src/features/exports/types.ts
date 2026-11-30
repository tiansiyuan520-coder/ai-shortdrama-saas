export type ExportSourceType =
  | "STRUCTURED_SCRIPT_VERSION"
  | "ASSET_VERSION"
  | "ASSET_VARIANT_VERSION"
  | "CHARACTER_STATE_VERSION"
  | "CHARACTER_OUTFIT_VERSION"
  | "SCENE_VERSION"
  | "SHOT_VERSION"
  | "STORYBOARD_VERSION"
  | "PROMPT_VERSION"
  | "PRODUCTION_ARTIFACT_VERSION"
  | "MEDIA";

export type ExportSource = {
  source_type: ExportSourceType;
  source_id: string;
  source_version_id: string;
  label: string;
  content_digest: string;
  size_bytes: number | null;
  mime_type: string | null;
};

export type ExportSourceList = {
  items: ExportSource[];
  total: number;
  limited: boolean;
};

export type ExportInputItem = {
  source_type: ExportSourceType;
  source_id: string;
  source_version_id: string;
};

export type ExportItem = ExportInputItem & {
  id: string;
  export_version_id: string;
  ordinal: number;
  relative_path: string;
  media_id: string | null;
  source_content_digest: string;
  sha256: string;
  mime_type: string;
  size_bytes: number;
};

export type ExportVersion = {
  id: string;
  project_id: string;
  export_id: string;
  version_no: number;
  manifest_schema_version: number;
  application_version: string;
  content_schema_version: string;
  export_digest: string;
  basis_digest: string;
  zip_media_id: string;
  item_count: number;
  total_bytes: number;
  generated_at: string;
  idempotency_key: string;
  request_digest: string;
  created_by: string;
  created_at: string;
  items: ExportItem[];
};

export type ProductionExport = {
  id: string;
  project_id: string;
  name: string;
  status: "ACTIVE" | "ARCHIVED";
  revision: number;
  current_version_id: string | null;
  current_version: ExportVersion | null;
  created_at: string;
  updated_at: string;
};

export type ExportList = {
  items: ProductionExport[];
  total: number;
};

export type ExportVerification = {
  export_id: string;
  version_id: string;
  valid: boolean;
  export_digest: string;
  manifest_digest: string;
  zip_sha256: string;
  item_count: number;
  zip_entry_count: number;
  total_bytes: number;
  controls: Record<string, boolean>;
  errors: string[];
};

export const EXPORT_SOURCE_LABELS: Record<ExportSourceType, string> = {
  STRUCTURED_SCRIPT_VERSION: "结构化剧本",
  ASSET_VERSION: "资产版本",
  ASSET_VARIANT_VERSION: "资产变体",
  CHARACTER_STATE_VERSION: "角色状态",
  CHARACTER_OUTFIT_VERSION: "角色造型",
  SCENE_VERSION: "场景",
  SHOT_VERSION: "镜头",
  STORYBOARD_VERSION: "分镜",
  PROMPT_VERSION: "Prompt",
  PRODUCTION_ARTIFACT_VERSION: "Artifact",
  MEDIA: "素材文件",
};
