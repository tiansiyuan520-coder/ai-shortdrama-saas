import { request } from "../../shared/api/client";

export type ConversionPreview = {
  project_id: string;
  current_type: string;
  target_type: string;
  profile_revision: number;
  counts: Record<string, number>;
  blocked: boolean;
  blockers: string[];
  warnings: string[];
  preview_digest: string;
};

export type ParseDraft = {
  id: string;
  episode_id: string;
  script_revision_no: number;
  status: string;
  payload: Record<string, unknown>;
  model_name: string;
  input_tokens: number;
  output_tokens: number;
  duration_ms: number;
  confirmed_version_id: string | null;
  created_at: string;
};

export type ContinuityDraft = {
  id: string;
  episode_id: string;
  status: string;
  findings: Array<Record<string, unknown>>;
  model_name: string;
  input_tokens: number;
  output_tokens: number;
  duration_ms: number;
  created_at: string;
};

function key(prefix: string): string {
  return `${prefix}-${crypto.randomUUID()}`;
}

export const completenessApi = {
  previewConversion: (projectId: string, targetType: string) =>
    request<ConversionPreview>(
      `/projects/${projectId}/production-type-conversion-preview?target_type=${encodeURIComponent(targetType)}`,
    ),
  applyConversion: (projectId: string, preview: ConversionPreview, expectedType: string) =>
    request(`/projects/${projectId}/production-type-conversion`, {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({
        target_type: preview.target_type,
        base_revision: preview.profile_revision,
        expected_current_type: expectedType,
        preview_digest: preview.preview_digest,
        confirm: true,
      }),
    }),
  listParseDrafts: (projectId: string) =>
    request<ParseDraft[]>(`/projects/${projectId}/script-parse-drafts`),
  generateParseDraft: (projectId: string, episodeId: string) =>
    request<ParseDraft>(`/projects/${projectId}/script-parse-drafts/generate`, {
      method: "POST",
      headers: {
        "Content-Type": "application/json",
        "Idempotency-Key": key("parse"),
      },
      body: JSON.stringify({ episode_id: episodeId }),
      timeoutMs: 120_000,
    }),
  confirmParseDraft: (
    projectId: string,
    draftId: string,
    baseRevision: number,
    expectedCurrentVersionId: string | null,
  ) =>
    request(`/projects/${projectId}/script-parse-drafts/${draftId}/confirm`, {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({
        base_revision: baseRevision,
        expected_current_version_id: expectedCurrentVersionId,
      }),
    }),
  listContinuityDrafts: (projectId: string) =>
    request<ContinuityDraft[]>(`/projects/${projectId}/continuity-scan-drafts`),
  generateContinuityDraft: (projectId: string, episodeId: string) =>
    request<ContinuityDraft>(
      `/projects/${projectId}/continuity-scan-drafts/generate?episode_id=${encodeURIComponent(episodeId)}`,
      {
        method: "POST",
        headers: { "Idempotency-Key": key("continuity") },
        timeoutMs: 120_000,
      },
    ),
  confirmContinuityDraft: (projectId: string, draftId: string, selectedIndexes: number[]) =>
    request(`/projects/${projectId}/continuity-scan-drafts/${draftId}/confirm`, {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ selected_indexes: selectedIndexes }),
    }),
};
