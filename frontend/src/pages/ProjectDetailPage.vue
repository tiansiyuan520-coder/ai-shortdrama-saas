<script setup lang="ts">
import { computed, onMounted, reactive, ref } from "vue";
import { useRoute, useRouter } from "vue-router";

import AppDialog from "../features/studio/components/AppDialog.vue";
import ProjectTabs from "../features/studio/components/ProjectTabs.vue";
import StatePanel from "../features/studio/components/StatePanel.vue";
import StudioPageHeader from "../features/studio/components/StudioPageHeader.vue";
import { agentApi } from "../features/agent/api";
import { tasksApi } from "../features/tasks/api";
import { studioApi } from "../features/studio/api";
import StyleLibrary from "../features/style-catalog/components/StyleLibrary.vue";
import { styleCatalogApi } from "../features/style-catalog/api";
import type { ProjectStyleSelection, StyleCatalogItem } from "../features/style-catalog/types";
import { errorMessage, formatDate, formatDuration } from "../features/studio/format";
import { routeForWorkspace } from "../features/studio/projectWorkspace";
import {
  buildProjectOverviewAction,
  selectCurrentEpisode,
} from "../features/studio/projectOverview";
import type {
  Episode,
  MediaAsset,
  Project,
  ProjectInput,
  Script,
  StudioAsset,
} from "../features/studio/types";
import {
  ASSET_TYPE_LABELS,
  EPISODE_STATUS_LABELS,
  MEDIA_KIND_LABELS,
  PROJECT_STATUS_LABELS,
  PRODUCTION_TYPE_LABELS,
  SCRIPT_STATUS_LABELS,
  WORKSPACE_MODE_LABELS,
} from "../features/studio/types";
import { useProjectWorkspaceStore } from "../stores/projectWorkspace";

const route = useRoute();
const router = useRouter();
const workspaceStore = useProjectWorkspaceStore();
const projectId = computed(() => String(route.params.projectId ?? ""));
const project = ref<Project | null>(null);
const scripts = ref<Script[]>([]);
const episodes = ref<Episode[]>([]);
const assets = ref<StudioAsset[]>([]);
const media = ref<MediaAsset[]>([]);
const styleSelection = ref<ProjectStyleSelection | null>(null);
const loading = ref(true);
const saving = ref(false);
const deleting = ref(false);
const error = ref("");
const editOpen = ref(false);
const deleteOpen = ref(false);
const pendingApprovalCount = ref(0);
const failedTaskCount = ref(0);
const blockedTaskCount = ref(0);
const waitingApprovalTaskCount = ref(0);
const styleDialogOpen = ref(false);
const styleSaving = ref(false);
const styleError = ref("");
const styleSavedMessage = ref("");

const form = reactive<ProjectInput>({
  name: "",
  description: "",
  cover_media_id: null,
  project_type: "drama",
  genre: "",
  style: "",
  target_audience: "",
  planned_episode_count: 12,
  episode_duration_seconds: 90,
  status: "planning",
  production_type: "LIVE_ACTION",
});

const cover = computed(
  () => media.value.find((item) => item.id === project.value?.cover_media_id) ?? null,
);
const selectedStyle = computed(() => styleSelection.value?.style ?? null);
const styleLibraryAvailable = computed(() =>
  Boolean(project.value && project.value.production_type !== "UNSPECIFIED"),
);
const requestedEpisodeId = computed(() => {
  const value = route.query.episodeId;
  return typeof value === "string" && value
    ? value
    : (workspaceStore.state?.current_episode_id ?? null);
});
const currentEpisode = computed(() =>
  selectCurrentEpisode(episodes.value, requestedEpisodeId.value),
);
const requestedEpisodeMissing = computed(
  () =>
    Boolean(requestedEpisodeId.value) &&
    episodes.value.length > 0 &&
    !episodes.value.some((episode) => episode.id === requestedEpisodeId.value),
);
const nextAction = computed(() =>
  buildProjectOverviewAction(scripts.value, episodes.value, currentEpisode.value),
);
const nextActionTarget = computed(() => {
  const action = nextAction.value;
  return {
    name: action.routeName,
    params: { projectId: projectId.value },
    query: action.query,
  };
});
const currentEpisodeEditRoute = computed(() =>
  currentEpisode.value
    ? {
        name: "project-episodes",
        params: { projectId: projectId.value },
        query: { episodeId: currentEpisode.value.id, edit: "1" },
      }
    : nextActionTarget.value,
);
const assetGroups = computed(() =>
  (["character", "scene", "prop"] as const).map((type) => ({
    type,
    label: ASSET_TYPE_LABELS[type],
    items: assets.value.filter((item) => item.asset_type === type),
  })),
);
const assetCounts = computed(() => ({
  character: assets.value.filter((item) => item.asset_type === "character").length,
  scene: assets.value.filter((item) => item.asset_type === "scene").length,
  prop: assets.value.filter((item) => item.asset_type === "prop").length,
  media: media.value.length,
}));
const currentEpisodePreview = computed(() => {
  if (!currentEpisode.value) return "";
  const text = currentEpisode.value.summary.trim() || currentEpisode.value.content.trim();
  return text.length > 160 ? `${text.slice(0, 160)}…` : text;
});
const currentEpisodeScript = computed(() => {
  if (!currentEpisode.value) return null;
  return scripts.value.find((script) => script.id === currentEpisode.value?.script_id) ?? null;
});
const unfinishedEpisodeCount = computed(
  () =>
    episodes.value.filter((episode) => episode.status !== "final" && episode.status !== "archived")
      .length,
);
const currentWorkspaceMode = computed(() => workspaceStore.workspaceMode);
const currentWorkspaceLabel = computed(() => WORKSPACE_MODE_LABELS[currentWorkspaceMode.value]);
const continueRouteName = computed(() => routeForWorkspace(currentWorkspaceMode.value));

