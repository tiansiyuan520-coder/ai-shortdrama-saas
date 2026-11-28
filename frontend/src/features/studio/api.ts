import { request } from "../../shared/api/client";
import type {
  AssetInput,
  AssetStatus,
  AssetType,
  Episode,
  EpisodeAssetLink,
  EpisodeMediaLink,
  EpisodeStatus,
  ListResponse,
  MediaAsset,
  MediaKind,
  Project,
  ProjectInput,
  Script,
  ScriptRevision,
  ScriptStatus,
  StudioAsset,
} from "./types";

export const studioApi = {
  listProjects: () => request<ListResponse<Project>>("/projects"),
  createProject: (payload: ProjectInput) =>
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
