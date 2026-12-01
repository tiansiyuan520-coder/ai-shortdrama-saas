import type { AgentApproval, AgentContextSelection, AgentProfile } from "../agent/types";
import type { ExportSource, ProductionExport } from "../exports/types";
import type { ImageGenerationJob, VideoGenerationJob } from "../media-generation/types";
import type {
  ArtifactStable,
  ContinuityIssue,
  ReviewDecision,
  StablePrompt,
} from "../governance/types";
import type {
  CharacterBible,
  EpisodeOutlineVersion,
  SourceDocument,
  StoryBibleVersion,
  StructuredScriptVersion,
} from "../story/types";
import type { ShotVersion, StableItem, StoryboardVersion } from "../storyboard/types";
import type { Episode, Script, StudioAsset } from "../studio/types";
import type { ProductionTask } from "../tasks/types";

export type StageKey =
  "story" | "assets" | "script" | "episodes" | "storyboard" | "generation" | "review" | "delivery";

export type StageState =
  "ready" | "in_progress" | "missing" | "failed" | "blocked" | "pending_approval";

export type WorkbenchTone = "neutral" | "success" | "warning" | "danger" | "info";

export type WorkbenchRoute = {
  routeName: string;
  params?: Record<string, string>;
  query?: Record<string, string>;
};

export type WorkbenchFact = {
  label: string;
  value: string;
  tone?: WorkbenchTone;
};

export type WorkbenchObject = {
  label: string;
  detail: string;
  status?: string;
  tone?: WorkbenchTone;
};

export type WorkbenchStage = WorkbenchRoute & {
  key: StageKey;
  index: number;
  label: string;
  shortLabel: string;
  description: string;
  state: StageState;
  stateLabel: string;
  tone: WorkbenchTone;
  actionLabel: string;
  facts: WorkbenchFact[];
  missing: string[];
  objects: WorkbenchObject[];
  links: Array<WorkbenchRoute & { label: string }>;
};

export type WorkbenchNextAction = WorkbenchRoute & {
  stage: StageKey | null;
  title: string;
  description: string;
  label: string;
};

export type WorkbenchTaskSignals = {
  failedCount: number;
  blockedCount: number;
  runningCount: number;
  productionApprovalCount: number;
  agentApprovalCount: number;
  firstFailedTaskId: string | null;
  firstBlockedTaskId: string | null;
  firstRunningTaskId: string | null;
  firstProductionApprovalTaskId: string | null;
  firstAgentApprovalRunId: string | null;
};

export type WorkbenchSnapshot = {
  scripts: Script[];
  episodes: Episode[];
  assets: StudioAsset[];
  sourceDocuments: SourceDocument[];
  storyBibleVersions: StoryBibleVersion[];
  characterBibles: CharacterBible[];
  episodeOutlineVersions: EpisodeOutlineVersion[];
  structuredScriptVersions: StructuredScriptVersion[];
  scenes: StableItem[];
  shots: StableItem[];
  storyboards: StableItem[];
  currentStoryboardVersion: StoryboardVersion | null;
  currentShotVersion: ShotVersion | null;
  imageJobs: ImageGenerationJob[];
  videoJobs: VideoGenerationJob[];
  tasks: ProductionTask[];
  approvals: AgentApproval[];
  prompts: StablePrompt[];
  reviews: ReviewDecision[];
  issues: ContinuityIssue[];
  artifacts: ArtifactStable[];
  exportSources: ExportSource[];
  exports: ProductionExport[];
  profiles: AgentProfile[];
  currentScriptId: string | null;
  currentEpisodeId: string | null;
  currentAssetId: string | null;
  currentStoryboardId: string | null;
  currentShotId: string | null;
};

export type InspectorContext = {
  projectName: string;
  productionTypeLabel: string;
  styleLabel: string;
  perspective: string;
  script: Script | null;
  episode: Episode | null;
  storyboard: StableItem | null;
  shot: StableItem | null;
  asset: StudioAsset | null;
  upstream: WorkbenchFact[];
  downstream: WorkbenchFact[];
  agentLabels: string[];
  agentContext: AgentContextSelection[];
};

const STAGE_LABELS: Record<StageKey, { label: string; short: string; description: string }> = {
  story: {
    label: "故事与源文",
    short: "故事",
    description: "准备灵感、小说、已有剧本与故事圣经。",
  },
  assets: {
    label: "人物 / 场景 / 道具",
    short: "资产",
    description: "建立可以跨分集复用的角色、场景和道具资料。",
  },
  script: {
    label: "剧本",
    short: "剧本",
    description: "核对本集大纲、正文和结构化剧本的真实版本。",
  },
  episodes: {
    label: "分集",
    short: "分集",
    description: "确认剧本归属、分集顺序和当前制作集。",
  },
  storyboard: {
    label: "分镜",
    short: "分镜",
    description: "把本集内容组织成场景、事件、镜头和故事板。",
  },
  generation: {
    label: "镜头生成",
    short: "生成",
    description: "使用已配置的真实媒体任务生成图片或视频结果。",
  },
  review: {
    label: "审片",
    short: "审片",
    description: "处理待确认、审核、连续性问题与失效结果。",
  },
  delivery: {
    label: "合成与交付",
    short: "交付",
    description: "选择真实业务版本，校验并导出项目交付包。",
  },
};

const STAGE_ORDER: StageKey[] = [
  "story",
  "assets",
  "script",
  "episodes",
  "storyboard",
  "generation",
  "review",
  "delivery",
];

