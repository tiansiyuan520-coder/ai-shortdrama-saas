import { describe, expect, it } from "vitest";

import type { WorkbenchStage } from "./model";
import { buildWorkbenchPipelineGroups, pipelineKeyForStage } from "./pipeline";

function stage(
  key: WorkbenchStage["key"],
  state: WorkbenchStage["state"],
  tone: WorkbenchStage["tone"],
): WorkbenchStage {
  return {
    key,
    index: 1,
    label: key,
    shortLabel: key,
    description: "",
    state,
    stateLabel: state,
    tone,
    routeName: "project-workbench",
    actionLabel: "",
    facts: [],
    missing: [],
    objects: [],
    links: [],
  };
}

describe("workbench pipeline groups", () => {
  it("maps all eight detailed stages into four user-facing stations", () => {
    const groups = buildWorkbenchPipelineGroups([
      stage("story", "ready", "success"),
      stage("script", "ready", "success"),
      stage("episodes", "in_progress", "info"),
      stage("assets", "ready", "success"),
      stage("storyboard", "missing", "warning"),
      stage("generation", "missing", "warning"),
      stage("review", "missing", "warning"),
      stage("delivery", "missing", "warning"),
    ]);

    expect(groups.map((group) => group.label)).toEqual([
      "剧本分集",
      "角色场景",
      "分镜镜头",
      "审片成片",
    ]);
    expect(groups[0]).toMatchObject({
      stageKeys: ["story", "script", "episodes"],
      entryStage: "episodes",
      tone: "info",
    });
    expect(pipelineKeyForStage("generation")).toBe("storyboard");
    expect(pipelineKeyForStage("delivery")).toBe("delivery");
  });

  it("keeps completed stations calm and prioritizes real blockers", () => {
    const groups = buildWorkbenchPipelineGroups([
      stage("story", "ready", "success"),
      stage("script", "ready", "success"),
      stage("episodes", "ready", "success"),
      stage("assets", "ready", "success"),
      stage("storyboard", "failed", "danger"),
      stage("generation", "failed", "danger"),
      stage("review", "blocked", "danger"),
      stage("delivery", "missing", "warning"),
    ]);

    expect(groups[0]).toMatchObject({ complete: true, stateLabel: "已就绪" });
    expect(groups[2]).toMatchObject({ tone: "danger", stateLabel: "需要处理" });
    expect(groups[3]).toMatchObject({ tone: "danger", stateLabel: "需要处理" });
  });
});
