export type SourceKind = "IDEA" | "PLAIN_TEXT" | "MARKDOWN";
export type ScriptFormatTier = "PLAIN_TEXT" | "STRUCTURED";
export type ScriptBlockType =
  "ACTION" | "DIALOGUE" | "NARRATION" | "VOICE_OVER" | "TRANSITION" | "SFX" | "NOTE";
export type ScriptLineType = "DIALOGUE" | "ACTION" | "NARRATION" | "VOICE_OVER" | "OTHER";

export type SourceDocument = {
  id: string;
  project_id: string;
  title: string;
  source_kind: SourceKind;
  display_language: string;
  status: string;
  current_version_id: string | null;
  revision: number;
  created_at: string;
  updated_at: string;
};

export type SourceVersion = {
  id: string;
  project_id: string;
  source_document_id: string;
  version_no: number;
  title: string;
  source_kind: SourceKind;
  format: string;
  encoding: string;
  normalizer_version: string;
  parser_version: string;
  text_content: string;
  content_digest: string;
  parse_outcome: string;
  warning_summary: string;
  error_summary: string;
  created_by: string;
  created_at: string;
};

export type SourceAnchor = {
  id: string;
  source_version_id: string;
  paragraph_index: number;
  paragraph_path: string;
  start_codepoint: number;
  end_codepoint: number;
  snippet: string;
  anchor_digest: string;
  prefix_hash: string;
  suffix_hash: string;
  validation_status: string;
  created_at: string;
};

export type StoryRule = {
  id?: string;
  rule_type: string;
  ordinal: number;
  text: string;
};

export type StoryBible = {
  id: string;
  project_id: string;
  current_version_id: string | null;
  revision: number;
  status: string;
  created_at: string;
  updated_at: string;
};

export type StoryBibleVersion = {
  id: string;
  story_bible_id: string;
  version_no: number;
  premise: string;
  theme: string;
  logline: string;
  worldview: string;
  core_conflict: string;
  narrative_voice: string;
  tone: string;
  visual_premise: string;
  source_version_id: string | null;
  content_digest: string;
  basis_digest: string;
  created_by: string;
  created_at: string;
  rules: StoryRule[];
};

export type CharacterBible = {
  id: string;
  project_id: string;
  asset_id: string;
  current_version_id: string | null;
  revision: number;
  status: string;
  created_at: string;
  updated_at: string;
};

export type CharacterBibleVersion = {
  id: string;
  character_bible_id: string;
  version_no: number;
  role_function: string;
  public_identity: string;
  private_identity: string;
  age_context: string;
  goal: string;
  motivation: string;
  flaw: string;
  growth_arc: string;
  key_experience: string;
  secret: string;
  knowledge_rule: string;
  restriction_rule: string;
  content_digest: string;
  basis_digest: string;
  created_by: string;
  created_at: string;
};

export type CharacterRelationship = {
  id: string;
  project_id: string;
  from_character_asset_id: string;
  to_character_asset_id: string;
  relation_key: string;
  direction_type: "DIRECTED" | "BIDIRECTIONAL";
  current_version_id: string | null;
  revision: number;
  status: string;
  created_at: string;
  updated_at: string;
};

export type CharacterRelationshipVersion = {
  id: string;
  character_relationship_id: string;
  version_no: number;
  relation_type: string;
  summary: string;
  public_summary: string;
  private_truth: string;
  intensity: number;
  start_event_ref: string;
  end_event_ref: string;
  content_digest: string;
  created_by: string;
  created_at: string;
};

export type EpisodeOutline = {
  id: string;
  project_id: string;
  episode_id: string;
  current_version_id: string | null;
  revision: number;
  status: string;
  created_at: string;
  updated_at: string;
};

export type EpisodeOutlineCharacter = {
  character_asset_id: string;
  role_in_episode: string;
  ordinal: number;
};

export type EpisodeOutlineSource = {
  source_version_id: string;
  start_codepoint: number;
  end_codepoint: number;
  anchor_digest: string;
  ordinal: number;
};

export type EpisodeOutlineVersion = {
  id: string;
  episode_outline_id: string;
  version_no: number;
  title: string;
  hook: string;
  summary: string;
  core_event: string;
  conflict: string;
  climax: string;
  ending_hook: string;
  target_duration_seconds: number | null;
  content_digest: string;
  basis_digest: string;
  created_by: string;
  created_at: string;
  characters: EpisodeOutlineCharacter[];
  sources: EpisodeOutlineSource[];
};

export type StructuredScript = {
  id: string;
  project_id: string;
  episode_id: string;
  legacy_script_id: string | null;
  current_version_id: string | null;
  revision: number;
  status: string;
  created_at: string;
  updated_at: string;
};

export type ScriptSourceBinding = {
  source_version_id: string | null;
  start_codepoint: number | null;
  end_codepoint: number | null;
  anchor_digest: string | null;
};

export type ScriptLine = ScriptSourceBinding & {
  id: string;
  line_key: string;
  line_order: number;
  line_type: ScriptLineType;
  speaker_asset_id: string | null;
  text: string;
  estimated_duration_ms: number | null;
};

export type ScriptBlock = ScriptSourceBinding & {
  id: string;
  block_key: string;
  block_order: number;
  block_type: ScriptBlockType;
  text: string;
  lines: ScriptLine[];
};

export type ScriptScene = ScriptSourceBinding & {
  id: string;
  scene_key: string;
  scene_order: number;
  heading: string;
  location_text: string;
  interior_exterior: string;
  time_text: string;
  blocks: ScriptBlock[];
};

export type StructuredScriptVersion = {
  id: string;
  structured_script_id: string;
  episode_id: string;
  version_no: number;
  legacy_script_id: string | null;
  legacy_script_revision_no: number | null;
  format_tier: ScriptFormatTier;
  source_version_id: string | null;
  outline_version_id: string | null;
  schema_version: number;
  content_digest: string;
  basis_digest: string;
  created_by: string;
  created_at: string;
  scenes: ScriptScene[];
  plain_text: string;
};

export type ScriptVersionDiff = {
  from_version_id: string;
  to_version_id: string;
  unified_diff: string;
  added_lines: number;
  removed_lines: number;
  impact: {
    source_version_id: string;
    shots: number;
    prompts: number;
    artifacts: number;
    downstream_artifacts: number;
  };
};

export type StructuredScriptRewriteDraft = {
  id: string;
  project_id: string;
  episode_id: string;
  source_structured_script_version_id: string;
  target_type: "SCENE" | "CHARACTER" | "DIALOGUE";
  target_id: string;
  instruction: string;
  status: string;
  summary: string;
  scene_heading: string | null;
  patches: Array<{
    target_line_id: string;
    original_text: string;
    proposed_text: string;
  }>;
  impact: ScriptVersionDiff["impact"];
  source_digest: string;
  request_digest: string;
  model_name: string;
  input_tokens: number;
  output_tokens: number;
  duration_ms: number;
  confirmed_version_id: string | null;
  created_at: string;
  confirmed_at: string | null;
};
