<script setup lang="ts">
import { computed, onMounted, reactive, ref, watch } from "vue";
import { useRoute, useRouter } from "vue-router";

import {
  UiAlert,
  UiButton,
  UiDialog,
  UiEmptyState,
  UiErrorState,
  UiLoadingState,
  UiStatusBadge,
} from "../design-system";
import StyleLibrary from "../features/style-catalog/components/StyleLibrary.vue";
import type { StyleCatalogItem } from "../features/style-catalog/types";
import { studioApi } from "../features/studio/api";
import { errorMessage, formatDate } from "../features/studio/format";
import type {
  ProductionType,
  Project,
  ProjectCreateInput,
  WorkspaceMode,
} from "../features/studio/types";
import {
  PRODUCTION_TYPE_HINTS,
  PRODUCTION_TYPE_LABELS,
  PROJECT_STATUS_LABELS,
  PROJECT_TYPE_LABELS,
} from "../features/studio/types";

type StartMethod = "idea" | "script" | "novel" | "materials" | "canvas";
type LibraryView = "active" | "recycle";

const startMethods: {
  key: StartMethod;
  title: string;
  description: string;
  destination: string;
  workspaceMode: WorkspaceMode;
}[] = [
  {
    key: "idea",
    title: "我只有一句灵感",
    description: "进入 AI 导演，从故事方向开始逐步整理。",
    destination: "AI 导演",
    workspaceMode: "AI_DIRECTOR",
  },
  {
    key: "script",
    title: "导入已有剧本",
    description: "进入制作台，直接拆解分集、场景和镜头。",
    destination: "制作台",
    workspaceMode: "STANDARD_WORKBENCH",
  },
  {
    key: "novel",
    title: "导入小说或长文",
    description: "先生成剧本改编草稿，确认后再进入分镜制作。",
    destination: "制作台",
    workspaceMode: "STANDARD_WORKBENCH",
  },
  {
    key: "materials",
    title: "我有角色、场景或分镜素材",
    description: "进入制作台，先检查已有资料，再补齐当前阶段。",
    destination: "制作台",
    workspaceMode: "STANDARD_WORKBENCH",
  },
  {
    key: "canvas",
    title: "我想自己搭建",
    description: "进入无限画布，自由组织创作关系和制作依赖。",
    destination: "无限画布",
    workspaceMode: "CANVAS",
  },
];

const productionTypes: ProductionType[] = ["LIVE_ACTION", "ANIME_2D", "ANIME_3D", "MOTION_COMIC"];
const route = useRoute();
const router = useRouter();
const projects = ref<Project[]>([]);
const deletedProjects = ref<Project[]>([]);
const deletedProjectTotal = ref(0);
const selectedDeletedIds = ref<string[]>([]);
const loading = ref(true);
const recycleLoading = ref(false);
const saving = ref(false);
const restoringProjectId = ref("");
const starterPrompt = ref("");
const starterProductionType = ref<ProductionType>("LIVE_ACTION");
const loadError = ref("");
const recycleError = ref("");
const recycleNotice = ref("");
const purgeOpen = ref(false);
const purging = ref(false);
const createError = ref("");
const createOpen = ref(false);
const startMethod = ref<StartMethod>("idea");
const libraryView = ref<LibraryView>("active");

const form = reactive<ProjectCreateInput>({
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
  style_id: null,
  genre_key: null,
});
const selectedStyleName = ref("");
const heroModes = productionTypes;
const starterMethods = startMethods.slice(0, 4);
const promptSuggestions = [
  {
    label: "雨夜档案室",
    prompt: "雨夜，女调查员在废弃法院档案室发现卷宗被调包，冷蓝霓虹与手电筒光束交错。",
  },
  {
    label: "霓虹天台对峙",
    prompt: "暴雨夜，两位旧日搭档在天台对峙，关于三年前删掉的监控原档，彼此都不肯先说实话。",
  },
  {
    label: "古风竹林追踪",
    prompt: "雾夜竹林，提灯的人循着一串湿脚印追赶失踪的信使，暖黄灯光和青蓝月光形成冷暖对比。",
  },
];
const allDeletedSelected = computed(
  () =>
    deletedProjects.value.length > 0 &&
    deletedProjects.value.every((project) => selectedDeletedIds.value.includes(project.id)),
);

const selectedStart = () => startMethods.find((item) => item.key === startMethod.value)!;

