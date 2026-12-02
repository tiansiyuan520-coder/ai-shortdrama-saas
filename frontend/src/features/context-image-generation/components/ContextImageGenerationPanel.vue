<script setup lang="ts">
import { computed, onBeforeUnmount, onMounted, ref, watch } from "vue";
import { RouterLink } from "vue-router";

import { UiAlert, UiButton, UiEmptyState, UiStatusBadge, UiTextarea } from "../../../design-system";
import { ApiError } from "../../../shared/api/client";
import { mediaGenerationApi } from "../../media-generation/api";
import {
  MEDIA_GENERATION_STATUS_LABELS,
  type MediaGenerationOutput,
} from "../../media-generation/types";
import { formatDate } from "../../studio/format";
import type { MediaAsset } from "../../studio/types";
import { contextImageGenerationApi } from "../api";
import {
  adoptionRolesForTarget,
  filterSelectableReferenceMedia,
  formatBytes,
  formatCostStatus,
  formatEstimatedTime,
  imageModelStatus,
  isActiveMediaStatus,
  isImageModelReady,
  purposesForTarget,
  resolveSelectedImageModel,
  sizeOptionsForModel,
  targetDetailRoute,
  validateContextImageSubmission,
  type ContextImageTargetContext,
} from "../model";
import {
  CANDIDATE_ADOPTION_ROLE_LABELS,
  CONTEXT_IMAGE_PURPOSE_LABELS,
  CONTEXT_IMAGE_QUALITY_LABELS,
  CONTEXT_IMAGE_REFERENCE_USAGE_LABELS,
  type CandidateAdoptionRole,
  type ContextImageCapability,
  type ContextImageJob,
  type ContextImagePurpose,
  type ContextImageQuality,
  type ContextImageReferenceInput,
  type ContextImageReferenceUsage,
  type ContextImageTargetType,
  type MediaCandidateAdoption,
} from "../types";

const props = withDefaults(
  defineProps<{
    projectId: string;
    target: ContextImageTargetContext;
    projectMedia: MediaAsset[];
    availableTargetTypes?: ContextImageTargetType[];
    disabled?: boolean;
    requireConfirmation?: boolean;
    embedded?: boolean;
  }>(),
  {
    availableTargetTypes: () => [],
    disabled: false,
    requireConfirmation: false,
    embedded: false,
  },
);

const emit = defineEmits<{
  created: [{ job: ContextImageJob }];
  adopted: [{ adoption: MediaCandidateAdoption }];
  "jobs-updated": [jobs: ContextImageJob[]];
  "select-target-type": [targetType: ContextImageTargetType];
}>();

const capability = ref<ContextImageCapability | null>(null);
const capabilityLoading = ref(false);
const capabilityError = ref("");

const jobs = ref<ContextImageJob[]>([]);
const jobsLoading = ref(false);
const jobsError = ref("");

const purpose = ref<ContextImagePurpose>("CHARACTER_CONCEPT");
const goal = ref("");
const negativePrompt = ref("");
const quality = ref<ContextImageQuality>("STANDARD");
const selectedModelId = ref<string>("");
const selectedSizeKey = ref<string>("");
const outputFormat = ref<"png" | "jpeg" | "webp">("png");
const advancedOpen = ref(false);

const selectedReferences = ref<ContextImageReferenceInput[]>([]);
const pendingMediaId = ref("");
const pendingUsage = ref<ContextImageReferenceUsage>("CHARACTER");

const idempotencyKey = ref("");
const submitting = ref(false);
const submitError = ref("");
const submitNotice = ref("");
const confirmationOpen = ref(false);

const jobActionBusyId = ref<string | null>(null);
const jobActionError = ref("");
const jobActionNotice = ref("");

const adoptionRoleByOutput = ref<Record<string, CandidateAdoptionRole>>({});
const adoptingOutputId = ref<string | null>(null);
const rejectingOutputId = ref<string | null>(null);
const previewOutput = ref<{ output: MediaGenerationOutput; job: ContextImageJob } | null>(null);

let pollTimer: ReturnType<typeof setInterval> | null = null;

const purposeOptions = computed(() =>
  purposesForTarget(props.target.targetType, props.target.assetType),
);
const adoptionRoleOptions = computed(() =>
  adoptionRolesForTarget(props.target.targetType, props.target.assetType),
);
const selectableMedia = computed(() => filterSelectableReferenceMedia(props.projectMedia));
const models = computed(() => capability.value?.models ?? []);
const activeModel = computed(() =>
  resolveSelectedImageModel(
    models.value,
    selectedModelId.value || null,
    capability.value?.default_model_id ?? null,
  ),
);
const activeModelStatus = computed(() =>
  activeModel.value ? imageModelStatus(activeModel.value) : null,
);
const sizeOptions = computed(() => sizeOptionsForModel(activeModel.value));
const currentSize = computed(() => {
  const found = sizeOptions.value.find(
    (opt) => `${opt.width}x${opt.height}` === selectedSizeKey.value,
  );
  return found ?? sizeOptions.value[0] ?? { label: "1:1 (2048×2048)", width: 2048, height: 2048 };
});
const outputFormats = computed<Array<"png" | "jpeg" | "webp">>(() => {
  const raw = activeModel.value?.capability_snapshot?.output_formats;
  if (Array.isArray(raw) && raw.length > 0) {
    return raw.filter(
      (item): item is "png" | "jpeg" | "webp" =>
        item === "png" || item === "jpeg" || item === "webp",
    );
  }
  return ["png"];
});
const costDisplay = computed(() => formatCostStatus(capability.value));
const timeDisplay = computed(() => formatEstimatedTime(capability.value));
const hasActiveJobs = computed(() => jobs.value.some((job) => isActiveMediaStatus(job.status)));
const detailRoute = computed(() =>
  props.target.targetId
    ? targetDetailRoute(props.projectId, props.target.targetType, props.target.targetId)
    : null,
);

const submissionCheck = computed(() =>
  validateContextImageSubmission({
    target: props.target,
    goal: goal.value,
    model: activeModel.value,
    references: selectedReferences.value,
    loading: capabilityLoading.value,
    submitting: submitting.value,
    disabled: props.disabled,
  }),
);

