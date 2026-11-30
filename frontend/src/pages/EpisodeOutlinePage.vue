<script setup lang="ts">
import { computed, onMounted, reactive, ref, watch } from "vue";
import { useRoute } from "vue-router";

import ProjectTabs from "../features/studio/components/ProjectTabs.vue";
import StatePanel from "../features/studio/components/StatePanel.vue";
import StudioPageHeader from "../features/studio/components/StudioPageHeader.vue";
import { studioApi } from "../features/studio/api";
import { errorMessage, formatDate } from "../features/studio/format";
import type { Episode, Project, StudioAsset } from "../features/studio/types";
import { storyApi } from "../features/story/api";
import type {
  EpisodeOutline,
  EpisodeOutlineVersion,
  SourceAnchor,
  SourceDocument,
  SourceVersion,
} from "../features/story/types";

const route = useRoute();
const projectId = computed(() => String(route.params.projectId ?? ""));
const episodeId = computed(() => String(route.params.episodeId ?? ""));
const loading = ref(true);
const saving = ref(false);
const error = ref("");
const project = ref<Project | null>(null);
const episode = ref<Episode | null>(null);
const characters = ref<StudioAsset[]>([]);
const sources = ref<SourceDocument[]>([]);
const sourceVersions = ref<SourceVersion[]>([]);
const anchors = ref<SourceAnchor[]>([]);
const outline = ref<EpisodeOutline | null>(null);
const versions = ref<EpisodeOutlineVersion[]>([]);
const selectedSourceDocumentId = ref("");
const selectedSourceVersionId = ref("");
const selectedAnchorId = ref("");

const form = reactive({
  title: "",
  hook: "",
  summary: "",
  core_event: "",
  conflict: "",
  climax: "",
  ending_hook: "",
  target_duration_seconds: 90 as number | null,
  character_asset_id: "",
  role_in_episode: "",
});

const selectedAnchor = computed(
  () => anchors.value.find((anchor) => anchor.id === selectedAnchorId.value) ?? null,
);

async function load() {
  loading.value = true;
  error.value = "";
  try {
    const [projectData, episodes, characterData, sourceData, outlineData, versionData] =
      await Promise.all([
        studioApi.getProject(projectId.value),
        studioApi.listEpisodes(projectId.value),
        studioApi.listAssets(projectId.value, "character"),
        storyApi.listSourceDocuments(projectId.value),
        storyApi.getEpisodeOutline(projectId.value, episodeId.value),
        storyApi.listEpisodeOutlineVersions(projectId.value, episodeId.value),
      ]);
    project.value = projectData;
    episode.value = episodes.items.find((item) => item.id === episodeId.value) ?? null;
    characters.value = characterData.items;
    sources.value = sourceData.items;
    outline.value = outlineData;
    versions.value = versionData;
    form.title = episode.value?.title ?? "";
    if (sourceData.items[0]) {
      selectedSourceDocumentId.value = sourceData.items[0].id;
      await loadSourceVersions();
    }
  } catch (cause) {
    error.value = errorMessage(cause);
  } finally {
    loading.value = false;
  }
}

async function loadSourceVersions() {
  anchors.value = [];
  selectedSourceVersionId.value = "";
  selectedAnchorId.value = "";
  if (!selectedSourceDocumentId.value) {
    sourceVersions.value = [];
    return;
  }
  sourceVersions.value = await storyApi.listSourceVersions(
    projectId.value,
    selectedSourceDocumentId.value,
  );
  const current = sources.value.find((source) => source.id === selectedSourceDocumentId.value);
  const selected =
    sourceVersions.value.find((version) => version.id === current?.current_version_id) ??
    sourceVersions.value[0];
  if (selected) {
    selectedSourceVersionId.value = selected.id;
    await loadAnchors();
  }
}

async function loadAnchors() {
  selectedAnchorId.value = "";
  anchors.value = selectedSourceVersionId.value
    ? await storyApi.listSourceAnchors(projectId.value, selectedSourceVersionId.value)
    : [];
}

