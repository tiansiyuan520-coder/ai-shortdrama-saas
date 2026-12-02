import type { ImageModelSizeOption, MediaGenerationStatus } from "../media-generation/types";
import type { StableItem } from "../storyboard/types";
import type { AssetType, MediaAsset, StudioAsset } from "../studio/types";
import {
  CANDIDATE_ADOPTION_ROLE_LABELS,
  CONTEXT_IMAGE_PURPOSE_LABELS,
  type CandidateAdoptionRole,
  type ContextImageCapability,
  type ContextImageModel,
  type ContextImagePurpose,
  type ContextImageReferenceInput,
  type ContextImageTargetType,
} from "./types";

export type ContextImageTargetContext = {
  targetType: ContextImageTargetType;
  targetId: string | null;
  targetVersionId: string | null;
  targetLabel: string;
  versionLabel: string;
  assetType?: AssetType;
  missingReason: string | null;
};

export type ContextImageStageInput = {
  stageKey: string;
  assets: StudioAsset[];
  scenes: StableItem[];
  storyboards: StableItem[];
  shots: StableItem[];
  currentAssetId: string | null;
  currentStoryboardId: string | null;
  currentShotId: string | null;
  preferredTargetType?: ContextImageTargetType | null;
};

export type PurposeOption = {
  purpose: ContextImagePurpose;
  label: string;
};

export type AdoptionRoleOption = {
  role: CandidateAdoptionRole;
  label: string;
};

export const IMAGE_CONTEXT_STAGES = new Set(["assets", "storyboard", "generation"]);

const ACTIVE_STATUSES = new Set<MediaGenerationStatus>([
  "QUEUED",
  "SUBMITTING",
  "SUBMITTED",
  "DOWNLOADING",
  "COMMITTING",
  "SIMULATING",
]);

export function isActiveMediaStatus(status: MediaGenerationStatus): boolean {
  return ACTIVE_STATUSES.has(status);
}

export function purposesForTarget(
  targetType: ContextImageTargetType,
  assetType?: AssetType,
): PurposeOption[] {
  let keys: ContextImagePurpose[] = [];
  if (targetType === "ASSET") {
    if (assetType === "scene") {
      keys = ["SCENE_CONCEPT", "SCENE_ATMOSPHERE", "SCENE_COMPOSITION"];
    } else if (assetType === "prop") {
      keys = ["PROP_CONCEPT", "PROP_MATERIAL"];
    } else {
      keys = [
        "CHARACTER_CONCEPT",
        "CHARACTER_TURNAROUND",
        "CHARACTER_EXPRESSION",
        "CHARACTER_COSTUME",
      ];
    }
  } else if (targetType === "SCENE") {
    keys = ["SCENE_CONCEPT", "SCENE_ATMOSPHERE", "SCENE_COMPOSITION"];
  } else if (targetType === "STORYBOARD") {
    keys = ["STORYBOARD_STILL"];
  } else if (targetType === "SHOT") {
    keys = ["SHOT_FIRST_FRAME", "SHOT_LAST_FRAME"];
  }
  return keys.map((purpose) => ({
    purpose,
    label: CONTEXT_IMAGE_PURPOSE_LABELS[purpose],
  }));
}

export function adoptionRolesForTarget(
  targetType: ContextImageTargetType,
  assetType?: AssetType,
): AdoptionRoleOption[] {
  let keys: CandidateAdoptionRole[] = [];
  if (targetType === "ASSET") {
    if (assetType === "scene") keys = ["SCENE_REFERENCE"];
    else if (assetType === "prop") keys = ["PROP_REFERENCE"];
    else {
      keys = [
        "CHARACTER_CONCEPT",
        "CHARACTER_TURNAROUND",
        "CHARACTER_EXPRESSION",
        "CHARACTER_COSTUME",
      ];
    }
  } else if (targetType === "SCENE") {
    keys = ["SCENE_REFERENCE"];
  } else if (targetType === "STORYBOARD") {
    keys = ["STORYBOARD_STILL"];
  } else if (targetType === "SHOT") {
    keys = ["SHOT_FIRST_FRAME", "SHOT_LAST_FRAME"];
  }
  return keys.map((role) => ({
    role,
    label: CANDIDATE_ADOPTION_ROLE_LABELS[role],
  }));
}

export function targetDetailRoute(
  projectId: string,
  targetType: ContextImageTargetType,
  targetId: string,
): { name: string; params: Record<string, string>; label: string } {
  if (targetType === "ASSET") {
    return {
      name: "project-asset-detail",
      params: { projectId, assetId: targetId },
      label: "查看资产详情",
    };
  }
  return {
    name: "project-storyboard",
    params: { projectId },
    label: "前往分镜工作台",
  };
}