async function loadProjects() {
  loading.value = true;
  loadError.value = "";
  try {
    projects.value = (await studioApi.listProjects()).items;
  } catch (cause) {
    loadError.value = errorMessage(cause);
  } finally {
    loading.value = false;
  }
}

async function loadDeletedProjects() {
  recycleLoading.value = true;
  recycleError.value = "";
  try {
    const response = await studioApi.listDeletedProjects();
    deletedProjects.value = response.items;
    deletedProjectTotal.value = response.total;
    selectedDeletedIds.value = selectedDeletedIds.value.filter((id) =>
      response.items.some((project) => project.id === id),
    );
  } catch (cause) {
    recycleError.value = errorMessage(cause);
  } finally {
    recycleLoading.value = false;
  }
}

function showLibraryView(view: LibraryView) {
  libraryView.value = view;
  recycleNotice.value = "";
  if (view === "recycle") void loadDeletedProjects();
}

async function restoreProject(project: Project) {
  restoringProjectId.value = project.id;
  recycleError.value = "";
  recycleNotice.value = "";
  try {
    await studioApi.restoreProject(project.id);
    await Promise.all([loadProjects(), loadDeletedProjects()]);
    recycleNotice.value = `已恢复《${project.name}》`;
  } catch (cause) {
    recycleError.value = errorMessage(cause);
  } finally {
    restoringProjectId.value = "";
  }
}

function toggleDeletedProject(projectId: string) {
  selectedDeletedIds.value = selectedDeletedIds.value.includes(projectId)
    ? selectedDeletedIds.value.filter((id) => id !== projectId)
    : [...selectedDeletedIds.value, projectId];
}

function toggleAllDeletedProjects() {
  selectedDeletedIds.value = allDeletedSelected.value
    ? []
    : deletedProjects.value.map((project) => project.id);
}

async function restoreSelectedProjects() {
  if (!selectedDeletedIds.value.length) return;
  const ids = [...selectedDeletedIds.value];
  recycleError.value = "";
  recycleNotice.value = "";
  restoringProjectId.value = "batch";
  try {
    for (const projectId of ids) {
      await studioApi.restoreProject(projectId);
    }
    await Promise.all([loadProjects(), loadDeletedProjects()]);
    selectedDeletedIds.value = [];
    recycleNotice.value = `已恢复 ${ids.length} 个项目`;
  } catch (cause) {
    recycleError.value = errorMessage(cause);
    await loadDeletedProjects();
  } finally {
    restoringProjectId.value = "";
  }
}

async function purgeSelectedProjects() {
  if (!selectedDeletedIds.value.length) return;
  purging.value = true;
  recycleError.value = "";
  recycleNotice.value = "";
  try {
    const result = await studioApi.purgeDeletedProjects(selectedDeletedIds.value);
    await loadDeletedProjects();
    selectedDeletedIds.value = [];
    purgeOpen.value = false;
    recycleNotice.value = `已从回收箱移除 ${result.purged_count} 个项目`;
  } catch (cause) {
    recycleError.value = errorMessage(cause);
  } finally {
    purging.value = false;
  }
}

function openCreate(method: StartMethod = startMethod.value) {
  Object.assign(form, {
    name: "",
    description: starterPrompt.value.trim(),
    genre: "",
    style: "",
    target_audience: "",
    planned_episode_count: 12,
    episode_duration_seconds: 90,
    status: "planning",
    project_type: "drama",
    production_type: starterProductionType.value,
    style_id: null,
    genre_key: null,
  });
  selectedStyleName.value = "";
  startMethod.value = method;
  createError.value = "";
  createOpen.value = true;
}

async function createProject() {
  if (!form.name.trim()) {
    createError.value = "请输入作品名称";
    return;
  }
  if (!form.style_id || !form.genre_key) {
    createError.value = "请先选择故事题材和视觉风格，再创建作品";
    return;
  }
  saving.value = true;
  createError.value = "";
  try {
    const project = await studioApi.createProject(form);
    try {
      await studioApi.updateProjectWorkspaceState(project.id, {
        workspace_mode: selectedStart().workspaceMode,
      });
    } catch {
      // Project creation is already committed. Route-level persistence retries the mode.
    }
    createOpen.value = false;
    const destination =
      selectedStart().workspaceMode === "AI_DIRECTOR"
        ? "project-director"
        : selectedStart().workspaceMode === "CANVAS"
          ? "project-workflows"
          : "project-workbench";
    const startKey = selectedStart().key;
    const intakeStage =
      startKey === "novel"
        ? "story"
        : startKey === "script"
          ? "script"
          : startKey === "materials"
            ? "assets"
            : null;
    await router.push({
      name: destination,
      params: { projectId: project.id },
      query:
        selectedStart().workspaceMode === "STANDARD_WORKBENCH"
          ? {
              intake: startKey,
              ...(intakeStage ? { stage: intakeStage } : {}),
            }
          : undefined,
    });
  } catch (cause) {
    createError.value = errorMessage(cause);
  } finally {
    saving.value = false;
  }
}

