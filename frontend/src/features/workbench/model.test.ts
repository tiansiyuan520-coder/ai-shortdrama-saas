import { describe, expect, it } from "vitest";

import type { AgentApproval } from "../agent/types";
import type { ExportSource, ProductionExport } from "../exports/types";
import type {
  ArtifactStable,
  ContinuityIssue,
  ReviewDecision,
  StablePrompt,
} from "../governance/types";
import type { ImageGenerationJob } from "../media-generation/types";
import type {
  EpisodeOutlineVersion,
  SourceDocument,
  StoryBibleVersion,
  StructuredScriptVersion,
} from "../story/types";
import type { StableItem, StoryboardVersion } from "../storyboard/types";
import type { Episode, Script, StudioAsset } from "../studio/types";
import type { ProductionTask } from "../tasks/types";
import {
  allowedShotIdsForCurrentStoryboard,
  buildInspectorContext,
  buildNextAction,
  buildWorkbenchTaskSignals,
  buildWorkbenchStages,
  currentEpisodeFrom,
  isStageKey,
  resolveStageKey,
  stageForProductionTask,
  type WorkbenchSnapshot,
} from "./model";

function asRow<T>(value: Partial<T>): T {
  return value as unknown as T;
}

function baseSnapshot(overrides: Partial<WorkbenchSnapshot> = {}): WorkbenchSnapshot {
  return {
    scripts: [],
    episodes: [],
    assets: [],
    sourceDocuments: [],
    storyBibleVersions: [],
    characterBibles: [],
    episodeOutlineVersions: [],
    structuredScriptVersions: [],
    scenes: [],
    shots: [],
    storyboards: [],
    currentStoryboardVersion: null,
    currentShotVersion: null,
    imageJobs: [],
    videoJobs: [],
    tasks: [],
    approvals: [],
    prompts: [],
    reviews: [],
    issues: [],
    artifacts: [],
    exportSources: [],
    exports: [],
    profiles: [],
    currentScriptId: null,
    currentEpisodeId: null,
    currentAssetId: null,
    currentStoryboardId: null,
    currentShotId: null,
    ...overrides,
  };
}

function script(id = "script-1", content = "正文"): Script {
  return asRow<Script>({
    id,
    project_id: "project-1",
    title: "现有剧本",
    description: "",
    content,
    status: "draft",
    current_revision: 2,
    created_at: "2026-12-01T00:00:00Z",
    updated_at: "2026-12-01T00:00:00Z",
  });
}

function episode(
  id = "episode-1",
  scriptId = "script-1",
  content = "",
  status: Episode["status"] = "draft",
): Episode {
  return asRow<Episode>({
    id,
    project_id: "project-1",
    script_id: scriptId,
    episode_no: 1,
    order_index: 0,
    title: "开场",
    summary: "",
    content,
    duration_seconds: 90,
    status,
    created_at: "2026-12-01T00:00:00Z",
    updated_at: "2026-12-01T00:00:00Z",
  });
}

function asset(id: string, type: StudioAsset["asset_type"]): StudioAsset {
  return asRow<StudioAsset>({
    id,
    project_id: "project-1",
    asset_type: type,
    name: `${type}-${id}`,
    current_version_id: `${id}-version`,
    current_version_no: 1,
    status: "active",
    episodes: [],
  });
}

function storyBible(): StoryBibleVersion {
  return asRow<StoryBibleVersion>({
    id: "story-bible-version-1",
    story_bible_id: "story-bible-1",
    version_no: 1,
    premise: "一名执行者在最后一次任务中发现真相。",
    logline: "最后一次任务成为反击起点。",
    theme: "",
    rules: [],
  });
}

function outline(): EpisodeOutlineVersion {
  return asRow<EpisodeOutlineVersion>({
    id: "outline-version-1",
    episode_outline_id: "outline-1",
    version_no: 1,
    title: "开场",
    summary: "主角接到任务并发现异常。",
    core_event: "档案被调包。",
    characters: [],
    sources: [],
  });
}

function structuredScript(): StructuredScriptVersion {
  return asRow<StructuredScriptVersion>({
    id: "structured-version-1",
    structured_script_id: "structured-1",
    episode_id: "episode-1",
    version_no: 1,
    format_tier: "STRUCTURED",
    scenes: [{ scene_key: "scene-1", blocks: [] }] as unknown as StructuredScriptVersion["scenes"],
  });
}