const referenceUsageEntries = Object.entries(CONTEXT_IMAGE_REFERENCE_USAGE_LABELS) as Array<
  [ContextImageReferenceUsage, string]
>;
const qualityEntries = Object.entries(CONTEXT_IMAGE_QUALITY_LABELS) as Array<
  [ContextImageQuality, string]
>;

function errorText(cause: unknown): string {
  if (cause instanceof ApiError) {
    return cause.requestId ? `${cause.message}（请求 ${cause.requestId}）` : cause.message;
  }
  return cause instanceof Error ? cause.message : "未知错误";
}

function mediaNameById(mediaId: string): string {
  return (
    selectableMedia.value.find((item) => item.id === mediaId)?.display_name ?? mediaId.slice(0, 8)
  );
}

function purposeLabel(key: string): string {
  return CONTEXT_IMAGE_PURPOSE_LABELS[key as ContextImagePurpose] ?? key;
}

function roleLabel(key: string): string {
  return CANDIDATE_ADOPTION_ROLE_LABELS[key as CandidateAdoptionRole] ?? key;
}

function usageLabel(key: string): string {
  return CONTEXT_IMAGE_REFERENCE_USAGE_LABELS[key as ContextImageReferenceUsage] ?? key;
}

function statusTone(status: string): "info" | "success" | "warning" | "danger" | "neutral" {
  if (status === "SUCCEEDED") return "success";
  if (status === "FAILED" || status === "DOWNLOAD_FAILED" || status === "TIMED_OUT")
    return "danger";
  if (status === "CANCELLED") return "neutral";
  return "info";
}

function defaultAdoptionRole(): CandidateAdoptionRole {
  return adoptionRoleOptions.value[0]?.role ?? "CHARACTER_CONCEPT";
}

function selectedRoleForOutput(outputId: string): CandidateAdoptionRole {
  return adoptionRoleByOutput.value[outputId] ?? defaultAdoptionRole();
}

function setRoleForOutput(outputId: string, role: CandidateAdoptionRole) {
  adoptionRoleByOutput.value = { ...adoptionRoleByOutput.value, [outputId]: role };
}

function adoptionsForOutput(job: ContextImageJob, outputId: string): MediaCandidateAdoption[] {
  return job.adoptions.filter((item) => item.output_id === outputId);
}

function syncDefaults() {
  const firstPurpose = purposeOptions.value[0]?.purpose;
  if (firstPurpose && !purposeOptions.value.some((item) => item.purpose === purpose.value)) {
    purpose.value = firstPurpose;
  }
  const firstSize = sizeOptions.value[0];
  if (
    firstSize &&
    !sizeOptions.value.some((item) => `${item.width}x${item.height}` === selectedSizeKey.value)
  ) {
    selectedSizeKey.value = `${firstSize.width}x${firstSize.height}`;
  }
  if (!outputFormats.value.includes(outputFormat.value)) {
    outputFormat.value = outputFormats.value[0] ?? "png";
  }
}

function syncPolling() {
  if (hasActiveJobs.value && !pollTimer) {
    pollTimer = setInterval(() => {
      void loadJobs(true);
    }, 4000);
  } else if (!hasActiveJobs.value && pollTimer) {
    clearInterval(pollTimer);
    pollTimer = null;
  }
}

function addReference() {
  if (!pendingMediaId.value) return;
  const exists = selectedReferences.value.some(
    (item) => item.media_id === pendingMediaId.value && item.usage === pendingUsage.value,
  );
  if (exists || selectedReferences.value.length >= 8) return;
  selectedReferences.value = [
    ...selectedReferences.value,
    { media_id: pendingMediaId.value, usage: pendingUsage.value },
  ];
}

function removeReference(index: number) {
  selectedReferences.value = selectedReferences.value.filter((_, idx) => idx !== index);
}

async function loadCapability() {
  capabilityLoading.value = true;
  capabilityError.value = "";
  try {
    capability.value = await contextImageGenerationApi.capability(props.projectId);
    syncDefaults();
  } catch (cause) {
    capabilityError.value = errorText(cause);
  } finally {
    capabilityLoading.value = false;
  }
}

async function loadJobs(silent = false) {
  if (!props.target.targetId) {
    jobs.value = [];
    syncPolling();
    return;
  }
  if (!silent) {
    jobsLoading.value = true;
    jobsError.value = "";
  }
  try {
    const result = await contextImageGenerationApi.listJobs(props.projectId, {
      targetType: props.target.targetType,
      targetId: props.target.targetId,
    });
    jobs.value = result.items;
    emit("jobs-updated", result.items);
    syncPolling();
  } catch (cause) {
    if (!silent) jobsError.value = errorText(cause);
  } finally {
    if (!silent) jobsLoading.value = false;
  }
}

function requestSubmit() {
  if (props.requireConfirmation && !confirmationOpen.value) {
    confirmationOpen.value = true;
    return;
  }
  void submit();
}

async function submit() {
  if (!submissionCheck.value.ok || !props.target.targetId || !props.target.targetVersionId) return;
  submitError.value = "";
  submitNotice.value = "";
  submitting.value = true;
  idempotencyKey.value = idempotencyKey.value || contextImageGenerationApi.newIdempotencyKey();
  try {
    const created = await contextImageGenerationApi.createJob(
      props.projectId,
      {
        target_type: props.target.targetType,
        target_id: props.target.targetId,
        target_version_id: props.target.targetVersionId,
        purpose: purpose.value,
        goal: goal.value.trim(),
        negative_prompt: negativePrompt.value.trim(),
        width: currentSize.value.width,
        height: currentSize.value.height,
        count: 1,
        quality: quality.value,
        output_format: outputFormat.value,
        model_id: selectedModelId.value || null,
        references: selectedReferences.value,
      },
      idempotencyKey.value,
    );
    idempotencyKey.value = "";
    confirmationOpen.value = false;
    submitNotice.value = `已创建图片生成任务（状态：${MEDIA_GENERATION_STATUS_LABELS[created.status]}），刷新页面后仍可恢复。`;
    emit("created", { job: created });
    await loadJobs();
  } catch (cause) {
    submitError.value = errorText(cause);
  } finally {
    submitting.value = false;
  }
}

