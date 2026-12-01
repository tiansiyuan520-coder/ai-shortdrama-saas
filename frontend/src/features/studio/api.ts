import { request } from "../../shared/api/client";
import type {
  AssetInput,
  AssetAlias,
  AssetMediaBinding,
  AssetStatus,
  AssetType,
  AssetVariant,
  AssetVariantType,
  AssetVariantVersion,
  AssetVersion,
  CharacterOutfit,
  CharacterOutfitVersion,
  CharacterState,
  CharacterStateOutfitLink,
  CharacterStateVersion,
  Episode,
  EpisodeAssetLink,
  EpisodeMediaLink,
  EpisodeStatus,
  ListResponse,
  MediaAsset,
  MediaKind,
  Project,
  ProjectCreateInput,
  ProjectInput,
  ProjectWorkspaceState,
  ProjectWorkspaceStateUpdate,
  Script,
  ScriptRevision,
  ScriptStatus,
  StudioAsset,
} from "./types";

export const studioApi = {
  listProjects: () => request<ListResponse<Project>>("/projects"),
  listDeletedProjects: (limit = 100, offset = 0) =>
    request<ListResponse<Project>>(`/projects/recycle-bin?limit=${limit}&offset=${offset}`),
  purgeDeletedProjects: (projectIds: string[]) =>
    request<{ purged_count: number }>("/projects/recycle-bin/purge", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ project_ids: projectIds }),
    }),
  createProject: (payload: ProjectCreateInput) =>
    request<Project>("/projects", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify(payload),
    }),
  getProject: (projectId: string) => request<Project>(`/projects/${projectId}`),
  updateProject: (projectId: string, payload: Partial<ProjectInput>) =>
    request<Project>(`/projects/${projectId}`, {
      method: "PATCH",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify(payload),
    }),
  deleteProject: (projectId: string) =>
    request<void>(`/projects/${projectId}`, { method: "DELETE" }),
  restoreProject: (projectId: string) =>
    request<Project>(`/projects/${projectId}/restore`, { method: "POST" }),
  getProjectWorkspaceState: (projectId: string) =>
    request<ProjectWorkspaceState>(`/projects/${projectId}/workspace-state`),
  updateProjectWorkspaceState: (projectId: string, payload: ProjectWorkspaceStateUpdate) =>
    request<ProjectWorkspaceState>(`/projects/${projectId}/workspace-state`, {
      method: "PATCH",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify(payload),
    }),

  listScripts: (projectId: string) =>
    request<ListResponse<Script>>(`/projects/${projectId}/scripts`),
  createScript: (
    projectId: string,
    payload: {
      title: string;
      description: string;
      content: string;
      status: ScriptStatus;
    },
  ) =>
    request<Script>(`/projects/${projectId}/scripts`, {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify(payload),
    }),
  updateScript: (
    scriptId: string,
    payload: Partial<Pick<Script, "title" | "description" | "status">>,
  ) =>
    request<Script>(`/scripts/${scriptId}`, {
      method: "PATCH",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify(payload),
    }),
  saveScript: (
    scriptId: string,
    payload: { content: string; note: string; status: ScriptStatus },
  ) =>
    request<Script>(`/scripts/${scriptId}/save`, {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify(payload),
    }),
  listScriptRevisions: (scriptId: string) =>
    request<ScriptRevision[]>(`/scripts/${scriptId}/revisions`),
  deleteScript: (scriptId: string) => request<void>(`/scripts/${scriptId}`, { method: "DELETE" }),

  listEpisodes: (projectId: string) =>
    request<ListResponse<Episode>>(`/projects/${projectId}/episodes`),
  createEpisode: (
    projectId: string,
    payload: {
      script_id: string;
      title: string;
      summary: string;
      content: string;
      duration_seconds: number | null;
      status: EpisodeStatus;
    },
  ) =>
    request<Episode>(`/projects/${projectId}/episodes`, {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify(payload),
    }),
  updateEpisode: (
    episodeId: string,
    payload: Partial<{
      script_id: string;
      title: string;
      summary: string;
      content: string;
      duration_seconds: number | null;
      status: EpisodeStatus;
    }>,
  ) =>
    request<Episode>(`/episodes/${episodeId}`, {
      method: "PATCH",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify(payload),
    }),
  reorderEpisodes: (projectId: string, orderedIds: string[]) =>
    request<Episode[]>(`/projects/${projectId}/episodes/reorder`, {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ ordered_ids: orderedIds }),
    }),
  deleteEpisode: (episodeId: string) =>
    request<void>(`/episodes/${episodeId}`, { method: "DELETE" }),
  listEpisodeAssets: (episodeId: string) =>
    request<EpisodeAssetLink[]>(`/episodes/${episodeId}/assets`),
  linkEpisodeAsset: (episodeId: string, assetId: string, role = "", note = "") =>
    request<EpisodeAssetLink>(`/episodes/${episodeId}/assets`, {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ asset_id: assetId, role, note }),
    }),
  unlinkEpisodeAsset: (episodeId: string, assetId: string) =>
    request<void>(`/episodes/${episodeId}/assets/${assetId}`, { method: "DELETE" }),
  listEpisodeMedia: (episodeId: string) =>
    request<EpisodeMediaLink[]>(`/episodes/${episodeId}/media`),
  linkEpisodeMedia: (episodeId: string, mediaId: string, role = "reference") =>
    request<EpisodeMediaLink>(`/episodes/${episodeId}/media`, {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ media_id: mediaId, role }),
    }),
  unlinkEpisodeMedia: (episodeId: string, mediaId: string, role = "reference") =>
    request<void>(`/episodes/${episodeId}/media/${mediaId}?role=${encodeURIComponent(role)}`, {
      method: "DELETE",
    }),

  listAssets: (projectId: string, assetType: AssetType) =>
    request<ListResponse<StudioAsset>>(`/projects/${projectId}/assets?asset_type=${assetType}`),
  getAsset: (assetId: string) => request<StudioAsset>(`/assets/${assetId}`),
  createAsset: (projectId: string, payload: AssetInput) =>
    request<StudioAsset>(`/projects/${projectId}/assets`, {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify(payload),
    }),
  updateAsset: (assetId: string, payload: Partial<AssetInput>) =>
    request<StudioAsset>(`/assets/${assetId}`, {
      method: "PATCH",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify(payload),
    }),
  deleteAsset: (assetId: string) => request<void>(`/assets/${assetId}`, { method: "DELETE" }),
  linkAssetMedia: (assetId: string, mediaId: string, role = "reference") =>
    request(`/assets/${assetId}/media`, {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ media_id: mediaId, role }),
    }),
  unlinkAssetMedia: (assetId: string, mediaId: string, role = "reference") =>
    request<void>(`/assets/${assetId}/media/${mediaId}?role=${encodeURIComponent(role)}`, {
      method: "DELETE",
    }),
  listAssetVersions: (assetId: string, projectId: string) =>
    request<ListResponse<AssetVersion>>(
      `/assets/${assetId}/versions?project_id=${encodeURIComponent(projectId)}`,
    ),
  createAssetVersion: (
    assetId: string,
    projectId: string,
    payload: {
      display_name?: string;
      summary?: string;
      description?: string;
      alias_summary?: string;
      status?: AssetStatus;
      character?: Partial<Record<string, string>>;
      scene?: Partial<Record<string, string>>;
      prop?: Partial<Record<string, string>>;
      make_current: boolean;
      base_revision: number;
      expected_current_version_id: string | null;
    },
  ) =>
    request<AssetVersion>(
      `/assets/${assetId}/versions?project_id=${encodeURIComponent(projectId)}`,
      {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify(payload),
      },
    ),
  activateAssetVersion: (
    versionId: string,
    projectId: string,
    baseRevision: number,
    expectedCurrentVersionId: string | null,
  ) =>
    request<AssetVersion>(
      `/asset-versions/${versionId}/activate?project_id=${encodeURIComponent(projectId)}`,
      {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({
          base_revision: baseRevision,
          expected_current_version_id: expectedCurrentVersionId,
        }),
      },
    ),
  listAssetAliases: (assetId: string, projectId: string) =>
    request<AssetAlias[]>(`/assets/${assetId}/aliases?project_id=${encodeURIComponent(projectId)}`),
  previewAssetAliases: (assetId: string, projectId: string) =>
    request<{ legacy_aliases: string; candidates: string[]; note: string }>(
      `/assets/${assetId}/aliases/import-preview?project_id=${encodeURIComponent(projectId)}`,
    ),
  createAssetAlias: (assetId: string, projectId: string, alias: string) =>
    request<AssetAlias>(`/assets/${assetId}/aliases?project_id=${encodeURIComponent(projectId)}`, {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ alias, locale: "zh-CN", source: "USER" }),
    }),
  deleteAssetAlias: (assetId: string, aliasId: string, projectId: string) =>
    request<void>(
      `/assets/${assetId}/aliases/${aliasId}?project_id=${encodeURIComponent(projectId)}`,
      { method: "DELETE" },
    ),
  listAssetVersionMedia: (versionId: string, projectId: string) =>
    request<AssetMediaBinding[]>(
      `/asset-versions/${versionId}/media?project_id=${encodeURIComponent(projectId)}`,
    ),
  addAssetVersionMedia: (
    versionId: string,
    projectId: string,
    mediaId: string,
    role = "REFERENCE",
  ) =>
    request<AssetMediaBinding>(
      `/asset-versions/${versionId}/media?project_id=${encodeURIComponent(projectId)}`,
      {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ media_id: mediaId, role, ordinal: 0 }),
      },
    ),
  deleteAssetVersionMedia: (versionId: string, bindingId: string, projectId: string) =>
    request<void>(
      `/asset-versions/${versionId}/media/${bindingId}?project_id=${encodeURIComponent(projectId)}`,
      { method: "DELETE" },
    ),
  listAssetVariants: (assetId: string, projectId: string) =>
    request<ListResponse<AssetVariant>>(
      `/assets/${assetId}/variants?project_id=${encodeURIComponent(projectId)}`,
    ),
  createAssetVariant: (
    assetId: string,
    projectId: string,
    payload: { variant_type: AssetVariantType; name: string },
  ) =>
    request<AssetVariant>(
      `/assets/${assetId}/variants?project_id=${encodeURIComponent(projectId)}`,
      {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify(payload),
      },
    ),
  getAssetVariant: (variantId: string, projectId: string) =>
    request<AssetVariant>(
      `/asset-variants/${variantId}?project_id=${encodeURIComponent(projectId)}`,
    ),
  listAssetVariantVersions: (variantId: string, projectId: string) =>
    request<AssetVariantVersion[]>(
      `/asset-variants/${variantId}/versions?project_id=${encodeURIComponent(projectId)}`,
    ),
  createAssetVariantVersion: (
    variantId: string,
    projectId: string,
    payload: {
      display_name: string;
      description: string;
      attributes: Record<string, unknown>;
      attributes_schema_version: number;
      make_current: boolean;
      base_revision: number;
      expected_current_version_id: string | null;
      source_asset_version_id?: string | null;
    },
  ) =>
    request<AssetVariantVersion>(
      `/asset-variants/${variantId}/versions?project_id=${encodeURIComponent(projectId)}`,
      {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify(payload),
      },
    ),
  activateAssetVariantVersion: (
    versionId: string,
    projectId: string,
    baseRevision: number,
    expectedCurrentVersionId: string | null,
  ) =>
    request<AssetVariantVersion>(
      `/asset-variant-versions/${versionId}/activate?project_id=${encodeURIComponent(projectId)}`,
      {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({
          base_revision: baseRevision,
          expected_current_version_id: expectedCurrentVersionId,
        }),
      },
    ),
  listAssetVariantVersionMedia: (versionId: string, projectId: string) =>
    request<AssetMediaBinding[]>(
      `/asset-variant-versions/${versionId}/media?project_id=${encodeURIComponent(projectId)}`,
    ),
  addAssetVariantVersionMedia: (
    versionId: string,
    projectId: string,
    mediaId: string,
    role = "REFERENCE",
  ) =>
    request<AssetMediaBinding>(
      `/asset-variant-versions/${versionId}/media?project_id=${encodeURIComponent(projectId)}`,
      {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ media_id: mediaId, role, ordinal: 0 }),
      },
    ),
  deleteAssetVariantVersionMedia: (versionId: string, bindingId: string, projectId: string) =>
    request<void>(
      `/asset-variant-versions/${versionId}/media/${bindingId}?project_id=${encodeURIComponent(projectId)}`,
      { method: "DELETE" },
    ),
  listCharacterStates: (assetId: string, projectId: string) =>
    request<ListResponse<CharacterState>>(
      `/assets/${assetId}/states?project_id=${encodeURIComponent(projectId)}`,
    ),
  createCharacterState: (assetId: string, projectId: string, name: string) =>
    request<CharacterState>(
      `/assets/${assetId}/states?project_id=${encodeURIComponent(projectId)}`,
      {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ name }),
      },
    ),
  listCharacterStateVersions: (stateId: string, projectId: string) =>
    request<CharacterStateVersion[]>(
      `/character-states/${stateId}/versions?project_id=${encodeURIComponent(projectId)}`,
    ),
  createCharacterStateVersion: (
    stateId: string,
    projectId: string,
    payload: Record<string, unknown>,
  ) =>
    request<CharacterStateVersion>(
      `/character-states/${stateId}/versions?project_id=${encodeURIComponent(projectId)}`,
      {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify(payload),
      },
    ),
  activateCharacterStateVersion: (
    versionId: string,
    projectId: string,
    baseRevision: number,
    expectedCurrentVersionId: string | null,
  ) =>
    request<CharacterStateVersion>(
      `/character-state-versions/${versionId}/activate?project_id=${encodeURIComponent(projectId)}`,
      {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({
          base_revision: baseRevision,
          expected_current_version_id: expectedCurrentVersionId,
        }),
      },
    ),
  listCharacterOutfits: (assetId: string, projectId: string) =>
    request<ListResponse<CharacterOutfit>>(
      `/assets/${assetId}/outfits?project_id=${encodeURIComponent(projectId)}`,
    ),
  createCharacterOutfit: (assetId: string, projectId: string, name: string) =>
    request<CharacterOutfit>(
      `/assets/${assetId}/outfits?project_id=${encodeURIComponent(projectId)}`,
      {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ name }),
      },
    ),
  listCharacterOutfitVersions: (outfitId: string, projectId: string) =>
    request<CharacterOutfitVersion[]>(
      `/character-outfits/${outfitId}/versions?project_id=${encodeURIComponent(projectId)}`,
    ),
  createCharacterOutfitVersion: (
    outfitId: string,
    projectId: string,
    payload: Record<string, unknown>,
  ) =>
    request<CharacterOutfitVersion>(
      `/character-outfits/${outfitId}/versions?project_id=${encodeURIComponent(projectId)}`,
      {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify(payload),
      },
    ),
  activateCharacterOutfitVersion: (
    versionId: string,
    projectId: string,
    baseRevision: number,
    expectedCurrentVersionId: string | null,
  ) =>
    request<CharacterOutfitVersion>(
      `/character-outfit-versions/${versionId}/activate?project_id=${encodeURIComponent(projectId)}`,
      {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({
          base_revision: baseRevision,
          expected_current_version_id: expectedCurrentVersionId,
        }),
      },
    ),
  listCharacterStateOutfits: (stateVersionId: string, projectId: string) =>
    request<CharacterStateOutfitLink[]>(
      `/character-state-versions/${stateVersionId}/outfits?project_id=${encodeURIComponent(projectId)}`,
    ),
  linkCharacterStateOutfit: (stateVersionId: string, projectId: string, outfitVersionId: string) =>
    request<CharacterStateOutfitLink>(
      `/character-state-versions/${stateVersionId}/outfits?project_id=${encodeURIComponent(projectId)}`,
      {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({
          character_outfit_version_id: outfitVersionId,
          role: "PRIMARY",
          ordinal: 0,
        }),
      },
    ),

  listMedia: (projectId: string, mediaKind?: MediaKind) =>
    request<ListResponse<MediaAsset>>(
      `/projects/${projectId}/media${mediaKind ? `?media_kind=${mediaKind}` : ""}`,
    ),
  uploadMedia: (projectId: string, form: FormData) =>
    request<MediaAsset>(`/projects/${projectId}/media`, {
      method: "POST",
      body: form,
      timeoutMs: 60_000,
    }),
  updateMedia: (
    mediaId: string,
    payload: Partial<Pick<MediaAsset, "display_name" | "description">>,
  ) =>
    request<MediaAsset>(`/media/${mediaId}`, {
      method: "PATCH",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify(payload),
    }),
  deleteMedia: (mediaId: string) => request<void>(`/media/${mediaId}`, { method: "DELETE" }),
};

export function isAssetStatus(value: string): value is AssetStatus {
  return value === "draft" || value === "active" || value === "archived";
}