async function loadProject() {
  loading.value = true;
  error.value = "";
  try {
    await workspaceStore.load(projectId.value, true);
    const [
      projectData,
      scriptData,
      episodeData,
      characterData,
      sceneData,
      propData,
      mediaData,
      taskData,
      approvalData,
      styleSelectionData,
    ] = await Promise.all([
      studioApi.getProject(projectId.value),
      studioApi.listScripts(projectId.value),
      studioApi.listEpisodes(projectId.value),
      studioApi.listAssets(projectId.value, "character"),
      studioApi.listAssets(projectId.value, "scene"),
      studioApi.listAssets(projectId.value, "prop"),
      studioApi.listMedia(projectId.value),
      tasksApi.listTasks(projectId.value),
      agentApi.listApprovals(projectId.value, "pending"),
      styleCatalogApi.getProjectSelection(projectId.value),
    ]);
    project.value = projectData;
    scripts.value = scriptData.items;
    episodes.value = episodeData.items;
    assets.value = [...characterData.items, ...sceneData.items, ...propData.items];
    media.value = mediaData.items;
    pendingApprovalCount.value = approvalData.length;
    failedTaskCount.value = taskData.items.filter((task) => task.status === "FAILED").length;
    blockedTaskCount.value = taskData.items.filter((task) => task.status === "BLOCKED").length;
    waitingApprovalTaskCount.value = taskData.items.filter(
      (task) => task.status === "WAITING_APPROVAL",
    ).length;
    styleSelection.value = styleSelectionData;
  } catch (cause) {
    error.value = errorMessage(cause);
  } finally {
    loading.value = false;
  }
}

function openEdit() {
  if (!project.value) return;
  Object.assign(form, {
    name: project.value.name,
    description: project.value.description,
    cover_media_id: project.value.cover_media_id,
    project_type: project.value.project_type,
    genre: project.value.genre,
    style: project.value.style,
    target_audience: project.value.target_audience,
    planned_episode_count: project.value.planned_episode_count,
    episode_duration_seconds: project.value.episode_duration_seconds,
    status: project.value.status,
    production_type:
      project.value.production_type === "UNSPECIFIED"
        ? "LIVE_ACTION"
        : project.value.production_type,
  } satisfies ProjectInput);
  error.value = "";
  editOpen.value = true;
}

async function saveProject() {
  if (!form.name.trim()) {
    error.value = "项目名称不能为空";
    return;
  }
  saving.value = true;
  error.value = "";
  try {
    project.value = await studioApi.updateProject(projectId.value, {
      name: form.name,
      description: form.description,
      cover_media_id: form.cover_media_id,
      project_type: form.project_type,
      target_audience: form.target_audience,
      planned_episode_count: form.planned_episode_count,
      episode_duration_seconds: form.episode_duration_seconds,
      status: form.status,
    });
    editOpen.value = false;
  } catch (cause) {
    error.value = errorMessage(cause);
  } finally {
    saving.value = false;
  }
}

function openStyleLibrary() {
  if (!styleLibraryAvailable.value) return;
  editOpen.value = false;
  styleError.value = "";
  styleSavedMessage.value = "";
  styleDialogOpen.value = true;
}

async function updateStyleSelection(style: StyleCatalogItem, genreKey: string) {
  styleSaving.value = true;
  styleError.value = "";
  styleSavedMessage.value = "";
  try {
    const saved = await styleCatalogApi.updateProjectSelection(
      projectId.value,
      style.style_id,
      genreKey,
    );
    styleSelection.value = saved;
    if (project.value) {
      project.value.genre = saved.genre.label;
      project.value.style = saved.style.name;
    }
    styleSavedMessage.value = `已保存：${saved.genre.label} · ${saved.style.name}`;
  } catch (cause) {
    styleError.value = errorMessage(cause);
  } finally {
    styleSaving.value = false;
  }
}

async function deleteProject() {
  deleting.value = true;
  error.value = "";
  try {
    await studioApi.deleteProject(projectId.value);
    deleteOpen.value = false;
    await router.push({ name: "projects" });
  } catch (cause) {
    error.value = errorMessage(cause);
  } finally {
    deleting.value = false;
  }
}

function routeFor(name: string) {
  return { name, params: { projectId: projectId.value } };
}

function episodeRoute(episode: Episode) {
  return {
    name: "project-episodes",
    params: { projectId: projectId.value },
    query: { episodeId: episode.id },
  };
}

onMounted(loadProject);
</script>