function selectProductionType(type: ProductionType) {
  if (form.production_type === type) return;
  form.production_type = type;
  starterProductionType.value = type;
  form.style_id = null;
  form.genre_key = null;
  selectedStyleName.value = "";
}

function selectStarterType(type: ProductionType) {
  starterProductionType.value = type;
}

function applyPromptSuggestion(prompt: string) {
  starterPrompt.value = prompt;
}

function selectStyle(style: StyleCatalogItem, genreKey: string) {
  form.style_id = style.style_id;
  form.genre_key = genreKey;
  selectedStyleName.value = style.name;
  createError.value = "";
}

function projectStatusTone(status: Project["status"]) {
  if (status === "completed") return "success";
  if (status === "in_production") return "info";
  if (status === "planning") return "warning";
  return "neutral";
}

function consumeCreateRequest() {
  if (route.query.create === "1") {
    openCreate("idea");
    void router.replace({ name: "projects" });
  }
}

watch(
  () => route.query.create,
  () => consumeCreateRequest(),
);

onMounted(async () => {
  await Promise.all([loadProjects(), loadDeletedProjects()]);
  consumeCreateRequest();
});
</script>

<template>
  <section>
    <section class="creation-home">
      <div class="creation-home__meta">
        <span>首页</span>
        <span class="creation-home__status">从一个起点开始</span>
      </div>

      <div class="creation-home__hero">
        <p class="eyebrow">AI SHORT DRAMA STUDIO</p>
        <h1>创作下一部电影感短剧</h1>
        <p>先写下你的想法，也可以从已有剧本、小说或角色素材继续。</p>

        <div class="creation-home__types" aria-label="作品类型">
          <button
            v-for="type in heroModes"
            :key="type"
            type="button"
            :class="{ active: starterProductionType === type }"
            :aria-pressed="starterProductionType === type"
            @click="selectStarterType(type)"
          >
            {{ PRODUCTION_TYPE_LABELS[type] }}
          </button>
        </div>

        <div class="creation-home__sources" aria-label="创作起点">
          <button
            v-for="method in starterMethods"
            :key="method.key"
            type="button"
            :class="{ active: startMethod === method.key }"
            @click="startMethod = method.key"
          >
            {{ method.title }}
          </button>
        </div>

        <div class="creation-home__composer">
          <label for="starter-prompt" class="visually-hidden">创作想法</label>
          <textarea
            id="starter-prompt"
            v-model="starterPrompt"
            rows="4"
            maxlength="1200"
            placeholder="写一句灵感，或粘贴剧本、小说片段，开始电影感创作……"
          />
          <div class="creation-home__composer-footer">
            <div>
              <span>{{ PRODUCTION_TYPE_LABELS[starterProductionType] }}</span>
              <span>{{ selectedStart().destination }}</span>
            </div>
            <UiButton size="md" @click="openCreate()">开始创作 →</UiButton>
          </div>
        </div>

        <div class="creation-home__suggestions" aria-label="灵感示例">
          <button
            v-for="suggestion in promptSuggestions"
            :key="suggestion.label"
            type="button"
            @click="applyPromptSuggestion(suggestion.prompt)"
          >
            {{ suggestion.label }}
          </button>
        </div>
      </div>

      <div class="creation-home__paths">
        <button
          v-for="method in startMethods"
          :key="method.key"
          type="button"
          @click="openCreate(method.key)"
        >
          <span>{{ method.destination }}</span>
          <strong>{{ method.title }}</strong>
          <small>{{ method.description }}</small>
        </button>
      </div>
    </section>

    <section class="project-library">
      <div class="project-library__heading">
        <div>
          <p class="eyebrow">YOUR PRODUCTIONS</p>
          <h2>{{ libraryView === "active" ? "最近作品" : "项目回收箱" }}</h2>
        </div>
        <div class="project-library__tabs" aria-label="项目列表视图">
          <button
            type="button"
            :class="{ active: libraryView === 'active' }"
            @click="showLibraryView('active')"
          >
            作品 {{ projects.length }}
          </button>
          <button
            type="button"
            :class="{ active: libraryView === 'recycle' }"
            @click="showLibraryView('recycle')"
          >
            回收箱 {{ deletedProjectTotal }}
          </button>
        </div>
      </div>

      <div v-if="libraryView === 'active'">
        <UiLoadingState
          v-if="loading"
          title="正在读取作品"
          description="从业务数据库加载项目资料。"
        />
        <UiErrorState v-else-if="loadError" title="作品列表加载失败" :description="loadError">
          <UiButton variant="secondary" @click="loadProjects">重新加载</UiButton>
        </UiErrorState>
        <UiEmptyState
          v-else-if="!projects.length"
          title="还没有作品"
          description="选择一个与你当前材料最接近的起点。系统会先建立真实项目，再进入对应工作空间。"
        >
          <UiButton @click="openCreate('idea')">开始第一个作品</UiButton>
        </UiEmptyState>
        <div v-else class="project-grid">
          <article
            v-for="(project, index) in projects"
            :key="project.id"
            class="project-card"
            :style="{ '--delay': `${index * 40}ms` }"
          >
            <div class="project-card__topline">
              <UiStatusBadge
                :tone="projectStatusTone(project.status)"
                :label="PROJECT_STATUS_LABELS[project.status]"
              />
              <span>
                {{
                  project.production_type === "UNSPECIFIED"
                    ? PROJECT_TYPE_LABELS[project.project_type]
                    : PRODUCTION_TYPE_LABELS[project.production_type]
                }}
              </span>
            </div>
            <h2>{{ project.name }}</h2>
            <p>{{ project.description || "尚未填写作品简介。" }}</p>
            <dl class="project-card__facts">
              <div>
                <dt>题材</dt>
                <dd>{{ project.genre || "未设置" }}</dd>
              </div>
              <div>
                <dt>计划集数</dt>
                <dd>{{ project.planned_episode_count }} 集</dd>
              </div>
              <div>
                <dt>最近更新</dt>
                <dd>{{ formatDate(project.updated_at) }}</dd>
              </div>
            </dl>
            <button
              class="project-card__open"
              type="button"
              @click="router.push({ name: 'project-detail', params: { projectId: project.id } })"
            >
              继续创作 <span aria-hidden="true">→</span>
            </button>
          </article>
        </div>
      </div>

      <div v-else class="recycle-bin">
        <UiAlert
          v-if="recycleNotice"
          tone="success"
          title="回收箱操作完成"
          :message="recycleNotice"
          closable
          @close="recycleNotice = ''"
        />
        <UiAlert
          v-if="recycleError"
          tone="error"
          title="回收箱操作失败"
          :message="recycleError"
          closable
          @close="recycleError = ''"
        />
        <UiLoadingState v-if="recycleLoading" title="正在读取回收箱" />
        <UiEmptyState
          v-else-if="!deletedProjects.length"
          title="回收箱是空的"
          description="删除项目后会先移入这里，可以在这里恢复。"
        />
        <div v-else class="recycle-list">
          <p v-if="deletedProjectTotal > deletedProjects.length" class="recycle-limit-note">
            当前显示最近 {{ deletedProjects.length }} 项，共 {{ deletedProjectTotal }} 项。
          </p>
          <div class="recycle-toolbar">
            <label>
              <input
                type="checkbox"
                :checked="allDeletedSelected"
                @change="toggleAllDeletedProjects"
              />
              全选当前列表
            </label>
            <span>已选 {{ selectedDeletedIds.length }} 项</span>
            <div>
              <UiButton
                variant="secondary"
                size="sm"
                :disabled="!selectedDeletedIds.length"
                :loading="restoringProjectId === 'batch'"
                @click="restoreSelectedProjects"
              >
                恢复选中
              </UiButton>
              <UiButton
                variant="danger"
                size="sm"
                :disabled="!selectedDeletedIds.length"
                @click="purgeOpen = true"
              >
                彻底删除
              </UiButton>
            </div>
          </div>
          <article v-for="project in deletedProjects" :key="project.id">
            <div>
              <label class="recycle-select">
                <input
                  type="checkbox"
                  :checked="selectedDeletedIds.includes(project.id)"
                  @change="toggleDeletedProject(project.id)"
                />
                选择
              </label>
              <UiStatusBadge tone="neutral" label="已删除" />
              <span>{{
                PRODUCTION_TYPE_LABELS[
                  project.production_type === "UNSPECIFIED"
                    ? "LIVE_ACTION"
                    : project.production_type
                ]
              }}</span>
            </div>
            <h3>{{ project.name }}</h3>
            <p>{{ project.description || "尚未填写作品简介。" }}</p>
            <div class="recycle-list__actions">
              <small
                >删除于
                {{ project.deleted_at ? formatDate(project.deleted_at) : "未知时间" }}</small
              >
              <UiButton
                size="sm"
                :loading="restoringProjectId === project.id"
                @click="restoreProject(project)"
              >
                恢复项目
              </UiButton>
            </div>
          </article>
        </div>
      </div>
    </section>

    <UiDialog :open="purgeOpen" title="彻底删除选中的项目？" size="sm" @close="purgeOpen = false">
      <p class="purge-warning">
        将把 {{ selectedDeletedIds.length }} 个项目从回收箱移除，之后不能在界面中恢复。
        为保证审计可追溯，底层业务记录会按数据保留策略继续保留。
      </p>
      <div class="form-actions">
        <UiButton variant="secondary" type="button" @click="purgeOpen = false">取消</UiButton>
        <UiButton variant="danger" type="button" :loading="purging" @click="purgeSelectedProjects">
          确认彻底删除
        </UiButton>
      </div>
    </UiDialog>

    <UiDialog
      :open="createOpen"
      title="开始创作"
      description="先选择这次从哪里开始，再选择作品类型。起点不是永久身份，进入项目后可以随时切换工作空间。"
      size="lg"
      @close="createOpen = false"
    >
      <UiAlert
        v-if="createError"
        class="dialog-alert"
        tone="error"
        title="无法开始创作"
        :message="createError"
        closable
        @close="createError = ''"
      />

      <section class="start-section" aria-labelledby="start-method-heading">
        <div class="start-section__heading">
          <div>
            <p class="eyebrow">01 / 选择当前起点</p>
            <h3 id="start-method-heading">你准备怎么开始？</h3>
          </div>
          <span>将进入：{{ selectedStart().destination }}</span>
        </div>
        <div class="start-card-grid">
          <button
            v-for="method in startMethods"
            :key="method.key"
            type="button"
            class="start-card"
            :class="{ active: startMethod === method.key }"
            :aria-pressed="startMethod === method.key"
            @click="startMethod = method.key"
          >
            <span>{{ method.destination }}</span>
            <strong>{{ method.title }}</strong>
            <small>{{ method.description }}</small>
          </button>
          <button type="button" class="start-card start-card--disabled" disabled>
            <span>后续开放</span>
            <strong>我有现成视频要重制</strong>
            <small>视频解析、转绘与重构不在本次范围内，不提供占位流程。</small>
          </button>
        </div>
      </section>

      <form class="studio-form creation-form" @submit.prevent="createProject">
        <section class="start-section field--full" aria-labelledby="production-type-heading">
          <div class="start-section__heading">
            <div>
              <p class="eyebrow">02 / 选择作品类型</p>
              <h3 id="production-type-heading">准备制作哪一种作品？</h3>
            </div>
          </div>
          <div class="production-type-grid">
            <button
              v-for="type in productionTypes"
              :key="type"
              type="button"
              class="production-type-card"
              :class="{ active: form.production_type === type }"
              :aria-pressed="form.production_type === type"
              @click="selectProductionType(type)"
            >
              <strong>{{ PRODUCTION_TYPE_LABELS[type] }}</strong>
              <small>{{ PRODUCTION_TYPE_HINTS[type] }}</small>
              <span v-if="type === 'ANIME_3D'">结构可见，真实渲染未开放</span>
            </button>
          </div>
        </section>

        <section class="style-choice-section field--full" aria-labelledby="style-heading">
          <div class="style-choice-section__heading">
            <div>
              <p class="eyebrow">03 / 题材与视觉风格</p>
              <h3 id="style-heading">选题材，再选画面方向</h3>
            </div>
            <span v-if="selectedStyleName">已选：{{ selectedStyleName }}</span>
          </div>
          <StyleLibrary
            :production-type="form.production_type"
            :selected-style-id="form.style_id"
            :selected-genre-key="form.genre_key"
            @select="selectStyle"
          />
        </section>

        <label class="field field--full">
          <span>作品名称 *</span>
          <input
            v-model="form.name"
            required
            maxlength="160"
            autofocus
            placeholder="例如：逆光而来"
          />
        </label>
        <label class="field field--full">
          <span>作品简介</span>
          <textarea
            v-model="form.description"
            rows="3"
            placeholder="用几句话说明故事核心、冲突和卖点。"
          />
        </label>
        <label class="field">
          <span>目标受众</span>
          <input v-model="form.target_audience" maxlength="120" placeholder="年轻女性、泛大众…" />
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
          <UiButton variant="secondary" type="button" @click="createOpen = false">取消</UiButton>
          <UiButton type="submit" :loading="saving">
            {{ saving ? "正在建立作品…" : `创建并进入${selectedStart().destination}` }}
          </UiButton>
        </div>
      </form>
    </UiDialog>
  </section>
