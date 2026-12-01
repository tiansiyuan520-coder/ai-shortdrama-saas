<script setup lang="ts">
import { computed, onBeforeUnmount, onMounted, ref, watch } from "vue";
import { useRoute, useRouter } from "vue-router";

import { UiAlert, UiButton, UiErrorState, UiLoadingState } from "../design-system";
import { agentApi } from "../features/agent/api";
import type { AgentApproval, AgentProfile } from "../features/agent/types";
import { exportsApi } from "../features/exports/api";
import type { ExportSource, ProductionExport } from "../features/exports/types";
import { governanceApi } from "../features/governance/api";
import type {
  ArtifactStable,
  ContinuityIssue,
  ReviewDecision,
  StablePrompt,
} from "../features/governance/types";
import { mediaGenerationApi } from "../features/media-generation/api";
import type { ImageGenerationJob, VideoGenerationJob } from "../features/media-generation/types";
import { storyApi } from "../features/story/api";
import type {
  CharacterBible,
  EpisodeOutlineVersion,
  SourceDocument,
  StoryBibleVersion,
  StructuredScriptVersion,
} from "../features/story/types";
import { storyboardApi } from "../features/storyboard/api";
import type { ShotVersion, StableItem, StoryboardVersion } from "../features/storyboard/types";
import { studioApi } from "../features/studio/api";
import type { Episode, MediaAsset, Project, Script, StudioAsset } from "../features/studio/types";
import {
  EPISODE_STATUS_LABELS,
  PRODUCTION_TYPE_LABELS,
  PROJECT_TYPE_LABELS,
} from "../features/studio/types";
import {
  buildInspectorContext,
  buildNextAction,
  buildWorkbenchTaskSignals,
  buildWorkbenchStages,
  currentEpisodeFrom,
  isStageKey,
  resolveStageKey,
  type StageKey,
  type WorkbenchSnapshot,
  type WorkbenchStage,
} from "../features/workbench/model";
import WorkbenchInspector from "../features/workbench/components/WorkbenchInspector.vue";
import ContextImageGenerationPanel from "../features/context-image-generation/components/ContextImageGenerationPanel.vue";
import { resolveContextImageTarget } from "../features/context-image-generation/model";
import type { ContextImageTargetType } from "../features/context-image-generation/types";
import ContextVideoGenerationPanel from "../features/context-video-generation/components/ContextVideoGenerationPanel.vue";
import { resolveContextVideoTarget } from "../features/context-video-generation/model";
import type { ContextVideoTargetType } from "../features/context-video-generation/types";
import TextGenerationPanel from "../features/text-generation/components/TextGenerationPanel.vue";
import WorkbenchPipeline from "../features/workbench/components/WorkbenchPipeline.vue";
import WorkbenchStagePanel from "../features/workbench/components/WorkbenchStagePanel.vue";
import WorkbenchStatusBar from "../features/workbench/components/WorkbenchStatusBar.vue";
import { tasksApi } from "../features/tasks/api";
import type { ProductionTask } from "../features/tasks/types";
import { errorMessage, formatDate } from "../features/studio/format";
import { useProjectWorkspaceStore } from "../stores/projectWorkspace";
import type { ProjectWorkspaceStateUpdate } from "../features/studio/types";

const route = useRoute();
const router = useRouter();
const workspaceStore = useProjectWorkspaceStore();
const projectId = computed(() => String(route.params.projectId ?? ""));

const project = ref<Project | null>(null);
const scripts = ref<Script[]>([]);
const episodes = ref<Episode[]>([]);
const assets = ref<StudioAsset[]>([]);
const sourceDocuments = ref<SourceDocument[]>([]);
const storyBibleVersions = ref<StoryBibleVersion[]>([]);
const characterBibles = ref<CharacterBible[]>([]);
const episodeOutlineVersions = ref<EpisodeOutlineVersion[]>([]);
const structuredScriptVersions = ref<StructuredScriptVersion[]>([]);
const scenes = ref<StableItem[]>([]);
const shots = ref<StableItem[]>([]);
const storyboards = ref<StableItem[]>([]);
const currentStoryboardVersion = ref<StoryboardVersion | null>(null);
const currentShotVersion = ref<ShotVersion | null>(null);
const imageJobs = ref<ImageGenerationJob[]>([]);
const projectMedia = ref<MediaAsset[]>([]);
const preferredImageTargetType = ref<ContextImageTargetType | null>(null);
const preferredVideoTargetType = ref<ContextVideoTargetType | null>(null);
const videoJobs = ref<VideoGenerationJob[]>([]);
const tasks = ref<ProductionTask[]>([]);
const approvals = ref<AgentApproval[]>([]);
const prompts = ref<StablePrompt[]>([]);
const reviews = ref<ReviewDecision[]>([]);
const issues = ref<ContinuityIssue[]>([]);
const artifacts = ref<ArtifactStable[]>([]);
const exportSources = ref<ExportSource[]>([]);
const exports = ref<ProductionExport[]>([]);
const profiles = ref<AgentProfile[]>([]);