const STAGE_STATE_LABELS: Record<StageState, string> = {
  ready: "已有资料",
  in_progress: "进行中",
  missing: "缺失项",
  failed: "有失败",
  blocked: "待处理",
  pending_approval: "待审批",
};

const STAGE_STATE_TONES: Record<StageState, WorkbenchTone> = {
  ready: "success",
  in_progress: "info",
  missing: "warning",
  failed: "danger",
  blocked: "danger",
  pending_approval: "warning",
};

const ACTIVE_JOB_STATUSES = new Set([
  "QUEUED",
  "SUBMITTING",
  "SUBMITTED",
  "DOWNLOADING",
  "COMMITTING",
  "SIMULATING",
]);

const FAILED_JOB_STATUSES = new Set(["FAILED", "DOWNLOAD_FAILED", "TIMED_OUT"]);

export const PRODUCTION_TASK_STAGE_MAP: Record<string, StageKey | null> = {
  MEDIA_IMAGE_GENERATE: "generation",
  MEDIA_VIDEO_GENERATE: "generation",
  PROMPT_VALIDATE: null,
  GOVERNANCE_VALIDATE: null,
  ARTIFACT_RECURRENCY_CHECK: null,
  STALE_PROPAGATE: null,
  GENERIC: null,
};

export function stageForProductionTask(taskType: string): StageKey | null {
  return PRODUCTION_TASK_STAGE_MAP[taskType.toUpperCase()] ?? null;
}

export function buildWorkbenchTaskSignals(
  tasks: ProductionTask[],
  approvals: AgentApproval[],
): WorkbenchTaskSignals {
  const failedTask = tasks.find((task) => task.status === "FAILED");
  const blockedTask = tasks.find((task) => task.status === "BLOCKED");
  const runningTask = tasks.find((task) => task.status === "RUNNING");
  const productionApprovalTask = tasks.find((task) => task.status === "WAITING_APPROVAL");
  const agentApproval = approvals.find((approval) => approval.status === "pending");
  return {
    failedCount: tasks.filter((task) => task.status === "FAILED").length,
    blockedCount: tasks.filter((task) => task.status === "BLOCKED").length,
    runningCount: tasks.filter((task) => task.status === "RUNNING").length,
    productionApprovalCount: tasks.filter((task) => task.status === "WAITING_APPROVAL").length,
    agentApprovalCount: approvals.filter((approval) => approval.status === "pending").length,
    firstFailedTaskId: failedTask?.id ?? null,
    firstBlockedTaskId: blockedTask?.id ?? null,
    firstRunningTaskId: runningTask?.id ?? null,
    firstProductionApprovalTaskId: productionApprovalTask?.id ?? null,
    firstAgentApprovalRunId: agentApproval?.run_id ?? null,
  };
}

export function isStageKey(value: unknown): value is StageKey {
  return typeof value === "string" && STAGE_ORDER.includes(value as StageKey);
}

export function resolveStageKey(value: unknown, fallback: StageKey): StageKey {
  return isStageKey(value) ? value : fallback;
}

export function currentEpisodeFrom(
  episodes: Episode[],
  episodeId: string | null,
  scriptId: string | null,
): Episode | null {
  if (episodeId) {
    const selected = episodes.find((episode) => episode.id === episodeId);
    if (selected) return selected;
  }
  const ordered = [...episodes].sort((left, right) => left.order_index - right.order_index);
  return (
    (scriptId ? ordered.find((episode) => episode.script_id === scriptId) : null) ??
    ordered.find((episode) => episode.status !== "final" && episode.status !== "archived") ??
    ordered[0] ??
    null
  );
}

function countOpenIssues(issues: ContinuityIssue[]): number {
  return issues.filter((issue) => issue.status === "OPEN" || issue.status === "ACKNOWLEDGED")
    .length;
}

function countDecisions(reviews: ReviewDecision[], decision: ReviewDecision["decision"]): number {
  return reviews.filter((review) => review.decision === decision).length;
}

function truncateText(value: string, length = 72): string {
  const compact = value.replace(/\s+/g, " ").trim();
  return compact.length > length ? `${compact.slice(0, length)}…` : compact;
}

function latestVersion<T extends { version_no: number }>(versions: T[]): T | null {
  return [...versions].sort((left, right) => right.version_no - left.version_no)[0] ?? null;
}

function route(
  routeName: string,
  query?: Record<string, string>,
  params?: Record<string, string>,
): WorkbenchRoute {
  return {
    routeName,
    ...(query ? { query } : {}),
    ...(params ? { params } : {}),
  };
}

function stage(
  key: StageKey,
  input: Omit<
    WorkbenchStage,
    "key" | "index" | "label" | "shortLabel" | "description" | "stateLabel" | "tone"
  > & { state: StageState },
): WorkbenchStage {
  const labels = STAGE_LABELS[key];
  return {
    ...input,
    key,
    index: STAGE_ORDER.indexOf(key) + 1,
    label: labels.label,
    shortLabel: labels.short,
    description: labels.description,
    stateLabel: STAGE_STATE_LABELS[input.state],
    tone: STAGE_STATE_TONES[input.state],
  };
}

function fact(label: string, value: string, tone: WorkbenchTone = "neutral"): WorkbenchFact {
  return { label, value, tone };
}

function object(
  label: string,
  detail: string,
  status?: string,
  tone: WorkbenchTone = "neutral",
): WorkbenchObject {
  return { label, detail, status, tone };
}