</template>

<style scoped>
.creation-home {
  display: grid;
  gap: var(--space-xl);
  padding-bottom: var(--space-lg);
}

.creation-home__meta {
  display: flex;
  align-items: center;
  gap: var(--space-md);
  min-height: 34px;
  color: var(--color-text-tertiary);
  font-size: var(--text-xs);
}

.creation-home__meta > span:first-child {
  color: var(--color-text-secondary);
}

.creation-home__status {
  display: inline-flex;
  align-items: center;
  gap: var(--space-sm);
}

.creation-home__status::before {
  width: 6px;
  height: 6px;
  border-radius: 50%;
  background: var(--color-status-success);
  content: "";
}

.creation-home__hero {
  display: grid;
  max-width: 860px;
  margin: 0 auto;
  justify-items: center;
  gap: var(--space-md);
  text-align: center;
}

.creation-home__hero h1 {
  max-width: 780px;
  margin: 0;
  font-family: var(--font-editorial);
  font-size: clamp(2.35rem, 5vw, 4.6rem);
  letter-spacing: -0.055em;
}

.creation-home__hero > p:not(.eyebrow) {
  max-width: 620px;
  margin: 0;
  color: var(--color-text-secondary);
  font-size: var(--text-md);
  line-height: var(--leading-lg);
}