const loading = ref(true);
const refreshing = ref(false);
const error = ref("");
const activeStageKey = ref<StageKey>("story");
const selectedProfileSlug = ref("director");
const creatingSession = ref(false);
const agentError = ref("");
const agentNotice = ref("");
const refreshedAt = ref("");
const inspectorDrawerOpen = ref(false);
const lastFailedPatch = ref<ProjectWorkspaceStateUpdate | null>(null);
let loadSequence = 0;
let disposed = false;

const snapshot = computed<WorkbenchSnapshot>(() => ({
  scripts: scripts.value,
  episodes: episodes.value,
  assets: assets.value,
  sourceDocuments: sourceDocuments.value,
  storyBibleVersions: storyBibleVersions.value,
  characterBibles: characterBibles.value,
  episodeOutlineVersions: episodeOutlineVersions.value,
  structuredScriptVersions: structuredScriptVersions.value,
  scenes: scenes.value,
  shots: shots.value,
  storyboards: storyboards.value,
  currentStoryboardVersion: currentStoryboardVersion.value,
  currentShotVersion: currentShotVersion.value,
  imageJobs: imageJobs.value,
  videoJobs: videoJobs.value,
  tasks: tasks.value,
  approvals: approvals.value,
  prompts: prompts.value,
  reviews: reviews.value,
  issues: issues.value,
  artifacts: artifacts.value,
  exportSources: exportSources.value,
  exports: exports.value,
  profiles: profiles.value,
  currentScriptId: workspaceStore.state?.current_script_id ?? null,
  currentEpisodeId: workspaceStore.state?.current_episode_id ?? null,
  currentAssetId: workspaceStore.state?.current_asset_id ?? null,
  currentStoryboardId: workspaceStore.state?.current_storyboard_id ?? null,
  currentShotId: workspaceStore.state?.current_shot_id ?? null,
}));

const currentEpisode = computed(() =>
  currentEpisodeFrom(
    episodes.value,
    workspaceStore.state?.current_episode_id ?? null,
    workspaceStore.state?.current_script_id ?? null,
  ),
);
const currentScript = computed(
  () =>
    scripts.value.find((script) => script.id === workspaceStore.state?.current_script_id) ??
    (currentEpisode.value
      ? scripts.value.find((script) => script.id === currentEpisode.value?.script_id)
      : null) ??
    null,
);
const stages = computed(() => buildWorkbenchStages(snapshot.value));
const nextAction = computed(() => buildNextAction(snapshot.value, stages.value));
const activeStage = computed<WorkbenchStage>(
  () =>
    stages.value.find((stage) => stage.key === activeStageKey.value) ??
    (stages.value[0] as WorkbenchStage),
);
const inspector = computed(() =>
  buildInspectorContext(
    snapshot.value,
    project.value?.name ?? "当前项目",
    productionTypeLabel.value,
    project.value?.style || "风格未设置",
  ),
);
const allowedShotIds = computed(() => {
  const versionIds = new Set(
    currentStoryboardVersion.value?.panels
      .map((panel) => panel.shot_version_id)
      .filter((value): value is string => Boolean(value)) ?? [],
  );
  return new Set(
    shots.value
      .filter((shot) => shot.current_version_id && versionIds.has(shot.current_version_id))
      .map((shot) => shot.id),
  );
});
const productionTypeLabel = computed(() => {
  if (!project.value) return "作品类型待确认";
  if (project.value.production_type === "UNSPECIFIED") {
    return PROJECT_TYPE_LABELS[project.value.project_type];
  }
  return PRODUCTION_TYPE_LABELS[project.value.production_type];
});
const episodeLabel = computed(() =>
  currentEpisode.value
    ? `第 ${currentEpisode.value.episode_no} 集 · ${currentEpisode.value.title}`
    : "尚未选择当前集",
);
const projectStyleLabel = computed(
  () => [project.value?.genre, project.value?.style].filter(Boolean).join(" · ") || "风格未设置",
);
const taskSignals = computed(() => buildWorkbenchTaskSignals(tasks.value, approvals.value));
const generatedJobCount = computed(() => imageJobs.value.length + videoJobs.value.length);
const intakeGuide = computed(() => {
  const intake = route.query.intake;
  if (intake === "script") {
    return {
      label: "已有剧本",
      title: "导入剧本后直接拆解",
      description: "粘贴或上传已有剧本，确认内容后直接拆分集、场景和镜头。",
      action: "打开剧本资料",
      routeName: "project-scripts",
    };
  }
  if (intake === "novel") {
    return {
      label: "小说或长文",
      title: "先把原文改编成剧本草稿",
      description: "保留小说原文，先生成分集与剧本草稿；你确认后再进入分镜制作。",
      action: "打开原文与改编入口",
      routeName: "project-story",
    };
  }
  if (intake === "materials") {
    return {
      label: "已有素材",
      title: "检查已有资料，只补缺失部分",
      description: "从已有角色、场景和素材继续，不需要重新走一遍全部制作阶段。",
      action: "检查角色与场景",
      routeName: "project-characters",
    };
  }
  return null;
});