async function cancelJob(jobId: string) {
  jobActionBusyId.value = jobId;
  jobActionError.value = "";
  jobActionNotice.value = "";
  try {
    await mediaGenerationApi.cancel(props.projectId, jobId);
    jobActionNotice.value = "任务已取消。";
    await loadJobs();
  } catch (cause) {
    jobActionError.value = errorText(cause);
  } finally {
    jobActionBusyId.value = null;
  }
}

async function retryJob(jobId: string) {
  jobActionBusyId.value = jobId;
  jobActionError.value = "";
  jobActionNotice.value = "";
  try {
    await mediaGenerationApi.retry(props.projectId, jobId, "创作者在制作台手动重试");
    jobActionNotice.value = "已重新排队执行。";
    await loadJobs();
  } catch (cause) {
    jobActionError.value = errorText(cause);
  } finally {
    jobActionBusyId.value = null;
  }
}

async function retryDownload(jobId: string) {
  jobActionBusyId.value = jobId;
  jobActionError.value = "";
  jobActionNotice.value = "";
  try {
    await mediaGenerationApi.retryDownload(props.projectId, jobId, "仅重试下载 Provider 结果");
    jobActionNotice.value = "已重新排队下载候选图。";
    await loadJobs();
  } catch (cause) {
    jobActionError.value = errorText(cause);
  } finally {
    jobActionBusyId.value = null;
  }
}

async function adoptOutput(job: ContextImageJob, output: MediaGenerationOutput) {
  if (!props.target.targetVersionId) {
    jobActionError.value = "缺少当前目标版本，无法采用候选图片。";
    return;
  }
  const role = selectedRoleForOutput(output.id);
  adoptingOutputId.value = output.id;
  jobActionError.value = "";
  jobActionNotice.value = "";
  try {
    const adoption = await contextImageGenerationApi.adoptCandidate(
      props.projectId,
      job.id,
      output.id,
      {
        adoption_role: role,
        expected_target_version_id: props.target.targetVersionId,
        note: `标准制作台采用为 ${roleLabel(role)}`,
      },
      contextImageGenerationApi.newIdempotencyKey("adopt"),
    );
    jobActionNotice.value = `已采用为「${roleLabel(adoption.adoption_role)}」，刷新后关系保持。`;
    emit("adopted", { adoption });
    await loadJobs();
  } catch (cause) {
    jobActionError.value = errorText(cause);
  } finally {
    adoptingOutputId.value = null;
  }
}

async function rejectOutput(job: ContextImageJob, output: MediaGenerationOutput) {
  const role = selectedRoleForOutput(output.id);
  rejectingOutputId.value = output.id;
  jobActionError.value = "";
  jobActionNotice.value = "";
  try {
    await contextImageGenerationApi.rejectCandidate(
      props.projectId,
      job.id,
      output.id,
      {
        adoption_role: role,
        reason: "创作者放弃该候选结果",
      },
      contextImageGenerationApi.newIdempotencyKey("reject"),
    );
    jobActionNotice.value = "已标记放弃该候选结果，不影响正式业务版本。";
    await loadJobs();
  } catch (cause) {
    jobActionError.value = errorText(cause);
  } finally {
    rejectingOutputId.value = null;
  }
}

watch(
  () => [
    props.target.targetType,
    props.target.targetId,
    props.target.targetVersionId,
    props.target.assetType,
  ],
  () => {
    submitError.value = "";
    submitNotice.value = "";
    jobActionError.value = "";
    jobActionNotice.value = "";
    idempotencyKey.value = "";
    confirmationOpen.value = false;
    syncDefaults();
    void loadJobs();
  },
);

watch(activeModel, () => {
  syncDefaults();
});

onMounted(() => {
  syncDefaults();
  void loadCapability();
  void loadJobs();
});

onBeforeUnmount(() => {
  if (pollTimer) {
    clearInterval(pollTimer);
    pollTimer = null;
  }
});
</script>

