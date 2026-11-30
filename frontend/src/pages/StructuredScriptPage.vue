<script setup lang="ts">
import { computed, onMounted, ref } from "vue";
import { useRoute } from "vue-router";

import ProjectTabs from "../features/studio/components/ProjectTabs.vue";
import StatePanel from "../features/studio/components/StatePanel.vue";
import StudioPageHeader from "../features/studio/components/StudioPageHeader.vue";
import { studioApi } from "../features/studio/api";
import { errorMessage, formatDate } from "../features/studio/format";
import type { Episode, Project, Script, StudioAsset } from "../features/studio/types";
import { storyApi } from "../features/story/api";
import type {
  EpisodeOutlineVersion,
  ScriptBlock,
  ScriptLine,
  ScriptScene,
  SourceAnchor,
  SourceDocument,
  SourceVersion,
  StructuredScript,
  StructuredScriptVersion,
} from "../features/story/types";

type EditableLine = Omit<ScriptLine, "id">;
type EditableBlock = Omit<ScriptBlock, "id" | "lines"> & { lines: EditableLine[] };
type EditableScene = Omit<ScriptScene, "id" | "blocks"> & {
  blocks: EditableBlock[];
  anchor_id?: string;
};

const route = useRoute();
const projectId = computed(() => String(route.params.projectId ?? ""));
const episodeId = computed(() => String(route.params.episodeId ?? ""));
const loading = ref(true);
const saving = ref(false);
const error = ref("");
const project = ref<Project | null>(null);
const episode = ref<Episode | null>(null);
const legacyScript = ref<Script | null>(null);
const characters = ref<StudioAsset[]>([]);
const sources = ref<SourceDocument[]>([]);
const sourceVersions = ref<SourceVersion[]>([]);
const anchors = ref<SourceAnchor[]>([]);
const outlineVersions = ref<EpisodeOutlineVersion[]>([]);
const structuredScript = ref<StructuredScript | null>(null);
const versions = ref<StructuredScriptVersion[]>([]);
const selectedSourceDocumentId = ref("");
const selectedSourceVersionId = ref("");
const selectedOutlineVersionId = ref("");
const scenes = ref<EditableScene[]>([]);

const currentVersion = computed(
  () =>
    versions.value.find((version) => version.id === structuredScript.value?.current_version_id) ??
    null,
);

function emptyBinding() {
  return {
    source_version_id: null,
    start_codepoint: null,
    end_codepoint: null,
    anchor_digest: null,
  };
}

function emptyLine(order: number): EditableLine {
  return {
    ...emptyBinding(),
    line_key: crypto.randomUUID(),
    line_order: order,
    line_type: "DIALOGUE",
    speaker_asset_id: characters.value[0]?.id ?? null,
    text: "",
    estimated_duration_ms: null,
  };
}

function emptyBlock(order: number): EditableBlock {
  return {
    ...emptyBinding(),
    block_key: crypto.randomUUID(),
    block_order: order,
    block_type: "DIALOGUE",
    text: "",
    lines: [emptyLine(0)],
  };
}

function emptyScene(order: number): EditableScene {
  return {
    ...emptyBinding(),
    scene_key: crypto.randomUUID(),
    scene_order: order,
    heading: order === 0 ? "内景 场景 日" : "外景 场景 夜",
    location_text: "",
    interior_exterior: order === 0 ? "INT" : "EXT",
    time_text: order === 0 ? "日" : "夜",
    blocks: [emptyBlock(0)],
  };
}