async function saveOutline() {
  if (!outline.value || !form.title.trim()) {
    error.value = "大纲标题不能为空";
    return;
  }
  saving.value = true;
  error.value = "";
  try {
    const sourceRows =
      selectedSourceVersionId.value && selectedAnchor.value
        ? [
            {
              source_version_id: selectedSourceVersionId.value,
              start_codepoint: selectedAnchor.value.start_codepoint,
              end_codepoint: selectedAnchor.value.end_codepoint,
              anchor_digest: selectedAnchor.value.anchor_digest,
              ordinal: 0,
            },
          ]
        : [];
    await storyApi.createEpisodeOutlineVersion(projectId.value, episodeId.value, {
      title: form.title,
      hook: form.hook,
      summary: form.summary,
      core_event: form.core_event,
      conflict: form.conflict,
      climax: form.climax,
      ending_hook: form.ending_hook,
      target_duration_seconds: form.target_duration_seconds,
      characters: form.character_asset_id
        ? [
            {
              character_asset_id: form.character_asset_id,
              role_in_episode: form.role_in_episode,
              ordinal: 0,
            },
          ]
        : [],
      sources: sourceRows,
      make_current: true,
      base_revision: outline.value.revision,
      expected_current_version_id: outline.value.current_version_id,
    });
    await load();
  } catch (cause) {
    error.value = errorMessage(cause);
  } finally {
    saving.value = false;
  }
}

async function activate(version: EpisodeOutlineVersion) {
  if (!outline.value) return;
  try {
    await storyApi.activateEpisodeOutlineVersion(
      projectId.value,
      version.id,
      outline.value.revision,
      outline.value.current_version_id,
    );
    await load();
  } catch (cause) {
    error.value = errorMessage(cause);
  }
}

function characterName(assetId: string) {
  return characters.value.find((item) => item.id === assetId)?.name ?? "未知角色";
}

watch(selectedSourceDocumentId, loadSourceVersions);
watch(selectedSourceVersionId, loadAnchors);
onMounted(load);
</script>