export function formatBytes(bytes: number): string {
  if (!Number.isFinite(bytes) || bytes < 0) return "0 B";
  if (bytes < 1024) return `${bytes} B`;
  if (bytes < 1024 * 1024) return `${(bytes / 1024).toFixed(1)} KB`;
  return `${(bytes / (1024 * 1024)).toFixed(2)} MB`;
}

export function resolveContextImageTarget(
  input: ContextImageStageInput,
): ContextImageTargetContext | null {
  if (!IMAGE_CONTEXT_STAGES.has(input.stageKey)) return null;

  if (input.stageKey === "assets") {
    const selected =
      input.assets.find((item) => item.id === input.currentAssetId) ?? input.assets[0] ?? null;
    if (!selected) {
      return {
        targetType: "ASSET",
        targetId: null,
        targetVersionId: null,
        targetLabel: "未选择角色 / 场景 / 道具资产",
        versionLabel: "无当前版本",
        missingReason: "请先在项目资产中创建并选择角色、场景或道具后再提交图片生成。",
      };
    }
    const kindLabel =
      selected.asset_type === "character"
        ? "角色"
        : selected.asset_type === "scene"
          ? "场景资产"
          : "道具";
    return {
      targetType: "ASSET",
      targetId: selected.id,
      targetVersionId: selected.current_version_id,
      targetLabel: `${kindLabel} · ${selected.name}`,
      versionLabel: selected.current_version_id
        ? selected.current_version_no
          ? `v${selected.current_version_no}`
          : selected.current_version_id.slice(0, 8)
        : "缺少当前版本",
      assetType: selected.asset_type,
      missingReason: selected.current_version_id
        ? null
        : "当前资产缺少可用当前版本（current_version_id），请先保存一个正式资产版本。",
    };
  }

  const pickShot = () =>
    input.shots.find((item) => item.id === input.currentShotId) ?? input.shots[0] ?? null;
  const pickStoryboard = () =>
    input.storyboards.find((item) => item.id === input.currentStoryboardId) ??
    input.storyboards[0] ??
    null;
  const pickScene = () => input.scenes[0] ?? null;

  const preferred = input.preferredTargetType;
  if (preferred === "SHOT" || (!preferred && input.stageKey === "generation")) {
    const shot = pickShot();
    if (shot) {
      return {
        targetType: "SHOT",
        targetId: shot.id,
        targetVersionId: shot.current_version_id,
        targetLabel: `镜头 · ${shot.name}`,
        versionLabel: shot.current_version_id ? `v${shot.revision}` : "缺少当前版本",
        missingReason: shot.current_version_id
          ? null
          : "当前镜头缺少可用当前版本，请先在分镜工作台保存镜头版本。",
      };
    }
  }

  if (preferred === "STORYBOARD" || (!preferred && input.stageKey === "storyboard")) {
    const storyboard = pickStoryboard();
    if (storyboard) {
      return {
        targetType: "STORYBOARD",
        targetId: storyboard.id,
        targetVersionId: storyboard.current_version_id,
        targetLabel: `分镜 · ${storyboard.name}`,
        versionLabel: storyboard.current_version_id ? `v${storyboard.revision}` : "缺少当前版本",
        missingReason: storyboard.current_version_id
          ? null
          : "当前分镜缺少可用当前版本，请先保存分镜版本。",
      };
    }
  }

  if (preferred === "SCENE") {
    const scene = pickScene();
    if (scene) {
      return {
        targetType: "SCENE",
        targetId: scene.id,
        targetVersionId: scene.current_version_id,
        targetLabel: `场景 · ${scene.name}`,
        versionLabel: scene.current_version_id ? `v${scene.revision}` : "缺少当前版本",
        missingReason: scene.current_version_id
          ? null
          : "当前场景缺少可用当前版本，请先保存场景版本。",
      };
    }
  }

  const fallbackShot = pickShot();
  if (fallbackShot) {
    return {
      targetType: "SHOT",
      targetId: fallbackShot.id,
      targetVersionId: fallbackShot.current_version_id,
      targetLabel: `镜头 · ${fallbackShot.name}`,
      versionLabel: fallbackShot.current_version_id ? `v${fallbackShot.revision}` : "缺少当前版本",
      missingReason: fallbackShot.current_version_id
        ? null
        : "当前镜头缺少可用当前版本，请先保存镜头版本。",
    };
  }
  const fallbackStoryboard = pickStoryboard();
  if (fallbackStoryboard) {
    return {
      targetType: "STORYBOARD",
      targetId: fallbackStoryboard.id,
      targetVersionId: fallbackStoryboard.current_version_id,
      targetLabel: `分镜 · ${fallbackStoryboard.name}`,
      versionLabel: fallbackStoryboard.current_version_id
        ? `v${fallbackStoryboard.revision}`
        : "缺少当前版本",
      missingReason: fallbackStoryboard.current_version_id
        ? null
        : "当前分镜缺少可用当前版本，请先保存分镜版本。",
    };
  }
  const fallbackScene = pickScene();
  if (fallbackScene) {
    return {
      targetType: "SCENE",
      targetId: fallbackScene.id,
      targetVersionId: fallbackScene.current_version_id,
      targetLabel: `场景 · ${fallbackScene.name}`,
      versionLabel: fallbackScene.current_version_id
        ? `v${fallbackScene.revision}`
        : "缺少当前版本",
      missingReason: fallbackScene.current_version_id
        ? null
        : "当前场景缺少可用当前版本，请先保存场景版本。",
    };
  }

  return {
    targetType: input.stageKey === "generation" ? "SHOT" : "STORYBOARD",
    targetId: null,
    targetVersionId: null,
    targetLabel: "当前集尚未建立分镜、镜头或场景",
    versionLabel: "无当前版本",
    missingReason: "当前集缺少可用的分镜、镜头或场景对象，请先在分镜工作台建立并保存版本。",
  };
}

