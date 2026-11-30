import { request } from "../../shared/api/client";
import type {
  ProjectStyleSelection,
  StyleCatalogItem,
  StyleCatalogQuery,
  StyleCatalogResponse,
} from "./types";

function catalogQuery(params: StyleCatalogQuery) {
  const query = new URLSearchParams();
  if (params.production_type) query.set("production_type", params.production_type);
  if (params.genre) query.set("genre", params.genre);
  if (params.tag) query.set("tag", params.tag);
  if (params.q) query.set("q", params.q);
  const value = query.toString();
  return value ? `?${value}` : "";
}

export const styleCatalogApi = {
  listCatalog: (params: StyleCatalogQuery) =>
    request<StyleCatalogResponse>(`/style-catalog${catalogQuery(params)}`),
  getStyle: (styleId: string) => request<StyleCatalogItem>(`/style-catalog/${styleId}`),
  getProjectSelection: (projectId: string) =>
    request<ProjectStyleSelection | null>(`/projects/${projectId}/style-selection`),
  updateProjectSelection: (projectId: string, styleId: string, genreKey: string) =>
    request<ProjectStyleSelection>(`/projects/${projectId}/style-selection`, {
      method: "PUT",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ style_id: styleId, genre_key: genreKey }),
    }),
};
