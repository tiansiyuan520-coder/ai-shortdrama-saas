<script setup lang="ts">
import { computed, onMounted, reactive, ref } from "vue";
import { useRoute } from "vue-router";

import AppDialog from "../features/studio/components/AppDialog.vue";
import ProjectTabs from "../features/studio/components/ProjectTabs.vue";
import StatePanel from "../features/studio/components/StatePanel.vue";
import StudioPageHeader from "../features/studio/components/StudioPageHeader.vue";
import { studioApi } from "../features/studio/api";
import { errorMessage, formatDuration } from "../features/studio/format";
import type {
  Episode,
  EpisodeAssetLink,
  EpisodeMediaLink,
  EpisodeStatus,
  MediaAsset,
  Project,
  Script,
  StudioAsset,
} from "../features/studio/types";
import { ASSET_TYPE_LABELS, EPISODE_STATUS_LABELS } from "../features/studio/types";

type EpisodeForm = {
  script_id: string;
  title: string;
  summary: string;
  content: string;
  duration_seconds: number | null;
  status: EpisodeStatus;
};

const route = useRoute();
const projectId = computed(() => String(route.params.projectId ?? ""));
const project = ref<Project | null>(null);
const scripts = ref<Script[]>([]);
const episodes = ref<Episode[]>([]);
const assets = ref<StudioAsset[]>([]);
const media = ref<MediaAsset[]>([]);
const loading = ref(true);
const saving = ref(false);
const error = ref("");
const createOpen = ref(false);
const editOpen = ref(false);
const deleteOpen = ref(false);
const editing = ref<Episode | null>(null);
const episodeAssets = ref<EpisodeAssetLink[]>([]);
const episodeMedia = ref<EpisodeMediaLink[]>([]);
const linkAssetId = ref("");
const linkAssetRole = ref("");
const linkMediaId = ref("");
const associationsLoading = ref(false);

const createForm = reactive<EpisodeForm>({
  script_id: "",
  title: "",
  summary: "",
  content: "",
  duration_seconds: null,
  status: "draft",
});
const editForm = reactive<EpisodeForm>({ ...createForm });