<template>
  <section class="context-image-panel" aria-labelledby="context-image-panel-title">
    <header v-if="!embedded" class="context-image-panel__header">
      <div>
        <p class="context-image-panel__eyebrow">OBJECT CONTEXT IMAGE GENERATION</p>
        <h3 id="context-image-panel-title">AI 图片生成</h3>
      </div>
      <div class="context-image-panel__target-badges">
        <UiStatusBadge tone="info" :label="target.targetLabel" />
        <UiStatusBadge
          :tone="target.targetVersionId ? 'info' : 'neutral'"
          :label="`当前版本：${target.versionLabel}`"
        />
      </div>
    </header>

    <div
      v-if="availableTargetTypes.length > 1"
      class="context-image-panel__switcher"
      role="group"
      aria-label="切换当前阶段图片目标类型"
    >
      <button
        v-for="kind in availableTargetTypes"
        :key="kind"
        type="button"
        class="context-chip"
        :class="{ active: target.targetType === kind }"
        @click="emit('select-target-type', kind)"
      >
        {{ kind === "SHOT" ? "当前镜头" : kind === "STORYBOARD" ? "当前分镜" : "当前场景" }}
      </button>
    </div>

    <UiAlert
      v-if="!embedded && target.missingReason"
      tone="warning"
      title="缺少当前对象或正式版本"
      :message="target.missingReason"
    />

    <UiAlert
      v-if="capabilityError"
      tone="error"
      title="图片模型目录读取失败"
      :message="capabilityError"
    >
      <UiButton size="sm" variant="secondary" @click="loadCapability">重试读取</UiButton>
    </UiAlert>

    <div v-if="embedded" class="context-image-panel__compact-status">
      <UiStatusBadge
        :tone="target.targetVersionId ? 'info' : 'neutral'"
        :label="`${target.targetLabel} · ${target.versionLabel}`"
      />
      <UiStatusBadge
        v-if="activeModel && activeModelStatus?.ready"
        tone="success"
        :label="`${activeModel.display_name} · 可用`"
      />
      <UiStatusBadge
        v-else
        tone="neutral"
        :label="
          activeModel && activeModelStatus
            ? `图片模型不可用 · ${activeModelStatus.label}`
            : '图片模型不可用 / 未配置'
        "
      />
    </div>

    <div class="context-image-panel__purposes" role="group" aria-label="生成用途">
      <span class="context-field-label">图片用途</span>
      <div class="context-chip-row">
        <button
          v-for="item in purposeOptions"
          :key="item.purpose"
          type="button"
          class="context-chip"
          :class="{ active: purpose === item.purpose }"
          @click="purpose = item.purpose"
        >
          {{ item.label }}
        </button>
      </div>
    </div>

    <div class="context-image-panel__prompt">
      <UiTextarea
        v-model="goal"
        label="这次希望生成什么"
        placeholder="描述构图、人物服装/表情、光线氛围、材质或机位要求……"
        :rows="4"
        :disabled="Boolean(target.missingReason) || submitting"
      />
    </div>

    <div class="context-image-panel__summary-bar">
      <div class="summary-chip">
        <span>模型</span>
        <strong>
          {{
            selectedModelId
              ? (activeModel?.display_name ?? "已选模型不可用")
              : activeModel
                ? `自动（${activeModel.display_name}）`
                : "暂无可用模型"
          }}
        </strong>
        <UiStatusBadge
          v-if="activeModelStatus"
          :tone="activeModelStatus.tone"
          :label="activeModelStatus.label"
        />
      </div>
      <div class="summary-chip">
        <span>画幅 / 尺寸 / 数量</span>
        <strong>{{ currentSize.label }} · 1 张</strong>
      </div>
      <div class="summary-chip">
        <span>质量</span>
        <strong>{{ CONTEXT_IMAGE_QUALITY_LABELS[quality] }}</strong>
      </div>
      <UiButton size="sm" variant="secondary" @click="advancedOpen = !advancedOpen">
        {{ advancedOpen ? "收起高级参数" : "展开高级参数" }}
      </UiButton>
    </div>

    <div v-if="advancedOpen" class="context-image-panel__advanced">
      <div class="advanced-grid">
        <label class="field-box">
          <span class="context-field-label">图片模型（服务端目录，不含视频模型）</span>
          <select v-model="selectedModelId" class="context-select">
            <option value="">
              自动选择（{{
                activeModel && activeModelStatus?.ready
                  ? activeModel.display_name
                  : "当前无可用默认模型"
              }}）
            </option>
            <option
              v-for="model in models"
              :key="model.id"
              :value="model.id"
              :disabled="!isImageModelReady(model)"
            >
              {{ model.display_name }}（{{ model.provider_key }}） ·
              {{
                imageModelStatus(model).ready ? "可用" : `不可用：${imageModelStatus(model).label}`
              }}
            </option>
          </select>
        </label>

        <label class="field-box">
          <span class="context-field-label">画幅与尺寸</span>
          <select v-model="selectedSizeKey" class="context-select">
            <option
              v-for="opt in sizeOptions"
              :key="`${opt.width}x${opt.height}`"
              :value="`${opt.width}x${opt.height}`"
            >
              {{ opt.label }}
            </option>
          </select>
        </label>

        <label class="field-box">
          <span class="context-field-label">质量档位</span>
          <select v-model="quality" class="context-select">
            <option v-for="[key, label] in qualityEntries" :key="key" :value="key">
              {{ label }}
            </option>
          </select>
        </label>

        <label class="field-box">
          <span class="context-field-label">数量</span>
          <input class="context-select" type="number" value="1" min="1" max="1" disabled />
        </label>
      </div>

      <div class="model-catalog" aria-label="服务端图片模型状态">
        <article v-for="model in models" :key="`catalog-${model.id}`">
          <div>
            <strong>{{ model.display_name }}</strong>
            <small>{{ model.provider_key }} · {{ model.model_key }}</small>
          </div>
          <UiStatusBadge
            :tone="imageModelStatus(model).tone"
            :label="imageModelStatus(model).label"
          />
        </article>
      </div>

      <UiTextarea
        v-model="negativePrompt"
        label="反向提示词（可选）"
        placeholder="希望避免的元素，例如：模糊、多余肢体、水印……"
        :rows="2"
        :disabled="submitting"
      />

      <div v-if="models.some((m) => !isImageModelReady(m))" class="model-boundaries">
        <p class="context-field-label">未开放 / 未验证图片模型说明</p>
        <ul>
          <li v-for="model in models.filter((m) => !isImageModelReady(m))" :key="model.id">
            <strong>{{ model.display_name }}</strong>：{{ imageModelStatus(model).label }}
          </li>
        </ul>
      </div>
    </div>

    <div class="context-image-panel__references">
      <div class="reference-header">
        <span class="context-field-label"
          >参考素材与用途（人物 / 画风 / 场景 / 构图 / 动作 / 镜头）</span
        >
        <small>{{ selectedReferences.length }} / 8</small>
      </div>
      <div v-if="selectableMedia.length > 0" class="reference-picker-row">
        <select v-model="pendingMediaId" class="context-select">
          <option value="">选择项目中的可用图片素材…</option>
          <option v-for="media in selectableMedia" :key="media.id" :value="media.id">
            {{ media.display_name }}
          </option>
        </select>
        <select v-model="pendingUsage" class="context-select context-select--usage">
          <option v-for="[key, label] in referenceUsageEntries" :key="key" :value="key">
            用途：{{ label }}
          </option>
        </select>
        <UiButton
          size="sm"
          variant="secondary"
          :disabled="!pendingMediaId || selectedReferences.length >= 8"
          @click="addReference"
        >
          添加参考
        </UiButton>
      </div>
      <p v-else class="context-muted">当前项目暂无可用图片素材；可不选参考素材直接提交。</p>

      <ul v-if="selectedReferences.length > 0" class="reference-chip-list">
        <li
          v-for="(refItem, idx) in selectedReferences"
          :key="`${refItem.media_id}-${refItem.usage}`"
        >
          <span>{{ mediaNameById(refItem.media_id) }}</span>
          <UiStatusBadge tone="info" :label="usageLabel(refItem.usage)" />
          <button type="button" class="remove-ref-btn" @click="removeReference(idx)">移除</button>
        </li>
      </ul>
    </div>

    <div class="context-image-panel__footer">
      <div class="context-meta-notes">
        <p><strong>费用状态：</strong>{{ costDisplay }}</p>
        <p><strong>预计时间：</strong>{{ timeDisplay }}</p>
      </div>
      <UiButton
        variant="primary"
        :disabled="!submissionCheck.ok"
        :title="submissionCheck.reason ?? '预览并确认图片生成任务'"
        @click="requestSubmit"
      >
        {{ submitting ? "正在提交任务…" : requireConfirmation ? "预览并确认" : "创建图片生成任务" }}
      </UiButton>
    </div>

    <p v-if="!submissionCheck.ok && submissionCheck.reason" class="context-block-hint">
      当前不可提交：{{ submissionCheck.reason }}
    </p>

    <UiAlert v-if="submitError" tone="error" title="提交失败" :message="submitError" />
    <UiAlert v-if="submitNotice" tone="success" title="任务已创建" :message="submitNotice" />

    <section
      v-if="requireConfirmation && confirmationOpen"
      class="context-image-confirm"
      data-testid="context-image-confirmation"
    >
      <header>
        <strong>确认创建真实图片生成任务</strong>
        <span>批准提交后才创建 ProductionTask / MediaGenerationJob</span>
      </header>
      <dl>
        <dt>源对象</dt>
        <dd>{{ target.targetLabel }} · {{ target.versionLabel }}</dd>
        <dt>源对象 ID / 版本 ID</dt>
        <dd class="confirm-code">{{ target.targetId }} / {{ target.targetVersionId }}</dd>
        <dt>模型 / Provider</dt>
        <dd>
          {{ activeModel?.display_name ?? "不可用" }} / {{ activeModel?.provider_key ?? "—" }}
        </dd>
        <dt>用途 / 模式</dt>
        <dd>{{ purposeLabel(purpose) }} · 对象上下文图片</dd>
        <dt>参数</dt>
        <dd>
          {{ currentSize.label }} · 1 张 · {{ CONTEXT_IMAGE_QUALITY_LABELS[quality] }} · 格式
          {{ outputFormat.toUpperCase() }} · Seed {{ "自动" }}
        </dd>
        <dt>参考素材</dt>
        <dd>
          {{
            selectedReferences.length
              ? selectedReferences
                  .map((item) => `${mediaNameById(item.media_id)}（${usageLabel(item.usage)}）`)
                  .join("、")
              : "无"
          }}
        </dd>
        <dt>费用状态</dt>
        <dd>{{ costDisplay }}</dd>
        <dt>锁定风险</dt>
        <dd>本次只生成候选，不修改正式/锁定版本；采用仍需单独确认并校验版本锁。</dd>
      </dl>
      <div class="context-image-confirm__actions">
        <UiButton variant="primary" :disabled="!submissionCheck.ok || submitting" @click="submit">
          {{ submitting ? "正在创建任务…" : "确认创建真实任务" }}
        </UiButton>
        <UiButton variant="secondary" :disabled="submitting" @click="confirmationOpen = false">
          返回修改
        </UiButton>
      </div>
    </section>
    <UiAlert v-if="jobActionError" tone="error" title="操作失败" :message="jobActionError" />
    <UiAlert v-if="jobActionNotice" tone="success" title="操作已更新" :message="jobActionNotice" />

    <section class="context-image-panel__jobs" aria-label="当前对象图片任务与候选">
      <div class="jobs-header">
        <div>
          <h4>当前对象图片任务与候选（{{ jobs.length }}）</h4>
          <small v-if="hasActiveJobs" class="context-muted">
            存在执行中任务，每 4 秒自动同步真实服务端状态（不显示估算进度条）
          </small>
        </div>
        <UiButton size="sm" variant="secondary" :disabled="jobsLoading" @click="loadJobs(false)">
          {{ jobsLoading ? "刷新中…" : "刷新状态" }}
        </UiButton>
      </div>

      <UiAlert v-if="jobsError" tone="error" title="任务列表读取失败" :message="jobsError" />

      <UiEmptyState
        v-else-if="!jobsLoading && jobs.length === 0"
        title="当前对象还没有图片生成任务"
        description="提交后会以持久化任务保存，生成候选图后可人工确认采用到正式业务对象。"
      />

      <ul v-else class="context-job-list">
        <li v-for="job in jobs" :key="job.id" class="context-job-card">
          <div class="context-job-card__top">
            <div>
              <strong>{{ purposeLabel(job.purpose) }} · {{ job.display_name }}</strong>
              <small>
                {{ job.requested_size }} · {{ formatDate(job.created_at) }}
                <template v-if="job.provider_request_id">
                  · Request {{ job.provider_request_id }}
                </template>
              </small>
            </div>
            <div class="job-top-actions">
              <UiStatusBadge
                :tone="statusTone(job.status)"
                :label="MEDIA_GENERATION_STATUS_LABELS[job.status] ?? job.status"
              />
              <UiButton
                v-if="isActiveMediaStatus(job.status)"
                size="sm"
                variant="secondary"
                :disabled="jobActionBusyId === job.id"
                @click="cancelJob(job.id)"
              >
                取消
              </UiButton>
              <UiButton
                v-if="
                  job.status === 'FAILED' ||
                  job.status === 'TIMED_OUT' ||
                  job.status === 'CANCELLED'
                "
                size="sm"
                variant="secondary"
                :disabled="jobActionBusyId === job.id"
                @click="retryJob(job.id)"
              >
                重试
              </UiButton>
              <UiButton
                v-if="job.status === 'DOWNLOAD_FAILED'"
                size="sm"
                variant="secondary"
                :disabled="jobActionBusyId === job.id"
                @click="retryDownload(job.id)"
              >
                重试下载
              </UiButton>
            </div>
          </div>

          <p v-if="job.goal" class="context-job-card__goal">{{ job.goal }}</p>

          <UiAlert
            v-if="job.error_summary"
            tone="error"
            :title="job.error_code || '执行失败'"
            :message="job.error_summary"
          />

          <div class="context-job-card__meta">
            <span>费用状态：{{ job.cost_status }}</span>
            <span>预计耗时：{{ job.estimated_time_note }}</span>
            <template v-if="job.usage[0]">
              <span>Token：{{ job.usage[0]?.total_tokens }}</span>
              <span>耗时：{{ job.usage[0]?.execution_ms }} ms</span>
            </template>
            <span v-if="job.references.length > 0">
              参考：{{
                job.references
                  .map((r) => `${r.display_name ?? r.media_id.slice(0, 6)}(${usageLabel(r.usage)})`)
                  .join("、")
              }}
            </span>
          </div>

          <div v-if="job.outputs.length > 0" class="candidate-outputs">
            <article v-for="output in job.outputs" :key="output.id" class="candidate-card">
              <button
                type="button"
                class="candidate-thumb-btn"
                title="点击查看大图"
                @click="previewOutput = { output, job }"
              >
                <img
                  :src="output.content_url"
                  :alt="`${purposeLabel(job.purpose)} 候选图`"
                  class="candidate-thumb"
                />
              </button>

              <div class="candidate-info">
                <div class="candidate-meta-grid">
                  <span>尺寸：{{ output.width }}×{{ output.height }}</span>
                  <span>格式：{{ output.output_format.toUpperCase() }}</span>
                  <span>大小：{{ formatBytes(output.size_bytes) }}</span>
                  <span :title="output.sha256">SHA：{{ output.sha256.slice(0, 12) }}…</span>
                  <span>模型：{{ job.model_key }}</span>
                </div>

                <div v-if="adoptionsForOutput(job, output.id).length > 0" class="adoption-badges">
                  <template v-for="ad in adoptionsForOutput(job, output.id)" :key="ad.id">
                    <UiStatusBadge
                      :tone="ad.status === 'ADOPTED' ? 'success' : 'neutral'"
                      :label="`${ad.status === 'ADOPTED' ? '已采用' : '已放弃'} · ${roleLabel(ad.adoption_role)}`"
                    />
                    <RouterLink
                      v-if="ad.status === 'ADOPTED' && detailRoute"
                      class="adoption-jump-link"
                      :to="{ name: detailRoute.name, params: detailRoute.params }"
                    >
                      {{ detailRoute.label }} →
                    </RouterLink>
                  </template>
                </div>

                <div v-if="job.status === 'SUCCEEDED'" class="candidate-actions">
                  <a
                    class="candidate-download-link"
                    :href="output.content_url"
                    :download="`candidate-${output.id}.${output.output_format}`"
                    data-testid="context-image-download"
                  >
                    下载原图
                  </a>
                  <select
                    class="context-select context-select--role"
                    :value="selectedRoleForOutput(output.id)"
                    @change="
                      setRoleForOutput(
                        output.id,
                        ($event.target as HTMLSelectElement).value as CandidateAdoptionRole,
                      )
                    "
                  >
                    <option v-for="opt in adoptionRoleOptions" :key="opt.role" :value="opt.role">
                      采用为：{{ opt.label }}
                    </option>
                  </select>
                  <UiButton
                    size="sm"
                    variant="primary"
                    :disabled="adoptingOutputId === output.id || !target.targetVersionId"
                    @click="adoptOutput(job, output)"
                  >
                    {{ adoptingOutputId === output.id ? "正在采用…" : "采用到正式业务" }}
                  </UiButton>
                  <UiButton
                    size="sm"
                    variant="secondary"
                    :disabled="rejectingOutputId === output.id"
                    @click="rejectOutput(job, output)"
                  >
                    {{ rejectingOutputId === output.id ? "处理中…" : "放弃候选" }}
                  </UiButton>
                </div>
              </div>
            </article>
          </div>
        </li>
      </ul>
    </section>

    <div
      v-if="previewOutput"
      class="candidate-modal-backdrop"
      role="dialog"
      aria-modal="true"
      aria-label="候选图片大图预览"
      @click.self="previewOutput = null"
    >
      <div class="candidate-modal">
        <header class="candidate-modal__header">
          <strong>{{ purposeLabel(previewOutput.job.purpose) }} · 候选大图</strong>
          <div class="candidate-modal__actions">
            <a
              class="candidate-download-link"
              :href="previewOutput.output.content_url"
              :download="`candidate-${previewOutput.output.id}.${previewOutput.output.output_format}`"
              data-testid="context-image-download"
            >
              下载原图
            </a>
            <UiButton size="sm" variant="secondary" @click="previewOutput = null">关闭</UiButton>
          </div>
        </header>
        <img
          :src="previewOutput.output.content_url"
          alt="候选大图预览"
          class="candidate-modal__img"
        />
        <footer class="candidate-modal__meta">
          <span>{{ previewOutput.output.width }}×{{ previewOutput.output.height }}</span>
          <span>{{ previewOutput.output.output_format.toUpperCase() }}</span>
          <span>{{ formatBytes(previewOutput.output.size_bytes) }}</span>
          <span>SHA-256: {{ previewOutput.output.sha256 }}</span>
        </footer>
      </div>
    </div>
  </section>
