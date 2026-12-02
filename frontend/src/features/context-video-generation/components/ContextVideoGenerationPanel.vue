<script setup lang="ts">
import { computed, onBeforeUnmount, onMounted, ref, watch } from "vue";
import { RouterLink } from "vue-router";

import { UiAlert, UiButton, UiEmptyState, UiStatusBadge, UiTextarea } from "../../../design-system";
import { ApiError } from "../../../shared/api/client";
import { formatBytes } from "../../context-image-generation/model";
import { mediaGenerationApi } from "../../media-generation/api";
import {
  MEDIA_GENERATION_STATUS_LABELS,
  type MediaGenerationOutput,
  type VideoGenerationMode,
} from "../../media-generation/types";
import { formatDate } from "../../studio/format";
import type { MediaAsset } from "../../studio/types";
import { contextVideoGenerationApi } from "../api";
import {
  adoptionRoleForVideoTarget,
  defaultPurposeForVideoTarget,
  filterSelectableFrameMedia,
  formatVideoCostStatus,
  formatVideoEstimatedTime,
  isActiveVideoStatus,
  isVideoModelReady,
  resolveSelectedVideoModel,
  sizeOptionsForVideoModel,
  validateContextVideoSubmission,
  videoModelStatus,
  type ContextVideoTargetContext,
} from "../model";
import {
  CONTEXT_VIDEO_PURPOSE_LABELS,
  VIDEO_ADOPTION_ROLE_LABELS,
  VIDEO_GENERATION_MODE_LABELS,
  type ContextVideoCapability,
  type ContextVideoJob,
  type ContextVideoPurpose,
  type ContextVideoTargetType,
  type VideoCandidateAdoptionRole,
} from "../types";