async function load() {
  loading.value = true;
  error.value = "";
  try {
    const [projectData, episodes, characterData, sourceData, structured, versionData] =
      await Promise.all([
        studioApi.getProject(projectId.value),
        studioApi.listEpisodes(projectId.value),
        studioApi.listAssets(projectId.value, "character"),
        storyApi.listSourceDocuments(projectId.value),
        storyApi.getStructuredScript(projectId.value, episodeId.value),
        storyApi.listStructuredScriptVersions(projectId.value, episodeId.value),
      ]);
    project.value = projectData;
    episode.value = episodes.items.find((item) => item.id === episodeId.value) ?? null;
    characters.value = characterData.items;
    sources.value = sourceData.items;
    structuredScript.value = structured;
    versions.value = versionData;
    if (episode.value) {
      const scripts = await studioApi.listScripts(projectId.value);
      legacyScript.value =
        scripts.items.find((script) => script.id === episode.value?.script_id) ?? null;
      outlineVersions.value = await storyApi.listEpisodeOutlineVersions(
        projectId.value,
        episodeId.value,
      );
    }
    if (sourceData.items[0]) {
      selectedSourceDocumentId.value = sourceData.items[0].id;
      await loadSourceVersions();
    }
    if (!scenes.value.length) scenes.value = [emptyScene(0), emptyScene(1)];
  } catch (cause) {
    error.value = errorMessage(cause);
  } finally {
    loading.value = false;
  }
}

async function loadSourceVersions() {
  sourceVersions.value = selectedSourceDocumentId.value
    ? await storyApi.listSourceVersions(projectId.value, selectedSourceDocumentId.value)
    : [];
  const source = sources.value.find((item) => item.id === selectedSourceDocumentId.value);
  const selected =
    sourceVersions.value.find((version) => version.id === source?.current_version_id) ??
    sourceVersions.value[0];
  selectedSourceVersionId.value = selected?.id ?? "";
  anchors.value = selected ? await storyApi.listSourceAnchors(projectId.value, selected.id) : [];
}

function applyAnchor(scene: EditableScene) {
  const anchorId = scene.anchor_id;
  const anchor = anchors.value.find((item) => item.id === anchorId);
  if (!anchor || !selectedSourceVersionId.value) {
    Object.assign(scene, emptyBinding());
    return;
  }
  scene.source_version_id = selectedSourceVersionId.value;
  scene.start_codepoint = anchor.start_codepoint;
  scene.end_codepoint = anchor.end_codepoint;
  scene.anchor_digest = anchor.anchor_digest;
}

function addScene() {
  scenes.value.push(emptyScene(scenes.value.length));
}

function removeScene(index: number) {
  scenes.value.splice(index, 1);
  scenes.value.forEach((scene, order) => (scene.scene_order = order));
}

function addBlock(scene: EditableScene) {
  scene.blocks.push(emptyBlock(scene.blocks.length));
}

function removeBlock(scene: EditableScene, index: number) {
  scene.blocks.splice(index, 1);
  scene.blocks.forEach((block, order) => (block.block_order = order));
}

function addLine(block: EditableBlock) {
  block.lines.push(emptyLine(block.lines.length));
}

function removeLine(block: EditableBlock, index: number) {
  block.lines.splice(index, 1);
  block.lines.forEach((line, order) => (line.line_order = order));
}

async function refreshStructured() {
  structuredScript.value = await storyApi.getStructuredScript(projectId.value, episodeId.value);
  versions.value = await storyApi.listStructuredScriptVersions(projectId.value, episodeId.value);
}

async function createPlainVersion() {
  if (!structuredScript.value || !legacyScript.value) {
    error.value = "当前分集没有旧文本剧本";
    return;
  }
  saving.value = true;
  error.value = "";
  try {
    await storyApi.createStructuredScriptVersion(projectId.value, episodeId.value, {
      format_tier: "PLAIN_TEXT",
      legacy_script_id: legacyScript.value.id,
      legacy_script_revision_no: legacyScript.value.current_revision,
      scenes: [],
      make_current: true,
      base_revision: structuredScript.value.revision,
      expected_current_version_id: structuredScript.value.current_version_id,
    });
    await refreshStructured();
  } catch (cause) {
    error.value = errorMessage(cause);
  } finally {
    saving.value = false;
  }
}