<template>
  <section v-if="!loading && project">
    <div class="breadcrumb-row">
      <button type="button" class="text-button" @click="router.push({ name: 'projects' })">
        ← 所有项目
      </button>
      <ProjectTabs :project-id="projectId" />
    </div>

    <StudioPageHeader
      eyebrow="继续创作"
      :title="project.name"
      :description="project.description || '从当前作品状态继续进入 AI 导演、标准制作台或无限画布。'"
    >
      <template #actions>
        <button class="button-secondary" type="button" @click="openEdit">编辑项目</button>
        <button class="button-danger-ghost" type="button" @click="deleteOpen = true">
          删除项目
        </button>
      </template>
    </StudioPageHeader>

    <div v-if="error" class="inline-alert inline-alert--error" role="alert">
      <span>{{ error }}</span>
      <button type="button" @click="error = ''">关闭</button>
    </div>

    <section class="continue-strip" aria-label="继续创作">
      <div class="continue-strip__copy">
        <p class="eyebrow">CONTINUE CREATING</p>
        <h2>{{ currentEpisode ? currentEpisode.title : "从项目资料继续" }}</h2>
        <p>上次使用 {{ currentWorkspaceLabel }}。当前作品的剧本、资产、分镜和创作位置都已保存。</p>
        <RouterLink
          class="button-primary"
          :to="{
            name: continueRouteName,
            params: { projectId },
            query: currentEpisode ? { episodeId: currentEpisode.id } : undefined,
          }"
        >
          继续 {{ currentWorkspaceLabel }}
        </RouterLink>
      </div>
      <div class="continue-strip__workspaces">
        <RouterLink
          :to="{
            name: 'project-director',
            params: { projectId },
            query: currentEpisode ? { episodeId: currentEpisode.id } : undefined,
          }"
        >
          <span>AI 导演</span>
          <strong>由 AI 带路</strong>
          <small>适合只有灵感或希望逐步确认</small>
        </RouterLink>
        <RouterLink
          :to="{
            name: 'project-workbench',
            params: { projectId },
            query: currentEpisode ? { episodeId: currentEpisode.id } : undefined,
          }"
        >
          <span>标准制作台</span>
          <strong>连续专业制作</strong>
          <small>故事、资产、剧本、分镜与交付</small>
        </RouterLink>
        <RouterLink :to="{ name: 'project-workflows', params: { projectId } }">
          <span>无限画布</span>
          <strong>自由组织关系</strong>
          <small>使用真实业务引用搭建创作流程</small>
        </RouterLink>
      </div>
      <div class="continue-strip__signals">
        <div>
          <span>待确认</span>
          <strong>{{ pendingApprovalCount + waitingApprovalTaskCount }}</strong>
        </div>
        <div>
          <span>失败任务</span>
          <strong>{{ failedTaskCount }}</strong>
        </div>
        <div>
          <span>阻塞任务</span>
          <strong>{{ blockedTaskCount }}</strong>
        </div>
      </div>
    </section>

    <section class="overview-summary" aria-label="项目概况">
      <div class="overview-summary__identity">
        <div class="overview-summary__cover">
          <img v-if="cover" :src="cover.content_url" :alt="project.name" />
          <span v-else aria-hidden="true">{{ project.name.slice(0, 2) }}</span>
        </div>
        <div>
          <p class="eyebrow">PROJECT / CURRENT STATE</p>
          <div class="overview-summary__status">
            <span class="status-pill" :data-status="project.status">
              {{ PROJECT_STATUS_LABELS[project.status] }}
            </span>
            <span>
              {{
                project.production_type === "UNSPECIFIED"
                  ? "作品类型待确认"
                  : PRODUCTION_TYPE_LABELS[project.production_type]
              }}
            </span>
            <span v-if="project.genre">{{ project.genre }}</span>
          </div>
          <p class="overview-summary__copy">
            {{ project.description || "尚未填写项目简介。" }}
          </p>
        </div>
      </div>
      <dl class="overview-summary__facts">
        <div>
          <dt>预计集数</dt>
          <dd>{{ project.planned_episode_count }}</dd>
        </div>
        <div>
          <dt>已建分集</dt>
          <dd>{{ episodes.length }}</dd>
        </div>
        <div>
          <dt>待完成</dt>
          <dd>{{ unfinishedEpisodeCount }}</dd>
        </div>
        <div>
          <dt>单集时长</dt>
          <dd>{{ formatDuration(project.episode_duration_seconds) }}</dd>
        </div>
      </dl>
    </section>

    <section class="overview-style-band" aria-label="项目视觉风格">
      <div class="overview-style-band__visual">
        <img
          v-if="selectedStyle"
          :src="selectedStyle.cover.content_url"
          :alt="selectedStyle.cover.alt_text"
        />
        <div v-else class="overview-style-band__placeholder" aria-hidden="true">风</div>
      </div>
      <div class="overview-style-band__copy">
        <p class="eyebrow">PROJECT LOOK / THEME × VISUAL STYLE</p>
        <h2>{{ selectedStyle?.name || "视觉风格尚未选择" }}</h2>
        <div v-if="styleSelection" class="overview-style-band__meta">
          <span>题材 · {{ styleSelection.genre.label }}</span>
          <span>{{ PRODUCTION_TYPE_LABELS[styleSelection.production_type] }}</span>
          <span>风格版本 v{{ selectedStyle?.version_no }}</span>
        </div>
        <p v-if="selectedStyle">{{ selectedStyle.one_line_description }}</p>
        <p v-else>
          故事题材与视觉风格分开保存。打开风格库查看完整样例后，再确认当前项目的画面方向。
        </p>
        <small v-if="selectedStyle" class="overview-style-band__rights">
          开发期样例，商用前必须替换或完成来源与授权复核
        </small>
      </div>
      <div class="overview-style-band__actions">
        <button
          class="button-secondary"
          type="button"
          :disabled="!styleLibraryAvailable"
          @click="openStyleLibrary"
        >
          {{ selectedStyle ? "查看或更换风格" : "打开风格库" }}
        </button>
        <span v-if="!styleLibraryAvailable">请先确认作品类型</span>
        <span v-else>不是一级导航，随项目设置保存</span>
      </div>
    </section>

    <div class="overview-focus-grid">
      <section class="overview-current-episode">
        <div class="overview-current-episode__head">
          <div>
            <p class="eyebrow">CURRENT EPISODE</p>
            <h2 v-if="currentEpisode">
              EP {{ String(currentEpisode.episode_no).padStart(2, "0") }} ·
              {{ currentEpisode.title }}
            </h2>
            <h2 v-else>尚未创建分集</h2>
          </div>
          <span v-if="currentEpisode" class="status-pill" :data-status="currentEpisode.status">
            {{ EPISODE_STATUS_LABELS[currentEpisode.status] }}
          </span>
          <span v-else class="status-pill">待开始</span>
        </div>

        <template v-if="currentEpisode">
          <p v-if="requestedEpisodeMissing" class="overview-inline-note" role="status">
            指定的分集不存在，已改为显示当前推荐分集。
          </p>
          <p class="overview-current-episode__copy">
            {{ currentEpisodePreview || "当前集尚未填写梗概或正文。" }}
          </p>
          <dl class="overview-current-episode__facts">
            <div>
              <dt>所属剧本</dt>
              <dd>{{ currentEpisodeScript?.title || "未知剧本" }}</dd>
            </div>
            <div>
              <dt>正文</dt>
              <dd>
                {{
                  currentEpisode.content.trim() ? `${currentEpisode.content.length} 字` : "尚未填写"
                }}
              </dd>
            </div>
            <div>
              <dt>时长</dt>
              <dd>{{ formatDuration(currentEpisode.duration_seconds) }}</dd>
            </div>
            <div>
              <dt>更新</dt>
              <dd>{{ formatDate(currentEpisode.updated_at) }}</dd>
            </div>
          </dl>
          <div class="overview-current-episode__actions">
            <RouterLink class="button-primary" :to="currentEpisodeEditRoute">
              打开当前集
            </RouterLink>
            <RouterLink class="button-secondary" :to="routeFor('project-episodes')">
              全部分集
            </RouterLink>
          </div>
        </template>

        <div v-else class="overview-empty-state">
          <span class="overview-empty-state__mark" aria-hidden="true">集</span>
          <div>
            <h3>{{ scripts.length ? "先创建第一集" : "先建立项目剧本" }}</h3>
            <p>
              {{
                scripts.length
                  ? "剧本已经建立，可以创建分集并填写本集梗概与正文。"
                  : "分集必须归属于剧本。完成剧本后再创建分集。"
              }}
            </p>
          </div>
          <RouterLink class="button-primary" :to="nextActionTarget">
            {{ scripts.length ? "创建分集" : "打开剧本" }}
          </RouterLink>
        </div>
      </section>

      <section class="overview-next-action">
        <div class="overview-next-action__mark" aria-hidden="true">→</div>
        <p class="eyebrow">NEXT SAFE ACTION</p>
        <h2>{{ nextAction.title }}</h2>
        <p>{{ nextAction.description }}</p>
        <RouterLink class="button-primary" :to="nextActionTarget">
          {{ nextAction.label }}
        </RouterLink>
        <small>根据当前项目的剧本、分集和正文数据计算，不使用虚拟进度。</small>
      </section>
    </div>

    <div class="overview-object-grid">
      <RouterLink class="overview-object-card" :to="routeFor('project-scripts')">
        <span class="overview-object-card__count">{{
          String(scripts.length).padStart(2, "0")
        }}</span>
        <div>
          <p class="eyebrow">CREATIVE / SCRIPT</p>
          <h2>剧本</h2>
          <p>
            {{
              scripts.length
                ? `${scripts.length} 本 · 最近修订 ${scripts[0]?.current_revision ?? 0}`
                : "尚未创建剧本"
            }}
          </p>
        </div>
      </RouterLink>
      <RouterLink class="overview-object-card" :to="routeFor('project-episodes')">
        <span class="overview-object-card__count">{{
          String(episodes.length).padStart(2, "0")
        }}</span>
        <div>
          <p class="eyebrow">CREATIVE / EPISODE</p>
          <h2>分集</h2>
          <p>{{ unfinishedEpisodeCount }} 集待完成 · 计划 {{ project.planned_episode_count }} 集</p>
        </div>
      </RouterLink>
      <RouterLink class="overview-object-card" :to="routeFor('project-characters')">
        <span class="overview-object-card__count">{{
          String(assets.length).padStart(2, "0")
        }}</span>
        <div>
          <p class="eyebrow">ASSET / LIBRARY</p>
          <h2>资产</h2>
          <p>
            {{ assetCounts.character }} 角色 · {{ assetCounts.scene }} 场景 ·
            {{ assetCounts.prop }} 道具
          </p>
        </div>
      </RouterLink>
      <RouterLink class="overview-object-card" :to="routeFor('project-media')">
        <span class="overview-object-card__count">{{ String(media.length).padStart(2, "0") }}</span>
        <div>
          <p class="eyebrow">ASSET / MEDIA</p>
          <h2>素材</h2>
          <p>{{ media.length ? "图片、视频、音频和文档" : "尚未上传项目素材" }}</p>
        </div>
      </RouterLink>
    </div>

    <div class="overview-content-grid">
      <section class="content-band overview-panel">
        <div class="content-band__heading">
          <div>
            <p class="eyebrow">EPISODE BOARD</p>
            <h2>分集状态</h2>
          </div>
          <RouterLink :to="routeFor('project-episodes')">管理分集 →</RouterLink>
        </div>
        <p v-if="!episodes.length" class="muted-copy">
          尚无分集。{{
            scripts.length ? "创建第一集后，这里会显示真实制作状态。" : "请先创建剧本。"
          }}
        </p>
        <div v-else class="project-episode-list">
          <RouterLink
            v-for="episode in episodes"
            :key="episode.id"
            :to="episodeRoute(episode)"
            :class="{ active: episode.id === currentEpisode?.id }"
          >
            <span class="project-episode-list__number">
              EP {{ String(episode.episode_no).padStart(2, "0") }}
            </span>
            <div>
              <strong>{{ episode.title }}</strong>
              <small>{{ episode.content ? `${episode.content.length} 字` : "尚无正文" }}</small>
            </div>
            <span class="status-pill" :data-status="episode.status">
              {{ EPISODE_STATUS_LABELS[episode.status] }}
            </span>
          </RouterLink>
        </div>
      </section>

      <section class="content-band overview-panel">
        <div class="content-band__heading">
          <div>
            <p class="eyebrow">SCRIPT LIBRARY</p>
            <h2>项目剧本</h2>
          </div>
          <RouterLink :to="routeFor('project-scripts')">管理剧本 →</RouterLink>
        </div>
        <p v-if="!scripts.length" class="muted-copy">尚未创建项目剧本。</p>
        <div v-else class="project-script-list">
          <RouterLink v-for="script in scripts" :key="script.id" :to="routeFor('project-scripts')">
            <div>
              <strong>{{ script.title }}</strong>
              <small>当前修订 v{{ script.current_revision }}</small>
            </div>
            <span class="status-pill" :data-status="script.status">
              {{ SCRIPT_STATUS_LABELS[script.status] }}
            </span>
          </RouterLink>
        </div>
        <div class="overview-meta">
          <span>风格：{{ project.style || "未设置" }}</span>
          <span>受众：{{ project.target_audience || "未设置" }}</span>
          <span>创建：{{ formatDate(project.created_at) }}</span>
          <span>更新：{{ formatDate(project.updated_at) }}</span>
        </div>
      </section>
    </div>

    <section class="content-band overview-panel">
      <div class="content-band__heading">
        <div>
          <p class="eyebrow">PROJECT MATERIALS</p>
          <h2>创作素材</h2>
        </div>
        <RouterLink :to="routeFor('project-media')">管理全部素材 →</RouterLink>
      </div>
      <p v-if="!media.length" class="muted-copy">尚未上传项目素材。</p>
      <div v-else class="project-media-preview">
        <a
          v-for="item in media.slice(0, 8)"
          :key="item.id"
          :href="item.content_url"
          target="_blank"
          rel="noreferrer"
        >
          <span>{{ MEDIA_KIND_LABELS[item.media_kind] }}</span>
          <strong>{{ item.display_name }}</strong>
        </a>
      </div>
    </section>

    <section class="content-band overview-panel">
      <div class="content-band__heading">
        <div>
          <p class="eyebrow">ASSET LIBRARY</p>
          <h2>角色、场景与道具</h2>
        </div>
      </div>
      <div class="asset-overview">
        <div v-for="group in assetGroups" :key="group.type">
          <div class="asset-overview__head">
            <span>{{ group.label }}</span>
            <RouterLink
              :to="{
                name:
                  group.type === 'character'
                    ? 'project-characters'
                    : group.type === 'scene'
                      ? 'project-scenes'
                      : 'project-props',
                params: { projectId },
              }"
            >
              管理 {{ group.label }} →
            </RouterLink>
          </div>
          <p v-if="!group.items.length" class="muted-copy">尚未创建{{ group.label }}资产。</p>
          <div v-else class="mini-asset-list">
            <span v-for="asset in group.items.slice(0, 5)" :key="asset.id">
              {{ asset.name }}
            </span>
            <span v-if="group.items.length > 5">+{{ group.items.length - 5 }}</span>
          </div>
        </div>
      </div>
    </section>

    <div class="overview-entry-grid">
      <RouterLink class="overview-entry-card" :to="routeFor('project-agent')">
        <span class="overview-entry-card__mark">助</span>
        <div>
          <p class="eyebrow">ASSISTANT</p>
          <h2>AI 助手</h2>
          <p>查看创作会话、执行记录、待确认操作和已经保存的创作结果。</p>
        </div>
        <span class="overview-entry-card__arrow" aria-hidden="true">→</span>
      </RouterLink>
      <RouterLink class="overview-entry-card" :to="routeFor('project-workflows')">
        <span class="overview-entry-card__mark overview-entry-card__mark--advanced">高</span>
        <div>
          <p class="eyebrow">CANVAS</p>
          <h2>无限画布与项目工具</h2>
          <p>自由编排创作关系，并集中查看制作任务和项目设置。</p>
        </div>
        <span class="overview-entry-card__arrow" aria-hidden="true">→</span>
      </RouterLink>
    </div>

    <section class="overview-task-boundary" aria-label="项目制作任务入口">
      <div>
        <p class="eyebrow">PRODUCTION TASKS / PROJECT SCOPE</p>
        <h2>项目制作任务</h2>
        <p>查看真实任务状态、失败原因、阻塞关系和执行记录；全局任务中心仍保持禁用。</p>
      </div>
      <RouterLink class="button-secondary" :to="routeFor('project-production-tasks')">
        打开任务工作台 →
      </RouterLink>
    </section>

    <AppDialog
      :open="editOpen"
      title="编辑项目资料"
      description="修改会立即保存到 PostgreSQL。"
      :wide="true"
      @close="editOpen = false"
    >
      <form class="studio-form" @submit.prevent="saveProject">
        <label class="field field--full">
          <span>项目名称 *</span>
          <input v-model="form.name" required maxlength="160" />
        </label>
        <label class="field field--full">
          <span>项目简介</span>
          <textarea v-model="form.description" rows="4" maxlength="20000" />
        </label>
        <label class="field">
          <span>内容模式</span>
          <select v-model="form.project_type">
            <option value="drama">剧情短剧</option>
            <option value="narration">旁白解说</option>
            <option value="ad">广告短片</option>
          </select>
        </label>
        <label class="field">
          <span>项目状态</span>
          <select v-model="form.status">
            <option value="planning">筹备中</option>
            <option value="in_production">制作中</option>
            <option value="completed">已完成</option>
            <option value="archived">已归档</option>
          </select>
        </label>
        <label class="field">
          <span>题材</span>
          <input :value="styleSelection?.genre.label || project.genre || '未选择'" disabled />
        </label>
        <label class="field">
          <span>视觉风格</span>
          <input :value="selectedStyle?.name || project.style || '未选择'" disabled />
        </label>
        <div class="field field--full project-style-entry">
          <button
            class="button-secondary"
            type="button"
            :disabled="!styleLibraryAvailable"
            @click="openStyleLibrary"
          >
            {{ selectedStyle ? "打开风格库更换" : "打开风格库选择" }}
          </button>
          <span> 题材与画面风格通过可视化样例确认，并保存为服务端项目选择关系。 </span>
        </div>
        <label class="field">
          <span>目标受众</span>
          <input v-model="form.target_audience" maxlength="120" />
        </label>
        <label class="field">
          <span>项目封面</span>
          <select v-model="form.cover_media_id">
            <option :value="null">不使用封面</option>
            <option v-for="item in media" :key="item.id" :value="item.id">
              {{ item.display_name }} · {{ item.media_kind }}
            </option>
          </select>
        </label>
        <label class="field">
          <span>预计集数</span>
          <input v-model.number="form.planned_episode_count" type="number" min="1" max="500" />
        </label>
        <label class="field">
          <span>单集时长（秒）</span>
          <input v-model.number="form.episode_duration_seconds" type="number" min="10" max="3600" />
        </label>
        <div class="form-actions">
          <button class="button-secondary" type="button" @click="editOpen = false">取消</button>
          <button class="button-primary" type="submit" :disabled="saving">
            {{ saving ? "保存中…" : "保存修改" }}
          </button>
        </div>
      </form>
    </AppDialog>

    <AppDialog
      :open="styleDialogOpen"
      title="项目视觉风格库"
      description="查看完整样例后，为当前项目选择故事题材与视觉风格。保存会立即写入服务端项目关系，不影响第 1 批的创作位置记录。"
      :wide="true"
      @close="styleDialogOpen = false"
    >
      <div class="style-dialog">
        <div v-if="styleError" class="inline-alert inline-alert--error" role="alert">
          <span>风格未保存：{{ styleError }}</span>
          <button type="button" @click="styleError = ''">关闭</button>
        </div>
        <div v-if="styleSavedMessage" class="inline-alert inline-alert--success" role="status">
          <span>{{ styleSavedMessage }}</span>
          <button type="button" @click="styleSavedMessage = ''">关闭</button>
        </div>
        <StyleLibrary
          :production-type="
            project.production_type === 'UNSPECIFIED' ? 'LIVE_ACTION' : project.production_type
          "
          :selected-style-id="selectedStyle?.style_id"
          :selected-genre-key="styleSelection?.genre.genre_key"
          :disabled="styleSaving"
          @select="updateStyleSelection"
        />
      </div>
    </AppDialog>

    <AppDialog
      :open="deleteOpen"
      title="删除这个项目？"
      description="项目及其剧本、分集、资产和素材将不再可见。数据库会保留软删除记录，便于审计和后续恢复设计。"
      @close="deleteOpen = false"
    >
      <div class="danger-confirm">
        <p>
          确认删除 <strong>{{ project.name }}</strong> 吗？这项操作不能在当前界面撤销。
        </p>
        <div class="form-actions">
          <button class="button-secondary" type="button" @click="deleteOpen = false">
            保留项目
          </button>
          <button class="button-danger" type="button" :disabled="deleting" @click="deleteProject">
            {{ deleting ? "删除中…" : "确认删除" }}
          </button>
        </div>
      </div>
    </AppDialog>
  </section>
  <StatePanel v-else-if="loading" kind="loading" title="正在打开项目" />
  <StatePanel v-else kind="error" title="无法打开项目" :message="error || '项目不存在或已被删除。'">
    <button class="button-secondary" type="button" @click="router.push({ name: 'projects' })">
      返回项目列表
    </button>
  </StatePanel>
