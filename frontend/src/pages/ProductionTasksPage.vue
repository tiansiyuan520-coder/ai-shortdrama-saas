<script setup lang="ts">
import { computed, onBeforeUnmount, onMounted, reactive, ref, watch } from "vue";
import { useRoute, useRouter } from "vue-router";

import {
  UiAlert,
  UiButton,
  UiDialog,
  UiEmptyState,
  UiErrorState,
  UiInput,
  UiLoadingState,
  UiPanel,
  UiSelect,
  UiStatusBadge,
  UiTextarea,
} from "../design-system";
import { streamTaskEvents, tasksApi } from "../features/tasks/api";
import {
  PRODUCTION_DEPENDENCY_LABELS,
  PRODUCTION_TASK_STATUS_LABELS,
  PRODUCTION_TASK_TYPE_LABELS,
  type ProductionTask,
  type ProductionTaskAttempt,
  type ProductionTaskBlocker,
  type ProductionTaskCheckpoint,
  type ProductionTaskDependency,
  type ProductionTaskEvent,
  type ProductionTaskStatus,
} from "../features/tasks/types";
import ProjectTabs from "../features/studio/components/ProjectTabs.vue";
import StudioPageHeader from "../features/studio/components/StudioPageHeader.vue";
import { errorMessage } from "../features/studio/format";

const route = useRoute();
const router = useRouter();
const projectId = computed(() => String(route.params.projectId ?? ""));
const selectedTaskId = computed(() => {
  const value = route.query.taskId;
  return typeof value === "string" ? value : "";
});

const loading = ref(true);
const detailLoading = ref(false);
const actionLoading = ref(false);
const loadError = ref("");
const actionError = ref("");
const notice = ref("");
const liveState = ref<"connecting" | "live" | "closed" | "error">("closed");
const tasks = ref<ProductionTask[]>([]);
const selectedTask = ref<ProductionTask | null>(null);
const attempts = ref<ProductionTaskAttempt[]>([]);
const events = ref<ProductionTaskEvent[]>([]);
const checkpoints = ref<ProductionTaskCheckpoint[]>([]);
const dependencies = ref<ProductionTaskDependency[]>([]);
const blockers = ref<ProductionTaskBlocker[]>([]);
const filterStatus = ref<ProductionTaskStatus | "">("");
const filterTaskType = ref("");
const filterTargetType = ref("");
const createOpen = ref(false);
const confirmAction = ref<"cancel" | "retry" | null>(null);
const dependencyType = ref<ProductionTaskDependency["dependency_type"]>("FINISH_TO_START");
const upstreamTaskId = ref("");
let detailSequence = 0;
let streamController: AbortController | null = null;
let reconnectTimer: number | null = null;
let disposed = false;

const statusOptions = Object.entries(PRODUCTION_TASK_STATUS_LABELS).map(([value, label]) => ({
  value,
  label,
}));
const taskTypeOptions = Object.entries(PRODUCTION_TASK_TYPE_LABELS)
  .filter(([value]) => value !== "GENERIC")
  .map(([value, label]) => ({ value, label }));
const dependencyOptions = Object.entries(PRODUCTION_DEPENDENCY_LABELS).map(([value, label]) => ({
  value,
  label,
}));
const targetTypeLabels: Record<string, string> = {
  PROJECT: "项目",
  SCRIPT: "剧本",
  EPISODE: "分集",
  SCENE: "场景",
  SHOT: "镜头",
  STORYBOARD: "分镜",
  ASSET: "资产",
  ASSET_VERSION: "资产版本",
  ASSET_VARIANT_VERSION: "资产变体版本",
  CHARACTER_STATE_VERSION: "角色状态版本",
  CHARACTER_OUTFIT_VERSION: "角色造型版本",
  PROMPT: "画面描述",
  PROMPT_VERSION: "画面描述版本",
  ARTIFACT: "结果版本",
  PRODUCTION_ARTIFACT_VERSION: "结果版本记录",
  STRUCTURED_SCRIPT_VERSION: "结构化剧本版本",
  VERSION_LOCK: "版本锁",
};
const filterTargetTypeOptions = [
  "PROMPT_VERSION",
  "ARTIFACT",
  "VERSION_LOCK",
  "STRUCTURED_SCRIPT_VERSION",
  "ASSET_VERSION",
  "SCENE_VERSION",
  "SHOT_VERSION",
  "STORYBOARD_VERSION",
].map((value) => ({ value, label: targetTypeLabels[value] ?? value }));
const targetTypeOptionsByTask: Record<string, string[]> = {
  PROMPT_VALIDATE: ["PROMPT_VERSION"],
  STALE_PROPAGATE: [
    "STRUCTURED_SCRIPT_VERSION",
    "ASSET_VERSION",
    "ASSET_VARIANT_VERSION",
    "CHARACTER_STATE_VERSION",
    "CHARACTER_OUTFIT_VERSION",
    "SCENE_VERSION",
    "SHOT_VERSION",
    "STORYBOARD_VERSION",
    "PROMPT_VERSION",
    "PRODUCTION_ARTIFACT_VERSION",
  ],
  ARTIFACT_RECURRENCY_CHECK: ["ARTIFACT"],
  GOVERNANCE_VALIDATE: ["VERSION_LOCK"],
};

