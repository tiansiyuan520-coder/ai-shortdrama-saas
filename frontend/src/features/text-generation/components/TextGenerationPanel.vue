<script setup lang="ts">
import { computed, onMounted, ref, watch } from "vue";

import { UiAlert, UiButton, UiEmptyState, UiStatusBadge, UiTextarea } from "../../../design-system";
import { ApiError } from "../../../shared/api/client";
import { textGenerationApi } from "../api";
import {
  isDraftEditable,
  parseEditedPayload,
  payloadToPreview,
  payloadToText,
  previewBadge,
  resolveTargetIdForStage,
  summarizeDraft,
  taskOptionsForStage,
} from "../model";
import {
  TEXT_GENERATION_ACCEPT_MODE_LABELS,
  TEXT_GENERATION_TASK_LABELS,
  type TextGenerationCapability,
  type TextGenerationDraft,
  type TextGenerationQuality,
  type TextGenerationTargetType,
  type TextGenerationTaskType,
} from "../types";

const props = withDefaults(
  defineProps<{
    projectId: string;
    stageKey: string;
    targetType: TextGenerationTargetType;
    targetId: string | null;
    targetLabel: string;
    sourceVersionId?: string | null;
    disabled?: boolean;
  }>(),
  { sourceVersionId: null, disabled: false },
);

const emit = defineEmits<{
  accepted: [{ draft: TextGenerationDraft; acceptedVersionId: string | null }];
}>();

const capability = ref<TextGenerationCapability | null>(null);
const capabilityError = ref("");
const capabilityLoading = ref(false);
const drafts = ref<TextGenerationDraft[]>([]);
const draftsError = ref("");
const draftsLoading = ref(false);
const activeDraftId = ref<string | null>(null);
const activeDraft = ref<TextGenerationDraft | null>(null);

const taskType = ref<TextGenerationTaskType | null>(null);
const quality = ref<TextGenerationQuality>("FAST");
const goal = ref("");
const idempotencyKey = ref("");
const generating = ref(false);
const generateError = ref("");
const generateNotice = ref("");
const paramsOpen = ref(false);
const editOpen = ref(false);
const editText = ref("");
const editNote = ref("");
const editError = ref("");
const editing = ref(false);
const editTitle = ref("");
const editSummary = ref("");
const editContent = ref("");
const accepting = ref(false);
const rejecting = ref(false);
const decisionError = ref("");
const decisionNotice = ref("");
const regenerating = ref(false);
const regeneratingNote = ref("");

const taskOptions = computed(() => {
  const options = taskOptionsForStage(props.stageKey);
  if (!capability.value) return options;
  const supported = new Set(capability.value.supported_task_types);
  return options.filter((option) => supported.has(option.taskType));
});
const resolvedTarget = computed(() => {
  const option = taskOptions.value.find((item) => item.taskType === taskType.value);
  if (!option) return null;
  return resolveTargetIdForStage(
    { targetType: props.targetType, targetId: props.targetId },
    props.projectId,
  );
});
const targetProblem = computed(() => {
  if (!taskType.value) return "请选择要生成的内容类型";
  if (!resolvedTarget.value) return "当前阶段还没有可用的真实业务对象，请先建立资料";
  return "";
});
const available = computed(() => capability.value?.available === true);
const costNote = computed(() => capability.value?.cost.note ?? "费用状态未读取");
const qualityOptions = computed(() => capability.value?.task_profiles ?? []);
const estimatedSeconds = computed(() =>
  quality.value === "DEEP" ? "约 30–90 秒，取决于服务端模型" : "约 10–40 秒，取决于服务端模型",
);
const canGenerate = computed(
  () =>
    available.value &&
    !generating.value &&
    !props.disabled &&
    !targetProblem.value &&
    goal.value.trim().length > 0,
);
const activeEditable = computed(() => isDraftEditable(activeDraft.value));
const isScriptDraft = computed(() => activeDraft.value?.task_type === "SCRIPT_DRAFT");
const activePreview = computed(() =>
  activeDraft.value ? payloadToPreview(activeDraft.value.revision.structured_payload) : "",
);
const activeMeta = computed(() =>
  activeDraft.value ? previewBadge(activeDraft.value.revision) : null,
);
const draftCards = computed(() =>
  drafts.value.map((draft) => ({
    draft,
    summary: summarizeDraft(draft, TEXT_GENERATION_TASK_LABELS[draft.task_type]),
  })),
);
function errorText(cause: unknown): string {
  if (cause instanceof ApiError) {
    return cause.requestId ? `${cause.message}（请求 ${cause.requestId}）` : cause.message;
  }
  return cause instanceof Error ? cause.message : "未知错误";
}