function routeTarget(target: {
  routeName: string;
  params?: Record<string, string>;
  query?: Record<string, string>;
}) {
  return {
    name: target.routeName,
    params: { projectId: projectId.value, ...target.params },
    query: target.query,
  };
}

async function loadProjectData(initial: boolean) {
  const sequence = ++loadSequence;
  if (initial) loading.value = true;
  else refreshing.value = true;
  error.value = "";
  agentError.value = "";
  try {
    await workspaceStore.load(projectId.value, true);
    await workspaceStore.update({ workspace_mode: "STANDARD_WORKBENCH" });
    const [
      projectData,
      scriptData,
      episodeData,
      characterData,
      sceneData,
      propData,
      sourceData,
      storyBibleData,
      characterBibleData,
      taskData,
      approvalData,
      promptData,
      reviewData,
      issueData,
      artifactData,
      exportSourceData,
      exportData,
      imageJobData,
      videoJobData,
      mediaData,
      profileData,
    ] = await Promise.all([
      studioApi.getProject(projectId.value),
      studioApi.listScripts(projectId.value),
      studioApi.listEpisodes(projectId.value),
      studioApi.listAssets(projectId.value, "character"),
      studioApi.listAssets(projectId.value, "scene"),
      studioApi.listAssets(projectId.value, "prop"),
      storyApi.listSourceDocuments(projectId.value),
      storyApi.listStoryBibleVersions(projectId.value),
      storyApi.listCharacterBibles(projectId.value),
      tasksApi.listTasks(projectId.value),
      agentApi.listApprovals(projectId.value),
      governanceApi.listPrompts(projectId.value),
      governanceApi.listReviews(projectId.value),
      governanceApi.listIssues(projectId.value),
      governanceApi.listArtifacts(projectId.value),
      exportsApi.listSources(projectId.value),
      exportsApi.listExports(projectId.value),
      mediaGenerationApi.listJobs(projectId.value),
      mediaGenerationApi.listVideoJobs(projectId.value),
      studioApi.listMedia(projectId.value),
      agentApi.listProfiles(),
    ]);
    if (disposed || sequence !== loadSequence) return;
    project.value = projectData;
    scripts.value = scriptData.items;
    episodes.value = episodeData.items;
    assets.value = [...characterData.items, ...sceneData.items, ...propData.items];
    sourceDocuments.value = sourceData.items;
    storyBibleVersions.value = storyBibleData;
    characterBibles.value = characterBibleData.items;
    tasks.value = taskData.items;
    approvals.value = approvalData;
    prompts.value = promptData;
    reviews.value = reviewData;
    issues.value = issueData;
    artifacts.value = artifactData;
    exportSources.value = exportSourceData.items;
    exports.value = exportData.items;
    imageJobs.value = imageJobData.items;
    videoJobs.value = videoJobData.items;
    projectMedia.value = mediaData.items;
    profiles.value = profileData;
    if (!profiles.value.some((profile) => profile.slug === selectedProfileSlug.value)) {
      selectedProfileSlug.value =
        profiles.value.find((profile) => profile.slug === "director")?.slug ??
        profiles.value[0]?.slug ??
        "director";
    }

    const requestedEpisodeId =
      typeof route.query.episodeId === "string" ? route.query.episodeId : "";
    const requestedEpisode = requestedEpisodeId
      ? episodes.value.find((episode) => episode.id === requestedEpisodeId)
      : null;
    const preferredEpisode =
      requestedEpisode ??
      currentEpisodeFrom(
        episodes.value,
        workspaceStore.state?.current_episode_id ?? null,
        workspaceStore.state?.current_script_id ?? null,
      );
    const currentStateEpisode = workspaceStore.state?.current_episode_id
      ? episodes.value.find((episode) => episode.id === workspaceStore.state?.current_episode_id)
      : null;
    const shouldReconcileEpisode =
      preferredEpisode &&
      (!currentStateEpisode ||
        currentStateEpisode.id !== preferredEpisode.id ||
        workspaceStore.state?.current_script_id !== preferredEpisode.script_id);
    if (shouldReconcileEpisode) {
      const savePatch: ProjectWorkspaceStateUpdate = {
        current_script_id: preferredEpisode.script_id,
        current_episode_id: preferredEpisode.id,
        current_storyboard_id: null,
        current_shot_id: null,
      };
      const saved = await persistWorkspacePatch(savePatch);
      if (!saved) lastFailedPatch.value = savePatch;
    }
    const selectedEpisode = currentEpisodeFrom(
      episodes.value,
      workspaceStore.state?.current_episode_id ?? null,
      workspaceStore.state?.current_script_id ?? null,
    );
    await loadEpisodeContext(selectedEpisode?.id ?? "");
    normalizeStageQuery();
    refreshedAt.value = formatDate(new Date().toISOString());
  } catch (cause) {
    if (!disposed && sequence === loadSequence) error.value = errorMessage(cause);
  } finally {
    if (!disposed && sequence === loadSequence) {
      loading.value = false;
      refreshing.value = false;
    }
  }
}