const createForm = reactive({
  taskType: "PROMPT_VALIDATE",
  title: "",
  description: "",
  targetType: "PROMPT_VERSION",
  targetId: "",
  targetVersionId: "",
  priority: 50,
  maxAttempts: 3,
  timeoutSeconds: 60,
  budgetLimitTokens: 0,
  idempotencyKey: "",
});
const formError = ref("");

const activeBlockers = computed(() =>
  blockers.value.filter((blocker) => blocker.status === "ACTIVE"),
);
const canCancel = computed(
  () =>
    Boolean(selectedTask.value) &&
    !["SUCCEEDED", "CANCELLED"].includes(selectedTask.value?.status ?? ""),
);
const canRetry = computed(
  () =>
    selectedTask.value?.status === "FAILED" &&
    attempts.value.length < (selectedTask.value?.max_attempts ?? 0),
);
const canRequeue = computed(
  () => selectedTask.value?.status === "BLOCKED" && activeBlockers.value.length === 0,
);
const targetTypeOptions = computed(
  () => targetTypeOptionsByTask[createForm.taskType] ?? ["PROJECT"],
);
const targetVersionRequired = computed(
  () => createForm.targetType !== "VERSION_LOCK" && createForm.targetType !== "ARTIFACT",
);
const eligibleUpstreamTasks = computed(() =>
  tasks.value.filter((task) => task.id !== selectedTask.value?.id),
);
const selectedAttemptNumber = computed(() => {
  if (!selectedTask.value?.current_attempt_id) return 0;
  return (
    attempts.value.find((attempt) => attempt.id === selectedTask.value?.current_attempt_id)
      ?.attempt_no ?? 0
  );
});
const statusCounts = computed(() =>
  tasks.value.reduce<Record<string, number>>((counts, task) => {
    counts[task.status] = (counts[task.status] ?? 0) + 1;
    return counts;
  }, {}),
);

function statusTone(status: ProductionTaskStatus) {
  if (status === "SUCCEEDED") return "success";
  if (status === "RUNNING") return "info";
  if (status === "FAILED") return "danger";
  if (status === "BLOCKED" || status === "WAITING_INPUT" || status === "WAITING_APPROVAL")
    return "warning";
  return "neutral";
}

function taskTypeLabel(taskType: string): string {
  return PRODUCTION_TASK_TYPE_LABELS[taskType] ?? taskType;
}

function targetTypeLabel(targetType: string): string {
  return targetTypeLabels[targetType] ?? targetType;
}

function statusLabel(status: ProductionTaskStatus): string {
  return PRODUCTION_TASK_STATUS_LABELS[status];
}

function formatDate(value: string | null): string {
  if (!value) return "—";
  return new Intl.DateTimeFormat("zh-CN", {
    month: "2-digit",
    day: "2-digit",
    hour: "2-digit",
    minute: "2-digit",
    second: "2-digit",
  }).format(new Date(value));
}

function eventLabel(eventType: string): string {
  const labels: Record<string, string> = {
    "task.created": "任务创建",
    "task.claimed": "Worker 领取",
    "task.executor_completed": "任务执行完成",
    "task.succeeded": "任务成功",
    "task.failed": "任务失败",
    "task.timeout": "任务超时",
    "task.cancel_requested": "任务取消",
    "task.blocker_created": "依赖阻塞",
    "task.blocker_released": "阻塞释放",
    "task.blocker_reactivated": "阻塞重新生效",
    "task.dependencies_satisfied": "依赖已满足",
    "task.retry_queued": "任务重试",
    "task.manual_requeue": "人工重新排队",
    "task.checkpoint_resumed": "检查点恢复",
    "task.worker_released": "Worker 停止释放",
  };
  return labels[eventType] ?? eventType;
}

function resetDetail() {
  selectedTask.value = null;
  attempts.value = [];
  events.value = [];
  checkpoints.value = [];
  dependencies.value = [];
  blockers.value = [];
  stopStream();
}

async function loadTasks() {
  if (!projectId.value) return;
  loading.value = true;
  loadError.value = "";
  try {
    tasks.value = (
      await tasksApi.listTasks(projectId.value, {
        status: filterStatus.value,
        taskType: filterTaskType.value,
        targetType: filterTargetType.value,
      })
    ).items;
    if (!selectedTaskId.value && tasks.value[0]) {
      await selectTask(tasks.value[0].id);
    }
  } catch (cause) {
    loadError.value = errorMessage(cause);
  } finally {
    loading.value = false;
  }
}

async function loadTaskDetail(taskId: string) {
  if (!projectId.value || !taskId) return;
  const sequence = ++detailSequence;
  detailLoading.value = true;
  actionError.value = "";
  try {
    const [task, attemptRows, eventRows, checkpointRows, dependencyRows, blockerRows] =
      await Promise.all([
        tasksApi.getTask(projectId.value, taskId),
        tasksApi.listAttempts(projectId.value, taskId),
        tasksApi.listEvents(projectId.value, taskId),
        tasksApi.listCheckpoints(projectId.value, taskId),
        tasksApi.listDependencies(projectId.value, taskId),
        tasksApi.listBlockers(projectId.value, taskId),
      ]);
    if (sequence !== detailSequence) return;
    selectedTask.value = task;
    attempts.value = attemptRows;
    events.value = eventRows;
    checkpoints.value = checkpointRows;
    dependencies.value = dependencyRows;
    blockers.value = blockerRows;
    dependencyType.value = dependencyType.value || "FINISH_TO_START";
    upstreamTaskId.value = eligibleUpstreamTasks.value[0]?.id ?? "";
    connectStream();
  } catch (cause) {
    if (sequence !== detailSequence) return;
    actionError.value = errorMessage(cause);
  } finally {
    if (sequence === detailSequence) detailLoading.value = false;
  }
}