function resetTransient() {
  generateError.value = "";
  generateNotice.value = "";
  decisionError.value = "";
  decisionNotice.value = "";
}

async function loadCapability() {
  capabilityLoading.value = true;
  capabilityError.value = "";
  try {
    capability.value = await textGenerationApi.capability(props.projectId);
    if (!qualityOptions.value.some((item) => item.quality === quality.value)) {
      quality.value = (qualityOptions.value[0]?.quality as TextGenerationQuality) ?? "FAST";
    }
  } catch (cause) {
    capabilityError.value = errorText(cause);
  } finally {
    capabilityLoading.value = false;
  }
}

async function loadDrafts() {
  draftsLoading.value = true;
  draftsError.value = "";
  try {
    const result = await textGenerationApi.listDrafts(props.projectId, props.targetId ?? undefined);
    drafts.value = result.items;
    const revisitable = result.items.find((item) => item.status !== "REJECTED") ?? result.items[0];
    if (revisitable) {
      await openDraft(revisitable.id, false);
    } else {
      activeDraft.value = null;
      activeDraftId.value = null;
    }
  } catch (cause) {
    draftsError.value = errorText(cause);
  } finally {
    draftsLoading.value = false;
  }
}

async function openDraft(draftId: string, resetMessages = true) {
  if (resetMessages) resetTransient();
  try {
    const draft = await textGenerationApi.getDraft(props.projectId, draftId);
    activeDraft.value = draft;
    activeDraftId.value = draft.id;
    if (!resetMessages && !taskType.value) {
      taskType.value = draft.task_type;
    }
    editOpen.value = false;
    editText.value = "";
    editError.value = "";
  } catch (cause) {
    draftsError.value = errorText(cause);
  }
}

function syncDefaultTask() {
  if (!taskOptions.value.length) {
    taskType.value = null;
    return;
  }
  if (!taskOptions.value.some((item) => item.taskType === taskType.value)) {
    taskType.value = taskOptions.value[0]?.taskType ?? null;
  }
}

async function generate() {
  if (!canGenerate.value || !taskType.value || !resolvedTarget.value) return;
  resetTransient();
  generating.value = true;
  idempotencyKey.value = idempotencyKey.value || textGenerationApi.newIdempotencyKey();
  try {
    const draft = await textGenerationApi.generate(
      props.projectId,
      {
        taskType: taskType.value,
        targetType: resolvedTarget.value.targetType,
        targetId: resolvedTarget.value.targetId,
        goal: goal.value.trim(),
        quality: quality.value,
        sourceVersionId: props.sourceVersionId ?? null,
      },
      idempotencyKey.value,
    );
    idempotencyKey.value = "";
    activeDraft.value = draft;
    activeDraftId.value = draft.id;
    generateNotice.value = "候选草稿已保存，刷新后仍可恢复。";
    await loadDrafts();
    await openDraft(draft.id, false);
  } catch (cause) {
    generateError.value = errorText(cause);
  } finally {
    generating.value = false;
  }
}

async function regenerate() {
  if (!activeDraft.value || props.disabled) return;
  resetTransient();
  regenerating.value = true;
  regeneratingNote.value = "正在请求服务端重新生成为新的候选修订…";
  try {
    const draft = await textGenerationApi.regenerate(props.projectId, activeDraft.value.id, {
      quality: quality.value,
    });
    activeDraft.value = draft;
    regeneratingNote.value = `已生成第 ${draft.current_revision_no} 版候选。`;
    await loadDrafts();
    await openDraft(draft.id, false);
  } catch (cause) {
    regeneratingNote.value = "";
    generateError.value = errorText(cause);
  } finally {
    regenerating.value = false;
  }
}