.creation-home__types,
.creation-home__sources {
  display: flex;
  max-width: 100%;
  flex-wrap: wrap;
  justify-content: center;
  gap: var(--space-xs);
}

.creation-home__types {
  padding: var(--space-xs);
  border: 1px solid var(--color-border-subtle);
  border-radius: var(--radius-full);
  background: var(--color-surface-panel);
}

.creation-home__types button,
.creation-home__sources button {
  min-height: var(--control-sm);
  padding: 0 var(--space-md);
  border: 1px solid transparent;
  border-radius: var(--radius-full);
  color: var(--color-text-secondary);
  background: transparent;
  font: inherit;
  font-size: var(--text-sm);
  cursor: pointer;
}

.creation-home__types button:hover,
.creation-home__sources button:hover {
  color: var(--color-text-primary);
  background: var(--color-action-soft);
}

.creation-home__types button.active {
  border-color: var(--color-border-strong);
  color: var(--color-text-primary);
  background: var(--color-surface-raised);
}

.creation-home__sources {
  gap: var(--space-lg);
  margin-top: var(--space-sm);
}

.creation-home__sources button {
  min-height: 30px;
  padding: 0 0 var(--space-xs);
  border: 0;
  border-bottom: 2px solid transparent;
  border-radius: 0;
}