function task(
  id: string,
  status: ProductionTask["status"],
  title = `任务 ${id}`,
  taskType = "MEDIA_IMAGE_GENERATE",
): ProductionTask {
  return asRow<ProductionTask>({
    id,
    project_id: "project-1",
    task_type: taskType,
    title,
    target_type: "SHOT",
    target_id: "shot-1",
    status,
    created_at: "2026-12-01T00:00:00Z",
    updated_at: "2026-12-01T00:00:00Z",
  });
}

function approval(id = "approval-1", runId = "run-1"): AgentApproval {
  return asRow<AgentApproval>({
    id,
    project_id: "project-1",
    run_id: runId,
    invocation_id: "invocation-1",
    status: "pending",
    impact_summary: "将创建一个镜头版本",
  });
}

function imageJob(status: ImageGenerationJob["status"], id = "job-1"): ImageGenerationJob {
  return asRow<ImageGenerationJob>({
    id,
    project_id: "project-1",
    production_task_id: "task-1",
    target_type: "SHOT",
    target_id: "shot-1",
    target_version_id: "shot-version-1",
    model_key: "model-1",
    status,
  });
}

function stableItem(
  id: string,
  kind: StableItem["episode_id"],
  overrides: Partial<StableItem> = {},
): StableItem {
  return asRow<StableItem>({
    id,
    project_id: "project-1",
    episode_id: kind,
    name: id,
    item_order: 0,
    status: "ACTIVE",
    current_version_id: `${id}-version`,
    revision: 1,
    created_at: "2026-12-01T00:00:00Z",
    updated_at: "2026-12-01T00:00:00Z",
    ...overrides,
  });
}

function prompt(): StablePrompt {
  return asRow<StablePrompt>({
    id: "prompt-1",
    project_id: "project-1",
    name: "镜头描述",
    target_type: "SHOT",
    target_id: "shot-1",
    status: "ACTIVE",
  });
}

function review(decision: ReviewDecision["decision"]): ReviewDecision {
  return asRow<ReviewDecision>({
    id: "review-1",
    project_id: "project-1",
    target_type: "SHOT_VERSION",
    target_id: "shot-version-1",
    target_version_id: "shot-version-1",
    review_type: "SHOT",
    decision,
    note: decision === "APPROVED" ? "通过" : "需要调整",
    evidence: [],
  });
}

function issue(status: ContinuityIssue["status"] = "OPEN"): ContinuityIssue {
  return asRow<ContinuityIssue>({
    id: "issue-1",
    project_id: "project-1",
    episode_id: "episode-1",
    issue_type: "CONTINUITY",
    severity: "HIGH",
    description: "角色服装与前镜不一致",
    status,
    evidence: [],
  });
}

function artifact(status: ArtifactStable["currency_status"]): ArtifactStable {
  return asRow<ArtifactStable>({
    id: "artifact-1",
    project_id: "project-1",
    name: "镜头结果",
    artifact_type: "IMAGE",
    target_type: "SHOT",
    target_id: "shot-1",
    currency_status: status,
    status: status === "CURRENT" ? "ACTIVE" : "STALE",
  });
}

function productionExport(): ProductionExport {
  return asRow<ProductionExport>({
    id: "export-1",
    project_id: "project-1",
    name: "交付包",
    status: "ACTIVE",
    revision: 1,
    current_version_id: "export-version-1",
    current_version: {
      id: "export-version-1",
      version_no: 1,
      item_count: 3,
    } as unknown as ProductionExport["current_version"],
  });
}

