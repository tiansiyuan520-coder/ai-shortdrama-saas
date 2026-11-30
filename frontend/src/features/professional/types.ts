export type ProfessionalKind =
  | "live-character-profile"
  | "wardrobe"
  | "live-scene-profile"
  | "camera-setup"
  | "performance-note"
  | "anime-character-design"
  | "expression"
  | "pose"
  | "action"
  | "anime-costume-design"
  | "anime-scene-design"
  | "anime-prop-design"
  | "timeline"
  | "motion-panel";

export type ProfessionalStable = {
  id: string;
  project_id: string;
  name: string;
  character_asset_id?: string | null;
  scene_asset_id?: string | null;
  prop_asset_id?: string | null;
  design_id?: string | null;
  episode_id?: string | null;
  character_design_id?: string | null;
  panel_order?: number | null;
  status: "DRAFT" | "ACTIVE" | "ARCHIVED";
  current_version_id: string | null;
  revision: number;
  created_at: string;
  updated_at: string;
};

export type ProfessionalVersion = {
  id: string;
  version_no: number;
  content_digest: string;
  basis_digest: string;
  created_at: string;
  created_by: string;
  [key: string]: unknown;
};

export type StyleBible = {
  id: string;
  project_id: string;
  status: "DRAFT" | "ACTIVE" | "ARCHIVED";
  current_version_id: string | null;
  revision: number;
  created_at: string;
  updated_at: string;
};

export type ProductionProfile = {
  production_type: "LIVE_ACTION" | "ANIME_2D" | "ANIME_3D" | "MOTION_COMIC" | "UNSPECIFIED";
  generation_route: string;
  capability_status: string;
  revision: number;
  status: string;
};