.creation-home__sources button.active {
  border-bottom-color: var(--color-text-primary);
  color: var(--color-text-primary);
}

.creation-home__composer {
  display: grid;
  width: 100%;
  gap: var(--space-md);
  margin-top: var(--space-sm);
  padding: var(--space-lg);
  border: 1px solid var(--color-selection-border);
  border-radius: var(--radius-xl);
  background: var(--color-surface-panel);
  box-shadow: 0 0 0 1px var(--color-selection-soft);
  text-align: left;
}

.creation-home__composer textarea {
  width: 100%;
  min-height: 150px;
  padding: 0;
  border: 0;
  color: var(--color-text-primary);
  background: transparent;
  font: inherit;
  font-size: var(--text-lg);
  line-height: var(--leading-lg);
  outline: none;
  resize: vertical;
}

.creation-home__composer textarea::placeholder {
  color: var(--color-text-tertiary);
}

.creation-home__composer-footer {
  display: flex;
  align-items: center;
  justify-content: space-between;
  gap: var(--space-md);
  padding-top: var(--space-md);
  border-top: 1px solid var(--color-border-subtle);
}

.creation-home__composer-footer > div {
  display: flex;
  flex-wrap: wrap;
  gap: var(--space-sm);
}

.creation-home__composer-footer span {
  padding: 5px 9px;
  border: 1px solid var(--color-border-subtle);
  border-radius: var(--radius-full);
  color: var(--color-text-secondary);
  background: var(--color-bg-deep);
  font-size: var(--text-xs);
}

