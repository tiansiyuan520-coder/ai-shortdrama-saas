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
  ScriptVersionDiff,
  SourceAnchor,
  SourceDocument,
  SourceVersion,
  StructuredScript,
  StructuredScriptRewriteDraft,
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
const diffFromVersionId = ref("");
const diffToVersionId = ref("");
const scriptDiff = ref<ScriptVersionDiff | null>(null);
const diffLoading = ref(false);
const rewriteDrafts = ref<StructuredScriptRewriteDraft[]>([]);
const rewriteTargetType = ref<"SCENE" | "CHARACTER" | "DIALOGUE">("DIALOGUE");
const rewriteTargetId = ref("");
const rewriteInstruction = ref("");
const rewriteBusy = ref(false);

const currentVersion = computed(
  () =>
    versions.value.find((version) => version.id === structuredScript.value?.current_version_id) ??
    null,
);
const rewriteSceneTargets = computed(() => currentVersion.value?.scenes ?? []);
const rewriteCharacterTargets = computed(() => {
  const used = new Set<string>();
  for (const scene of currentVersion.value?.scenes ?? []) {
    for (const block of scene.blocks) {
      for (const line of block.lines) {
        if (line.speaker_asset_id) used.add(line.speaker_asset_id);
      }
    }
  }
  return characters.value.filter((character) => used.has(character.id));
});
const rewriteDialogueTargets = computed(() =>
  (currentVersion.value?.scenes ?? []).flatMap((scene) =>
    scene.blocks.flatMap((block) =>
      block.lines
        .filter((line) => ["DIALOGUE", "VOICE_OVER"].includes(line.line_type))
        .map((line) => ({
          id: line.id,
          label: `${scene.heading} · ${characterName(line.speaker_asset_id)}：${line.text}`,
        })),
    ),
  ),
);
const selectedRewriteDraft = computed(
  () => rewriteDrafts.value.find((draft) => draft.status === "DRAFT") ?? null,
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
    const [projectData, episodes, characterData, sourceData, structured, versionData, rewriteData] =
      await Promise.all([
        studioApi.getProject(projectId.value),
        studioApi.listEpisodes(projectId.value),
        studioApi.listAssets(projectId.value, "character"),
        storyApi.listSourceDocuments(projectId.value),
        storyApi.getStructuredScript(projectId.value, episodeId.value),
        storyApi.listStructuredScriptVersions(projectId.value, episodeId.value),
        storyApi.listStructuredScriptRewriteDrafts(projectId.value, episodeId.value),
      ]);
    project.value = projectData;
    episode.value = episodes.items.find((item) => item.id === episodeId.value) ?? null;
    characters.value = characterData.items;
    sources.value = sourceData.items;
    structuredScript.value = structured;
    versions.value = versionData;
    rewriteDrafts.value = rewriteData;
    diffFromVersionId.value = versionData[1]?.id ?? versionData[0]?.id ?? "";
    diffToVersionId.value = structured.current_version_id ?? versionData[0]?.id ?? "";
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
    resetRewriteTarget();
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
  rewriteDrafts.value = await storyApi.listStructuredScriptRewriteDrafts(
    projectId.value,
    episodeId.value,
  );
  diffFromVersionId.value = versions.value[1]?.id ?? versions.value[0]?.id ?? "";
  diffToVersionId.value = structuredScript.value.current_version_id ?? versions.value[0]?.id ?? "";
  scriptDiff.value = null;
}

function resetRewriteTarget() {
  if (rewriteTargetType.value === "SCENE") {
    rewriteTargetId.value = rewriteSceneTargets.value[0]?.id ?? "";
  } else if (rewriteTargetType.value === "CHARACTER") {
    rewriteTargetId.value = rewriteCharacterTargets.value[0]?.id ?? "";
  } else {
    rewriteTargetId.value = rewriteDialogueTargets.value[0]?.id ?? "";
  }
}

async function generateRewrite() {
  if (!currentVersion.value || !rewriteTargetId.value || !rewriteInstruction.value.trim()) {
    error.value = "请选择当前版本中的有效目标并填写重写要求";
    return;
  }
  rewriteBusy.value = true;
  error.value = "";
  try {
    await storyApi.generateStructuredScriptRewriteDraft(projectId.value, {
      source_version_id: currentVersion.value.id,
      target_type: rewriteTargetType.value,
      target_id: rewriteTargetId.value,
      instruction: rewriteInstruction.value,
    });
    rewriteDrafts.value = await storyApi.listStructuredScriptRewriteDrafts(
      projectId.value,
      episodeId.value,
    );
  } catch (cause) {
    error.value = errorMessage(cause);
  } finally {
    rewriteBusy.value = false;
  }
}