</template>

<style scoped>
.continue-strip {
  display: grid;
  grid-template-columns: minmax(260px, 0.9fr) minmax(360px, 1.3fr) minmax(150px, 0.45fr);
  gap: var(--space-md);
  align-items: stretch;
  margin-bottom: var(--space-md);
  padding: var(--space-lg);
  border: 1px solid var(--color-action-soft-strong);
  border-radius: var(--radius-lg);
  background:
    radial-gradient(520px 260px at 0 0, var(--color-action-soft), transparent 74%),
    var(--color-surface-panel);
}

.continue-strip__copy {
  display: flex;
  min-width: 0;
  flex-direction: column;
  align-items: flex-start;
}

.continue-strip__copy h2 {
  margin: var(--space-sm) 0;
  font-family: var(--font-editorial);
  font-size: clamp(1.6rem, 3vw, 2.35rem);
  letter-spacing: -0.04em;
}

.continue-strip__copy p {
  margin: 0 0 var(--space-md);
  color: var(--color-text-secondary);
  font-size: var(--text-sm);
  line-height: var(--leading-md);
}

.continue-strip__copy .button-primary {
  margin-top: auto;
}

.continue-strip__workspaces {
  display: grid;
  grid-template-columns: repeat(3, minmax(0, 1fr));
  gap: var(--space-xs);
}

