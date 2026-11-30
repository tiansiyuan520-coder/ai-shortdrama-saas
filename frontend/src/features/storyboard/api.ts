import { request } from "../../shared/api/client";
import type { StableItem, WorkspaceItemKind } from "./types";

const paths: Record<WorkspaceItemKind, string> = {
  scene: "scenes",
  event: "story-events",
  shot: "shots",
  storyboard: "storyboards",
  sequence: "motion-comic-sequences",
};

const json = (method: string, payload: unknown) => ({
  method,
  headers: { "Content-Type": "application/json" },
  body: JSON.stringify(payload),
});

export const storyboardApi = {
  get: (projectId: string, kind: WorkspaceItemKind, id: string) =>
    request<StableItem>(`/projects/${projectId}/${paths[kind]}/${id}`),
  list: (projectId: string, episodeId: string, kind: WorkspaceItemKind) =>
    request<StableItem[]>(
      `/projects/${projectId}/${paths[kind]}?episode_id=${encodeURIComponent(episodeId)}`,
    ),
  create: (projectId: string, kind: WorkspaceItemKind, payload: Record<string, unknown>) =>
    request<StableItem>(`/projects/${projectId}/${paths[kind]}`, json("POST", payload)),
  archive: (projectId: string, kind: WorkspaceItemKind, id: string) =>
    request<void>(`/projects/${projectId}/${paths[kind]}/${id}`, { method: "DELETE" }),
  listVersions: (projectId: string, kind: WorkspaceItemKind, id: string) =>
    request<Record<string, unknown>[]>(`/projects/${projectId}/${paths[kind]}/${id}/versions`),
  createVersion: (
    projectId: string,
    kind: WorkspaceItemKind,
    id: string,
    payload: Record<string, unknown>,
  ) =>
    request<Record<string, unknown>>(
      `/projects/${projectId}/${paths[kind]}/${id}/versions`,
      json("POST", payload),
    ),
  activateVersion: (
    projectId: string,
    kind: WorkspaceItemKind,
    id: string,
    versionId: string,
    revision: number,
    currentVersionId: string | null,
  ) =>
    request<Record<string, unknown>>(
      `/projects/${projectId}/${paths[kind]}/${id}/versions/${versionId}/activate`,
      json("POST", {
        base_revision: revision,
        expected_current_version_id: currentVersionId,
      }),
    ),
  reorder: (projectId: string, episodeId: string, kind: WorkspaceItemKind, orderedIds: string[]) =>
    request<StableItem[]>(
      `/projects/${projectId}/episodes/${episodeId}/${paths[kind]}/reorder`,
      json("POST", { ordered_ids: orderedIds }),
    ),
  copyShot: (projectId: string, shotId: string) =>
    request<Record<string, unknown>>(
      `/shots/${shotId}/copy?project_id=${encodeURIComponent(projectId)}`,
      { method: "POST" },
    ),
  splitShot: (
    projectId: string,
    shotId: string,
    splitAtMs: number,
    revision: number,
    currentVersionId: string | null,
  ) =>
    request<Record<string, unknown>>(
      `/shots/${shotId}/split?project_id=${encodeURIComponent(projectId)}`,
      json("POST", {
        split_at_ms: splitAtMs,
        base_revision: revision,
        expected_current_version_id: currentVersionId,
      }),
    ),
  mergeShots: (
    projectId: string,
    shotId: string,
    targetShotId: string,
    revision: number,
    currentVersionId: string | null,
  ) =>
    request<Record<string, unknown>>(
      `/shots/${shotId}/merge?project_id=${encodeURIComponent(projectId)}`,
      json("POST", {
        target_shot_id: targetShotId,
        base_revision: revision,
        expected_current_version_id: currentVersionId,
      }),
    ),
};
