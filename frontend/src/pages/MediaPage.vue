<script setup lang="ts">
import { computed, onMounted, reactive, ref } from "vue";
import { useRoute } from "vue-router";

import AppDialog from "../features/studio/components/AppDialog.vue";
import ProjectTabs from "../features/studio/components/ProjectTabs.vue";
import StatePanel from "../features/studio/components/StatePanel.vue";
import StudioPageHeader from "../features/studio/components/StudioPageHeader.vue";
import { studioApi } from "../features/studio/api";
import { errorMessage, formatBytes, formatDate } from "../features/studio/format";
import type { Episode, MediaAsset, MediaKind, Project } from "../features/studio/types";
import { MEDIA_KIND_LABELS } from "../features/studio/types";

const route = useRoute();
const projectId = computed(() => String(route.params.projectId ?? ""));
const project = ref<Project | null>(null);
const media = ref<MediaAsset[]>([]);
const episodes = ref<Episode[]>([]);
const loading = ref(true);
const uploading = ref(false);
const saving = ref(false);
const error = ref("");
const fileInput = ref<HTMLInputElement | null>(null);
const uploadFile = ref<File | null>(null);
const editOpen = ref(false);
const deleteOpen = ref(false);
const linkOpen = ref(false);
const editing = ref<MediaAsset | null>(null);
const linkEpisodeId = ref("");
const filter = ref<MediaKind | "all">("all");

const uploadForm = reactive({ display_name: "", description: "" });
const editForm = reactive({ display_name: "", description: "" });

const filteredMedia = computed(() =>
  filter.value === "all"
    ? media.value
    : media.value.filter((item) => item.media_kind === filter.value),
);

async function load() {
  loading.value = true;
  error.value = "";
  try {
    const [projectData, mediaData, episodeData] = await Promise.all([
      studioApi.getProject(projectId.value),
      studioApi.listMedia(projectId.value),
      studioApi.listEpisodes(projectId.value),
    ]);
    project.value = projectData;
    media.value = mediaData.items;
    episodes.value = episodeData.items;
  } catch (cause) {
    error.value = errorMessage(cause);
  } finally {
    loading.value = false;
  }
}

function chooseFile() {
  fileInput.value?.click();
}

function onFileChange(event: Event) {
  const input = event.target as HTMLInputElement;
  const selected = input.files?.[0] ?? null;
  if (selected && selected.size > 50 * 1024 * 1024) {
    error.value = "单个文件不能超过 50 MB";
    input.value = "";
    uploadFile.value = null;
    return;
  }
  uploadFile.value = selected;
  if (selected && !uploadForm.display_name) {
    uploadForm.display_name = selected.name.replace(/\.[^.]+$/, "");
  }
  error.value = "";
}

async function upload() {
  if (!uploadFile.value) {
    error.value = "请选择要上传的文件";
    return;
  }
  uploading.value = true;
  error.value = "";
  const form = new FormData();
  form.append("file", uploadFile.value);
  form.append("display_name", uploadForm.display_name);
  form.append("description", uploadForm.description);
  try {
    const created = await studioApi.uploadMedia(projectId.value, form);
    media.value.unshift(created);
    uploadFile.value = null;
    uploadForm.display_name = "";
    uploadForm.description = "";
    if (fileInput.value) fileInput.value.value = "";
  } catch (cause) {
    error.value = errorMessage(cause);
  } finally {
    uploading.value = false;
  }
}

function openEdit(item: MediaAsset) {
  editing.value = item;
  editForm.display_name = item.display_name;
  editForm.description = item.description;
  editOpen.value = true;
}

async function saveEdit() {
  if (!editing.value) return;
  if (!editForm.display_name.trim()) {
    error.value = "素材名称不能为空";
    return;
  }
  saving.value = true;
  try {
    const updated = await studioApi.updateMedia(editing.value.id, editForm);
    const index = media.value.findIndex((item) => item.id === updated.id);
    if (index >= 0) media.value[index] = updated;
    editing.value = updated;
    editOpen.value = false;
  } catch (cause) {
    error.value = errorMessage(cause);
  } finally {
    saving.value = false;
  }
}