.continue-strip__workspaces a {
  display: grid;
  align-content: start;
  min-width: 0;
  gap: var(--space-xs);
  padding: var(--space-md);
  border: 1px solid var(--color-border-subtle);
  border-radius: var(--radius-md);
  color: var(--color-text-primary);
  background: var(--color-bg-deep);
  text-decoration: none;
}

.continue-strip__workspaces a:hover {
  border-color: var(--color-action-soft-strong);
  background: var(--color-surface-raised);
}

.continue-strip__workspaces span,
.continue-strip__workspaces small {
  color: var(--color-text-tertiary);
  font-size: var(--text-xs);
}

.continue-strip__workspaces strong {
  font-size: var(--text-md);
}

.continue-strip__signals {
  display: grid;
  align-content: start;
  gap: var(--space-xs);
}

.continue-strip__signals div {
  display: flex;
  align-items: baseline;
  justify-content: space-between;
  gap: var(--space-sm);
  padding: var(--space-sm);
  border-bottom: 1px solid var(--color-divider);
}

.continue-strip__signals span {
  color: var(--color-text-tertiary);
  font-size: var(--text-xs);
}

.continue-strip__signals strong {
  color: var(--color-text-primary);
  font-family: var(--font-code);
}

.overview-summary {
  display: grid;
  grid-template-columns: minmax(0, 1fr) minmax(340px, 0.62fr);
  gap: var(--space-lg);
  align-items: center;
  padding: var(--space-lg);
  border: 1px solid var(--color-border-subtle);
  border-radius: var(--radius-lg);
  background:
    radial-gradient(600px 220px at 0 0, var(--color-action-soft), transparent 70%),
    var(--color-surface-panel);
}

