import { describe, expect, it } from "vitest";

import {
  adoptionRoleForVideoTarget,
  defaultPurposeForVideoTarget,
  formatVideoCostStatus,
  formatVideoEstimatedTime,
  isActiveVideoStatus,
  isVideoModelReady,
  resolveContextVideoTarget,
  resolveSelectedVideoModel,
  validateContextVideoSubmission,
  videoModelStatus,
} from "./model";
import type { ContextVideoCapability } from "./types";
import type { VideoModel } from "../media-generation/types";
import type { StableItem } from "../storyboard/types";

const makeStable = (overrides: Partial<StableItem> = {}): StableItem => ({
  id: "shot-1",
  project_id: "proj-1",
  episode_id: "ep-1",
  name: "镜头 01 · 走廊推镜",
  item_order: 0,
  current_version_id: "ver-shot-1",
  revision: 2,
  status: "ACTIVE",
  created_at: "2026-12-01T00:00:00Z",
  updated_at: "2026-12-01T00:00:00Z",
  ...overrides,
});

const makeVideoModel = (overrides: Partial<VideoModel> = {}): VideoModel => ({
  id: "vid-model-1",
  provider_key: "simulated_video",
  model_key: "simulated-video-v1",
  provider_model_key: "simulated-video-v1",
  endpoint_url: "local://simulated-video/no-network",
  display_name: "本地模拟视频（非真实模型）",
  verification_status: "SIMULATED_ONLY",
  capability_snapshot: {
    media_type: "VIDEO",
    generation_modes: ["TEXT_TO_VIDEO", "IMAGE_TO_VIDEO", "FIRST_LAST_FRAME"],
    input_modalities: ["TEXT", "IMAGE"],
    size_options: [{ label: "16:9 (960×540)", width: 960, height: 540 }],
    duration_options_seconds: [5],
    fps_options: [30],
    audio_options: [true, false],
    video_count_options: [1],
    seed_supported: true,
    output_formats: ["mp4"],
    reference_images: false,
    supports_first_last_frames: true,
    pricing_note: "SIMULATED_NO_CHARGE",
    real_provider: false,
    simulation_only: true,
    external_network_required: false,
    capability_verified: true,
  },
  pricing_status: "SIMULATED_NO_CHARGE",
  enabled: true,
  project_enabled: true,
  provider_configured: false,
  default: true,
  available: true,
  simulation_only: true,
  unavailable_reason: null,
  ...overrides,
});