async function saveStructuredVersion() {
  if (!structuredScript.value) return;
  if (!scenes.value.length || scenes.value.some((scene) => !scene.heading.trim())) {
    error.value = "结构化版本至少需要一个带标题的场景";
    return;
  }
  saving.value = true;
  error.value = "";
  try {
    const payloadScenes = scenes.value.map((scene) => {
      const cleanScene = { ...scene };
      delete cleanScene.anchor_id;
      return {
        ...cleanScene,
        blocks: scene.blocks.map((block) => ({
          ...block,
          lines: block.lines.filter((line) => line.text.trim()),
        })),
      };
    });
    await storyApi.createStructuredScriptVersion(projectId.value, episodeId.value, {
      format_tier: "STRUCTURED",
      legacy_script_id: legacyScript.value?.id ?? null,
      legacy_script_revision_no: legacyScript.value?.current_revision ?? null,
      source_version_id: selectedSourceVersionId.value || null,
      outline_version_id: selectedOutlineVersionId.value || null,
      scenes: payloadScenes,
      make_current: true,
      base_revision: structuredScript.value.revision,
      expected_current_version_id: structuredScript.value.current_version_id,
    });
    await refreshStructured();
  } catch (cause) {
    error.value = errorMessage(cause);
  } finally {
    saving.value = false;
  }
}

async function activate(version: StructuredScriptVersion) {
  if (!structuredScript.value) return;
  try {
    await storyApi.activateStructuredScriptVersion(
      projectId.value,
      version.id,
      structuredScript.value.revision,
      structuredScript.value.current_version_id,
    );
    await refreshStructured();
  } catch (cause) {
    error.value = errorMessage(cause);
  }
}

function characterName(assetId: string | null) {
  return characters.value.find((item) => item.id === assetId)?.name ?? "旁白";
}

onMounted(load);
</script>

