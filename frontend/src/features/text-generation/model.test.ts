import { describe, expect, it } from "vitest";

import {
  defaultQualityLabel,
  isDraftEditable,
  parseEditedPayload,
  payloadToPreview,
  payloadToText,
  previewBadge,
  resolveTargetIdForStage,
  summarizeDraft,
  taskOptionsForStage,
} from "./model";
import type { TextGenerationDraft, TextGenerationRevision } from "./types";

function revision(overrides: Partial<TextGenerationRevision> = {}): TextGenerationRevision {
  return {
    id: "rev-1",
    revision_no: 1,
    origin: "MODEL",
    task_profile: "FAST",
    input_summary: "STORY_DIRECTION_CARD",
    context_refs: {},
    source_version_id: null,
    structured_payload: {},
    diff_vs_previous: "",
    model_name: "deepseek-chat",
    provider: "deepseek",
    input_tokens: 100,
    output_tokens: 50,
    duration_ms: 1200,
    request_id: null,
    status: "DRAFT",
    error_code: null,
    error_summary: null,
    created_at: "2026-12-01T00:00:00Z",
    ...overrides,
  };
}

function draft(overrides: Partial<TextGenerationDraft> = {}): TextGenerationDraft {
  return {
    id: "draft-1",
    project_id: "project-1",
    task_type: "STORY_DIRECTION_CARD",
    target_type: "PROJECT",
    target_id: "project-1",
    status: "DRAFT",
    current_revision_no: 1,
    accepted_version_id: null,
    accepted_version_type: null,
    accept_mode: "STORY_BIBLE_VERSION",
    request_digest: "0".repeat(64),
    created_by: "development-user",
    created_at: "2026-12-01T00:00:00Z",
    updated_at: "2026-12-01T00:00:00Z",
    accepted_at: null,
    impact: {
      target_type: "PROJECT",
      episodes: 1,
      scenes: 0,
      shots: 0,
      storyboards: 0,
      prompts: 0,
      artifacts: 0,
      note: "",
    },
    revision: revision(),
    revisions: [revision()],
    ...overrides,
  };
}

describe("text generation stage options", () => {
  it("offers task-specific options for the five production stages", () => {
    expect(taskOptionsForStage("story").map((item) => item.taskType)).toEqual([
      "STORY_DIRECTION_CARD",
    ]);
    expect(taskOptionsForStage("assets").map((item) => item.taskType)).toEqual(["CHARACTER_CARD"]);
    expect(taskOptionsForStage("episodes").map((item) => item.taskType)).toEqual([
      "EPISODE_OUTLINE",
    ]);
    expect(taskOptionsForStage("script").map((item) => item.taskType)).toEqual([
      "SCRIPT_DRAFT",
      "LOCAL_REWRITE",
    ]);
    expect(taskOptionsForStage("storyboard").map((item) => item.taskType)).toEqual([
      "STORYBOARD_BREAKDOWN",
      "CONTINUITY_CHECK",
    ]);
    expect(taskOptionsForStage("generation")).toEqual([]);
  });

  it("falls back to the project target for project-level tasks only", () => {
    expect(resolveTargetIdForStage({ targetType: "PROJECT", targetId: null }, "project-1")).toEqual(
      { targetType: "PROJECT", targetId: "project-1" },
    );
    expect(
      resolveTargetIdForStage({ targetType: "EPISODE", targetId: null }, "project-1"),
    ).toBeNull();
    expect(
      resolveTargetIdForStage({ targetType: "EPISODE", targetId: "episode-1" }, "project-1"),
    ).toEqual({ targetType: "EPISODE", targetId: "episode-1" });
  });
});

describe("text generation structured payload editing", () => {
  it("round-trips scalar, nested list and object fields through JSON", () => {
    const payload = {
      summary: "走廊相遇拆为三个镜头",
      shots: [
        { ordinal: 0, shot_size: "全景", visual_action: "苏晚停在拐角" },
        { ordinal: 1, shot_size: "近景", visual_action: "江临出现" },
      ],
      nested: { tone: "冷", pace: "快" },
    };
    expect(parseEditedPayload(payloadToText(payload))).toEqual(payload);
  });

  it("preserves multiline screenplay content with Chinese colons and blank lines", () => {
    const payload = {
      title: "第一集",
      content:
        "场景一 旧城区法院 走廊 夜 内\n\n灯管闪烁。苏晚停住。\n苏晚：七年没见，你连一句开场白都省了。\n",
    };
    expect(parseEditedPayload(payloadToText(payload))).toEqual(payload);
    const preview = payloadToPreview(payload);
    expect(preview).toContain(payload.content);
    expect(preview).not.toContain("\\n");
  });
});

describe("text generation draft presentation", () => {
  it("marks only draft status as editable and labels acceptance status", () => {
    expect(isDraftEditable(draft())).toBe(true);
    expect(isDraftEditable(draft({ status: "ACCEPTED" }))).toBe(false);
    expect(isDraftEditable(null)).toBe(false);
    expect(summarizeDraft(draft({ status: "ACCEPTED" }), "故事方向卡")).toMatchObject({
      statusLabel: "已接受为正式版本",
      tone: "success",
      taskLabel: "故事方向卡",
    });
    expect(summarizeDraft(draft({ status: "REJECTED" }), "分集大纲").statusLabel).toBe("已放弃");
  });

  it("shows real token, duration and model metadata instead of estimates", () => {
    expect(previewBadge(revision())).toEqual({
      tokenLabel: "输入 100 · 输出 50 Token",
      durationLabel: "1.2 秒",
      modelLabel: "deepseek-chat · deepseek",
    });
    expect(previewBadge(revision({ origin: "USER_EDIT" })).tokenLabel).toBe(
      "人工修改，无模型 Token",
    );
  });

  it("defaults to the fast task profile label", () => {
    expect(
      defaultQualityLabel([
        { quality: "FAST", label: "快速草稿" },
        { quality: "DEEP", label: "深度创作" },
      ]),
    ).toBe("快速草稿");
    expect(defaultQualityLabel([])).toBe("快速草稿");
  });
});
