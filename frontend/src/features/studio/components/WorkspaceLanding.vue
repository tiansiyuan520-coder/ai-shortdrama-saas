<script setup lang="ts">
import { computed, onMounted, ref } from "vue";
import { useRoute, useRouter } from "vue-router";

import {
  UiAlert,
  UiButton,
  UiEmptyState,
  UiErrorState,
  UiLoadingState,
  UiStatusBadge,
} from "../../../design-system";
import { studioApi } from "../api";
import { errorMessage } from "../format";
import { buildProjectOverviewAction, selectCurrentEpisode } from "../projectOverview";
import { storyboardApi } from "../../storyboard/api";
import type { Episode, Project, Script, StudioAsset, WorkspaceMode } from "../types";
import {
  PRODUCTION_TYPE_HINTS,
  PRODUCTION_TYPE_LABELS,
  PROJECT_STATUS_LABELS,
  PROJECT_TYPE_LABELS,
  WORKSPACE_MODE_LABELS,
} from "../types";
import StudioPageHeader from "./StudioPageHeader.vue";
import { useProjectWorkspaceStore } from "../../../stores/projectWorkspace";

const props = defineProps<{ mode: Extract<WorkspaceMode, "AI_DIRECTOR" | "STANDARD_WORKBENCH"> }>();
const route = useRoute();
const router = useRouter();
const workspaceStore = useProjectWorkspaceStore();
const projectId = computed(() => String(route.params.projectId ?? ""));
const project = ref<Project | null>(null);
const scripts = ref<Script[]>([]);
const episodes = ref<Episode[]>([]);
const assets = ref<StudioAsset[]>([]);
const storyboards = ref<{ id: string; name: string }[]>([]);
const loading = ref(true);
const error = ref("");

const currentEpisode = computed(() =>
  workspaceStore.state?.current_episode_id
    ? selectCurrentEpisode(episodes.value, workspaceStore.state.current_episode_id)
    : null,
);
const currentScript = computed(
  () =>
    scripts.value.find((script) => script.id === workspaceStore.state?.current_script_id) ??
    (currentEpisode.value
      ? scripts.value.find((script) => script.id === currentEpisode.value?.script_id)
      : null),
);
const currentStoryboard = computed(
  () =>
    storyboards.value.find(
      (storyboard) => storyboard.id === workspaceStore.state?.current_storyboard_id,
    ) ?? null,
);
const nextAction = computed(() =>
  buildProjectOverviewAction(scripts.value, episodes.value, currentEpisode.value),
);
const assetCounts = computed(() => ({
  character: assets.value.filter((item) => item.asset_type === "character").length,
  scene: assets.value.filter((item) => item.asset_type === "scene").length,
  prop: assets.value.filter((item) => item.asset_type === "prop").length,
}));
const productionTypeLabel = computed(() =>
  project.value?.production_type === "UNSPECIFIED"
    ? project.value
      ? PROJECT_TYPE_LABELS[project.value.project_type]
      : "作品类型待确认"
    : project.value
      ? PRODUCTION_TYPE_LABELS[project.value.production_type]
      : "作品类型待确认",
);
const productionTypeHint = computed(() =>
  project.value?.production_type === "UNSPECIFIED"
    ? "当前项目尚未选择制作类型"
    : project.value
      ? PRODUCTION_TYPE_HINTS[project.value.production_type]
      : "",
);
const title = computed(() =>
  props.mode === "AI_DIRECTOR"
    ? "一句话开始，由 AI 导演带你完成剧本草案。"
    : "按制作阶段继续完成整部短剧。",
);
const description = computed(() =>
  props.mode === "AI_DIRECTOR"
    ? "你只需要确认故事方向、人物与风格、剧本草案。分集和分镜交给制作台继续。"
    : "故事、资产、剧本、分集、分镜、生成、审核和交付继续使用现有真实页面；本页负责显示当前阶段和安全下一步。",
);
const nextActionTarget = computed(() => {
  const action = nextAction.value;
  return {
    name: action.routeName,
    params: { projectId: projectId.value },
    query: action.query,
  };
});
const stages = computed(() =>
  props.mode === "AI_DIRECTOR"
    ? [
        {
          label: "想法与类型",
          description: "告诉 AI 导演你想拍什么。",
          routeName: "project-director",
          complete: Boolean(project.value),
        },
        {
          label: "故事方向",
          description: "从少量故事方案中确认一个方向。",
          routeName: "project-story",
          complete: scripts.value.length > 0,
        },
        {
          label: "人物与风格",
          description: "确认主要角色和整体视觉方向。",
          routeName: "project-characters",
          complete: assets.value.length > 0,
        },
        {
          label: "剧本草案",
          description: "确认 AI 生成的剧本草案，再交给制作台。",
          routeName: "project-scripts",
          complete: scripts.value.length > 0,
        },
      ]
    : [
        {
          label: "故事与源文",
          description: "准备灵感、小说或已有剧本。",
          routeName: "project-story",
          complete: scripts.value.length > 0,
        },
        {
          label: "角色与场景",
          description: "建立可持续复用的角色、场景和道具。",
          routeName: "project-characters",
          complete: assets.value.length > 0,
        },
        {
          label: "剧本与分集",
          description: "完成剧本，并把内容拆成可制作的分集。",
          routeName: "project-episodes",
          complete: episodes.value.length > 0,
        },
        {
          label: "分镜",
          description: "把剧本内容组织为场景、事件、镜头和故事板。",
          routeName: "project-storyboard",
          complete: episodes.value.length > 0,
        },
        {
          label: "画面与镜头生成",
          description: "只使用已配置的真实模型能力提交任务。",
          routeName: "project-media-generation",
          complete: false,
        },
        {
          label: "审核与交付",
          description: "核对结果、处理问题并导出项目资料。",
          routeName: "project-exports",
          complete: false,
        },
      ],
);

