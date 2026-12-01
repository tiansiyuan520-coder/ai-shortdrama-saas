import type { StageKey, WorkbenchStage, WorkbenchTone } from "./model";

export type WorkbenchPipelineKey = "script" | "assets" | "storyboard" | "delivery";

export type WorkbenchPipelineGroup = {
  key: WorkbenchPipelineKey;
  index: number;
  label: string;
  stageKeys: StageKey[];
  stageKeysLabel: string;
  entryStage: StageKey;
  stateLabel: string;
  tone: WorkbenchTone;
  complete: boolean;
};

const PIPELINE_GROUPS: Array<{
  key: WorkbenchPipelineKey;
  label: string;
  stageKeys: StageKey[];
}> = [
  {
    key: "script",
    label: "剧本分集",
    stageKeys: ["story", "script", "episodes"],
  },
  {
    key: "assets",
    label: "角色场景",
    stageKeys: ["assets"],
  },
  {
    key: "storyboard",
    label: "分镜镜头",
    stageKeys: ["storyboard", "generation"],
  },
  {
    key: "delivery",
    label: "审片成片",
    stageKeys: ["review", "delivery"],
  },
];

function resolveGroupTone(groupStages: WorkbenchStage[]): WorkbenchTone {
  if (groupStages.some((stage) => stage.tone === "danger")) return "danger";
  if (groupStages.some((stage) => stage.tone === "warning")) return "warning";
  if (groupStages.every((stage) => stage.state === "ready")) return "success";
  return "info";
}

function resolveStateLabel(groupStages: WorkbenchStage[], tone: WorkbenchTone): string {
  if (tone === "danger") return "需要处理";
  if (tone === "warning") return "等待补齐";
  if (tone === "success") return "已就绪";
  const inProgress = groupStages.find((stage) => stage.state === "in_progress");
  return inProgress?.stateLabel ?? "待继续";
}

function resolveEntryStage(groupStages: WorkbenchStage[]): StageKey {
  return (
    groupStages.find((stage) => stage.state !== "ready")?.key ?? groupStages.at(-1)?.key ?? "story"
  );
}

export function buildWorkbenchPipelineGroups(stages: WorkbenchStage[]): WorkbenchPipelineGroup[] {
  return PIPELINE_GROUPS.map((definition, index) => {
    const groupStages = definition.stageKeys
      .map((key) => stages.find((stage) => stage.key === key))
      .filter((stage): stage is WorkbenchStage => Boolean(stage));
    const tone = resolveGroupTone(groupStages);
    return {
      key: definition.key,
      index: index + 1,
      label: definition.label,
      stageKeys: definition.stageKeys,
      stageKeysLabel: groupStages.map((stage) => stage.shortLabel).join(" · "),
      entryStage: resolveEntryStage(groupStages),
      stateLabel: resolveStateLabel(groupStages, tone),
      tone,
      complete: groupStages.every((stage) => stage.state === "ready"),
    };
  });
}

export function pipelineKeyForStage(stageKey: StageKey): WorkbenchPipelineKey {
  return PIPELINE_GROUPS.find((group) => group.stageKeys.includes(stageKey))?.key ?? "script";
}