export function buildWorkbenchStages(snapshot: WorkbenchSnapshot): WorkbenchStage[] {
  const currentEpisode = currentEpisodeFrom(
    snapshot.episodes,
    snapshot.currentEpisodeId,
    snapshot.currentScriptId,
  );
  const currentScript =
    snapshot.scripts.find((item) => item.id === snapshot.currentScriptId) ??
    (currentEpisode
      ? snapshot.scripts.find((item) => item.id === currentEpisode.script_id)
      : null) ??
    null;
  const currentStoryboard =
    snapshot.storyboards.find((item) => item.id === snapshot.currentStoryboardId) ?? null;
  const latestOutline = latestVersion(snapshot.episodeOutlineVersions);
  const latestStructured = latestVersion(snapshot.structuredScriptVersions);
  const failedJobs = [...snapshot.imageJobs, ...snapshot.videoJobs].filter((job) =>
    FAILED_JOB_STATUSES.has(job.status),
  );
  const activeJobs = [...snapshot.imageJobs, ...snapshot.videoJobs].filter((job) =>
    ACTIVE_JOB_STATUSES.has(job.status),
  );
  const successfulJobs = [...snapshot.imageJobs, ...snapshot.videoJobs].filter(
    (job) => job.status === "SUCCEEDED" || job.status === "SIMULATED_SUCCEEDED",
  );
  const generationTasks = snapshot.tasks.filter(
    (task) => stageForProductionTask(task.task_type) === "generation",
  );
  const failedGenerationTasks = generationTasks.filter((task) => task.status === "FAILED");
  const runningGenerationTasks = generationTasks.filter((task) => task.status === "RUNNING");
  const waitingGenerationTasks = generationTasks.filter(
    (task) => task.status === "WAITING_APPROVAL",
  );
  const openIssueCount = countOpenIssues(snapshot.issues);
  const rejectedReviewCount =
    countDecisions(snapshot.reviews, "REJECTED") +
    countDecisions(snapshot.reviews, "CHANGES_REQUESTED");
  const staleArtifactCount = snapshot.artifacts.filter(
    (artifact) => artifact.currency_status === "STALE" || artifact.currency_status === "BLOCKED",
  ).length;

  const characterCount = snapshot.assets.filter((item) => item.asset_type === "character").length;
  const sceneCount = snapshot.assets.filter((item) => item.asset_type === "scene").length;
  const propCount = snapshot.assets.filter((item) => item.asset_type === "prop").length;
  const sourceDocumentCount = snapshot.sourceDocuments.length;
  const storyBibleVersionCount = snapshot.storyBibleVersions.length;

  const storyMissing: string[] = [];
  if (!sourceDocumentCount && !snapshot.scripts.length) storyMissing.push("尚未导入源文或建立剧本");
  if (!storyBibleVersionCount) storyMissing.push("尚未建立故事圣经版本");
  if (!snapshot.scripts.length) storyMissing.push("尚未建立项目剧本");
  const storyState: StageState =
    !sourceDocumentCount && !snapshot.scripts.length
      ? "missing"
      : storyBibleVersionCount
        ? "ready"
        : "in_progress";

  const assetMissing: string[] = [];
  if (!characterCount) assetMissing.push("缺少角色资料");
  if (!sceneCount) assetMissing.push("缺少场景资料");
  if (!propCount) assetMissing.push("尚未建立道具资料（按内容可选）");
  const assetState: StageState =
    !characterCount && !sceneCount && !propCount
      ? "missing"
      : characterCount && sceneCount && propCount
        ? "ready"
        : "in_progress";

  const scriptMissing: string[] = [];
  if (!snapshot.scripts.length) scriptMissing.push("缺少项目剧本");
  if (!currentEpisode) scriptMissing.push("尚未选择当前分集");
  if (currentEpisode && !snapshot.episodeOutlineVersions.length) {
    scriptMissing.push("当前集尚无大纲版本");
  }
  if (
    currentEpisode &&
    !snapshot.structuredScriptVersions.length &&
    !currentEpisode.content.trim()
  ) {
    scriptMissing.push("当前集尚无正文或结构化剧本");
  }
  if (currentScript && currentScript.status !== "final") {
    scriptMissing.push("当前剧本尚未定稿");
  }
  const scriptState: StageState = !snapshot.scripts.length
    ? "missing"
    : rejectedReviewCount || openIssueCount
      ? "blocked"
      : snapshot.structuredScriptVersions.length || currentEpisode?.content.trim()
        ? "ready"
        : "in_progress";

  const episodeMissing: string[] = [];
  if (!snapshot.episodes.length) episodeMissing.push("尚未建立分集");
  const episodesWithoutBody = snapshot.episodes.filter((episode) => !episode.content.trim()).length;
  if (episodesWithoutBody) {
    episodeMissing.push(`${episodesWithoutBody} 个分集尚无正文`);
  }
  const episodeState: StageState = !snapshot.episodes.length
    ? "missing"
    : episodesWithoutBody
      ? "in_progress"
      : "ready";

  const storyboardMissing: string[] = [];
  if (!currentEpisode) storyboardMissing.push("尚未选择当前分集");
  if (!snapshot.scenes.length) storyboardMissing.push("当前集尚无场景");
  if (!snapshot.shots.length) storyboardMissing.push("当前集尚无镜头");
  if (!snapshot.storyboards.length) storyboardMissing.push("当前集尚无故事板");
  if (snapshot.storyboards.length && !snapshot.currentStoryboardVersion) {
    storyboardMissing.push("当前故事板尚无版本");
  }
  const storyboardState: StageState = !snapshot.storyboards.length
    ? "missing"
    : snapshot.currentStoryboardVersion?.panels?.length &&
        snapshot.shots.length &&
        snapshot.scenes.length
      ? "ready"
      : "in_progress";

  const generationMissing: string[] = [];
  if (
    !failedJobs.length &&
    !activeJobs.length &&
    !successfulJobs.length &&
    !failedGenerationTasks.length &&
    !runningGenerationTasks.length &&
    !waitingGenerationTasks.length
  ) {
    generationMissing.push("当前项目尚未建立镜头生成任务");
  }
  if (!snapshot.prompts.length) generationMissing.push("尚未建立画面描述");
  const generationState: StageState =
    failedJobs.length || failedGenerationTasks.length
      ? "failed"
      : activeJobs.length || runningGenerationTasks.length
        ? "in_progress"
        : waitingGenerationTasks.length
          ? "pending_approval"
          : successfulJobs.length
            ? "ready"
            : "missing";

  const reviewMissing: string[] = [];
  if (!snapshot.prompts.length && !snapshot.artifacts.length)
    reviewMissing.push("尚无可审核的画面描述或结果版本");
  if (!snapshot.reviews.length) reviewMissing.push("尚无正式审核决定");
  const reviewState: StageState =
    openIssueCount || rejectedReviewCount
      ? "blocked"
      : snapshot.reviews.some((review) => review.decision === "APPROVED")
        ? "ready"
        : snapshot.prompts.length || snapshot.artifacts.length || snapshot.reviews.length
          ? "in_progress"
          : "missing";

  const deliveryMissing: string[] = [];
  if (!snapshot.exports.some((item) => item.current_version_id)) {
    deliveryMissing.push("尚无已验证的交付版本");
  }
  if (!snapshot.exportSources.length) deliveryMissing.push("尚未选择可导出的业务版本");
  if (staleArtifactCount) deliveryMissing.push(`${staleArtifactCount} 个结果版本需要重新制作`);
  const deliveryState: StageState = staleArtifactCount
    ? "blocked"
    : snapshot.exports.some((item) => item.current_version_id)
      ? "ready"
      : snapshot.exportSources.length
        ? "in_progress"
        : "missing";

  const stageLinks = {
    story: [
      { ...route("project-story"), label: "打开故事与源文" },
      { ...route("project-scripts"), label: "打开剧本" },
    ],
    assets: [
      { ...route("project-characters"), label: "角色" },
      { ...route("project-scenes"), label: "场景" },
      { ...route("project-props"), label: "道具" },
    ],
    script: [
      {
        ...route("project-scripts", { scriptId: currentScript?.id ?? "" }),
        label: "剧本页面",
      },
      {
        ...route(
          currentEpisode ? "project-episode-script" : "project-episodes",
          undefined,
          currentEpisode ? { episodeId: currentEpisode.id } : undefined,
        ),
        label: "结构化剧本",
      },
      {
        ...route(
          currentEpisode ? "project-episode-outline" : "project-episodes",
          undefined,
          currentEpisode ? { episodeId: currentEpisode.id } : undefined,
        ),
        label: "分集大纲",
      },
    ],
    episodes: [
      { ...route("project-episodes"), label: "打开分集工作台" },
      { ...route("project-completeness"), label: "解析与连续性" },
    ],
    storyboard: [
      { ...route("project-storyboard"), label: "打开分镜工作台" },
      { ...route("project-production-review"), label: "打开制作审核" },
    ],
    generation: [
      { ...route("project-media-generation"), label: "打开镜头生成" },
      { ...route("project-production-tasks"), label: "打开制作任务" },
    ],
    review: [
      { ...route("project-production-review"), label: "打开制作审核" },
      { ...route("project-agent"), label: "打开 AI 助手" },
    ],
    delivery: [
      { ...route("project-exports"), label: "打开交付导出" },
      { ...route("project-production-review"), label: "返回制作审核" },
    ],
  } satisfies Record<StageKey, Array<WorkbenchRoute & { label: string }>>;

  return [
    stage("story", {
      state: storyState,
      ...route("project-story"),
      actionLabel: "打开故事与源文",
      facts: [
        fact("源文档", `${sourceDocumentCount}`),
        fact("故事圣经版本", `${storyBibleVersionCount}`),
        fact("剧本", `${snapshot.scripts.length}`),
      ],
      missing: storyMissing,
      objects: [
        ...snapshot.sourceDocuments
          .slice(0, 4)
          .map((document) =>
            object(
              document.title,
              `${document.source_kind} · ${document.current_version_id ? "已有当前版本" : "尚无版本"}`,
              document.status,
            ),
          ),
        ...(latestVersion(snapshot.storyBibleVersions)
          ? [
              object(
                `故事圣经 v${latestVersion(snapshot.storyBibleVersions)?.version_no}`,
                truncateText(
                  latestVersion(snapshot.storyBibleVersions)?.logline ??
                    latestVersion(snapshot.storyBibleVersions)?.premise ??
                    "",
                ),
                "当前资料",
              ),
            ]
          : []),
        ...snapshot.scripts
          .slice(0, 4)
          .map((item) => object(item.title, `修订 ${item.current_revision}`, item.status)),
      ],
      links: stageLinks.story,
    }),
    stage("assets", {
      state: assetState,
      ...route("project-characters"),
      actionLabel: "打开资产工作台",
      facts: [
        fact("角色", `${characterCount}`, characterCount ? "success" : "warning"),
        fact("场景", `${sceneCount}`, sceneCount ? "success" : "warning"),
        fact("道具", `${propCount}`, propCount ? "success" : "warning"),
      ],
      missing: assetMissing,
      objects: snapshot.assets
        .slice(0, 8)
        .map((item) =>
          object(
            item.name,
            `${item.asset_type} · ${item.current_version_no ? `版本 v${item.current_version_no}` : "尚无资产版本"}`,
            item.status,
          ),
        ),
      links: stageLinks.assets,
    }),
    stage("script", {
      state: scriptState,
      ...route(
        currentEpisode ? "project-episode-script" : "project-scripts",
        undefined,
        currentEpisode ? { episodeId: currentEpisode.id } : undefined,
      ),
      actionLabel: currentEpisode ? "打开本集结构化剧本" : "打开剧本",
      facts: [
        fact("当前剧本", currentScript?.title ?? "未选择"),
        fact("大纲版本", latestOutline ? `v${latestOutline.version_no}` : "缺失"),
        fact("结构化版本", latestStructured ? `v${latestStructured.version_no}` : "缺失"),
      ],
      missing: scriptMissing,
      objects: [
        ...(latestOutline
          ? [
              object(
                `本集大纲 v${latestOutline.version_no}`,
                truncateText(latestOutline.summary || latestOutline.core_event),
                "已有版本",
                "success" as WorkbenchTone,
              ),
            ]
          : []),
        ...(latestStructured
          ? [
              object(
                `结构化剧本 v${latestStructured.version_no}`,
                `${latestStructured.scenes.length} 场 · ${latestStructured.format_tier}`,
                "已有版本",
                "success" as WorkbenchTone,
              ),
            ]
          : []),
        ...(currentEpisode
          ? [
              object(
                `${currentEpisode.title} 正文`,
                currentEpisode.content.trim()
                  ? truncateText(currentEpisode.content)
                  : "正文为空，可继续补齐",
                currentEpisode.status,
                currentEpisode.content.trim() ? "success" : "warning",
              ),
            ]
          : []),
      ],
      links: stageLinks.script,
    }),
    stage("episodes", {
      state: episodeState,
      ...route("project-episodes"),
      actionLabel: "打开分集工作台",
      facts: [
        fact("分集", `${snapshot.episodes.length}`),
        fact("当前集", currentEpisode ? `EP${currentEpisode.episode_no}` : "未选择"),
        fact("缺少正文", `${episodesWithoutBody}`, episodesWithoutBody ? "warning" : "success"),
      ],
      missing: episodeMissing,
      objects: snapshot.episodes
        .slice(0, 8)
        .map((episode) =>
          object(
            `EP${String(episode.episode_no).padStart(2, "0")} ${episode.title}`,
            `${episode.content.trim() ? "已有正文" : "正文为空"} · ${episode.status}`,
            episode.id === currentEpisode?.id ? "当前集" : undefined,
            episode.content.trim() ? "success" : "warning",
          ),
        ),
      links: stageLinks.episodes,
    }),
    stage("storyboard", {
      state: storyboardState,
      ...route("project-storyboard"),
      actionLabel: "打开分镜工作台",
      facts: [
        fact("场景", `${snapshot.scenes.length}`),
        fact("镜头", `${snapshot.shots.length}`),
        fact("故事板", `${snapshot.storyboards.length}`),
        fact("分格", `${snapshot.currentStoryboardVersion?.panels?.length ?? 0}`),
      ],
      missing: storyboardMissing,
      objects: [
        ...(currentStoryboard
          ? [
              object(
                currentStoryboard.name,
                `${snapshot.currentStoryboardVersion?.panels?.length ?? 0} 个分格`,
                "当前故事板",
                "info" as WorkbenchTone,
              ),
            ]
          : []),
        ...snapshot.scenes.slice(0, 4).map((item) => object(item.name, "场景", item.status)),
        ...snapshot.shots.slice(0, 4).map((item) => object(item.name, "镜头", item.status)),
      ],
      links: stageLinks.storyboard,
    }),
    stage("generation", {
      state: generationState,
      ...route("project-media-generation"),
      actionLabel: "打开镜头生成",
      facts: [
        fact("任务", `${snapshot.imageJobs.length + snapshot.videoJobs.length}`),
        fact("成功结果", `${successfulJobs.length}`, successfulJobs.length ? "success" : "neutral"),
        fact("失败", `${failedJobs.length}`, failedJobs.length ? "danger" : "neutral"),
        fact("进行中", `${activeJobs.length}`, activeJobs.length ? "info" : "neutral"),
      ],
      missing: generationMissing,
      objects: [
        ...[...snapshot.imageJobs, ...snapshot.videoJobs]
          .slice(0, 6)
          .map((job) =>
            object(
              job.id,
              `${job.model_key} · ${job.status}`,
              undefined,
              FAILED_JOB_STATUSES.has(job.status)
                ? "danger"
                : job.status === "SUCCEEDED" || job.status === "SIMULATED_SUCCEEDED"
                  ? "success"
                  : "info",
            ),
          ),
      ],
      links: stageLinks.generation,
    }),
    stage("review", {
      state: reviewState,
      ...route("project-production-review"),
      actionLabel: "打开制作审核",
      facts: [
        fact("画面描述", `${snapshot.prompts.length}`),
        fact("审核决定", `${snapshot.reviews.length}`),
        fact("问题", `${openIssueCount}`, openIssueCount ? "danger" : "success"),
        fact("失效结果", `${staleArtifactCount}`, staleArtifactCount ? "warning" : "success"),
      ],
      missing: reviewMissing,
      objects: [
        ...snapshot.reviews
          .slice(0, 3)
          .map((review) =>
            object(
              `${review.target_type} · ${review.review_type}`,
              truncateText(review.note || review.decision),
              review.decision,
              review.decision === "APPROVED" ? "success" : "danger",
            ),
          ),
        ...snapshot.issues
          .slice(0, 3)
          .map((issue) =>
            object(
              issue.description,
              `${issue.issue_type} · ${issue.severity}`,
              issue.status,
              issue.status === "OPEN" ? "danger" : "neutral",
            ),
          ),
        ...snapshot.artifacts
          .slice(0, 3)
          .map((artifact) =>
            object(
              artifact.name,
              artifact.artifact_type,
              artifact.currency_status,
              artifact.currency_status === "CURRENT" ? "success" : "warning",
            ),
          ),
      ],
      links: stageLinks.review,
    }),
    stage("delivery", {
      state: deliveryState,
      ...route("project-exports"),
      actionLabel: "打开交付导出",
      facts: [
        fact("可导出版本", `${snapshot.exportSources.length}`),
        fact("交付包", `${snapshot.exports.length}`),
        fact("失效结果", `${staleArtifactCount}`, staleArtifactCount ? "warning" : "success"),
      ],
      missing: deliveryMissing,
      objects: snapshot.exports
        .slice(0, 6)
        .map((item) =>
          object(
            item.name,
            item.current_version
              ? `v${item.current_version.version_no} · ${item.current_version.item_count} 项`
              : "尚无版本",
            item.status,
            item.current_version_id ? "success" : "warning",
          ),
        ),
      links: stageLinks.delivery,
    }),
  ];
}

