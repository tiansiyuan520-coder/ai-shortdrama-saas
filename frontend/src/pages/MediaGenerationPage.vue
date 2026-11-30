<script setup lang="ts">
import { computed, onBeforeUnmount, onMounted, reactive, ref } from "vue";
import { useRoute } from "vue-router";

import {
  UiAlert,
  UiButton,
  UiEmptyState,
  UiErrorState,
  UiLoadingState,
  UiStatusBadge,
} from "../design-system";
import ProjectTabs from "../features/studio/components/ProjectTabs.vue";
import StudioPageHeader from "../features/studio/components/StudioPageHeader.vue";
import { governanceApi } from "../features/governance/api";
import type { PromptVersion, StablePrompt } from "../features/governance/types";
import { mediaGenerationApi } from "../features/media-generation/api";
import {
  MEDIA_EVENT_LABELS,
  MEDIA_GENERATION_STATUS_LABELS,
  type ImageGenerationJob,
  type ImageModel,
  type ImageProviderCapabilities,
  type MediaGenerationAttempt,
  type MediaGenerationEvent,
  type MediaGenerationOutput,
  type MediaGenerationStatus,
  type MediaProviderUsage,
  type VideoCapabilities,
  type VideoGenerationJob,
  type VideoGenerationMode,
  type VideoModel,
} from "../features/media-generation/types";
import { studioApi } from "../features/studio/api";
import { errorMessage } from "../features/studio/format";
import type { MediaAsset } from "../features/studio/types";
import { storyboardApi } from "../features/storyboard/api";
import type { WorkspaceItemKind } from "../features/storyboard/types";

const route = useRoute();
const projectId = computed(() => String(route.params.projectId ?? ""));
const mode = ref<"image" | "video">("image");
const loading = ref(true);
const loadError = ref("");
const actionError = ref("");
const notice = ref("");
const actionLoading = ref(false);
const capabilities = ref<ImageProviderCapabilities | null>(null);
const models = ref<ImageModel[]>([]);
const selectedModelId = ref("");
const prompts = ref<StablePrompt[]>([]);
const promptVersions = ref<PromptVersion[]>([]);
const selectedPromptId = ref("");
const targetVersionId = ref("");
const targetVersionError = ref("");
const jobs = ref<ImageGenerationJob[]>([]);
const selectedJobId = ref("");
const selectedJob = ref<ImageGenerationJob | null>(null);
const attempts = ref<MediaGenerationAttempt[]>([]);
const events = ref<MediaGenerationEvent[]>([]);
const outputs = ref<MediaGenerationOutput[]>([]);
const usageRows = ref<MediaProviderUsage[]>([]);
const videoCapabilities = ref<VideoCapabilities | null>(null);
const videoModels = ref<VideoModel[]>([]);
const selectedVideoModelId = ref("");
const videoJobs = ref<VideoGenerationJob[]>([]);
const selectedVideoJobId = ref("");
const selectedVideoJob = ref<VideoGenerationJob | null>(null);
const videoAttempts = ref<MediaGenerationAttempt[]>([]);
const videoEvents = ref<MediaGenerationEvent[]>([]);
const videoOutputs = ref<MediaGenerationOutput[]>([]);
const videoUsageRows = ref<MediaProviderUsage[]>([]);
const imageMedia = ref<MediaAsset[]>([]);
const pollTimer = window.setInterval(loadJobs, 2_000);
let disposed = false;

const form = reactive({
  preset: "2048x2048",
  outputFormat: "png",
  seed: "",
});
const videoForm = reactive({
  quality: "balanced",
  generationMode: "TEXT_TO_VIDEO" as VideoGenerationMode,
  preset: "960x540",
  outputFormat: "mp4",
  durationSeconds: 5,
  fps: 30,
  audioEnabled: true,
  videoCount: 1,
  seed: "",
  firstFrameMediaId: "",
  lastFrameMediaId: "",
});

const supportedTargetTypes = new Set(["ASSET", "SCENE", "SHOT", "STORYBOARD"]);
const eligiblePrompts = computed(() =>
  prompts.value.filter(
    (prompt) => supportedTargetTypes.has(prompt.target_type) && Boolean(prompt.current_version_id),
  ),
);
const selectedPrompt = computed(
  () => prompts.value.find((prompt) => prompt.id === selectedPromptId.value) ?? null,
);
const selectedVersion = computed(
  () =>
    promptVersions.value.find(
      (version) => version.id === selectedPrompt.value?.current_version_id,
    ) ?? null,
);
const selectedModel = computed(
  () => models.value.find((model) => model.id === selectedModelId.value) ?? null,
);
const selectedVideoModel = computed(
  () => videoModels.value.find((model) => model.id === selectedVideoModelId.value) ?? null,
);
const sizeOptions = computed(() => selectedModel.value?.capability_snapshot.size_options ?? []);
const formatOptions = computed(
  () => selectedModel.value?.capability_snapshot.output_formats ?? ["png"],
);
const canGenerate = computed(
  () =>
    Boolean(selectedModel.value) &&
    Boolean(selectedVersion.value) &&
    Boolean(selectedVersion.value?.adapter_key) &&
    Boolean(selectedVersion.value?.adapter_version) &&
    Boolean(targetVersionId.value) &&
    !actionLoading.value,
);
const activeJobCount = computed(
  () =>
    jobs.value.filter((job) =>
      ["QUEUED", "SUBMITTING", "SUBMITTED", "DOWNLOADING", "COMMITTING"].includes(job.status),
    ).length,
);
const videoActiveJobCount = computed(
  () =>
    videoJobs.value.filter((job) => ["QUEUED", "SIMULATING", "COMMITTING"].includes(job.status))
      .length,
);
const selectedJobActive = computed(() =>
  selectedJob.value
    ? ["QUEUED", "SUBMITTING", "SUBMITTED", "DOWNLOADING", "COMMITTING"].includes(
        selectedJob.value.status,
      )
    : false,
);
const selectedVideoJobActive = computed(() =>
  selectedVideoJob.value
    ? ["QUEUED", "SIMULATING", "COMMITTING"].includes(selectedVideoJob.value.status)
    : false,
);
const videoSizeOptions = computed(
  () => selectedVideoModel.value?.capability_snapshot.size_options ?? [],
);
const videoModeOptions = computed(
  () => selectedVideoModel.value?.capability_snapshot.generation_modes ?? [],
);
const videoDurationOptions = computed(
  () => selectedVideoModel.value?.capability_snapshot.duration_options_seconds ?? [],
);
const videoFpsOptions = computed(
  () => selectedVideoModel.value?.capability_snapshot.fps_options ?? [],
);
const availableVideoModels = computed(() => videoModels.value.filter((model) => model.available));
const videoAudioOptions = computed(
  () => selectedVideoModel.value?.capability_snapshot.audio_options ?? [],
);
const videoCountOptions = computed(
  () => selectedVideoModel.value?.capability_snapshot.video_count_options ?? [],
);
const videoFormats = computed(
  () => selectedVideoModel.value?.capability_snapshot.output_formats ?? ["mp4"],
);
const canGenerateVideo = computed(
  () =>
    Boolean(selectedVideoModel.value?.available) &&
    Boolean(selectedVersion.value) &&
    Boolean(targetVersionId.value) &&
    Boolean(videoCapabilities.value?.simulation_enabled) &&
    (videoForm.generationMode === "TEXT_TO_VIDEO" || Boolean(videoForm.firstFrameMediaId)) &&
    (videoForm.generationMode !== "FIRST_LAST_FRAME" || Boolean(videoForm.lastFrameMediaId)) &&
    !actionLoading.value,
);

function statusTone(status: MediaGenerationStatus) {
  if (status === "SUCCEEDED" || status === "SIMULATED_SUCCEEDED") return "success";
  if (status === "FAILED" || status === "DOWNLOAD_FAILED") return "danger";
  if (status === "TIMED_OUT") return "danger";
  if (status === "CANCELLED") return "neutral";
  if (status === "QUEUED") return "warning";
  return "info";
}