function readySnapshot(): WorkbenchSnapshot {
  return baseSnapshot({
    scripts: [script()],
    episodes: [episode("episode-1", "script-1", "已有正文", "ready")],
    assets: [asset("character-1", "character"), asset("scene-1", "scene"), asset("prop-1", "prop")],
    sourceDocuments: [
      asRow<SourceDocument>({
        id: "source-1",
        title: "故事源文",
        source_kind: "IDEA",
        current_version_id: "source-version-1",
        status: "ACTIVE",
      }),
    ],
    storyBibleVersions: [storyBible()],
    episodeOutlineVersions: [outline()],
    structuredScriptVersions: [structuredScript()],
    scenes: [stableItem("scene-1", "episode-1")],
    shots: [
      stableItem("shot-1", "episode-1", {
        current_version_id: "shot-version-1",
      }),
    ],
    storyboards: [
      stableItem("storyboard-1", "episode-1", {
        current_version_id: "storyboard-version-1",
      }),
    ],
    currentStoryboardVersion: asRow<StoryboardVersion>({
      id: "storyboard-version-1",
      storyboard_id: "storyboard-1",
      version_no: 1,
      title: "故事板",
      panels: [
        {
          id: "panel-1",
          panel_order: 0,
          shot_version_id: "shot-version-1",
          composition: "中景",
          media: [],
        },
      ],
    }),
    prompts: [prompt()],
    reviews: [review("APPROVED")],
    artifacts: [artifact("CURRENT")],
    imageJobs: [imageJob("SUCCEEDED")],
    exports: [productionExport()],
    exportSources: [
      asRow<ExportSource>({
        source_type: "SHOT_VERSION",
        source_id: "shot-1",
        source_version_id: "shot-version-1",
        label: "镜头",
      }),
    ],
    currentScriptId: "script-1",
    currentEpisodeId: "episode-1",
    currentStoryboardId: "storyboard-1",
    currentShotId: "shot-1",
    currentAssetId: "character-1",
  });
}