function startEdit() {
  if (!activeDraft.value) return;
  const payload = activeDraft.value.revision.structured_payload;
  if (activeDraft.value.task_type === "SCRIPT_DRAFT") {
    editTitle.value = String(payload.title ?? "");
    editSummary.value = String(payload.summary ?? "");
    editContent.value = String(payload.content ?? "");
  } else {
    editText.value = payloadToText(payload);
  }
  editNote.value = "";
  editError.value = "";
  editOpen.value = true;
}

async function submitEdit() {
  if (!activeDraft.value) return;
  editError.value = "";
  let parsed: Record<string, unknown>;
  if (isScriptDraft.value) {
    parsed = {
      ...activeDraft.value.revision.structured_payload,
      title: editTitle.value,
      summary: editSummary.value,
      content: editContent.value,
    };
  } else {
    try {
      parsed = parseEditedPayload(editText.value);
    } catch {
      editError.value = "修改内容不是有效 JSON 对象，请检查括号、引号和逗号。";
      return;
    }
  }
  editing.value = true;
  try {
    const draft = await textGenerationApi.revise(
      props.projectId,
      activeDraft.value.id,
      parsed,
      editNote.value,
    );
    activeDraft.value = draft;
    editOpen.value = false;
    const notice = `已保存为第 ${draft.current_revision_no} 版，可与上一版对比。`;
    await loadDrafts();
    await openDraft(draft.id, false);
    decisionNotice.value = notice;
  } catch (cause) {
    editError.value = errorText(cause);
  } finally {
    editing.value = false;
  }
}

async function accept() {
  if (!activeDraft.value) return;
  resetTransient();
  accepting.value = true;
  try {
    const result = await textGenerationApi.accept(
      props.projectId,
      activeDraft.value.id,
      activeDraft.value.current_revision_no,
    );
    const notice = result.already_applied
      ? `该草稿已接受，正式版本 ${result.accepted_version_id ?? ""} 未重复创建。`
      : `已接受为${TEXT_GENERATION_ACCEPT_MODE_LABELS[result.accepted_version_type ?? ""] ?? "正式版本"}。`;
    const acceptedId = activeDraft.value.id;
    await loadDrafts();
    await openDraft(acceptedId, false);
    decisionNotice.value = notice;
    emit("accepted", { draft: activeDraft.value, acceptedVersionId: result.accepted_version_id });
  } catch (cause) {
    decisionError.value = errorText(cause);
  } finally {
    accepting.value = false;
  }
}

async function reject() {
  if (!activeDraft.value) return;
  resetTransient();
  rejecting.value = true;
  try {
    await textGenerationApi.reject(props.projectId, activeDraft.value.id, "用户放弃候选");
    const notice = "候选已放弃，不会产生正式业务版本。";
    const rejectedId = activeDraft.value.id;
    await loadDrafts();
    await openDraft(rejectedId, false);
    decisionNotice.value = notice;
  } catch (cause) {
    decisionError.value = errorText(cause);
  } finally {
    rejecting.value = false;
  }
}

watch(
  () => [props.stageKey, props.targetId],
  () => {
    syncDefaultTask();
    void loadDrafts();
  },
);

