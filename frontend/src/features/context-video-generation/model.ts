import type {
  ImageModelSizeOption,
  MediaGenerationStatus,
  VideoGenerationMode,
  VideoModel,
} from "../media-generation/types";
import type { StableItem } from "../storyboard/types";
import type { MediaAsset } from "../studio/types";
import type {
  ContextVideoCapability,
  ContextVideoPurpose,
  ContextVideoTargetType,
  VideoCandidateAdoptionRole,
} from "./types";

export type ContextVideoTargetContext = {
  targetType: ContextVideoTargetType;
  targetId: string | null;
  targetVersionId: string | null;
  targetLabel: string;
  versionLabel: string;
  missingReason: string | null;
};

export type ContextVideoStageInput = {
  stageKey: string;
  shots: StableItem[];
  storyboards: StableItem[];
  currentShotId: string | null;
  currentStoryboardId: string | null;
  preferredTargetType?: ContextVideoTargetType | null;
};

export const VIDEO_CONTEXT_STAGES = new Set(["storyboard", "generation"]);

const ACTIVE_VIDEO_STATUSES = new Set<MediaGenerationStatus>([
  "QUEUED",
  "SUBMITTING",
  "SUBMITTED",
  "DOWNLOADING",
  "COMMITTING",
  "SIMULATING",
]);

export function isActiveVideoStatus(status: MediaGenerationStatus): boolean {
  return ACTIVE_VIDEO_STATUSES.has(status);
}

export function defaultPurposeForVideoTarget(
  targetType: ContextVideoTargetType,
): ContextVideoPurpose {
  return targetType === "STORYBOARD" ? "STORYBOARD_VIDEO_PREVIEW" : "SHOT_VIDEO_CLIP";
}

export function adoptionRoleForVideoTarget(
  targetType: ContextVideoTargetType,
): VideoCandidateAdoptionRole {
  return targetType === "STORYBOARD" ? "STORYBOARD_VIDEO_PREVIEW" : "SHOT_VIDEO_CLIP";
}

export function resolveContextVideoTarget(
  input: ContextVideoStageInput,
): ContextVideoTargetContext | null {
  if (!VIDEO_CONTEXT_STAGES.has(input.stageKey)) return null;

  const pickShot = () =>
    input.shots.find((item) => item.id === input.currentShotId) ?? input.shots[0] ?? null;
  const pickStoryboard = () =>
    input.storyboards.find((item) => item.id === input.currentStoryboardId) ??
    input.storyboards[0] ??
    null;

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
    const sb = pickStoryboard();
    if (sb) {
      return {
        targetType: "STORYBOARD",
        targetId: sb.id,
        targetVersionId: sb.current_version_id,
        targetLabel: `分镜 · ${sb.name}`,
        versionLabel: sb.current_version_id ? `v${sb.revision}` : "缺少当前版本",
        missingReason: sb.current_version_id
          ? null
          : "当前分镜缺少可用当前版本，请先保存分镜版本。",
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
        : "当前镜头缺少可用当前版本，请先在分镜工作台保存镜头版本。",
    };
  }
  const fallbackSb = pickStoryboard();
  if (fallbackSb) {
    return {
      targetType: "STORYBOARD",
      targetId: fallbackSb.id,
      targetVersionId: fallbackSb.current_version_id,
      targetLabel: `分镜 · ${fallbackSb.name}`,
      versionLabel: fallbackSb.current_version_id ? `v${fallbackSb.revision}` : "缺少当前版本",
      missingReason: fallbackSb.current_version_id
        ? null
        : "当前分镜缺少可用当前版本，请先保存分镜版本。",
    };
  }

  return {
    targetType: input.stageKey === "generation" ? "SHOT" : "STORYBOARD",
    targetId: null,
    targetVersionId: null,
    targetLabel: "当前集尚未建立镜头或分镜",
    versionLabel: "无当前版本",
    missingReason: "请先在分镜工作台创建镜头或分镜并保存当前版本后再提交视频生成。",
  };
}