function formatDate(value: string | null) {
  if (!value) return "—";
  return new Intl.DateTimeFormat("zh-CN", {
    month: "2-digit",
    day: "2-digit",
    hour: "2-digit",
    minute: "2-digit",
    second: "2-digit",
  }).format(new Date(value));
}

function eventLabel(eventType: string) {
  return MEDIA_EVENT_LABELS[eventType] ?? eventType;
}

function jobModelName(job: ImageGenerationJob | VideoGenerationJob) {
  const value = job.capability_snapshot.display_name;
  return typeof value === "string" ? value : job.model_key;
}

function selectModel(modelId: string) {
  selectedModelId.value = modelId;
  const model = models.value.find((item) => item.id === modelId);
  const sizes = model?.capability_snapshot.size_options ?? [];
  if (sizes[0] && !sizes.some((size) => `${size.width}x${size.height}` === form.preset)) {
    form.preset = `${sizes[0].width}x${sizes[0].height}`;
  }
  const formats = model?.capability_snapshot.output_formats ?? ["png"];
  if (!formats.includes(form.outputFormat)) form.outputFormat = formats[0] ?? "png";
}

function selectVideoModel(modelId: string) {
  selectedVideoModelId.value = modelId;
  const model = videoModels.value.find((item) => item.id === modelId);
  const capability = model?.capability_snapshot;
  if (!capability) return;
  const size = capability.size_options[0];
  if (size) videoForm.preset = `${size.width}x${size.height}`;
  videoForm.durationSeconds = capability.duration_options_seconds[0] ?? videoForm.durationSeconds;
  videoForm.fps = capability.fps_options[0] ?? videoForm.fps;
  videoForm.audioEnabled = capability.audio_options[0] ?? false;
  videoForm.videoCount = capability.video_count_options[0] ?? 1;
  videoForm.outputFormat = capability.output_formats[0] ?? "mp4";
  videoForm.generationMode = capability.generation_modes[0] ?? "TEXT_TO_VIDEO";
}

function selectVideoStrategy(strategy: "speed" | "quality" | "manual") {
  videoForm.quality = strategy;
  if (strategy !== "manual" && videoModels.value.length === 1) {
    selectVideoModel(videoModels.value[0]?.id ?? "");
  }
}

function selectVideoMode(nextMode: VideoGenerationMode) {
  videoForm.generationMode = nextMode;
  if (nextMode === "TEXT_TO_VIDEO") {
    videoForm.firstFrameMediaId = "";
    videoForm.lastFrameMediaId = "";
  } else if (nextMode === "IMAGE_TO_VIDEO") {
    videoForm.lastFrameMediaId = "";
  }
}

async function resolveTargetVersion(prompt: StablePrompt) {
  targetVersionError.value = "";
  targetVersionId.value = "";
  try {
    if (prompt.target_type === "ASSET") {
      const asset = await studioApi.getAsset(prompt.target_id);
      targetVersionId.value = asset.current_version_id ?? "";
    } else {
      const kind = prompt.target_type.toLowerCase() as WorkspaceItemKind;
      const row = await storyboardApi.get(projectId.value, kind, prompt.target_id);
      targetVersionId.value = row.current_version_id ?? "";
    }
    if (!targetVersionId.value) {
      targetVersionError.value = "目标对象没有 current version，不能生成。";
    }
  } catch (cause) {
    targetVersionError.value = errorMessage(cause);
  }
}

async function selectPrompt(promptId: string) {
  selectedPromptId.value = promptId;
  promptVersions.value = [];
  targetVersionId.value = "";
  targetVersionError.value = "";
  const prompt = prompts.value.find((item) => item.id === promptId);
  if (!prompt) return;
  try {
    const versions = await governanceApi.listPromptVersions(projectId.value, prompt.id);
    if (disposed) return;
    promptVersions.value = versions;
    await resolveTargetVersion(prompt);
  } catch (cause) {
    if (!disposed) targetVersionError.value = errorMessage(cause);
  }
}

async function loadContext() {
  loading.value = true;
  loadError.value = "";
  try {
    const [provider, promptRows, modelResult, videoProvider, videoModelResult, mediaResult] =
      await Promise.all([
        mediaGenerationApi.capabilities(projectId.value),
        governanceApi.listPrompts(projectId.value),
        mediaGenerationApi.listModels(projectId.value),
        mediaGenerationApi.videoCapabilities(projectId.value),
        mediaGenerationApi.listVideoModels(projectId.value),
        studioApi.listMedia(projectId.value, "image"),
      ]);
    if (disposed) return;
    capabilities.value = provider;
    models.value = modelResult.items;
    videoCapabilities.value = videoProvider;
    videoModels.value = videoModelResult.items;
    imageMedia.value = mediaResult.items;
    prompts.value = promptRows;
    if (!selectedModelId.value && models.value.length) {
      selectModel(modelResult.default_model_id ?? models.value[0]?.id ?? "");
    }
    if (!selectedPromptId.value && eligiblePrompts.value[0]) {
      await selectPrompt(eligiblePrompts.value[0].id);
    }
    if (!selectedVideoModelId.value && videoModelResult.default_model_id) {
      selectVideoModel(videoModelResult.default_model_id);
    }
  } catch (cause) {
    if (!disposed) loadError.value = errorMessage(cause);
  } finally {
    if (!disposed) loading.value = false;
  }
}

async function loadJobs() {
  if (disposed || !projectId.value) return;
  try {
    const [result, videoResult] = await Promise.all([
      mediaGenerationApi.listJobs(projectId.value),
      mediaGenerationApi.listVideoJobs(projectId.value),
    ]);
    if (disposed) return;
    jobs.value = result.items;
    videoJobs.value = videoResult.items;
    if (!selectedJobId.value && result.items[0]) {
      await selectJob(result.items[0].id);
    } else if (selectedJobId.value) {
      const matching = result.items.find((job) => job.id === selectedJobId.value);
      if (matching) selectedJob.value = matching;
      if (selectedJobActive.value) await loadJobDetail(selectedJobId.value);
    }
    if (!selectedVideoJobId.value && videoResult.items[0]) {
      await selectVideoJob(videoResult.items[0].id);
    } else if (selectedVideoJobId.value) {
      const matching = videoResult.items.find((job) => job.id === selectedVideoJobId.value);
      if (matching) selectedVideoJob.value = matching;
      if (selectedVideoJobActive.value) await loadVideoJobDetail(selectedVideoJobId.value);
    }
  } catch (cause) {
    if (!disposed && !loadError.value) loadError.value = errorMessage(cause);
  }
}

async function loadVideoJobDetail(jobId: string) {
  const [job, attemptRows, eventRows, outputRows, providerUsage] = await Promise.all([
    mediaGenerationApi.getVideoJob(projectId.value, jobId),
    mediaGenerationApi.listVideoAttempts(projectId.value, jobId),
    mediaGenerationApi.listVideoEvents(projectId.value, jobId),
    mediaGenerationApi.listVideoOutputs(projectId.value, jobId),
    mediaGenerationApi.listVideoUsage(projectId.value, jobId),
  ]);
  if (disposed || selectedVideoJobId.value !== jobId) return;
  selectedVideoJob.value = job;
  videoAttempts.value = attemptRows;
  videoEvents.value = eventRows;
  videoOutputs.value = outputRows;
  videoUsageRows.value = providerUsage;
}

async function loadJobDetail(jobId: string) {
  const [job, attemptRows, eventRows, outputRows, providerUsage] = await Promise.all([
    mediaGenerationApi.getJob(projectId.value, jobId),
    mediaGenerationApi.listAttempts(projectId.value, jobId),
    mediaGenerationApi.listEvents(projectId.value, jobId),
    mediaGenerationApi.listOutputs(projectId.value, jobId),
    mediaGenerationApi.listUsage(projectId.value, jobId),
  ]);
  if (disposed || selectedJobId.value !== jobId) return;
  selectedJob.value = job;
  attempts.value = attemptRows;
  events.value = eventRows;
  outputs.value = outputRows;
  usageRows.value = providerUsage;
}

async function selectJob(jobId: string) {
  selectedJobId.value = jobId;
  selectedJob.value = jobs.value.find((job) => job.id === jobId) ?? null;
  try {
    await loadJobDetail(jobId);
  } catch (cause) {
    actionError.value = errorMessage(cause);
  }
}

