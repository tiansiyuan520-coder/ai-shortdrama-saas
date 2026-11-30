<script setup lang="ts">
import { computed, onMounted, ref } from "vue";
import { useRoute } from "vue-router";

import {
  UiAlert,
  UiButton,
  UiEmptyState,
  UiErrorState,
  UiLoadingState,
  UiPanel,
  UiStatusBadge,
} from "../design-system";
import {
  completenessApi,
  type ContinuityDraft,
  type ParseDraft,
  type ConversionPreview,
} from "../features/completeness/api";
import { storyApi } from "../features/story/api";
import type { StructuredScript } from "../features/story/types";
import ProjectTabs from "../features/studio/components/ProjectTabs.vue";
import StudioPageHeader from "../features/studio/components/StudioPageHeader.vue";
import { errorMessage, formatDate } from "../features/studio/format";
import { studioApi } from "../features/studio/api";
import type { Episode, ProductionType, Project } from "../features/studio/types";

const route = useRoute();
const projectId = computed(() => String(route.params.projectId ?? ""));
const loading = ref(true);
const busy = ref("");
const error = ref("");
const notice = ref("");
const episodes = ref<Episode[]>([]);
const selectedEpisodeId = ref("");
const structured = ref<StructuredScript | null>(null);
const parseDrafts = ref<ParseDraft[]>([]);
const continuityDrafts = ref<ContinuityDraft[]>([]);
const project = ref<Project | null>(null);
const targetProductionType = ref<ProductionType>("ANIME_2D");
const conversionPreview = ref<ConversionPreview | null>(null);

const selectedParse = computed(
  () =>
    parseDrafts.value.find(
      (draft) => draft.episode_id === selectedEpisodeId.value && draft.status === "DRAFT",
    ) ?? null,
);
const selectedContinuity = computed(
  () =>
    continuityDrafts.value.find(
      (draft) => draft.episode_id === selectedEpisodeId.value && draft.status === "DRAFT",
    ) ?? null,
);

async function selectEpisode() {
  structured.value = null;
  if (!selectedEpisodeId.value) return;
  structured.value = await storyApi.getStructuredScript(projectId.value, selectedEpisodeId.value);
}

async function loadPage() {
  loading.value = true;
  error.value = "";
  try {
    const [projectData, episodeData, parseData, continuityData] = await Promise.all([
      studioApi.getProject(projectId.value),
      studioApi.listEpisodes(projectId.value),
      completenessApi.listParseDrafts(projectId.value),
      completenessApi.listContinuityDrafts(projectId.value),
    ]);
    project.value = projectData;
    episodes.value = episodeData.items;
    parseDrafts.value = parseData;
    continuityDrafts.value = continuityData;
    selectedEpisodeId.value = episodes.value[0]?.id ?? "";
    await selectEpisode();
  } catch (cause) {
    error.value = errorMessage(cause);
  } finally {
    loading.value = false;
  }
}

async function previewConversion() {
  busy.value = "conversion-preview";
  error.value = "";
  try {
    conversionPreview.value = await completenessApi.previewConversion(
      projectId.value,
      targetProductionType.value,
    );
  } catch (cause) {
    error.value = errorMessage(cause);
  } finally {
    busy.value = "";
  }
}

async function applyConversion() {
  const preview = conversionPreview.value;
  if (!preview) return;
  busy.value = "conversion";
  try {
    await completenessApi.applyConversion(
      projectId.value,
      preview,
      project.value?.production_type ?? "",
    );
    project.value = await studioApi.getProject(projectId.value);
    conversionPreview.value = null;
    notice.value = "制作类型转换已审计；历史对象与稳定 ID 已保留";
  } catch (cause) {
    error.value = errorMessage(cause);
  } finally {
    busy.value = "";
  }
}

async function generateParse() {
  if (!selectedEpisodeId.value) return;
  busy.value = "parse";
  error.value = "";
  try {
    await completenessApi.generateParseDraft(projectId.value, selectedEpisodeId.value);
    parseDrafts.value = await completenessApi.listParseDrafts(projectId.value);
    notice.value = "真实模型解析草稿已生成，请校正后确认";
  } catch (cause) {
    error.value = errorMessage(cause);
  } finally {
    busy.value = "";
  }
}

async function confirmParse() {
  const draft = selectedParse.value;
  if (!draft || !structured.value) return;
  busy.value = "confirm-parse";
  try {
    await completenessApi.confirmParseDraft(
      projectId.value,
      draft.id,
      structured.value.revision,
      structured.value.current_version_id,
    );
    await Promise.all([selectEpisode(), loadDrafts()]);
    notice.value = "解析草稿已确认并写入 StructuredScript 新版本";
  } catch (cause) {
    error.value = errorMessage(cause);
  } finally {
    busy.value = "";
  }
}