onMounted(async () => {
  await loadCapability();
  syncDefaultTask();
  await loadDrafts();
});
</script>
<template>
  <section class="text-generation" aria-labelledby="text-generation-title">
    <header class="text-generation__header">
      <div>
        <p class="eyebrow">TEXT GENERATION</p>
        <h2 id="text-generation-title">AI 生成</h2>
        <p class="text-generation__target">
          当前上下文：<strong>{{ targetLabel }}</strong>
          <span v-if="resolvedTarget"> · {{ resolvedTarget.targetType }}</span>
        </p>
      </div>
      <UiStatusBadge
        :tone="available ? 'success' : 'warning'"
        :label="
          capabilityLoading ? '读取模型状态' : available ? '服务端文本模型可用' : '文本模型不可用'
        "
      />
    </header>

    <UiAlert
      v-if="capabilityError"
      tone="error"
      title="无法读取文本生成能力"
      :message="capabilityError"
    />
    <UiAlert
      v-else-if="capability && !capability.available"
      tone="warning"
      title="当前不可生成"
      :message="capability.unavailable_reason ?? '服务端未配置可用文本模型'"
    />

    <div class="text-generation__cost" :data-status="capability?.cost.status ?? 'UNKNOWN'">
      <span>{{ costNote }}</span>
      <span>预计耗时 · {{ estimatedSeconds }}</span>
    </div>

    <div class="text-generation__form">
      <label class="field">
        <span>生成内容</span>
        <select v-model="taskType" :disabled="generating || disabled">
          <option v-for="option in taskOptions" :key="option.taskType" :value="option.taskType">
            {{ option.label }}
          </option>
        </select>
      </label>

      <UiTextarea
        v-model="goal"
        label="这次希望达成什么"
        :rows="4"
        :max-length="20000"
        placeholder="例如：把旧城区拆迁案与失联初恋整理成第一集的故事方向，突出职业底线与私人情感的冲突。"
        :disabled="generating || disabled"
        hint="只提交生成目标与真实业务对象；模型、Provider、密钥由服务端解析。"
      />

      <details class="params" :open="paramsOpen" @toggle="paramsOpen = !paramsOpen">
        <summary>生成参数摘要</summary>
        <div class="params__grid">
          <label class="field">
            <span>任务质量</span>
            <select v-model="quality" :disabled="generating || disabled">
              <option v-for="profile in qualityOptions" :key="profile.key" :value="profile.quality">
                {{ profile.label }}
              </option>
            </select>
          </label>
          <div class="params__note">
            <span>目标对象</span>
            <strong>{{
              resolvedTarget
                ? `${resolvedTarget.targetType} · ${resolvedTarget.targetId.slice(0, 8)}…`
                : "不可用"
            }}</strong>
          </div>
          <div class="params__note">
            <span>自动模型</span>
            <strong>{{ capability?.auto_model ? "服务端自动选择" : "未启用" }}</strong>
          </div>
        </div>
        <p v-for="profile in qualityOptions" :key="`${profile.key}-desc`" class="params__desc">
          {{ profile.label }}：{{ profile.description }}
        </p>
      </details>

      <UiAlert v-if="targetProblem" tone="warning" :message="targetProblem" />

      <div class="text-generation__actions">
        <UiButton :loading="generating" :disabled="!canGenerate" @click="generate">
          {{ generating ? "正在生成候选…" : "生成候选草稿" }}
        </UiButton>
        <span class="text-generation__status" role="status" aria-live="polite">
          {{
            generating
              ? "已提交服务端，等待结构化结果…"
              : "生成结果只作为候选，接受后才创建正式版本。"
          }}
        </span>
      </div>
      <UiAlert v-if="generateError" tone="error" title="生成失败" :message="generateError" />
      <UiAlert v-if="generateNotice" tone="success" :message="generateNotice" />
    </div>

    <div class="text-generation__body">
      <aside class="draft-list" aria-label="候选草稿列表">
        <header>
          <h3>候选草稿</h3>
          <UiButton size="sm" variant="ghost" :disabled="draftsLoading" @click="loadDrafts">
            {{ draftsLoading ? "刷新中" : "刷新" }}
          </UiButton>
        </header>
        <UiAlert v-if="draftsError" tone="error" :message="draftsError" />
        <UiEmptyState
          v-if="!draftCards.length && !draftsLoading"
          title="还没有候选草稿"
          description="填写生成目标后生成第一份候选；刷新页面后草稿仍会保留。"
        />
        <button
          v-for="card in draftCards"
          :key="card.draft.id"
          type="button"
          class="draft-item"
          :class="{ active: card.draft.id === activeDraftId }"
          @click="openDraft(card.draft.id, false)"
        >
          <div>
            <strong>{{ card.summary.taskLabel }}</strong>
            <small>{{ card.summary.revisionLabel }}</small>
          </div>
          <UiStatusBadge :tone="card.summary.tone" :label="card.summary.statusLabel" />
        </button>
      </aside>
      <article v-if="activeDraft" class="draft-detail" aria-label="候选草稿详情">
        <header class="draft-detail__header">
          <div>
            <p class="eyebrow">CANDIDATE REVISION</p>
            <h3>{{ TEXT_GENERATION_TASK_LABELS[activeDraft.task_type] }}</h3>
            <small>
              第 {{ activeDraft.current_revision_no }} 版 ·
              {{
                TEXT_GENERATION_ACCEPT_MODE_LABELS[activeDraft.accept_mode] ??
                activeDraft.accept_mode
              }}
            </small>
          </div>
          <UiStatusBadge
            :tone="
              activeDraft.status === 'ACCEPTED'
                ? 'success'
                : activeDraft.status === 'REJECTED'
                  ? 'neutral'
                  : 'info'
            "
            :label="
              activeDraft.status === 'ACCEPTED'
                ? '已接受'
                : activeDraft.status === 'REJECTED'
                  ? '已放弃'
                  : '待确认'
            "
          />
        </header>

        <dl class="draft-meta">
          <div>
            <dt>模型</dt>
            <dd>{{ activeMeta?.modelLabel ?? "—" }}</dd>
          </div>
          <div>
            <dt>Token</dt>
            <dd>{{ activeMeta?.tokenLabel ?? "—" }}</dd>
          </div>
          <div>
            <dt>耗时</dt>
            <dd>{{ activeMeta?.durationLabel ?? "—" }}</dd>
          </div>
          <div>
            <dt>创建时间</dt>
            <dd>{{ new Date(activeDraft.created_at).toLocaleString("zh-CN") }}</dd>
          </div>
        </dl>

        <section class="impact" aria-labelledby="text-generation-impact">
          <h4 id="text-generation-impact">接受后的下游影响</h4>
          <div class="impact__grid">
            <span>分集 {{ activeDraft.impact.episodes }}</span>
            <span>场景 {{ activeDraft.impact.scenes }}</span>
            <span>镜头 {{ activeDraft.impact.shots }}</span>
            <span>故事板 {{ activeDraft.impact.storyboards }}</span>
            <span>画面描述 {{ activeDraft.impact.prompts }}</span>
            <span>结果版本 {{ activeDraft.impact.artifacts }}</span>
          </div>
          <p>{{ activeDraft.impact.note }}</p>
        </section>

        <section class="preview" aria-labelledby="text-generation-preview">
          <h4 id="text-generation-preview">生成预览</h4>
          <pre>{{ activePreview }}</pre>
        </section>

        <section class="diff" aria-labelledby="text-generation-diff">
          <h4 id="text-generation-diff">与上一真实版本对比</h4>
          <pre v-if="activeDraft.revision.diff_vs_previous">{{
            activeDraft.revision.diff_vs_previous
          }}</pre>
          <p v-else class="muted">这是该对象的第一份文本草稿，或人工修订未产生字段差异。</p>
        </section>

        <section v-if="editOpen" class="edit" aria-labelledby="text-generation-edit">
          <h4 id="text-generation-edit">局部修改</h4>
          <template v-if="isScriptDraft">
            <UiTextarea v-model="editTitle" label="剧本标题" :rows="2" :max-length="160" />
            <UiTextarea v-model="editSummary" label="本段摘要（可选）" :rows="3" />
            <UiTextarea
              v-model="editContent"
              class="edit__screenplay"
              label="剧本正文"
              :rows="18"
              hint="直接输入真实换行；场景标题、动作、对白和空行都会原样保存。"
            />
          </template>
          <UiTextarea
            v-else
            v-model="editText"
            class="edit__structured"
            label="结构化内容（JSON）"
            :rows="16"
            hint="高级结构编辑：修改字段后保存为新的候选修订。"
          />
          <UiTextarea v-model="editNote" label="修改说明（可选）" :rows="2" :max-length="500" />
          <UiAlert v-if="editError" tone="error" :message="editError" />
          <div class="edit__actions">
            <UiButton :loading="editing" @click="submitEdit">保存为新候选修订</UiButton>
            <UiButton variant="secondary" :disabled="editing" @click="editOpen = false"
              >取消</UiButton
            >
          </div>
        </section>

        <div v-if="activeEditable" class="draft-detail__actions">
          <UiButton
            size="sm"
            variant="secondary"
            :disabled="disabled || regenerating"
            @click="startEdit"
          >
            局部修改
          </UiButton>
          <UiButton
            size="sm"
            variant="secondary"
            :loading="regenerating"
            :disabled="disabled || regenerating"
            @click="regenerate"
          >
            重新生成
          </UiButton>
          <UiButton
            size="sm"
            :loading="accepting"
            :disabled="
              accepting || rejecting || disabled || activeDraft.accept_mode === 'PREVIEW_ONLY'
            "
            @click="accept"
          >
            接受为新业务版本
          </UiButton>
          <UiButton
            size="sm"
            variant="danger"
            :loading="rejecting"
            :disabled="accepting || rejecting"
            @click="reject"
          >
            放弃候选
          </UiButton>
        </div>
        <p v-if="activeDraft.accept_mode === 'PREVIEW_ONLY'" class="muted">
          该类型当前仅作为预览与建议，接受入口关闭，请使用对应正式编辑或审核流程。
        </p>
        <p v-if="regeneratingNote" class="muted" role="status">{{ regeneratingNote }}</p>
        <p v-if="activeDraft.accepted_version_id" class="muted">
          已关联正式版本 {{ activeDraft.accepted_version_id.slice(0, 8) }}……
          重复接受不会创建重复版本。
        </p>

        <UiAlert v-if="decisionError" tone="error" title="操作未完成" :message="decisionError" />
        <UiAlert v-if="decisionNotice" tone="success" :message="decisionNotice" />
      </article>
    </div>
  </section>
