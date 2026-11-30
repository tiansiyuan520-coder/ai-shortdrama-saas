import { request } from "../../shared/api/client";
import type {
  ImageGenerationJob,
  ImageModelList,
  ImageProviderCapabilities,
  MediaGenerationAttempt,
  MediaGenerationEvent,
  MediaGenerationOutput,
  MediaProviderUsage,
  VideoCapabilities,
  VideoGenerationJob,
  VideoModelList,
} from "./types";

const projectQuery = (projectId: string) => `project_id=${encodeURIComponent(projectId)}`;

export const mediaGenerationApi = {
  listModels: (projectId: string) =>
    request<ImageModelList>(`/projects/${encodeURIComponent(projectId)}/media/image-models`),
  capabilities: (projectId: string) =>
    request<ImageProviderCapabilities>(
      `/projects/${encodeURIComponent(projectId)}/media/image-provider`,
    ),
  listVideoModels: (projectId: string) =>
    request<VideoModelList>(`/projects/${encodeURIComponent(projectId)}/media/video-models`),
  videoCapabilities: (projectId: string) =>
    request<VideoCapabilities>(
      `/projects/${encodeURIComponent(projectId)}/media/video-capabilities`,
    ),
  listJobs: (projectId: string) =>
    request<{ items: ImageGenerationJob[]; total: number }>(
      `/projects/${encodeURIComponent(projectId)}/media/image-jobs?limit=100`,
    ),
  createJob: (projectId: string, payload: Record<string, unknown>, idempotencyKey: string) =>
    request<ImageGenerationJob>(`/projects/${encodeURIComponent(projectId)}/media/image-jobs`, {
      method: "POST",
      headers: {
        "Content-Type": "application/json",
        "Idempotency-Key": idempotencyKey,
      },
      body: JSON.stringify(payload),
      timeoutMs: 15_000,
    }),
  getJob: (projectId: string, jobId: string) =>
    request<ImageGenerationJob>(
      `/media/image-jobs/${encodeURIComponent(jobId)}?${projectQuery(projectId)}`,
    ),
  listAttempts: (projectId: string, jobId: string) =>
    request<MediaGenerationAttempt[]>(
      `/media/image-jobs/${encodeURIComponent(jobId)}/attempts?${projectQuery(projectId)}`,
    ),
  listEvents: (projectId: string, jobId: string) =>
    request<MediaGenerationEvent[]>(
      `/media/image-jobs/${encodeURIComponent(jobId)}/events?${projectQuery(projectId)}`,
    ),
  listOutputs: (projectId: string, jobId: string) =>
    request<MediaGenerationOutput[]>(
      `/media/image-jobs/${encodeURIComponent(jobId)}/outputs?${projectQuery(projectId)}`,
    ),
  listUsage: (projectId: string, jobId: string) =>
    request<MediaProviderUsage[]>(
      `/media/image-jobs/${encodeURIComponent(jobId)}/usage?${projectQuery(projectId)}`,
    ),
  cancel: (projectId: string, jobId: string) =>
    request<ImageGenerationJob>(
      `/media/image-jobs/${encodeURIComponent(jobId)}/cancel?${projectQuery(projectId)}`,
      { method: "POST" },
    ),
  retry: (projectId: string, jobId: string, reason: string) =>
    request<ImageGenerationJob>(
      `/media/image-jobs/${encodeURIComponent(jobId)}/retry?${projectQuery(projectId)}`,
      {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ reason }),
      },
    ),
  retryDownload: (projectId: string, jobId: string, reason: string) =>
    request<ImageGenerationJob>(
      `/media/image-jobs/${encodeURIComponent(jobId)}/retry-download?${projectQuery(projectId)}`,
      {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ reason }),
      },
    ),
  listVideoJobs: (projectId: string) =>
    request<{ items: VideoGenerationJob[]; total: number }>(
      `/projects/${encodeURIComponent(projectId)}/media/video-jobs?limit=100`,
    ),
  createVideoJob: (projectId: string, payload: Record<string, unknown>, idempotencyKey: string) =>
    request<VideoGenerationJob>(`/projects/${encodeURIComponent(projectId)}/media/video-jobs`, {
      method: "POST",
      headers: {
        "Content-Type": "application/json",
        "Idempotency-Key": idempotencyKey,
      },
      body: JSON.stringify(payload),
      timeoutMs: 15_000,
    }),
  getVideoJob: (projectId: string, jobId: string) =>
    request<VideoGenerationJob>(
      `/media/video-jobs/${encodeURIComponent(jobId)}?${projectQuery(projectId)}`,
    ),
  listVideoAttempts: (projectId: string, jobId: string) =>
    request<MediaGenerationAttempt[]>(
      `/media/video-jobs/${encodeURIComponent(jobId)}/attempts?${projectQuery(projectId)}`,
    ),
  listVideoEvents: (projectId: string, jobId: string) =>
    request<MediaGenerationEvent[]>(
      `/media/video-jobs/${encodeURIComponent(jobId)}/events?${projectQuery(projectId)}`,
    ),
  listVideoOutputs: (projectId: string, jobId: string) =>
    request<MediaGenerationOutput[]>(
      `/media/video-jobs/${encodeURIComponent(jobId)}/outputs?${projectQuery(projectId)}`,
    ),
  listVideoUsage: (projectId: string, jobId: string) =>
    request<MediaProviderUsage[]>(
      `/media/video-jobs/${encodeURIComponent(jobId)}/usage?${projectQuery(projectId)}`,
    ),
  cancelVideo: (projectId: string, jobId: string) =>
    request<VideoGenerationJob>(
      `/media/video-jobs/${encodeURIComponent(jobId)}/cancel?${projectQuery(projectId)}`,
      { method: "POST" },
    ),
  retryVideo: (projectId: string, jobId: string, reason: string) =>
    request<VideoGenerationJob>(
      `/media/video-jobs/${encodeURIComponent(jobId)}/retry?${projectQuery(projectId)}`,
      {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ reason }),
      },
    ),
};
