import { request } from "../../shared/api/client";
import type {
  ProfessionalKind,
  ProfessionalStable,
  ProfessionalVersion,
  StyleBible,
} from "./types";

type KindRoute = {
  list: string;
  detail: (id: string) => string;
  versions: (id: string) => string;
  createVersion: (id: string) => string;
  activate: (id: string, versionId: string) => string;
};

const route = (segment: string): KindRoute => ({
  list: segment,
  detail: (id) => `${segment}/${id}`,
  versions: (id) => `${segment}/${id}/versions`,
  createVersion: (id) => `${segment}/${id}/versions`,
  activate: (id, versionId) => `${segment}/${id}/versions/${versionId}/activate`,
});

export const PROFESSIONAL_ROUTES: Record<ProfessionalKind, KindRoute> = {
  "live-character-profile": route("live/character-profiles"),
  wardrobe: route("live/wardrobes"),
  "live-scene-profile": route("live/scene-profiles"),
  "camera-setup": route("live/camera-setups"),
  "performance-note": route("live/performance-notes"),
  "anime-character-design": route("anime/character-designs"),
  expression: route("anime/expressions"),
  pose: route("anime/poses"),
  action: route("anime/actions"),
  "anime-costume-design": route("anime/costume-designs"),
  "anime-scene-design": route("anime/scene-designs"),
  "anime-prop-design": route("anime/prop-designs"),
  timeline: route("anime/timelines"),
  "motion-panel": route("motion-comic/panels"),
};

function projectPath(projectId: string, suffix: string): string {
  return `/projects/${projectId}/professional/${suffix}`;
}

export const professionalApi = {
  listStables: (projectId: string, kind: ProfessionalKind) =>
    request<ProfessionalStable[]>(projectPath(projectId, PROFESSIONAL_ROUTES[kind].list)),

  createStable: (projectId: string, kind: ProfessionalKind, payload: Record<string, unknown>) =>
    request<ProfessionalStable>(projectPath(projectId, PROFESSIONAL_ROUTES[kind].list), {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify(payload),
    }),

  archiveStable: (projectId: string, kind: ProfessionalKind, stableId: string) =>
    request<void>(projectPath(projectId, PROFESSIONAL_ROUTES[kind].detail(stableId)), {
      method: "DELETE",
    }),

  listVersions: (projectId: string, kind: ProfessionalKind, stableId: string) =>
    request<ProfessionalVersion[]>(
      projectPath(projectId, PROFESSIONAL_ROUTES[kind].versions(stableId)),
    ),

  createVersion: (
    projectId: string,
    kind: ProfessionalKind,
    stableId: string,
    payload: Record<string, unknown>,
  ) =>
    request<ProfessionalVersion>(
      projectPath(projectId, PROFESSIONAL_ROUTES[kind].createVersion(stableId)),
      {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify(payload),
      },
    ),

  activateVersion: (
    projectId: string,
    kind: ProfessionalKind,
    stableId: string,
    versionId: string,
    revision: number,
    currentVersionId: string | null,
  ) =>
    request<ProfessionalVersion>(
      projectPath(projectId, PROFESSIONAL_ROUTES[kind].activate(stableId, versionId)),
      {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({
          base_revision: revision,
          expected_current_version_id: currentVersionId,
        }),
      },
    ),

  getStyleBible: (projectId: string) =>
    request<StyleBible | null>(projectPath(projectId, "anime/style-bible")),

  createStyleBible: (projectId: string) =>
    request<StyleBible>(projectPath(projectId, "anime/style-bible"), { method: "POST" }),

  listStyleVersions: (projectId: string) =>
    request<ProfessionalVersion[]>(projectPath(projectId, "anime/style-bible/versions")),

  createStyleVersion: (projectId: string, payload: Record<string, unknown>) =>
    request<ProfessionalVersion>(projectPath(projectId, "anime/style-bible/versions"), {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify(payload),
    }),

  activateStyleVersion: (
    projectId: string,
    versionId: string,
    revision: number,
    currentVersionId: string | null,
  ) =>
    request<ProfessionalVersion>(
      projectPath(projectId, `anime/style-bible/versions/${versionId}/activate`),
      {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({
          base_revision: revision,
          expected_current_version_id: currentVersionId,
        }),
      },
    ),

  createModelSheet: (projectId: string, payload: Record<string, unknown>) =>
    request<ProfessionalVersion>(projectPath(projectId, "anime/model-sheets"), {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify(payload),
    }),
};