async function loadEpisodeContext(episodeId: string) {
  episodeOutlineVersions.value = [];
  structuredScriptVersions.value = [];
  scenes.value = [];
  shots.value = [];
  storyboards.value = [];
  currentStoryboardVersion.value = null;
  currentShotVersion.value = null;
  if (!episodeId) return;

  const [outlineData, structuredData, sceneData, shotData, storyboardData] = await Promise.all([
    storyApi.listEpisodeOutlineVersions(projectId.value, episodeId),
    storyApi.listStructuredScriptVersions(projectId.value, episodeId),
    storyboardApi.list(projectId.value, episodeId, "scene"),
    storyboardApi.list(projectId.value, episodeId, "shot"),
    storyboardApi.list(projectId.value, episodeId, "storyboard"),
  ]);
  episodeOutlineVersions.value = outlineData;
  structuredScriptVersions.value = structuredData;
  scenes.value = sceneData;
  shots.value = shotData;
  storyboards.value = storyboardData;

  const storyboard = storyboards.value.find(
    (item) => item.id === workspaceStore.state?.current_storyboard_id,
  );
  if (storyboard) await loadStoryboardVersion(storyboard);
  const shot = shots.value.find((item) => item.id === workspaceStore.state?.current_shot_id);
  if (shot) await loadShotVersion(shot);
}

function versionById<T>(
  rows: Record<string, unknown>[],
  currentVersionId: string | null,
): T | null {
  const row =
    rows.find((item) => currentVersionId && String(item.id) === currentVersionId) ??
    rows[0] ??
    null;
  return row ? (row as T) : null;
}

async function loadStoryboardVersion(storyboard: StableItem | null) {
  currentStoryboardVersion.value = null;
  currentShotVersion.value = null;
  if (!storyboard) return;
  try {
    const rows = await storyboardApi.listVersions(projectId.value, "storyboard", storyboard.id);
    currentStoryboardVersion.value = versionById<StoryboardVersion>(
      rows,
      storyboard.current_version_id,
    );
  } catch {
    currentStoryboardVersion.value = null;
  }
}

async function loadShotVersion(shot: StableItem | null) {
  currentShotVersion.value = null;
  if (!shot) return;
  try {
    const rows = await storyboardApi.listVersions(projectId.value, "shot", shot.id);
    currentShotVersion.value = versionById<ShotVersion>(rows, shot.current_version_id);
  } catch {
    currentShotVersion.value = null;
  }
}

async function persistWorkspacePatch(patch: ProjectWorkspaceStateUpdate): Promise<boolean> {
  const saved = await workspaceStore.update(patch);
  if (saved) lastFailedPatch.value = null;
  return saved;
}

async function retryWorkspaceSave() {
  if (!lastFailedPatch.value) return;
  const saved = await persistWorkspacePatch(lastFailedPatch.value);
  if (!saved) return;
  const selectedEpisode = currentEpisodeFrom(
    episodes.value,
    workspaceStore.state?.current_episode_id ?? null,
    workspaceStore.state?.current_script_id ?? null,
  );
  await loadEpisodeContext(selectedEpisode?.id ?? "");
  syncEpisodeQuery();
}

async function chooseEpisode(episodeId: string) {
  const episode = episodes.value.find((item) => item.id === episodeId) ?? null;
  const patch: ProjectWorkspaceStateUpdate = {
    current_script_id: episode?.script_id ?? workspaceStore.state?.current_script_id ?? null,
    current_episode_id: episode?.id ?? null,
    current_storyboard_id: null,
    current_shot_id: null,
  };
  const saved = await persistWorkspacePatch(patch);
  if (!saved) {
    lastFailedPatch.value = patch;
    return;
  }
  await loadEpisodeContext(episode?.id ?? "");
  syncEpisodeQuery();
}

async function chooseStoryboard(storyboardId: string) {
  const patch: ProjectWorkspaceStateUpdate = {
    current_storyboard_id: storyboardId || null,
    current_shot_id: null,
  };
  const saved = await persistWorkspacePatch(patch);
  if (!saved) {
    lastFailedPatch.value = patch;
    return;
  }
  await loadStoryboardVersion(
    storyboards.value.find((storyboard) => storyboard.id === storyboardId) ?? null,
  );
}

async function chooseShot(shotId: string) {
  const patch: ProjectWorkspaceStateUpdate = { current_shot_id: shotId || null };
  const saved = await persistWorkspacePatch(patch);
  if (!saved) {
    lastFailedPatch.value = patch;
    return;
  }
  await loadShotVersion(shots.value.find((shot) => shot.id === shotId) ?? null);
}

async function chooseAsset(assetId: string) {
  const patch: ProjectWorkspaceStateUpdate = { current_asset_id: assetId || null };
  const saved = await persistWorkspacePatch(patch);
  if (!saved) lastFailedPatch.value = patch;
}

function syncEpisodeQuery() {
  const nextQuery = { ...route.query };
  const episodeId = workspaceStore.state?.current_episode_id ?? "";
  if (episodeId) nextQuery.episodeId = episodeId;
  else delete nextQuery.episodeId;
  void router.replace({
    name: "project-workbench",
    params: { projectId: projectId.value },
    query: nextQuery,
  });
}