<template>
  <section>
    <div class="breadcrumb-row">
      <RouterLink :to="{ name: 'project-episodes', params: { projectId } }">← 分集管理</RouterLink>
      <ProjectTabs :project-id="projectId" />
    </div>
    <StudioPageHeader
      eyebrow="Episode outline"
      title="分集大纲"
      :description="episode ? `${episode.title} · 独立版本与源文区间` : '读取分集大纲'"
    >
      <template #actions>
        <RouterLink
          class="button-secondary"
          :to="{ name: 'project-episode-script', params: { projectId, episodeId } }"
        >
          结构化剧本
        </RouterLink>
      </template>
    </StudioPageHeader>

    <div v-if="error" class="inline-alert inline-alert--error" role="alert">
      <span>{{ error }}</span><button type="button" @click="error = ''">关闭</button>
    </div>
    <StatePanel v-if="loading" kind="loading" title="正在读取分集大纲" />
    <div v-else class="outline-layout">
      <section class="story-panel">
        <header>
          <h2>保存新版本</h2>
          <span>当前修订 {{ outline?.revision ?? 1 }}</span>
        </header>
        <form class="studio-form" @submit.prevent="saveOutline">
          <label class="field field--full"><span>标题 *</span><input v-model="form.title" /></label>
          <label class="field field--full"
            ><span>开篇钩子</span><textarea v-model="form.hook" rows="2" />
          </label>
          <label class="field field--full"
            ><span>本集摘要</span><textarea v-model="form.summary" rows="4" />
          </label>
          <label class="field"
            ><span>核心事件</span><textarea v-model="form.core_event" rows="3" />
          </label>
          <label class="field"
            ><span>核心冲突</span><textarea v-model="form.conflict" rows="3" />
          </label>
          <label class="field"><span>高潮</span><textarea v-model="form.climax" rows="3" /></label>
          <label class="field"
            ><span>结尾钩子</span><textarea v-model="form.ending_hook" rows="3" />
          </label>
          <label class="field"
            ><span>目标时长（秒）</span
            ><input v-model.number="form.target_duration_seconds" type="number" min="1"
          /></label>
          <label class="field"
            ><span>出场角色</span>
            <select v-model="form.character_asset_id">
              <option value="">不指定</option>
              <option v-for="character in characters" :key="character.id" :value="character.id">
                {{ character.name }}
              </option>
            </select>
          </label>
          <label class="field"><span>角色作用</span><input v-model="form.role_in_episode" /></label>
          <label class="field"
            ><span>源文</span>
            <select v-model="selectedSourceDocumentId">
              <option value="">不绑定源文</option>
              <option v-for="source in sources" :key="source.id" :value="source.id">
                {{ source.title }}
              </option>
            </select>
          </label>
          <label class="field"
            ><span>源文版本</span>
            <select v-model="selectedSourceVersionId" :disabled="!sourceVersions.length">
              <option value="">不绑定版本</option>
              <option v-for="version in sourceVersions" :key="version.id" :value="version.id">
                v{{ version.version_no }}
              </option>
            </select>
          </label>
          <label class="field field--full"
            ><span>段落锚点</span>
            <select v-model="selectedAnchorId" :disabled="!anchors.length">
              <option value="">不绑定区间</option>
              <option v-for="anchor in anchors" :key="anchor.id" :value="anchor.id">
                {{ anchor.paragraph_path }} · {{ anchor.start_codepoint }}–{{
                  anchor.end_codepoint
                }}
                · {{ anchor.snippet.slice(0, 28) }}
              </option>
            </select>
          </label>
          <div class="form-actions">
            <button class="button-primary" type="submit" :disabled="saving">
              保存新版本并激活
            </button>
          </div>
        </form>
      </section>

      <section class="story-panel">
        <header>
          <h2>版本历史</h2>
          <span>{{ versions.length }} 个版本</span>
        </header>
        <article v-for="version in versions" :key="version.id" class="version-card">
          <div class="version-card__head">
            <strong>v{{ version.version_no }} · {{ version.title }}</strong>
            <span>{{ outline?.current_version_id === version.id ? "当前" : "历史" }}</span>
          </div>
          <p>{{ version.summary || version.core_event || "尚未填写摘要" }}</p>
          <div class="source-chips">
            <span v-for="character in version.characters" :key="character.character_asset_id">
              {{ characterName(character.character_asset_id) }} · {{ character.role_in_episode }}
            </span>
            <span
              v-for="source in version.sources"
              :key="`${source.ordinal}-${source.start_codepoint}`"
            >
              源文区间 {{ source.start_codepoint }}–{{ source.end_codepoint }}
            </span>
          </div>
          <button
            v-if="outline?.current_version_id !== version.id"
            class="button-secondary"
            type="button"
            @click="activate(version)"
          >
            激活
          </button>
          <small>{{ formatDate(version.created_at) }}</small>
        </article>
        <div v-if="!versions.length" class="empty-copy">这集还没有大纲版本。</div>
      </section>
    </div>
  </section>
</template>

<style scoped>
.outline-layout {
  display: grid;
  grid-template-columns: minmax(0, 1.2fr) minmax(300px, 0.8fr);
  gap: 16px;
}
.story-panel {
  min-width: 0;
  padding: 18px;
  border: 1px solid var(--color-border-subtle);
  border-radius: var(--radius-lg);
  background: var(--color-surface-raised);
}
.story-panel > header,
.version-card__head {
  display: flex;
  justify-content: space-between;
  gap: 10px;
}
.story-panel h2 {
  margin: 0;
  font-size: 1rem;
}
.story-panel header {
  margin-bottom: 14px;
}
.story-panel small,
.story-panel header span {
  color: var(--color-text-tertiary);
  font-size: var(--text-xs);
}
.version-card {
  display: grid;
  gap: 8px;
  padding: 12px 0;
  border-bottom: 1px solid var(--color-border-subtle);
}
.version-card p {
  margin: 0;
}
.source-chips {
  display: flex;
  gap: 6px;
  flex-wrap: wrap;
}
.source-chips span {
  padding: 3px 8px;
  border-radius: var(--radius-full);
  color: var(--color-text-secondary);
  background: var(--color-bg-deep);
  font-size: var(--text-xs);
}
.empty-copy {
  color: var(--color-text-tertiary);
}
@media (max-width: 900px) {
  .outline-layout {
    grid-template-columns: 1fr;
  }
}
</style>