.overview-summary__identity {
  display: flex;
  min-width: 0;
  align-items: center;
  gap: var(--space-lg);
}

.overview-summary__cover {
  display: grid;
  width: 76px;
  aspect-ratio: 9 / 16;
  flex: 0 0 76px;
  overflow: hidden;
  place-items: center;
  border: 1px solid var(--color-border-strong);
  border-radius: var(--radius-md);
  color: var(--color-paper-muted);
  background: var(--color-paper);
  font-family: var(--font-editorial);
  font-size: var(--text-2xl);
  font-weight: var(--weight-heavy);
}

.overview-summary__cover img {
  width: 100%;
  height: 100%;
  object-fit: cover;
}

.overview-summary__status {
  display: flex;
  flex-wrap: wrap;
  align-items: center;
  gap: var(--space-sm);
  margin-top: var(--space-sm);
  color: var(--color-text-secondary);
  font-size: var(--text-sm);
}

.overview-summary__copy {
  max-width: 680px;
  margin: var(--space-sm) 0 0;
  color: var(--color-text-secondary);
  font-size: var(--text-sm);
  line-height: var(--leading-md);
}

.overview-summary__facts {
  display: grid;
  grid-template-columns: repeat(4, minmax(0, 1fr));
  gap: var(--space-sm);
}

.overview-summary__facts div {
  min-width: 0;
  padding: var(--space-sm);
  border: 1px solid var(--color-border-subtle);
  border-radius: var(--radius-md);
  background: var(--color-bg-deep);
}

.overview-summary__facts dt {
  overflow: hidden;
  color: var(--color-text-tertiary);
  font-size: var(--text-xs);
  text-overflow: ellipsis;
  white-space: nowrap;
}

.overview-summary__facts dd {
  overflow: hidden;
  margin: var(--space-xs) 0 0;
  color: var(--color-text-primary);
  font-family: var(--font-code);
  font-size: var(--text-md);
  text-overflow: ellipsis;
  white-space: nowrap;
}

.overview-style-band {
  display: grid;
  grid-template-columns: 180px minmax(0, 1fr) auto;
  align-items: center;
  gap: var(--space-lg);
  margin-top: var(--space-md);
  padding: var(--space-md) var(--space-lg);
  border: 1px solid var(--color-border-subtle);
  border-radius: var(--radius-lg);
  background: var(--color-surface-panel);
}

.overview-style-band__visual {
  display: grid;
  min-height: 108px;
  overflow: hidden;
  place-items: center;
  border: 1px solid var(--color-border-strong);
  border-radius: var(--radius-md);
  background: var(--color-bg-deep);
}

.overview-style-band__visual img {
  width: 100%;
  height: 108px;
  object-fit: cover;
}

.overview-style-band__placeholder {
  color: var(--color-text-tertiary);
  font-family: var(--font-editorial);
  font-size: var(--text-2xl);
}

.overview-style-band__copy {
  display: grid;
  min-width: 0;
  gap: var(--space-xs);
}

.overview-style-band__copy h2 {
  margin: 0;
  font-family: var(--font-editorial);
  font-size: var(--text-xl);
}

.overview-style-band__copy p {
  max-width: 760px;
  margin: 0;
  color: var(--color-text-secondary);
  font-size: var(--text-sm);
  line-height: var(--leading-md);
}

.overview-style-band__meta {
  display: flex;
  flex-wrap: wrap;
  gap: var(--space-sm);
  color: var(--color-action-primary);
  font-size: var(--text-xs);
}

.overview-style-band__rights {
  color: var(--color-status-warning);
  font-size: var(--text-xs);
}

.overview-style-band__actions {
  display: grid;
  justify-items: end;
  gap: var(--space-xs);
}

.overview-style-band__actions > span {
  color: var(--color-text-tertiary);
  font-size: var(--text-xs);
}

.project-style-entry {
  display: flex;
  align-items: center;
  flex-wrap: wrap;
  gap: var(--space-sm);
  padding: var(--space-sm);
  border: 1px dashed var(--color-border-strong);
  border-radius: var(--radius-md);
  background: var(--color-bg-deep);
}