</template>
<style scoped>
.text-generation {
  display: grid;
  gap: var(--space-md);
  padding: var(--space-lg);
  border: 1px solid var(--color-border-subtle);
  border-radius: var(--radius-lg);
  background:
    radial-gradient(420px 220px at 90% -10%, var(--color-action-soft), transparent 70%),
    var(--color-surface-panel);
  min-width: 0;
}

.text-generation__header {
  display: flex;
  align-items: flex-start;
  justify-content: space-between;
  gap: var(--space-md);
}

.eyebrow {
  margin: 0;
  color: var(--color-action-primary);
  font-family: var(--font-code);
  font-size: 0.64rem;
  font-weight: var(--weight-bold);
  letter-spacing: 0.1em;
}

.text-generation__header h2 {
  margin: 4px 0;
  font-family: var(--font-editorial);
  font-size: var(--text-xl);
  letter-spacing: -0.03em;
}

.text-generation__target {
  margin: 0;
  color: var(--color-text-tertiary);
  font-size: var(--text-xs);
  overflow-wrap: anywhere;
}

.text-generation__cost {
  display: flex;
  flex-wrap: wrap;
  gap: var(--space-sm) var(--space-lg);
  padding: var(--space-sm) var(--space-md);
  border: 1px dashed var(--color-border);
  border-radius: var(--radius-md);
  color: var(--color-text-tertiary);
  font-size: var(--text-xs);
}