async function selectVideoJob(jobId: string) {
  selectedVideoJobId.value = jobId;
  selectedVideoJob.value = videoJobs.value.find((job) => job.id === jobId) ?? null;
  try {
    await loadVideoJobDetail(jobId);
  } catch (cause) {
    actionError.value = errorMessage(cause);
  }
}

async function createJob() {
  if (!canGenerate.value || !selectedVersion.value) return;
  const model = selectedModel.value;
  if (!model) return;
  actionError.value = "";
  notice.value = "";
  actionLoading.value = true;
  try {
    const [width, height] = form.preset.split("x").map(Number);
    const seed = form.seed.trim() ? Number(form.seed) : null;
    const job = await mediaGenerationApi.createJob(
      projectId.value,
      {
        prompt_version_id: selectedVersion.value.id,
        target_type: selectedPrompt.value?.target_type,
        target_id: selectedPrompt.value?.target_id,
        target_version_id: targetVersionId.value,
        model_id: model.id,
        width,
        height,
        seed,
        output_format: form.outputFormat,
      },
      crypto.randomUUID(),
    );
    notice.value = `真实 ${model.display_name} 图片任务已进入 PostgreSQL 队列，等待 production-worker 领取。`;
    await loadJobs();
    await selectJob(job.id);
  } catch (cause) {
    actionError.value = errorMessage(cause);
  } finally {
    actionLoading.value = false;
  }
}

async function createVideoJob() {
  if (!canGenerateVideo.value || !selectedVersion.value || !selectedVideoModel.value) return;
  const [width, height] = videoForm.preset.split("x").map(Number);
  actionError.value = "";
  notice.value = "";
  actionLoading.value = true;
  try {
    const job = await mediaGenerationApi.createVideoJob(
      projectId.value,
      {
        prompt_version_id: selectedVersion.value.id,
        target_type: selectedPrompt.value?.target_type,
        target_id: selectedPrompt.value?.target_id,
        target_version_id: targetVersionId.value,
        model_id: selectedVideoModel.value.id,
        generation_mode: videoForm.generationMode,
        first_frame_media_id: videoForm.firstFrameMediaId || null,
        last_frame_media_id: videoForm.lastFrameMediaId || null,
        width,
        height,
        duration_seconds: videoForm.durationSeconds,
        fps: videoForm.fps,
        audio_enabled: videoForm.audioEnabled,
        video_count: videoForm.videoCount,
        seed: videoForm.seed.trim() ? Number(videoForm.seed) : null,
        output_format: videoForm.outputFormat,
      },
      crypto.randomUUID(),
    );
    notice.value =
      "SIMULATED：模拟视频任务已进入 PostgreSQL；未调用真实视频 Provider，不产生真实费用。";
    await loadJobs();
    await selectVideoJob(job.id);
  } catch (cause) {
    actionError.value = errorMessage(cause);
  } finally {
    actionLoading.value = false;
  }
}

async function cancelSelected() {
  if (!selectedJob.value) return;
  if (!window.confirm("取消后不会把外部已收单的生成伪装成未发生，确认取消？")) return;
  await runJobAction(async () => {
    await mediaGenerationApi.cancel(projectId.value, selectedJob.value!.id);
    notice.value = "取消请求已持久化；Provider 已收单时不会伪造退款或回滚。";
  });
}

async function retrySelected() {
  if (!selectedJob.value) return;
  await runJobAction(async () => {
    await mediaGenerationApi.retry(
      projectId.value,
      selectedJob.value!.id,
      "用户确认上次 Provider 请求未收费且未收单",
    );
    notice.value = "任务已重新排队；若服务端发现提交结果未知会明确拒绝。";
  });
}

async function retryDownload() {
  if (!selectedJob.value) return;
  await runJobAction(async () => {
    await mediaGenerationApi.retryDownload(
      projectId.value,
      selectedJob.value!.id,
      "仅重试已保存的 Provider 结果下载",
    );
    notice.value = "只重试下载，不会再次调用 Provider。";
  });
}

async function cancelSelectedVideo() {
  if (!selectedVideoJob.value) return;
  if (!window.confirm("取消只终止本地模拟任务；已完成的模拟文件不会被冒充为真实生成，确认取消？")) {
    return;
  }
  await runVideoJobAction(async () => {
    await mediaGenerationApi.cancelVideo(projectId.value, selectedVideoJob.value!.id);
    notice.value = "模拟视频任务已取消；未调用任何外部视频 Provider。";
  });
}

async function retrySelectedVideo() {
  if (!selectedVideoJob.value) return;
  await runVideoJobAction(async () => {
    await mediaGenerationApi.retryVideo(
      projectId.value,
      selectedVideoJob.value!.id,
      "重试失败或超时的本地模拟任务",
    );
    notice.value = "模拟视频任务已重新排队；不会调用真实视频 Provider。";
  });
}

async function runJobAction(action: () => Promise<void>) {
  actionLoading.value = true;
  actionError.value = "";
  notice.value = "";
  try {
    await action();
    await loadJobs();
    if (selectedJobId.value) await loadJobDetail(selectedJobId.value);
  } catch (cause) {
    actionError.value = errorMessage(cause);
  } finally {
    actionLoading.value = false;
  }
}

async function runVideoJobAction(action: () => Promise<void>) {
  actionLoading.value = true;
  actionError.value = "";
  notice.value = "";
  try {
    await action();
    await loadJobs();
    if (selectedVideoJobId.value) await loadVideoJobDetail(selectedVideoJobId.value);
  } catch (cause) {
    actionError.value = errorMessage(cause);
  } finally {
    actionLoading.value = false;
  }
}

onMounted(async () => {
  await loadContext();
  await loadJobs();
});

onBeforeUnmount(() => {
  disposed = true;
  window.clearInterval(pollTimer);
});
</script>