function routeFor(name: string) {
  return { name, params: { projectId: projectId.value } };
}

async function load() {
  loading.value = true;
  error.value = "";
  try {
    const hadPersistedState = Boolean(workspaceStore.state?.updated_at);
    await workspaceStore.load(projectId.value, true);
    await workspaceStore.update({ workspace_mode: props.mode });
    const [projectData, scriptData, episodeData, characterData, sceneData, propData] =
      await Promise.all([
        studioApi.getProject(projectId.value),
        studioApi.listScripts(projectId.value),
        studioApi.listEpisodes(projectId.value),
        studioApi.listAssets(projectId.value, "character"),
        studioApi.listAssets(projectId.value, "scene"),
        studioApi.listAssets(projectId.value, "prop"),
      ]);
    project.value = projectData;
    scripts.value = scriptData.items;
    episodes.value = episodeData.items;
    assets.value = [...characterData.items, ...sceneData.items, ...propData.items];
    if (!hadPersistedState && !workspaceStore.state?.current_episode_id && episodes.value.length) {
      const initialEpisode = selectCurrentEpisode(episodes.value);
      if (initialEpisode) {
        await workspaceStore.update({
          current_script_id: initialEpisode.script_id,
          current_episode_id: initialEpisode.id,
          current_storyboard_id: null,
          current_shot_id: null,
        });
      }
    }
    if (currentEpisode.value) {
      await loadStoryboards(currentEpisode.value.id);
    } else {
      storyboards.value = [];
    }
  } catch (cause) {
    error.value = errorMessage(cause);
  } finally {
    loading.value = false;
  }
}

async function chooseEpisode(event: Event) {
  const value = (event.target as HTMLSelectElement).value;
  const episode = episodes.value.find((item) => item.id === value) ?? null;
  const succeeded = await workspaceStore.update({
    current_script_id: episode?.script_id ?? workspaceStore.state?.current_script_id ?? null,
    current_episode_id: episode?.id ?? null,
    current_storyboard_id: null,
    current_shot_id: null,
  });
  if (!succeeded) return;
  await loadStoryboards(value);
  const nextQuery = { ...route.query };
  if (value) nextQuery.episodeId = value;
  else delete nextQuery.episodeId;
  await router.replace({
    name: route.name ?? "project-workbench",
    params: route.params,
    query: nextQuery,
  });
}

async function chooseScript(event: Event) {
  const value = (event.target as HTMLSelectElement).value;
  const selectedScript = scripts.value.find((script) => script.id === value) ?? null;
  const clearEpisode =
    !selectedScript ||
    !currentEpisode.value ||
    currentEpisode.value.script_id !== selectedScript.id;
  const succeeded = await workspaceStore.update({
    current_script_id: selectedScript?.id ?? null,
    ...(clearEpisode
      ? {
          current_episode_id: null,
          current_storyboard_id: null,
          current_shot_id: null,
        }
      : {}),
  });
  if (!succeeded) return;
  if (clearEpisode) {
    storyboards.value = [];
    const nextQuery = { ...route.query };
    delete nextQuery.episodeId;
    await router.replace({
      name: route.name ?? "project-workbench",
      params: route.params,
      query: nextQuery,
    });
  }
}