async function selectTask(taskId: string) {
  if (!taskId) return;
  await router.replace({
    name: "project-production-tasks",
    params: { projectId: projectId.value },
    query: { ...route.query, taskId },
  });
}

function stopStream() {
  streamController?.abort();
  streamController = null;
  if (reconnectTimer !== null) {
    window.clearTimeout(reconnectTimer);
    reconnectTimer = null;
  }
  liveState.value = "closed";
}

function connectStream() {
  stopStream();
  const task = selectedTask.value;
  if (!task || disposed || ["SUCCEEDED", "FAILED", "CANCELLED"].includes(task.status)) return;
  const cursor = events.value.at(-1)?.seq ?? 0;
  const controller = new AbortController();
  streamController = controller;
  liveState.value = "connecting";
  void streamTaskEvents(
    projectId.value,
    task.id,
    cursor,
    controller.signal,
    (event) => {
      if (!events.value.some((row) => row.seq === event.seq)) {
        events.value = [...events.value, event].sort((left, right) => left.seq - right.seq);
      }
      const nextStatus = event.payload.status;
      if (typeof nextStatus === "string" && selectedTask.value) {
        const nextTask = { ...selectedTask.value, status: nextStatus as ProductionTaskStatus };
        selectedTask.value = nextTask;
        tasks.value = tasks.value.map((row) => (row.id === nextTask.id ? nextTask : row));
      }
      liveState.value = "live";
      if (
        [
          "task.claimed",
          "task.lease_recovered",
          "task.blocked_by_dependencies",
          "task.dependencies_satisfied",
          "task.worker_released",
          "task.succeeded",
          "task.failed",
          "task.timeout",
          "task.cancel_requested",
        ].includes(event.event_type)
      ) {
        void loadTaskDetail(task.id);
        void loadTasks();
      }
    },
    () => {
      liveState.value = "live";
    },
  )
    .catch((cause) => {
      if (controller.signal.aborted || disposed) return;
      liveState.value = "error";
      actionError.value = `SSE 已断开：${errorMessage(cause)}`;
    })
    .finally(() => {
      if (controller.signal.aborted || disposed) return;
      liveState.value = "closed";
      reconnectTimer = window.setTimeout(connectStream, 1500);
    });
}

async function refreshSelected() {
  if (!selectedTaskId.value) return;
  await Promise.all([loadTasks(), loadTaskDetail(selectedTaskId.value)]);
}

function openCreate() {
  createForm.taskType = "PROMPT_VALIDATE";
  createForm.title = "";
  createForm.description = "";
  createForm.targetType = "PROMPT_VERSION";
  createForm.targetId = "";
  createForm.targetVersionId = "";
  createForm.priority = 50;
  createForm.maxAttempts = 3;
  createForm.timeoutSeconds = 60;
  createForm.budgetLimitTokens = 0;
  createForm.idempotencyKey = `task-ui-${Date.now()}-${Math.random().toString(36).slice(2, 9)}`;
  formError.value = "";
  createOpen.value = true;
}

watch(
  () => createForm.taskType,
  () => {
    createForm.targetType = (targetTypeOptionsByTask[createForm.taskType] ?? ["PROJECT"])[0] ?? "";
    createForm.targetVersionId = "";
  },
);

function isUuid(value: string): boolean {
  return /^[0-9a-f]{8}-[0-9a-f]{4}-[1-5][0-9a-f]{3}-[89ab][0-9a-f]{3}-[0-9a-f]{12}$/i.test(
    value.trim(),
  );
}

async function submitTask() {
  formError.value = "";
  if (!createForm.title.trim()) {
    formError.value = "请填写任务名称";
    return;
  }
  if (!isUuid(createForm.targetId)) {
    formError.value = "目标 ID 必须是有效 UUID";
    return;
  }
  if (targetVersionRequired.value && !isUuid(createForm.targetVersionId)) {
    formError.value = "该任务类型需要有效目标版本 ID";
    return;
  }
  actionLoading.value = true;
  try {
    const created = await tasksApi.createTask(
      projectId.value,
      {
        task_type: createForm.taskType,
        title: createForm.title.trim(),
        description: createForm.description.trim(),
        target_type: createForm.targetType,
        target_id: createForm.targetId.trim(),
        target_version_id: targetVersionRequired.value ? createForm.targetVersionId.trim() : null,
        priority: Number(createForm.priority),
        max_attempts: Number(createForm.maxAttempts),
        timeout_seconds: Number(createForm.timeoutSeconds),
        budget_limit_tokens: Number(createForm.budgetLimitTokens),
      },
      createForm.idempotencyKey,
    );
    createOpen.value = false;
    notice.value = `任务“${created.title}”已写入 PostgreSQL 队列`;
    await selectTask(created.id);
    await loadTasks();
  } catch (cause) {
    formError.value = errorMessage(cause);
  } finally {
    actionLoading.value = false;
  }
}

