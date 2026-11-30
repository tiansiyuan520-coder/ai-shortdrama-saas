<script setup lang="ts">
import { onMounted, reactive, ref, watch } from "vue";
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
import StudioPageHeader from "../features/studio/components/StudioPageHeader.vue";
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

type StartMethod = "idea" | "script" | "materials" | "canvas";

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
    title: "我有剧本或小说",
    description: "进入标准制作台，从已有文本和制作阶段继续。",
    destination: "标准制作台",
    workspaceMode: "STANDARD_WORKBENCH",
  },
  {
    key: "materials",
    title: "我有角色、场景或分镜素材",
    description: "进入标准制作台，先检查已有资料，再补齐缺失阶段。",
    destination: "标准制作台",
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
const loading = ref(true);
const saving = ref(false);
const loadError = ref("");
const createError = ref("");
const createOpen = ref(false);
const startMethod = ref<StartMethod>("idea");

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

function openCreate() {
  Object.assign(form, {
    name: "",
    description: "",
    genre: "",
    style: "",
    target_audience: "",
    planned_episode_count: 12,
    episode_duration_seconds: 90,
    status: "planning",
    project_type: "drama",
    production_type: "LIVE_ACTION",
    style_id: null,
    genre_key: null,
  });
  selectedStyleName.value = "";
  startMethod.value = "idea";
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
    await router.push({ name: destination, params: { projectId: project.id } });
  } catch (cause) {
    createError.value = errorMessage(cause);
  } finally {
    saving.value = false;
  }
}

function selectProductionType(type: ProductionType) {
  if (form.production_type === type) return;
  form.production_type = type;
  form.style_id = null;
  form.genre_key = null;
  selectedStyleName.value = "";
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
    openCreate();
    void router.replace({ name: "projects" });
  }
}

watch(
  () => route.query.create,
  () => consumeCreateRequest(),
);

onMounted(async () => {
  await loadProjects();
  consumeCreateRequest();
});
</script>

<template>
  <section>
    <StudioPageHeader
      eyebrow="AI Short Drama Studio"
      title="从一个起点开始，把想法变成可以制作的短剧。"
      description="可以选择让 AI 导演带路、直接进入标准制作台，或在无限画布自由搭建。所有入口共用同一个项目和同一套创作资料。"
    >
      <template #actions>
        <UiButton size="lg" @click="openCreate">开始创作</UiButton>
      </template>
    </StudioPageHeader>

    <UiLoadingState v-if="loading" title="正在读取作品" description="从业务数据库加载项目资料。" />
    <UiErrorState v-else-if="loadError" title="作品列表加载失败" :description="loadError">
      <UiButton variant="secondary" @click="loadProjects">重新加载</UiButton>
    </UiErrorState>
    <UiEmptyState
      v-else-if="!projects.length"
      title="还没有作品"
      description="选择一个与你当前材料最接近的起点。系统会先建立真实项目，再进入对应工作空间。"
    >
      <UiButton @click="openCreate">开始第一个作品</UiButton>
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

@media (max-width: 760px) {
  .start-card-grid,
  .production-type-grid {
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