<template>
  <section>
    <div class="breadcrumb-row">
      <RouterLink :to="{ name: 'project-episodes', params: { projectId } }">← 分集管理</RouterLink>
      <ProjectTabs :project-id="projectId" />
    </div>
    <StudioPageHeader
      eyebrow="Structured script"
      title="结构化剧本"
      :description="episode ? `${episode.title} · 旧文本与不可变结构版本并行` : '读取结构化剧本'"
    >
      <template #actions>
        <RouterLink
          class="button-secondary"
          :to="{ name: 'project-episode-outline', params: { projectId, episodeId } }"
          >分集大纲</RouterLink
        >
        <RouterLink
          class="button-secondary"
          :to="{ name: 'project-scripts', params: { projectId } }"
          >旧文本剧本</RouterLink
        >
      </template>
    </StudioPageHeader>

    <div v-if="error" class="inline-alert inline-alert--error" role="alert">
      <span>{{ error }}</span><button type="button" @click="error = ''">关闭</button>
    </div>
    <StatePanel v-if="loading" kind="loading" title="正在读取结构化剧本" />
    <div v-else class="script-layout">
      <section class="story-panel">
        <header>
          <h2>结构化编辑</h2>
          <span>修订 {{ structuredScript?.revision ?? 1 }}</span>
        </header>
        <div class="source-context">
          <label
            >源文
            <select v-model="selectedSourceDocumentId" @change="loadSourceVersions">
              <option value="">不绑定源文</option>
              <option v-for="source in sources" :key="source.id" :value="source.id">
                {{ source.title }}
              </option>
            </select>
          </label>
          <label
            >大纲版本
            <select v-model="selectedOutlineVersionId">
              <option value="">不绑定大纲</option>
              <option v-for="outline in outlineVersions" :key="outline.id" :value="outline.id">
                v{{ outline.version_no }} · {{ outline.title }}
              </option>
            </select>
          </label>
        </div>
        <article v-for="(scene, sceneIndex) in scenes" :key="scene.scene_key" class="scene-card">
          <header>
            <strong>场景 {{ sceneIndex + 1 }}</strong>
            <button class="text-button" type="button" @click="removeScene(sceneIndex)">
              删除场景
            </button>
          </header>
          <div class="scene-fields">
            <label>场景标题<input v-model="scene.heading" /></label>
            <label>地点<input v-model="scene.location_text" /></label>
            <label>内外景<input v-model="scene.interior_exterior" /></label>
            <label>时间<input v-model="scene.time_text" /></label>
            <label class="wide"
              >可选源文锚点
              <select v-model="scene.anchor_id" @change="applyAnchor(scene)">
                <option value="">不绑定</option>
                <option v-for="anchor in anchors" :key="anchor.id" :value="anchor.id">
                  {{ anchor.paragraph_path }} · {{ anchor.snippet.slice(0, 32) }}
                </option>
              </select>
            </label>
          </div>
          <div
            v-for="(block, blockIndex) in scene.blocks"
            :key="block.block_key"
            class="block-card"
          >
            <header>
              <strong>Block {{ blockIndex + 1 }}</strong
              ><button class="text-button" type="button" @click="removeBlock(scene, blockIndex)">
                删除
              </button>
            </header>
            <div class="block-fields">
              <label
                >类型
                <select v-model="block.block_type">
                  <option
                    v-for="type in [
                      'ACTION',
                      'DIALOGUE',
                      'NARRATION',
                      'VOICE_OVER',
                      'TRANSITION',
                      'SFX',
                      'NOTE',
                    ]"
                    :key="type"
                    :value="type"
                  >
                    {{ type }}
                  </option>
                </select>
              </label>
              <label class="wide">块文本<textarea v-model="block.text" rows="2" /></label>
            </div>
            <div v-for="(line, lineIndex) in block.lines" :key="line.line_key" class="line-card">
              <header>
                <span>Line {{ lineIndex + 1 }}</span
                ><button class="text-button" type="button" @click="removeLine(block, lineIndex)">
                  删除
                </button>
              </header>
              <div class="line-fields">
                <label
                  >类型
                  <select v-model="line.line_type">
                    <option
                      v-for="type in ['DIALOGUE', 'ACTION', 'NARRATION', 'VOICE_OVER', 'OTHER']"
                      :key="type"
                      :value="type"
                    >
                      {{ type }}
                    </option>
                  </select>
                </label>
                <label
                  >角色
                  <select v-model="line.speaker_asset_id">
                    <option :value="null">无 / 旁白</option>
                    <option
                      v-for="character in characters"
                      :key="character.id"
                      :value="character.id"
                    >
                      {{ character.name }}
                    </option>
                  </select>
                </label>
                <label class="wide">台词 / 动作<input v-model="line.text" /></label>
                <label
                  >预计毫秒<input v-model.number="line.estimated_duration_ms" type="number" min="0"
                /></label>
              </div>
            </div>
            <button class="button-secondary small" type="button" @click="addLine(block)">
              添加 Line
            </button>
          </div>
          <button class="button-secondary small" type="button" @click="addBlock(scene)">
            添加 Block
          </button>
        </article>
        <div class="editor-actions">
          <button class="button-secondary" type="button" @click="addScene">添加 Scene</button>
          <button
            class="button-primary"
            type="button"
            :disabled="saving"
            @click="saveStructuredVersion"
          >
            保存完整结构版本
          </button>
        </div>
      </section>

      <aside class="story-panel">
        <header>
          <h2>版本与旧文本</h2>
          <span>当前版本唯一</span>
        </header>
        <button
          class="button-secondary full"
          type="button"
          :disabled="saving || !legacyScript"
          @click="createPlainVersion"
        >
          从旧文本创建 PLAIN_TEXT 版本
        </button>
        <div v-if="legacyScript" class="legacy-preview">
          <strong>旧文本 · 第 {{ legacyScript.current_revision }} 版</strong>
          <p>{{ legacyScript.content }}</p>
        </div>
        <article v-for="version in versions" :key="version.id" class="version-card">
          <div class="version-card__head">
            <strong>v{{ version.version_no }} · {{ version.format_tier }}</strong>
            <span>{{ structuredScript?.current_version_id === version.id ? "当前" : "历史" }}</span>
          </div>
          <p v-if="version.format_tier === 'STRUCTURED'">
            {{ version.scenes.length }} 场景 ·
            {{ version.scenes.reduce((sum, scene) => sum + scene.blocks.length, 0) }} Blocks ·
            {{
              version.scenes.reduce(
                (sum, scene) =>
                  sum + scene.blocks.reduce((lineSum, block) => lineSum + block.lines.length, 0),
                0,
              )
            }}
            Lines
          </p>
          <pre v-else>{{ version.plain_text || "旧文本版本" }}</pre>
          <button
            v-if="structuredScript?.current_version_id !== version.id"
            class="button-secondary"
            type="button"
            @click="activate(version)"
          >
            激活
          </button>
          <small>{{ formatDate(version.created_at) }}</small>
        </article>
        <div v-if="currentVersion?.format_tier === 'STRUCTURED'" class="current-preview">
          <h3>当前结构预览</h3>
          <div v-for="scene in currentVersion.scenes" :key="scene.id">
            <strong>{{ scene.heading }}</strong>
            <p v-for="block in scene.blocks" :key="block.id">
              <span v-for="line in block.lines" :key="line.id"
                >{{ characterName(line.speaker_asset_id) }}：{{ line.text }}</span
              >
            </p>
          </div>
        </div>
      </aside>
    </div>
  </section>