function requestAction(action: "cancel" | "retry") {
  confirmAction.value = action;
}

async function confirmTaskAction() {
  if (!selectedTask.value || !confirmAction.value) return;
  actionLoading.value = true;
  actionError.value = "";
  try {
    const updated =
      confirmAction.value === "cancel"
        ? await tasksApi.cancelTask(projectId.value, selectedTask.value.id)
        : await tasksApi.retryTask(projectId.value, selectedTask.value.id);
    notice.value =
      confirmAction.value === "cancel"
        ? "任务已取消，当前 Attempt 已同步终止"
        : "失败任务已重新排队";
    selectedTask.value = updated;
    confirmAction.value = null;
    await refreshSelected();
  } catch (cause) {
    actionError.value = errorMessage(cause);
  } finally {
    actionLoading.value = false;
    confirmAction.value = null;
  }
}

async function requeueSelected() {
  if (!selectedTask.value || !canRequeue.value) return;
  actionLoading.value = true;
  actionError.value = "";
  try {
    await tasksApi.requeueTask(
      projectId.value,
      selectedTask.value.id,
      "development-user",
      "人工确认阻塞条件已满足",
    );
    notice.value = "阻塞任务已重新进入排队";
    await refreshSelected();
  } catch (cause) {
    actionError.value = errorMessage(cause);
  } finally {
    actionLoading.value = false;
  }
}

async function addDependency() {
  if (!selectedTask.value || !isUuid(upstreamTaskId.value)) return;
  actionLoading.value = true;
  actionError.value = "";
  try {
    await tasksApi.addDependency(
      projectId.value,
      selectedTask.value.id,
      upstreamTaskId.value,
      dependencyType.value,
    );
    notice.value = "任务依赖已保存，并重新计算 blocker";
    await refreshSelected();
  } catch (cause) {
    actionError.value = errorMessage(cause);
  } finally {
    actionLoading.value = false;
  }
}

async function releaseBlocker(blockerId: string) {
  actionLoading.value = true;
  actionError.value = "";
  try {
    await tasksApi.releaseBlocker(
      projectId.value,
      blockerId,
      "development-user",
      "重新检查依赖状态",
    );
    notice.value = "已重新检查 blocker";
    await refreshSelected();
  } catch (cause) {
    actionError.value = errorMessage(cause);
  } finally {
    actionLoading.value = false;
  }
}

watch(
  () => selectedTaskId.value,
  (taskId) => {
    if (taskId) void loadTaskDetail(taskId);
    else resetDetail();
  },
);

onMounted(async () => {
  await loadTasks();
  if (selectedTaskId.value) await loadTaskDetail(selectedTaskId.value);
});

onBeforeUnmount(() => {
  disposed = true;
  stopStream();
});
</script>