function normalizeStageQuery() {
  const fallback = nextAction.value.stage ?? "story";
  activeStageKey.value = resolveStageKey(route.query.stage, fallback);
  if (!isStageKey(route.query.stage) || route.query.stage !== activeStageKey.value) {
    void router.replace({
      name: "project-workbench",
      params: { projectId: projectId.value },
      query: { ...route.query, stage: activeStageKey.value },
    });
  }
}

function selectStage(stage: WorkbenchStage) {
  activeStageKey.value = stage.key;
  preferredImageTargetType.value = null;
  preferredVideoTargetType.value = null;
  void router.replace({
    name: "project-workbench",
    params: { projectId: projectId.value },
    query: { ...route.query, stage: stage.key },
  });
}

function selectPipelineStage(stageKey: StageKey) {
  const stage = stages.value.find((item) => item.key === stageKey);
  if (stage) selectStage(stage);
}

function selectEpisodeFromEvent(event: Event) {
  void chooseEpisode((event.target as HTMLSelectElement).value);
}

const textGenerationTarget = computed(() => {
  const stageKey = activeStage.value.key;
  if (stageKey === "story") {
    return {
      targetType: "PROJECT" as const,
      targetId: projectId.value,
      targetLabel: `${project.value?.name ?? "当前项目"} · 项目故事与源文`,
    };
  }
  if (stageKey === "assets") {
    const asset =
      assets.value.find((item) => item.id === workspaceStore.state?.current_asset_id) ??
      assets.value.find((item) => item.asset_type === "character") ??
      null;
    if (!asset) return null;
    return {
      targetType: "ASSET" as const,
      targetId: asset.id,
      targetLabel: `角色资产 · ${asset.name}`,
    };
  }
  if (stageKey === "script") {
    if (currentEpisode.value) {
      return {
        targetType: "EPISODE" as const,
        targetId: currentEpisode.value.id,
        targetLabel: `第 ${currentEpisode.value.episode_no} 集 · ${currentEpisode.value.title} 剧本`,
      };
    }
    if (currentScript.value) {
      return {
        targetType: "SCRIPT" as const,
        targetId: currentScript.value.id,
        targetLabel: `剧本 · ${currentScript.value.title}`,
      };
    }
    return null;
  }
  if (stageKey === "episodes") {
    if (!currentEpisode.value) return null;
    return {
      targetType: "EPISODE" as const,
      targetId: currentEpisode.value.id,
      targetLabel: `第 ${currentEpisode.value.episode_no} 集 · ${currentEpisode.value.title} 大纲`,
    };
  }
  if (stageKey === "storyboard") {
    const storyboard =
      storyboards.value.find((item) => item.id === workspaceStore.state?.current_storyboard_id) ??
      storyboards.value[0] ??
      null;
    if (storyboard) {
      return {
        targetType: "STORYBOARD" as const,
        targetId: storyboard.id,
        targetLabel: `分镜 · ${storyboard.name}`,
      };
    }
    if (currentEpisode.value) {
      return {
        targetType: "EPISODE" as const,
        targetId: currentEpisode.value.id,
        targetLabel: `第 ${currentEpisode.value.episode_no} 集 · 分镜拆解`,
      };
    }
    return null;
  }
  return null;
});

const contextImageTarget = computed(() =>
  resolveContextImageTarget({
    stageKey: activeStage.value.key,
    assets: assets.value,
    scenes: scenes.value,
    storyboards: storyboards.value,
    shots: shots.value,
    currentAssetId: workspaceStore.state?.current_asset_id ?? null,
    currentStoryboardId: workspaceStore.state?.current_storyboard_id ?? null,
    currentShotId: workspaceStore.state?.current_shot_id ?? null,
    preferredTargetType: preferredImageTargetType.value,
  }),
);

const contextImageAvailableTypes = computed<ContextImageTargetType[]>(() => {
  if (activeStage.value.key === "storyboard" || activeStage.value.key === "generation") {
    const types: ContextImageTargetType[] = [];
    if (shots.value.length > 0) types.push("SHOT");
    if (storyboards.value.length > 0) types.push("STORYBOARD");
    if (scenes.value.length > 0) types.push("SCENE");
    return types;
  }
  return [];
});

const contextVideoTarget = computed(() =>
  resolveContextVideoTarget({
    stageKey: activeStage.value.key,
    shots: shots.value,
    storyboards: storyboards.value,
    currentShotId: workspaceStore.state?.current_shot_id ?? null,
    currentStoryboardId: workspaceStore.state?.current_storyboard_id ?? null,
    preferredTargetType: preferredVideoTargetType.value,
  }),
);

const contextVideoAvailableTypes = computed<ContextVideoTargetType[]>(() => {
  if (activeStage.value.key === "storyboard" || activeStage.value.key === "generation") {
    const types: ContextVideoTargetType[] = [];
    if (shots.value.length > 0) types.push("SHOT");
    if (storyboards.value.length > 0) types.push("STORYBOARD");
    return types;
  }
  return [];
});

