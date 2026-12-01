<script setup lang="ts">
import { computed, onBeforeUnmount, onMounted, reactive, ref } from "vue";
import { useRoute } from "vue-router";

import {
  UiAlert,
  UiButton,
  UiEmptyState,
  UiErrorState,
  UiLoadingState,
  UiPanel,
  UiSelect,
  UiStatusBadge,
  UiTextarea,
} from "../design-system";
import { agentApi, openAgentEventStream } from "../features/agent/api";
import AgentRunState from "../features/agent/components/AgentRunState.vue";
import {
  formatRunDuration,
  riskLevelLabel,
  runStatusLabel,
  runStatusTone,
  skillBusinessLabel,
  stepTypeLabel,
  stepStatusLabel,
  stringifySummary,
  toolBusinessLabel,
} from "../features/agent/format";
import type {
  AgentApproval,
  AgentBusinessLink,
  AgentMessage,
  AgentProfile,
  AgentRun,
  AgentRunEvent,
  AgentSession,
  AgentStep,
} from "../features/agent/types";
import ProjectTabs from "../features/studio/components/ProjectTabs.vue";
import StudioPageHeader from "../features/studio/components/StudioPageHeader.vue";
import { studioApi } from "../features/studio/api";
import { errorMessage, formatDate } from "../features/studio/format";
import type { Episode, Project, StudioAsset } from "../features/studio/types";

const route = useRoute();
const projectId = computed(() => String(route.params.projectId ?? ""));
const project = ref<Project | null>(null);
const profiles = ref<AgentProfile[]>([]);
const sessions = ref<AgentSession[]>([]);
const selectedSessionId = ref("");
const selectedSession = ref<AgentSession | null>(null);
const messages = ref<AgentMessage[]>([]);
const runs = ref<AgentRun[]>([]);
const selectedRunId = ref("");
const selectedRun = ref<AgentRun | null>(null);
const steps = ref<AgentStep[]>([]);
const events = ref<AgentRunEvent[]>([]);
const approvals = ref<AgentApproval[]>([]);
const businessLinks = ref<AgentBusinessLink[]>([]);
const episodes = ref<Episode[]>([]);
const characterAssets = ref<StudioAsset[]>([]);
const loading = ref(true);
const sessionLoading = ref(false);
const runLoading = ref(false);
const submitting = ref(false);
const actionError = ref("");
const loadError = ref("");
const messageText = ref("");
const selectedSkillIds = ref<string[]>([]);
const selectedProfileSlug = ref("director");
const contextEpisodeId = ref("");
const contextAssetId = ref("");
const approvalNotes = reactive<Record<string, string>>({});
let eventSource: EventSource | null = null;
let pollTimer: number | null = null;

const profileOptions = computed(() =>
  profiles.value.map((profile) => ({ label: profile.name, value: profile.slug })),
);
const activeProfile = computed(() =>
  profiles.value.find((profile) => profile.slug === selectedSession.value?.profile_slug),
);
const providerConfigured = computed(() =>
  profiles.value.some((profile) => profile.provider_configured),
);
const availableSkills = computed(
  () =>
    activeProfile.value?.skill_allowlist.filter((skill) =>
      selectedSession.value?.skill_allowlist.includes(skill),
    ) ?? [],
);
const episodeOptions = computed(() =>
  episodes.value.map((episode) => ({
    value: episode.id,
    label: `EP${String(episode.episode_no).padStart(2, "0")} ${episode.title}`,
  })),
);
const assetOptions = computed(() =>
  characterAssets.value.map((asset) => ({ value: asset.id, label: asset.name })),
);
const toolSteps = computed(() => steps.value.filter((step) => step.step_type === "tool_call"));
const completedToolSteps = computed(() =>
  toolSteps.value.filter((step) => step.status === "succeeded"),
);
const completedSteps = computed(() => steps.value.filter((step) => step.status === "succeeded"));
const runApprovals = computed(() =>
  approvals.value.filter((approval) => approval.run_id === selectedRunId.value),
);
const isActiveRun = computed(() =>
  Boolean(
    selectedRun.value &&
    ["queued", "planning", "running", "waiting_approval", "waiting_user"].includes(
      selectedRun.value.status,
    ),
  ),
);
const totalTokens = computed(() =>
  selectedRun.value ? selectedRun.value.input_tokens + selectedRun.value.output_tokens : 0,
);
const runDuration = computed(() =>
  selectedRun.value
    ? formatRunDuration(selectedRun.value.started_at, selectedRun.value.finished_at)
    : "未开始",
);