.text-generation__form {
  display: grid;
  gap: var(--space-sm);
}

.field {
  display: grid;
  gap: 6px;
  font-size: var(--text-xs);
  color: var(--color-text-secondary);
}

.field select {
  min-height: var(--control-md);
  padding: 0 var(--space-sm);
  border: 1px solid var(--color-border);
  border-radius: var(--radius-md);
  color: var(--color-text-primary);
  background: var(--color-bg-deep);
  font: inherit;
}

.params {
  border: 1px solid var(--color-border-subtle);
  border-radius: var(--radius-md);
  background: var(--color-bg-deep);
  padding: var(--space-sm) var(--space-md);
}

.params summary {
  cursor: pointer;
  color: var(--color-text-secondary);
  font-size: var(--text-xs);
  font-weight: var(--weight-semibold);
}

.params__grid {
  display: grid;
  grid-template-columns: repeat(auto-fit, minmax(180px, 1fr));
  gap: var(--space-md);
  margin-top: var(--space-sm);
}

.params__note {
  display: grid;
  gap: 3px;
  font-size: var(--text-xs);
  color: var(--color-text-tertiary);
}

.params__note strong {
  color: var(--color-text-primary);
  font-family: var(--font-code);
  overflow-wrap: anywhere;
}

.params__desc {
  margin: var(--space-xs) 0 0;
  color: var(--color-text-tertiary);
  font-size: 0.68rem;
}

.text-generation__actions {
  display: flex;
  flex-wrap: wrap;
  align-items: center;
  gap: var(--space-md);
}

.text-generation__status {
  color: var(--color-text-tertiary);
  font-size: var(--text-xs);
}

.text-generation__body {
  display: grid;
  grid-template-columns: 240px minmax(0, 1fr);
  gap: var(--space-md);
  align-items: start;
}

.draft-list {
  display: grid;
  gap: var(--space-sm);
  align-content: start;
  min-width: 0;
}