const props = withDefaults(
  defineProps<{
    projectId: string;
    target: ContextVideoTargetContext;
    projectMedia: MediaAsset[];
    availableTargetTypes?: ContextVideoTargetType[];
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
  created: [{ job: ContextVideoJob }];
  adopted: [];
  "jobs-updated": [jobs: ContextVideoJob[]];
  "select-target-type": [targetType: ContextVideoTargetType];
}>();

const capability = ref<ContextVideoCapability | null>(null);
const capabilityLoading = ref(false);
const capabilityError = ref("");

const jobs = ref<ContextVideoJob[]>([]);
const jobsLoading = ref(false);
const jobsError = ref("");

const generationMode = ref<VideoGenerationMode>("TEXT_TO_VIDEO");
const goal = ref("");
const negativePrompt = ref("");
const selectedModelId = ref<string>("");
const selectedSizeKey = ref<string>("");
const durationSeconds = ref<number>(5);
const fps = ref<number>(30);
const audioEnabled = ref<boolean>(true);
const videoCount = ref<number>(1);
const seedInput = ref<string>("");
const outputFormat = ref<"mp4" | "webm">("mp4");
const firstFrameMediaId = ref<string>("");
const lastFrameMediaId = ref<string>("");
const advancedOpen = ref(false);

const idempotencyKey = ref("");
const submitting = ref(false);
const submitError = ref("");
const submitNotice = ref("");
const confirmationOpen = ref(false);

const jobActionBusyId = ref<string | null>(null);
const jobActionError = ref("");
const jobActionNotice = ref("");
const adoptingOutputId = ref<string | null>(null);
const rejectingOutputId = ref<string | null>(null);

let pollTimer: ReturnType<typeof setInterval> | null = null;

const models = computed(() => capability.value?.models ?? []);
const activeModel = computed(() =>
  resolveSelectedVideoModel(
    models.value,
    selectedModelId.value || null,
    capability.value?.default_model_id ?? null,
  ),
);
const activeModelStatus = computed(() =>
  activeModel.value ? videoModelStatus(activeModel.value) : null,
);
const selectableFrames = computed(() => filterSelectableFrameMedia(props.projectMedia));
const modeOptions = computed<VideoGenerationMode[]>(() => {
  const raw = activeModel.value?.capability_snapshot?.generation_modes;
  if (Array.isArray(raw) && raw.length > 0) return raw;
  return ["TEXT_TO_VIDEO", "IMAGE_TO_VIDEO", "FIRST_LAST_FRAME"];
});
const sizeOptions = computed(() => sizeOptionsForVideoModel(activeModel.value));
const currentSize = computed(() => {
  const found = sizeOptions.value.find(
    (opt) => `${opt.width}x${opt.height}` === selectedSizeKey.value,
  );
  return found ?? sizeOptions.value[0] ?? { label: "16:9 (960×540)", width: 960, height: 540 };
});
const durationOptions = computed<number[]>(() => {
  const raw = activeModel.value?.capability_snapshot?.duration_options_seconds;
  return Array.isArray(raw) && raw.length > 0 ? raw : [5];
});
const fpsOptions = computed<number[]>(() => {
  const raw = activeModel.value?.capability_snapshot?.fps_options;
  return Array.isArray(raw) && raw.length > 0 ? raw : [30];
});
const audioOptions = computed<boolean[]>(() => {
  const raw = activeModel.value?.capability_snapshot?.audio_options;
  return Array.isArray(raw) && raw.length > 0 ? raw : [true, false];
});
const countOptions = computed<number[]>(() => {
  const raw = activeModel.value?.capability_snapshot?.video_count_options;
  return Array.isArray(raw) && raw.length > 0 ? raw : [1];
});
const formatOptions = computed<Array<"mp4" | "webm">>(() => {
  const raw = activeModel.value?.capability_snapshot?.output_formats;
  if (Array.isArray(raw) && raw.length > 0) {
    return raw.filter((item): item is "mp4" | "webm" => item === "mp4" || item === "webm");
  }
  return ["mp4"];
});
const seedSupported = computed(
  () => activeModel.value?.capability_snapshot?.seed_supported !== false,
);

const purpose = computed<ContextVideoPurpose>(() =>
  defaultPurposeForVideoTarget(props.target.targetType),
);
const adoptionRole = computed<VideoCandidateAdoptionRole>(() =>
  adoptionRoleForVideoTarget(props.target.targetType),
);
const costDisplay = computed(() => formatVideoCostStatus(capability.value, activeModel.value));
const timeDisplay = computed(() => formatVideoEstimatedTime(capability.value));
const hasActiveJobs = computed(() => jobs.value.some((job) => isActiveVideoStatus(job.status)));

const submissionCheck = computed(() =>
  validateContextVideoSubmission({
    target: props.target,
    goal: goal.value,
    model: activeModel.value,
    generationMode: generationMode.value,
    firstFrameMediaId: firstFrameMediaId.value || null,
    lastFrameMediaId: lastFrameMediaId.value || null,
    loading: capabilityLoading.value,
    submitting: submitting.value,
    disabled: props.disabled,
  }),
);

function errorText(cause: unknown): string {
  if (cause instanceof ApiError) {
    return cause.requestId ? `${cause.message}（请求 ${cause.requestId}）` : cause.message;
  }
  return cause instanceof Error ? cause.message : "未知错误";
}

function mediaName(mediaId: string): string {
  return (
    selectableFrames.value.find((item) => item.id === mediaId)?.display_name ?? mediaId.slice(0, 8)
  );
}

function statusTone(status: string): "info" | "success" | "warning" | "danger" | "neutral" {
  if (status === "SUCCEEDED") return "success";
  if (status === "SIMULATED_SUCCEEDED") return "warning";
  if (status === "FAILED" || status === "DOWNLOAD_FAILED" || status === "TIMED_OUT") {
    return "danger";
  }
  if (status === "CANCELLED") return "neutral";
  return "info";
}

function syncDefaults() {
  if (!modeOptions.value.includes(generationMode.value)) {
    generationMode.value = modeOptions.value[0] ?? "TEXT_TO_VIDEO";
  }
  const firstSize = sizeOptions.value[0];
  if (
    firstSize &&
    !sizeOptions.value.some((opt) => `${opt.width}x${opt.height}` === selectedSizeKey.value)
  ) {
    selectedSizeKey.value = `${firstSize.width}x${firstSize.height}`;
  }
  if (!durationOptions.value.includes(durationSeconds.value)) {
    durationSeconds.value = durationOptions.value[0] ?? 5;
  }
  if (!fpsOptions.value.includes(fps.value)) {
    fps.value = fpsOptions.value[0] ?? 30;
  }
  if (!audioOptions.value.includes(audioEnabled.value)) {
    audioEnabled.value = audioOptions.value[0] ?? true;
  }
  if (!countOptions.value.includes(videoCount.value)) {
    videoCount.value = countOptions.value[0] ?? 1;
  }
  if (!formatOptions.value.includes(outputFormat.value)) {
    outputFormat.value = formatOptions.value[0] ?? "mp4";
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

async function loadCapability() {
  capabilityLoading.value = true;
  capabilityError.value = "";
  try {
    capability.value = await contextVideoGenerationApi.capability(props.projectId);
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
    const result = await contextVideoGenerationApi.listJobs(props.projectId, {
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
  idempotencyKey.value = idempotencyKey.value || contextVideoGenerationApi.newIdempotencyKey();
  const parsedSeed =
    seedSupported.value && seedInput.value.trim() !== "" ? Number(seedInput.value.trim()) : null;
  try {
    const created = await contextVideoGenerationApi.createJob(
      props.projectId,
      {
        target_type: props.target.targetType,
        target_id: props.target.targetId,
        target_version_id: props.target.targetVersionId,
        purpose: purpose.value,
        generation_mode: generationMode.value,
        goal: goal.value.trim(),
        negative_prompt: negativePrompt.value.trim(),
        first_frame_media_id:
          generationMode.value === "TEXT_TO_VIDEO" ? null : firstFrameMediaId.value || null,
        last_frame_media_id:
          generationMode.value === "FIRST_LAST_FRAME" ? lastFrameMediaId.value || null : null,
        width: currentSize.value.width,
        height: currentSize.value.height,
        duration_seconds: durationSeconds.value,
        fps: fps.value,
        audio_enabled: audioEnabled.value,
        video_count: videoCount.value,
        seed: Number.isInteger(parsedSeed) && parsedSeed !== null ? parsedSeed : null,
        output_format: outputFormat.value,
        model_id: selectedModelId.value || null,
      },
      idempotencyKey.value,
    );
    idempotencyKey.value = "";
    confirmationOpen.value = false;
    submitNotice.value = created.simulation_only
      ? "已创建本地模拟视频任务（SIMULATED_ONLY，不调用真实视频模型，不计费）。"
      : `已创建视频生成任务（状态：${MEDIA_GENERATION_STATUS_LABELS[created.status]}），刷新页面后仍可恢复。`;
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
    await mediaGenerationApi.cancelVideo(props.projectId, jobId);
    jobActionNotice.value = "视频任务已取消（已取消任务不可重试，如需继续请重新发起）。";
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
    await mediaGenerationApi.retryVideo(props.projectId, jobId, "创作者在制作台手动重试视频任务");
    jobActionNotice.value = "已重新排队执行视频任务。";
    await loadJobs();
  } catch (cause) {
    jobActionError.value = errorText(cause);
  } finally {
    jobActionBusyId.value = null;
  }
}

async function adoptOutput(job: ContextVideoJob, output: MediaGenerationOutput) {
  if (!props.target.targetVersionId) {
    jobActionError.value = "缺少当前目标版本，无法采用候选视频。";
    return;
  }
  adoptingOutputId.value = output.id;
  jobActionError.value = "";
  jobActionNotice.value = "";
  try {
    const adoption = await contextVideoGenerationApi.adoptCandidate(
      props.projectId,
      job.id,
      output.id,
      {
        adoption_role: adoptionRole.value,
        expected_target_version_id: props.target.targetVersionId,
        note: `标准制作台采用为 ${VIDEO_ADOPTION_ROLE_LABELS[adoptionRole.value]}`,
      },
      contextVideoGenerationApi.newIdempotencyKey("adopt-vid"),
    );
    const roleText =
      VIDEO_ADOPTION_ROLE_LABELS[adoption.adoption_role as VideoCandidateAdoptionRole] ??
      adoption.adoption_role;
    jobActionNotice.value = `已采用为「${roleText}」并写入正式视频绑定，刷新后关系保持。`;
    emit("adopted");
    await loadJobs();
  } catch (cause) {
    jobActionError.value = errorText(cause);
  } finally {
    adoptingOutputId.value = null;
  }
}

async function rejectOutput(job: ContextVideoJob, output: MediaGenerationOutput) {
  rejectingOutputId.value = output.id;
  jobActionError.value = "";
  jobActionNotice.value = "";
  try {
    await contextVideoGenerationApi.rejectCandidate(
      props.projectId,
      job.id,
      output.id,
      {
        adoption_role: adoptionRole.value,
        reason: "创作者放弃该视频候选",
      },
      contextVideoGenerationApi.newIdempotencyKey("reject-vid"),
    );
    jobActionNotice.value = "已标记放弃该候选视频，不影响正式业务版本。";
    await loadJobs();
  } catch (cause) {
    jobActionError.value = errorText(cause);
  } finally {
    rejectingOutputId.value = null;
  }
}

watch(
  () => [props.target.targetType, props.target.targetId, props.target.targetVersionId],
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
  <section class="context-video-panel" aria-labelledby="context-video-panel-title">
    <header v-if="!embedded" class="context-video-panel__header">
      <div>
        <p class="context-video-panel__eyebrow">OBJECT CONTEXT VIDEO GENERATION</p>
        <h3 id="context-video-panel-title">AI 视频生成</h3>
      </div>
      <div class="context-video-panel__badges">
        <UiStatusBadge tone="info" :label="target.targetLabel" />
        <UiStatusBadge
          :tone="target.targetVersionId ? 'info' : 'neutral'"
          :label="`当前版本：${target.versionLabel}`"
        />
        <UiStatusBadge
          v-if="activeModel?.simulation_only"
          tone="neutral"
          label="SIMULATED_ONLY · 非真实模型"
        />
      </div>
    </header>

    <div
      v-if="availableTargetTypes.length > 1"
      class="context-video-panel__switcher"
      role="group"
      aria-label="切换视频目标类型"
    >
      <button
        v-for="kind in availableTargetTypes"
        :key="kind"
        type="button"
        class="video-chip"
        :class="{ active: target.targetType === kind }"
        @click="emit('select-target-type', kind)"
      >
        {{ kind === "SHOT" ? "当前镜头" : "当前分镜" }}
      </button>
    </div>

    <UiAlert
      v-if="!embedded && target.missingReason"
      tone="warning"
      title="缺少当前镜头/分镜或正式版本"
      :message="target.missingReason"
    />

    <UiAlert
      v-if="capabilityError"
      tone="error"
      title="视频模型目录读取失败"
      :message="capabilityError"
    >
      <UiButton size="sm" variant="secondary" @click="loadCapability">重试读取</UiButton>
    </UiAlert>

    <div v-if="embedded && capability" class="context-video-panel__compact-status">
      <UiStatusBadge
        :tone="target.targetVersionId ? 'info' : 'neutral'"
        :label="`${target.targetLabel} · ${target.versionLabel}`"
      />
      <UiStatusBadge
        v-if="activeModel?.simulation_only"
        tone="neutral"
        label="SIMULATED · 非真实 Provider"
      />
      <UiStatusBadge
        v-else-if="activeModel && activeModelStatus?.ready"
        tone="success"
        :label="`${activeModel.display_name} · 可用`"
      />
      <UiStatusBadge
        v-else
        tone="neutral"
        :label="
          activeModel && activeModelStatus
            ? `视频模型不可用 · ${activeModelStatus.label}`
            : '视频模型不可用 / 未配置'
        "
      />
      <details
        v-if="!capability.external_video_provider_calls_allowed"
        class="context-video-panel__capability-details"
      >
        <summary>能力边界</summary>
        <p>
          {{
            capability.simulation_enabled
              ? "真实外部视频模型均未验证；当前仅测试环境 simulated_video，结果禁止作为正式成片。"
              : "真实视频模型与开发模拟均关闭，当前禁止提交视频任务。"
          }}
        </p>
      </details>
    </div>
    <UiAlert
      v-if="!embedded && capability && !capability.external_video_provider_calls_allowed"
      tone="info"
      title="视频能力边界提示"
      :message="
        capability.simulation_enabled
          ? '真实外部视频模型（Seedance/可灵/Wan/Vidu/MiniMax/PixVerse）均未验证且 fail-closed；当前仅在开发/测试环境显式开启本地 simulated_video，结果固定标记 SIMULATED 且禁止采用为正式成片。'
          : '真实外部视频模型均未开放且开发模拟已关闭，当前禁止提交视频任务。'
      "
    />

    <div class="context-video-panel__modes" role="group" aria-label="视频生成模式">
      <span class="video-field-label">
        生成模式（用途：{{ CONTEXT_VIDEO_PURPOSE_LABELS[purpose] }}）
      </span>
      <div class="video-chip-row">
        <button
          v-for="mode in modeOptions"
          :key="mode"
          type="button"
          class="video-chip"
          :class="{ active: generationMode === mode }"
          @click="generationMode = mode"
        >
          {{ VIDEO_GENERATION_MODE_LABELS[mode] }}
        </button>
      </div>
    </div>

    <div
      v-if="generationMode === 'IMAGE_TO_VIDEO' || generationMode === 'FIRST_LAST_FRAME'"
      class="video-frames-grid"
    >
      <label class="video-field-box">
        <span class="video-field-label">首帧图片（必选，仅限当前项目可用图片）</span>
        <select v-model="firstFrameMediaId" class="video-select">
          <option value="">请选择首帧图片…</option>
          <option v-for="media in selectableFrames" :key="media.id" :value="media.id">
            {{ media.display_name }}
          </option>
        </select>
      </label>

      <label v-if="generationMode === 'FIRST_LAST_FRAME'" class="video-field-box">
        <span class="video-field-label">尾帧图片（必选，仅限当前项目可用图片）</span>
        <select v-model="lastFrameMediaId" class="video-select">
          <option value="">请选择尾帧图片…</option>
          <option v-for="media in selectableFrames" :key="media.id" :value="media.id">
            {{ media.display_name }}
          </option>
        </select>
      </label>
    </div>

    <UiTextarea
      v-model="goal"
      label="描述镜头动态与运镜目标"
      placeholder="描述主体动作、镜头运动（推/拉/摇/移）、氛围节奏与声画要求……"
      :rows="3"
      :disabled="Boolean(target.missingReason) || submitting"
    />

    <div class="context-video-panel__summary-bar">
      <div class="video-summary-chip">
        <span>视频模型</span>
        <strong>
          {{
            activeModel
              ? `${activeModel.display_name}${activeModel.simulation_only ? "（SIMULATED）" : ""}`
              : "当前无可用视频模型"
          }}
        </strong>
        <UiStatusBadge
          v-if="activeModelStatus"
          :tone="activeModelStatus.tone"
          :label="activeModelStatus.label"
        />
      </div>
      <div class="video-summary-chip">
        <span>规格</span>
        <strong>
          {{ currentSize.label }} · {{ durationSeconds }}s · {{ fps }}fps ·
          {{ audioEnabled ? "含音轨" : "静音" }} · {{ videoCount }} 条
        </strong>
      </div>
      <UiButton size="sm" variant="secondary" @click="advancedOpen = !advancedOpen">
        {{ advancedOpen ? "收起参数与模型目录" : "展开参数与模型目录" }}
      </UiButton>
    </div>

    <div v-if="advancedOpen" class="context-video-panel__advanced">
      <div class="video-advanced-grid">
        <label class="video-field-box">
          <span class="video-field-label">服务端视频模型目录（未验证全部禁用）</span>
          <select v-model="selectedModelId" class="video-select">
            <option value="">
              自动选择（{{
                activeModelStatus?.ready ? activeModel?.display_name : "无可用默认模型"
              }}）
            </option>
            <option
              v-for="model in models"
              :key="model.id"
              :value="model.id"
              :disabled="!isVideoModelReady(model)"
            >
              {{ model.display_name }}（{{ model.provider_key }}） ·
              {{
                videoModelStatus(model).ready ? "可用" : `不可用：${videoModelStatus(model).label}`
              }}
            </option>
          </select>
        </label>

        <label class="video-field-box">
          <span class="video-field-label">画幅与分辨率</span>
          <select v-model="selectedSizeKey" class="video-select">
            <option
              v-for="opt in sizeOptions"
              :key="`${opt.width}x${opt.height}`"
              :value="`${opt.width}x${opt.height}`"
            >
              {{ opt.label }}
            </option>
          </select>
        </label>

        <label class="video-field-box">
          <span class="video-field-label">时长（秒）</span>
          <select v-model.number="durationSeconds" class="video-select">
            <option v-for="sec in durationOptions" :key="sec" :value="sec">{{ sec }} 秒</option>
          </select>
        </label>

        <label class="video-field-box">
          <span class="video-field-label">FPS</span>
          <select v-model.number="fps" class="video-select">
            <option v-for="rate in fpsOptions" :key="rate" :value="rate">{{ rate }} fps</option>
          </select>
        </label>

        <label class="video-field-box">
          <span class="video-field-label">音轨</span>
          <select v-model="audioEnabled" class="video-select">
            <option v-for="flag in audioOptions" :key="String(flag)" :value="flag">
              {{ flag ? "生成音轨" : "关闭音轨" }}
            </option>
          </select>
        </label>

        <label class="video-field-box">
          <span class="video-field-label">数量</span>
          <select v-model.number="videoCount" class="video-select">
            <option v-for="cnt in countOptions" :key="cnt" :value="cnt">{{ cnt }} 条</option>
          </select>
        </label>

        <label class="video-field-box">
          <span class="video-field-label">输出格式</span>
          <select v-model="outputFormat" class="video-select">
            <option v-for="fmt in formatOptions" :key="fmt" :value="fmt">
              {{ fmt.toUpperCase() }}
            </option>
          </select>
        </label>

        <label v-if="seedSupported" class="video-field-box">
          <span class="video-field-label">Seed（可选整数）</span>
          <input
            v-model="seedInput"
            class="video-select"
            type="number"
            min="0"
            placeholder="留空随机"
          />
        </label>
      </div>

      <div class="model-catalog" aria-label="服务端视频模型状态">
        <article v-for="model in models" :key="`catalog-${model.id}`">
          <div>
            <strong>{{ model.display_name }}</strong>
            <small>{{ model.provider_key }} · {{ model.model_key }}</small>
          </div>
          <UiStatusBadge
            :tone="videoModelStatus(model).tone"
            :label="videoModelStatus(model).label"
          />
        </article>
      </div>

      <UiTextarea
        v-model="negativePrompt"
        label="反向提示词（可选）"
        placeholder="需要避免的画面瑕疵……"
        :rows="2"
        :disabled="submitting"
      />
    </div>

    <div class="context-video-panel__footer">
      <div class="video-meta-notes">
        <p><strong>费用状态：</strong>{{ costDisplay }}</p>
        <p><strong>预计时间：</strong>{{ timeDisplay }}</p>
      </div>
      <UiButton
        variant="primary"
        :disabled="!submissionCheck.ok"
        :title="submissionCheck.reason ?? '预览并确认视频生成任务'"
        @click="requestSubmit"
      >
        {{ submitting ? "正在提交任务…" : requireConfirmation ? "预览并确认" : "创建视频生成任务" }}
      </UiButton>
    </div>

    <p v-if="!submissionCheck.ok && submissionCheck.reason" class="video-block-hint">
      当前不可提交：{{ submissionCheck.reason }}
    </p>

    <UiAlert v-if="submitError" tone="error" title="提交失败" :message="submitError" />
    <UiAlert v-if="submitNotice" tone="success" title="任务已创建" :message="submitNotice" />

    <section
      v-if="requireConfirmation && confirmationOpen"
      class="context-video-confirm"
      data-testid="context-video-confirmation"
    >
      <header>
        <strong>确认创建视频生成任务</strong>
        <span v-if="activeModel?.simulation_only">SIMULATED · 非真实视频模型</span>
        <span v-else>批准提交后才创建 ProductionTask / MediaGenerationJob</span>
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
        <dt>模式 / 用途</dt>
        <dd>
          {{ VIDEO_GENERATION_MODE_LABELS[generationMode] }} ·
          {{ CONTEXT_VIDEO_PURPOSE_LABELS[purpose] }}
        </dd>
        <dt>参数</dt>
        <dd>
          {{ currentSize.label }} · {{ durationSeconds }}s · {{ fps }}fps ·
          {{ audioEnabled ? "含音轨" : "静音" }} · {{ videoCount }} 条 · 格式
          {{ outputFormat.toUpperCase() }} · Seed
          {{ seedInput.trim() || "自动" }}
        </dd>
        <dt>首尾帧参考</dt>
        <dd>
          首帧
          {{ firstFrameMediaId ? mediaName(firstFrameMediaId) : "无" }}；尾帧
          {{ lastFrameMediaId ? mediaName(lastFrameMediaId) : "无" }}
        </dd>
        <dt>费用状态</dt>
        <dd>{{ costDisplay }}</dd>
        <dt>锁定风险</dt>
        <dd>本次只生成候选，不修改正式/锁定版本；采用仍需单独确认并校验版本锁。</dd>
      </dl>
      <div class="context-video-confirm__actions">
        <UiButton variant="primary" :disabled="!submissionCheck.ok || submitting" @click="submit">
          {{
            submitting
              ? "正在创建任务…"
              : activeModel?.simulation_only
                ? "确认创建模拟任务"
                : "确认创建真实任务"
          }}
        </UiButton>
        <UiButton variant="secondary" :disabled="submitting" @click="confirmationOpen = false">
          返回修改
        </UiButton>
      </div>
    </section>
    <UiAlert v-if="jobActionError" tone="error" title="操作失败" :message="jobActionError" />
    <UiAlert v-if="jobActionNotice" tone="success" title="操作已更新" :message="jobActionNotice" />

    <section class="context-video-panel__jobs" aria-label="当前对象视频任务与候选">
      <div class="video-jobs-header">
        <div>
          <h4>当前对象视频任务与候选（{{ jobs.length }}）</h4>
          <small v-if="hasActiveJobs" class="video-muted">
            存在执行中任务，每 4 秒同步真实服务端状态（不显示估算进度百分比）
          </small>
        </div>
        <UiButton size="sm" variant="secondary" :disabled="jobsLoading" @click="loadJobs(false)">
          {{ jobsLoading ? "刷新中…" : "刷新状态" }}
        </UiButton>
      </div>

      <UiAlert v-if="jobsError" tone="error" title="视频任务列表读取失败" :message="jobsError" />

      <UiEmptyState
        v-else-if="!jobsLoading && jobs.length === 0"
        title="当前对象还没有视频生成任务"
        description="提交后会持久化保存任务状态，刷新页面后仍可恢复查看。"
      />

      <ul v-else class="video-job-list">
        <li v-for="job in jobs" :key="job.id" class="video-job-card">
          <div class="video-job-card__top">
            <div>
              <strong>
                {{ VIDEO_GENERATION_MODE_LABELS[job.generation_mode] ?? job.generation_mode }} ·
                {{ job.display_name }}
              </strong>
              <small>
                {{ job.requested_size }} · {{ job.duration_seconds }}s · {{ job.fps }}fps ·
                {{ formatDate(job.created_at) }}
              </small>
            </div>
            <div class="video-job-actions">
              <UiStatusBadge
                :tone="statusTone(job.status)"
                :label="MEDIA_GENERATION_STATUS_LABELS[job.status] ?? job.status"
              />
              <UiStatusBadge v-if="job.simulation_only" tone="warning" label="SIMULATED" />
              <UiButton
                v-if="isActiveVideoStatus(job.status)"
                size="sm"
                variant="secondary"
                :disabled="jobActionBusyId === job.id"
                @click="cancelJob(job.id)"
              >
                取消
              </UiButton>
              <UiButton
                v-if="job.status === 'FAILED' || job.status === 'TIMED_OUT'"
                size="sm"
                variant="secondary"
                :disabled="jobActionBusyId === job.id"
                @click="retryJob(job.id)"
              >
                重试
              </UiButton>
              <span v-else-if="job.status === 'CANCELLED'" class="video-muted">
                已取消不可重试
              </span>
            </div>
          </div>

          <p v-if="job.goal" class="video-job-card__goal">{{ job.goal }}</p>

          <UiAlert
            v-if="job.error_summary"
            tone="error"
            :title="job.error_code || '执行失败'"
            :message="job.error_summary"
          />

          <div class="video-job-card__meta">
            <span>费用状态：{{ job.cost_status }}</span>
            <span>预计耗时：{{ job.estimated_time_note }}</span>
            <span v-if="job.provider_request_id">Request: {{ job.provider_request_id }}</span>
            <span v-else-if="job.simulation_only">无外部 Provider Request ID</span>
          </div>

          <div v-if="job.outputs.length > 0" class="video-outputs">
            <article v-for="output in job.outputs" :key="output.id" class="video-output-card">
              <video class="video-player" :src="output.content_url" controls preload="metadata" />
              <div class="video-output-info">
                <div class="video-job-card__meta">
                  <span>{{ output.width }}×{{ output.height }}</span>
                  <span>{{ output.output_format.toUpperCase() }}</span>
                  <span>{{ formatBytes(output.size_bytes) }}</span>
                  <span v-if="output.duration_ms">
                    {{ (output.duration_ms / 1000).toFixed(2) }}s
                  </span>
                  <span v-if="output.fps">{{ output.fps }}fps</span>
                  <span :title="output.sha256">SHA: {{ output.sha256.slice(0, 12) }}…</span>
                </div>

                <div class="video-output-actions">
                  <a
                    class="video-download-link"
                    :href="output.content_url"
                    :download="`video-${output.id.slice(0, 8)}.${output.output_format}`"
                  >
                    下载视频
                  </a>

                  <UiButton
                    v-if="job.status === 'SUCCEEDED' && !job.simulation_only"
                    size="sm"
                    variant="primary"
                    :disabled="adoptingOutputId === output.id || !target.targetVersionId"
                    @click="adoptOutput(job, output)"
                  >
                    {{ adoptingOutputId === output.id ? "正在采用…" : "采用到正式业务" }}
                  </UiButton>
                  <span v-else-if="job.simulation_only" class="video-muted">
                    模拟视频禁止采用为正式成片
                  </span>

                  <UiButton
                    size="sm"
                    variant="secondary"
                    :disabled="rejectingOutputId === output.id"
                    @click="rejectOutput(job, output)"
                  >
                    {{ rejectingOutputId === output.id ? "处理中…" : "放弃候选" }}
                  </UiButton>

                  <RouterLink
                    v-if="
                      job.adoptions.some((a) => a.output_id === output.id && a.status === 'ADOPTED')
                    "
                    class="video-download-link"
                    :to="{ name: 'project-storyboard', params: { projectId } }"
                  >
                    已采用并绑定 · 前往分镜工作台 →
                  </RouterLink>
                </div>
              </div>
            </article>
          </div>
        </li>
      </ul>
    </section>
  </section>
</template>

<style scoped>
.context-video-panel {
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

.context-video-panel > * {
  min-width: 0;
  max-width: 100%;
  box-sizing: border-box;
}

.context-video-panel__compact-status {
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

.context-video-panel__compact-status > * {
  min-width: 0;
  max-width: 100%;
}

.context-video-panel__capability-details {
  flex: 1 1 140px;
  min-width: 0;
  max-width: 100%;
  color: var(--color-text-tertiary);
  font-size: var(--text-xs);
}

.context-video-panel__capability-details summary {
  cursor: pointer;
  color: var(--color-text-secondary);
  font-weight: var(--weight-medium);
}

.context-video-panel__capability-details p {
  margin: 4px 0 0;
  overflow-wrap: anywhere;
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

.context-video-confirm {
  display: grid;
  gap: var(--space-sm);
  padding: var(--space-sm);
  border: 1px solid var(--color-warning-border);
  border-radius: var(--radius-sm);
  background: var(--color-warning-background);
}

.context-video-confirm header {
  display: flex;
  flex-wrap: wrap;
  align-items: baseline;
  justify-content: space-between;
  gap: var(--space-xs);
}

.context-video-confirm header strong {
  color: var(--color-text-primary);
  font-size: var(--text-sm);
}

.context-video-confirm header span {
  color: var(--color-warning-text);
  font-size: var(--text-xs);
  font-weight: var(--weight-semibold);
}

.context-video-confirm dl {
  display: grid;
  grid-template-columns: auto minmax(0, 1fr);
  gap: 5px var(--space-sm);
  margin: 0;
  color: var(--color-text-secondary);
  font-size: var(--text-xs);
}

.context-video-confirm dt {
  color: var(--color-text-tertiary);
}

.context-video-confirm dd {
  margin: 0;
  overflow-wrap: anywhere;
}

.context-video-confirm .confirm-code {
  color: var(--color-text-primary);
  font-family: var(--font-code);
}

.context-video-confirm__actions {
  display: flex;
  flex-wrap: wrap;
  gap: var(--space-xs);
}

.context-video-panel__header,
.context-video-panel__summary-bar,
.context-video-panel__footer,
.video-jobs-header,
.video-job-card__top {
  display: flex;
  flex-wrap: wrap;
  align-items: center;
  justify-content: space-between;
  gap: var(--space-sm);
}

.context-video-panel__eyebrow {
  margin: 0;
  color: var(--color-action-primary);
  font-family: var(--font-code);
  font-size: 0.65rem;
  font-weight: var(--weight-bold);
  letter-spacing: 0.06em;
}

.context-video-panel__header h3 {
  margin: 2px 0 0;
  color: var(--color-text-primary);
  font-size: var(--text-md);
}

.context-video-panel__badges,
.context-video-panel__switcher,
.video-chip-row,
.video-job-actions,
.video-output-actions {
  display: flex;
  flex-wrap: wrap;
  align-items: center;
  gap: var(--space-xs);
}

.video-field-label {
  display: block;
  margin-bottom: 4px;
  color: var(--color-text-secondary);
  font-size: var(--text-xs);
  font-weight: var(--weight-medium);
}

.video-chip {
  padding: 6px 12px;
  border: 1px solid var(--color-border-subtle);
  border-radius: var(--radius-sm);
  background: var(--color-surface-elevated);
  color: var(--color-text-secondary);
  font-size: var(--text-xs);
  cursor: pointer;
}

.video-chip.active {
  border-color: var(--color-action-primary);
  background: var(--color-action-soft);
  color: var(--color-text-primary);
  font-weight: var(--weight-semibold);
}

.video-frames-grid,
.video-advanced-grid {
  display: grid;
  grid-template-columns: repeat(auto-fit, minmax(170px, 1fr));
  gap: var(--space-sm);
}

.video-field-box {
  display: grid;
  min-width: 0;
}

.video-select {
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

.context-video-panel__summary-bar {
  padding: var(--space-sm);
  border: 1px solid var(--color-border-subtle);
  border-radius: var(--radius-sm);
  background: var(--color-surface-elevated);
}

.video-summary-chip {
  display: grid;
  gap: 2px;
  min-width: 0;
}

.video-summary-chip span {
  color: var(--color-text-tertiary);
  font-size: 0.7rem;
}

.video-summary-chip strong {
  color: var(--color-text-primary);
  font-size: var(--text-xs);
}

.context-video-panel__advanced {
  display: grid;
  gap: var(--space-sm);
  padding: var(--space-sm);
  border: 1px dashed var(--color-border-subtle);
  border-radius: var(--radius-sm);
}

.context-video-panel__footer,
.context-video-panel__jobs {
  min-width: 0;
  max-width: 100%;
  padding-top: var(--space-xs);
  border-top: 1px solid var(--color-border-subtle);
}

.video-meta-notes p {
  margin: 2px 0;
  color: var(--color-text-secondary);
  font-size: var(--text-xs);
}

.video-block-hint,
.video-muted {
  margin: 0;
  color: var(--color-text-tertiary);
  font-size: var(--text-xs);
}

.video-jobs-header h4 {
  margin: 0;
  color: var(--color-text-primary);
  font-size: var(--text-sm);
}

.video-job-list {
  display: grid;
  grid-template-columns: minmax(0, 1fr);
  gap: var(--space-xs);
  margin: 0;
  padding: 0;
  list-style: none;
  width: 100%;
  min-width: 0;
}

.video-job-card {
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

.video-job-card__top > div {
  flex: 1 1 150px;
  min-width: 0;
  max-width: 100%;
}

.video-job-card__top strong {
  display: block;
  color: var(--color-text-primary);
  font-size: var(--text-xs);
}

.video-job-card__top small {
  display: block;
  color: var(--color-text-tertiary);
  font-size: 0.72rem;
  overflow-wrap: anywhere;
}

.video-job-card__goal {
  margin: 0;
  color: var(--color-text-secondary);
  font-size: var(--text-xs);
}

.video-job-card__meta {
  display: flex;
  flex-wrap: wrap;
  gap: var(--space-sm);
  color: var(--color-text-tertiary);
  font-size: 0.72rem;
  min-width: 0;
  max-width: 100%;
}

.video-job-card__meta span {
  min-width: 0;
  max-width: 100%;
  overflow-wrap: anywhere;
  word-break: break-word;
}

.video-outputs {
  display: grid;
  grid-template-columns: minmax(0, 1fr);
  gap: var(--space-xs);
  padding-top: var(--space-xs);
  border-top: 1px dashed var(--color-border-subtle);
}

.video-output-card {
  display: grid;
  grid-template-columns: minmax(0, 1fr);
  gap: var(--space-xs);
  min-width: 0;
  width: 100%;
  max-width: 100%;
}

.video-player {
  width: 100%;
  max-width: 100%;
  border-radius: var(--radius-sm);
  background: #000;
}

.video-download-link {
  display: inline-block;
  min-width: 0;
  max-width: 100%;
  color: var(--color-action-primary);
  font-size: var(--text-xs);
  text-decoration: none;
  white-space: normal;
  overflow-wrap: anywhere;
}

.context-video-panel button,
.context-video-panel a,
.context-video-panel select,
.context-video-panel textarea,
.context-video-panel input {
  min-width: 0;
  max-width: 100%;
  box-sizing: border-box;
}
</style>