async function loadInitial() {
  loading.value = true;
  loadError.value = "";
  try {
    const [projectData, profileData, sessionData, episodeData, assetData] = await Promise.all([
      studioApi.getProject(projectId.value),
      agentApi.listProfiles(),
      agentApi.listSessions(projectId.value),
      studioApi.listEpisodes(projectId.value),
      studioApi.listAssets(projectId.value, "character"),
    ]);
    project.value = projectData;
    profiles.value = profileData;
    sessions.value = sessionData.items;
    episodes.value = episodeData.items;
    characterAssets.value = assetData.items;
    contextEpisodeId.value = episodeData.items[0]?.id ?? "";
    contextAssetId.value = assetData.items[0]?.id ?? "";
    selectedProfileSlug.value = profileData[0]?.slug ?? "director";
    const requestedSessionId =
      typeof route.query.sessionId === "string" ? route.query.sessionId : "";
    const requestedRunId = typeof route.query.runId === "string" ? route.query.runId : "";
    let requestedSession = sessions.value.find((session) => session.id === requestedSessionId);
    if (!requestedSession && requestedRunId) {
      try {
        const requestedRun = await agentApi.getRun(requestedRunId);
        requestedSession =
          sessions.value.find((session) => session.id === requestedRun.session_id) ??
          (await agentApi.getSession(requestedRun.session_id));
        if (!sessions.value.some((session) => session.id === requestedSession?.id)) {
          sessions.value = [requestedSession, ...sessions.value];
        }
      } catch {
        requestedSession = undefined;
      }
    }
    if (requestedSession) {
      selectedSessionId.value = requestedSession.id;
      selectedSession.value = requestedSession;
      await loadSession();
    } else if (sessions.value[0]) {
      selectedSessionId.value = sessions.value[0].id;
    }
  } catch (cause) {
    loadError.value = errorMessage(cause);
  } finally {
    loading.value = false;
  }
}

async function createSession() {
  sessionLoading.value = true;
  actionError.value = "";
  try {
    const context = [
      contextEpisodeId.value
        ? {
            target_type: "EPISODE" as const,
            target_id: contextEpisodeId.value,
            role: "PRIMARY" as const,
          }
        : null,
      contextAssetId.value
        ? {
            target_type: "ASSET" as const,
            target_id: contextAssetId.value,
            role: "REFERENCE" as const,
          }
        : null,
    ].filter((item): item is NonNullable<typeof item> => item !== null);
    const created = await agentApi.createSession(
      projectId.value,
      selectedProfileSlug.value,
      "单集非媒体制作",
      context,
    );
    sessions.value = [created, ...sessions.value];
    selectedSessionId.value = created.id;
    selectedSession.value = created;
    await loadSession();
  } catch (cause) {
    actionError.value = errorMessage(cause);
  } finally {
    sessionLoading.value = false;
  }
}

async function selectSession(session: AgentSession) {
  selectedSessionId.value = session.id;
  selectedSession.value = session;
  selectedSkillIds.value = [];
  await loadSession();
}

async function loadSession() {
  if (!selectedSessionId.value) return;
  sessionLoading.value = true;
  actionError.value = "";
  closeStream();
  try {
    const [sessionData, messageData, runData, approvalData] = await Promise.all([
      agentApi.getSession(selectedSessionId.value),
      agentApi.listMessages(selectedSessionId.value),
      agentApi.listRuns(selectedSessionId.value),
      agentApi.listApprovals(projectId.value),
    ]);
    selectedSession.value = sessionData;
    messages.value = messageData;
    runs.value = runData;
    approvals.value = approvalData;
    const requestedRunId = typeof route.query.runId === "string" ? route.query.runId : "";
    selectedRunId.value =
      runData.find((run) => run.id === requestedRunId)?.id ?? runData[0]?.id ?? "";
    if (selectedRunId.value) {
      await loadRunDetail();
    } else {
      selectedRun.value = null;
      steps.value = [];
      events.value = [];
      businessLinks.value = [];
    }
  } catch (cause) {
    actionError.value = errorMessage(cause);
  } finally {
    sessionLoading.value = false;
  }
}

async function loadRun(run: AgentRun) {
  selectedRunId.value = run.id;
  await loadRunDetail();
}

async function loadRunDetail() {
  if (!selectedRunId.value) return;
  runLoading.value = true;
  try {
    const [runData, stepData, eventData, approvalData, linkData] = await Promise.all([
      agentApi.getRun(selectedRunId.value),
      agentApi.listSteps(selectedRunId.value),
      agentApi.listEvents(selectedRunId.value),
      agentApi.listApprovals(projectId.value),
      agentApi.listBusinessLinks(selectedRunId.value, projectId.value),
    ]);
    selectedRun.value = runData;
    steps.value = stepData;
    events.value = eventData;
    approvals.value = approvalData;
    businessLinks.value = linkData;
    const currentIndex = runs.value.findIndex((run) => run.id === runData.id);
    if (currentIndex >= 0) runs.value[currentIndex] = runData;
    if (isActiveRun.value) {
      ensureStream();
      startPolling();
    } else {
      closeStream();
      stopPolling();
    }
  } catch (cause) {
    actionError.value = errorMessage(cause);
  } finally {
    runLoading.value = false;
  }
}

function ensureStream() {
  if (!selectedRunId.value || eventSource) return;
  eventSource = openAgentEventStream(
    selectedRunId.value,
    (event) => {
      if (!events.value.some((item) => item.id === event.id)) {
        events.value = [...events.value, event];
      }
      if (
        event.event_type.startsWith("run.") ||
        event.event_type.startsWith("step.") ||
        event.event_type.startsWith("approval.") ||
        event.event_type.startsWith("tool.")
      ) {
        window.setTimeout(() => void loadRunDetail(), 120);
      }
    },
    () => {
      closeStream();
      startPolling();
    },
  );
}

function closeStream() {
  eventSource?.close();
  eventSource = null;
}

