import { API_BASE_URL, request } from "../../shared/api/client";
import type {
  ExportInputItem,
  ExportList,
  ExportSourceList,
  ExportVerification,
  ExportVersion,
  ProductionExport,
} from "./types";

function projectQuery(projectId: string): string {
  return `project_id=${encodeURIComponent(projectId)}`;
}

export const exportsApi = {
  listSources: (projectId: string) =>
    request<ExportSourceList>(`/projects/${encodeURIComponent(projectId)}/export-sources`),
  listExports: (projectId: string) =>
    request<ExportList>(`/projects/${encodeURIComponent(projectId)}/exports`),
  createExport: (projectId: string, name: string, items: ExportInputItem[], key: string) =>
    request<ProductionExport>(`/projects/${encodeURIComponent(projectId)}/exports`, {
      method: "POST",
      headers: {
        "Content-Type": "application/json",
        "Idempotency-Key": key,
      },
      body: JSON.stringify({ name, items }),
      timeoutMs: 60_000,
    }),
  getExport: (projectId: string, exportId: string) =>
    request<ProductionExport>(
      `/exports/${encodeURIComponent(exportId)}?${projectQuery(projectId)}`,
    ),
  listVersions: (projectId: string, exportId: string) =>
    request<ExportVersion[]>(
      `/exports/${encodeURIComponent(exportId)}/versions?${projectQuery(projectId)}`,
    ),
  createVersion: (
    projectId: string,
    exportId: string,
    baseRevision: number,
    expectedCurrentVersionId: string | null,
    items: ExportInputItem[],
    key: string,
  ) =>
    request<ExportVersion>(
      `/exports/${encodeURIComponent(exportId)}/versions?${projectQuery(projectId)}`,
      {
        method: "POST",
        headers: {
          "Content-Type": "application/json",
          "Idempotency-Key": key,
        },
        body: JSON.stringify({
          base_revision: baseRevision,
          expected_current_version_id: expectedCurrentVersionId,
          items,
        }),
        timeoutMs: 60_000,
      },
    ),
  activateVersion: (
    projectId: string,
    exportId: string,
    versionId: string,
    baseRevision: number,
    expectedCurrentVersionId: string,
  ) =>
    request<ExportVersion>(
      `/exports/${encodeURIComponent(exportId)}/versions/${encodeURIComponent(
        versionId,
      )}/activate?${projectQuery(projectId)}`,
      {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({
          base_revision: baseRevision,
          expected_current_version_id: expectedCurrentVersionId,
        }),
      },
    ),
  verify: (projectId: string, exportId: string, versionId: string) =>
    request<ExportVerification>(
      `/exports/${encodeURIComponent(exportId)}/versions/${encodeURIComponent(
        versionId,
      )}/verify?${projectQuery(projectId)}`,
      { timeoutMs: 60_000 },
    ),
  manifestUrl: (projectId: string, exportId: string, versionId: string) =>
    `${API_BASE_URL}/exports/${encodeURIComponent(exportId)}/versions/${encodeURIComponent(
      versionId,
    )}/manifest?${projectQuery(projectId)}`,
  packageUrl: (projectId: string, exportId: string, versionId: string) =>
    `${API_BASE_URL}/exports/${encodeURIComponent(exportId)}/versions/${encodeURIComponent(
      versionId,
    )}/package?${projectQuery(projectId)}`,
};
