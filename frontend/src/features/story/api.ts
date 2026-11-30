import { request } from "../../shared/api/client";
import type {
  CharacterBible,
  CharacterBibleVersion,
  CharacterRelationship,
  CharacterRelationshipVersion,
  EpisodeOutline,
  EpisodeOutlineVersion,
  ScriptBlock,
  ScriptLine,
  ScriptScene,
  SourceAnchor,
  SourceDocument,
  SourceKind,
  SourceVersion,
  StoryBible,
  StoryBibleVersion,
  StoryRule,
  ScriptVersionDiff,
  StructuredScript,
  StructuredScriptRewriteDraft,
  StructuredScriptVersion,
} from "./types";

type ListResponse<T> = { items: T[]; total: number };
type VersionMutation = {
  make_current?: boolean;
  base_revision?: number;
  expected_current_version_id?: string | null;
};

export type StoryBibleVersionInput = VersionMutation & {
  premise: string;
  theme: string;
  logline: string;
  worldview: string;
  core_conflict: string;
  narrative_voice: string;
  tone: string;
  visual_premise: string;
  source_version_id: string | null;
  rules: StoryRule[];
};

export type CharacterBibleVersionInput = VersionMutation & {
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
};

export type RelationshipVersionInput = VersionMutation & {
  relation_type: string;
  summary: string;
  public_summary: string;
  private_truth: string;
  intensity: number;
  start_event_ref: string;
  end_event_ref: string;
};

export type OutlineVersionInput = VersionMutation & {
  title: string;
  hook: string;
  summary: string;
  core_event: string;
  conflict: string;
  climax: string;
  ending_hook: string;
  target_duration_seconds: number | null;
  characters: Array<{ character_asset_id: string; role_in_episode: string; ordinal: number }>;
  sources: Array<{
    source_version_id: string;
    start_codepoint: number;
    end_codepoint: number;
    anchor_digest: string;
    ordinal: number;
  }>;
};

export type StructuredVersionInput = VersionMutation & {
  format_tier: "PLAIN_TEXT" | "STRUCTURED";
  legacy_script_id?: string | null;
  legacy_script_revision_no?: number | null;
  source_version_id?: string | null;
  outline_version_id?: string | null;
  schema_version?: number;
  scenes: Array<
    Omit<ScriptScene, "id" | "blocks"> & {
      blocks: Array<
        Omit<ScriptBlock, "id" | "lines"> & {
          lines: Array<Omit<ScriptLine, "id">>;
        }
      >;
    }
  >;
};

const json = (method: string, payload: unknown) => ({
  method,
  headers: { "Content-Type": "application/json" },
  body: JSON.stringify(payload),
});