<template>
  <section class="production-task-page">
    <div class="breadcrumb-row">
      <RouterLink :to="{ name: 'project-detail', params: { projectId } }">
        ← 返回项目概览
      </RouterLink>
      <ProjectTabs :project-id="projectId" />
    </div>

    <StudioPageHeader
      eyebrow="ADVANCED / PRODUCTION TASKS"
      title="制作任务"
      description="项目级 PostgreSQL 任务、Attempt、Event、依赖和 blocker。任务运行由独立 production-worker 领取；页面只展示真实状态，不生成虚拟进度。"
    >
      <template #actions>
        <UiButton size="sm" @click="openCreate">新建制作任务</UiButton>
      </template>
    </StudioPageHeader>

    <UiAlert v-if="actionError" tone="error" title="操作未完成" :message="actionError" closable />
    <UiAlert v-if="notice" tone="success" title="任务已更新" :message="notice" closable />
    <UiLoadingState v-if="loading" title="正在读取制作任务" />
    <UiErrorState v-else-if="loadError" title="制作任务加载失败" :description="loadError">
      <UiButton variant="secondary" @click="loadTasks">重新加载</UiButton>
    </UiErrorState>

    <template v-else>
      <div class="task-summary-strip" aria-label="任务状态摘要">
        <div>
          <span>任务总数</span>
          <strong>{{ tasks.length }}</strong>
        </div>
        <div>
          <span>运行中</span>
          <strong>{{ statusCounts.RUNNING ?? 0 }}</strong>
        </div>
        <div>
          <span>阻塞</span>
          <strong>{{ statusCounts.BLOCKED ?? 0 }}</strong>
        </div>
        <div>
          <span>失败</span>
          <strong>{{ statusCounts.FAILED ?? 0 }}</strong>
        </div>
        <div>
          <span>成功</span>
          <strong>{{ statusCounts.SUCCEEDED ?? 0 }}</strong>
        </div>
      </div>

      <div class="task-filter-bar" role="region" aria-label="任务筛选">
        <label>
          <span>状态</span>
          <select v-model="filterStatus" @change="loadTasks">
            <option value="">全部状态</option>
            <option v-for="option in statusOptions" :key="option.value" :value="option.value">
              {{ option.label }}
            </option>
          </select>
        </label>
        <label>
          <span>任务类型</span>
          <select v-model="filterTaskType" @change="loadTasks">
            <option value="">全部任务类型</option>
            <option v-for="option in taskTypeOptions" :key="option.value" :value="option.value">
              {{ option.label }}
            </option>
          </select>
        </label>
        <label>
          <span>目标类型</span>
          <select v-model="filterTargetType" @change="loadTasks">
            <option value="">全部目标</option>
            <option
              v-for="option in filterTargetTypeOptions"
              :key="option.value"
              :value="option.value"
            >
              {{ option.label }}
            </option>
          </select>
        </label>
        <UiButton
          variant="ghost"
          size="sm"
          @click="
            filterStatus = '';
            filterTaskType = '';
            filterTargetType = '';
            loadTasks();
          "
        >
          清除筛选
        </UiButton>
      </div>

      <div class="task-workspace-grid">
        <section class="task-list-panel" aria-label="任务列表">
          <UiEmptyState
            v-if="!tasks.length"
            title="当前筛选下没有制作任务"
            description="任务由服务端创建后进入 PostgreSQL 队列；这里不会填充演示任务。"
          >
            <UiButton size="sm" @click="openCreate">创建第一个任务</UiButton>
          </UiEmptyState>
          <button
            v-for="task in tasks"
            v-else
            :key="task.id"
            type="button"
            class="task-card"
            :class="{ active: task.id === selectedTaskId }"
            :aria-current="task.id === selectedTaskId ? 'true' : undefined"
            @click="selectTask(task.id)"
          >
            <span class="task-card__status-rail" :data-status="task.status" aria-hidden="true" />
            <span class="task-card__body">
              <span class="task-card__topline">
                <UiStatusBadge :tone="statusTone(task.status)" :label="statusLabel(task.status)" />
                <small>{{ taskTypeLabel(task.task_type) }}</small>
              </span>
              <strong>{{ task.title }}</strong>
              <span class="task-card__meta">
                {{ targetTypeLabel(task.target_type) }} · 优先级 {{ task.priority }} · P{{
                  task.max_attempts
                }}
              </span>
              <span class="task-card__time">创建 {{ formatDate(task.created_at) }}</span>
            </span>
            <span class="task-card__arrow" aria-hidden="true">›</span>
          </button>
        </section>

        <section class="task-inspector" aria-label="任务详情">
          <UiEmptyState
            v-if="!selectedTask"
            title="选择一个任务"
            description="详情会从 PostgreSQL 读取 Attempt、Event、checkpoint、依赖和 blocker。"
          />
          <template v-else>
            <header class="task-inspector__header">
              <div>
                <p class="eyebrow">
                  {{ selectedTask.task_type }} · v{{ selectedAttemptNumber || "—" }}
                </p>
                <h2>{{ selectedTask.title }}</h2>
                <p>{{ selectedTask.description || "无任务说明" }}</p>
              </div>
              <div class="task-live-state" :data-state="liveState">
                <span aria-hidden="true" />
                {{
                  liveState === "live"
                    ? "SSE 实时"
                    : liveState === "connecting"
                      ? "SSE 连接中"
                      : ["SUCCEEDED", "FAILED", "CANCELLED"].includes(selectedTask.status)
                        ? "终态"
                        : "SSE 重连中"
                }}
              </div>
            </header>

            <div class="task-status-actions">
              <UiStatusBadge
                :tone="statusTone(selectedTask.status)"
                :label="statusLabel(selectedTask.status)"
              />
              <UiButton
                v-if="canCancel"
                variant="danger"
                size="sm"
                :disabled="actionLoading"
                @click="requestAction('cancel')"
              >
                取消任务
              </UiButton>
              <UiButton
                v-if="canRetry"
                variant="secondary"
                size="sm"
                :disabled="actionLoading"
                @click="requestAction('retry')"
              >
                重试失败任务
              </UiButton>
              <UiButton
                v-if="selectedTask.status === 'BLOCKED'"
                variant="secondary"
                size="sm"
                :disabled="actionLoading || !canRequeue"
                :title="
                  canRequeue ? '依赖已满足，可人工重新排队' : '仍有活动 blocker，不能重新排队'
                "
                @click="requeueSelected"
              >
                人工重新排队
              </UiButton>
            </div>

            <UiAlert
              v-if="selectedTask.error_code"
              tone="error"
              title="任务失败"
              :message="`${selectedTask.error_code} · ${selectedTask.error_summary ?? ''}`"
            />
            <UiAlert
              v-if="selectedTask.blocked_reason"
              tone="warning"
              title="任务阻塞原因"
              :message="selectedTask.blocked_reason"
            />

            <div class="task-detail-grid">
              <div>
                <span>目标</span><strong>{{ targetTypeLabel(selectedTask.target_type) }}</strong>
              </div>
              <div>
                <span>目标 ID</span><code>{{ selectedTask.target_id }}</code>
              </div>
              <div>
                <span>优先级</span><strong>{{ selectedTask.priority }}</strong>
              </div>
              <div>
                <span>尝试</span
                ><strong>{{ attempts.length }} / {{ selectedTask.max_attempts }}</strong>
              </div>
              <div>
                <span>可用时间</span><strong>{{ formatDate(selectedTask.available_at) }}</strong>
              </div>
              <div>
                <span>开始时间</span><strong>{{ formatDate(selectedTask.started_at) }}</strong>
              </div>
              <div>
                <span>结束时间</span><strong>{{ formatDate(selectedTask.finished_at) }}</strong>
              </div>
              <div>
                <span>超时</span><strong>{{ selectedTask.timeout_seconds }} 秒</strong>
              </div>
            </div>

            <div class="task-detail-sections">
              <UiPanel title="Attempt" eyebrow="LEASE / RECOVERY" :padded="false">
                <div v-if="attempts.length" class="attempt-list">
                  <article v-for="attempt in attempts" :key="attempt.id">
                    <div>
                      <strong>#{{ attempt.attempt_no }}</strong>
                      <UiStatusBadge
                        :tone="
                          attempt.status === 'SUCCEEDED'
                            ? 'success'
                            : attempt.status === 'RUNNING'
                              ? 'info'
                              : attempt.status === 'FAILED'
                                ? 'danger'
                                : 'neutral'
                        "
                        :label="attempt.status"
                      />
                      <span>{{ attempt.executor_key }} v{{ attempt.executor_version }}</span>
                    </div>
                    <p>
                      心跳 {{ formatDate(attempt.heartbeat_at) }} · 结束
                      {{ formatDate(attempt.finished_at) }}
                    </p>
                    <p v-if="attempt.error_code">
                      {{ attempt.error_code }} · {{ attempt.error_summary }}
                    </p>
                  </article>
                </div>
                <p v-else class="panel-empty">尚无 Attempt。</p>
              </UiPanel>

              <UiPanel title="Checkpoint" eyebrow="RECOVERY STATE" :padded="false">
                <div v-if="checkpoints.length" class="checkpoint-list">
                  <article v-for="checkpoint in checkpoints" :key="checkpoint.id">
                    <div>
                      <strong>{{ checkpoint.phase }}</strong>
                      <span>#{{ checkpoint.seq }}</span>
                    </div>
                    <p>{{ JSON.stringify(checkpoint.state) }}</p>
                    <code>SHA-256 {{ checkpoint.state_digest }}</code>
                  </article>
                </div>
                <p v-else class="panel-empty">尚未写入 checkpoint。</p>
              </UiPanel>

              <UiPanel title="Event" eyebrow="APPEND-ONLY SSE" :padded="false">
                <div v-if="events.length" class="event-list">
                  <article v-for="event in events" :key="event.id">
                    <div>
                      <strong>{{ eventLabel(event.event_type) }}</strong>
                      <span>#{{ event.seq }} · {{ formatDate(event.created_at) }}</span>
                    </div>
                    <p v-if="event.payload && Object.keys(event.payload).length">
                      {{ JSON.stringify(event.payload) }}
                    </p>
                    <small>{{ event.actor_ref }}</small>
                  </article>
                </div>
                <p v-else class="panel-empty">尚无 Event。</p>
              </UiPanel>

              <UiPanel title="依赖与 Blocker" eyebrow="RUNTIME GATE" :padded="false">
                <div v-if="dependencies.length" class="dependency-list">
                  <article v-for="dependency in dependencies" :key="dependency.id">
                    <strong>{{ PRODUCTION_DEPENDENCY_LABELS[dependency.dependency_type] }}</strong>
                    <code>{{ dependency.depends_on_task_id }}</code>
                  </article>
                </div>
                <p v-else class="panel-empty">该任务没有显式依赖。</p>
                <div class="dependency-form">
                  <select v-model="upstreamTaskId">
                    <option value="">选择上游任务</option>
                    <option
                      v-for="candidate in eligibleUpstreamTasks"
                      :key="candidate.id"
                      :value="candidate.id"
                    >
                      {{ candidate.title }} · {{ candidate.status }}
                    </option>
                  </select>
                  <select v-model="dependencyType">
                    <option
                      v-for="option in dependencyOptions"
                      :key="option.value"
                      :value="option.value"
                    >
                      {{ option.label }}
                    </option>
                  </select>
                  <UiButton
                    size="sm"
                    variant="secondary"
                    :disabled="actionLoading || !upstreamTaskId"
                    @click="addDependency"
                  >
                    添加依赖
                  </UiButton>
                </div>
                <div v-if="blockers.length" class="blocker-list">
                  <article
                    v-for="blocker in blockers"
                    :key="blocker.id"
                    :data-status="blocker.status"
                  >
                    <div>
                      <UiStatusBadge
                        :tone="blocker.status === 'ACTIVE' ? 'warning' : 'success'"
                        :label="blocker.status === 'ACTIVE' ? '阻塞中' : '已释放'"
                      />
                      <span>{{ PRODUCTION_DEPENDENCY_LABELS[blocker.blocker_type] }}</span>
                    </div>
                    <p>{{ blocker.reason }}</p>
                    <UiButton
                      v-if="blocker.status === 'ACTIVE'"
                      size="sm"
                      variant="ghost"
                      :disabled="actionLoading"
                      title="仅当依赖条件由真实业务事实满足后才会释放"
                      @click="releaseBlocker(blocker.id)"
                    >
                      重新检查 blocker
                    </UiButton>
                  </article>
                </div>
              </UiPanel>
            </div>
          </template>
        </section>
      </div>
    </template>

    <UiDialog
      :open="createOpen"
      title="新建制作任务"
      description="只创建服务端已注册的任务。目标编号和版本必须属于当前项目。"
      size="lg"
      @close="createOpen = false"
    >
      <form class="task-create-form" @submit.prevent="submitTask">
        <UiSelect
          v-model="createForm.taskType"
          label="任务类型"
          :options="taskTypeOptions"
          required
        />
        <UiInput v-model="createForm.title" label="任务名称" required />
        <UiTextarea
          v-model="createForm.description"
          label="任务说明"
          :rows="3"
          :maxlength="20000"
        />
        <label class="native-field">
          <span>目标类型</span>
          <select v-model="createForm.targetType" required>
            <option v-for="targetType in targetTypeOptions" :key="targetType" :value="targetType">
              {{ targetTypeLabel(targetType) }}
            </option>
          </select>
        </label>
        <UiInput
          v-model="createForm.targetId"
          label="目标稳定对象 ID"
          required
          hint="UUID；必须属于当前项目。"
        />
        <UiInput
          v-if="targetVersionRequired"
          v-model="createForm.targetVersionId"
          label="目标版本 ID"
          required
          hint="版本必须属于上述稳定对象。"
        />
        <div class="task-create-number-grid">
          <UiInput v-model="createForm.priority" label="优先级" input-type="number" />
          <UiInput v-model="createForm.maxAttempts" label="最大尝试" input-type="number" />
          <UiInput v-model="createForm.timeoutSeconds" label="超时秒数" input-type="number" />
        </div>
        <UiAlert v-if="formError" tone="error" title="无法创建任务" :message="formError" />
        <div class="task-dialog-actions">
          <UiButton variant="secondary" type="button" @click="createOpen = false">取消</UiButton>
          <UiButton type="submit" :loading="actionLoading">写入任务队列</UiButton>
        </div>
      </form>
    </UiDialog>

    <UiDialog
      :open="confirmAction !== null"
      :title="confirmAction === 'cancel' ? '确认取消任务？' : '确认重试任务？'"
      :description="
        confirmAction === 'cancel'
          ? '取消会将当前 Attempt 同步终止，但不会声称外部副作用已停止。'
          : '重试会创建新的 Attempt；已完成 checkpoint 的步骤不会重复执行。'
      "
      size="sm"
      @close="confirmAction = null"
    >
      <div class="task-dialog-actions">
        <UiButton variant="secondary" @click="confirmAction = null">返回</UiButton>
        <UiButton
          :variant="confirmAction === 'cancel' ? 'danger' : 'primary'"
          :loading="actionLoading"
          @click="confirmTaskAction"
        >
          {{ confirmAction === "cancel" ? "确认取消" : "确认重试" }}
        </UiButton>
      </div>
    </UiDialog>
  </section>
