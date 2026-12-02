import { describe, expect, it } from "vitest";

import {
  adoptionRolesForTarget,
  formatBytes,
  formatCostStatus,
  formatEstimatedTime,
  imageModelStatus,
  isActiveMediaStatus,
  isImageModelReady,
  purposesForTarget,
  resolveContextImageTarget,
  resolveSelectedImageModel,
  targetDetailRoute,
  validateContextImageSubmission,
} from "./model";
import type { ContextImageCapability, ContextImageModel } from "./types";
import type { StableItem } from "../storyboard/types";
import type { StudioAsset } from "../studio/types";

const makeAsset = (overrides: Partial<StudioAsset> = {}): StudioAsset => ({
  id: "asset-1",
  project_id: "proj-1",
  asset_type: "character",
  name: "苏晚",
  aliases: "",
  summary: "离婚律师",
  description: "",
  status: "active",
  gender: "",
  age_description: "",
  personality: "",
  appearance: "",
  background: "",
  role: "",
  scene_type: "",
  location: "",
  time_atmosphere: "",
  lighting_atmosphere: "",
  style_description: "",
  prop_type: "",
  prop_appearance: "",
  usage_status: "",
  reference_media: [],
  episodes: [],
  current_version_id: "ver-asset-1",
  current_version_no: 2,
  revision: 2,
  legacy: false,
  content_digest: null,
  basis_digest: null,
  created_at: "2026-12-01T00:00:00Z",
  updated_at: "2026-12-01T00:00:00Z",
  ...overrides,
});

const makeStable = (overrides: Partial<StableItem> = {}): StableItem => ({
  id: "item-1",
  project_id: "proj-1",
  episode_id: "ep-1",
  name: "第一场 雨夜走廊",
  item_order: 0,
  current_version_id: "ver-item-1",
  revision: 1,
  status: "ACTIVE",
  created_at: "2026-12-01T00:00:00Z",
  updated_at: "2026-12-01T00:00:00Z",
  ...overrides,
});

const makeModel = (overrides: Partial<ContextImageModel> = {}): ContextImageModel => ({
  id: "model-1",
  provider_key: "ark",
  model_key: "doubao-seedream-5.0-flash",
  display_name: "Seedream 5.0 Flash",
  verification_status: "VERIFIED",
  capability_snapshot: {
    media_type: "IMAGE",
    size_options: [{ label: "1:1 (2048×2048)", width: 2048, height: 2048 }],
    output_formats: ["png"],
  },
  pricing_status: "UNPRICED",
  enabled: true,
  project_enabled: true,
  provider_configured: true,
  default: true,
  available: true,
  unavailable_reason: null,
  ...overrides,
});