async function onContextImageJobCreated() {
  await loadProjectData(false);
}

async function onTextGenerationAccepted() {
  await loadProjectData(false);
}

async function createAgentSession() {
  creatingSession.value = true;
  agentError.value = "";
  agentNotice.value = "";
  try {
    const created = await agentApi.createSession(
      projectId.value,
      selectedProfileSlug.value,
      `制作台 · ${activeStage.value.label}`,
      inspector.value.agentContext,
    );
    agentNotice.value = `已创建“${created.title}”，上下文由服务端校验。`;
    await router.push({
      name: "project-agent",
      params: { projectId: projectId.value },
      query: { sessionId: created.id },
    });
  } catch (cause) {
    agentError.value = errorMessage(cause);
  } finally {
    creatingSession.value = false;
  }
}

function refresh() {
  void loadProjectData(false);
}

watch(
  () => route.query.stage,
  (value) => {
    if (!loading.value && isStageKey(value)) activeStageKey.value = value;
  },
);

onMounted(() => {
  void loadProjectData(true);
});

onBeforeUnmount(() => {
  disposed = true;
  loadSequence += 1;
});
</script>

<template>
  <section class="workbench-page">
    <div class="breadcrumb-row">
      <RouterLink :to="{ name: 'project-detail', params: { projectId } }">
        ← {{ project?.name || "项目" }}
      </RouterLink>
    </div>

    <UiLoadingState v-if="loading" title="正在读取项目制作阶段" />
    <UiErrorState v-else-if="error" title="无法打开制作台" :description="error">
      <UiButton variant="secondary" @click="loadProjectData(true)">重新加载</UiButton>
    </UiErrorState>

    <template v-else-if="project">
      <UiAlert
        v-if="workspaceStore.error"
        tone="error"
        title="创作位置未保存"
        :message="`${workspaceStore.error}。页面继续显示上一次服务端已接受的选择。`"
      >
        <UiButton v-if="lastFailedPatch" size="sm" variant="secondary" @click="retryWorkspaceSave">
          重试保存当前选择
        </UiButton>
      </UiAlert>

      <WorkbenchPipeline
        :stages="stages"
        :active-stage-key="activeStage.key"
        @select-stage="selectPipelineStage"
      />

      <aside v-if="intakeGuide" class="workbench-intake-guide">
        <div>
          <p>{{ intakeGuide.label }}</p>
          <strong>{{ intakeGuide.title }}</strong>
          <span>{{ intakeGuide.description }}</span>
        </div>
        <RouterLink
          class="button-secondary"
          :to="{ name: intakeGuide.routeName, params: { projectId } }"
        >
          {{ intakeGuide.action }}
        </RouterLink>
      </aside>

      <header class="workbench-commandbar">
        <div class="commandbar-project">
          <p>制作台 · {{ productionTypeLabel }}</p>
          <h2>{{ project.name }}</h2>
          <small>{{ projectStyleLabel }} · {{ PROJECT_TYPE_LABELS[project.project_type] }}</small>
        </div>
        <label class="commandbar-episode">
          <span>当前分集</span>
          <select
            :value="currentEpisode?.id ?? ''"
            :disabled="!episodes.length"
            @change="selectEpisodeFromEvent"
          >
            <option value="">{{ episodes.length ? "请选择分集" : "尚未创建分集" }}</option>
            <option v-for="episode in episodes" :key="episode.id" :value="episode.id">
              EP{{ String(episode.episode_no).padStart(2, "0") }} · {{ episode.title }} ·
              {{ EPISODE_STATUS_LABELS[episode.status] }}
            </option>
          </select>
          <small>{{ currentScript?.title ?? "剧本待选择" }}</small>
        </label>
        <div class="commandbar-next">
          <div>
            <p>下一安全动作</p>
            <strong>{{ nextAction.title }}</strong>
            <small>{{ nextAction.description }}</small>
          </div>
          <RouterLink class="button-primary" :to="routeTarget(nextAction)">
            {{ nextAction.label }}
          </RouterLink>
        </div>
      </header>

      <div class="workbench-focus-tools">
        <p>
          当前细项
          <strong>{{ activeStage.index }} / 8 · {{ activeStage.label }}</strong>
          <small>{{ activeStage.stateLabel }}</small>
        </p>
        <UiButton variant="secondary" size="sm" @click="inspectorDrawerOpen = true">
          对象详情与 AI 助手
        </UiButton>
      </div>

      <div class="workbench-layout">
        <main class="workbench-stage-main">
          <WorkbenchStagePanel
            :stage="activeStage"
            :project-id="projectId"
            :episode-label="episodeLabel"
          />
          <TextGenerationPanel
            v-if="textGenerationTarget"
            :project-id="projectId"
            :stage-key="activeStage.key"
            :target-type="textGenerationTarget.targetType"
            :target-id="textGenerationTarget.targetId"
            :target-label="textGenerationTarget.targetLabel"
            :source-version-id="currentShotVersion?.id ?? currentStoryboardVersion?.id ?? null"
            :disabled="workspaceStore.saving"
            @accepted="onTextGenerationAccepted"
          />
          <ContextImageGenerationPanel
            v-if="contextImageTarget"
            :project-id="projectId"
            :target="contextImageTarget"
            :project-media="projectMedia"
            :available-target-types="contextImageAvailableTypes"
            :disabled="workspaceStore.saving"
            @select-target-type="preferredImageTargetType = $event"
            @created="onContextImageJobCreated"
            @adopted="onContextImageJobCreated"
          />
          <ContextVideoGenerationPanel
            v-if="contextVideoTarget"
            :project-id="projectId"
            :target="contextVideoTarget"
            :project-media="projectMedia"
            :available-target-types="contextVideoAvailableTypes"
            :disabled="workspaceStore.saving"
            @select-target-type="preferredVideoTargetType = $event"
            @created="onContextImageJobCreated"
            @adopted="onContextImageJobCreated"
          />
        </main>

        <div
          id="workbench-inspector-drawer"
          class="workbench-inspector-shell"
          :class="{ open: inspectorDrawerOpen }"
        >
          <WorkbenchInspector
            :project-id="projectId"
            :stage-label="activeStage.label"
            :inspector="inspector"
            :assets="assets"
            :episodes="episodes"
            :storyboards="storyboards"
            :shots="shots"
            :allowed-shot-ids="allowedShotIds"
            :profiles="profiles"
            :profile-slug="selectedProfileSlug"
            :creating-session="creatingSession"
            :agent-notice="agentNotice"
            :agent-error="agentError"
            @update:profile-slug="selectedProfileSlug = $event"
            @select-asset="chooseAsset"
            @select-storyboard="chooseStoryboard"
            @select-shot="chooseShot"
            @create-session="createAgentSession"
            @clear-agent-notice="agentNotice = ''"
          />
          <UiButton
            class="drawer-close drawer-close--inspector"
            variant="secondary"
            size="sm"
            aria-label="关闭对象检查器与 AI 助手"
            @click="inspectorDrawerOpen = false"
          >
            关闭检查器
          </UiButton>
        </div>

        <WorkbenchStatusBar
          :project-id="projectId"
          :failed-count="taskSignals.failedCount"
          :blocked-count="taskSignals.blockedCount"
          :production-approval-count="taskSignals.productionApprovalCount"
          :production-approval-task-id="taskSignals.firstProductionApprovalTaskId"
          :agent-approval-count="taskSignals.agentApprovalCount"
          :agent-approval-run-id="taskSignals.firstAgentApprovalRunId"
          :running-count="taskSignals.runningCount"
          :generated-job-count="generatedJobCount"
          :refreshed-at="refreshedAt"
          :refreshing="refreshing"
          @refresh="refresh"
        />
      </div>

      <div
        v-if="inspectorDrawerOpen"
        class="workbench-backdrop"
        aria-hidden="true"
        @click="inspectorDrawerOpen = false"
      />
    </template>
  </section>