<template>
  <section class="media-generation-page">
    <div class="breadcrumb-row">
      <RouterLink :to="{ name: 'project-detail', params: { projectId } }">
        ← 返回项目概览
      </RouterLink>
      <ProjectTabs :project-id="projectId" />
    </div>

    <StudioPageHeader
      eyebrow="CREATE / IMAGE + VIDEO GENERATION"
      title="AI 图片与视频生成"
      description="图片使用真实已验证 Provider；视频本阶段仅为显式本地模拟。页面只展示 PostgreSQL 中的真实 Job、Attempt、Event、Usage、Media 与 Artifact，不显示随机进度。"
    />

    <UiAlert v-if="actionError" tone="error" title="操作未完成" :message="actionError" closable />
    <UiAlert v-if="notice" tone="success" title="已记录" :message="notice" closable />
    <UiLoadingState v-if="loading" title="正在读取 Provider 与 Prompt" />
    <UiErrorState v-else-if="loadError" title="AI 生成页面加载失败" :description="loadError">
      <UiButton variant="secondary" @click="loadContext">重新加载</UiButton>
    </UiErrorState>

    <template v-else>
      <nav class="generation-kind-switch" aria-label="生成类型">
        <button type="button" :class="{ active: mode === 'image' }" @click="mode = 'image'">
          图片生成
          <small>真实 Provider</small>
        </button>
        <button type="button" :class="{ active: mode === 'video' }" @click="mode = 'video'">
          视频模拟
          <small>SIMULATED · 不调用外部视频 API</small>
        </button>
      </nav>
      <div v-if="mode === 'image'" class="generation-kind-content">
        <UiAlert
          v-if="!models.length"
          tone="warning"
          title="NO_VERIFIED_IMAGE_MODEL"
          message="当前项目没有已验证、已启用且服务端允许的图片模型。系统不会自动 fallback 或使用 Mock、DeepSeek、测试图片冒充真实结果。"
        />
        <section v-if="capabilities" class="provider-config-card" aria-label="图片 Provider 配置">
          <div>
            <p class="eyebrow">SERVER IMAGE MODEL REGISTRY</p>
            <h2>{{ selectedModel?.display_name || "没有已验证模型" }}</h2>
            <p v-if="selectedModel">
              {{ selectedModel.provider_key }} · {{ selectedModel.provider_model_key }}
            </p>
            <p>{{ selectedModel?.endpoint_url || "模型 endpoint 未配置" }}</p>
          </div>
          <UiStatusBadge
            :tone="selectedModel?.provider_configured ? 'success' : 'danger'"
            :label="
              selectedModel?.provider_configured
                ? selectedModel.verification_status
                : 'PENDING_PROVIDER_CONFIG'
            "
          />
          <dl>
            <div>
              <dt>可用模型</dt>
              <dd>{{ models.length }}</dd>
            </div>
            <div>
              <dt>项目并发</dt>
              <dd>{{ activeJobCount }} / {{ capabilities.limits.max_active_jobs_per_project }}</dd>
            </div>
            <div>
              <dt>单日上限</dt>
              <dd>{{ capabilities.limits.daily_job_limit_per_project }}</dd>
            </div>
            <div>
              <dt>价格状态</dt>
              <dd>{{ selectedModel?.pricing_status ?? "UNPRICED" }}</dd>
            </div>
            <div>
              <dt>输出</dt>
              <dd>
                {{ selectedModel?.capability_snapshot.supports_edit ? "生成 / 编辑" : "文生图" }}
              </dd>
            </div>
          </dl>
        </section>

        <div class="media-generation-grid">
          <section class="generation-form-panel" aria-label="创建图片生成任务">
            <header>
              <p class="eyebrow">GENERATION REQUEST</p>
              <h2>从当前 Prompt 发起</h2>
            </header>
            <UiEmptyState
              v-if="!eligiblePrompts.length"
              title="没有可生成的当前 Prompt"
              description="先创建目标为 Asset/Scene/Shot/Storyboard 的 Prompt，并使用已注册的图片 Adapter 创建 current 版本。"
            >
              <RouterLink
                class="button-secondary"
                :to="{ name: 'project-production-review', params: { projectId } }"
              >
                前往 Prompt 与审核
              </RouterLink>
            </UiEmptyState>
            <template v-else>
              <label class="field-stack">
                <span>服务端模型</span>
                <select
                  :value="selectedModelId"
                  @change="selectModel(($event.target as HTMLSelectElement).value)"
                >
                  <option v-for="model in models" :key="model.id" :value="model.id">
                    {{ model.display_name }} · {{ model.provider_key }} · {{ model.pricing_status }}
                  </option>
                </select>
              </label>
              <div v-if="selectedModel" class="model-capabilities">
                <UiStatusBadge
                  tone="success"
                  :label="`已验证 · ${selectedModel.verification_status}`"
                />
                <span>{{
                  selectedModel.capability_snapshot.reference_images
                    ? `参考图最多 ${selectedModel.capability_snapshot.reference_images_max} 张`
                    : "纯文生图"
                }}</span>
                <span>{{
                  selectedModel.capability_snapshot.supports_text_rendering
                    ? "文字渲染"
                    : "普通画面"
                }}</span>
                <span>{{
                  selectedModel.capability_snapshot.supports_transparent_background
                    ? "支持透明背景"
                    : "不透明背景"
                }}</span>
              </div>
              <label class="field-stack">
                <span>Prompt</span>
                <select
                  :value="selectedPromptId"
                  @change="selectPrompt(($event.target as HTMLSelectElement).value)"
                >
                  <option v-for="prompt in eligiblePrompts" :key="prompt.id" :value="prompt.id">
                    {{ prompt.name }} · {{ prompt.target_type }}
                  </option>
                </select>
              </label>
              <div v-if="selectedPrompt && selectedVersion" class="prompt-summary">
                <strong
                  >v{{ selectedVersion.version_no }} · {{ selectedVersion.adapter_key }}</strong
                >
                <p>{{ selectedVersion.instruction }}</p>
                <span>目标版本 {{ targetVersionId || "未解析" }}</span>
              </div>
              <UiAlert
                v-if="targetVersionError"
                tone="warning"
                title="目标版本不可用"
                :message="targetVersionError"
              />
              <div class="generation-controls">
                <label class="field-stack">
                  <span>画幅</span>
                  <select v-model="form.preset">
                    <option
                      v-for="size in sizeOptions"
                      :key="`${size.width}x${size.height}`"
                      :value="`${size.width}x${size.height}`"
                    >
                      {{ size.label }} · {{ size.width }} × {{ size.height }}
                    </option>
                  </select>
                </label>
                <label class="field-stack">
                  <span>格式</span>
                  <select v-model="form.outputFormat">
                    <option v-for="format in formatOptions" :key="format" :value="format">
                      {{ format.toUpperCase() }}
                    </option>
                  </select>
                </label>
                <label class="field-stack">
                  <span>Seed（可选）</span>
                  <input
                    v-model="form.seed"
                    type="number"
                    min="0"
                    :disabled="!selectedModel?.capability_snapshot.seed_supported"
                    placeholder="Provider 默认"
                  />
                </label>
              </div>
              <UiButton
                class="generate-button"
                :disabled="!canGenerate"
                :title="
                  selectedModel?.provider_configured
                    ? '提交真实 Provider 调用'
                    : 'Provider 凭据未配置'
                "
                @click="createJob"
              >
                生成 1 张真实图片
              </UiButton>
              <p class="cost-note">
                每次提交会真实消耗所选模型额度；结算成本以 Provider 账单为准，当前状态为
                {{ selectedModel?.pricing_status ?? "UNPRICED" }}。
              </p>
            </template>
          </section>

          <section class="generation-history-panel" aria-label="图片生成任务列表">
            <header>
              <div>
                <p class="eyebrow">POSTGRES JOB HISTORY</p>
                <h2>生成记录</h2>
              </div>
              <span>{{ jobs.length }} 项</span>
            </header>
            <UiEmptyState
              v-if="!jobs.length"
              title="还没有图片生成任务"
              description="创建任务后，Job、ProductionTask、Attempt 和事件会从数据库读取。"
            />
            <button
              v-for="job in jobs"
              v-else
              :key="job.id"
              type="button"
              class="generation-job-card"
              :class="{ active: job.id === selectedJobId }"
              @click="selectJob(job.id)"
            >
              <span>
                <UiStatusBadge
                  :tone="statusTone(job.status)"
                  :label="MEDIA_GENERATION_STATUS_LABELS[job.status]"
                />
                <small>{{ jobModelName(job) }}</small>
              </span>
              <strong
                >{{ job.requested_size }} · {{ job.provider_key }} · {{ job.model_key }}</strong
              >
              <span>{{ formatDate(job.created_at) }}</span>
            </button>
          </section>
        </div>

        <section v-if="selectedJob" class="generation-detail-panel" aria-label="生成任务详情">
          <header>
            <div>
              <p class="eyebrow">JOB / {{ selectedJob.id }}</p>
              <h2>{{ jobModelName(selectedJob) }} · {{ selectedJob.requested_size }}</h2>
              <p>
                创建 {{ formatDate(selectedJob.created_at) }} · Provider 返回
                {{ selectedJob.provider_request_id || "等待 request id" }}
              </p>
            </div>
            <div class="job-actions">
              <UiButton
                v-if="selectedJobActive"
                variant="danger"
                size="sm"
                :disabled="actionLoading"
                @click="cancelSelected"
              >
                取消
              </UiButton>
              <UiButton
                v-if="selectedJob.status === 'DOWNLOAD_FAILED'"
                variant="secondary"
                size="sm"
                :disabled="actionLoading"
                @click="retryDownload"
              >
                仅重试下载
              </UiButton>
              <UiButton
                v-if="selectedJob.status === 'FAILED'"
                variant="secondary"
                size="sm"
                :disabled="actionLoading"
                @click="retrySelected"
              >
                确认未收单后重试
              </UiButton>
            </div>
          </header>

          <UiAlert
            v-if="selectedJob.error_code"
            tone="error"
            title="真实错误"
            :message="`${selectedJob.error_code} · ${selectedJob.error_summary ?? ''}`"
          />

          <div class="job-fact-grid">
            <div>
              <span>ProductionTask</span><code>{{ selectedJob.production_task_id }}</code>
            </div>
            <div>
              <span>PromptVersion</span><code>{{ selectedJob.prompt_version_id }}</code>
            </div>
            <div>
              <span>请求摘要</span><code>{{ selectedJob.request_digest }}</code>
            </div>
            <div>
              <span>提交时间</span><strong>{{ formatDate(selectedJob.submitted_at) }}</strong>
            </div>
            <div>
              <span>完成时间</span><strong>{{ formatDate(selectedJob.completed_at) }}</strong>
            </div>
            <div><span>成本状态</span><strong>UNPRICED</strong></div>
          </div>

          <div class="job-output-grid">
            <article class="preview-panel">
              <header>
                <div>
                  <p class="eyebrow">AUTHENTIC ARTIFACT OUTPUT</p>
                  <h3>真实图片结果</h3>
                </div>
                <UiStatusBadge
                  :tone="outputs.length ? 'success' : 'warning'"
                  :label="outputs.length ? '已提交' : '尚无输出'"
                />
              </header>
              <img
                v-for="output in outputs"
                :key="output.id"
                :src="output.content_url"
                :alt="`真实生成图片 ${output.width}×${output.height}`"
              />
              <UiEmptyState
                v-if="!outputs.length"
                title="结果尚未提交"
                description="页面不会用占位图或随机进度伪装生成。"
              />
              <div v-for="output in outputs" :key="`${output.id}-facts`" class="output-facts">
                <span>{{ output.mime_type }} · {{ output.width }}×{{ output.height }}</span>
                <code>SHA-256 {{ output.sha256 }}</code>
                <code>Media {{ output.media_id }}</code>
                <code>Artifact {{ output.artifact_version_id }}</code>
                <a :href="output.content_url" download>下载真实图片</a>
              </div>
            </article>

            <aside class="attempt-panel">
              <header>
                <p class="eyebrow">ATTEMPTS / USAGE</p>
                <h3>执行事实</h3>
              </header>
              <div v-for="attempt in attempts" :key="attempt.id" class="attempt-row">
                <span>#{{ attempt.attempt_no }} · {{ attempt.status }}</span>
                <strong>{{ attempt.duration_ms ?? "—" }} ms</strong>
                <small>
                  HTTP {{ attempt.http_status ?? "—" }} ·
                  {{ attempt.error_code || "无错误" }}
                </small>
              </div>
              <div v-for="usage in usageRows" :key="usage.id" class="usage-card">
                <strong>
                  {{ usage.generated_images }} 图 · {{ usage.total_tokens }} Token ·
                  {{ usage.execution_ms }} ms
                </strong>
                <span>{{ usage.width }}×{{ usage.height }} · {{ usage.cost_status }}</span>
              </div>
            </aside>
          </div>

          <section class="event-timeline" aria-label="生成事件时间线">
            <header>
              <p class="eyebrow">APPEND-ONLY EVENTS</p>
              <h3>事件时间线</h3>
            </header>
            <ol>
              <li v-for="event in events" :key="event.id">
                <span>{{ event.seq }}</span>
                <div>
                  <strong>{{ eventLabel(event.event_type) }}</strong>
                  <p>{{ formatDate(event.created_at) }} · {{ event.actor_ref }}</p>
                </div>
              </li>
            </ol>
          </section>
        </section>
      </div>

      <div v-else class="generation-kind-content video-generation-content">
        <UiAlert
          tone="warning"
          title="SIMULATED / 模拟任务"
          message="本区域只读取仓库内登记的确定性 MP4 fixture。未调用真实视频 Provider，不产生真实费用；模拟结果不代表 Seedance、可灵、万相、Vidu、MiniMax 或 PixVerse 的真实能力。"
        />
        <UiAlert
          v-if="videoCapabilities?.production_blocked"
          tone="error"
          title="PRODUCTION_SIMULATION_BLOCKED"
          message="APP_ENV=production 无条件禁用本地模拟视频。"
        />
        <UiAlert
          v-else-if="!videoCapabilities?.simulation_enabled"
          tone="warning"
          title="SIMULATED_VIDEO_DISABLED"
          message="ENABLE_DEV_SIMULATED_VIDEO 未启用；不会创建视频任务，也不会调用任何真实视频 API。"
        />

        <section v-if="videoCapabilities" class="provider-config-card" aria-label="视频模拟能力">
          <div>
            <p class="eyebrow">SERVER VIDEO CAPABILITY / SIMULATION ONLY</p>
            <h2>{{ selectedVideoModel?.display_name || "没有可用的模拟视频模型" }}</h2>
            <p v-if="selectedVideoModel">
              {{ selectedVideoModel.provider_key }} · {{ selectedVideoModel.provider_model_key }}
            </p>
            <p>{{ selectedVideoModel?.endpoint_url || "local://simulated-video/no-network" }}</p>
          </div>
          <UiStatusBadge
            :tone="videoCapabilities.simulation_enabled ? 'warning' : 'danger'"
            :label="videoCapabilities.simulation_enabled ? 'SIMULATED_ONLY' : 'SIMULATION_DISABLED'"
          />
          <dl>
            <div>
              <dt>执行环境</dt>
              <dd>{{ videoCapabilities.environment }}</dd>
            </div>
            <div>
              <dt>可用模型</dt>
              <dd>{{ availableVideoModels.length }} / {{ videoModels.length }}</dd>
            </div>
            <div>
              <dt>外部视频调用</dt>
              <dd>0 / 禁止</dd>
            </div>
            <div>
              <dt>费用状态</dt>
              <dd>SIMULATED_NO_CHARGE</dd>
            </div>
            <div>
              <dt>运行中模拟任务</dt>
              <dd>{{ videoActiveJobCount }}</dd>
            </div>
          </dl>
        </section>

        <section class="video-model-catalog" aria-label="视频模型目录">
          <header>
            <p class="eyebrow">VIDEO MODEL CATALOG / READ-ONLY</p>
            <h2>热门视频模型候选</h2>
            <p>
              模拟模型仅在开发开关下可执行；真实候选只读展示，全部未开放、未验证，禁止外部网络调用。
            </p>
          </header>
          <div class="video-model-catalog-grid">
            <article
              v-for="model in videoModels"
              :key="model.id"
              :class="{ available: model.available }"
            >
              <div class="video-model-catalog-title">
                <strong>{{ model.display_name }}</strong>
                <UiStatusBadge
                  :tone="model.available ? 'warning' : 'neutral'"
                  :label="model.available ? model.verification_status : 'DISABLED / UNVERIFIED'"
                />
              </div>
              <code>{{ model.provider_key }} · {{ model.provider_model_key }}</code>
              <p>
                {{
                  model.available
                    ? "SIMULATED_ONLY · 本地 fixture，不调用外部视频 Provider"
                    : model.unavailable_reason
                }}
              </p>
              <div class="video-model-capability-list">
                <span>{{ model.capability_snapshot.generation_modes.join(" / ") }}</span>
                <span>
                  {{
                    model.capability_snapshot.size_options
                      .map((size) => `${size.width}×${size.height}`)
                      .join(" · ")
                  }}
                </span>
                <span>{{ model.capability_snapshot.duration_options_seconds.join(" / ") }} 秒</span>
                <span>{{ model.capability_snapshot.fps_options.join(" / ") }} FPS</span>
              </div>
            </article>
          </div>
        </section>

        <div class="media-generation-grid">
          <section class="generation-form-panel" aria-label="创建模拟视频任务">
            <header>
              <div>
                <p class="eyebrow">SIMULATED VIDEO REQUEST</p>
                <h2>从当前 Prompt 发起</h2>
              </div>
              <UiStatusBadge tone="warning" label="SIMULATED" />
            </header>
            <UiEmptyState
              v-if="!videoModels.length"
              title="没有可用的模拟视频模型"
              description="需要开发/测试环境并显式开启 ENABLE_DEV_SIMULATED_VIDEO。真实视频模型保持 DISABLED / UNVERIFIED。"
            />
            <template v-else>
              <div class="strategy-switch" aria-label="视频模型选择方式">
                <button
                  v-for="option in [
                    { id: 'speed', label: '速度优先' },
                    { id: 'quality', label: '质量优先' },
                    { id: 'manual', label: '手动模型' },
                  ]"
                  :key="option.id"
                  type="button"
                  :class="{ active: videoForm.quality === option.id }"
                  @click="selectVideoStrategy(option.id as 'speed' | 'quality' | 'manual')"
                >
                  {{ option.label }}
                </button>
              </div>
              <p class="cost-note">
                当前仅有单一本地模拟模型；速度/质量策略只保留未来扩展位置，不会改变 fixture
                内容，也不会触发真实模型。
              </p>
              <label class="field-stack">
                <span>服务端视频模型</span>
                <select
                  :value="selectedVideoModelId"
                  @change="selectVideoModel(($event.target as HTMLSelectElement).value)"
                >
                  <option value="" disabled>请选择可执行的模拟视频模型</option>
                  <option
                    v-for="model in videoModels"
                    :key="model.id"
                    :value="model.id"
                    :disabled="!model.available"
                  >
                    {{ model.display_name }} · {{ model.verification_status }}
                    {{ model.available ? "· 可用" : "· 未开放/未验证/不可提交" }}
                  </option>
                </select>
              </label>
              <p v-if="videoModels.length && !availableVideoModels.length" class="cost-note">
                真实视频候选目录可见，但全部为 DISABLED / UNVERIFIED；不会创建
                Job，也不会发起外部视频请求。
              </p>
              <div v-if="selectedVideoModel" class="model-capabilities">
                <UiStatusBadge tone="warning" label="SIMULATED_ONLY · 非真实 Provider" />
                <span>{{ selectedVideoModel.capability_snapshot.fixture?.name }}</span>
                <span>{{ selectedVideoModel.capability_snapshot.fixture?.license }}</span>
                <span>外部网络请求：否</span>
              </div>
              <label class="field-stack">
                <span>Prompt</span>
                <select
                  :value="selectedPromptId"
                  @change="selectPrompt(($event.target as HTMLSelectElement).value)"
                >
                  <option v-for="prompt in eligiblePrompts" :key="prompt.id" :value="prompt.id">
                    {{ prompt.name }} · {{ prompt.target_type }}
                  </option>
                </select>
              </label>
              <div v-if="selectedPrompt && selectedVersion" class="prompt-summary">
                <strong
                  >v{{ selectedVersion.version_no }} · {{ selectedVersion.adapter_key }}</strong
                >
                <p>{{ selectedVersion.instruction }}</p>
                <span>目标版本 {{ targetVersionId || "未解析" }}</span>
              </div>
              <label class="field-stack">
                <span>生成模式</span>
                <select
                  :value="videoForm.generationMode"
                  @change="
                    selectVideoMode(
                      ($event.target as HTMLSelectElement).value as VideoGenerationMode,
                    )
                  "
                >
                  <option v-for="option in videoModeOptions" :key="option" :value="option">
                    {{
                      option === "TEXT_TO_VIDEO"
                        ? "文生视频（模拟）"
                        : option === "IMAGE_TO_VIDEO"
                          ? "图生视频（模拟）"
                          : "首尾帧（模拟）"
                    }}
                  </option>
                </select>
              </label>
              <label v-if="videoForm.generationMode !== 'TEXT_TO_VIDEO'" class="field-stack">
                <span>首帧图片 Media</span>
                <select v-model="videoForm.firstFrameMediaId">
                  <option value="">请选择项目内图片</option>
                  <option v-for="media in imageMedia" :key="media.id" :value="media.id">
                    {{ media.display_name }} · {{ media.mime_type }}
                  </option>
                </select>
              </label>
              <label v-if="videoForm.generationMode === 'FIRST_LAST_FRAME'" class="field-stack">
                <span>尾帧图片 Media</span>
                <select v-model="videoForm.lastFrameMediaId">
                  <option value="">请选择项目内图片</option>
                  <option v-for="media in imageMedia" :key="media.id" :value="media.id">
                    {{ media.display_name }} · {{ media.mime_type }}
                  </option>
                </select>
              </label>
              <div class="generation-controls generation-controls--video">
                <label class="field-stack">
                  <span>画幅 / 分辨率</span>
                  <select v-model="videoForm.preset">
                    <option
                      v-for="size in videoSizeOptions"
                      :key="`${size.width}x${size.height}`"
                      :value="`${size.width}x${size.height}`"
                    >
                      {{ size.label }} · {{ size.width }} × {{ size.height }}
                    </option>
                  </select>
                </label>
                <label class="field-stack">
                  <span>时长</span>
                  <select v-model.number="videoForm.durationSeconds">
                    <option
                      v-for="duration in videoDurationOptions"
                      :key="duration"
                      :value="duration"
                    >
                      {{ duration }} 秒
                    </option>
                  </select>
                </label>
                <label class="field-stack">
                  <span>FPS</span>
                  <select v-model.number="videoForm.fps">
                    <option v-for="fps in videoFpsOptions" :key="fps" :value="fps">
                      {{ fps }}
                    </option>
                  </select>
                </label>
                <label class="field-stack">
                  <span>音频</span>
                  <select v-model="videoForm.audioEnabled">
                    <option v-for="audio in videoAudioOptions" :key="String(audio)" :value="audio">
                      {{ audio ? "保留 fixture 音轨" : "无音频" }}
                    </option>
                  </select>
                </label>
                <label class="field-stack">
                  <span>数量</span>
                  <select v-model.number="videoForm.videoCount">
                    <option v-for="count in videoCountOptions" :key="count" :value="count">
                      {{ count }} 个模拟视频
                    </option>
                  </select>
                </label>
                <label class="field-stack">
                  <span>格式</span>
                  <select v-model="videoForm.outputFormat">
                    <option v-for="format in videoFormats" :key="format" :value="format">
                      {{ format.toUpperCase() }}
                    </option>
                  </select>
                </label>
                <label class="field-stack">
                  <span>Seed（仅真实模型能力字段）</span>
                  <input
                    v-model="videoForm.seed"
                    type="number"
                    min="0"
                    :disabled="!selectedVideoModel?.capability_snapshot.seed_supported"
                    placeholder="模拟模型不支持 seed"
                  />
                </label>
              </div>
              <UiButton
                class="generate-button"
                variant="secondary"
                :disabled="!canGenerateVideo"
                title="创建本地模拟任务；不调用外部视频 API"
                @click="createVideoJob"
              >
                创建 1 个模拟视频任务
              </UiButton>
              <p class="cost-note">
                该操作只读取固定 fixture，<strong>不产生真实费用</strong>，也不代表任何真实视频模型
                的速度、画质或成功率。
              </p>
            </template>
          </section>

          <section class="generation-history-panel" aria-label="模拟视频任务列表">
            <header>
              <div>
                <p class="eyebrow">SIMULATED VIDEO JOB HISTORY</p>
                <h2>模拟视频记录</h2>
              </div>
              <span>{{ videoJobs.length }} 项</span>
            </header>
            <UiEmptyState
              v-if="!videoJobs.length"
              title="还没有模拟视频任务"
              description="创建后面显示 PostgreSQL 中的 Job、ProductionTask、Attempt、Event 和真实 Media bytes。"
            />
            <button
              v-for="job in videoJobs"
              v-else
              :key="job.id"
              type="button"
              class="generation-job-card"
              :class="{ active: job.id === selectedVideoJobId }"
              @click="selectVideoJob(job.id)"
            >
              <span>
                <UiStatusBadge
                  :tone="statusTone(job.status)"
                  :label="MEDIA_GENERATION_STATUS_LABELS[job.status]"
                />
                <small>SIMULATED</small>
              </span>
              <strong
                >{{ job.requested_size }} · {{ job.generation_mode }} ·
                {{ job.duration_seconds }}s</strong
              >
              <span>{{ formatDate(job.created_at) }}</span>
            </button>
          </section>
        </div>

        <section v-if="selectedVideoJob" class="generation-detail-panel" aria-label="模拟视频详情">
          <header>
            <div>
              <p class="eyebrow">VIDEO JOB / {{ selectedVideoJob.id }}</p>
              <h2>{{ jobModelName(selectedVideoJob) }} · {{ selectedVideoJob.requested_size }}</h2>
              <p>
                创建 {{ formatDate(selectedVideoJob.created_at) }} · SIMULATED · 无外部 request id
              </p>
            </div>
            <div class="job-actions">
              <UiButton
                v-if="selectedVideoJobActive"
                variant="danger"
                size="sm"
                :disabled="actionLoading"
                @click="cancelSelectedVideo"
              >
                取消模拟
              </UiButton>
              <UiButton
                v-if="['FAILED', 'TIMED_OUT'].includes(selectedVideoJob.status)"
                variant="secondary"
                size="sm"
                :disabled="actionLoading"
                @click="retrySelectedVideo"
              >
                重试模拟
              </UiButton>
            </div>
          </header>
          <UiAlert
            tone="warning"
            title="SIMULATED / 模拟任务"
            message="未调用真实视频 Provider，不产生真实费用；输出是登记的 CC0 fixture，不代表真实模型能力。"
          />
          <UiAlert
            v-if="selectedVideoJob.error_code"
            tone="error"
            title="模拟任务错误"
            :message="`${selectedVideoJob.error_code} · ${selectedVideoJob.error_summary ?? ''}`"
          />
          <div class="job-fact-grid">
            <div>
              <span>ProductionTask</span><code>{{ selectedVideoJob.production_task_id }}</code>
            </div>
            <div>
              <span>PromptVersion</span><code>{{ selectedVideoJob.prompt_version_id }}</code>
            </div>
            <div>
              <span>模式 / 能力</span>
              <strong>
                {{ selectedVideoJob.generation_mode }} · {{ selectedVideoJob.fps }} FPS ·
                {{ selectedVideoJob.audio_enabled ? "有音轨" : "无音轨" }}
              </strong>
            </div>
            <div><span>成本状态</span><strong>SIMULATED_NO_CHARGE</strong></div>
            <div><span>Provider request id</span><strong>null · 未调用外部 Provider</strong></div>
            <div>
              <span>完成时间</span><strong>{{ formatDate(selectedVideoJob.completed_at) }}</strong>
            </div>
          </div>

          <div class="job-output-grid">
            <article class="preview-panel">
              <header>
                <div>
                  <p class="eyebrow">SIMULATED MEDIA / REAL FILE BYTES</p>
                  <h3>模拟视频文件</h3>
                </div>
                <UiStatusBadge
                  :tone="videoOutputs.length ? 'warning' : 'neutral'"
                  :label="videoOutputs.length ? 'SIMULATED' : '尚无输出'"
                />
              </header>
              <video
                v-for="output in videoOutputs"
                :key="output.id"
                :src="output.content_url"
                controls
                loop
                playsinline
              />
              <UiEmptyState
                v-if="!videoOutputs.length"
                title="模拟结果尚未提交"
                description="页面不会用随机进度、临时 URL 或虚构成功状态冒充视频输出。"
              />
              <div
                v-for="output in videoOutputs"
                :key="`${output.id}-video-facts`"
                class="output-facts"
              >
                <span>
                  {{ output.mime_type }} · {{ output.width }}×{{ output.height }} ·
                  {{ output.duration_ms }} ms · {{ output.fps }} FPS
                </span>
                <code>SHA-256 {{ output.sha256 }}</code>
                <code>Media {{ output.media_id }}</code>
                <code>Artifact {{ output.artifact_version_id }}</code>
                <a :href="output.content_url" download>下载模拟视频 fixture 副本</a>
              </div>
            </article>
            <aside class="attempt-panel">
              <header>
                <p class="eyebrow">SIMULATED ATTEMPTS / USAGE</p>
                <h3>执行事实</h3>
              </header>
              <div v-for="attempt in videoAttempts" :key="attempt.id" class="attempt-row">
                <span>#{{ attempt.attempt_no }} · {{ attempt.status }}</span>
                <strong>{{ attempt.duration_ms ?? "—" }} ms</strong>
                <small>
                  HTTP {{ attempt.http_status ?? "—" }} ·
                  {{ attempt.error_code || "无错误" }}
                </small>
              </div>
              <div v-for="usage in videoUsageRows" :key="usage.id" class="usage-card">
                <strong>
                  {{ usage.generated_videos }} 个模拟视频 · {{ usage.total_tokens }} Token ·
                  {{ usage.execution_ms }} ms
                </strong>
                <span>
                  {{ usage.width }}×{{ usage.height }} · {{ usage.duration_ms }} ms ·
                  {{ usage.cost_status }}
                </span>
              </div>
            </aside>
          </div>

          <section class="event-timeline" aria-label="模拟视频事件时间线">
            <header>
              <p class="eyebrow">APPEND-ONLY SIMULATION EVENTS</p>
              <h3>事件时间线</h3>
            </header>
            <ol>
              <li v-for="event in videoEvents" :key="event.id">
                <span>{{ event.seq }}</span>
                <div>
                  <strong>{{ eventLabel(event.event_type) }}</strong>
                  <p>{{ formatDate(event.created_at) }} · {{ event.actor_ref }}</p>
                </div>
              </li>
            </ol>
          </section>
        </section>
      </div>
    </template>
  </section>