function startPolling() {
  if (pollTimer !== null) return;
  pollTimer = window.setInterval(() => {
    if (isActiveRun.value) void loadRunDetail();
  }, 3000);
}

function stopPolling() {
  if (pollTimer === null) return;
  window.clearInterval(pollTimer);
  pollTimer = null;
}

async function sendMessage() {
  if (!selectedSession.value || !messageText.value.trim()) return;
  submitting.value = true;
  actionError.value = "";
  try {
    const result = await agentApi.postMessage(
      selectedSession.value.id,
      messageText.value.trim(),
      selectedSkillIds.value,
    );
    messageText.value = "";
    messages.value = [...messages.value, result.message];
    runs.value = [result.run, ...runs.value];
    selectedRunId.value = result.run.id;
    await loadRunDetail();
  } catch (cause) {
    actionError.value = errorMessage(cause);
  } finally {
    submitting.value = false;
  }
}

function toggleSkill(skillId: string) {
  selectedSkillIds.value = selectedSkillIds.value.includes(skillId)
    ? selectedSkillIds.value.filter((item) => item !== skillId)
    : [...selectedSkillIds.value, skillId];
}

function profileLabel(profileSlug: string) {
  return profiles.value.find((profile) => profile.slug === profileSlug)?.name ?? "已保存的工作模式";
}

function stepBusinessLabel(step: AgentStep) {
  if (step.step_type === "tool_call") {
    return toolBusinessLabel(String(step.input_summary.tool_id ?? ""));
  }
  return stepTypeLabel(step.step_type);
}

function approvalImpact(approval: AgentApproval) {
  return approval.impact_summary.trim() || "服务端未提供业务影响摘要。";
}