</template>

<style scoped>
.workbench-page {
  min-width: 0;
  max-width: 100%;
  overflow-x: clip;
}

.workbench-commandbar {
  display: grid;
  grid-template-columns:
    minmax(260px, 1.15fr)
    minmax(220px, 0.72fr)
    minmax(340px, 1.35fr);
  gap: var(--space-sm);
  margin-top: var(--space-md);
}

.commandbar-project,
.commandbar-episode,
.commandbar-next {
  min-width: 0;
  padding: var(--space-md);
  border: 1px solid var(--color-border-subtle);
  border-radius: var(--radius-md);
  background: var(--color-surface-panel);
}

.commandbar-project,
.commandbar-episode {
  display: grid;
  align-content: start;
  gap: 4px;
}

.commandbar-project p,
.commandbar-episode > span,
.commandbar-next p {
  margin: 0;
  color: var(--color-action-primary);
  font-family: var(--font-code);
  font-size: 0.64rem;
  font-weight: var(--weight-bold);
  letter-spacing: 0.06em;
  text-transform: uppercase;
}

.commandbar-project h2,
.commandbar-next strong {
  overflow: hidden;
  color: var(--color-text-primary);
  font-size: var(--text-md);
  text-overflow: ellipsis;
  white-space: nowrap;
}

.commandbar-project h2 {
  margin: 0;
  font-family: var(--font-editorial);
  font-size: var(--text-xl);
}

.commandbar-project small,
.commandbar-episode small,
.commandbar-next small {
  overflow: hidden;
  color: var(--color-text-tertiary);
  font-size: var(--text-xs);
  line-height: var(--leading-sm);
  text-overflow: ellipsis;
}

.commandbar-episode select {
  width: 100%;
  min-height: var(--control-sm);
  padding: 0 var(--space-sm);
  border: 1px solid var(--color-border);
  border-radius: var(--radius-sm);
  color: var(--color-text-primary);
  background: var(--color-bg-deep);
  font: inherit;
  font-size: var(--text-sm);
}