</template>

<style scoped>
.context-image-panel {
  display: grid;
  grid-template-columns: minmax(0, 1fr);
  gap: var(--space-md);
  margin-top: var(--space-md);
  padding: var(--space-md);
  border: 1px solid var(--color-border-subtle);
  border-radius: var(--radius-md);
  background: var(--color-surface-panel);
  min-width: 0;
  width: 100%;
  max-width: 100%;
  box-sizing: border-box;
  overflow: hidden;
}

.context-image-panel > * {
  min-width: 0;
  max-width: 100%;
  box-sizing: border-box;
}

.context-image-panel__compact-status {
  display: flex;
  min-width: 0;
  max-width: 100%;
  flex-wrap: wrap;
  align-items: center;
  gap: var(--space-xs);
  padding: 8px 10px;
  border: 1px solid var(--color-border-subtle);
  border-radius: var(--radius-sm);
  background: var(--color-surface-elevated);
}

.context-image-confirm {
  display: grid;
  gap: var(--space-sm);
  padding: var(--space-sm);
  border: 1px solid var(--color-warning-border);
  border-radius: var(--radius-sm);
  background: var(--color-warning-background);
}

.context-image-confirm header {
  display: flex;
  flex-wrap: wrap;
  align-items: baseline;
  justify-content: space-between;
  gap: var(--space-xs);
}

