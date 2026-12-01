import { request } from "../../shared/api/client";
import type {
  TextGenerationAcceptResult,
  TextGenerationCapability,
  TextGenerationDraft,
  TextGenerationDraftList,
  TextGenerationGenerateInput,
  TextGenerationQuality,
} from "./types";

function newKey(prefix: string): string {
  const random = globalThis.crypto?.randomUUID?.() ?? `${Date.now()}-${Math.random()}`;
  return `${prefix}-${random}`.slice(0, 120);
}

function projectPath(projectId: string): string {
  return `/projects/${encodeURIComponent(projectId)}/text-generation`;
}

export const textGenerationApi = {
  newIdempotencyKey: (prefix = "text-gen") => newKey(prefix),
  capability: (projectId: string) =>
    request<TextGenerationCapability>(`${projectPath(projectId)}/capability`),
  listDrafts: (projectId: string, targetId?: string) =>
    request<TextGenerationDraftList>(
      `${projectPath(projectId)}/drafts${targetId ? `?target_id=${encodeURIComponent(targetId)}` : ""}`,
    ),
  getDraft: (projectId: string, draftId: string) =>
    request<TextGenerationDraft>(`${projectPath(projectId)}/drafts/${encodeURIComponent(draftId)}`),
  generate: (projectId: string, input: TextGenerationGenerateInput, idempotencyKey: string) =>
    request<TextGenerationDraft>(`${projectPath(projectId)}/drafts/generate`, {
      method: "POST",
      headers: {
        "Content-Type": "application/json",
        "Idempotency-Key": idempotencyKey,
      },
      body: JSON.stringify({
        task_type: input.taskType,
        target_type: input.targetType,
        target_id: input.targetId,
        goal: input.goal,
        quality: input.quality,
        source_version_id: input.sourceVersionId ?? null,
      }),
      timeoutMs: 180_000,
    }),
  regenerate: (
    projectId: string,
    draftId: string,
    input: { goal?: string; quality?: TextGenerationQuality },
  ) =>
    request<TextGenerationDraft>(
      `${projectPath(projectId)}/drafts/${encodeURIComponent(draftId)}/regenerate`,
      {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ goal: input.goal ?? null, quality: input.quality ?? null }),
        timeoutMs: 180_000,
      },
    ),
  revise: (
    projectId: string,
    draftId: string,
    structuredPayload: Record<string, unknown>,
    note: string,
  ) =>
    request<TextGenerationDraft>(
      `${projectPath(projectId)}/drafts/${encodeURIComponent(draftId)}/revise`,
      {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ structured_payload: structuredPayload, note }),
      },
    ),
  accept: (projectId: string, draftId: string, expectedRevisionNo: number) =>
    request<TextGenerationAcceptResult>(
      `${projectPath(projectId)}/drafts/${encodeURIComponent(draftId)}/accept`,
      {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ expected_revision_no: expectedRevisionNo }),
        timeoutMs: 30_000,
      },
    ),
  reject: (projectId: string, draftId: string, reason: string) =>
    request<TextGenerationDraft>(
      `${projectPath(projectId)}/drafts/${encodeURIComponent(draftId)}/reject`,
      {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ reason }),
      },
    ),
};