export function buildNextAction(
  snapshot: WorkbenchSnapshot,
  stages: WorkbenchStage[],
): WorkbenchNextAction {
  const currentEpisode = currentEpisodeFrom(
    snapshot.episodes,
    snapshot.currentEpisodeId,
    snapshot.currentScriptId,
  );
  const stageByKey = (key: StageKey) => stages.find((item) => item.key === key) as WorkbenchStage;
  const taskSignals = buildWorkbenchTaskSignals(snapshot.tasks, snapshot.approvals);
  const failedTask = snapshot.tasks.find((task) => task.id === taskSignals.firstFailedTaskId);
  const blockedTask = snapshot.tasks.find((task) => task.id === taskSignals.firstBlockedTaskId);
  const productionApprovalTask = snapshot.tasks.find(
    (task) => task.id === taskSignals.firstProductionApprovalTaskId,
  );
  const agentApproval = snapshot.approvals.find(
    (approval) => approval.run_id === taskSignals.firstAgentApprovalRunId,
  );
  const openIssue = snapshot.issues.find(
    (issue) => issue.status === "OPEN" || issue.status === "ACKNOWLEDGED",
  );
  const rejectedReview = snapshot.reviews.find(
    (review) => review.decision === "REJECTED" || review.decision === "CHANGES_REQUESTED",
  );
  const hasGeneratedMedia = [...snapshot.imageJobs, ...snapshot.videoJobs].some(
    (job) => job.status === "SUCCEEDED" || job.status === "SIMULATED_SUCCEEDED",
  );

  if (failedTask) {
    return {
      ...route("project-production-tasks", { taskId: failedTask.id }),
      stage: null,
      title: `处理失败任务：${failedTask.title}`,
      description: failedTask.error_summary || "查看真实失败原因，再决定重试或调整输入。",
      label: "打开任务",
    };
  }

  if (blockedTask) {
    return {
      ...route("project-production-tasks", { taskId: blockedTask.id }),
      stage: null,
      title: `解除任务阻塞：${blockedTask.title}`,
      description: blockedTask.blocked_reason || "处理上游依赖后重新排队。",
      label: "查看阻塞",
    };
  }

  if (productionApprovalTask) {
    return {
      ...route("project-production-tasks", { taskId: productionApprovalTask.id }),
      stage: null,
      title: `处理制作待审批：${productionApprovalTask.title}`,
      description: "该 ProductionTask 正在等待人工审批，打开原任务详情处理。",
      label: "处理制作待审批",
    };
  }

  if (agentApproval) {
    return {
      ...route("project-agent", { runId: agentApproval.run_id }),
      stage: null,
      title: "确认当前 AI 操作",
      description: agentApproval.impact_summary || "批准前先核对将修改的对象和影响范围。",
      label: "处理 AI 待审批",
    };
  }

  if (openIssue) {
    return {
      ...route("project-production-review"),
      stage: "review",
      title: "处理连贯性问题",
      description: openIssue.description,
      label: "打开制作审核",
    };
  }

  if (rejectedReview) {
    return {
      ...route("project-production-review"),
      stage: "review",
      title: "处理未通过的审核",
      description: rejectedReview.note || "查看审核依据，调整后再提交。",
      label: "查看审核",
    };
  }

  if (!snapshot.scripts.length && !snapshot.sourceDocuments.length) {
    const stageView = stageByKey("story");
    return {
      ...route(stageView.routeName, stageView.query),
      stage: "story",
      title: "建立第一个故事与源文",
      description: "先建立项目可追溯的故事资料，再继续分集与制作。",
      label: "准备故事",
    };
  }

  if (!snapshot.scripts.length) {
    return {
      ...route("project-scripts"),
      stage: "story",
      title: "创建项目剧本",
      description: "分集必须归属于真实剧本，先建立项目剧本。",
      label: "打开剧本",
    };
  }

  if (!snapshot.episodes.length) {
    return {
      ...route("project-episodes", { create: "1" }),
      stage: "episodes",
      title: "创建第一集",
      description: "剧本已有内容，下一步建立真实分集。",
      label: "创建分集",
    };
  }

  if (!currentEpisode) {
    return {
      ...route("project-episodes"),
      stage: "episodes",
      title: "选择要制作的当前集",
      description: "左侧分集列表可以切换当前制作对象。",
      label: "选择分集",
    };
  }

  if (
    !snapshot.assets.some((asset) => asset.asset_type === "character") ||
    !snapshot.assets.some((asset) => asset.asset_type === "scene")
  ) {
    return {
      ...route("project-characters"),
      stage: "assets",
      title: "补齐本集需要的角色与场景",
      description: "角色和场景决定后续镜头、画面描述与连续性的真实依据。",
      label: "打开资产",
    };
  }

  if (
    !snapshot.episodeOutlineVersions.length &&
    !snapshot.structuredScriptVersions.length &&
    !currentEpisode.content.trim()
  ) {
    return {
      ...route("project-episodes", { episodeId: currentEpisode.id, edit: "1" }),
      stage: "script",
      title: `补齐${currentEpisode.title}的正文`,
      description: "当前集还没有正文或结构化剧本，先完成可追溯的写作资料。",
      label: "编辑当前集",
    };
  }

  if (!snapshot.scenes.length || !snapshot.shots.length || !snapshot.storyboards.length) {
    return {
      ...route("project-storyboard"),
      stage: "storyboard",
      title: "建立本集分镜与镜头",
      description: "分镜阶段成本最低，先锁定场景、镜头顺序与画面意图。",
      label: "打开分镜",
    };
  }

  if (!hasGeneratedMedia && !snapshot.imageJobs.length && !snapshot.videoJobs.length) {
    return {
      ...route("project-media-generation"),
      stage: "generation",
      title: "准备第一组镜头结果",
      description: "从当前真实镜头与画面描述进入生成；提交前由现有页面确认模型与参数。",
      label: "打开镜头生成",
    };
  }

  if (hasGeneratedMedia && !snapshot.reviews.length) {
    return {
      ...route("project-production-review"),
      stage: "review",
      title: "核对并审核生成结果",
      description: "查看真实结果版本、依据和下游影响，再提交审核决定。",
      label: "打开审片",
    };
  }

  if (!snapshot.exports.some((item) => item.current_version_id)) {
    return {
      ...route("project-exports"),
      stage: "delivery",
      title: "准备交付版本",
      description: snapshot.exportSources.length
        ? "已有真实业务版本可选择，进入导出页面校验并打包。"
        : "当前还没有可导出的正式版本，可继续补齐或检查审核状态。",
      label: "打开交付",
    };
  }

  return {
    ...route("project-production-review"),
    stage: "review",
    title: "项目资料已形成连续制作闭环",
    description: "继续在审片或交付阶段检查结果、问题和最终版本。",
    label: "继续检查",
  };
}

