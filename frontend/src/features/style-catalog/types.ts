import type { ProductionType } from "../studio/types";

export type StyleGenre = {
  genre_key: string;
  label: string;
};

export type StyleTag = {
  dimension: string;
  tag_key: string;
  label: string;
};

export type StyleMedia = {
  id: string;
  media_role: "COVER" | "CHARACTER" | "SCENE" | "ATMOSPHERE";
  ordinal: number;
  content_url: string;
  preview_url: string;
  alt_text: string;
  width: number;
  height: number;
  size_bytes: number;
  sha256: string;
  source_reference: string;
  source_sha256: string;
  rights_status: string;
  usage_note: string;
};

export type StyleCatalogItem = {
  style_id: string;
  style_key: string;
  production_type: ProductionType;
  version_id: string;
  version_no: number;
  name: string;
  one_line_description: string;
  color_palette: string;
  lighting: string;
  materials: string;
  character_proportion: string;
  camera_language: string;
  render_features: string;
  recommendation_reason: string;
  ai_recommended: boolean;
  beginner_friendly: boolean;
  popular: boolean;
  sample_status: "DEVELOPMENT_SAMPLE" | "SAMPLE_PENDING";
  sample_verification_note: string;
  commercial_clearance_status: "PENDING_REVIEW" | "CLEARED" | "RESTRICTED";
  cover: StyleMedia;
  references: StyleMedia[];
  genres: StyleGenre[];
  tags: StyleTag[];
};

export type StyleCatalogResponse = {
  items: StyleCatalogItem[];
  total: number;
  production_type: ProductionType | null;
  genres: StyleGenre[];
  tags: StyleTag[];
};

export type ProjectStyleSelection = {
  project_id: string;
  production_type: ProductionType;
  genre: StyleGenre;
  style: StyleCatalogItem;
  selected_by: string;
  updated_at: string;
};

export type StyleCatalogQuery = {
  production_type?: ProductionType;
  genre?: string;
  tag?: string;
  q?: string;
};