.draft-list header {
  display: flex;
  align-items: center;
  justify-content: space-between;
}

.draft-list h3,
.draft-detail h3 {
  margin: 0;
  font-family: var(--font-editorial);
  font-size: var(--text-md);
}

.draft-item {
  display: flex;
  align-items: flex-start;
  justify-content: space-between;
  gap: var(--space-sm);
  width: 100%;
  padding: var(--space-sm);
  border: 1px solid var(--color-border-subtle);
  border-radius: var(--radius-md);
  background: var(--color-bg-deep);
  color: var(--color-text-secondary);
  font: inherit;
  text-align: left;
  cursor: pointer;
}

.draft-item.active {
  border-color: var(--color-action-soft-strong);
  background: var(--color-action-soft);
  color: var(--color-text-primary);
}

.draft-item div {
  display: grid;
  min-width: 0;
  gap: 2px;
}

.draft-item strong {
  font-size: var(--text-sm);
}

.draft-item small {
  color: var(--color-text-tertiary);
  font-size: 0.66rem;
}

.draft-detail {
  display: grid;
  min-width: 0;
  gap: var(--space-md);
  padding: var(--space-md);
  border: 1px solid var(--color-border-subtle);
  border-radius: var(--radius-md);
  background: var(--color-bg-deep);
}

.draft-detail__header {
  display: flex;
  align-items: flex-start;
  justify-content: space-between;
  gap: var(--space-md);
}

.draft-detail__header small {
  color: var(--color-text-tertiary);
  font-size: var(--text-xs);
}

.draft-meta {
  display: grid;
  grid-template-columns: repeat(auto-fit, minmax(140px, 1fr));
  gap: var(--space-sm);
  margin: 0;
}

.draft-meta div {
  display: grid;
  gap: 3px;
  padding: var(--space-sm);
  border: 1px solid var(--color-border-subtle);
  border-radius: var(--radius-sm);
}

.draft-meta dt {
  color: var(--color-text-tertiary);
  font-size: 0.64rem;
}

.draft-meta dd {
  margin: 0;
  color: var(--color-text-primary);
  font-family: var(--font-code);
  font-size: 0.72rem;
  overflow-wrap: anywhere;
}

.impact {
  display: grid;
  gap: var(--space-sm);
}

.impact h4,
.preview h4,
.diff h4,
.edit h4 {
  margin: 0;
  font-family: var(--font-editorial);
  font-size: var(--text-md);
}

.impact__grid {
  display: flex;
  flex-wrap: wrap;
  gap: var(--space-xs);
}

.impact__grid span {
  padding: 3px var(--space-sm);
  border-radius: var(--radius-full);
  background: var(--color-surface-raised);
  color: var(--color-text-secondary);
  font-size: 0.68rem;
}

.impact p {
  margin: 0;
  color: var(--color-text-tertiary);
  font-size: var(--text-xs);
}

.preview pre,
.diff pre {
  max-height: 320px;
  margin: 0;
  padding: var(--space-md);
  border: 1px solid var(--color-border-subtle);
  border-radius: var(--radius-sm);
  background: var(--color-surface-panel);
  color: var(--color-text-secondary);
  font-family: var(--font-code);
  font-size: 0.72rem;
  line-height: 1.55;
  overflow: auto;
  white-space: pre-wrap;
  overflow-wrap: anywhere;
}

.edit {
  display: grid;
  gap: var(--space-sm);
  padding: var(--space-md);
  border: 1px solid var(--color-action-soft-strong);
  border-radius: var(--radius-md);
  background: var(--color-action-soft);
}

.edit__actions,
.draft-detail__actions {
  display: flex;
  flex-wrap: wrap;
  gap: var(--space-sm);
}

.muted {
  margin: 0;
  color: var(--color-text-tertiary);
  font-size: var(--text-xs);
  overflow-wrap: anywhere;
}

@media (max-width: 980px) {
  .text-generation__body {
    grid-template-columns: minmax(0, 1fr);
  }
}

@media (max-width: 640px) {
  .text-generation {
    padding: var(--space-md);
  }

  .text-generation__header {
    flex-direction: column;
  }

  .text-generation__actions,
  .draft-detail__actions,
  .edit__actions {
    display: grid;
    grid-template-columns: minmax(0, 1fr);
  }
}
</style>