function contextVersion(label: string, versionNo: number | null | undefined): string {
  return versionNo ? `${label} v${versionNo}` : label;
}

export function buildInspectorContext(
  snapshot: WorkbenchSnapshot,
  projectName: string,
  productionTypeLabel: string,
  styleLabel: string,
): InspectorContext {
  const script =
    snapshot.scripts.find((item) => item.id === snapshot.currentScriptId) ??
    (snapshot.currentEpisodeId
      ? snapshot.scripts.find(
          (item) =>
            item.id ===
            currentEpisodeFrom(
              snapshot.episodes,
              snapshot.currentEpisodeId,
              snapshot.currentScriptId,
            )?.script_id,
        )
      : null) ??
    null;
  const episode = currentEpisodeFrom(
    snapshot.episodes,
    snapshot.currentEpisodeId,
    snapshot.currentScriptId,
  );
  const storyboard =
    snapshot.storyboards.find((item) => item.id === snapshot.currentStoryboardId) ?? null;
  const shot = snapshot.shots.find((item) => item.id === snapshot.currentShotId) ?? null;
  const asset = snapshot.assets.find((item) => item.id === snapshot.currentAssetId) ?? null;
  const shotTaskCount = shot
    ? snapshot.tasks.filter(
        (task) => task.target_id === shot.id || task.target_id === shot.current_version_id,
      ).length
    : 0;
  const shotJobCount = shot
    ? [...snapshot.imageJobs, ...snapshot.videoJobs].filter(
        (job) => job.target_id === shot.id || job.target_version_id === shot.current_version_id,
      ).length
    : 0;
  const episodeStoryboardCount = episode
    ? snapshot.storyboards.filter((item) => item.episode_id === episode.id).length
    : 0;
  const episodeShotCount = episode
    ? snapshot.shots.filter((item) => item.episode_id === episode.id).length
    : 0;
  const episodeAssetLinks = episode?.content ? "正文已建立" : "正文待补齐";
  const upstream: WorkbenchFact[] = [
    fact("项目依据", `${productionTypeLabel} · ${styleLabel}`),
    fact("当前剧本", script ? `${script.title} · 修订 ${script.current_revision}` : "未选择剧本"),
  ];
  if (episode) {
    upstream.push(
      fact("当前分集", `EP${String(episode.episode_no).padStart(2, "0")} · ${episode.title}`),
      fact("分集正文", episodeAssetLinks, episode.content.trim() ? "success" : "warning"),
    );
  }
  if (storyboard) {
    upstream.push(
      fact(
        "故事板版本",
        snapshot.currentStoryboardVersion
          ? `v${snapshot.currentStoryboardVersion.version_no}`
          : "尚无版本",
        snapshot.currentStoryboardVersion ? "success" : "warning",
      ),
    );
  }
  if (shot) {
    upstream.push(
      fact(
        "镜头版本",
        snapshot.currentShotVersion ? `v${snapshot.currentShotVersion.version_no}` : "尚无版本",
        snapshot.currentShotVersion ? "success" : "warning",
      ),
    );
  }
  if (asset) {
    upstream.push(
      fact(
        contextVersion(asset.name, asset.current_version_no),
        asset.asset_type,
        asset.current_version_id ? "success" : "warning",
      ),
    );
  }

  const downstream: WorkbenchFact[] = [];
  if (script) {
    downstream.push(
      fact(
        "分集影响",
        `${snapshot.episodes.filter((item) => item.script_id === script.id).length} 集`,
      ),
    );
  }
  if (episode) {
    downstream.push(
      fact("分镜影响", `${episodeStoryboardCount} 个故事板 · ${episodeShotCount} 个镜头`),
    );
  }
  if (storyboard) {
    downstream.push(
      fact(
        "分格影响",
        `${snapshot.currentStoryboardVersion?.panels?.length ?? 0} 个分格`,
        snapshot.currentStoryboardVersion?.panels?.length ? "success" : "warning",
      ),
    );
  }
  if (shot) {
    downstream.push(
      fact("生成影响", `${shotJobCount} 个媒体任务`, shotJobCount ? "info" : "neutral"),
      fact("任务影响", `${shotTaskCount} 个制作任务`, shotTaskCount ? "info" : "neutral"),
    );
  }
  if (asset) {
    downstream.push(fact("关联分集", `${asset.episodes.length} 集`));
  }
  if (episode) {
    downstream.push(
      fact(
        "关联资产",
        `${snapshot.assets.filter((item) => item.episodes.some((link) => link.episode_id === episode.id)).length} 个`,
      ),
    );
  }

  const agentLabels: string[] = [
    `项目 · ${projectName}`,
    `画面 · ${productionTypeLabel}`,
    `风格 · ${styleLabel}`,
  ];
  if (script) agentLabels.push(`剧本 · ${script.title}`);
  if (episode) agentLabels.push(`第 ${episode.episode_no} 集 · ${episode.title}`);
  if (storyboard) agentLabels.push(`分镜 · ${storyboard.name}`);
  if (shot) agentLabels.push(`镜头 · ${shot.name}`);
  if (asset) agentLabels.push(`资产 · ${asset.name}`);

  const agentContext: AgentContextSelection[] = [];
  if (script) agentContext.push({ target_type: "SCRIPT", target_id: script.id, role: "REFERENCE" });
  if (episode)
    agentContext.push({ target_type: "EPISODE", target_id: episode.id, role: "PRIMARY" });
  if (storyboard) {
    agentContext.push({
      target_type: "STORYBOARD",
      target_id: storyboard.id,
      target_version_id: storyboard.current_version_id,
      role: "REFERENCE",
    });
  }
  if (shot) {
    agentContext.push({
      target_type: "SHOT",
      target_id: shot.id,
      target_version_id: shot.current_version_id,
      role: "PRIMARY",
    });
  }
  if (asset) {
    agentContext.push({
      target_type: "ASSET",
      target_id: asset.id,
      target_version_id: asset.current_version_id,
      role: "REFERENCE",
    });
  }
  if (!agentContext.length) {
    agentLabels.push("当前无业务对象上下文");
  }

  return {
    projectName,
    productionTypeLabel,
    styleLabel,
    perspective: stagePerspective({ script, episode, storyboard, shot, asset }),
    script,
    episode,
    storyboard,
    shot,
    asset,
    upstream,
    downstream,
    agentLabels,
    agentContext,
  };
}

function stagePerspective(input: {
  script: Script | null;
  episode: Episode | null;
  storyboard: StableItem | null;
  shot: StableItem | null;
  asset: StudioAsset | null;
}): string {
  if (input.shot) return `镜头 · ${input.shot.name}`;
  if (input.storyboard) return `分镜 · ${input.storyboard.name}`;
  if (input.asset) return `资产 · ${input.asset.name}`;
  if (input.episode) return `分集 · ${input.episode.title}`;
  if (input.script) return `剧本 · ${input.script.title}`;
  return "项目级资料";
}

export function allowedShotIdsForCurrentStoryboard(
  storyboardVersion: StoryboardVersion | null,
  shots: StableItem[],
): string[] {
  const shotVersionIds = new Set(
    storyboardVersion?.panels
      .map((panel) => panel.shot_version_id)
      .filter((value): value is string => Boolean(value)) ?? [],
  );
  return shots
    .filter((shot) => shot.current_version_id && shotVersionIds.has(shot.current_version_id))
    .map((shot) => shot.id);
}