export const storyApi = {
  listSourceDocuments: (projectId: string) =>
    request<ListResponse<SourceDocument>>(`/projects/${projectId}/source-documents`),
  createSourceDocument: (
    projectId: string,
    payload: {
      title: string;
      source_kind: SourceKind;
      display_language: string;
      text_content: string;
    },
  ) => request<SourceDocument>(`/projects/${projectId}/source-documents`, json("POST", payload)),
  getSourceDocument: (projectId: string, sourceDocumentId: string) =>
    request<SourceDocument>(
      `/source-documents/${sourceDocumentId}?project_id=${encodeURIComponent(projectId)}`,
    ),
  listSourceVersions: (projectId: string, sourceDocumentId: string) =>
    request<SourceVersion[]>(
      `/source-documents/${sourceDocumentId}/versions?project_id=${encodeURIComponent(projectId)}`,
    ),
  createSourceVersion: (
    projectId: string,
    sourceDocumentId: string,
    payload: VersionMutation & { title?: string; text_content: string },
  ) =>
    request<SourceVersion>(
      `/source-documents/${sourceDocumentId}/versions?project_id=${encodeURIComponent(projectId)}`,
      json("POST", payload),
    ),
  listSourceAnchors: (projectId: string, sourceVersionId: string) =>
    request<SourceAnchor[]>(
      `/source-versions/${sourceVersionId}/anchors?project_id=${encodeURIComponent(projectId)}`,
    ),

  getStoryBible: (projectId: string) => request<StoryBible>(`/projects/${projectId}/story-bible`),
  listStoryBibleVersions: (projectId: string) =>
    request<StoryBibleVersion[]>(`/projects/${projectId}/story-bible/versions`),
  createStoryBibleVersion: (projectId: string, payload: StoryBibleVersionInput) =>
    request<StoryBibleVersion>(
      `/projects/${projectId}/story-bible/versions`,
      json("POST", payload),
    ),
  activateStoryBibleVersion: (
    projectId: string,
    versionId: string,
    baseRevision: number,
    expectedVersionId: string | null,
  ) =>
    request<StoryBibleVersion>(
      `/story-bible-versions/${versionId}/activate?project_id=${encodeURIComponent(projectId)}`,
      json("POST", {
        base_revision: baseRevision,
        expected_current_version_id: expectedVersionId,
      }),
    ),

  listCharacterBibles: (projectId: string) =>
    request<ListResponse<CharacterBible>>(`/projects/${projectId}/character-bibles`),
  createCharacterBible: (projectId: string, assetId: string) =>
    request<CharacterBible>(
      `/projects/${projectId}/character-bibles`,
      json("POST", { asset_id: assetId }),
    ),
  listCharacterBibleVersions: (projectId: string, characterBibleId: string) =>
    request<CharacterBibleVersion[]>(
      `/character-bibles/${characterBibleId}/versions?project_id=${encodeURIComponent(projectId)}`,
    ),
  createCharacterBibleVersion: (
    projectId: string,
    characterBibleId: string,
    payload: CharacterBibleVersionInput,
  ) =>
    request<CharacterBibleVersion>(
      `/character-bibles/${characterBibleId}/versions?project_id=${encodeURIComponent(projectId)}`,
      json("POST", payload),
    ),
  activateCharacterBibleVersion: (
    projectId: string,
    versionId: string,
    baseRevision: number,
    expectedVersionId: string | null,
  ) =>
    request<CharacterBibleVersion>(
      `/character-bible-versions/${versionId}/activate?project_id=${encodeURIComponent(projectId)}`,
      json("POST", {
        base_revision: baseRevision,
        expected_current_version_id: expectedVersionId,
      }),
    ),

  listCharacterRelationships: (projectId: string) =>
    request<ListResponse<CharacterRelationship>>(`/projects/${projectId}/character-relationships`),
  createCharacterRelationship: (
    projectId: string,
    payload: {
      from_character_asset_id: string;
      to_character_asset_id: string;
      relation_key: string;
      direction_type: "DIRECTED" | "BIDIRECTIONAL";
    },
  ) =>
    request<CharacterRelationship>(
      `/projects/${projectId}/character-relationships`,
      json("POST", payload),
    ),
  createCharacterRelationshipVersion: (
    projectId: string,
    relationshipId: string,
    payload: RelationshipVersionInput,
  ) =>
    request<CharacterRelationshipVersion>(
      `/character-relationships/${relationshipId}/versions?project_id=${encodeURIComponent(projectId)}`,
      json("POST", payload),
    ),
  listCharacterRelationshipVersions: (projectId: string, relationshipId: string) =>
    request<CharacterRelationshipVersion[]>(
      `/character-relationships/${relationshipId}/versions?project_id=${encodeURIComponent(projectId)}`,
    ),
  activateCharacterRelationshipVersion: (
    projectId: string,
    versionId: string,
    baseRevision: number,
    expectedVersionId: string | null,
  ) =>
    request<CharacterRelationshipVersion>(
      `/character-relationship-versions/${versionId}/activate?project_id=${encodeURIComponent(projectId)}`,
      json("POST", {
        base_revision: baseRevision,
        expected_current_version_id: expectedVersionId,
      }),
    ),

  getEpisodeOutline: (projectId: string, episodeId: string) =>
    request<EpisodeOutline>(
      `/episodes/${episodeId}/outline?project_id=${encodeURIComponent(projectId)}`,
    ),
  listEpisodeOutlineVersions: (projectId: string, episodeId: string) =>
    request<EpisodeOutlineVersion[]>(
      `/episodes/${episodeId}/outline/versions?project_id=${encodeURIComponent(projectId)}`,
    ),
  createEpisodeOutlineVersion: (
    projectId: string,
    episodeId: string,
    payload: OutlineVersionInput,
  ) =>
    request<EpisodeOutlineVersion>(
      `/episodes/${episodeId}/outline/versions?project_id=${encodeURIComponent(projectId)}`,
      json("POST", payload),
    ),
  activateEpisodeOutlineVersion: (
    projectId: string,
    versionId: string,
    baseRevision: number,
    expectedVersionId: string | null,
  ) =>
    request<EpisodeOutlineVersion>(
      `/episode-outline-versions/${versionId}/activate?project_id=${encodeURIComponent(projectId)}`,
      json("POST", {
        base_revision: baseRevision,
        expected_current_version_id: expectedVersionId,
      }),
    ),

  getStructuredScript: (projectId: string, episodeId: string) =>
    request<StructuredScript>(
      `/episodes/${episodeId}/structured-script?project_id=${encodeURIComponent(projectId)}`,
    ),
  listStructuredScriptVersions: (projectId: string, episodeId: string) =>
    request<StructuredScriptVersion[]>(
      `/episodes/${episodeId}/structured-script/versions?project_id=${encodeURIComponent(projectId)}`,
    ),
  createStructuredScriptVersion: (
    projectId: string,
    episodeId: string,
    payload: StructuredVersionInput,
  ) =>
    request<StructuredScriptVersion>(
      `/episodes/${episodeId}/structured-script/versions?project_id=${encodeURIComponent(projectId)}`,
      json("POST", payload),
    ),
  getStructuredScriptVersion: (projectId: string, versionId: string) =>
    request<StructuredScriptVersion>(
      `/structured-script-versions/${versionId}?project_id=${encodeURIComponent(projectId)}`,
    ),
  activateStructuredScriptVersion: (
    projectId: string,
    versionId: string,
    baseRevision: number,
    expectedVersionId: string | null,
  ) =>
    request<StructuredScriptVersion>(
      `/structured-script-versions/${versionId}/activate?project_id=${encodeURIComponent(projectId)}`,
      json("POST", {
        base_revision: baseRevision,
        expected_current_version_id: expectedVersionId,
      }),
    ),
  diffStructuredScriptVersions: (projectId: string, fromVersionId: string, toVersionId: string) =>
    request<ScriptVersionDiff>(
      `/structured-script-versions/diff?project_id=${encodeURIComponent(projectId)}` +
        `&from_version_id=${encodeURIComponent(fromVersionId)}` +
        `&to_version_id=${encodeURIComponent(toVersionId)}`,
    ),
  listStructuredScriptRewriteDrafts: (projectId: string, episodeId: string) =>
    request<StructuredScriptRewriteDraft[]>(
      `/projects/${projectId}/structured-script-rewrite-drafts` +
        `?episode_id=${encodeURIComponent(episodeId)}`,
    ),
  generateStructuredScriptRewriteDraft: (
    projectId: string,
    payload: {
      source_version_id: string;
      target_type: "SCENE" | "CHARACTER" | "DIALOGUE";
      target_id: string;
      instruction: string;
    },
  ) =>
    request<StructuredScriptRewriteDraft>(
      `/projects/${projectId}/structured-script-rewrite-drafts/generate`,
      {
        ...json("POST", payload),
        headers: {
          "Content-Type": "application/json",
          "Idempotency-Key": `rewrite-${crypto.randomUUID()}`,
        },
        timeoutMs: 120_000,
      },
    ),
  confirmStructuredScriptRewriteDraft: (
    projectId: string,
    draftId: string,
    baseRevision: number,
    expectedCurrentVersionId: string | null,
  ) =>
    request<StructuredScriptVersion>(
      `/projects/${projectId}/structured-script-rewrite-drafts/${draftId}/confirm`,
      json("POST", {
        base_revision: baseRevision,
        expected_current_version_id: expectedCurrentVersionId,
      }),
    ),
};

export type { ScriptBlock, ScriptLine, ScriptScene };