async function generateContinuity() {
  if (!selectedEpisodeId.value) return;
  busy.value = "continuity";
  try {
    await completenessApi.generateContinuityDraft(projectId.value, selectedEpisodeId.value);
    continuityDrafts.value = await completenessApi.listContinuityDrafts(projectId.value);
    notice.value = "连续性扫描草稿已生成";
  } catch (cause) {
    error.value = errorMessage(cause);
  } finally {
    busy.value = "";
  }
}

async function confirmContinuity() {
  const draft = selectedContinuity.value;
  if (!draft) return;
  busy.value = "confirm-continuity";
  try {
    await completenessApi.confirmContinuityDraft(
      projectId.value,
      draft.id,
      draft.findings.map((_, index) => index),
    );
    continuityDrafts.value = await completenessApi.listContinuityDrafts(projectId.value);
    notice.value = "已确认真实 ContinuityIssue";
  } catch (cause) {
    error.value = errorMessage(cause);
  } finally {
    busy.value = "";
  }
}

async function loadDrafts() {
  [parseDrafts.value, continuityDrafts.value] = await Promise.all([
    completenessApi.listParseDrafts(projectId.value),
    completenessApi.listContinuityDrafts(projectId.value),
  ]);
}

onMounted(loadPage);
</script>

<template>
  <section class="completeness-page">
    <StudioPageHeader
      eyebrow="STORY / CONTINUITY"
      title="解析与连续性"
      description="模型只生成可校正草稿；确认后才通过 Use Case 写入结构化剧本和 ContinuityIssue。"
    >
      <template #actions>
        <ProjectTabs :project-id="projectId" />
      </template>
    </StudioPageHeader>
    <UiAlert v-if="notice" tone="success" :title="notice" closable @close="notice = ''" />
    <UiAlert
      v-if="error"
      tone="error"
      title="完整性任务失败"
      :message="error"
      closable
      @close="error = ''"
    />
    <UiLoadingState v-if="loading" label="正在读取剧本结构与扫描草稿" />
    <UiErrorState
      v-else-if="!episodes.length"
      title="没有可解析分集"
      description="先创建剧本和分集。"
    />
    <div v-else class="completeness-grid">
      <UiPanel title="解析来源" eyebrow="SCRIPT SOURCE">
        <label class="field">
          <span>分集</span>
          <select v-model="selectedEpisodeId" @change="selectEpisode">
            <option v-for="episode in episodes" :key="episode.id" :value="episode.id">
              EP{{ episode.episode_no }} · {{ episode.title }}
            </option>
          </select>
        </label>
        <p class="muted">
          当前 StructuredScript revision
          {{ structured?.revision ?? 1 }}，最多一次显示一个可确认草稿。
        </p>
        <div class="action-row">
          <UiButton :loading="busy === 'parse'" @click="generateParse"> 真实模型解析 </UiButton>
          <UiButton
            variant="secondary"
            :loading="busy === 'continuity'"
            @click="generateContinuity"
          >
            连续性扫描
          </UiButton>
        </div>
      </UiPanel>

      <UiPanel
        title="制作类型转换"
        eyebrow="CONTROLLED CONVERSION"
        :description="`当前 ${project?.production_type ?? 'UNSPECIFIED'} · ${project?.capability_status ?? 'UNAVAILABLE'}`"
      >
        <label class="field">
          <span>目标类型</span>
          <select v-model="targetProductionType">
            <option value="LIVE_ACTION">真人短剧</option>
            <option value="ANIME_2D">2D 动漫</option>
            <option value="ANIME_3D">3D 动漫（结构预研、不可生产）</option>
            <option value="MOTION_COMIC">动态漫</option>
          </select>
        </label>
        <UiButton
          variant="secondary"
          :loading="busy === 'conversion-preview'"
          @click="previewConversion"
        >
          预览转换影响
        </UiButton>
        <div v-if="conversionPreview" class="conversion-preview">
          <UiStatusBadge
            :tone="conversionPreview.blocked ? 'danger' : 'success'"
            :label="conversionPreview.blocked ? '当前不可转换' : '可受控转换'"
          />
          <p v-for="(count, key) in conversionPreview.counts" :key="key">{{ key }} · {{ count }}</p>
          <small v-for="warning in conversionPreview.warnings" :key="warning">
            {{ warning }}
          </small>
          <strong v-for="blocker in conversionPreview.blockers" :key="blocker">
            {{ blocker }}
          </strong>
          <UiButton
            v-if="!conversionPreview.blocked"
            :loading="busy === 'conversion'"
            @click="applyConversion"
          >
            确认转换并写入审计
          </UiButton>
        </div>
      </UiPanel>

      <UiPanel
        title="剧本解析草稿"
        eyebrow="PARSE DRAFT"
        description="Scene、Block、Line 与候选角色均需人工确认。"
      >
        <UiEmptyState
          v-if="!selectedParse"
          title="暂无解析草稿"
          description="选择分集后调用真实模型生成。"
        />
        <template v-else>
          <header class="draft-head">
            <UiStatusBadge tone="warning" :label="selectedParse.status" />
            <span>{{ selectedParse.model_name }}</span>
            <span>{{ selectedParse.input_tokens + selectedParse.output_tokens }} tokens</span>
          </header>
          <details class="draft-json" open>
            <summary>解析结构预览</summary>
            <pre>{{ JSON.stringify(selectedParse.payload, null, 2) }}</pre>
          </details>
          <UiButton
            :loading="busy === 'confirm-parse'"
            :disabled="!structured"
            @click="confirmParse"
          >
            确认写入 StructuredScript
          </UiButton>
        </template>
      </UiPanel>

      <UiPanel
        title="连续性扫描草稿"
        eyebrow="CONTINUITY DRAFT"
        description="模型 finding 必须有真实 Scene/Shot 证据，确认后才成为 Issue。"
      >
        <UiEmptyState
          v-if="!selectedContinuity"
          title="暂无扫描草稿"
          description="扫描会读取当前分集、场景、镜头与制作资料。"
        />
        <template v-else>
          <header class="draft-head">
            <UiStatusBadge tone="warning" :label="selectedContinuity.status" />
            <span>{{ selectedContinuity.findings.length }} findings</span>
            <span
              >{{ selectedContinuity.input_tokens + selectedContinuity.output_tokens }} tokens</span
            >
          </header>
          <article
            v-for="(finding, index) in selectedContinuity.findings"
            :key="index"
            class="finding-card"
          >
            <strong>{{ finding.issue_type }} · {{ finding.severity }}</strong>
            <p>{{ finding.description }}</p>
            <small>{{ finding.suggestion || "无修改建议" }}</small>
          </article>
          <UiButton
            v-if="selectedContinuity.findings.length"
            :loading="busy === 'confirm-continuity'"
            @click="confirmContinuity"
          >
            确认创建 ContinuityIssue
          </UiButton>
        </template>
      </UiPanel>

      <UiPanel title="处理历史" eyebrow="IMMUTABLE HISTORY">
        <div class="history-list">
          <article v-for="draft in parseDrafts" :key="draft.id">
            <strong>解析 · {{ draft.status }}</strong>
            <span>{{ formatDate(draft.created_at) }}</span>
            <small>{{ draft.model_name }}</small>
          </article>
          <article v-for="draft in continuityDrafts" :key="draft.id">
            <strong>连续性 · {{ draft.status }}</strong>
            <span>{{ formatDate(draft.created_at) }}</span>
            <small>{{ draft.findings.length }} findings</small>
          </article>
        </div>
      </UiPanel>
    </div>
  </section>