</template>

<style scoped>
.media-generation-page {
  display: grid;
  min-width: 0;
  gap: var(--space-xl);
}

.generation-kind-switch {
  display: grid;
  grid-template-columns: repeat(2, minmax(0, 1fr));
  gap: var(--space-sm);
  padding: var(--space-xs);
  border: 1px solid var(--color-border-subtle);
  border-radius: var(--radius-lg);
  background: var(--color-bg-deep);
}

.generation-kind-switch button {
  display: grid;
  gap: 2px;
  padding: var(--space-sm) var(--space-md);
  border: 1px solid transparent;
  border-radius: var(--radius-md);
  color: var(--color-text-secondary);
  text-align: left;
  background: transparent;
  cursor: pointer;
}

.generation-kind-switch button.active {
  border-color: var(--color-action-primary);
  color: var(--color-text-primary);
  background: var(--color-action-soft);
}

.generation-kind-switch small {
  color: inherit;
  font-size: var(--text-xs);
}

.generation-kind-content,
.video-generation-content {
  display: grid;
  min-width: 0;
  gap: var(--space-xl);
}

.strategy-switch {
  display: grid;
  grid-template-columns: repeat(3, minmax(0, 1fr));
  gap: var(--space-xs);
}

.strategy-switch button {
  min-height: var(--control-sm);
  border: 1px solid var(--color-border-subtle);
  border-radius: var(--radius-sm);
  color: var(--color-text-secondary);
  background: var(--color-bg-deep);
  cursor: pointer;
}