.commandbar-next {
  display: flex;
  align-items: center;
  justify-content: space-between;
  gap: var(--space-md);
  background:
    linear-gradient(110deg, var(--color-action-soft), transparent 54%), var(--color-surface-panel);
}

.commandbar-next > div {
  display: grid;
  min-width: 0;
  gap: 3px;
}

.commandbar-next small {
  display: -webkit-box;
  overflow: hidden;
  -webkit-box-orient: vertical;
  -webkit-line-clamp: 2;
  white-space: normal;
}

.button-primary {
  display: inline-flex;
  min-height: var(--control-md);
  flex: 0 0 auto;
  align-items: center;
  justify-content: center;
  padding: 0 var(--space-lg);
  border-radius: var(--radius-md);
  color: var(--color-text-on-accent);
  background: var(--color-action-primary);
  font-size: var(--text-sm);
  font-weight: var(--weight-bold);
  text-decoration: none;
  white-space: nowrap;
}

.button-primary:hover {
  background: var(--color-action-hover);
}

.workbench-focus-tools {
  display: flex;
  align-items: center;
  justify-content: space-between;
  gap: var(--space-md);
  margin-top: var(--space-md);
  padding: var(--space-sm) var(--space-md);
  border: 1px solid var(--color-border-subtle);
  border-radius: var(--radius-md);
  background: var(--color-bg-deep);
}

.workbench-focus-tools p {
  display: flex;
  min-width: 0;
  flex-wrap: wrap;
  align-items: baseline;
  gap: var(--space-sm);
  margin: 0;
  color: var(--color-text-tertiary);
  font-size: var(--text-xs);
}

.workbench-focus-tools strong {
  color: var(--color-text-primary);
  font-size: var(--text-sm);
}

.workbench-focus-tools small {
  color: var(--color-status-warning);
  font-size: var(--text-xs);
}

.workbench-intake-guide {
  display: flex;
  align-items: center;
  justify-content: space-between;
  gap: var(--space-md);
  margin-top: var(--space-md);
  padding: var(--space-md) var(--space-lg);
  border: 1px solid var(--color-selection-border);
  border-radius: var(--radius-lg);
  background: var(--color-selection-soft);
}

.workbench-intake-guide > div {
  display: grid;
  min-width: 0;
  gap: 3px;
}

.workbench-intake-guide p {
  margin: 0;
  color: var(--color-selection);
  font-size: var(--text-xs);
  font-weight: var(--weight-semibold);
}

.workbench-intake-guide strong {
  color: var(--color-text-primary);
  font-size: var(--text-md);
}

.workbench-intake-guide span {
  color: var(--color-text-secondary);
  font-size: var(--text-sm);
  line-height: var(--leading-sm);
}

.workbench-intake-guide .button-secondary {
  flex: 0 0 auto;
}

.workbench-layout {
  display: grid;
  grid-template-columns: minmax(0, 1fr);
  gap: var(--space-md);
  align-items: start;
  margin-top: var(--space-md);
}

.workbench-stage-main,
.workbench-inspector-shell {
  min-width: 0;
}

.workbench-stage-main {
  display: grid;
  gap: var(--space-md);
  align-content: start;
}

.workbench-inspector-shell {
  position: fixed;
  z-index: calc(var(--layer-float) + 2);
  top: 76px;
  right: 16px;
  bottom: 16px;
  display: none;
  width: min(380px, calc(100vw - 32px));
  max-height: none;
  transform: translateX(calc(100% + 24px));
  transition: transform 180ms var(--motion-easing);
  overflow-y: auto;
}

.workbench-inspector-shell.open {
  display: block;
  transform: translateX(0);
}

.workbench-inspector-shell .drawer-close--inspector {
  display: inline-flex;
  width: 100%;
  margin-top: var(--space-sm);
  justify-content: center;
}

.workbench-layout > :last-child {
  grid-column: 1 / -1;
}

.workbench-backdrop {
  position: fixed;
  z-index: calc(var(--layer-float) + 1);
  inset: 60px 0 0;
  background: rgb(0 0 0 / 45%);
  backdrop-filter: blur(2px);
}

@media (max-width: 1120px) {
  .workbench-commandbar {
    grid-template-columns: minmax(0, 1.15fr) minmax(240px, 0.85fr);
  }

  .commandbar-next {
    grid-column: 1 / -1;
  }
}

@media (max-width: 700px) {
  .workbench-commandbar {
    grid-template-columns: minmax(0, 1fr);
  }

  .commandbar-next {
    align-items: stretch;
    flex-direction: column;
  }

  .commandbar-next .button-primary {
    width: 100%;
  }

  .workbench-focus-tools {
    align-items: stretch;
    flex-direction: column;
  }

  .workbench-intake-guide {
    align-items: stretch;
    flex-direction: column;
  }

  .workbench-intake-guide .button-secondary {
    width: 100%;
  }

  .workbench-focus-tools .ui-button {
    width: 100%;
    white-space: normal;
  }

  .workbench-inspector-shell {
    top: 68px;
    right: 12px;
    bottom: 12px;
    left: 12px;
    width: auto;
  }
}
</style>
