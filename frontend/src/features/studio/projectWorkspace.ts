import type { RouteLocationNormalizedLoaded } from "vue-router";

import type { WorkspaceMode } from "./types";

const WORKING_ROUTE_MODES: Record<string, WorkspaceMode> = {
  "project-director": "AI_DIRECTOR",
  "project-agent": "AI_DIRECTOR",
  "project-workbench": "STANDARD_WORKBENCH",
  "project-workflows": "CANVAS",
  "project-workflow-editor": "CANVAS",
};

const WORKING_OBJECT_KEYS = [
  ["scriptId", "current_script_id"],
  ["episodeId", "current_episode_id"],
  ["assetId", "current_asset_id"],
  ["storyboardId", "current_storyboard_id"],
  ["shotId", "current_shot_id"],
  ["workflowId", "current_workflow_id"],
] as const;

export function workspaceModeForRoute(routeName: string): WorkspaceMode | null {
  if (routeName === "project-detail") return null;
  if (WORKING_ROUTE_MODES[routeName]) return WORKING_ROUTE_MODES[routeName];
  if (routeName.startsWith("project-")) return "STANDARD_WORKBENCH";
  return null;
}

export function routeForWorkspace(workspaceMode: WorkspaceMode): string {
  if (workspaceMode === "AI_DIRECTOR") return "project-director";
  if (workspaceMode === "CANVAS") return "project-workflows";
  if (workspaceMode === "OVERVIEW") return "project-detail";
  return "project-workbench";
}

export function workingObjectUpdate(
  route: Pick<RouteLocationNormalizedLoaded, "name" | "params" | "query">,
): Record<string, string> {
  const update: Record<string, string> = {};
  for (const [queryKey, stateKey] of WORKING_OBJECT_KEYS) {
    const queryValue = route.query[queryKey];
    if (typeof queryValue === "string" && queryValue) update[stateKey] = queryValue;
  }
  if (route.name === "project-asset-detail") {
    const assetId = route.params.assetId;
    if (typeof assetId === "string" && assetId) update.current_asset_id = assetId;
  }
  if (route.name === "project-workflow-editor") {
    const workflowId = route.params.workflowId;
    if (typeof workflowId === "string" && workflowId) update.current_workflow_id = workflowId;
  }
  if (route.name === "project-episode-outline" || route.name === "project-episode-script") {
    const episodeId = route.params.episodeId;
    if (typeof episodeId === "string" && episodeId) update.current_episode_id = episodeId;
  }
  return update;
}