.strategy-switch button.active {
  border-color: var(--color-action-primary);
  color: var(--color-text-primary);
  background: var(--color-action-soft);
}

.breadcrumb-row {
  display: flex;
  align-items: center;
  justify-content: space-between;
  gap: var(--space-md);
}

.provider-config-card,
.generation-form-panel,
.generation-history-panel,
.generation-detail-panel,
.preview-panel,
.attempt-panel,
.event-timeline {
  border: 1px solid var(--color-border-subtle);
  border-radius: var(--radius-lg);
  background: var(--color-surface-raised);
}

.provider-config-card {
  display: grid;
  grid-template-columns: minmax(0, 1fr) auto;
  gap: var(--space-lg);
  padding: var(--space-lg);
}

.provider-config-card h2,
.generation-form-panel h2,
.generation-history-panel h2,
.generation-detail-panel h2,
.preview-panel h3,
.attempt-panel h3,
.event-timeline h3 {
  margin: 0;
  overflow-wrap: anywhere;
}

.provider-config-card dl {
  grid-column: 1 / -1;
  display: grid;
  grid-template-columns: repeat(4, minmax(0, 1fr));
  gap: var(--space-sm);
  margin: 0;
}

.provider-config-card dl div,
.job-fact-grid div {
  display: grid;
  gap: 4px;
  padding: var(--space-sm);
  border-radius: var(--radius-sm);
  background: var(--color-bg-deep);
}

