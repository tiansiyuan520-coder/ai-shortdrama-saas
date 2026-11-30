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
import { errorMessage, formatDate } from "../features/studio/format";
import { studioApi } from "../features/studio/api";
import type { ProjectInput, Project } from "../features/studio/types";
import { PROJECT_STATUS_LABELS, PROJECT_TYPE_LABELS } from "../features/studio/types";
import StudioPageHeader from "../features/studio/components/StudioPageHeader.vue";

const router = useRouter();
const route = useRoute();
const projects = ref<Project[]>([]);
const loading = ref(true);
const saving = ref(false);
const loadError = ref("");
const createError = ref("");
const createOpen = ref(false);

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
  } satisfies Record<string, unknown>);
  createError.value = "";
  createOpen.value = true;
}

async function createProject() {
  if (!form.name.trim()) {
    createError.value = "请输入项目名称";
    return;
  }
  if (!form.production_type) {
    createError.value = "请选择制作类型";
    return;
  }
  saving.value = true;
  createError.value = "";
  try {
    const project = await studioApi.createProject(form);
    createOpen.value = false;
    await router.push({ name: "project-detail", params: { projectId: project.id } });
  } catch (cause) {
    createError.value = errorMessage(cause);
  } finally {
    saving.value = false;
  }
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
      title="从一个项目开始，把故事变成可制作资产。"
      description="管理项目、剧本、分集、角色、场景、道具与素材。所有创作资料都保存在项目数据库中。"
    >
      <template #actions>
        <UiButton size="lg" @click="openCreate">新建短剧项目</UiButton>
      </template>
    </StudioPageHeader>

    <UiLoadingState v-if="loading" title="正在读取项目" description="从业务数据库加载项目资料。" />
    <UiErrorState v-else-if="loadError" title="项目列表加载失败" :description="loadError">
      <UiButton variant="secondary" @click="loadProjects">重新加载</UiButton>
    </UiErrorState>
    <UiEmptyState
      v-else-if="!projects.length"
      title="还没有短剧项目"
      description="创建第一个项目后，就可以建立剧本、分集和创作资产。"
    >
      <UiButton @click="openCreate">创建项目</UiButton>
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
          <span>{{ PROJECT_TYPE_LABELS[project.project_type] }}</span>
        </div>
        <h2>{{ project.name }}</h2>
        <p>{{ project.description || "尚未填写项目简介。" }}</p>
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
          打开创作工作台 <span aria-hidden="true">→</span>
        </button>
      </article>
    </div>

    <UiDialog
      :open="createOpen"
      title="创建短剧项目"
      description="先建立项目容器，之后可继续添加剧本、分集和资产。"
      @close="createOpen = false"
    >
      <UiAlert
        v-if="createError"
        class="dialog-alert"
        tone="error"
        title="无法创建项目"
        :message="createError"
        closable
        @close="createError = ''"
      />
      <form class="studio-form" @submit.prevent="createProject">
        <label class="field field--full">
          <span>项目名称 *</span>
          <input
            v-model="form.name"
            required
            maxlength="160"
            autofocus
            placeholder="例如：逆光而来"
          />
        </label>
        <label class="field field--full">
          <span>项目简介</span>
          <textarea
            v-model="form.description"
            rows="4"
            placeholder="用几句话说明故事核心、冲突和卖点。"
          />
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
          <span>制作类型 *</span>
          <select v-model="form.production_type" required>
            <option value="LIVE_ACTION">真人短剧</option>
            <option value="ANIME_2D">2D 动漫</option>
            <option value="ANIME_3D">3D 动漫（结构预研、不可生产）</option>
            <option value="MOTION_COMIC">动态漫</option>
          </select>
        </label>
        <label class="field">
          <span>项目状态</span>
          <select v-model="form.status">
            <option value="planning">筹备中</option>
            <option value="in_production">制作中</option>
            <option value="completed">已完成</option>
          </select>
        </label>
        <label class="field">
          <span>题材</span>
          <input v-model="form.genre" maxlength="120" placeholder="都市、悬疑、古装…" />
        </label>
        <label class="field">
          <span>视觉风格</span>
          <input v-model="form.style" maxlength="160" placeholder="电影感、暖色调、赛博朋克…" />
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
            {{ saving ? "正在创建…" : "创建并进入工作台" }}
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
</style>