.context-image-confirm header strong {
  color: var(--color-text-primary);
  font-size: var(--text-sm);
}

.context-image-confirm header span {
  color: var(--color-text-secondary);
  font-size: var(--text-xs);
}

.context-image-confirm dl {
  display: grid;
  grid-template-columns: auto minmax(0, 1fr);
  gap: 5px var(--space-sm);
  margin: 0;
  color: var(--color-text-secondary);
  font-size: var(--text-xs);
}

.context-image-confirm dt {
  color: var(--color-text-tertiary);
}

.context-image-confirm dd {
  margin: 0;
  overflow-wrap: anywhere;
}

.context-image-confirm .confirm-code {
  color: var(--color-text-primary);
  font-family: var(--font-code);
}

.context-image-confirm__actions {
  display: flex;
  flex-wrap: wrap;
  gap: var(--space-xs);
}

.context-image-panel__header {
  display: flex;
  flex-wrap: wrap;
  align-items: center;
  justify-content: space-between;
  gap: var(--space-sm);
}

.context-image-panel__eyebrow {
  margin: 0;
  color: var(--color-action-primary);
  font-family: var(--font-code);
  font-size: 0.65rem;
  font-weight: var(--weight-bold);
  letter-spacing: 0.06em;
}

.context-image-panel__header h3 {
  margin: 2px 0 0;
  color: var(--color-text-primary);
  font-size: var(--text-md);
}