.video-model-catalog {
  display: grid;
  gap: var(--space-md);
}

.video-model-catalog > header {
  display: grid;
  gap: var(--space-xs);
}

.video-model-catalog h2,
.video-model-catalog p {
  margin: 0;
}

.video-model-catalog-grid {
  display: grid;
  grid-template-columns: repeat(3, minmax(0, 1fr));
  gap: var(--space-sm);
}

.video-model-catalog-grid article {
  display: grid;
  align-content: start;
  gap: var(--space-xs);
  min-width: 0;
  padding: var(--space-md);
  border: 1px solid var(--color-border-subtle);
  border-radius: var(--radius-md);
  opacity: 0.76;
  background: var(--color-bg-deep);
}

.video-model-catalog-grid article.available {
  border-color: color-mix(in srgb, var(--color-action-primary) 45%, transparent);
  opacity: 1;
}

.video-model-catalog-title {
  display: flex;
  align-items: start;
  justify-content: space-between;
  gap: var(--space-sm);
}

.video-model-catalog-title strong,
.video-model-catalog-grid code,
.video-model-catalog-grid p,
.video-model-capability-list span {
  overflow-wrap: anywhere;
  word-break: break-word;
}

.video-model-catalog-grid code,
.video-model-catalog-grid p,
.video-model-capability-list {
  color: var(--color-text-secondary);
  font-size: var(--text-xs);
}

