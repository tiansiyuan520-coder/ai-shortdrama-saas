import { describe, expect, it } from "vitest";

import {
  PROJECT_WORKSPACE_GROUPS,
  resolveProjectWorkspaceChild,
  resolveProjectWorkspaceGroup,
} from "./projectNavigation";

describe("project workspace navigation", () => {
  it("uses exactly five first-level groups", () => {
    expect(PROJECT_WORKSPACE_GROUPS.map((group) => group.label)).toEqual([
      "概览",
      "创作",
      "资产",
      "助手",
      "高级",
    ]);
  });

  it("maps every existing project route to one group and one child", () => {
    const expected = [
      ["project-detail", "overview", null],
      ["project-story", "create", "故事"],
      ["project-scripts", "create", "剧本"],
      ["project-episodes", "create", "分集"],
      ["project-episode-outline", "create", "分集"],
      ["project-episode-script", "create", "分集"],
      ["project-storyboard", "create", "分镜"],
      ["project-completeness", "create", "解析与连续性"],
      ["project-characters", "assets", "角色"],
      ["project-scenes", "assets", "场景"],
      ["project-props", "assets", "道具"],
      ["project-media", "assets", "素材"],
      ["project-agent", "assistant", "Agent 工作室"],
      ["project-workflows", "advanced", "工作流"],
      ["project-workflow-editor", "advanced", "工作流"],
      ["project-production-review", "advanced", "制作审核"],
      ["project-production-tasks", "advanced", "制作任务"],
      ["project-exports", "advanced", "交付导出"],
      ["project-agent-admin", "advanced", "AI 运行诊断"],
    ] as const;

    for (const [routeName, groupKey, childLabel] of expected) {
      const group = resolveProjectWorkspaceGroup(routeName);
      expect(group?.key).toBe(groupKey);
      expect(resolveProjectWorkspaceChild(group, routeName)?.label ?? null).toBe(childLabel);
    }
  });

  it("does not activate a project group for unrelated or development routes", () => {
    expect(resolveProjectWorkspaceGroup("projects")).toBeNull();
    expect(resolveProjectWorkspaceGroup("canvas-lab")).toBeNull();
    expect(resolveProjectWorkspaceGroup("status")).toBeNull();
  });
});
