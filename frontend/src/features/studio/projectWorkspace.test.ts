import { describe, expect, it } from "vitest";

import { routeForWorkspace, workspaceModeForRoute, workingObjectUpdate } from "./projectWorkspace";

describe("project workspace routing", () => {
  it("maps one route to each working workspace while overview preserves the last mode", () => {
    expect(workspaceModeForRoute("project-detail")).toBeNull();
    expect(workspaceModeForRoute("project-director")).toBe("AI_DIRECTOR");
    expect(workspaceModeForRoute("project-workbench")).toBe("STANDARD_WORKBENCH");
    expect(workspaceModeForRoute("project-story")).toBe("STANDARD_WORKBENCH");
    expect(workspaceModeForRoute("project-workflows")).toBe("CANVAS");
  });

  it("routes back to the workspace entry", () => {
    expect(routeForWorkspace("OVERVIEW")).toBe("project-detail");
    expect(routeForWorkspace("AI_DIRECTOR")).toBe("project-director");
    expect(routeForWorkspace("STANDARD_WORKBENCH")).toBe("project-workbench");
    expect(routeForWorkspace("CANVAS")).toBe("project-workflows");
  });

  it("extracts current business objects from real route parameters", () => {
    expect(
      workingObjectUpdate({
        name: "project-workflow-editor",
        params: { projectId: "project-1", workflowId: "workflow-1" },
        query: { episodeId: "episode-1", shotId: "shot-1" },
      }),
    ).toEqual({
      current_episode_id: "episode-1",
      current_shot_id: "shot-1",
      current_workflow_id: "workflow-1",
    });
  });
});
