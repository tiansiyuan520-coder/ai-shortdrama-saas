import { request } from "../../shared/api/client";
import type {
  ArtifactDependency,
  ArtifactStable,
  ArtifactVersion,
  ContinuityEvent,
  ContinuityIssue,
  PromptVersion,
  ReviewDecision,
  StablePrompt,
  VersionLock,
} from "./types";

const json = (method: string, payload: unknown) => ({
  method,
  headers: { "Content-Type": "application/json" },
  body: JSON.stringify(payload),
});

const projectPath = (projectId: string, suffix: string) => `/projects/${projectId}/${suffix}`;

export const governanceApi = {
  listPrompts: (projectId: string) => request<StablePrompt[]>(projectPath(projectId, "prompts")),
  createPrompt: (projectId: string, payload: Record<string, unknown>) =>
    request<StablePrompt>(projectPath(projectId, "prompts"), json("POST", payload)),
  listPromptVersions: (projectId: string, promptId: string) =>
    request<PromptVersion[]>(
      `/prompts/${promptId}/versions?project_id=${encodeURIComponent(projectId)}`,
    ),
  createPromptVersion: (projectId: string, promptId: string, payload: Record<string, unknown>) =>
    request<PromptVersion>(
      `/prompts/${promptId}/versions?project_id=${encodeURIComponent(projectId)}`,
      json("POST", payload),
    ),
  activatePromptVersion: (
    projectId: string,
    promptId: string,
    versionId: string,
    revision: number,
    currentVersionId: string | null,
  ) =>
    request<PromptVersion>(
      `/prompts/${promptId}/versions/${versionId}/activate?project_id=${encodeURIComponent(projectId)}`,
      json("POST", {
        base_revision: revision,
        expected_current_version_id: currentVersionId,
      }),
    ),
  listReviews: (projectId: string) => request<ReviewDecision[]>(projectPath(projectId, "reviews")),
  createReview: (projectId: string, payload: Record<string, unknown>) =>
    request<ReviewDecision>(projectPath(projectId, "reviews"), json("POST", payload)),
  lockReview: (projectId: string, reviewId: string, lockedBy: string, reason: string) =>
    request<VersionLock>(
      `/reviews/${reviewId}/lock?project_id=${encodeURIComponent(projectId)}`,
      json("POST", { locked_by: lockedBy, reason }),
    ),
  listLocks: (projectId: string) => request<VersionLock[]>(projectPath(projectId, "version-locks")),
  releaseLock: (projectId: string, lockId: string, lockedBy: string, reason: string) =>
    request<VersionLock>(
      `/version-locks/${lockId}/release?project_id=${encodeURIComponent(projectId)}`,
      json("POST", { locked_by: lockedBy, reason }),
    ),
  listIssues: (projectId: string) =>
    request<ContinuityIssue[]>(projectPath(projectId, "continuity-issues")),
  createIssue: (projectId: string, payload: Record<string, unknown>) =>
    request<ContinuityIssue>(projectPath(projectId, "continuity-issues"), json("POST", payload)),
  listIssueEvents: (projectId: string, issueId: string) =>
    request<ContinuityEvent[]>(
      `/continuity-issues/${issueId}/events?project_id=${encodeURIComponent(projectId)}`,
    ),
  changeIssueStatus: (projectId: string, issueId: string, payload: Record<string, unknown>) =>
    request<ContinuityIssue>(
      `/continuity-issues/${issueId}/status?project_id=${encodeURIComponent(projectId)}`,
      json("POST", payload),
    ),
  listArtifacts: (projectId: string) =>
    request<ArtifactStable[]>(projectPath(projectId, "artifacts")),
  createArtifact: (projectId: string, payload: Record<string, unknown>) =>
    request<ArtifactStable>(projectPath(projectId, "artifacts"), json("POST", payload)),
  listArtifactVersions: (projectId: string, artifactId: string) =>
    request<ArtifactVersion[]>(
      `/artifacts/${artifactId}/versions?project_id=${encodeURIComponent(projectId)}`,
    ),
  createArtifactVersion: (
    projectId: string,
    artifactId: string,
    payload: Record<string, unknown>,
  ) =>
    request<ArtifactVersion>(
      `/artifacts/${artifactId}/versions?project_id=${encodeURIComponent(projectId)}`,
      json("POST", payload),
    ),
  activateArtifactVersion: (
    projectId: string,
    artifactId: string,
    versionId: string,
    revision: number,
    currentVersionId: string | null,
  ) =>
    request<ArtifactVersion>(
      `/artifacts/${artifactId}/versions/${versionId}/activate?project_id=${encodeURIComponent(projectId)}`,
      json("POST", {
        base_revision: revision,
        expected_current_version_id: currentVersionId,
      }),
    ),
  listDependencies: (projectId: string, versionId: string) =>
    request<ArtifactDependency[]>(
      `/artifact-versions/${versionId}/dependencies?project_id=${encodeURIComponent(projectId)}`,
    ),
  createDependency: (projectId: string, payload: Record<string, unknown>) =>
    request<ArtifactDependency>(
      projectPath(projectId, "artifact-dependency-edges"),
      json("POST", payload),
    ),
  triggerStale: (projectId: string, payload: Record<string, unknown>) =>
    request<ArtifactStable[]>(projectPath(projectId, "stale-propagation"), json("POST", payload)),
  recalculateArtifact: (projectId: string, artifactId: string, actorRef: string) =>
    request<ArtifactStable>(
      `/artifacts/${artifactId}/recalculate?project_id=${encodeURIComponent(projectId)}`,
      json("POST", { actor_ref: actorRef }),
    ),
};
