<script setup lang="ts">
import { computed, onMounted, reactive, ref } from "vue";
import { useRoute, useRouter } from "vue-router";

import AppDialog from "../features/studio/components/AppDialog.vue";
import ProjectTabs from "../features/studio/components/ProjectTabs.vue";
import StatePanel from "../features/studio/components/StatePanel.vue";
import StudioPageHeader from "../features/studio/components/StudioPageHeader.vue";
import { studioApi } from "../features/studio/api";
import { errorMessage, formatDate, formatDuration } from "../features/studio/format";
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
  MEDIA_KIND_LABELS,
  PROJECT_STATUS_LABELS,
  PROJECT_TYPE_LABELS,
} from "../features/studio/types";

const route = useRoute();
const router = useRouter();
const projectId = computed(() => String(route.params.projectId ?? ""));
const project = ref<Project | null>(null);
const scripts = ref<Script[]>([]);
const episodes = ref<Episode[]>([]);
const assets = ref<StudioAsset[]>([]);
const media = ref<MediaAsset[]>([]);
const loading = ref(true);
const saving = ref(false);
const deleting = ref(false);
const error = ref("");
const editOpen = ref(false);
const deleteOpen = ref(false);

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
});

const cover = computed(
  () => media.value.find((item) => item.id === project.value?.cover_media_id) ?? null,
);
const assetGroups = computed(() =>
  (["character", "scene", "prop"] as const).map((type) => ({
    type,
    label: ASSET_TYPE_LABELS[type],
    items: assets.value.filter((item) => item.asset_type === type),
  })),
);

async function loadProject() {
  loading.value = true;
  error.value = "";
  try {
    const [projectData, scriptData, episodeData, characterData, sceneData, propData, mediaData] =
      await Promise.all([
        studioApi.getProject(projectId.value),
        studioApi.listScripts(projectId.value),
        studioApi.listEpisodes(projectId.value),
        studioApi.listAssets(projectId.value, "character"),
        studioApi.listAssets(projectId.value, "scene"),
        studioApi.listAssets(projectId.value, "prop"),
        studioApi.listMedia(projectId.value),
      ]);
    project.value = projectData;
    scripts.value = scriptData.items;
    episodes.value = episodeData.items;
    assets.value = [...characterData.items, ...sceneData.items, ...propData.items];
    media.value = mediaData.items;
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
    project.value = await studioApi.updateProject(projectId.value, form);
    editOpen.value = false;
  } catch (cause) {
    error.value = errorMessage(cause);
  } finally {
    saving.value = false;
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
      eyebrow="Project workspace"
      :title="project.name"
      :description="project.description || '尚未填写项目简介。'"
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

    <div class="project-hero">
      <div class="project-cover">
        <img v-if="cover" :src="cover.content_url" :alt="project.name" />
        <div v-else>
          <span>AI SHORT DRAMA</span>
          <strong>{{ project.name.slice(0, 2) }}</strong>
        </div>
      </div>
      <div class="project-meta">
        <span class="status-pill" :data-status="project.status">
          {{ PROJECT_STATUS_LABELS[project.status] }}
        </span>
        <dl>
          <div>
            <dt>内容模式</dt>
            <dd>{{ PROJECT_TYPE_LABELS[project.project_type] }}</dd>
          </div>
          <div>
            <dt>题材</dt>
            <dd>{{ project.genre || "未设置" }}</dd>
          </div>
          <div>
            <dt>风格</dt>
            <dd>{{ project.style || "未设置" }}</dd>
          </div>
          <div>
            <dt>目标受众</dt>
            <dd>{{ project.target_audience || "未设置" }}</dd>
          </div>
          <div>
            <dt>预计集数</dt>
            <dd>{{ project.planned_episode_count }} 集</dd>
          </div>
          <div>
            <dt>单集时长</dt>
            <dd>{{ formatDuration(project.episode_duration_seconds) }}</dd>
          </div>
          <div>
            <dt>创建时间</dt>
            <dd>{{ formatDate(project.created_at) }}</dd>
          </div>
          <div>
            <dt>最近更新</dt>
            <dd>{{ formatDate(project.updated_at) }}</dd>
          </div>
        </dl>
      </div>
    </div>

    <div class="workspace-section-grid">
      <RouterLink class="workspace-section-card" :to="routeFor('project-scripts')">
        <span class="section-number">{{ String(scripts.length).padStart(2, "0") }}</span>
        <div>
          <p class="eyebrow">Scripts</p>
          <h2>剧本与版本</h2>
          <p>编辑项目剧本并保存历史版本。</p>
        </div>
      </RouterLink>
      <RouterLink class="workspace-section-card" :to="routeFor('project-episodes')">
        <span class="section-number">{{ String(episodes.length).padStart(2, "0") }}</span>
        <div>
          <p class="eyebrow">Episodes</p>
          <h2>分集内容</h2>
          <p>管理多集顺序、正文、状态和资产关联。</p>
        </div>
      </RouterLink>
      <RouterLink class="workspace-section-card" :to="routeFor('project-media')">
        <span class="section-number">{{ String(media.length).padStart(2, "0") }}</span>
        <div>
          <p class="eyebrow">Materials</p>
          <h2>项目素材</h2>
          <p>统一管理图片、视频、音频和文档。</p>
        </div>
      </RouterLink>
    </div>

    <section class="content-band">
      <div class="content-band__heading">
        <div>
          <p class="eyebrow">Project materials</p>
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

    <section class="content-band">
      <div class="content-band__heading">
        <div>
          <p class="eyebrow">Asset library</p>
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

    <section class="content-band">
      <div class="content-band__heading">
        <div>
          <p class="eyebrow">Episode board</p>
          <h2>分集进度</h2>
        </div>
        <RouterLink :to="routeFor('project-episodes')">打开分集工作台 →</RouterLink>
      </div>
      <p v-if="!episodes.length" class="muted-copy">创建剧本后即可添加分集。</p>
      <div v-else class="episode-strip">
        <RouterLink
          v-for="episode in episodes"
          :key="episode.id"
          :to="routeFor('project-episodes')"
          class="episode-chip"
        >
          <span>EP {{ String(episode.episode_no).padStart(2, "0") }}</span>
          <strong>{{ episode.title }}</strong>
          <small>{{ episode.content ? `${episode.content.length} 字` : "尚无正文" }}</small>
        </RouterLink>
      </div>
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
          <input v-model="form.genre" maxlength="120" />
        </label>
        <label class="field">
          <span>视觉风格</span>
          <input v-model="form.style" maxlength="160" />
        </label>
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
