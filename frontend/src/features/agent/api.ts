import { API_BASE_URL, request } from "../../shared/api/client";
import type {
  AgentApproval,
  AgentBusinessLink,
  AgentContextSelection,
  AgentMcpConnection,
  AgentMcpTest,
  AgentMessage,
  AgentProfile,
  AgentRun,
  AgentRunCanvasContextInput,
  AgentRunContextSnapshot,
  AgentRunEvent,
  AgentSession,
  AgentSessionList,
  AgentSkill,
  AgentStep,
  ToolManifest,
} from "./types";

export const agentApi = {
  listProfiles: () => request<AgentProfile[]>("/agent-profiles"),
  listSessions: (projectId: string) =>
    request<AgentSessionList>(`/projects/${projectId}/agent-sessions`),
  createSession: (
    projectId: string,
    profileSlug: string,
    title = "新对话",
    context: AgentContextSelection[] = [],
  ) =>
    request<AgentSession>(`/projects/${projectId}/agent-sessions`, {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({
        profile_slug: profileSlug,
        title,
        budget_limit_tokens: 100000,
        context,
      }),
    }),
  getSession: (sessionId: string) => request<AgentSession>(`/agent-sessions/${sessionId}`),
  listMessages: (sessionId: string) =>
    request<AgentMessage[]>(`/agent-sessions/${sessionId}/messages`),
  postMessage: (
    sessionId: string,
    content: string,
    skillIds: string[] = [],
    canvasContext?: AgentRunCanvasContextInput | null,
  ) =>
    request<{ message: AgentMessage; run: AgentRun }>(`/agent-sessions/${sessionId}/messages`, {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({
        content,
        skill_ids: skillIds,
        ...(canvasContext ? { canvas_context: canvasContext } : {}),
      }),
      timeoutMs: 15_000,
    }),
  getRunContextSnapshot: (runId: string) =>
    request<AgentRunContextSnapshot | null>(`/agent-runs/${runId}/context-snapshot`),
  listRuns: (sessionId: string) => request<AgentRun[]>(`/agent-sessions/${sessionId}/runs`),
  getRun: (runId: string) => request<AgentRun>(`/agent-runs/${runId}`),
  listSteps: (runId: string) => request<AgentStep[]>(`/agent-runs/${runId}/steps`),
  listEvents: (runId: string) => request<AgentRunEvent[]>(`/agent-runs/${runId}/events`),
  listBusinessLinks: (runId: string, projectId: string) =>
    request<AgentBusinessLink[]>(
      `/agent-runs/${runId}/business-links?project_id=${encodeURIComponent(projectId)}`,
    ),
  cancelRun: (runId: string) =>
    request<AgentRun>(`/agent-runs/${runId}/cancel`, { method: "POST" }),
  listApprovals: (projectId: string, status = "pending") =>
    request<AgentApproval[]>(
      `/agent-approvals?status=${encodeURIComponent(status)}&project_id=${encodeURIComponent(projectId)}`,
    ),
  decideApproval: (
    projectId: string,
    approvalId: string,
    decision: "approved" | "rejected",
    note = "",
  ) =>
    request<AgentApproval>(`/agent-approvals/${approvalId}/decide?project_id=${projectId}`, {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ decision, note }),
    }),
  listTools: () => request<ToolManifest[]>("/agent-tools"),
  listSkills: () => request<AgentSkill[]>("/agent-skills"),
  listMcpConnections: (projectId?: string) =>
    request<AgentMcpConnection[]>(
      `/agent-mcp-connections${projectId ? `?project_id=${encodeURIComponent(projectId)}` : ""}`,
    ),
  testMcpConnection: (connectionId: string) =>
    request<AgentMcpTest>(`/agent-mcp-connections/${connectionId}/test`, {
      method: "POST",
      timeoutMs: 30_000,
    }),
};

const STREAM_EVENT_TYPES = [
  "run.queued",
  "run.recovered",
  "run.status_changed",
  "run.completed",
  "run.failed",
  "run.cancelled",
  "step.started",
  "step.succeeded",
  "model.started",
  "model.completed",
  "tool.started",
  "tool.succeeded",
  "approval.requested",
  "approval.approved",
  "approval.rejected",
  "approval.expired",
];

export function openAgentEventStream(
  runId: string,
  onEvent: (event: AgentRunEvent) => void,
  onError: () => void,
): EventSource {
  const source = new EventSource(`${API_BASE_URL}/agent-runs/${runId}/events/stream`);
  for (const eventType of STREAM_EVENT_TYPES) {
    source.addEventListener(eventType, (event) => {
      try {
        onEvent(JSON.parse((event as MessageEvent<string>).data) as AgentRunEvent);
      } catch {
        onError();
      }
    });
  }
  source.onerror = onError;
  return source;
}
