export type StableItem = {
  id: string;
  project_id: string;
  episode_id: string;
  name: string;
  item_order: number | null;
  scene_id?: string | null;
  status: string;
  current_version_id: string | null;
  revision: number;
  created_at: string;
  updated_at: string;
};

export type SceneVersion = {
  id: string;
  project_id: string;
  episode_id: string;
  scene_id: string;
  version_no: number;
  scene_order: number;
  title: string;
  dramatic_purpose: string;
  summary: string;
  interior_exterior: string;
  location_text: string;
  content_digest: string;
  basis_digest: string;
  [key: string]: unknown;
};

export type StoryEventVersion = {
  id: string;
  event_id: string;
  version_no: number;
  title: string;
  event_type: string;
  participants: Array<Record<string, unknown>>;
  script_lines: Array<Record<string, unknown>>;
  content_digest: string;
  [key: string]: unknown;
};

export type ShotVersion = {
  id: string;
  shot_id: string;
  version_no: number;
  production_type: string;
  generation_route: string;
  shot_size: string;
  angle: string;
  duration_ms: number | null;
  visual_action: string;
  asset_refs: Array<Record<string, unknown>>;
  script_lines: Array<Record<string, unknown>>;
  continuity_refs: Array<Record<string, unknown>>;
  content_digest: string;
  [key: string]: unknown;
};

export type StoryboardVersion = {
  id: string;
  storyboard_id: string;
  version_no: number;
  title: string;
  production_type: string;
  aspect_ratio: string;
  range_start_ms: number;
  range_end_ms: number;
  panels: Array<{
    id: string;
    panel_order: number;
    shot_version_id: string | null;
    composition: string;
    action_description?: string;
    dialogue_hint?: string;
    sound_hint?: string;
    transition_hint?: string;
    duration_ms?: number | null;
    rhythm_hint?: string;
    media: Array<{
      panel_id: string;
      media_id: string;
      role: string;
      ordinal: number;
      media_sha256: string;
    }>;
  }>;
  content_digest: string;
  [key: string]: unknown;
};

export type SequenceVersion = {
  id: string;
  sequence_id: string;
  version_no: number;
  title: string;
  reading_order: string;
  section_summary: string;
  panels: Array<{
    id: string;
    panel_id: string;
    panel_version_id: string;
    shot_version_id: string | null;
    panel_order: number;
    reading_note: string;
  }>;
  content_digest: string;
  [key: string]: unknown;
};

export type WorkspaceItemKind = "scene" | "event" | "shot" | "storyboard" | "sequence";
