import { request } from "../../shared/api/client";
import { mergeCanvasPages } from "./graph";
import type {
  NodeCategory,
  NodeDefinition,
  Workflow,
  WorkflowCanvasData,
  WorkflowCanvasPage,
  WorkflowCanvasSave,
  WorkflowGenerationReferenceSyncResult,
  WorkflowIssue,
  WorkflowRestoreResult,
  WorkflowSaveResult,
  WorkflowValidation,
  WorkflowVersion,
  WorkflowVersionDetail,
} from "./types";

type ListResponse<T> = { items: T[]; total: number };

type JsonBody = {
  method: "POST";
  headers: { "Content-Type": string };
  body: string;
};

function jsonBody(payload: unknown): JsonBody {
  return {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify(payload),
  };
}

export const workflowApi = {
  listWorkflows: (projectId: string) =>
    request<ListResponse<Workflow>>(`/projects/${projectId}/workflows`),
  createWorkflow: (projectId: string, payload: { name: string; description: string }) =>
    request<Workflow>(`/projects/${projectId}/workflows`, {
      ...jsonBody(payload),
    }),
  getWorkflow: (workflowId: string) => request<Workflow>(`/workflows/${workflowId}`),
  updateWorkflow: (workflowId: string, payload: Partial<Pick<Workflow, "name" | "description">>) =>
    request<Workflow>(`/workflows/${workflowId}`, {
      method: "PATCH",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify(payload),
    }),
  deleteWorkflow: (workflowId: string) =>
    request<void>(`/workflows/${workflowId}`, { method: "DELETE" }),
  copyWorkflow: (workflowId: string, name?: string) =>
    request<Workflow>(`/workflows/${workflowId}/copy`, jsonBody({ name: name ?? null })),
  loadCanvas: async (workflowId: string): Promise<WorkflowCanvasData> => {
    const pages: WorkflowCanvasData[] = [];
    let nodeOffset = 0;
    let edgeOffset = 0;
    while (true) {
      const page = await request<WorkflowCanvasPage>(
        `/workflows/${workflowId}/canvas?node_offset=${nodeOffset}&node_limit=500&edge_offset=${edgeOffset}&edge_limit=1000`,
      );
      pages.push(page);
      nodeOffset += page.nodes.length;
      edgeOffset += page.edges.length;
      if (nodeOffset >= page.node_total && edgeOffset >= page.edge_total) break;
    }
    return mergeCanvasPages(pages);
  },
  saveCanvas: (workflowId: string, payload: WorkflowCanvasSave) =>
    request<WorkflowSaveResult>(`/workflows/${workflowId}/canvas`, {
      method: "PUT",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify(payload),
      timeoutMs: 30_000,
    }),
  syncGenerationReferences: (
    projectId: string,
    workflowId: string,
    payload: {
      source_node_id: string;
      job_ids: string[];
      base_revision?: number | null;
    },
  ) =>
    request<WorkflowGenerationReferenceSyncResult>(
      `/projects/${encodeURIComponent(projectId)}/workflows/${encodeURIComponent(workflowId)}/generation-references/sync`,
      {
        method: "POST",
        headers: {
          "Content-Type": "application/json",
          "Idempotency-Key":
            typeof crypto !== "undefined" && typeof crypto.randomUUID === "function"
              ? crypto.randomUUID()
              : `${Date.now()}-${Math.random().toString(36).slice(2, 10)}`,
        },
        body: JSON.stringify(payload),
        timeoutMs: 30_000,
      },
    ),
  listCategories: () => request<ListResponse<NodeCategory>>("/workflow-node-categories"),
  listNodeTypes: (search = "") =>
    request<ListResponse<NodeDefinition>>(
      `/workflow-node-types${search ? `?search=${encodeURIComponent(search)}` : ""}`,
    ),
  validateParameters: (nodeTypeId: string, parameters: Record<string, unknown>) =>
    request<{ valid: boolean; issues: WorkflowIssue[] }>(
      `/workflow-node-types/${encodeURIComponent(nodeTypeId)}/validate-parameters`,
      jsonBody({ parameters }),
    ),
  validateWorkflow: (workflowId: string) =>
    request<WorkflowValidation>(`/workflows/${workflowId}/validate`),
  listVersions: (workflowId: string) =>
    request<WorkflowVersion[]>(`/workflows/${workflowId}/versions`),
  createVersion: (workflowId: string, summary: string) =>
    request<WorkflowVersion>(`/workflows/${workflowId}/versions`, jsonBody({ summary })),
  getVersion: (workflowId: string, versionNo: number) =>
    request<WorkflowVersionDetail>(`/workflows/${workflowId}/versions/${versionNo}`),
  restoreVersion: (workflowId: string, versionNo: number, baseRevision: number, reason: string) =>
    request<WorkflowRestoreResult>(
      `/workflows/${workflowId}/versions/${versionNo}/restore`,
      jsonBody({ base_revision: baseRevision, reason }),
    ),
};