async function confirmRewrite() {
  const draft = selectedRewriteDraft.value;
  if (!draft || !structuredScript.value) return;
  rewriteBusy.value = true;
  error.value = "";
  try {
    await storyApi.confirmStructuredScriptRewriteDraft(
      projectId.value,
      draft.id,
      structuredScript.value.revision,
      structuredScript.value.current_version_id,
    );
    await refreshStructured();
    rewriteInstruction.value = "";
    resetRewriteTarget();
  } catch (cause) {
    error.value = errorMessage(cause);
  } finally {
    rewriteBusy.value = false;
  }
}

async function loadDiff() {
  if (!diffFromVersionId.value || !diffToVersionId.value) {
    error.value = "至少需要两个剧本版本才能比较";
    return;
  }
  if (diffFromVersionId.value === diffToVersionId.value) {
    error.value = "请选择两个不同版本";
    return;
  }
  diffLoading.value = true;
  error.value = "";
  try {
    scriptDiff.value = await storyApi.diffStructuredScriptVersions(
      projectId.value,
      diffFromVersionId.value,
      diffToVersionId.value,
    );
  } catch (cause) {
    error.value = errorMessage(cause);
  } finally {
    diffLoading.value = false;
  }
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
        <div class="diff-controls">
          <label
            >基准版本
            <select v-model="diffFromVersionId">
              <option v-for="version in versions" :key="version.id" :value="version.id">
                v{{ version.version_no }} · {{ version.format_tier }}
              </option>
            </select>
          </label>
          <label
            >目标版本
            <select v-model="diffToVersionId">
              <option v-for="version in versions" :key="version.id" :value="version.id">
                v{{ version.version_no }} · {{ version.format_tier }}
              </option>
            </select>
          </label>
          <button
            class="button-secondary"
            type="button"
            :disabled="diffLoading || versions.length < 2"
            @click="loadDiff"
          >
            {{ diffLoading ? "正在比较" : "查看版本差异" }}
          </button>
        </div>
        <div v-if="scriptDiff" class="script-diff">
          <header>
            <strong>版本差异</strong>
            <span>+{{ scriptDiff.added_lines }} / -{{ scriptDiff.removed_lines }}</span>
          </header>
          <pre>{{ scriptDiff.unified_diff || "两个版本内容一致" }}</pre>
          <small class="impact-summary">
            受影响 · Shot {{ scriptDiff.impact.shots }} · Prompt {{ scriptDiff.impact.prompts }} ·
            Artifact {{ scriptDiff.impact.artifacts }} · 下游
            {{ scriptDiff.impact.downstream_artifacts }}
          </small>
        </div>
        <section class="rewrite-panel">
          <header>
            <strong>局部重写草稿</strong>
            <span>仅当前版本 · 人工确认后生成新版本</span>
          </header>
          <div class="rewrite-controls">
            <label
              >目标类型
              <select v-model="rewriteTargetType" @change="resetRewriteTarget">
                <option value="DIALOGUE">指定对白</option>
                <option value="CHARACTER">指定角色</option>
                <option value="SCENE">指定 Scene</option>
              </select>
            </label>
            <label
              >目标
              <select v-model="rewriteTargetId">
                <template v-if="rewriteTargetType === 'SCENE'">
                  <option v-for="scene in rewriteSceneTargets" :key="scene.id" :value="scene.id">
                    {{ scene.heading }}
                  </option>
                </template>
                <template v-else-if="rewriteTargetType === 'CHARACTER'">
                  <option
                    v-for="character in rewriteCharacterTargets"
                    :key="character.id"
                    :value="character.id"
                  >
                    {{ character.name }}
                  </option>
                </template>
                <template v-else>
                  <option v-for="line in rewriteDialogueTargets" :key="line.id" :value="line.id">
                    {{ line.label }}
                  </option>
                </template>
              </select>
            </label>
            <label class="wide"
              >重写要求
              <textarea
                v-model="rewriteInstruction"
                rows="3"
                maxlength="20000"
                placeholder="例如：让这句对白更克制，保留原事实与人物关系"
              />
            </label>
            <button
              class="button-secondary"
              type="button"
              :disabled="
                rewriteBusy ||
                !currentVersion ||
                currentVersion.format_tier !== 'STRUCTURED' ||
                !rewriteTargetId ||
                !rewriteInstruction.trim()
              "
              @click="generateRewrite"
            >
              {{ rewriteBusy ? "正在生成" : "生成局部重写草稿" }}
            </button>
          </div>
          <article v-if="selectedRewriteDraft" class="rewrite-draft">
            <header>
              <strong>{{ selectedRewriteDraft.target_type }} 重写草稿</strong>
              <span>{{ selectedRewriteDraft.model_name }}</span>
            </header>
            <p>{{ selectedRewriteDraft.summary }}</p>
            <p v-if="selectedRewriteDraft.scene_heading" class="scene-heading-change">
              场景标题 → {{ selectedRewriteDraft.scene_heading }}
            </p>
            <div
              v-for="patch in selectedRewriteDraft.patches"
              :key="patch.target_line_id"
              class="patch-card"
            >
              <span>原文：{{ patch.original_text }}</span>
              <span>建议：{{ patch.proposed_text }}</span>
            </div>
            <small class="impact-summary">
              草稿影响 · Shot {{ selectedRewriteDraft.impact.shots }} · Prompt
              {{ selectedRewriteDraft.impact.prompts }} · Artifact
              {{ selectedRewriteDraft.impact.artifacts }} · 下游
              {{ selectedRewriteDraft.impact.downstream_artifacts }}
            </small>
            <button
              class="button-primary"
              type="button"
              :disabled="rewriteBusy"
              @click="confirmRewrite"
            >
              人工确认并生成新版本
            </button>
          </article>
          <p v-else class="rewrite-empty">尚无待确认草稿；确认前不会写入正式版本。</p>
        </section>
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
.diff-controls {
  display: grid;
  grid-template-columns: 1fr 1fr;
  gap: 8px;
  margin-bottom: 12px;
}
.diff-controls label {
  display: grid;
  gap: 4px;
  color: var(--color-text-secondary);
  font-size: var(--text-xs);
}
.diff-controls button {
  grid-column: 1 / -1;
}
.script-diff {
  display: grid;
  gap: 8px;
  margin-bottom: 12px;
  padding: 10px;
  border: 1px solid var(--color-border-subtle);
  border-radius: var(--radius-md);
  background: var(--color-bg-deep);
}
.script-diff header {
  display: flex;
  justify-content: space-between;
  gap: 8px;
}
.script-diff pre {
  max-height: 320px;
  margin: 0;
  overflow: auto;
  white-space: pre-wrap;
  overflow-wrap: anywhere;
  color: var(--color-text-secondary);
  font-size: 0.75rem;
}
.impact-summary {
  color: var(--color-text-tertiary);
  font-size: var(--text-xs);
}
.rewrite-panel {
  display: grid;
  min-width: 0;
  gap: 10px;
  margin-bottom: 14px;
  padding: 12px;
  border: 1px solid var(--color-border-subtle);
  border-radius: var(--radius-md);
  background: var(--color-bg-deep);
}
.rewrite-panel > header,
.rewrite-draft > header {
  display: flex;
  align-items: center;
  justify-content: space-between;
  gap: 8px;
}
.rewrite-controls {
  display: grid;
  min-width: 0;
  grid-template-columns: minmax(100px, 0.6fr) minmax(0, 1.4fr);
  gap: 8px;
}
.rewrite-controls label {
  display: grid;
  min-width: 0;
  gap: 4px;
  color: var(--color-text-secondary);
  font-size: var(--text-xs);
}
.rewrite-controls select,
.rewrite-controls textarea {
  width: 100%;
  min-width: 0;
  max-width: 100%;
  box-sizing: border-box;
}
.rewrite-controls .wide {
  grid-column: 1 / -1;
}
.rewrite-controls button {
  grid-column: 1 / -1;
}
.rewrite-draft {
  display: grid;
  gap: 8px;
  padding: 10px;
  border: 1px solid var(--color-border-subtle);
  border-radius: var(--radius-sm);
}
.rewrite-draft p,
.rewrite-draft span {
  margin: 0;
  white-space: pre-wrap;
  overflow-wrap: anywhere;
}
.patch-card {
  display: grid;
  gap: 3px;
  padding: 8px;
  border-left: 2px solid var(--color-action-soft-strong);
  background: var(--color-surface-raised);
}
.patch-card span:first-child {
  color: var(--color-text-tertiary);
}
.scene-heading-change {
  color: var(--color-action-soft-strong);
}
.rewrite-empty {
  margin: 0;
  color: var(--color-text-tertiary);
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
  .line-fields,
  .diff-controls,
  .rewrite-controls {
    grid-template-columns: minmax(0, 1fr);
  }

  .wide {
    grid-column: auto;
  }
}
</style>