async function chooseStoryboard(event: Event) {
  const value = (event.target as HTMLSelectElement).value;
  await workspaceStore.update({
    current_storyboard_id: value || null,
    current_shot_id: null,
  });
}

async function loadStoryboards(episodeId: string) {
  if (!episodeId) {
    storyboards.value = [];
    return;
  }
  try {
    storyboards.value = (await storyboardApi.list(projectId.value, episodeId, "storyboard")) as {
      id: string;
      name: string;
    }[];
  } catch {
    storyboards.value = [];
  }
}

onMounted(load);
</script>

<template>
  <section>
    <div class="breadcrumb-row">
      <RouterLink :to="{ name: 'project-detail', params: { projectId } }">
        ← {{ project?.name || "项目" }}
      </RouterLink>
    </div>

    <UiLoadingState v-if="loading" title="正在打开创作工作空间" />
    <UiErrorState v-else-if="error" title="无法打开工作空间" :description="error">
      <UiButton variant="secondary" @click="load">重新加载</UiButton>
    </UiErrorState>
    <template v-else-if="project">
      <StudioPageHeader
        :eyebrow="`${WORKSPACE_MODE_LABELS[props.mode]} / ${productionTypeLabel}`"
        :title="title"
        :description="description"
      >
        <template #actions>
          <RouterLink class="button-secondary" :to="routeFor('project-detail')">
            项目概览
          </RouterLink>
          <RouterLink
            v-if="props.mode === 'AI_DIRECTOR'"
            class="button-primary"
            :to="routeFor('project-workbench')"
          >
            打开制作台
          </RouterLink>
          <RouterLink v-else class="button-primary" :to="routeFor('project-director')">
            切换到 AI 导演
          </RouterLink>
        </template>
      </StudioPageHeader>

      <UiAlert
        v-if="workspaceStore.error"
        tone="error"
        title="创作位置未保存"
        :message="`${workspaceStore.error}。列表已保留原选择，请重试。`"
        closable
        @close="workspaceStore.clearError"
      />

      <div class="workspace-context">
        <div>
          <span>当前作品</span>
          <strong>{{ project.name }}</strong>
          <small
            >{{ PROJECT_STATUS_LABELS[project.status] }} ·
            {{ project.genre || "题材未设置" }}</small
          >
        </div>
        <div>
          <span>当前工作空间</span>
          <strong>{{ WORKSPACE_MODE_LABELS[workspaceStore.workspaceMode] }}</strong>
          <small>{{ productionTypeHint }}</small>
        </div>
        <label>
          <span>当前分集</span>
          <select :value="currentEpisode?.id ?? ''" @change="chooseEpisode">
            <option value="">尚未选择分集</option>
            <option v-for="episode in episodes" :key="episode.id" :value="episode.id">
              第 {{ episode.episode_no }} 集 · {{ episode.title }}
            </option>
          </select>
        </label>
        <label>
          <span>当前剧本</span>
          <select :value="currentScript?.id ?? ''" @change="chooseScript">
            <option value="">尚未选择剧本</option>
            <option v-for="script in scripts" :key="script.id" :value="script.id">
              {{ script.title }}
            </option>
          </select>
        </label>
        <label v-if="props.mode !== 'AI_DIRECTOR'">
          <span>当前分镜</span>
          <select
            :value="currentStoryboard?.id ?? ''"
            :disabled="!currentEpisode || !storyboards.length"
            @change="chooseStoryboard"
          >
            <option value="">
              {{ currentEpisode ? "尚未创建分镜" : "请先选择分集" }}
            </option>
            <option v-for="storyboard in storyboards" :key="storyboard.id" :value="storyboard.id">
              {{ storyboard.name }}
            </option>
          </select>
        </label>
        <small class="workspace-context__save">
          {{
            workspaceStore.saving
              ? "正在保存位置…"
              : workspaceStore.error
                ? "位置未保存，请检查错误提示"
                : "位置已保存，刷新后可以恢复"
          }}
        </small>
      </div>

      <div class="workspace-focus-grid">
        <section class="workspace-next-card">
          <p class="eyebrow">继续创作</p>
          <h2>{{ nextAction.title }}</h2>
          <p>{{ nextAction.description }}</p>
          <div class="workspace-next-card__facts">
            <span>{{ scripts.length }} 本剧本</span>
            <span>{{ episodes.length }} 个分集</span>
            <span>{{ assets.length }} 个资产</span>
          </div>
          <RouterLink class="button-primary" :to="nextActionTarget">
            {{ nextAction.label }}
          </RouterLink>
        </section>

        <section class="workspace-stage-card">
          <div class="workspace-stage-card__heading">
            <div>
              <p class="eyebrow">制作阶段</p>
              <h2>
                {{ props.mode === "AI_DIRECTOR" ? "导演会带你完成这四步" : "项目资料已经连通" }}
              </h2>
            </div>
            <UiStatusBadge
              :tone="
                props.mode === 'AI_DIRECTOR' ? 'info' : episodes.length ? 'success' : 'warning'
              "
              :label="
                props.mode === 'AI_DIRECTOR'
                  ? '轻量引导'
                  : episodes.length
                    ? '已有可制作分集'
                    : '等待建立分集'
              "
            />
          </div>
          <div class="workspace-stage-list">
            <RouterLink
              v-for="(stage, index) in stages"
              :key="stage.label"
              :to="routeFor(stage.routeName)"
            >
              <span class="workspace-stage-list__index">{{ index + 1 }}</span>
              <div>
                <strong>{{ stage.label }}</strong>
                <small>{{ stage.description }}</small>
              </div>
              <span :class="['workspace-stage-list__state', { complete: stage.complete }]">
                {{ stage.complete ? "已有资料" : "进入整理" }}
              </span>
            </RouterLink>
          </div>
        </section>
      </div>

      <UiEmptyState
        v-if="!scripts.length && !episodes.length && !assets.length"
        title="先告诉 AI 导演你想拍什么"
        description="输入故事方向，确认人物和风格，再生成第一版剧本草案。"
      >
        <RouterLink class="button-primary" :to="routeFor('project-story')"
          >准备第一个故事</RouterLink
        >
      </UiEmptyState>

      <section v-else-if="props.mode !== 'AI_DIRECTOR'" class="workspace-object-strip">
        <RouterLink :to="routeFor('project-scripts')">
          <span>剧本</span>
          <strong>{{ scripts.length }}</strong>
          <small>{{ scripts[0]?.title || "尚未创建" }}</small>
        </RouterLink>
        <RouterLink :to="routeFor('project-episodes')">
          <span>分集</span>
          <strong>{{ episodes.length }}</strong>
          <small>{{ currentEpisode?.title || "尚未创建" }}</small>
        </RouterLink>
        <RouterLink :to="routeFor('project-characters')">
          <span>角色</span>
          <strong>{{ assetCounts.character }}</strong>
          <small>跨集复用</small>
        </RouterLink>
        <RouterLink :to="routeFor('project-scenes')">
          <span>场景</span>
          <strong>{{ assetCounts.scene }}</strong>
          <small>统一场景资料</small>
        </RouterLink>
        <RouterLink :to="routeFor('project-props')">
          <span>道具</span>
          <strong>{{ assetCounts.prop }}</strong>
          <small>可关联到分集</small>
        </RouterLink>
      </section>
    </template>
  </section>