describe("standard workbench stage rules", () => {
  it("defines the eight deterministic stages and validates deep-link keys", () => {
    const stages = buildWorkbenchStages(baseSnapshot());

    expect(stages.map((stage) => stage.label)).toEqual([
      "故事与源文",
      "人物 / 场景 / 道具",
      "剧本",
      "分集",
      "分镜",
      "镜头生成",
      "审片",
      "合成与交付",
    ]);
    expect(isStageKey("review")).toBe(true);
    expect(resolveStageKey("not-a-stage", "story")).toBe("story");
    expect(resolveStageKey("generation", "story")).toBe("generation");
  });

  it("uses missing and in-progress states instead of synthetic percentages", () => {
    const stages = buildWorkbenchStages(
      baseSnapshot({
        scripts: [script()],
        episodes: [episode()],
        assets: [asset("character-1", "character")],
      }),
    );

    expect(stages.find((stage) => stage.key === "story")?.state).toBe("in_progress");
    expect(stages.find((stage) => stage.key === "assets")?.state).toBe("in_progress");
    expect(stages.find((stage) => stage.key === "storyboard")?.state).toBe("missing");
    expect(stages.every((stage) => !stage.stateLabel.includes("%"))).toBe(true);
  });

  it("maps only media tasks into generation and keeps global approvals out of review", () => {
    const unrelatedSignals = buildWorkbenchStages(
      baseSnapshot({
        scripts: [script()],
        episodes: [episode()],
        prompts: [prompt()],
        tasks: [
          task("failed-validate", "FAILED", "描述校验失败", "PROMPT_VALIDATE"),
          task("running-governance", "RUNNING", "治理检查运行中", "GOVERNANCE_VALIDATE"),
          task(
            "pending-artifact",
            "WAITING_APPROVAL",
            "结果复核待审批",
            "ARTIFACT_RECURRENCY_CHECK",
          ),
        ],
        approvals: [approval()],
      }),
    );
    expect(unrelatedSignals.find((stage) => stage.key === "generation")?.state).toBe("missing");
    expect(unrelatedSignals.find((stage) => stage.key === "review")?.state).toBe("in_progress");

    const mediaTaskFailed = buildWorkbenchStages(
      baseSnapshot({
        scripts: [script()],
        episodes: [episode()],
        tasks: [task("failed-media", "FAILED")],
      }),
    );
    expect(mediaTaskFailed.find((stage) => stage.key === "generation")?.state).toBe("failed");

    const mediaTaskWaiting = buildWorkbenchStages(
      baseSnapshot({
        scripts: [script()],
        episodes: [episode()],
        tasks: [task("waiting-media", "WAITING_APPROVAL")],
      }),
    );
    expect(mediaTaskWaiting.find((stage) => stage.key === "generation")?.state).toBe(
      "pending_approval",
    );

    const mediaJobFailed = buildWorkbenchStages(
      baseSnapshot({
        scripts: [script()],
        episodes: [episode()],
        imageJobs: [imageJob("FAILED")],
      }),
    );
    expect(mediaJobFailed.find((stage) => stage.key === "generation")?.state).toBe("failed");

    const mediaJobRunning = buildWorkbenchStages(
      baseSnapshot({
        scripts: [script()],
        episodes: [episode()],
        imageJobs: [imageJob("SUBMITTED")],
      }),
    );
    expect(mediaJobRunning.find((stage) => stage.key === "generation")?.state).toBe("in_progress");

    expect(stageForProductionTask("MEDIA_IMAGE_GENERATE")).toBe("generation");
    expect(stageForProductionTask("MEDIA_VIDEO_GENERATE")).toBe("generation");
    expect(stageForProductionTask("PROMPT_VALIDATE")).toBeNull();
    expect(stageForProductionTask("GENERIC")).toBeNull();
    expect(stageForProductionTask("UNKNOWN_TASK")).toBeNull();
  });

  it("marks open continuity issues and stale artifacts as blocked states", () => {
    const stages = buildWorkbenchStages(
      baseSnapshot({
        scripts: [script()],
        episodes: [episode()],
        issues: [issue()],
        artifacts: [artifact("STALE")],
        reviews: [review("APPROVED")],
      }),
    );

    expect(stages.find((stage) => stage.key === "script")?.state).toBe("blocked");
    expect(stages.find((stage) => stage.key === "review")?.state).toBe("blocked");
    expect(stages.find((stage) => stage.key === "delivery")?.state).toBe("blocked");
  });

  it("selects the real current episode and keeps failed task as the first safe action", () => {
    const snapshot = readySnapshot();
    expect(currentEpisodeFrom(snapshot.episodes, "episode-1", "script-1")?.id).toBe("episode-1");

    snapshot.tasks = [task("task-1", "FAILED", "图片生成失败")];
    const stages = buildWorkbenchStages(snapshot);
    const action = buildNextAction(snapshot, stages);
    expect(action).toMatchObject({
      stage: null,
      routeName: "project-production-tasks",
      query: { taskId: "task-1" },
    });
  });

  it("keeps production and Agent approvals separate with correct action routes", () => {
    const productionOnly = baseSnapshot({
      scripts: [script()],
      episodes: [episode()],
      tasks: [task("task-approval", "WAITING_APPROVAL", "制作待审批", "PROMPT_VALIDATE")],
    });
    const productionSignals = buildWorkbenchTaskSignals(
      productionOnly.tasks,
      productionOnly.approvals,
    );
    expect(productionSignals).toMatchObject({
      productionApprovalCount: 1,
      agentApprovalCount: 0,
      firstProductionApprovalTaskId: "task-approval",
      firstAgentApprovalRunId: null,
    });
    expect(buildNextAction(productionOnly, buildWorkbenchStages(productionOnly))).toMatchObject({
      stage: null,
      routeName: "project-production-tasks",
      query: { taskId: "task-approval" },
    });

    const agentOnly = baseSnapshot({
      scripts: [script()],
      episodes: [episode()],
      approvals: [approval("approval-only", "run-agent-only")],
    });
    const agentSignals = buildWorkbenchTaskSignals(agentOnly.tasks, agentOnly.approvals);
    expect(agentSignals).toMatchObject({
      productionApprovalCount: 0,
      agentApprovalCount: 1,
      firstProductionApprovalTaskId: null,
      firstAgentApprovalRunId: "run-agent-only",
    });
    expect(buildNextAction(agentOnly, buildWorkbenchStages(agentOnly))).toMatchObject({
      stage: null,
      routeName: "project-agent",
      query: { runId: "run-agent-only" },
    });

    const both = baseSnapshot({
      scripts: [script()],
      episodes: [episode()],
      tasks: [task("task-both", "WAITING_APPROVAL", "制作待审批", "PROMPT_VALIDATE")],
      approvals: [approval("approval-both", "run-both")],
    });
    const bothSignals = buildWorkbenchTaskSignals(both.tasks, both.approvals);
    expect(bothSignals).toMatchObject({
      productionApprovalCount: 1,
      agentApprovalCount: 1,
    });
    expect(buildNextAction(both, buildWorkbenchStages(both))).toMatchObject({
      stage: null,
      routeName: "project-production-tasks",
      query: { taskId: "task-both" },
    });

    const mixed = baseSnapshot({
      tasks: [
        task("failed-global", "FAILED", "失败任务", "PROMPT_VALIDATE"),
        task("blocked-global", "BLOCKED", "阻塞任务", "PROMPT_VALIDATE"),
        task("running-global", "RUNNING", "运行任务", "GOVERNANCE_VALIDATE"),
        task("production-approval", "WAITING_APPROVAL", "制作待审批", "PROMPT_VALIDATE"),
      ],
      approvals: [approval("agent-approval", "agent-run")],
    });
    expect(buildWorkbenchTaskSignals(mixed.tasks, mixed.approvals)).toMatchObject({
      failedCount: 1,
      blockedCount: 1,
      runningCount: 1,
      productionApprovalCount: 1,
      agentApprovalCount: 1,
    });
  });

  it("computes next action from real missing data before generated media", () => {
    const emptyStages = buildWorkbenchStages(baseSnapshot());
    expect(buildNextAction(baseSnapshot(), emptyStages)).toMatchObject({
      stage: "story",
      routeName: "project-story",
    });

    const noEpisode = baseSnapshot({ scripts: [script()], storyBibleVersions: [storyBible()] });
    expect(buildNextAction(noEpisode, buildWorkbenchStages(noEpisode))).toMatchObject({
      stage: "episodes",
      routeName: "project-episodes",
      query: { create: "1" },
    });
  });

  it("produces only server-compatible context selections from loaded real IDs", () => {
    const snapshot = readySnapshot();
    const inspector = buildInspectorContext(snapshot, "测试项目", "AI 真人短剧", "都市写实");

    expect(inspector.agentContext).toEqual([
      { target_type: "SCRIPT", target_id: "script-1", role: "REFERENCE" },
      { target_type: "EPISODE", target_id: "episode-1", role: "PRIMARY" },
      {
        target_type: "STORYBOARD",
        target_id: "storyboard-1",
        target_version_id: "storyboard-version-1",
        role: "REFERENCE",
      },
      {
        target_type: "SHOT",
        target_id: "shot-1",
        target_version_id: "shot-version-1",
        role: "PRIMARY",
      },
      {
        target_type: "ASSET",
        target_id: "character-1",
        target_version_id: "character-1-version",
        role: "REFERENCE",
      },
    ]);
    expect(inspector.agentLabels).toContain("项目 · 测试项目");
    expect(inspector.agentLabels.every((label) => !label.includes("undefined"))).toBe(true);
  });

  it("allows only shots linked through the current storyboard version", () => {
    const snapshot = readySnapshot();
    const allowed = allowedShotIdsForCurrentStoryboard(
      snapshot.currentStoryboardVersion,
      snapshot.shots,
    );

    expect(allowed).toEqual(["shot-1"]);
    expect(
      allowedShotIdsForCurrentStoryboard(null, [
        stableItem("shot-2", "episode-1", { current_version_id: "shot-version-2" }),
      ]),
    ).toEqual([]);
  });

  it("uses route params for episode-scoped editors and query only for page context", () => {
    const stages = buildWorkbenchStages(readySnapshot());
    const scriptStage = stages.find((stage) => stage.key === "script");

    expect(scriptStage?.routeName).toBe("project-episode-script");
    expect(scriptStage?.params).toEqual({ episodeId: "episode-1" });
    expect(scriptStage?.query).toBeUndefined();
    expect(scriptStage?.links.find((link) => link.label === "分集大纲")).toMatchObject({
      routeName: "project-episode-outline",
      params: { episodeId: "episode-1" },
    });
  });

  it("maps delivery only after a real current export version exists", () => {
    const ready = readySnapshot();
    const stages = buildWorkbenchStages(ready);

    expect(stages.find((stage) => stage.key === "delivery")?.state).toBe("ready");
    const noExport = baseSnapshot({
      scripts: [script()],
      episodes: [episode()],
      exportSources: [
        asRow<ExportSource>({
          source_type: "SHOT_VERSION",
          source_id: "shot-1",
          source_version_id: "shot-version-1",
          label: "镜头",
        }),
      ],
    });
    expect(buildWorkbenchStages(noExport).find((stage) => stage.key === "delivery")?.state).toBe(
      "in_progress",
    );
  });
});