function openLink(item: MediaAsset) {
  editing.value = item;
  linkEpisodeId.value = episodes.value[0]?.id ?? "";
  linkOpen.value = true;
}

async function linkToEpisode() {
  if (!editing.value || !linkEpisodeId.value) return;
  saving.value = true;
  try {
    await studioApi.linkEpisodeMedia(linkEpisodeId.value, editing.value.id);
    linkOpen.value = false;
  } catch (cause) {
    error.value = errorMessage(cause);
  } finally {
    saving.value = false;
  }
}

async function deleteMedia() {
  if (!editing.value) return;
  saving.value = true;
  try {
    await studioApi.deleteMedia(editing.value.id);
    media.value = media.value.filter((item) => item.id !== editing.value?.id);
    deleteOpen.value = false;
    editOpen.value = false;
  } catch (cause) {
    error.value = errorMessage(cause);
  } finally {
    saving.value = false;
  }
}

function hasPreview(item: MediaAsset) {
  return item.media_kind === "image" || item.media_kind === "video" || item.media_kind === "audio";
}

onMounted(load);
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
      eyebrow="Material library"
      title="项目素材"
      description="统一上传和管理图片、视频、音频、文档及其他创作文件；素材元数据保存在数据库，文件由存储适配器管理。"
    />

    <div v-if="error" class="inline-alert inline-alert--error" role="alert">
      <span>{{ error }}</span>
      <button type="button" @click="error = ''">关闭</button>
    </div>

    <section class="upload-band">
      <div class="upload-band__copy">
        <p class="eyebrow">Unified storage</p>
        <h2>上传创作素材</h2>
        <p>
          支持 JPG、PNG、WebP、GIF、MP4、WebM、音频、PDF、DOCX、TXT、Markdown 和 ZIP，单文件最大 50
          MB。
        </p>
      </div>
      <div class="upload-band__form">
        <input
          ref="fileInput"
          class="visually-hidden"
          type="file"
          accept="image/jpeg,image/png,image/webp,image/gif,video/*,audio/*,.pdf,.doc,.docx,.txt,.md,.zip"
          @change="onFileChange"
        />
        <button class="file-picker" type="button" @click="chooseFile">
          <span>＋</span>
          <strong>{{ uploadFile?.name || "选择文件" }}</strong>
          <small>{{ uploadFile ? formatBytes(uploadFile.size) : "点击从本机选择" }}</small>
        </button>
        <input v-model="uploadForm.display_name" maxlength="240" placeholder="素材显示名称" />
        <input
          v-model="uploadForm.description"
          maxlength="20000"
          placeholder="用途或说明（可选）"
        />
        <button
          class="button-primary"
          type="button"
          :disabled="uploading || !uploadFile"
          @click="upload"
        >
          {{ uploading ? "上传中…" : "上传到项目" }}
        </button>
      </div>
    </section>

    <div class="list-toolbar">
      <div class="filter-pills">
        <button :class="{ active: filter === 'all' }" type="button" @click="filter = 'all'">
          全部 {{ media.length }}
        </button>
        <button
          v-for="(label, kind) in MEDIA_KIND_LABELS"
          :key="kind"
          :class="{ active: filter === kind }"
          type="button"
          @click="filter = kind"
        >
          {{ label }} {{ media.filter((item) => item.media_kind === kind).length }}
        </button>
      </div>
      <button class="text-button" type="button" @click="load">刷新素材</button>
    </div>

    <StatePanel v-if="loading" kind="loading" title="正在读取素材" />
    <StatePanel
      v-else-if="!filteredMedia.length"
      title="没有符合条件的素材"
      message="上传文件后，素材会出现在这里并可关联到分集。"
    />
    <div v-else class="media-grid">
      <article v-for="item in filteredMedia" :key="item.id" class="media-card">
        <div class="media-card__preview" :data-kind="item.media_kind">
          <img
            v-if="item.media_kind === 'image'"
            :src="item.content_url"
            :alt="item.display_name"
            loading="lazy"
          />
          <video
            v-else-if="item.media_kind === 'video'"
            :src="item.content_url"
            controls
            preload="metadata"
          />
          <audio v-else-if="item.media_kind === 'audio'" :src="item.content_url" controls />
          <div v-else class="file-glyph">
            <span>{{ item.mime_type.split("/").at(-1)?.slice(0, 4) || "file" }}</span>
          </div>
          <span class="media-kind">{{ MEDIA_KIND_LABELS[item.media_kind] }}</span>
        </div>
        <div class="media-card__body">
          <h2>{{ item.display_name }}</h2>
          <p>{{ item.description || item.original_filename }}</p>
          <dl>
            <div>
              <dt>大小</dt>
              <dd>{{ formatBytes(item.size_bytes) }}</dd>
            </div>
            <div>
              <dt>上传</dt>
              <dd>{{ formatDate(item.created_at) }}</dd>
            </div>
          </dl>
          <div class="media-card__actions">
            <a v-if="hasPreview(item)" :href="item.content_url" target="_blank" rel="noreferrer">
              查看文件
            </a>
            <button type="button" @click="openEdit(item)">编辑信息</button>
            <button type="button" @click="openLink(item)">关联分集</button>
            <button
              class="danger-text"
              type="button"
              @click="
                editing = item;
                deleteOpen = true;
              "
            >
              删除
            </button>
          </div>
        </div>
      </article>
    </div>

    <AppDialog :open="editOpen" title="编辑素材信息" @close="editOpen = false">
      <form class="studio-form" @submit.prevent="saveEdit">
        <label class="field field--full">
          <span>显示名称 *</span>
          <input v-model="editForm.display_name" required maxlength="240" />
        </label>
        <label class="field field--full">
          <span>说明</span>
          <textarea v-model="editForm.description" rows="4" maxlength="20000" />
        </label>
        <div class="form-actions form-actions--split">
          <button class="button-danger-ghost" type="button" @click="deleteOpen = true">
            删除素材
          </button>
          <div>
            <button class="button-secondary" type="button" @click="editOpen = false">取消</button>
            <button class="button-primary" type="submit" :disabled="saving">
              {{ saving ? "保存中…" : "保存" }}
            </button>
          </div>
        </div>
      </form>
    </AppDialog>

    <AppDialog :open="linkOpen" title="关联素材到分集" @close="linkOpen = false">
      <div class="studio-form">
        <label class="field field--full">
          <span>目标分集</span>
          <select v-model="linkEpisodeId">
            <option value="">请选择分集</option>
            <option v-for="episode in episodes" :key="episode.id" :value="episode.id">
              EP{{ String(episode.episode_no).padStart(2, "0") }} · {{ episode.title }}
            </option>
          </select>
        </label>
        <p class="muted-copy">
          {{ editing?.display_name }}
          将作为本集参考素材保存。若目标分集中已有同一关联，不会重复创建。
        </p>
        <div class="form-actions">
          <button class="button-secondary" type="button" @click="linkOpen = false">取消</button>
          <button
            class="button-primary"
            type="button"
            :disabled="saving || !linkEpisodeId"
            @click="linkToEpisode"
          >
            {{ saving ? "关联中…" : "确认关联" }}
          </button>
        </div>
      </div>
    </AppDialog>

    <AppDialog :open="deleteOpen" title="删除素材？" @close="deleteOpen = false">
      <div class="danger-confirm">
        <p>
          确认删除
          <strong>{{ editing?.display_name }}</strong>
          吗？文件会移入存储回收区，数据库关联同步清理。
        </p>
        <div class="form-actions">
          <button class="button-secondary" type="button" @click="deleteOpen = false">取消</button>
          <button class="button-danger" type="button" :disabled="saving" @click="deleteMedia">
            确认删除
          </button>
        </div>
      </div>
    </AppDialog>
  </section>
</template>