.context-image-panel__target-badges,
.context-image-panel__switcher,
.context-chip-row,
.job-top-actions,
.adoption-badges {
  display: flex;
  flex-wrap: wrap;
  align-items: center;
  gap: var(--space-xs);
}

.context-field-label {
  display: block;
  margin-bottom: 4px;
  color: var(--color-text-secondary);
  font-size: var(--text-xs);
  font-weight: var(--weight-medium);
}

.context-chip {
  padding: 6px 12px;
  border: 1px solid var(--color-border-subtle);
  border-radius: var(--radius-sm);
  background: var(--color-surface-elevated);
  color: var(--color-text-secondary);
  font-size: var(--text-xs);
  cursor: pointer;
}

.context-chip.active {
  border-color: var(--color-action-primary);
  background: var(--color-action-soft);
  color: var(--color-text-primary);
  font-weight: var(--weight-semibold);
}

.context-image-panel__summary-bar {
  display: flex;
  flex-wrap: wrap;
  align-items: center;
  justify-content: space-between;
  gap: var(--space-sm);
  padding: var(--space-sm);
  border: 1px solid var(--color-border-subtle);
  border-radius: var(--radius-sm);
  background: var(--color-surface-elevated);
}

.summary-chip {
  display: grid;
  gap: 2px;
  min-width: 0;
}

.summary-chip span {
  color: var(--color-text-tertiary);
  font-size: 0.7rem;
}

.summary-chip strong {
  color: var(--color-text-primary);
  font-size: var(--text-xs);
}

.context-image-panel__advanced {
  display: grid;
  gap: var(--space-sm);
  padding: var(--space-sm);
  border: 1px dashed var(--color-border-subtle);
  border-radius: var(--radius-sm);
}

.advanced-grid {
  display: grid;
  grid-template-columns: repeat(auto-fit, minmax(170px, 1fr));
  gap: var(--space-sm);
}

.field-box {
  display: grid;
  min-width: 0;
}

.context-select {
  width: 100%;
  min-width: 0;
  min-height: var(--control-sm);
  padding: 6px 10px;
  border: 1px solid var(--color-border-subtle);
  border-radius: var(--radius-sm);
  background: var(--color-surface-canvas);
  color: var(--color-text-primary);
  font-size: var(--text-xs);
}

.context-select--usage,
.context-select--role {
  width: auto;
  max-width: 220px;
}

.model-boundaries ul {
  margin: 4px 0 0;
  padding-left: 18px;
  color: var(--color-text-tertiary);
  font-size: var(--text-xs);
}

.model-catalog {
  display: grid;
  grid-template-columns: minmax(0, 1fr);
  gap: 6px;
  min-width: 0;
  max-width: 100%;
}

.model-catalog article {
  display: flex;
  min-width: 0;
  max-width: 100%;
  align-items: center;
  justify-content: space-between;
  gap: 8px;
  padding: 7px 8px;
  border: 1px solid var(--color-border-subtle);
  border-radius: var(--radius-sm);
  background: var(--color-surface-canvas);
}

.model-catalog article > div {
  display: grid;
  min-width: 0;
}

.model-catalog strong,
.model-catalog small {
  overflow-wrap: anywhere;
}

.model-catalog strong {
  color: var(--color-text-primary);
  font-size: var(--text-xs);
}

.model-catalog small {
  color: var(--color-text-tertiary);
  font-size: 0.68rem;
}

.context-image-panel__references {
  display: grid;
  gap: var(--space-xs);
}

.reference-header,
.jobs-header {
  display: flex;
  flex-wrap: wrap;
  justify-content: space-between;
  align-items: center;
  gap: var(--space-xs);
}

.reference-picker-row {
  display: flex;
  flex-wrap: wrap;
  gap: var(--space-xs);
}

.reference-picker-row > .context-select:first-child {
  flex: 1 1 200px;
}

.reference-chip-list,
.context-job-list {
  display: grid;
  grid-template-columns: minmax(0, 1fr);
  gap: var(--space-xs);
  margin: 0;
  padding: 0;
  list-style: none;
  width: 100%;
  min-width: 0;
}

.reference-chip-list {
  display: flex;
  flex-wrap: wrap;
}

