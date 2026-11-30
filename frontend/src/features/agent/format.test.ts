import { describe, expect, it } from "vitest";

import {
  formatRunDuration,
  riskLevelLabel,
  runStatusLabel,
  skillBusinessLabel,
  stepTypeLabel,
  toolBusinessLabel,
} from "./format";

describe("agent business wording", () => {
  it("maps known tools to business labels and keeps unknown tools safe", () => {
    expect(toolBusinessLabel("script.create_draft")).toBe("创建剧本草稿");
    expect(toolBusinessLabel("episode.create_draft")).toBe("创建分集草稿");
    expect(toolBusinessLabel("asset.create_character")).toBe("创建角色资产");
    expect(toolBusinessLabel("canvas.create_reference_node")).toBe("创建画布引用节点");
    expect(toolBusinessLabel("production.create_storyboard_bundle")).toBe("创建场景事件镜头分镜");
    expect(toolBusinessLabel("prompt.create_version")).toBe("创建 Prompt 新版本");
    expect(toolBusinessLabel("unknown.tool")).toBe("未识别的操作");
  });

  it("uses user-facing workflow labels and real duration data", () => {
    expect(runStatusLabel("waiting_approval")).toBe("等待确认");
    expect(riskLevelLabel("medium")).toBe("中风险");
    expect(stepTypeLabel("tool_call")).toBe("操作");
    expect(skillBusinessLabel("character-extraction")).toBe("角色提取");
    expect(formatRunDuration("2026-11-29T00:00:00Z", "2026-11-29T00:01:35Z")).toBe("1 分 35 秒");
    expect(formatRunDuration(null, null)).toBe("进行中");
  });
});