</template>

<style scoped>
.task-summary-strip {
  display: grid;
  grid-template-columns: repeat(5, minmax(100px, 1fr));
  gap: 1px;
  overflow: hidden;
  margin: var(--space-md) 0;
  border: 1px solid var(--color-border-subtle);
  border-radius: var(--radius-lg);
  background: var(--color-border-subtle);
}

.task-summary-strip > div {
  display: grid;
  gap: 4px;
  padding: var(--space-md);
  background: var(--color-surface-raised);
}

.task-summary-strip span,
.task-card__meta,
.task-card__time,
.task-inspector__header p,
.task-detail-grid span,
.attempt-list p,
.checkpoint-list p,
.checkpoint-list code,
.event-list p,
.event-list small,
.dependency-list code,
.blocker-list p,
.panel-empty {
  color: var(--color-text-secondary);
  font-size: var(--text-xs);
}

.task-summary-strip strong {
  font-family: var(--font-editorial);
  font-size: var(--text-xl);
}

.task-filter-bar {
  display: flex;
  flex-wrap: wrap;
  align-items: end;
  gap: var(--space-sm);
  margin-bottom: var(--space-md);
  padding: var(--space-md);
  border: 1px solid var(--color-border-subtle);
  border-radius: var(--radius-lg);
  background: var(--color-surface-raised);
}