</template>

<style scoped>
.completeness-page {
  display: grid;
  gap: 18px;
}

.completeness-grid {
  display: grid;
  grid-template-columns: minmax(260px, 0.8fr) repeat(2, minmax(0, 1.1fr));
  align-items: start;
  gap: 16px;
}

.action-row,
.draft-head {
  display: flex;
  flex-wrap: wrap;
  align-items: center;
  gap: 8px;
}

.muted,
.draft-head span {
  color: var(--color-text-secondary);
  font-size: var(--text-sm);
}

.draft-json pre {
  max-height: 360px;
  overflow: auto;
  white-space: pre-wrap;
  overflow-wrap: anywhere;
  font-size: 11px;
}

.finding-card,
.history-list article,
.conversion-preview {
  display: grid;
  gap: 4px;
  padding: 10px;
  border: 1px solid var(--color-border-subtle);
  border-radius: var(--radius-md);
  background: var(--color-bg-deep);
}

.conversion-preview {
  margin-top: 10px;
}

.conversion-preview p {
  margin: 0;
  color: var(--color-text-secondary);
  font-size: var(--text-sm);
}

.conversion-preview strong {
  color: var(--color-danger-primary);
}

.finding-card p {
  margin: 0;
}

.finding-card small,
.history-list span,
.history-list small {
  color: var(--color-text-tertiary);
}

.history-list {
  display: grid;
  max-height: 500px;
  gap: 8px;
  overflow: auto;
}

@media (max-width: 1080px) {
  .completeness-grid {
    grid-template-columns: repeat(2, minmax(0, 1fr));
  }
}

@media (max-width: 720px) {
  .completeness-grid {
    grid-template-columns: minmax(0, 1fr);
  }
}
</style>