function approvalObjects(approval: AgentApproval) {
  const found: string[] = [];
  const visit = (value: unknown, path: string) => {
    if (found.length >= 8) return;
    if (Array.isArray(value)) {
      value.forEach((item) => visit(item, path));
      return;
    }
    if (!value || typeof value !== "object") return;
    for (const [key, item] of Object.entries(value as Record<string, unknown>)) {
      if (
        typeof item === "string" &&
        (key.endsWith("_id") || key === "target_id") &&
        /^[0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{12}$/i.test(item)
      ) {
        found.push(`${key} · ${item.slice(0, 8)}…`);
      } else {
        visit(item, key);
      }
    }
  };
  visit(approval.parameter_summary, "");
  return found;
}

async function decide(approval: AgentApproval, decision: "approved" | "rejected") {
  actionError.value = "";
  try {
    await agentApi.decideApproval(
      projectId.value,
      approval.id,
      decision,
      approvalNotes[approval.id]?.trim() ?? "",
    );
    await loadRunDetail();
  } catch (cause) {
    actionError.value = errorMessage(cause);
  }
}

async function cancelRun() {
  if (!selectedRun.value) return;
  actionError.value = "";
  try {
    selectedRun.value = await agentApi.cancelRun(selectedRun.value.id);
    await loadRunDetail();
  } catch (cause) {
    actionError.value = errorMessage(cause);
  }
}

onMounted(async () => {
  await loadInitial();
  if (selectedSessionId.value) await loadSession();
});

onBeforeUnmount(() => {
  closeStream();
  stopPolling();
});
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
      eyebrow="AGENT STUDIO / PERSISTENT WORKSPACE"
      title="Agent 工作室"
      description="创作会话、执行记录、待确认操作和恢复状态均来自真实持久化数据；不展示模型隐式思维链。"
    />

    <UiAlert
      v-if="!providerConfigured && profiles.length"
      tone="warning"
      title="真实文本模型尚未配置"
      message="当前可以创建创作会话和待执行记录，但后台会明确失败。请通过安全的环境配置接入文本模型；不会使用模拟回复冒充真实执行。"
    />
    <UiAlert
      v-if="project"
      tone="info"
      title="创作会话会携带真实对象标签"
      message="分集和角色引用会在服务端校验后保存为创作会话上下文；Agent 仍只能调用当前工作模式授权的生产操作。"
    />
    <UiAlert v-if="actionError" tone="error" title="操作未完成" :message="actionError" closable />

    <UiLoadingState v-if="loading" title="正在读取 Agent 工作室" />
    <UiErrorState v-else-if="loadError" title="Agent 工作区加载失败" :description="loadError">
      <UiButton variant="secondary" @click="loadInitial">重新加载</UiButton>
    </UiErrorState>

    <div v-else class="agent-workspace">
      <aside class="agent-sessions">
        <UiPanel title="创作会话" eyebrow="CONVERSATIONS">
          <div class="agent-session-create">
            <UiSelect
              v-model="selectedProfileSlug"
              label="工作模式"
              :options="profileOptions"
              placeholder="选择工作模式"
            />
            <UiSelect
              v-model="contextEpisodeId"
              label="分集上下文"
              :options="episodeOptions"
              placeholder="可选：选择当前分集"
            />
            <UiSelect
              v-model="contextAssetId"
              label="角色上下文"
              :options="assetOptions"
              placeholder="可选：选择参考角色"
            />
            <UiButton size="sm" :loading="sessionLoading" @click="createSession">
              新建创作会话
            </UiButton>
          </div>
          <div v-if="sessions.length" class="agent-session-list">
            <button
              v-for="session in sessions"
              :key="session.id"
              type="button"
              :class="{ active: session.id === selectedSessionId }"
              @click="selectSession(session)"
            >
              <strong>{{ session.title }}</strong>
              <span
                >{{ profileLabel(session.profile_slug) }} · {{ session.production_type }} ·
                {{ formatDate(session.updated_at) }}</span
              >
              <div v-if="session.context.length" class="agent-context-tags">
                <small
                  v-for="context in session.context"
                  :key="`${context.target_type}:${context.target_id}`"
                >
                  {{ context.target_type }} · {{ context.label }}
                </small>
              </div>
            </button>
          </div>
          <p v-else class="agent-muted">尚无创作会话。新建后发送任务会创建真实执行记录。</p>
        </UiPanel>

        <UiPanel v-if="selectedSession && runs.length" title="执行记录" eyebrow="EXECUTION HISTORY">
          <div class="agent-run-list">
            <button
              v-for="run in runs"
              :key="run.id"
              type="button"
              :class="{ active: run.id === selectedRunId }"
              @click="loadRun(run)"
            >
              <UiStatusBadge
                :tone="runStatusTone(run.status)"
                :label="runStatusLabel(run.status)"
              />
              <span>{{ formatDate(run.created_at) }}</span>
              <small>{{ run.goal }}</small>
            </button>
          </div>
        </UiPanel>
      </aside>

      <section class="agent-conversation">
        <UiEmptyState
          v-if="!selectedSession"
          title="先创建一个创作会话"
          description="工作模式和允许的创作能力会在创建时保存为服务端快照。"
        />
        <template v-else>
          <UiPanel :title="selectedSession.title" :description="activeProfile?.description" padded>
            <div class="agent-context-tags agent-context-tags--session">
              <UiStatusBadge
                tone="info"
                :label="`${profileLabel(selectedSession.profile_slug)} · ${selectedSession.production_type}`"
              />
              <UiStatusBadge
                :tone="selectedSession.capability_status === 'READY' ? 'success' : 'warning'"
                :label="`能力 ${selectedSession.capability_status}`"
              />
              <small
                v-for="context in selectedSession.context"
                :key="`${context.target_type}:${context.target_id}`"
              >
                {{ context.target_type }} · {{ context.label }}
              </small>
            </div>
            <div v-if="messages.length" class="agent-message-list" aria-live="polite">
              <article
                v-for="message in messages"
                :key="message.id"
                :class="['agent-message', `agent-message--${message.role}`]"
              >
                <header>
                  <strong>{{ message.role === "user" ? "你" : "助手" }}</strong>
                  <time>{{ formatDate(message.created_at) }}</time>
                </header>
                <p>{{ message.content }}</p>
              </article>
            </div>
            <div v-else class="agent-conversation-empty">
              <p>此创作会话尚无消息。发送任务后，系统只会创建真实的待执行记录。</p>
            </div>

            <form class="agent-composer" @submit.prevent="sendMessage">
              <UiTextarea
                v-model="messageText"
                label="创作任务"
                :rows="4"
                :max-length="50000"
                placeholder="例如：请基于当前项目，创建一个新剧本，规划 3 集内容，并提取主要角色。"
                hint="会产生业务写入的操作会在服务端暂停，并进入待确认状态。"
              />
              <fieldset v-if="availableSkills.length" class="agent-skill-picker">
                <legend>本次加载创作技能</legend>
                <button
                  v-for="skillId in availableSkills"
                  :key="skillId"
                  type="button"
                  :class="{ active: selectedSkillIds.includes(skillId) }"
                  @click="toggleSkill(skillId)"
                >
                  {{ skillBusinessLabel(skillId) }}
                </button>
              </fieldset>
              <div class="agent-composer__actions">
                <span>上下文按创作会话历史和选定技能装配，不会序列化整个项目。</span>
                <UiButton type="submit" :loading="submitting" :disabled="!messageText.trim()">
                  发送任务
                </UiButton>
              </div>
            </form>
          </UiPanel>

          <div v-if="runApprovals.length" class="agent-approval-stack">
            <UiAlert
              tone="warning"
              title="本次执行等待确认"
              message="确认只覆盖下列已经声明的单次操作，不扩大本次允许的创作能力。"
            />
            <UiPanel
              v-for="approval in runApprovals"
              :key="approval.id"
              :title="toolBusinessLabel(approval.tool_id)"
              :eyebrow="`待确认 · ${riskLevelLabel(approval.risk_level)}`"
              :class="`agent-approval-card agent-approval-card--${approval.risk_level}`"
            >
              <div class="agent-approval-primary">
                <div>
                  <span>将执行</span>
                  <strong>{{ toolBusinessLabel(approval.tool_id) }}</strong>
                </div>
                <div>
                  <span>影响摘要</span>
                  <strong>{{ approvalImpact(approval) }}</strong>
                </div>
                <div v-if="approvalObjects(approval).length">
                  <span>涉及对象</span>
                  <strong>{{ approvalObjects(approval).join("；") }}</strong>
                </div>
                <div>
                  <span>风险等级</span>
                  <strong :class="`agent-risk agent-risk--${approval.risk_level}`">
                    {{ riskLevelLabel(approval.risk_level) }}
                  </strong>
                </div>
                <div>
                  <span>模型用量与成本</span>
                  <strong>
                    本次执行已记录 {{ totalTokens }} Token（输入
                    {{ selectedRun?.input_tokens ?? 0 }} / 输出
                    {{ selectedRun?.output_tokens ?? 0 }}）；该生产操作不增加媒体、GPU
                    或计费成本，模型用量按真实记录展示。
                  </strong>
                </div>
                <div>
                  <span>拒绝的后果</span>
                  <strong
                    >拒绝后本次执行会停止，该操作不会写入业务数据；已产生的模型用量不会回退。</strong
                  >
                </div>
              </div>
              <details class="agent-technical-details">
                <summary>技术参数</summary>
                <dl class="agent-approval-meta">
                  <div>
                    <dt>过期时间</dt>
                    <dd>{{ formatDate(approval.expires_at) }}</dd>
                  </div>
                  <div>
                    <dt>操作标识 / 版本</dt>
                    <dd>{{ approval.tool_id }} · v{{ approval.tool_version }}</dd>
                  </div>
                </dl>
                <pre class="agent-json">{{
                  stringifySummary(approval.parameter_summary, 2400)
                }}</pre>
              </details>
              <UiTextarea
                v-model="approvalNotes[approval.id]"
                label="确认说明"
                :rows="2"
                :max-length="500"
                placeholder="可选，会保存到本次确认记录"
              />
              <div class="agent-approval-actions">
                <UiButton variant="danger" @click="decide(approval, 'rejected')"> 拒绝 </UiButton>
                <UiButton @click="decide(approval, 'approved')">批准当前操作</UiButton>
              </div>
            </UiPanel>
          </div>

          <UiPanel
            v-if="selectedRun"
            title="执行结果"
            eyebrow="EXECUTION RESULT"
            description="结果、用量和页面回跳都来自当前执行记录与业务页面。"
          >
            <div class="agent-result-head">
              <UiStatusBadge
                :tone="runStatusTone(selectedRun.status)"
                :label="runStatusLabel(selectedRun.status)"
              />
              <span>{{ profileLabel(selectedRun.profile_slug) }}</span>
            </div>
            <p v-if="selectedRun.result_summary" class="agent-result-summary">
              {{ selectedRun.result_summary }}
            </p>
            <p v-else class="agent-result-placeholder">
              {{
                isActiveRun ? "执行尚未结束，当前没有最终结果摘要。" : "本次执行没有返回结果摘要。"
              }}
            </p>
            <dl class="agent-result-metrics">
              <div>
                <dt>输入 Token</dt>
                <dd>{{ selectedRun.input_tokens }}</dd>
              </div>
              <div>
                <dt>输出 Token</dt>
                <dd>{{ selectedRun.output_tokens }}</dd>
              </div>
              <div>
                <dt>耗时</dt>
                <dd>{{ runDuration }}</dd>
              </div>
              <div>
                <dt>结束时间</dt>
                <dd>
                  {{ selectedRun.finished_at ? formatDate(selectedRun.finished_at) : "尚未结束" }}
                </dd>
              </div>
              <div>
                <dt>完成步骤</dt>
                <dd>{{ completedSteps.length }} / {{ steps.length }}</dd>
              </div>
              <div>
                <dt>完成操作</dt>
                <dd>{{ completedToolSteps.length }}</dd>
              </div>
            </dl>
            <section class="agent-result-operations">
              <h3>已完成的业务操作</h3>
              <p v-if="!completedToolSteps.length" class="agent-muted">
                当前没有已完成的业务写入操作。
              </p>
              <ul v-else>
                <li v-for="step in completedToolSteps" :key="step.id">
                  <strong>{{ stepBusinessLabel(step) }}</strong>
                  <span>
                    第 {{ step.step_no }} 步 ·
                    {{ step.finished_at ? formatDate(step.finished_at) : "完成时间未记录" }}
                  </span>
                </li>
              </ul>
            </section>
            <div class="agent-result-links">
              <RouterLink
                v-for="link in businessLinks"
                :key="`${link.invocation_id}:${link.target_type}:${link.target_id}`"
                class="button-secondary"
                :to="link.route"
              >
                {{ link.label }} · {{ link.target_type }} · {{ link.action }}
              </RouterLink>
              <RouterLink
                class="button-secondary"
                :to="{ name: 'project-detail', params: { projectId } }"
              >
                项目概览
              </RouterLink>
              <RouterLink
                class="button-secondary"
                :to="{ name: 'project-scripts', params: { projectId } }"
              >
                剧本
              </RouterLink>
              <RouterLink
                class="button-secondary"
                :to="{ name: 'project-episodes', params: { projectId } }"
              >
                分集
              </RouterLink>
              <RouterLink
                class="button-secondary"
                :to="{ name: 'project-characters', params: { projectId } }"
              >
                资产
              </RouterLink>
            </div>
            <p class="agent-muted">
              {{
                businessLinks.length
                  ? "以上对象入口来自服务端返回的业务结果，不从自然语言摘要推断对象编号。"
                  : "本次执行没有产生可定位的业务对象引用。"
              }}
            </p>
          </UiPanel>
        </template>
      </section>

      <aside class="agent-inspector">
        <UiPanel
          v-if="selectedRun"
          title="执行详情"
          :eyebrow="`${profileLabel(selectedRun.profile_slug)} · 第 ${selectedRun.attempt_count} 次尝试`"
        >
          <div class="agent-run-summary">
            <AgentRunState
              :status="selectedRun.status"
              :approval-count="runApprovals.length"
              @cancel="cancelRun"
            />
          </div>
          <p class="agent-run-goal">{{ selectedRun.goal }}</p>
          <dl class="agent-metrics">
            <div>
              <dt>输入 Token</dt>
              <dd>{{ selectedRun.input_tokens }}</dd>
            </div>
            <div>
              <dt>输出 Token</dt>
              <dd>{{ selectedRun.output_tokens }}</dd>
            </div>
            <div>
              <dt>耗时</dt>
              <dd>{{ runDuration }}</dd>
            </div>
            <div>
              <dt>结束时间</dt>
              <dd>
                {{ selectedRun.finished_at ? formatDate(selectedRun.finished_at) : "尚未结束" }}
              </dd>
            </div>
          </dl>
          <p class="agent-tech-caption">技术信息收在下方“执行追踪”中，保留审计能力。</p>
        </UiPanel>

        <UiPanel v-if="selectedRun" title="执行步骤" eyebrow="EXECUTION STEPS">
          <UiLoadingState v-if="runLoading" title="刷新执行记录" />
          <ol v-else class="agent-step-list">
            <li v-for="step in steps" :key="step.id" :class="`agent-step--${step.status}`">
              <div>
                <UiStatusBadge
                  :tone="
                    step.status === 'succeeded'
                      ? 'success'
                      : step.status === 'failed'
                        ? 'danger'
                        : step.status === 'running'
                          ? 'info'
                          : 'neutral'
                  "
                  :label="stepStatusLabel(step.status)"
                />
                <strong>第 {{ step.step_no }} 步 · {{ stepBusinessLabel(step) }}</strong>
              </div>
              <p v-if="step.step_type === 'model_call'">
                {{ String(step.output_summary.plan_summary || "模型调用进行中") }}
              </p>
              <p v-else>{{ stepTypeLabel(step.step_type) }}</p>
              <small v-if="step.error_summary">{{ step.error_summary }}</small>
              <details class="agent-technical-details">
                <summary>步骤技术信息</summary>
                <pre class="agent-json">{{ stringifySummary(step.input_summary) }}</pre>
                <pre v-if="step.output_summary" class="agent-json">{{
                  stringifySummary(step.output_summary, 4000)
                }}</pre>
              </details>
            </li>
          </ol>
        </UiPanel>

        <UiPanel v-if="toolSteps.length" title="执行追踪" eyebrow="EXECUTION TRACE">
          <article v-for="step in toolSteps" :key="step.id" class="agent-tool-card">
            <header>
              <strong>{{ toolBusinessLabel(String(step.input_summary.tool_id ?? "")) }}</strong>
              <UiStatusBadge
                :tone="
                  step.status === 'succeeded'
                    ? 'success'
                    : step.status === 'failed'
                      ? 'danger'
                      : 'warning'
                "
                :label="stepStatusLabel(step.status)"
              />
            </header>
            <p>操作标识保留在折叠的技术信息中。</p>
            <details class="agent-technical-details">
              <summary>技术参数</summary>
              <code>{{ String(step.input_summary.tool_id ?? "未提供操作标识") }}</code>
              <pre class="agent-json">{{ stringifySummary(step.input_summary) }}</pre>
            </details>
            <details v-if="step.output_summary">
              <summary>查看结果数据</summary>
              <pre class="agent-json">{{ stringifySummary(step.output_summary, 4000) }}</pre>
            </details>
          </article>
        </UiPanel>

        <UiPanel v-if="events.length" title="运行事件" eyebrow="AUDIT EVENTS">
          <details class="agent-technical-details">
            <summary>展开追加式事件记录</summary>
            <ol class="agent-event-list">
              <li v-for="event in events.slice(-12)" :key="event.id">
                <span>#{{ event.seq }}</span>
                <strong>{{ event.event_type }}</strong>
                <time>{{ formatDate(event.created_at) }}</time>
              </li>
            </ol>
          </details>
        </UiPanel>
      </aside>
    </div>
  </section>
</template>

<style scoped>
.agent-workspace {
  display: grid;
  grid-template-columns: minmax(210px, 0.72fr) minmax(420px, 1.75fr) minmax(270px, 0.95fr);
  gap: var(--space-md);
  align-items: start;
}

.agent-sessions,
.agent-conversation,
.agent-inspector,
.agent-approval-stack {
  display: grid;
  min-width: 0;
  gap: var(--space-md);
}

.agent-workspace > * {
  min-width: 0;
}

.agent-session-create {
  display: grid;
  gap: var(--space-sm);
  padding-bottom: var(--space-md);
  border-bottom: 1px solid var(--color-border-subtle);
}

.agent-context-tags {
  display: flex;
  flex-wrap: wrap;
  gap: 5px;
}

.agent-context-tags small {
  max-width: 100%;
  padding: 4px 7px;
  overflow: hidden;
  border: 1px solid var(--color-border-subtle);
  border-radius: var(--radius-full);
  color: var(--color-text-secondary);
  background: var(--color-bg-deep);
  font-size: 0.68rem;
  text-overflow: ellipsis;
  white-space: nowrap;
}

.agent-context-tags--session {
  margin-bottom: var(--space-md);
}

.agent-session-list,
.agent-run-list {
  display: grid;
  gap: var(--space-xs);
  margin-top: var(--space-md);
}

.agent-session-list button,
.agent-run-list button {
  display: grid;
  gap: 4px;
  padding: var(--space-sm);
  border: 1px solid transparent;
  border-radius: var(--radius-md);
  color: var(--color-text-secondary);
  background: var(--color-surface-raised);
  text-align: left;
  cursor: pointer;
}

.agent-session-list button.active,
.agent-run-list button.active,
.agent-session-list button:hover,
.agent-run-list button:hover {
  border-color: var(--color-action-primary);
}

.agent-session-list span,
.agent-run-list span,
.agent-run-list small {
  overflow: hidden;
  color: var(--color-text-tertiary);
  font-size: var(--text-xs);
  text-overflow: ellipsis;
}

.agent-run-list small {
  display: -webkit-box;
  -webkit-box-orient: vertical;
  -webkit-line-clamp: 2;
}

.agent-message-list {
  display: grid;
  max-height: 42vh;
  gap: var(--space-md);
  overflow: auto;
  padding-right: var(--space-xs);
}

.agent-message {
  max-width: 88%;
  padding: var(--space-md);
  border: 1px solid var(--color-border-subtle);
  border-radius: var(--radius-lg);
  background: var(--color-surface-raised);
}

.agent-message--user {
  margin-left: auto;
  border-color: color-mix(in srgb, var(--color-action-primary) 35%, transparent);
  background: var(--color-action-soft);
}

.agent-message header {
  display: flex;
  justify-content: space-between;
  gap: var(--space-sm);
  color: var(--color-text-tertiary);
  font-size: var(--text-xs);
}

.agent-message p {
  margin: var(--space-sm) 0 0;
  white-space: pre-wrap;
}

.agent-conversation-empty {
  padding: var(--space-xl);
  border: 1px dashed var(--color-border-subtle);
  border-radius: var(--radius-lg);
  color: var(--color-text-secondary);
  text-align: center;
}

.agent-composer {
  display: grid;
  gap: var(--space-md);
  margin-top: var(--space-lg);
  padding-top: var(--space-lg);
  border-top: 1px solid var(--color-border-subtle);
}

.agent-skill-picker {
  display: flex;
  flex-wrap: wrap;
  gap: var(--space-xs);
  margin: 0;
  padding: 0;
  border: 0;
}

.agent-skill-picker legend {
  width: 100%;
  margin-bottom: var(--space-xs);
  color: var(--color-text-secondary);
  font-size: var(--text-xs);
}

.agent-skill-picker button {
  padding: 6px 10px;
  border: 1px solid var(--color-border-subtle);
  border-radius: var(--radius-full);
  color: var(--color-text-secondary);
  background: transparent;
}

.agent-skill-picker button.active {
  border-color: var(--color-action-primary);
  color: var(--color-action-primary);
  background: var(--color-action-soft);
}

.agent-composer__actions,
.agent-approval-actions,
.agent-run-summary {
  display: flex;
  align-items: center;
  justify-content: space-between;
  gap: var(--space-sm);
}

.agent-composer__actions span,
.agent-muted {
  color: var(--color-text-tertiary);
  font-size: var(--text-xs);
}

.agent-approval-meta,
.agent-metrics {
  display: grid;
  grid-template-columns: repeat(auto-fit, minmax(110px, 1fr));
  gap: var(--space-sm);
}

.agent-approval-meta div,
.agent-metrics div {
  padding: var(--space-sm);
  border-radius: var(--radius-sm);
  background: var(--color-surface-raised);
}

dt {
  color: var(--color-text-tertiary);
  font-size: var(--text-xs);
}

dd {
  margin: 2px 0 0;
}

.agent-json {
  max-height: 220px;
  overflow: auto;
  padding: var(--space-sm);
  border: 1px solid var(--color-border-subtle);
  border-radius: var(--radius-sm);
  color: var(--color-text-secondary);
  background: var(--color-bg-deep);
  font: 0.72rem/1.45 var(--font-mono);
  white-space: pre-wrap;
  word-break: break-word;
}

.agent-run-goal,
.agent-result-summary {
  color: var(--color-text-secondary);
  line-height: 1.65;
}

.agent-result-summary {
  padding: var(--space-sm);
  border-left: 2px solid var(--color-status-success);
  background: var(--color-surface-raised);
}

.agent-result-head,
.agent-result-links {
  display: flex;
  flex-wrap: wrap;
  align-items: center;
  gap: var(--space-sm);
}

.agent-result-head {
  justify-content: space-between;
}

.agent-result-head > span {
  color: var(--color-text-tertiary);
  font-size: var(--text-xs);
}

.agent-result-placeholder {
  margin: var(--space-md) 0;
  padding: var(--space-md);
  border: 1px dashed var(--color-border-subtle);
  border-radius: var(--radius-md);
  color: var(--color-text-secondary);
  font-size: var(--text-sm);
}

.agent-result-metrics {
  display: grid;
  grid-template-columns: repeat(auto-fit, minmax(110px, 1fr));
  gap: var(--space-sm);
  margin: var(--space-md) 0;
}

.agent-result-metrics div {
  padding: var(--space-sm);
  border-radius: var(--radius-sm);
  background: var(--color-bg-deep);
}

.agent-result-metrics dt {
  color: var(--color-text-tertiary);
  font-size: var(--text-xs);
}

.agent-result-metrics dd {
  margin: var(--space-xs) 0 0;
  color: var(--color-text-secondary);
  font-size: var(--text-sm);
}

.agent-result-operations {
  margin: var(--space-md) 0;
}

.agent-result-operations h3 {
  margin: 0 0 var(--space-sm);
  font-size: var(--text-md);
}

.agent-result-operations ul {
  display: grid;
  gap: var(--space-xs);
  margin: 0;
  padding: 0;
  list-style: none;
}

.agent-result-operations li {
  display: flex;
  flex-wrap: wrap;
  align-items: center;
  justify-content: space-between;
  gap: var(--space-sm);
  padding: var(--space-sm);
  border: 1px solid var(--color-border-subtle);
  border-radius: var(--radius-sm);
  background: var(--color-bg-deep);
}

.agent-result-operations span {
  color: var(--color-text-tertiary);
  font-size: var(--text-xs);
}

.agent-result-links {
  margin-top: var(--space-md);
}

.agent-result-links .button-secondary {
  min-height: var(--control-sm);
  padding: 0 var(--space-md);
  font-size: var(--text-sm);
}

.agent-approval-primary {
  display: grid;
  gap: var(--space-sm);
  margin-bottom: var(--space-md);
}

.agent-approval-primary > div {
  display: grid;
  gap: 2px;
  padding: var(--space-sm);
  border: 1px solid var(--color-border-subtle);
  border-radius: var(--radius-sm);
  background: var(--color-bg-deep);
}

.agent-approval-primary span {
  color: var(--color-text-tertiary);
  font-size: var(--text-xs);
}

.agent-approval-primary strong {
  color: var(--color-text-secondary);
  font-size: var(--text-sm);
  font-weight: var(--weight-regular);
  line-height: var(--leading-md);
}

.agent-risk--high,
.agent-risk--critical {
  color: var(--color-status-danger) !important;
}

.agent-risk--medium {
  color: var(--color-status-warning) !important;
}

.agent-approval-card--high,
.agent-approval-card--critical {
  border-color: var(--color-danger-border);
}

.agent-approval-card--medium {
  border-color: var(--color-warning-border);
}

.agent-technical-details {
  margin-top: var(--space-sm);
  border: 1px solid var(--color-border-subtle);
  border-radius: var(--radius-sm);
  background: var(--color-bg-deep);
}

.agent-technical-details summary {
  padding: var(--space-sm);
  color: var(--color-text-tertiary);
  cursor: pointer;
  font-size: var(--text-xs);
}

.agent-technical-details code {
  display: block;
  padding: 0 var(--space-sm) var(--space-sm);
  color: var(--color-text-secondary);
  font-family: var(--font-code);
  font-size: var(--text-xs);
  overflow-wrap: anywhere;
}

.agent-technical-details[open] summary {
  border-bottom: 1px solid var(--color-border-subtle);
}

.agent-tech-caption {
  margin: var(--space-sm) 0 0;
  color: var(--color-text-tertiary);
  font-size: var(--text-xs);
}

.agent-tool-card > p {
  margin: 0;
  color: var(--color-text-tertiary);
  font-size: var(--text-xs);
}

.agent-step-list,
.agent-event-list {
  display: grid;
  gap: var(--space-sm);
  margin: 0;
  padding: 0;
  list-style: none;
}

.agent-step-list li {
  display: grid;
  gap: 5px;
  padding: var(--space-sm);
  border-left: 2px solid var(--color-border-strong);
  background: var(--color-surface-raised);
}

.agent-step-list li > div {
  display: flex;
  align-items: center;
  gap: var(--space-xs);
}

.agent-step-list p {
  margin: 0;
  color: var(--color-text-secondary);
  font-size: var(--text-sm);
}

.agent-step-list small {
  color: var(--color-status-danger);
}

.agent-tool-card {
  display: grid;
  gap: var(--space-sm);
  margin-bottom: var(--space-md);
}

.agent-tool-card header {
  display: flex;
  align-items: center;
  justify-content: space-between;
}

.agent-tool-card summary {
  color: var(--color-text-secondary);
  cursor: pointer;
}

.agent-event-list li {
  display: grid;
  grid-template-columns: 34px minmax(0, 1fr) auto;
  gap: var(--space-xs);
  color: var(--color-text-tertiary);
  font-size: var(--text-xs);
}

.agent-event-list strong {
  overflow: hidden;
  color: var(--color-text-secondary);
  text-overflow: ellipsis;
  white-space: nowrap;
}

@media (max-width: 1180px) {
  .agent-workspace {
    grid-template-columns: minmax(190px, 0.65fr) minmax(0, 1.6fr);
  }

  .agent-inspector {
    grid-column: 1 / -1;
    grid-template-columns: repeat(2, minmax(0, 1fr));
    align-items: start;
  }
}

@media (max-width: 900px) {
  .agent-workspace,
  .agent-inspector {
    grid-template-columns: 1fr;
  }

  .agent-message {
    max-width: 100%;
  }

  .agent-composer__actions {
    align-items: stretch;
    flex-direction: column;
  }
}
</style>