.task-filter-bar label,
.native-field {
  display: grid;
  min-width: 150px;
  gap: 5px;
  color: var(--color-text-secondary);
  font-size: var(--text-xs);
}

.task-filter-bar select,
.native-field select,
.dependency-form select {
  min-height: var(--control-md);
  padding: 0 10px;
  border: 1px solid var(--color-border-subtle);
  border-radius: var(--radius-sm);
  color: var(--color-text-primary);
  background: var(--color-bg-deep);
}

.task-workspace-grid {
  display: grid;
  grid-template-columns: minmax(300px, 0.85fr) minmax(0, 1.6fr);
  gap: var(--space-md);
  align-items: start;
}

.task-list-panel {
  display: grid;
  gap: 8px;
}

.task-card {
  position: relative;
  display: grid;
  grid-template-columns: 4px minmax(0, 1fr) auto;
  gap: 12px;
  width: 100%;
  min-height: 132px;
  padding: 0;
  overflow: hidden;
  border: 1px solid var(--color-border-subtle);
  border-radius: var(--radius-md);
  color: var(--color-text-primary);
  text-align: left;
  background: var(--color-surface-raised);
  cursor: pointer;
}

.task-card:hover,
.task-card.active {
  border-color: var(--color-action-soft-strong);
}

.task-card.active {
  background: color-mix(in srgb, var(--color-action-soft) 35%, var(--color-surface-raised));
}