.project-style-entry span {
  color: var(--color-text-secondary);
  font-size: var(--text-xs);
}

.style-dialog {
  display: grid;
  gap: var(--space-md);
}

.inline-alert--success {
  border-color: var(--color-success-border);
  color: var(--color-success-text);
  background: var(--color-success-background);
}

.overview-focus-grid {
  display: grid;
  grid-template-columns: minmax(0, 1.45fr) minmax(300px, 0.55fr);
  gap: var(--space-md);
  margin-top: var(--space-md);
}

.overview-current-episode,
.overview-next-action {
  min-width: 0;
  border: 1px solid var(--color-border-subtle);
  border-radius: var(--radius-lg);
  background: var(--color-surface-panel);
}

.overview-current-episode {
  padding: var(--space-lg);
}

.overview-current-episode__head {
  display: flex;
  min-width: 0;
  align-items: flex-start;
  justify-content: space-between;
  gap: var(--space-md);
}

.overview-current-episode__head h2 {
  overflow: hidden;
  margin: var(--space-sm) 0 0;
  font-family: var(--font-editorial);
  font-size: clamp(1.6rem, 3vw, 2.35rem);
  font-weight: var(--weight-semibold);
  letter-spacing: -0.035em;
  text-overflow: ellipsis;
}

.overview-current-episode__copy {
  display: -webkit-box;
  max-width: 760px;
  overflow: hidden;
  margin: var(--space-md) 0;
  color: var(--color-text-secondary);
  font-size: var(--text-md);
  line-height: var(--leading-lg);
  -webkit-box-orient: vertical;
  -webkit-line-clamp: 3;
}

.overview-inline-note {
  margin: var(--space-sm) 0 0;
  color: var(--color-status-warning);
  font-size: var(--text-xs);
}

.overview-current-episode__facts {
  display: grid;
  grid-template-columns: repeat(4, minmax(0, 1fr));
  gap: var(--space-sm);
  margin: var(--space-md) 0;
}

.overview-current-episode__facts div {
  min-width: 0;
  padding: var(--space-sm);
  border-radius: var(--radius-sm);
  background: var(--color-bg-deep);
}

.overview-current-episode__facts dt {
  color: var(--color-text-tertiary);
  font-size: var(--text-xs);
}

.overview-current-episode__facts dd {
  overflow: hidden;
  margin: var(--space-xs) 0 0;
  color: var(--color-text-secondary);
  font-size: var(--text-sm);
  text-overflow: ellipsis;
  white-space: nowrap;
}

.overview-current-episode__actions {
  display: flex;
  flex-wrap: wrap;
  gap: var(--space-sm);
}

.overview-empty-state {
  display: flex;
  flex-wrap: wrap;
  align-items: center;
  gap: var(--space-md);
  min-height: 160px;
  margin-top: var(--space-md);
  padding: var(--space-lg);
  border: 1px dashed var(--color-border-strong);
  border-radius: var(--radius-md);
  background: var(--color-bg-deep);
}

.overview-empty-state__mark {
  display: grid;
  width: 42px;
  height: 42px;
  flex: 0 0 42px;
  place-items: center;
  border-radius: 50%;
  color: var(--color-text-inverse);
  background: var(--color-action-primary);
  font-family: var(--font-editorial);
  font-weight: var(--weight-heavy);
}

.overview-empty-state > div {
  flex: 1;
  min-width: 220px;
}

.overview-empty-state h3 {
  margin: 0;
}

.overview-empty-state p {
  margin: var(--space-xs) 0 0;
  color: var(--color-text-secondary);
  font-size: var(--text-sm);
  line-height: var(--leading-md);
}