.creation-home__suggestions {
  display: flex;
  flex-wrap: wrap;
  justify-content: center;
  gap: var(--space-sm);
}

.creation-home__suggestions button {
  padding: 6px 11px;
  border: 1px solid var(--color-border-subtle);
  border-radius: var(--radius-full);
  color: var(--color-text-tertiary);
  background: var(--color-bg-deep);
  font: inherit;
  font-size: var(--text-xs);
  cursor: pointer;
}

.creation-home__suggestions button:hover {
  color: var(--color-text-primary);
  border-color: var(--color-border-strong);
}

.creation-home__paths {
  display: grid;
  grid-template-columns: repeat(4, minmax(0, 1fr));
  gap: var(--space-sm);
}

.creation-home__paths button {
  display: grid;
  min-width: 0;
  gap: var(--space-xs);
  padding: var(--space-lg);
  border: 1px solid var(--color-border-subtle);
  border-radius: var(--radius-lg);
  color: var(--color-text-primary);
  text-align: left;
  background: var(--color-surface-panel);
  font: inherit;
  cursor: pointer;
  transition:
    border-color var(--motion-fast) var(--motion-easing),
    background-color var(--motion-fast) var(--motion-easing);
}

.creation-home__paths button:hover {
  border-color: var(--color-selection-border);
  background: var(--color-surface-raised);
}

.creation-home__paths span {
  color: var(--color-selection);
  font-family: var(--font-code);
  font-size: var(--text-xs);
  letter-spacing: 0.08em;
}

.creation-home__paths strong {
  font-size: var(--text-md);
}

.creation-home__paths small {
  color: var(--color-text-tertiary);
  font-size: var(--text-xs);
  line-height: var(--leading-sm);
}

.project-library {
  margin-top: var(--space-lg);
}

.project-library__heading {
  display: flex;
  align-items: flex-end;
  justify-content: space-between;
  gap: var(--space-md);
  margin-bottom: var(--space-md);
}

.project-library__heading h2 {
  margin: var(--space-xs) 0 0;
  font-family: var(--font-editorial);
  font-size: var(--text-xl);
  letter-spacing: -0.03em;
}

.project-library__heading > span {
  color: var(--color-text-tertiary);
  font-family: var(--font-code);
  font-size: var(--text-xs);
}

.project-library__tabs {
  display: flex;
  gap: var(--space-xs);
}

.project-library__tabs button {
  min-height: var(--control-sm);
  padding: 0 var(--space-md);
  border: 1px solid var(--color-border-subtle);
  border-radius: var(--radius-full);
  color: var(--color-text-secondary);
  background: var(--color-surface-panel);
  font: inherit;
  font-size: var(--text-sm);
  cursor: pointer;
}

.project-library__tabs button.active {
  border-color: var(--color-selection-border);
  color: var(--color-text-primary);
  background: var(--color-selection-soft);
}

.recycle-bin {
  display: grid;
  gap: var(--space-md);
}

.recycle-list {
  display: grid;
  gap: var(--space-sm);
}

.recycle-limit-note {
  margin: 0;
  color: var(--color-text-tertiary);
  font-size: var(--text-xs);
}

.recycle-toolbar {
  display: flex;
  flex-wrap: wrap;
  align-items: center;
  justify-content: space-between;
  gap: var(--space-sm);
  padding: var(--space-sm) var(--space-md);
  border: 1px solid var(--color-border-subtle);
  border-radius: var(--radius-md);
  background: var(--color-surface-panel);
}

.recycle-toolbar label,
.recycle-select {
  display: inline-flex;
  align-items: center;
  gap: 6px;
  color: var(--color-text-secondary);
  font-size: var(--text-xs);
}

.recycle-toolbar > span {
  color: var(--color-text-tertiary);
  font-size: var(--text-xs);
}

.recycle-toolbar > div {
  display: flex;
  flex-wrap: wrap;
  gap: var(--space-xs);
}

.recycle-select {
  margin-right: var(--space-sm);
}

.purge-warning {
  margin: 0 0 var(--space-lg);
  color: var(--color-danger-text);
  font-size: var(--text-sm);
  line-height: var(--leading-md);
}

.recycle-list article {
  display: grid;
  gap: var(--space-sm);
  padding: var(--space-lg);
  border: 1px solid var(--color-border-subtle);
  border-radius: var(--radius-lg);
  background: var(--color-surface-panel);
}