export function resolveSelectedImageModel(
  models: ContextImageModel[],
  selectedModelId: string | null,
  defaultModelId: string | null,
): ContextImageModel | null {
  if (selectedModelId) {
    return models.find((item) => item.id === selectedModelId) ?? null;
  }
  if (defaultModelId) {
    const matched = models.find((item) => item.id === defaultModelId && isImageModelReady(item));
    if (matched) return matched;
  }
  return models.find((item) => isImageModelReady(item)) ?? null;
}

export function isImageModelReady(model: ContextImageModel | null | undefined): boolean {
  return Boolean(
    model &&
    model.available &&
    model.enabled &&
    model.project_enabled &&
    model.provider_configured &&
    model.verification_status === "VERIFIED",
  );
}

export function imageModelStatus(model: ContextImageModel): {
  ready: boolean;
  tone: "success" | "neutral";
  label: string;
} {
  if (isImageModelReady(model)) {
    return { ready: true, tone: "success", label: "可用" };
  }
  let reason = model.unavailable_reason || "不可用";
  if (!model.provider_configured) reason = "未配置 Provider";
  else if (model.verification_status !== "VERIFIED") {
    reason = `未验证（${model.verification_status}）`;
  } else if (!model.enabled) reason = "服务端禁用";
  else if (!model.project_enabled) reason = "当前项目未绑定";
  return { ready: false, tone: "neutral", label: reason };
}

export function sizeOptionsForModel(model: ContextImageModel | null): ImageModelSizeOption[] {
  const options = model?.capability_snapshot?.size_options;
  if (Array.isArray(options) && options.length > 0) return options;
  return [
    { label: "1:1 (2048×2048)", width: 2048, height: 2048 },
    { label: "16:9 (2560×1440)", width: 2560, height: 1440 },
    { label: "9:16 (1440×2560)", width: 1440, height: 2560 },
  ];
}

export function filterSelectableReferenceMedia(media: MediaAsset[]): MediaAsset[] {
  return media.filter((item) => item.media_kind === "image" && item.status === "active");
}

export function formatCostStatus(capability: ContextImageCapability | null): string {
  if (!capability) return "LEDGER_UNAVAILABLE · 正在读取费用状态";
  if (capability.cost_status === "LEDGER_UNAVAILABLE") {
    return `LEDGER_UNAVAILABLE · ${capability.cost_note}`;
  }
  return capability.cost_note;
}

export function formatEstimatedTime(capability: ContextImageCapability | null): string {
  return capability?.estimated_time_note || "由 Provider 决定";
}

export function validateContextImageSubmission(params: {
  target: ContextImageTargetContext | null;
  goal: string;
  model: ContextImageModel | null;
  references: Array<Partial<ContextImageReferenceInput>>;
  loading?: boolean;
  submitting?: boolean;
  disabled?: boolean;
}): { ok: boolean; reason: string | null } {
  if (params.loading) return { ok: false, reason: "正在加载服务端图片模型目录" };
  if (params.submitting) return { ok: false, reason: "正在提交图片生成任务" };
  if (params.disabled) return { ok: false, reason: "工作区正在保存，请稍候" };
  if (!params.target || !params.target.targetId || !params.target.targetVersionId) {
    return {
      ok: false,
      reason: params.target?.missingReason ?? "缺少可用的真实业务对象或当前版本",
    };
  }
  if (!params.model) {
    return { ok: false, reason: "当前项目没有可用的已验证图片模型" };
  }
  if (!isImageModelReady(params.model)) {
    const status = imageModelStatus(params.model);
    return {
      ok: false,
      reason: status.label,
    };
  }
  if (params.goal.trim().length === 0) {
    return { ok: false, reason: "请填写本次图片生成目标描述" };
  }
  for (const ref of params.references) {
    if (!ref.media_id || !ref.usage) {
      return { ok: false, reason: "每条参考素材都必须选择明确的参考用途" };
    }
  }
  return { ok: true, reason: null };
}
