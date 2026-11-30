import { API_BASE_URL, ApiError, request } from "../../shared/api/client";
import type {
  CanvasTaskProjection,
  ProductionTask,
  ProductionTaskAttempt,
  ProductionTaskBlocker,
  ProductionTaskCheckpoint,
  ProductionTaskCreateInput,
  ProductionTaskDependency,
  ProductionTaskEvent,
  ProductionTaskList,
  ProductionTaskStatus,
} from "./types";

type ListTaskOptions = {
  status?: ProductionTaskStatus | "";
  taskType?: string;
  targetType?: string;
};

type TaskEventStreamPayload = {
  event: ProductionTaskEvent;
  rawEventType: string;
};

function taskQuery(projectId: string): string {
  return `project_id=${encodeURIComponent(projectId)}`;
}

function parseEventBlock(block: string): TaskEventStreamPayload | null {
  let id = "";
  let eventType = "message";
  const dataLines: string[] = [];
  for (const line of block.split(/\r?\n/)) {
    if (line.startsWith("id:")) id = line.slice(3).trim();
    else if (line.startsWith("event:")) eventType = line.slice(6).trim();
    else if (line.startsWith("data:")) dataLines.push(line.slice(5).trimStart());
  }
  if (!dataLines.length) return null;
  const event = JSON.parse(dataLines.join("\n")) as ProductionTaskEvent;
  if (id) event.seq = Number(id);
  return { event, rawEventType: eventType };
}

export const tasksApi = {
  listTasks: (projectId: string, options: ListTaskOptions = {}) => {
    const query = new URLSearchParams({ limit: "200" });
    if (options.status) query.set("status", options.status);
    if (options.taskType) query.set("task_type", options.taskType);
    if (options.targetType) query.set("target_type", options.targetType);
    return request<ProductionTaskList>(
      `/projects/${encodeURIComponent(projectId)}/production-tasks?${query.toString()}`,
    );
  },
  createTask: (projectId: string, payload: ProductionTaskCreateInput, idempotencyKey: string) =>
    request<ProductionTask>(`/projects/${encodeURIComponent(projectId)}/production-tasks`, {
      method: "POST",
      headers: {
        "Content-Type": "application/json",
        "Idempotency-Key": idempotencyKey,
      },
      body: JSON.stringify(payload),
    }),
  getTask: (projectId: string, taskId: string) =>
    request<ProductionTask>(
      `/production-tasks/${encodeURIComponent(taskId)}?${taskQuery(projectId)}`,
    ),
  cancelTask: (projectId: string, taskId: string) =>
    request<ProductionTask>(
      `/production-tasks/${encodeURIComponent(taskId)}/cancel?${taskQuery(projectId)}`,
      { method: "POST" },
    ),
  retryTask: (projectId: string, taskId: string) =>
    request<ProductionTask>(
      `/production-tasks/${encodeURIComponent(taskId)}/retry?${taskQuery(projectId)}`,
      {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: "{}",
      },
    ),
  requeueTask: (projectId: string, taskId: string, actorRef: string, reason: string) =>
    request<ProductionTask>(
      `/production-tasks/${encodeURIComponent(taskId)}/requeue?${taskQuery(projectId)}`,
      {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ actor_ref: actorRef, reason }),
      },
    ),
  releaseBlocker: (projectId: string, blockerId: string, actorRef: string, reason: string) =>
    request<ProductionTaskBlocker>(
      `/production-task-blockers/${encodeURIComponent(blockerId)}/release?${taskQuery(projectId)}`,
      {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ actor_ref: actorRef, reason }),
      },
    ),
  listAttempts: (projectId: string, taskId: string) =>
    request<ProductionTaskAttempt[]>(
      `/production-tasks/${encodeURIComponent(taskId)}/attempts?${taskQuery(projectId)}`,
    ),
  listEvents: (projectId: string, taskId: string, afterSeq = 0) =>
    request<ProductionTaskEvent[]>(
      `/production-tasks/${encodeURIComponent(taskId)}/events?${taskQuery(projectId)}&after_seq=${afterSeq}`,
    ),
  listCheckpoints: (projectId: string, taskId: string) =>
    request<ProductionTaskCheckpoint[]>(
      `/production-tasks/${encodeURIComponent(taskId)}/checkpoints?${taskQuery(projectId)}`,
    ),
  listDependencies: (projectId: string, taskId: string) =>
    request<ProductionTaskDependency[]>(
      `/production-tasks/${encodeURIComponent(taskId)}/dependencies?${taskQuery(projectId)}`,
    ),
  addDependency: (
    projectId: string,
    taskId: string,
    dependsOnTaskId: string,
    dependencyType: ProductionTaskDependency["dependency_type"],
  ) =>
    request<ProductionTaskDependency>(
      `/production-tasks/${encodeURIComponent(taskId)}/dependencies?${taskQuery(projectId)}`,
      {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({
          depends_on_task_id: dependsOnTaskId,
          dependency_type: dependencyType,
          required: true,
        }),
      },
    ),
  listBlockers: (projectId: string, taskId: string) =>
    request<ProductionTaskBlocker[]>(
      `/production-tasks/${encodeURIComponent(taskId)}/blockers?${taskQuery(projectId)}`,
    ),
  getCanvasProjection: (projectId: string, workflowId: string) =>
    request<{ items: CanvasTaskProjection[]; total: number }>(
      `/workflows/${encodeURIComponent(workflowId)}/production-task-projection?${taskQuery(projectId)}`,
    ),
};

export async function streamTaskEvents(
  projectId: string,
  taskId: string,
  afterSeq: number,
  signal: AbortSignal,
  onEvent: (event: ProductionTaskEvent) => void,
  onConnected?: () => void,
): Promise<void> {
  const response = await fetch(
    `${API_BASE_URL}/production-tasks/${encodeURIComponent(taskId)}/events/stream?${taskQuery(projectId)}`,
    {
      headers: {
        Accept: "text/event-stream",
        "Last-Event-ID": String(afterSeq),
      },
      signal,
    },
  );
  if (!response.ok) {
    let message = `SSE 请求失败（HTTP ${response.status}）`;
    try {
      const body = (await response.json()) as { error?: { message?: string } };
      message = body.error?.message ?? message;
    } catch {
      // Keep the stable transport error when the body is not JSON.
    }
    throw new ApiError(response.status, message);
  }
  if (!response.body) throw new ApiError(500, "SSE 响应没有可读取的事件流");
  onConnected?.();

  const reader = response.body.getReader();
  const decoder = new TextDecoder();
  let buffer = "";
  while (true) {
    const { done, value } = await reader.read();
    if (done) break;
    buffer += decoder.decode(value, { stream: true });
    const blocks = buffer.split(/\r?\n\r?\n/);
    buffer = blocks.pop() ?? "";
    for (const block of blocks) {
      const payload = parseEventBlock(block);
      if (payload) onEvent(payload.event);
    }
  }
}