</template>

<style scoped>
.script-layout {
  display: grid;
  grid-template-columns: minmax(0, 1.35fr) minmax(320px, 0.65fr);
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
.scene-card > header,
.block-card > header,
.line-card > header,
.version-card__head {
  display: flex;
  align-items: center;
  justify-content: space-between;
  gap: 10px;
}
.story-panel h2 {
  margin: 0;
  font-size: 1rem;
}
.story-panel header {
  margin-bottom: 12px;
}
.story-panel small,
.story-panel header span {
  color: var(--color-text-tertiary);
  font-size: var(--text-xs);
}
.source-context {
  display: grid;
  grid-template-columns: 1fr 1fr;
  gap: 8px;
  margin-bottom: 12px;
}
.source-context label,
.scene-fields label,
.block-fields label,
.line-fields label {
  display: grid;
  gap: 4px;
  color: var(--color-text-secondary);
  font-size: var(--text-xs);
}
.scene-card {
  margin-top: 12px;
  padding: 14px;
  border: 1px solid var(--color-border-subtle);
  border-radius: var(--radius-md);
}
.scene-fields {
  display: grid;
  grid-template-columns: repeat(4, minmax(0, 1fr));
  gap: 8px;
}
.wide {
  grid-column: span 2;
}
.block-card {
  margin-top: 12px;
  padding: 12px;
  border-left: 2px solid var(--color-action-soft-strong);
  background: var(--color-bg-deep);
}
.block-fields,
.line-fields {
  display: grid;
  grid-template-columns: 140px minmax(0, 1fr);
  gap: 8px;
}
.line-card {
  margin-top: 8px;
  padding: 8px;
  border: 1px solid var(--color-border-subtle);
  border-radius: var(--radius-sm);
}
.editor-actions {
  display: flex;
  justify-content: space-between;
  gap: 10px;
  margin-top: 16px;
}
.small {
  min-height: 32px;
  margin-top: 8px;
}
.full {
  width: 100%;
}
.legacy-preview {
  margin: 14px 0;
  padding: 10px;
  border-radius: var(--radius-md);
  background: var(--color-bg-deep);
}
.legacy-preview p {
  max-height: 120px;
  overflow: auto;
  white-space: pre-wrap;
}
.version-card {
  display: grid;
  gap: 8px;
  padding: 12px 0;
  border-bottom: 1px solid var(--color-border-subtle);
}
.version-card pre {
  margin: 0;
  white-space: pre-wrap;
  color: var(--color-text-secondary);
}
.current-preview {
  margin-top: 14px;
}
.current-preview p {
  margin: 5px 0;
}
.current-preview span {
  display: block;
}
@media (max-width: 1000px) {
  .script-layout {
    grid-template-columns: 1fr;
  }
  .scene-fields {
    grid-template-columns: 1fr 1fr;
  }
}
@media (max-width: 600px) {
  .source-context,
  .scene-fields,
  .block-fields,
  .line-fields {
    grid-template-columns: minmax(0, 1fr);
  }

  .wide {
    grid-column: auto;
  }
}
</style>