.task-card__status-rail {
  align-self: stretch;
  background: var(--color-text-tertiary);
}

.task-card__status-rail[data-status="RUNNING"] {
  background: var(--color-status-info);
}

.task-card__status-rail[data-status="SUCCEEDED"] {
  background: var(--color-status-success);
}

.task-card__status-rail[data-status="FAILED"] {
  background: var(--color-status-danger);
}

.task-card__status-rail[data-status="BLOCKED"],
.task-card__status-rail[data-status="WAITING_APPROVAL"],
.task-card__status-rail[data-status="WAITING_INPUT"] {
  background: var(--color-status-warning);
}

.task-card__body {
  display: grid;
  gap: 8px;
  padding: 16px 0;
}

.task-card__topline {
  display: flex;
  flex-wrap: wrap;
  align-items: center;
  gap: 8px;
}

.task-card__body strong {
  font-size: var(--text-md);
}

.task-card__arrow {
  align-self: center;
  padding-right: 16px;
  color: var(--color-text-tertiary);
  font-size: var(--text-xl);
}

.task-inspector {
  display: grid;
  gap: var(--space-md);
  min-width: 0;
  padding: var(--space-lg);
  border: 1px solid var(--color-border-subtle);
  border-radius: var(--radius-lg);
  background: var(--color-surface-raised);
}

.task-inspector__header {
  display: flex;
  align-items: flex-start;
  justify-content: space-between;
  gap: var(--space-md);
}

.task-inspector__header h2 {
  margin: 4px 0 8px;
}

.task-live-state {
  display: inline-flex;
  align-items: center;
  gap: 7px;
  min-width: max-content;
  color: var(--color-text-secondary);
  font-size: var(--text-xs);
}

.task-live-state span {
  width: 8px;
  height: 8px;
  border-radius: 50%;
  background: var(--color-text-tertiary);
}

.task-live-state[data-state="live"] span {
  background: var(--color-status-success);
}

.task-live-state[data-state="live"] {
  color: var(--color-status-success);
}

.task-live-state[data-state="error"] span {
  background: var(--color-status-danger);
}

.task-status-actions {
  display: flex;
  flex-wrap: wrap;
  align-items: center;
  gap: var(--space-sm);
}

.task-detail-grid {
  display: grid;
  grid-template-columns: repeat(auto-fit, minmax(150px, 1fr));
  gap: 1px;
  overflow: hidden;
  border: 1px solid var(--color-border-subtle);
  border-radius: var(--radius-md);
  background: var(--color-border-subtle);
}

.task-detail-grid > div {
  display: grid;
  min-width: 0;
  gap: 5px;
  padding: 10px;
  background: var(--color-bg-deep);
}

.task-detail-grid code {
  overflow-wrap: anywhere;
  font-size: 0.68rem;
}

.task-detail-sections {
  display: grid;
  gap: 12px;
}

.attempt-list article,
.checkpoint-list article,
.event-list article,
.blocker-list article {
  display: grid;
  gap: 6px;
  padding: 11px 14px;
  border-bottom: 1px solid var(--color-border-subtle);
}

.attempt-list article:last-child,
.checkpoint-list article:last-child,
.event-list article:last-child,
.blocker-list article:last-child {
  border-bottom: 0;
}

.attempt-list article > div,
.checkpoint-list article > div,
.event-list article > div,
.blocker-list article > div {
  display: flex;
  flex-wrap: wrap;
  align-items: center;
  gap: 8px;
}

.attempt-list p,
.checkpoint-list p,
.event-list p,
.blocker-list p {
  margin: 0;
  overflow-wrap: anywhere;
}

.checkpoint-list code,
.dependency-list code {
  display: block;
  min-width: 0;
  overflow-wrap: anywhere;
  white-space: normal;
}

.panel-empty {
  margin: 0;
  padding: 14px;
}

.dependency-list {
  display: grid;
  gap: 6px;
  padding: 10px 14px;
}

.dependency-list article {
  display: flex;
  flex-wrap: wrap;
  gap: 8px;
}

.dependency-form {
  display: flex;
  flex-wrap: wrap;
  gap: 8px;
  padding: 10px 14px;
  border-top: 1px solid var(--color-border-subtle);
}

.blocker-list article[data-status="ACTIVE"] {
  background: color-mix(in srgb, var(--color-status-warning) 7%, transparent);
}

.task-create-form {
  display: grid;
  gap: var(--space-md);
}

.task-create-number-grid {
  display: grid;
  grid-template-columns: repeat(3, minmax(0, 1fr));
  gap: var(--space-sm);
}

.task-dialog-actions {
  display: flex;
  justify-content: flex-end;
  gap: var(--space-sm);
}

@media (max-width: 1050px) {
  .task-workspace-grid {
    grid-template-columns: 1fr;
  }

  .task-summary-strip {
    grid-template-columns: repeat(3, minmax(100px, 1fr));
  }
}

@media (max-width: 620px) {
  .task-summary-strip,
  .task-create-number-grid {
    grid-template-columns: 1fr;
  }

  .task-filter-bar label,
  .task-filter-bar select {
    width: 100%;
  }

  .task-inspector {
    padding: 14px;
  }

  .task-inspector__header {
    display: grid;
  }
}
</style>
