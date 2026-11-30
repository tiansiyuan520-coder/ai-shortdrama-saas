import { describe, expect, it } from "vitest";

import {
  PROJECT_WORKSPACE_GROUPS,
  resolveProjectWorkspaceChild,
  resolveProjectWorkspaceGroup,
} from "./projectNavigation";

describe("project workspace navigation", () => {
  it("uses exactly four first-level creation workspaces", () => {
    expect(PROJECT_WORKSPACE_GROUPS.map((group) => group.label)).toEqual([
      "项目概览",
      "AI 导演",
      "标准制作台",
      "无限画布",
    ]);
  });

  it("maps every existing project route into one creation workspace", () => {
    const expected = [
      ["project-detail", "overview"],
      ["project-director", "director"],
      ["project-agent", "director"],
      ["project-workbench", "workbench"],
      ["project-story", "workbench"],
      ["project-scripts", "workbench"],
      ["project-episodes", "workbench"],
      ["project-episode-outline", "workbench"],
      ["project-episode-script", "workbench"],
      ["project-storyboard", "workbench"],
      ["project-completeness", "workbench"],
      ["project-media-generation", "workbench"],
      ["project-characters", "workbench"],
      ["project-scenes", "workbench"],
      ["project-props", "workbench"],
      ["project-media", "workbench"],
      ["project-professional-assets", "workbench"],
      ["project-asset-detail", "workbench"],
      ["project-production-review", "workbench"],
      ["project-production-tasks", "workbench"],
      ["project-exports", "workbench"],
      ["project-agent-admin", "workbench"],
      ["project-workflows", "canvas"],
      ["project-workflow-editor", "canvas"],
    ] as const;

    for (const [routeName, groupKey] of expected) {
      expect(resolveProjectWorkspaceGroup(routeName)?.key).toBe(groupKey);
    }
  });

  it("keeps assets, tasks and diagnostics below the standard workbench", () => {
    const workbench = resolveProjectWorkspaceGroup("project-workbench")!;
    expect(resolveProjectWorkspaceChild(workbench, "project-characters")?.label).toBe("角色");
    expect(resolveProjectWorkspaceChild(workbench, "project-production-tasks")?.label).toBe(
      "制作任务",
    );
    expect(resolveProjectWorkspaceChild(workbench, "project-agent-admin")?.label).toBe(
      "项目设置与诊断",
    );
  });

  it("calls the former workflow entry infinite canvas", () => {
    const canvas = resolveProjectWorkspaceGroup("project-workflows")!;
    expect(canvas.label).toBe("无限画布");
    expect(resolveProjectWorkspaceChild(canvas, "project-workflow-editor")?.label).toBe("全部画布");
  });

  it("does not activate a project workspace for unrelated or development routes", () => {
    expect(resolveProjectWorkspaceGroup("projects")).toBeNull();
    expect(resolveProjectWorkspaceGroup("canvas-lab")).toBeNull();
    expect(resolveProjectWorkspaceGroup("status")).toBeNull();
  });
});