</template>

<style scoped>
.workspace-context {
  display: grid;
  grid-template-columns: repeat(3, minmax(0, 1fr));
  gap: var(--space-md);
  align-items: end;
  padding: var(--space-md);
  border: 1px solid var(--color-border-subtle);
  border-radius: var(--radius-lg);
  background: var(--color-surface-panel);
}

.workspace-context > div,
.workspace-context > label {
  display: grid;
  min-width: 0;
  gap: 3px;
}

.workspace-context span {
  color: var(--color-text-tertiary);
  font-size: var(--text-xs);
}

.workspace-context strong {
  overflow: hidden;
  color: var(--color-text-primary);
  font-size: var(--text-md);
  text-overflow: ellipsis;
  white-space: nowrap;
}

.workspace-context small {
  overflow: hidden;
  color: var(--color-text-secondary);
  font-size: var(--text-xs);
  text-overflow: ellipsis;
  white-space: nowrap;
}

.workspace-context select {
  width: 100%;
  min-height: var(--control-sm);
  padding: 0 var(--space-sm);
  border: 1px solid var(--color-border-strong);
  border-radius: var(--radius-sm);
  color: var(--color-text-primary);
  background: var(--color-bg-deep);
}

.workspace-context__save {
  grid-column: 1 / -1;
  color: var(--color-text-tertiary) !important;
}

.workspace-focus-grid {
  display: grid;
  grid-template-columns: minmax(280px, 0.72fr) minmax(0, 1.28fr);
  gap: var(--space-md);
  margin-top: var(--space-md);
}

