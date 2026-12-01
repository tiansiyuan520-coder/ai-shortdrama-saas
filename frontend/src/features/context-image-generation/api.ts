import { request } from "../../shared/api/client";
import type {
  CandidateAdoptionRole,
  ContextImageCapability,
  ContextImageJob,
  ContextImageJobList,
  ContextImagePurpose,
  ContextImageQuality,
  ContextImageReferenceInput,
  ContextImageTargetType,
  MediaCandidateAdoption,
  MediaCandidateAdoptionList,
} from "./types";

export type CreateContextImageJobInput = {
  target_type: ContextImageTargetType;
  target_id: string;
  target_version_id: string;
  purpose: ContextImagePurpose;
  goal: string;
  negative_prompt?: string;
  width: number;
  height: number;
  count: number;
  quality: ContextImageQuality;
  output_format: "png" | "jpeg" | "webp";
  model_id: string | null;
  seed?: number | null;
  priority?: number;
  references: ContextImageReferenceInput[];
};

export const contextImageGenerationApi = {
  capability: (projectId: string) =>
    request<ContextImageCapability>(
      `/projects/${encodeURIComponent(projectId)}/media/context-image-generation/capability`,
    ),

  listJobs: (
    projectId: string,
    filter?: { targetType?: ContextImageTargetType; targetId?: string },
  ) => {
    const params = new URLSearchParams({ limit: "50" });
    if (filter?.targetType) params.set("target_type", filter.targetType);
    if (filter?.targetId) params.set("target_id", filter.targetId);
    return request<ContextImageJobList>(
      `/projects/${encodeURIComponent(projectId)}/media/context-image-generation/jobs?${params.toString()}`,
    );
  },

  getJob: (projectId: string, jobId: string) =>
    request<ContextImageJob>(
      `/projects/${encodeURIComponent(projectId)}/media/context-image-generation/jobs/${encodeURIComponent(jobId)}`,
    ),

  createJob: (projectId: string, payload: CreateContextImageJobInput, idempotencyKey: string) =>
    request<ContextImageJob>(
      `/projects/${encodeURIComponent(projectId)}/media/context-image-generation/jobs`,
      {
        method: "POST",
        headers: {
          "Content-Type": "application/json",
          "Idempotency-Key": idempotencyKey,
        },
        body: JSON.stringify(payload),
        timeoutMs: 20_000,
      },
    ),

  adoptCandidate: (
    projectId: string,
    jobId: string,
    outputId: string,
    payload: {
      adoption_role: CandidateAdoptionRole;
      expected_target_version_id: string;
      note?: string;
    },
    idempotencyKey: string,
  ) =>
    request<MediaCandidateAdoption>(
      `/projects/${encodeURIComponent(projectId)}/media/context-image-generation/jobs/${encodeURIComponent(jobId)}/outputs/${encodeURIComponent(outputId)}/adopt`,
      {
        method: "POST",
        headers: {
          "Content-Type": "application/json",
          "Idempotency-Key": idempotencyKey,
        },
        body: JSON.stringify(payload),
        timeoutMs: 15_000,
      },
    ),

  rejectCandidate: (
    projectId: string,
    jobId: string,
    outputId: string,
    payload: {
      adoption_role: CandidateAdoptionRole;
      reason?: string;
    },
    idempotencyKey: string,
  ) =>
    request<MediaCandidateAdoption>(
      `/projects/${encodeURIComponent(projectId)}/media/context-image-generation/jobs/${encodeURIComponent(jobId)}/outputs/${encodeURIComponent(outputId)}/reject`,
      {
        method: "POST",
        headers: {
          "Content-Type": "application/json",
          "Idempotency-Key": idempotencyKey,
        },
        body: JSON.stringify(payload),
        timeoutMs: 15_000,
      },
    ),

  listAdoptions: (
    projectId: string,
    filter?: {
      targetType?: ContextImageTargetType;
      targetId?: string;
      jobId?: string;
      status?: "ADOPTED" | "REJECTED";
    },
  ) => {
    const params = new URLSearchParams();
    if (filter?.targetType) params.set("target_type", filter.targetType);
    if (filter?.targetId) params.set("target_id", filter.targetId);
    if (filter?.jobId) params.set("job_id", filter.jobId);
    if (filter?.status) params.set("status", filter.status);
    const qs = params.toString();
    return request<MediaCandidateAdoptionList>(
      `/projects/${encodeURIComponent(projectId)}/media/context-image-generation/adoptions${qs ? `?${qs}` : ""}`,
    );
  },

  newIdempotencyKey: (prefix = "ctx-img") => {
    const random =
      typeof crypto !== "undefined" && typeof crypto.randomUUID === "function"
        ? crypto.randomUUID()
        : `${Date.now()}-${Math.random().toString(36).slice(2, 10)}`;
    return `${prefix}-${random}`.slice(0, 120);
  },
};