.recycle-list article > div:first-child {
  display: flex;
  align-items: center;
  gap: var(--space-sm);
  color: var(--color-text-tertiary);
  font-size: var(--text-xs);
}

.recycle-list h3 {
  margin: 0;
  font-family: var(--font-editorial);
  font-size: var(--text-xl);
}

.recycle-list p {
  margin: 0;
  color: var(--color-text-secondary);
  font-size: var(--text-sm);
}

.recycle-list__actions {
  display: flex;
  align-items: center;
  justify-content: space-between;
  gap: var(--space-md);
}

.recycle-list__actions small {
  color: var(--color-text-tertiary);
  font-size: var(--text-xs);
}

.dialog-alert {
  margin-bottom: var(--space-md);
}

.start-section {
  display: grid;
  gap: var(--space-md);
  margin-bottom: var(--space-lg);
}

.start-section__heading {
  display: flex;
  align-items: flex-end;
  justify-content: space-between;
  gap: var(--space-md);
}

.start-section__heading h3 {
  margin: var(--space-xs) 0 0;
  font-family: var(--font-editorial);
  font-size: var(--text-xl);
  letter-spacing: -0.03em;
}

.start-section__heading > span {
  color: var(--color-action-primary);
  font-size: var(--text-xs);
}

.start-card-grid {
  display: grid;
  grid-template-columns: repeat(2, minmax(0, 1fr));
  gap: var(--space-sm);
}

.start-card,
.production-type-card {
  display: grid;
  min-width: 0;
  gap: var(--space-xs);
  padding: var(--space-md);
  border: 1px solid var(--color-border-subtle);
  border-radius: var(--radius-md);
  color: var(--color-text-primary);
  text-align: left;
  background: var(--color-bg-deep);
  cursor: pointer;
}

.start-card:hover,
.start-card.active,
.production-type-card:hover,
.production-type-card.active {
  border-color: var(--color-action-soft-strong);
  background: var(--color-action-soft);
}

.start-card span,
.production-type-card span {
  color: var(--color-action-primary);
  font-family: var(--font-code);
  font-size: 0.66rem;
  letter-spacing: 0.06em;
}

.start-card strong,
.production-type-card strong {
  font-size: var(--text-md);
}

.start-card small,
.production-type-card small {
  color: var(--color-text-secondary);
  font-size: var(--text-xs);
  line-height: var(--leading-sm);
}

.start-card--disabled {
  opacity: 0.58;
  cursor: not-allowed;
}

.start-card--disabled span {
  color: var(--color-text-tertiary);
}

.production-type-grid {
  display: grid;
  grid-template-columns: repeat(4, minmax(0, 1fr));
  gap: var(--space-sm);
}

.creation-form {
  margin-top: var(--space-md);
}

.style-choice-section {
  display: grid;
  gap: var(--space-md);
  margin: var(--space-lg) 0;
  padding-top: var(--space-lg);
  border-top: 1px solid var(--color-border-subtle);
}

.style-choice-section__heading {
  display: flex;
  align-items: flex-end;
  justify-content: space-between;
  gap: var(--space-md);
}

.style-choice-section__heading h3 {
  margin: var(--space-xs) 0 0;
  font-family: var(--font-editorial);
  font-size: var(--text-xl);
}

.style-choice-section__heading > span {
  color: var(--color-action-primary);
  font-size: var(--text-xs);
}

@media (max-width: 1080px) {
  .creation-home__paths {
    grid-template-columns: repeat(2, minmax(0, 1fr));
  }
}

@media (max-width: 760px) {
  .start-card-grid,
  .production-type-grid {
    grid-template-columns: minmax(0, 1fr);
  }

  .creation-home {
    gap: var(--space-lg);
  }

  .creation-home__hero {
    justify-items: stretch;
    text-align: left;
  }

  .creation-home__types,
  .creation-home__sources,
  .creation-home__suggestions {
    justify-content: flex-start;
  }

  .creation-home__composer {
    padding: var(--space-md);
  }

  .creation-home__composer-footer {
    align-items: stretch;
    flex-direction: column;
  }

  .creation-home__composer-footer .ui-button {
    width: 100%;
  }

  .creation-home__paths {
    grid-template-columns: minmax(0, 1fr);
  }

  .start-section__heading {
    align-items: flex-start;
    flex-direction: column;
  }

  .style-choice-section__heading {
    align-items: flex-start;
    flex-direction: column;
  }
}
</style>