describe("context-image-generation full batch 4B model", () => {
  it("maps target types and asset subtypes to full Batch 4B purposes and adoption roles", () => {
    expect(purposesForTarget("ASSET", "character").map((p) => p.purpose)).toEqual([
      "CHARACTER_CONCEPT",
      "CHARACTER_TURNAROUND",
      "CHARACTER_EXPRESSION",
      "CHARACTER_COSTUME",
    ]);
    expect(purposesForTarget("ASSET", "scene").map((p) => p.purpose)).toEqual([
      "SCENE_CONCEPT",
      "SCENE_ATMOSPHERE",
      "SCENE_COMPOSITION",
    ]);
    expect(purposesForTarget("ASSET", "prop").map((p) => p.purpose)).toEqual([
      "PROP_CONCEPT",
      "PROP_MATERIAL",
    ]);
    expect(purposesForTarget("STORYBOARD").map((p) => p.purpose)).toEqual(["STORYBOARD_STILL"]);
    expect(purposesForTarget("SHOT").map((p) => p.purpose)).toEqual([
      "SHOT_FIRST_FRAME",
      "SHOT_LAST_FRAME",
    ]);

    expect(adoptionRolesForTarget("ASSET", "character").map((r) => r.role)).toEqual([
      "CHARACTER_CONCEPT",
      "CHARACTER_TURNAROUND",
      "CHARACTER_EXPRESSION",
      "CHARACTER_COSTUME",
    ]);
    expect(adoptionRolesForTarget("ASSET", "scene").map((r) => r.role)).toEqual([
      "SCENE_REFERENCE",
    ]);
    expect(adoptionRolesForTarget("ASSET", "prop").map((r) => r.role)).toEqual(["PROP_REFERENCE"]);
    expect(adoptionRolesForTarget("SHOT").map((r) => r.role)).toEqual([
      "SHOT_FIRST_FRAME",
      "SHOT_LAST_FRAME",
    ]);
  });

  it("resolves real asset, storyboard, and shot contexts and detects missing target or version", () => {
    const assetCtx = resolveContextImageTarget({
      stageKey: "assets",
      assets: [makeAsset()],
      scenes: [],
      storyboards: [],
      shots: [],
      currentAssetId: "asset-1",
      currentStoryboardId: null,
      currentShotId: null,
    });
    expect(assetCtx?.targetType).toBe("ASSET");
    expect(assetCtx?.targetVersionId).toBe("ver-asset-1");
    expect(assetCtx?.missingReason).toBeNull();

    const missingVersionCtx = resolveContextImageTarget({
      stageKey: "assets",
      assets: [makeAsset({ current_version_id: null })],
      scenes: [],
      storyboards: [],
      shots: [],
      currentAssetId: "asset-1",
      currentStoryboardId: null,
      currentShotId: null,
    });
    expect(missingVersionCtx?.missingReason).toContain("当前版本");

    const shotCtx = resolveContextImageTarget({
      stageKey: "generation",
      assets: [],
      scenes: [],
      storyboards: [makeStable({ id: "sb-1", name: "分镜一" })],
      shots: [makeStable({ id: "shot-1", name: "镜头 01", current_version_id: "ver-shot-1" })],
      currentAssetId: null,
      currentStoryboardId: "sb-1",
      currentShotId: "shot-1",
    });
    expect(shotCtx?.targetType).toBe("SHOT");
    expect(shotCtx?.targetId).toBe("shot-1");
    expect(shotCtx?.targetVersionId).toBe("ver-shot-1");
  });

  it("never selects disabled or unverified model as default and blocks submission on unavailable model", () => {
    const disabled = makeModel({
      id: "model-disabled",
      enabled: false,
      available: false,
      default: false,
      unavailable_reason: "模型在服务端注册表中已禁用",
    });
    const unverified = makeModel({
      id: "model-unverified",
      verification_status: "UNVERIFIED",
      available: false,
      default: false,
      unavailable_reason: "模型尚未通过验证（当前状态：UNVERIFIED）",
    });
    expect(resolveSelectedImageModel([disabled, unverified], null, null)).toBeNull();

    const check = validateContextImageSubmission({
      target: resolveContextImageTarget({
        stageKey: "assets",
        assets: [makeAsset()],
        scenes: [],
        storyboards: [],
        shots: [],
        currentAssetId: "asset-1",
        currentStoryboardId: null,
        currentShotId: null,
      }),
      goal: "生成定妆照",
      model: disabled,
      references: [],
    });
    expect(check.ok).toBe(false);
    expect(check.reason).toContain("禁用");
  });

  it("requires available, enabled, project binding, Provider config, and VERIFIED", () => {
    const ready = makeModel();
    expect(isImageModelReady(ready)).toBe(true);
    expect(imageModelStatus(ready)).toEqual({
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
      const model = makeModel({ ...ready, ...override });
      expect(isImageModelReady(model)).toBe(false);
      expect(imageModelStatus(model).tone).toBe("neutral");
      expect(imageModelStatus(model).ready).toBe(false);
    }

    const withoutProvider = makeModel({
      provider_configured: false,
      available: false,
      default: false,
    });
    expect(imageModelStatus(withoutProvider)).toEqual({
      ready: false,
      tone: "neutral",
      label: "未配置 Provider",
    });
    expect(resolveSelectedImageModel([withoutProvider], null, withoutProvider.id)).toBeNull();
  });

  it("formats LEDGER_UNAVAILABLE cost, provider-determined time, active statuses, and detail routes", () => {
    const capability: ContextImageCapability = {
      models: [makeModel()],
      total_models: 1,
      default_model_id: "model-1",
      cost_status: "LEDGER_UNAVAILABLE",
      cost_note: "费用账本未接入，不显示估算金额",
      estimated_time_note: "由 Provider 决定",
      supported_purposes: ["CHARACTER_CONCEPT"],
      supported_reference_usages: ["CHARACTER", "STYLE"],
    };
    expect(formatCostStatus(capability)).toContain("LEDGER_UNAVAILABLE");
    expect(formatCostStatus(capability)).not.toMatch(/[¥$]\d/);
    expect(formatEstimatedTime(capability)).toBe("由 Provider 决定");

    expect(isActiveMediaStatus("QUEUED")).toBe(true);
    expect(isActiveMediaStatus("DOWNLOADING")).toBe(true);
    expect(isActiveMediaStatus("SUCCEEDED")).toBe(false);
    expect(isActiveMediaStatus("FAILED")).toBe(false);

    expect(formatBytes(512)).toBe("512 B");
    expect(formatBytes(2048)).toBe("2.0 KB");
    expect(formatBytes(2 * 1024 * 1024)).toBe("2.00 MB");

    expect(targetDetailRoute("p1", "ASSET", "a1").name).toBe("project-asset-detail");
    expect(targetDetailRoute("p1", "SHOT", "s1").name).toBe("project-storyboard");
  });

  it("blocks submission while loading or when reference usage is missing", () => {
    const target = resolveContextImageTarget({
      stageKey: "assets",
      assets: [makeAsset()],
      scenes: [],
      storyboards: [],
      shots: [],
      currentAssetId: "asset-1",
      currentStoryboardId: null,
      currentShotId: null,
    });
    expect(
      validateContextImageSubmission({
        target,
        goal: "生成定妆图",
        model: makeModel(),
        references: [],
        loading: true,
      }).ok,
    ).toBe(false);

    const missingUsage = validateContextImageSubmission({
      target,
      goal: "生成定妆图",
      model: makeModel(),
      references: [{ media_id: "media-1" }],
    });
    expect(missingUsage.ok).toBe(false);
    expect(missingUsage.reason).toContain("参考用途");
  });
});
