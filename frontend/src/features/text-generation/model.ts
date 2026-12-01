import type {
  TextGenerationDraft,
  TextGenerationQuality,
  TextGenerationRevision,
  TextGenerationTargetType,
  TextGenerationTaskType,
} from "./types";

export type GenerationStageContext = {
  stageKey: string;
  targetType: TextGenerationTargetType;
  targetId: string | null;
  targetLabel: string;
  sourceVersionId?: string | null;
};

export type StageTaskOption = {
  taskType: TextGenerationTaskType;
  label: string;
  hint: string;
};

export const STAGE_TASK_OPTIONS: Record<string, StageTaskOption[]> = {
  story: [
    {
      taskType: "STORY_DIRECTION_CARD",
      label: "生成故事方向卡",
      hint: "从项目、源文和现有故事资料整理方向、主题与核心冲突。",
    },
  ],
  assets: [
    {
      taskType: "CHARACTER_CARD",
      label: "生成人物角色卡",
      hint: "基于当前角色资产补全身份、目标、动机与成长线。",
    },
  ],
  script: [
    {
      taskType: "SCRIPT_DRAFT",
      label: "生成剧本草稿",
      hint: "基于当前分集大纲与角色资料写出一段可继续编辑的剧本。",
    },
    {
      taskType: "LOCAL_REWRITE",
      label: "生成局部改写建议",
      hint: "只针对当前目标给出局部改写建议，作为预览参考。",
    },
  ],
  episodes: [
    {
      taskType: "EPISODE_OUTLINE",
      label: "生成分集大纲",
      hint: "为当前分集整理完整的一集大纲结构与钩子。",
    },
  ],
  storyboard: [
    {
      taskType: "STORYBOARD_BREAKDOWN",
      label: "生成分镜拆解",
      hint: "把当前分集内容拆成可拍摄的镜头列表，作为预览参考。",
    },
    {
      taskType: "CONTINUITY_CHECK",
      label: "生成连贯性检查",
      hint: "只报告可证实的角色、道具、时间与空间冲突，不写入正式业务。",
    },
  ],
};

export function taskOptionsForStage(stageKey: string): StageTaskOption[] {
  return STAGE_TASK_OPTIONS[stageKey] ?? [];
}

export function resolveTargetIdForStage(
  stage: StageContextInput,
  fallbackProjectId: string,
): { targetType: TextGenerationTargetType; targetId: string } | null {
  if (stage.targetId) {
    return { targetType: stage.targetType, targetId: stage.targetId };
  }
  if (stage.targetType === "PROJECT" && fallbackProjectId) {
    return { targetType: "PROJECT", targetId: fallbackProjectId };
  }
  return null;
}

export type StageContextInput = {
  targetType: TextGenerationTargetType;
  targetId: string | null;
};

export function payloadToText(payload: Record<string, unknown>): string {
  return JSON.stringify(payload, null, 2);
}

export function payloadToPreview(payload: Record<string, unknown>): string {
  const content = payload.content;
  const lines: string[] = [];
  if (typeof content === "string" && content.trim()) {
    lines.push(content.trim(), "");
  }
  for (const key of Object.keys(payload).sort()) {
    if (key === "content") continue;
    const value = payload[key];
    if (Array.isArray(value) || (value && typeof value === "object")) {
      lines.push(`${key}: ${JSON.stringify(value, null, 2)}`);
    } else {
      lines.push(`${key}: ${value === null || value === undefined ? "" : String(value)}`);
    }
  }
  return lines.join("\n").trim();
}

export function parseEditedPayload(text: string): Record<string, unknown> {
  const parsed: unknown = JSON.parse(text);
  if (!parsed || typeof parsed !== "object" || Array.isArray(parsed)) {
    throw new Error("结构化内容必须是 JSON 对象");
  }
  return parsed as Record<string, unknown>;
}
export type DraftSummary = {
  id: string;
  taskLabel: string;
  statusLabel: string;
  tone: "neutral" | "success" | "warning" | "danger" | "info";
  revisionLabel: string;
  createdAt: string;
};

export function summarizeDraft(draft: TextGenerationDraft, taskLabel: string): DraftSummary {
  const tone =
    draft.status === "ACCEPTED" ? "success" : draft.status === "REJECTED" ? "neutral" : "info";
  return {
    id: draft.id,
    taskLabel,
    statusLabel:
      draft.status === "ACCEPTED"
        ? "已接受为正式版本"
        : draft.status === "REJECTED"
          ? "已放弃"
          : "待确认草稿",
    tone,
    revisionLabel: `第 ${draft.current_revision_no} 版 · ${draft.revision.origin === "USER_EDIT" ? "人工修改" : draft.revision.task_profile === "DEEP" ? "深度创作" : "快速草稿"}`,
    createdAt: draft.created_at,
  };
}

export function isDraftEditable(draft: TextGenerationDraft | null): boolean {
  return draft?.status === "DRAFT";
}

export function previewBadge(revision: TextGenerationRevision): {
  tokenLabel: string;
  durationLabel: string;
  modelLabel: string;
} {
  if (revision.origin === "USER_EDIT") {
    return {
      tokenLabel: "人工修改，无模型 Token",
      durationLabel: "人工操作",
      modelLabel: "人工编辑",
    };
  }
  return {
    tokenLabel: `输入 ${revision.input_tokens} · 输出 ${revision.output_tokens} Token`,
    durationLabel: `${(revision.duration_ms / 1000).toFixed(1)} 秒`,
    modelLabel: revision.provider
      ? `${revision.model_name} · ${revision.provider}`
      : revision.model_name,
  };
}

export function defaultQualityLabel(
  profiles: { quality: TextGenerationQuality; label: string }[],
): string {
  const fast = profiles.find((profile) => profile.quality === "FAST");
  return fast?.label ?? "快速草稿";
}