.workspace-next-card,
.workspace-stage-card {
  min-width: 0;
  padding: var(--space-lg);
  border: 1px solid var(--color-border-subtle);
  border-radius: var(--radius-lg);
  background:
    radial-gradient(360px 240px at 0 0, var(--color-action-soft), transparent 76%),
    var(--color-surface-panel);
}

.workspace-next-card {
  display: flex;
  flex-direction: column;
  align-items: flex-start;
}

.workspace-next-card h2,
.workspace-stage-card h2 {
  margin: var(--space-sm) 0;
  font-family: var(--font-editorial);
  font-size: clamp(1.55rem, 2.4vw, 2.2rem);
  letter-spacing: -0.035em;
}

.workspace-next-card > p {
  margin: 0;
  color: var(--color-text-secondary);
  line-height: var(--leading-lg);
}

.workspace-next-card__facts {
  display: flex;
  flex-wrap: wrap;
  gap: var(--space-sm);
  margin: var(--space-lg) 0;
}

.workspace-next-card__facts span {
  padding: 5px 9px;
  border: 1px solid var(--color-border-subtle);
  border-radius: var(--radius-full);
  color: var(--color-text-secondary);
  background: var(--color-bg-deep);
  font-size: var(--text-xs);
}

.workspace-next-card .button-primary {
  margin-top: auto;
}

.workspace-stage-card__heading {
  display: flex;
  align-items: flex-start;
  justify-content: space-between;
  gap: var(--space-md);
}

.workspace-stage-list {
  display: grid;
  gap: var(--space-xs);
  margin-top: var(--space-md);
}

.workspace-stage-list a {
  display: grid;
  grid-template-columns: 28px minmax(0, 1fr) auto;
  gap: var(--space-sm);
  align-items: center;
  min-width: 0;
  padding: var(--space-sm) var(--space-md);
  border: 1px solid var(--color-border-subtle);
  border-radius: var(--radius-md);
  color: var(--color-text-primary);
  background: var(--color-bg-deep);
  text-decoration: none;
}

.workspace-stage-list a:hover {
  border-color: var(--color-action-soft-strong);
  background: var(--color-surface-raised);
}

.workspace-stage-list__index {
  display: grid;
  width: 26px;
  height: 26px;
  place-items: center;
  border-radius: 50%;
  color: var(--color-action-primary);
  background: var(--color-action-soft);
  font-family: var(--font-code);
  font-size: var(--text-xs);
}

.workspace-stage-list strong,
.workspace-stage-list small {
  display: block;
  overflow: hidden;
  text-overflow: ellipsis;
  white-space: nowrap;
}

.workspace-stage-list small {
  margin-top: 2px;
  color: var(--color-text-tertiary);
  font-size: var(--text-xs);
}

.workspace-stage-list__state {
  color: var(--color-text-tertiary);
  font-size: var(--text-xs);
}

.workspace-stage-list__state.complete {
  color: var(--color-status-success);
}

.workspace-object-strip {
  display: grid;
  grid-template-columns: repeat(5, minmax(0, 1fr));
  gap: var(--space-sm);
  margin-top: var(--space-md);
}

.workspace-object-strip a {
  display: grid;
  min-width: 0;
  gap: 3px;
  padding: var(--space-md);
  border: 1px solid var(--color-border-subtle);
  border-radius: var(--radius-md);
  color: var(--color-text-primary);
  background: var(--color-surface-panel);
  text-decoration: none;
}

.workspace-object-strip a:hover {
  border-color: var(--color-border-strong);
  background: var(--color-surface-raised);
}

.workspace-object-strip span,
.workspace-object-strip small {
  overflow: hidden;
  color: var(--color-text-tertiary);
  font-size: var(--text-xs);
  text-overflow: ellipsis;
  white-space: nowrap;
}

.workspace-object-strip strong {
  color: var(--color-action-primary);
  font-family: var(--font-code);
  font-size: var(--text-xl);
}

@media (max-width: 1100px) {
  .workspace-context {
    grid-template-columns: repeat(2, minmax(0, 1fr));
  }

  .workspace-object-strip {
    grid-template-columns: repeat(3, minmax(0, 1fr));
  }
}

@media (max-width: 820px) {
  .workspace-focus-grid {
    grid-template-columns: minmax(0, 1fr);
  }
}

@media (max-width: 560px) {
  .workspace-context,
  .workspace-object-strip {
    grid-template-columns: minmax(0, 1fr);
  }

  .workspace-stage-card__heading {
    flex-direction: column;
  }

  .workspace-stage-list a {
    grid-template-columns: 28px minmax(0, 1fr);
  }

  .workspace-stage-list__state {
    grid-column: 2;
  }
}
</style>