.overview-next-action {
  display: flex;
  flex-direction: column;
  align-items: flex-start;
  padding: var(--space-lg);
  background:
    radial-gradient(320px 220px at 90% 0, var(--color-action-soft), transparent 76%),
    linear-gradient(160deg, #17130e, var(--color-surface-panel) 64%);
}

.overview-next-action__mark {
  display: grid;
  width: 36px;
  height: 36px;
  margin-bottom: var(--space-md);
  place-items: center;
  border: 1px solid var(--color-action-soft-strong);
  border-radius: 50%;
  color: var(--color-action-primary);
  background: var(--color-action-soft);
  font-family: var(--font-code);
  font-size: var(--text-lg);
}

.overview-next-action h2 {
  margin: 0;
  font-size: var(--text-xl);
  letter-spacing: -0.025em;
}

.overview-next-action > p {
  margin: var(--space-sm) 0 var(--space-lg);
  color: var(--color-text-secondary);
  font-size: var(--text-sm);
  line-height: var(--leading-md);
}

.overview-next-action .button-primary {
  margin-top: auto;
}

.overview-next-action small {
  margin-top: var(--space-md);
  color: var(--color-text-tertiary);
  font-size: var(--text-xs);
  line-height: var(--leading-xs);
}

.overview-object-grid {
  display: grid;
  grid-template-columns: repeat(4, minmax(0, 1fr));
  gap: var(--space-sm);
  margin-top: var(--space-md);
}

.overview-object-card {
  display: grid;
  grid-template-columns: auto minmax(0, 1fr);
  gap: var(--space-sm);
  align-items: center;
  min-width: 0;
  padding: var(--space-md);
  border: 1px solid var(--color-border-subtle);
  border-radius: var(--radius-md);
  color: var(--color-text-primary);
  background: var(--color-surface-panel);
  text-decoration: none;
}

.overview-object-card:hover {
  border-color: var(--color-border-strong);
  background: var(--color-surface-raised);
}

.overview-object-card__count {
  color: var(--color-action-primary);
  font-family: var(--font-code);
  font-size: var(--text-lg);
  font-weight: var(--weight-heavy);
}

.overview-object-card h2 {
  margin: 2px 0;
  font-size: var(--text-md);
}

.overview-object-card p {
  overflow: hidden;
  margin: 0;
  color: var(--color-text-secondary);
  font-size: var(--text-xs);
  line-height: var(--leading-xs);
  text-overflow: ellipsis;
  white-space: nowrap;
}

.overview-object-card .eyebrow {
  font-size: 0.62rem;
}

.overview-content-grid {
  display: grid;
  grid-template-columns: repeat(2, minmax(0, 1fr));
  gap: var(--space-md);
}

.overview-panel {
  min-width: 0;
}

.project-episode-list,
.project-script-list {
  display: grid;
  gap: var(--space-xs);
}

.project-episode-list a,
.project-script-list a {
  display: flex;
  min-width: 0;
  align-items: center;
  justify-content: space-between;
  gap: var(--space-md);
  padding: var(--space-sm) var(--space-md);
  border: 1px solid var(--color-border-subtle);
  border-radius: var(--radius-sm);
  color: var(--color-text-primary);
  background: var(--color-bg-deep);
  text-decoration: none;
}

.project-episode-list a:hover,
.project-episode-list a.active,
.project-script-list a:hover {
  border-color: var(--color-action-soft-strong);
  background: var(--color-surface-raised);
}

.project-episode-list__number {
  flex: 0 0 auto;
  color: var(--color-action-primary);
  font-family: var(--font-code);
  font-size: var(--text-xs);
}

.project-episode-list a > div,
.project-script-list a > div {
  flex: 1;
  min-width: 0;
}

.project-episode-list strong,
.project-episode-list small,
.project-script-list strong,
.project-script-list small {
  display: block;
  overflow: hidden;
  text-overflow: ellipsis;
  white-space: nowrap;
}

.project-episode-list small,
.project-script-list small {
  margin-top: 2px;
  color: var(--color-text-tertiary);
  font-size: var(--text-xs);
}

.overview-meta {
  display: flex;
  flex-wrap: wrap;
  gap: var(--space-sm) var(--space-md);
  margin-top: var(--space-md);
  padding-top: var(--space-md);
  border-top: 1px solid var(--color-border-subtle);
  color: var(--color-text-tertiary);
  font-size: var(--text-xs);
}

.overview-entry-grid {
  display: grid;
  grid-template-columns: repeat(2, minmax(0, 1fr));
  gap: var(--space-md);
  margin-top: var(--space-md);
}

.overview-entry-card {
  display: grid;
  grid-template-columns: auto minmax(0, 1fr) auto;
  gap: var(--space-md);
  align-items: center;
  padding: var(--space-lg);
  border: 1px solid var(--color-border-subtle);
  border-radius: var(--radius-lg);
  color: var(--color-text-primary);
  background: linear-gradient(150deg, var(--color-surface-panel), var(--color-bg-deep));
  text-decoration: none;
}

.overview-entry-card:hover {
  border-color: var(--color-action-soft-strong);
  background: var(--color-surface-raised);
}

.overview-entry-card__mark {
  display: grid;
  width: 42px;
  height: 42px;
  place-items: center;
  border: 1px solid var(--color-action-soft-strong);
  border-radius: var(--radius-md);
  color: var(--color-action-primary);
  background: var(--color-action-soft);
  font-family: var(--font-editorial);
  font-weight: var(--weight-heavy);
}

.overview-entry-card__mark--advanced {
  border-color: var(--color-info-border);
  color: var(--color-info-text);
  background: var(--color-info-background);
}

.overview-entry-card h2 {
  margin: 2px 0 var(--space-xs);
  font-size: var(--text-lg);
}

.overview-entry-card p {
  margin: 0;
  color: var(--color-text-secondary);
  font-size: var(--text-sm);
  line-height: var(--leading-md);
}

.overview-entry-card__arrow {
  color: var(--color-text-tertiary);
  font-size: var(--text-xl);
}

.overview-task-boundary {
  display: flex;
  align-items: center;
  justify-content: space-between;
  gap: var(--space-md);
  margin-top: var(--space-md);
  padding: var(--space-lg);
  border: 1px dashed var(--color-border-strong);
  border-radius: var(--radius-lg);
  color: var(--color-text-secondary);
  background: var(--color-bg-deep);
}

.overview-task-boundary h2 {
  margin: 2px 0 var(--space-xs);
  color: var(--color-text-primary);
  font-size: var(--text-lg);
}

.overview-task-boundary p {
  margin: 0;
  font-size: var(--text-sm);
  line-height: var(--leading-md);
}

@media (max-width: 1120px) {
  .continue-strip {
    grid-template-columns: minmax(0, 1fr) minmax(300px, 1fr);
  }

  .continue-strip__signals {
    grid-column: 1 / -1;
    grid-template-columns: repeat(3, minmax(0, 1fr));
  }

  .overview-summary {
    grid-template-columns: minmax(0, 1fr);
  }

  .overview-style-band {
    grid-template-columns: 160px minmax(0, 1fr);
  }

  .overview-style-band__actions {
    grid-column: 1 / -1;
    align-items: center;
    grid-template-columns: auto minmax(0, 1fr);
    justify-items: start;
  }

  .overview-focus-grid {
    grid-template-columns: minmax(0, 1fr);
  }

  .overview-object-grid {
    grid-template-columns: repeat(2, minmax(0, 1fr));
  }
}

@media (max-width: 760px) {
  .continue-strip {
    grid-template-columns: minmax(0, 1fr);
    padding: var(--space-md);
  }

  .continue-strip__workspaces,
  .continue-strip__signals {
    grid-template-columns: minmax(0, 1fr);
  }

  .overview-summary,
  .overview-style-band,
  .overview-current-episode,
  .overview-next-action,
  .overview-entry-card,
  .overview-task-boundary {
    padding: var(--space-md);
  }

  .overview-summary__identity {
    align-items: flex-start;
  }

  .overview-style-band {
    grid-template-columns: minmax(0, 1fr);
  }

  .overview-style-band__visual {
    min-height: 160px;
  }

  .overview-style-band__visual img {
    height: 160px;
  }

  .overview-summary__cover {
    width: 58px;
    flex-basis: 58px;
  }

  .overview-summary__facts,
  .overview-current-episode__facts,
  .overview-object-grid,
  .overview-content-grid,
  .overview-entry-grid {
    grid-template-columns: repeat(2, minmax(0, 1fr));
  }

  .overview-current-episode__head,
  .overview-task-boundary {
    align-items: flex-start;
    flex-direction: column;
  }

  .overview-empty-state {
    align-items: flex-start;
  }

  .overview-entry-card {
    grid-template-columns: auto minmax(0, 1fr);
  }

  .overview-entry-card__arrow {
    display: none;
  }

  .project-episode-list a,
  .project-script-list a {
    align-items: flex-start;
  }
}

@media (max-width: 480px) {
  .continue-strip__workspaces {
    grid-template-columns: minmax(0, 1fr);
  }

  .overview-summary__facts,
  .overview-current-episode__facts,
  .overview-object-grid,
  .overview-content-grid,
  .overview-entry-grid {
    grid-template-columns: minmax(0, 1fr);
  }

  .project-episode-list a,
  .project-script-list a {
    flex-wrap: wrap;
  }
}
</style>
