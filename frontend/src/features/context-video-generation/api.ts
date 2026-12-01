import { request } from "../../shared/api/client";
import type {
  MediaCandidateAdoption,
  MediaCandidateAdoptionList,
} from "../context-image-generation/types";
import type { VideoGenerationMode } from "../media-generation/types";
import type {
  ContextVideoCapability,
  ContextVideoJob,
  ContextVideoJobList,
  ContextVideoPurpose,
  ContextVideoTargetType,
  TargetVideoBindingList,
  VideoCandidateAdoptionRole,
} from "./types";

export type CreateContextVideoJobInput = {
  target_type: ContextVideoTargetType;
  target_id: string;
  target_version_id: string;
  purpose: ContextVideoPurpose;
  generation_mode: VideoGenerationMode;
  goal: string;
  negative_prompt?: string;
  first_frame_media_id?: string | null;
  last_frame_media_id?: string | null;
  width: number;
  height: number;
  duration_seconds: number;
  fps: number;
  audio_enabled: boolean;
  video_count: number;
  seed?: number | null;
  output_format: "mp4" | "webm";
  model_id: string | null;
  priority?: number;
};

export const contextVideoGenerationApi = {
  capability: (projectId: string) =>
    request<ContextVideoCapability>(
      `/projects/${encodeURIComponent(projectId)}/media/context-video-generation/capability`,
    ),

  listJobs: (
    projectId: string,
    filter?: { targetType?: ContextVideoTargetType; targetId?: string },
  ) => {
    const params = new URLSearchParams({ limit: "50" });
    if (filter?.targetType) params.set("target_type", filter.targetType);
    if (filter?.targetId) params.set("target_id", filter.targetId);
    return request<ContextVideoJobList>(
      `/projects/${encodeURIComponent(projectId)}/media/context-video-generation/jobs?${params.toString()}`,
    );
  },

  getJob: (projectId: string, jobId: string) =>
    request<ContextVideoJob>(
      `/projects/${encodeURIComponent(projectId)}/media/context-video-generation/jobs/${encodeURIComponent(jobId)}`,
    ),

  createJob: (projectId: string, payload: CreateContextVideoJobInput, idempotencyKey: string) =>
    request<ContextVideoJob>(
      `/projects/${encodeURIComponent(projectId)}/media/context-video-generation/jobs`,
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
      adoption_role: VideoCandidateAdoptionRole;
      expected_target_version_id: string;
      note?: string;
    },
    idempotencyKey: string,
  ) =>
    request<MediaCandidateAdoption>(
      `/projects/${encodeURIComponent(projectId)}/media/context-video-generation/jobs/${encodeURIComponent(jobId)}/outputs/${encodeURIComponent(outputId)}/adopt`,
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
      adoption_role: VideoCandidateAdoptionRole;
      reason?: string;
    },
    idempotencyKey: string,
  ) =>
    request<MediaCandidateAdoption>(
      `/projects/${encodeURIComponent(projectId)}/media/context-video-generation/jobs/${encodeURIComponent(jobId)}/outputs/${encodeURIComponent(outputId)}/reject`,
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
      targetType?: ContextVideoTargetType;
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
      `/projects/${encodeURIComponent(projectId)}/media/context-video-generation/adoptions${qs ? `?${qs}` : ""}`,
    );
  },

  listBindings: (
    projectId: string,
    filter?: { targetType?: ContextVideoTargetType; targetId?: string; activeOnly?: boolean },
  ) => {
    const params = new URLSearchParams();
    if (filter?.targetType) params.set("target_type", filter.targetType);
    if (filter?.targetId) params.set("target_id", filter.targetId);
    if (filter?.activeOnly !== undefined) params.set("active_only", String(filter.activeOnly));
    const qs = params.toString();
    return request<TargetVideoBindingList>(
      `/projects/${encodeURIComponent(projectId)}/media/context-video-generation/bindings${qs ? `?${qs}` : ""}`,
    );
  },

  newIdempotencyKey: (prefix = "ctx-vid") => {
    const random =
      typeof crypto !== "undefined" && typeof crypto.randomUUID === "function"
        ? crypto.randomUUID()
        : `${Date.now()}-${Math.random().toString(36).slice(2, 10)}`;
    return `${prefix}-${random}`.slice(0, 120);
  },
};