.reference-chip-list li {
  display: inline-flex;
  align-items: center;
  gap: 6px;
  padding: 4px 8px;
  border: 1px solid var(--color-border-subtle);
  border-radius: var(--radius-sm);
  background: var(--color-surface-elevated);
  font-size: var(--text-xs);
}

.remove-ref-btn {
  border: none;
  background: transparent;
  color: var(--color-text-tertiary);
  font-size: var(--text-xs);
  cursor: pointer;
}

.context-image-panel__footer {
  display: flex;
  flex-wrap: wrap;
  align-items: center;
  justify-content: space-between;
  gap: var(--space-sm);
  min-width: 0;
  max-width: 100%;
  padding-top: var(--space-xs);
  border-top: 1px solid var(--color-border-subtle);
}

.context-meta-notes p {
  margin: 2px 0;
  color: var(--color-text-secondary);
  font-size: var(--text-xs);
}

.context-block-hint,
.context-muted {
  margin: 0;
  color: var(--color-text-tertiary);
  font-size: var(--text-xs);
}

.context-image-panel__jobs {
  display: grid;
  grid-template-columns: minmax(0, 1fr);
  gap: var(--space-xs);
  min-width: 0;
  max-width: 100%;
  padding-top: var(--space-sm);
  border-top: 1px solid var(--color-border-subtle);
}

.jobs-header h4 {
  margin: 0;
  color: var(--color-text-primary);
  font-size: var(--text-sm);
}

.context-job-card {
  display: grid;
  grid-template-columns: minmax(0, 1fr);
  gap: var(--space-xs);
  padding: var(--space-sm);
  border: 1px solid var(--color-border-subtle);
  border-radius: var(--radius-sm);
  background: var(--color-surface-elevated);
  min-width: 0;
  width: 100%;
  max-width: 100%;
  box-sizing: border-box;
}

.context-job-card__top {
  display: flex;
  flex-wrap: wrap;
  align-items: center;
  justify-content: space-between;
  gap: var(--space-xs);
}

.context-job-card__top strong {
  display: block;
  color: var(--color-text-primary);
  font-size: var(--text-xs);
}

.context-job-card__top small {
  display: block;
  color: var(--color-text-tertiary);
  font-size: 0.72rem;
  overflow-wrap: anywhere;
}

.context-job-card__goal {
  margin: 0;
  color: var(--color-text-secondary);
  font-size: var(--text-xs);
  line-height: var(--leading-sm);
}

.context-job-card__meta,
.candidate-meta-grid {
  display: flex;
  flex-wrap: wrap;
  gap: var(--space-sm);
  color: var(--color-text-tertiary);
  font-size: 0.72rem;
  min-width: 0;
  max-width: 100%;
}

.context-job-card__meta span,
.candidate-meta-grid span {
  min-width: 0;
  max-width: 100%;
  overflow-wrap: anywhere;
  word-break: break-word;
}

.candidate-outputs {
  display: grid;
  grid-template-columns: minmax(0, 1fr);
  gap: var(--space-xs);
  padding-top: var(--space-xs);
  border-top: 1px dashed var(--color-border-subtle);
}

.candidate-card {
  display: grid;
  grid-template-columns: 112px minmax(0, 1fr);
  gap: var(--space-sm);
  align-items: start;
  width: 100%;
  max-width: 100%;
  min-width: 0;
  box-sizing: border-box;
}

.candidate-thumb-btn {
  padding: 0;
  border: 1px solid var(--color-border-subtle);
  border-radius: var(--radius-sm);
  background: var(--color-surface-canvas);
  cursor: pointer;
  overflow: hidden;
}

.candidate-thumb {
  display: block;
  width: 112px;
  height: 112px;
  object-fit: cover;
}

.candidate-info {
  display: grid;
  gap: 6px;
  min-width: 0;
}

.candidate-actions {
  display: flex;
  flex-wrap: wrap;
  align-items: center;
  gap: var(--space-xs);
  min-width: 0;
  max-width: 100%;
}

.candidate-download-link {
  display: inline-flex;
  align-items: center;
  justify-content: center;
  min-height: 28px;
  padding: 0 10px;
  border: 1px solid var(--color-border-strong);
  border-radius: 6px;
  background: var(--color-surface-raised);
  color: var(--color-text-primary);
  font-size: 12px;
  font-weight: 600;
  text-decoration: none;
}

.candidate-download-link:hover {
  background: var(--color-action-soft);
}

.candidate-modal__actions {
  display: flex;
  align-items: center;
  gap: var(--space-xs);
}

.adoption-jump-link {
  display: inline-block;
  max-width: 100%;
  color: var(--color-action-primary);
  font-size: var(--text-xs);
  text-decoration: none;
  overflow-wrap: anywhere;
}

.candidate-modal-backdrop {
  position: fixed;
  inset: 0;
  z-index: 60;
  display: grid;
  place-items: center;
  padding: var(--space-md);
  background: rgba(8, 10, 14, 0.8);
}

.candidate-modal {
  display: grid;
  gap: var(--space-sm);
  max-width: min(92vw, 960px);
  max-height: 90vh;
  padding: var(--space-md);
  border: 1px solid var(--color-border-subtle);
  border-radius: var(--radius-md);
  background: var(--color-surface-panel);
  overflow: auto;
}

.candidate-modal__header,
.candidate-modal__meta {
  display: flex;
  flex-wrap: wrap;
  justify-content: space-between;
  align-items: center;
  gap: var(--space-sm);
  color: var(--color-text-secondary);
  font-size: var(--text-xs);
}

.candidate-modal__img {
  display: block;
  max-width: 100%;
  max-height: 70vh;
  margin: 0 auto;
  border-radius: var(--radius-sm);
  object-fit: contain;
}

.context-image-panel button,
.context-image-panel a,
.context-image-panel select,
.context-image-panel textarea,
.context-image-panel input {
  min-width: 0;
  max-width: 100%;
  box-sizing: border-box;
}

@media (max-width: 640px) {
  .candidate-card {
    grid-template-columns: 1fr;
  }

  .candidate-thumb {
    width: 100%;
    height: auto;
    max-height: 220px;
  }
}
</style>