async function load() {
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

function openCreate() {
  if (!scripts.value.length) {
    error.value = "请先在剧本管理中创建剧本";
    return;
  }
  Object.assign(createForm, {
    script_id: scripts.value[0]?.id ?? "",
    title: `第 ${episodes.value.length + 1} 集`,
    summary: "",
    content: "",
    duration_seconds: project.value?.episode_duration_seconds ?? null,
    status: "draft",
  } satisfies EpisodeForm);
  createOpen.value = true;
}

async function createEpisode() {
  if (!createForm.title.trim() || !createForm.script_id) {
    error.value = "分集标题和所属剧本不能为空";
    return;
  }
  saving.value = true;
  error.value = "";
  try {
    const episode = await studioApi.createEpisode(projectId.value, createForm);
    episodes.value.push(episode);
    createOpen.value = false;
  } catch (cause) {
    error.value = errorMessage(cause);
  } finally {
    saving.value = false;
  }
}

async function openEdit(episode: Episode) {
  editing.value = episode;
  Object.assign(editForm, {
    script_id: episode.script_id,
    title: episode.title,
    summary: episode.summary,
    content: episode.content,
    duration_seconds: episode.duration_seconds,
    status: episode.status,
  } satisfies EpisodeForm);
  editOpen.value = true;
  await loadAssociations(episode.id);
}

async function loadAssociations(episodeId: string) {
  associationsLoading.value = true;
  try {
    [episodeAssets.value, episodeMedia.value] = await Promise.all([
      studioApi.listEpisodeAssets(episodeId),
      studioApi.listEpisodeMedia(episodeId),
    ]);
  } catch (cause) {
    error.value = errorMessage(cause);
  } finally {
    associationsLoading.value = false;
  }
}

async function saveEpisode() {
  if (!editing.value) return;
  if (!editForm.title.trim() || !editForm.script_id) {
    error.value = "分集标题和所属剧本不能为空";
    return;
  }
  saving.value = true;
  error.value = "";
  try {
    const updated = await studioApi.updateEpisode(editing.value.id, editForm);
    const index = episodes.value.findIndex((episode) => episode.id === updated.id);
    if (index >= 0) episodes.value[index] = updated;
    editing.value = updated;
    editOpen.value = false;
  } catch (cause) {
    error.value = errorMessage(cause);
  } finally {
    saving.value = false;
  }
}

async function moveEpisode(index: number, direction: -1 | 1) {
  const target = index + direction;
  if (target < 0 || target >= episodes.value.length) return;
  const ordered = [...episodes.value];
  const current = ordered[index];
  const neighbor = ordered[target];
  if (!current || !neighbor) return;
  ordered[index] = neighbor;
  ordered[target] = current;
  error.value = "";
  try {
    episodes.value = await studioApi.reorderEpisodes(
      projectId.value,
      ordered.map((episode) => episode.id),
    );
  } catch (cause) {
    error.value = errorMessage(cause);
    await load();
  }
}

async function deleteEpisode() {
  if (!editing.value) return;
  saving.value = true;
  try {
    await studioApi.deleteEpisode(editing.value.id);
    episodes.value = episodes.value.filter((episode) => episode.id !== editing.value?.id);
    deleteOpen.value = false;
    editOpen.value = false;
  } catch (cause) {
    error.value = errorMessage(cause);
  } finally {
    saving.value = false;
  }
}

async function addAssetLink() {
  if (!editing.value || !linkAssetId.value) return;
  try {
    const link = await studioApi.linkEpisodeAsset(
      editing.value.id,
      linkAssetId.value,
      linkAssetRole.value,
    );
    episodeAssets.value = [
      ...episodeAssets.value.filter((item) => item.asset_id !== link.asset_id),
      link,
    ];
    linkAssetId.value = "";
  } catch (cause) {
    error.value = errorMessage(cause);
  }
}

async function removeAssetLink(assetId: string) {
  if (!editing.value) return;
  try {
    await studioApi.unlinkEpisodeAsset(editing.value.id, assetId);
    episodeAssets.value = episodeAssets.value.filter((item) => item.asset_id !== assetId);
  } catch (cause) {
    error.value = errorMessage(cause);
  }
}

async function addMediaLink() {
  if (!editing.value || !linkMediaId.value) return;
  try {
    const link = await studioApi.linkEpisodeMedia(editing.value.id, linkMediaId.value);
    episodeMedia.value = [
      ...episodeMedia.value.filter((item) => item.media_id !== link.media_id),
      link,
    ];
    linkMediaId.value = "";
  } catch (cause) {
    error.value = errorMessage(cause);
  }
}

async function removeMediaLink(mediaId: string) {
  if (!editing.value) return;
  try {
    await studioApi.unlinkEpisodeMedia(editing.value.id, mediaId);
    episodeMedia.value = episodeMedia.value.filter((item) => item.media_id !== mediaId);
  } catch (cause) {
    error.value = errorMessage(cause);
  }
}

function scriptName(id: string) {
  return scripts.value.find((script) => script.id === id)?.title ?? "未知剧本";
}

async function applyRouteIntent() {
  const requestedEpisodeId = typeof route.query.episodeId === "string" ? route.query.episodeId : "";
  if (requestedEpisodeId) {
    const requestedEpisode = episodes.value.find((episode) => episode.id === requestedEpisodeId);
    if (requestedEpisode && route.query.edit === "1") {
      await openEdit(requestedEpisode);
      return;
    }
  }

  if (route.query.create === "1") {
    openCreate();
  }
}

onMounted(async () => {
  await load();
  await applyRouteIntent();
});
</script>

<template>
  <section>
    <div class="breadcrumb-row">
      <RouterLink :to="{ name: 'project-detail', params: { projectId } }">
        ← {{ project?.name || "项目" }}
      </RouterLink>
      <ProjectTabs :project-id="projectId" />
    </div>

    <StudioPageHeader
      eyebrow="Episode board"
      title="分集管理"
      description="管理分集顺序、正文、状态，以及每集使用的角色、场景、道具和素材。"
    >
      <template #actions>
        <button class="button-primary" type="button" :disabled="loading" @click="openCreate">
          新增分集
        </button>
      </template>
    </StudioPageHeader>

    <div v-if="error" class="inline-alert inline-alert--error" role="alert">
      <span>{{ error }}</span>
      <button type="button" @click="error = ''">关闭</button>
    </div>
    <StatePanel v-if="loading" kind="loading" title="正在读取分集" />
    <StatePanel
      v-else-if="!scripts.length"
      title="需要先创建剧本"
      message="分集必须归属于一个剧本。"
    >
      <RouterLink class="button-primary" :to="{ name: 'project-scripts', params: { projectId } }">
        前往剧本管理
      </RouterLink>
    </StatePanel>
    <StatePanel
      v-else-if="!episodes.length"
      title="还没有分集"
      message="创建第一集并开始填写剧情内容。"
    >
      <button class="button-primary" type="button" @click="openCreate">创建第一集</button>
    </StatePanel>

    <div v-else class="episode-table">
      <div class="episode-table__head">
        <span>顺序</span>
        <span>分集</span>
        <span>所属剧本</span>
        <span>篇幅</span>
        <span>状态</span>
        <span>操作</span>
      </div>
      <article v-for="(episode, index) in episodes" :key="episode.id" class="episode-row">
        <div class="episode-order">
          <button
            type="button"
            aria-label="上移"
            :disabled="index === 0"
            @click="moveEpisode(index, -1)"
          >
            ↑
          </button>
          <strong>{{ String(episode.episode_no).padStart(2, "0") }}</strong>
          <button
            type="button"
            aria-label="下移"
            :disabled="index === episodes.length - 1"
            @click="moveEpisode(index, 1)"
          >
            ↓
          </button>
        </div>
        <div class="episode-title-cell">
          <strong>{{ episode.title }}</strong>
          <p>
            {{
              episode.summary || (episode.content ? episode.content.slice(0, 80) : "尚未填写剧情")
            }}
          </p>
        </div>
        <span>{{ scriptName(episode.script_id) }}</span>
        <span>{{ formatDuration(episode.duration_seconds) }}</span>
        <span class="status-pill" :data-status="episode.status">
          {{ EPISODE_STATUS_LABELS[episode.status] }}
        </span>
        <div class="row-actions">
          <button class="text-button" type="button" @click="openEdit(episode)">
            编辑内容与关联
          </button>
          <RouterLink
            class="text-button"
            :to="{ name: 'project-episode-outline', params: { projectId, episodeId: episode.id } }"
          >
            分集大纲
          </RouterLink>
          <RouterLink
            class="text-button"
            :to="{ name: 'project-episode-script', params: { projectId, episodeId: episode.id } }"
          >
            结构化剧本
          </RouterLink>
        </div>
      </article>
    </div>

    <AppDialog :open="createOpen" title="新增分集" @close="createOpen = false">
      <form class="studio-form" @submit.prevent="createEpisode">
        <label class="field">
          <span>所属剧本 *</span>
          <select v-model="createForm.script_id" required>
            <option v-for="script in scripts" :key="script.id" :value="script.id">
              {{ script.title }}
            </option>
          </select>
        </label>
        <label class="field">
          <span>分集状态</span>
          <select v-model="createForm.status">
            <option v-for="(label, value) in EPISODE_STATUS_LABELS" :key="value" :value="value">
              {{ label }}
            </option>
          </select>
        </label>
        <label class="field field--full">
          <span>分集标题 *</span>
          <input v-model="createForm.title" required maxlength="180" />
        </label>
        <label class="field field--full">
          <span>本集梗概</span>
          <textarea v-model="createForm.summary" rows="3" maxlength="20000" />
        </label>
        <label class="field field--full">
          <span>本集正文</span>
          <textarea v-model="createForm.content" rows="8" maxlength="2000000" />
        </label>
        <label class="field">
          <span>时长（秒）</span>
          <input v-model.number="createForm.duration_seconds" type="number" min="1" max="7200" />
        </label>
        <div class="form-actions">
          <button class="button-secondary" type="button" @click="createOpen = false">取消</button>
          <button class="button-primary" type="submit" :disabled="saving">
            {{ saving ? "创建中…" : "创建分集" }}
          </button>
        </div>
      </form>
    </AppDialog>

    <AppDialog
      :open="editOpen"
      :title="editing ? `编辑 ${editing.title}` : '编辑分集'"
      description="保存正文后，可在下方建立本集与项目资产、素材的关联。"
      :wide="true"
      @close="editOpen = false"
    >
      <form v-if="editing" class="studio-form" @submit.prevent="saveEpisode">
        <label class="field">
          <span>所属剧本 *</span>
          <select v-model="editForm.script_id" required>
            <option v-for="script in scripts" :key="script.id" :value="script.id">
              {{ script.title }}
            </option>
          </select>
        </label>
        <label class="field">
          <span>分集状态</span>
          <select v-model="editForm.status">
            <option v-for="(label, value) in EPISODE_STATUS_LABELS" :key="value" :value="value">
              {{ label }}
            </option>
          </select>
        </label>
        <label class="field field--full">
          <span>分集标题 *</span>
          <input v-model="editForm.title" required maxlength="180" />
        </label>
        <label class="field field--full">
          <span>本集梗概</span>
          <textarea v-model="editForm.summary" rows="3" maxlength="20000" />
        </label>
        <label class="field field--full">
          <span>本集正文</span>
          <textarea
            v-model="editForm.content"
            class="episode-content-editor"
            rows="16"
            maxlength="2000000"
          />
        </label>
        <label class="field">
          <span>时长（秒）</span>
          <input v-model.number="editForm.duration_seconds" type="number" min="1" max="7200" />
        </label>
        <div class="form-actions form-actions--split">
          <button class="button-danger-ghost" type="button" @click="deleteOpen = true">
            删除本集
          </button>
          <div>
            <button class="button-secondary" type="button" @click="editOpen = false">取消</button>
            <button class="button-primary" type="submit" :disabled="saving">
              {{ saving ? "保存中…" : "保存分集" }}
            </button>
          </div>
        </div>
      </form>

      <div v-if="editing" class="relation-editor">
        <div class="relation-editor__header">
          <div>
            <p class="eyebrow">Episode relations</p>
            <h3>本集资产与素材</h3>
          </div>
          <span v-if="associationsLoading">读取关联中…</span>
        </div>
        <div class="relation-columns">
          <section>
            <h4>角色 / 场景 / 道具</h4>
            <p v-if="!episodeAssets.length" class="muted-copy">尚未关联资产。</p>
            <div v-else class="relation-list">
              <span v-for="link in episodeAssets" :key="link.asset_id">
                <em>{{ ASSET_TYPE_LABELS[link.asset_type] }}</em>
                {{ link.name }}
                <button type="button" aria-label="移除关联" @click="removeAssetLink(link.asset_id)">
                  ×
                </button>
              </span>
            </div>
            <div class="relation-add">
              <select v-model="linkAssetId">
                <option value="">选择资产</option>
                <option v-for="asset in assets" :key="asset.id" :value="asset.id">
                  {{ ASSET_TYPE_LABELS[asset.asset_type] }} · {{ asset.name }}
                </option>
              </select>
              <input v-model="linkAssetRole" placeholder="用途，如主角/主场景" />
              <button type="button" :disabled="!linkAssetId" @click="addAssetLink">关联</button>
            </div>
          </section>
          <section>
            <h4>图片 / 视频 / 音频 / 文档</h4>
            <p v-if="!episodeMedia.length" class="muted-copy">尚未关联素材。</p>
            <div v-else class="relation-list">
              <span v-for="link in episodeMedia" :key="`${link.media_id}-${link.role}`">
                <em>{{ link.media_kind }}</em>
                {{ link.display_name }}
                <button type="button" aria-label="移除关联" @click="removeMediaLink(link.media_id)">
                  ×
                </button>
              </span>
            </div>
            <div class="relation-add">
              <select v-model="linkMediaId">
                <option value="">选择素材</option>
                <option v-for="item in media" :key="item.id" :value="item.id">
                  {{ item.display_name }} · {{ item.media_kind }}
                </option>
              </select>
              <button type="button" :disabled="!linkMediaId" @click="addMediaLink">关联</button>
            </div>
          </section>
        </div>
      </div>
    </AppDialog>

    <AppDialog :open="deleteOpen" title="删除分集？" @close="deleteOpen = false">
      <div class="danger-confirm">
        <p>
          确认删除 <strong>{{ editing?.title }}</strong> 吗？该分集及其关联将不再出现在工作台。
        </p>
        <div class="form-actions">
          <button class="button-secondary" type="button" @click="deleteOpen = false">取消</button>
          <button class="button-danger" type="button" :disabled="saving" @click="deleteEpisode">
            确认删除
          </button>
        </div>
      </div>
    </AppDialog>
  </section>
</template>