.video-model-capability-list {
  display: flex;
  flex-wrap: wrap;
  gap: 4px 10px;
}

.provider-config-card dt,
.provider-config-card dd {
  margin: 0;
}

.media-generation-grid {
  display: grid;
  grid-template-columns: minmax(300px, 0.8fr) minmax(0, 1.2fr);
  gap: var(--space-lg);
}

.generation-form-panel,
.generation-history-panel {
  display: grid;
  grid-template-columns: minmax(0, 1fr);
  align-content: start;
  gap: var(--space-md);
  padding: var(--space-lg);
}

.generation-form-panel > header,
.generation-history-panel > header,
.generation-detail-panel > header,
.preview-panel > header {
  display: flex;
  align-items: start;
  justify-content: space-between;
  gap: var(--space-md);
}

.field-stack {
  display: grid;
  min-width: 0;
  gap: 6px;
  font-size: var(--text-sm);
  font-weight: var(--weight-semibold);
}

.field-stack select,
.field-stack input {
  width: 100%;
  min-width: 0;
  min-height: var(--control-md);
  padding: 0 var(--space-sm);
  border: 1px solid var(--color-border-subtle);
  border-radius: var(--radius-sm);
  color: var(--color-text-primary);
  background: var(--color-bg-deep);
}

.prompt-summary {
  display: grid;
  gap: var(--space-xs);
  padding: var(--space-md);
  border-left: 3px solid var(--color-action-primary);
  border-radius: var(--radius-sm);
  background: var(--color-action-soft);
}

.prompt-summary p {
  margin: 0;
  white-space: pre-wrap;
}

.model-capabilities {
  display: flex;
  flex-wrap: wrap;
  gap: var(--space-sm);
  align-items: center;
  padding: var(--space-sm);
  border: 1px solid var(--color-border-subtle);
  border-radius: var(--radius-sm);
  color: var(--color-text-secondary);
  background: var(--color-bg-deep);
  font-size: var(--text-xs);
}

.prompt-summary code,
.prompt-summary span {
  overflow-wrap: anywhere;
  word-break: break-word;
  color: var(--color-text-secondary);
}

.generation-controls {
  display: grid;
  grid-template-columns: repeat(3, minmax(0, 1fr));
  gap: var(--space-sm);
}

.generation-controls--video {
  grid-template-columns: repeat(2, minmax(0, 1fr));
}

.generate-button {
  width: 100%;
}

.cost-note {
  margin: 0;
  color: var(--color-text-secondary);
  font-size: var(--text-xs);
}

.generation-history-panel {
  min-width: 0;
}

.generation-job-card {
  display: grid;
  gap: var(--space-xs);
  width: 100%;
  padding: var(--space-md);
  border: 1px solid var(--color-border-subtle);
  border-radius: var(--radius-md);
  color: inherit;
  text-align: left;
  background: var(--color-bg-deep);
  cursor: pointer;
}

.generation-job-card:hover,
.generation-job-card.active {
  border-color: var(--color-action-primary);
}

.generation-job-card > span:first-child {
  display: flex;
  justify-content: space-between;
  gap: var(--space-sm);
}

.generation-detail-panel {
  display: grid;
  grid-template-columns: minmax(0, 1fr);
  min-width: 0;
  gap: var(--space-lg);
  padding: var(--space-lg);
}

.generation-detail-panel > header,
.job-fact-grid,
.job-fact-grid > div,
.preview-panel,
.attempt-panel,
.event-timeline {
  min-width: 0;
}

.generation-detail-panel p,
.generation-detail-panel code,
.provider-config-card p,
.provider-config-card h2 {
  overflow-wrap: anywhere;
  word-break: break-word;
}

.generation-detail-panel :deep(.ui-alert__message) {
  overflow-wrap: anywhere;
  word-break: break-word;
}

.job-actions {
  display: flex;
  flex-wrap: wrap;
  gap: var(--space-sm);
}

.job-fact-grid {
  display: grid;
  grid-template-columns: repeat(3, minmax(0, 1fr));
  gap: var(--space-sm);
}

.job-fact-grid span {
  color: var(--color-text-secondary);
  font-size: var(--text-xs);
}

.job-fact-grid code {
  overflow-wrap: anywhere;
  word-break: break-all;
  font-size: var(--text-xs);
}

.job-output-grid {
  display: grid;
  grid-template-columns: minmax(0, 1.3fr) minmax(260px, 0.7fr);
  gap: var(--space-lg);
}

.preview-panel,
.attempt-panel,
.event-timeline {
  display: grid;
  align-content: start;
  gap: var(--space-md);
  padding: var(--space-lg);
}

.preview-panel img {
  display: block;
  width: 100%;
  max-height: 70vh;
  object-fit: contain;
  border-radius: var(--radius-md);
  background: #101116;
}

.preview-panel video {
  display: block;
  width: 100%;
  max-height: 70vh;
  border-radius: var(--radius-md);
  background: #101116;
}

.output-facts {
  display: grid;
  gap: var(--space-xs);
  min-width: 0;
}

.output-facts code {
  overflow-wrap: anywhere;
  word-break: break-all;
  font-size: var(--text-xs);
}

.output-facts a {
  justify-self: start;
}

.attempt-row,
.usage-card {
  display: grid;
  gap: 4px;
  padding: var(--space-sm);
  border: 1px solid var(--color-border-subtle);
  border-radius: var(--radius-sm);
  background: var(--color-bg-deep);
}

.attempt-row small {
  color: var(--color-text-secondary);
}

.event-timeline ol {
  display: grid;
  gap: var(--space-sm);
  padding: 0;
  margin: 0;
  list-style: none;
}

.event-timeline li {
  display: grid;
  grid-template-columns: 32px minmax(0, 1fr);
  gap: var(--space-sm);
}

.event-timeline li > span {
  display: grid;
  place-items: center;
  width: 32px;
  height: 32px;
  border-radius: 50%;
  color: var(--color-text-inverse);
  background: var(--color-action-primary);
  font-weight: var(--weight-bold);
}

.event-timeline p {
  margin: 2px 0 0;
  color: var(--color-text-secondary);
  font-size: var(--text-xs);
}

@media (max-width: 960px) {
  .media-generation-grid,
  .job-output-grid {
    grid-template-columns: 1fr;
  }

  .provider-config-card dl,
  .video-model-catalog-grid,
  .job-fact-grid {
    grid-template-columns: repeat(2, minmax(0, 1fr));
  }
}

@media (max-width: 600px) {
  .breadcrumb-row,
  .generation-form-panel > header,
  .generation-history-panel > header,
  .generation-detail-panel > header,
  .preview-panel > header {
    display: grid;
  }

  .provider-config-card dl,
  .job-fact-grid,
  .generation-controls,
  .generation-controls--video,
  .generation-kind-switch,
  .strategy-switch,
  .video-model-catalog-grid {
    grid-template-columns: 1fr;
  }
}
</style>