export function resolveSelectedVideoModel(
  models: VideoModel[],
  selectedModelId: string | null,
  defaultModelId: string | null,
): VideoModel | null {
  if (selectedModelId) {
    return models.find((item) => item.id === selectedModelId) ?? null;
  }
  if (defaultModelId) {
    const matched = models.find((item) => item.id === defaultModelId && isVideoModelReady(item));
    if (matched) return matched;
  }
  return models.find((item) => isVideoModelReady(item)) ?? null;
}

export function isVideoModelReady(model: VideoModel | null | undefined): boolean {
  return Boolean(
    model &&
    model.available &&
    model.enabled &&
    model.project_enabled &&
    model.provider_configured &&
    model.verification_status === "VERIFIED",
  );
}

export function videoModelStatus(model: VideoModel): {
  ready: boolean;
  tone: "success" | "neutral";
  label: string;
} {
  if (isVideoModelReady(model)) {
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

export function filterSelectableFrameMedia(media: MediaAsset[]): MediaAsset[] {
  return media.filter(
    (item) =>
      item.media_kind === "image" &&
      item.status === "active" &&
      (item.mime_type === "image/png" ||
        item.mime_type === "image/jpeg" ||
        item.mime_type === "image/webp"),
  );
}

export function sizeOptionsForVideoModel(model: VideoModel | null): ImageModelSizeOption[] {
  const opts = model?.capability_snapshot?.size_options;
  if (Array.isArray(opts) && opts.length > 0) return opts;
  return [{ label: "16:9 (960×540)", width: 960, height: 540 }];
}

export function formatVideoCostStatus(
  capability: ContextVideoCapability | null,
  model: VideoModel | null,
): string {
  if (model?.simulation_only) {
    return "SIMULATED_NO_CHARGE · 开发/测试本地模拟（不产生真实视频费用）";
  }
  if (!capability) return "LEDGER_UNAVAILABLE · 正在读取视频能力目录";
  return `${capability.cost_status} · ${capability.cost_note}`;
}

export function formatVideoEstimatedTime(capability: ContextVideoCapability | null): string {
  return capability?.estimated_time_note || "由 Provider 决定";
}

export function validateContextVideoSubmission(params: {
  target: ContextVideoTargetContext | null;
  goal: string;
  model: VideoModel | null;
  generationMode: VideoGenerationMode;
  firstFrameMediaId: string | null;
  lastFrameMediaId: string | null;
  loading?: boolean;
  submitting?: boolean;
  disabled?: boolean;
}): { ok: boolean; reason: string | null } {
  if (params.loading) return { ok: false, reason: "正在加载服务端视频模型目录" };
  if (params.submitting) return { ok: false, reason: "正在提交视频生成任务" };
  if (params.disabled) return { ok: false, reason: "工作区正在保存，请稍候" };
  if (!params.target || !params.target.targetId || !params.target.targetVersionId) {
    return {
      ok: false,
      reason: params.target?.missingReason ?? "缺少可用的真实镜头/分镜对象或当前版本",
    };
  }
  if (!params.model) {
    return { ok: false, reason: "当前项目没有可用的视频模型（真实视频 Provider 均未开放）" };
  }
  if (!isVideoModelReady(params.model)) {
    const status = videoModelStatus(params.model);
    return {
      ok: false,
      reason: status.label,
    };
  }
  if (params.goal.trim().length === 0) {
    return { ok: false, reason: "请填写本次视频镜头描述" };
  }
  if (params.generationMode === "IMAGE_TO_VIDEO" && !params.firstFrameMediaId) {
    return { ok: false, reason: "图生视频模式必须选择首帧图片素材" };
  }
  if (
    params.generationMode === "FIRST_LAST_FRAME" &&
    (!params.firstFrameMediaId || !params.lastFrameMediaId)
  ) {
    return { ok: false, reason: "首尾帧视频模式必须同时选择首帧和尾帧图片素材" };
  }
  return { ok: true, reason: null };
}