describe("context-video-generation model", () => {
  it("resolves SHOT and STORYBOARD targets and detects missing objects or versions", () => {
    expect(
      resolveContextVideoTarget({
        stageKey: "assets",
        shots: [makeStable()],
        storyboards: [],
        currentShotId: "shot-1",
        currentStoryboardId: null,
      }),
    ).toBeNull();

    const shotCtx = resolveContextVideoTarget({
      stageKey: "generation",
      shots: [makeStable()],
      storyboards: [makeStable({ id: "sb-1", name: "分镜一" })],
      currentShotId: "shot-1",
      currentStoryboardId: "sb-1",
    });
    expect(shotCtx?.targetType).toBe("SHOT");
    expect(shotCtx?.targetVersionId).toBe("ver-shot-1");
    expect(defaultPurposeForVideoTarget("SHOT")).toBe("SHOT_VIDEO_CLIP");
    expect(adoptionRoleForVideoTarget("STORYBOARD")).toBe("STORYBOARD_VIDEO_PREVIEW");

    const missingVersion = resolveContextVideoTarget({
      stageKey: "storyboard",
      shots: [],
      storyboards: [makeStable({ id: "sb-1", current_version_id: null })],
      currentShotId: null,
      currentStoryboardId: "sb-1",
    });
    expect(missingVersion?.missingReason).toContain("当前版本");
  });

  it("enforces fail-closed on disabled/unverified real video models and required frames", () => {
    const disabledReal = makeVideoModel({
      id: "kling-disabled",
      provider_key: "kling",
      model_key: "kling-v2",
      display_name: "可灵（未开放）",
      verification_status: "UNVERIFIED",
      default: false,
      available: false,
      simulation_only: false,
      unavailable_reason: "真实视频 Provider 尚未实现、授权或验证；本阶段禁止网络调用",
    });
    expect(resolveSelectedVideoModel([disabledReal], null, null)).toBeNull();

    const target = resolveContextVideoTarget({
      stageKey: "generation",
      shots: [makeStable()],
      storyboards: [],
      currentShotId: "shot-1",
      currentStoryboardId: null,
    });
    const blocked = validateContextVideoSubmission({
      target,
      goal: "测试镜头",
      model: disabledReal,
      generationMode: "TEXT_TO_VIDEO",
      firstFrameMediaId: null,
      lastFrameMediaId: null,
    });
    expect(blocked.ok).toBe(false);
    expect(blocked.reason).toBe("未配置 Provider");

    const missingLastFrame = validateContextVideoSubmission({
      target,
      goal: "首尾帧测试",
      model: makeVideoModel({
        provider_key: "verified-video",
        verification_status: "VERIFIED",
        project_enabled: true,
        provider_configured: true,
        simulation_only: false,
      }),
      generationMode: "FIRST_LAST_FRAME",
      firstFrameMediaId: "frame-1",
      lastFrameMediaId: null,
    });
    expect(missingLastFrame.ok).toBe(false);
    expect(missingLastFrame.reason).toContain("首帧和尾帧");
  });

  it("only treats the full server-side model contract as ready", () => {
    const ready = makeVideoModel({
      provider_key: "verified-video",
      verification_status: "VERIFIED",
      project_enabled: true,
      provider_configured: true,
      default: true,
      available: true,
      simulation_only: false,
    });
    expect(isVideoModelReady(ready)).toBe(true);
    expect(videoModelStatus(ready)).toEqual({
      ready: true,
      tone: "success",
      label: "可用",
    });

    const blockedVariants = [
      { provider_configured: false },
      { verification_status: "UNVERIFIED" },
      { enabled: false },
      { project_enabled: false },
      { available: false },
    ] as const;
    for (const override of blockedVariants) {
      const model = makeVideoModel({ ...ready, ...override });
      expect(isVideoModelReady(model)).toBe(false);
      expect(videoModelStatus(model).tone).toBe("neutral");
      expect(videoModelStatus(model).ready).toBe(false);
    }

    const simulatedOnly = makeVideoModel();
    expect(isVideoModelReady(simulatedOnly)).toBe(false);
    expect(videoModelStatus(simulatedOnly)).toEqual({
      ready: false,
      tone: "neutral",
      label: "未配置 Provider",
    });
  });

  it("keeps an invalid explicitly selected model neutral and unsubmittable", () => {
    const selectedButUnavailable = makeVideoModel({
      provider_key: "verified-video",
      verification_status: "VERIFIED",
      provider_configured: true,
      project_enabled: false,
      simulation_only: false,
      available: true,
    });
    const resolved = resolveSelectedVideoModel(
      [selectedButUnavailable],
      selectedButUnavailable.id,
      null,
    );
    expect(resolved).toBe(selectedButUnavailable);
    expect(videoModelStatus(selectedButUnavailable).label).toBe("当前项目未绑定");

    const target = resolveContextVideoTarget({
      stageKey: "generation",
      shots: [makeStable()],
      storyboards: [],
      currentShotId: "shot-1",
      currentStoryboardId: null,
    });
    const check = validateContextVideoSubmission({
      target,
      goal: "测试镜头",
      model: selectedButUnavailable,
      generationMode: "TEXT_TO_VIDEO",
      firstFrameMediaId: null,
      lastFrameMediaId: null,
    });
    expect(check).toEqual({ ok: false, reason: "当前项目未绑定" });
  });

  it("distinguishes SIMULATED_NO_CHARGE from LEDGER_UNAVAILABLE and never fabricates time", () => {
    const simModel = makeVideoModel();
    const cap: ContextVideoCapability = {
      models: [simModel],
      total_models: 1,
      default_model_id: simModel.id,
      simulation_enabled: true,
      production_blocked: false,
      external_video_provider_calls_allowed: false,
      cost_status: "SIMULATED_NO_CHARGE",
      cost_note: "开发/测试本地模拟",
      estimated_time_note: "由 Provider 决定",
      supported_target_types: ["SHOT", "STORYBOARD"],
      supported_purposes: ["SHOT_VIDEO_CLIP", "STORYBOARD_VIDEO_PREVIEW"],
      supported_generation_modes: ["TEXT_TO_VIDEO", "IMAGE_TO_VIDEO", "FIRST_LAST_FRAME"],
      supported_parameters: ["duration_seconds", "fps"],
    };
    expect(formatVideoCostStatus(cap, simModel)).toContain("SIMULATED_NO_CHARGE");
    expect(formatVideoCostStatus(cap, null)).not.toMatch(/[¥$]\d/);
    expect(formatVideoEstimatedTime(cap)).toBe("由 Provider 决定");
    expect(formatVideoEstimatedTime(null)).toBe("由 Provider 决定");
    expect(isActiveVideoStatus("SIMULATING")).toBe(true);
    expect(isActiveVideoStatus("SIMULATED_SUCCEEDED")).toBe(false);
  });
});
