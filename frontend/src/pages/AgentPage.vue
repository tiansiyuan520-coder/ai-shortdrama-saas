<script setup lang="ts">
import { computed, onBeforeUnmount, onMounted, reactive, ref } from "vue";
import { useRoute, useRouter } from "vue-router";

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
  runStatusLabel,
  runStatusTone,
  stepStatusLabel,
  stringifySummary,
} from "../features/agent/format";
import type {
  AgentApproval,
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
import type { Project } from "../features/studio/types";

const route = useRoute();
const router = useRouter();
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
const loading = ref(true);
const sessionLoading = ref(false);
const runLoading = ref(false);
const submitting = ref(false);
const actionError = ref("");
const loadError = ref("");
const messageText = ref("");
const selectedSkillIds = ref<string[]>([]);
const selectedProfileSlug = ref("director");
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
const toolSteps = computed(() => steps.value.filter((step) => step.step_type === "tool_call"));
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

async function loadInitial() {
  loading.value = true;
  loadError.value = "";
  try {
    const [projectData, profileData, sessionData] = await Promise.all([
      studioApi.getProject(projectId.value),
      agentApi.listProfiles(),
      agentApi.listSessions(projectId.value),
    ]);
    project.value = projectData;
    profiles.value = profileData;
    sessions.value = sessionData.items;
    selectedProfileSlug.value = profileData[0]?.slug ?? "director";
    if (sessions.value[0]) {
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
    const created = await agentApi.createSession(projectId.value, selectedProfileSlug.value);
    sessions.value = [created, ...sessions.value];
    selectedSessionId.value = created.id;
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
    selectedRunId.value = runData[0]?.id ?? "";
    if (selectedRunId.value) {
      await loadRunDetail();
    } else {
      selectedRun.value = null;
      steps.value = [];
      events.value = [];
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
    const [runData, stepData, eventData, approvalData] = await Promise.all([
      agentApi.getRun(selectedRunId.value),
      agentApi.listSteps(selectedRunId.value),
      agentApi.listEvents(selectedRunId.value),
      agentApi.listApprovals(projectId.value),
    ]);
    selectedRun.value = runData;
    steps.value = stepData;
    events.value = eventData;
    approvals.value = approvalData;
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

async function decide(approval: AgentApproval, decision: "approved" | "rejected") {
  actionError.value = "";
  try {
    await agentApi.decideApproval(approval.id, decision, approvalNotes[approval.id]?.trim() ?? "");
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

function openRunCenter() {
  void router.push({
    name: "project-agent-admin",
    params: { projectId: projectId.value },
  });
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
      eyebrow="Controlled agent workspace"
      title="助手"
      description="对话、计划、步骤、Tool、审批和恢复记录均来自真实持久化 Run；不展示模型隐式思维链。"
    >
      <template #actions>
        <UiButton variant="secondary" @click="openRunCenter">AI 运行中心</UiButton>
      </template>
    </StudioPageHeader>

    <UiAlert
      v-if="!providerConfigured && profiles.length"
      tone="warning"
      title="真实文本模型尚未配置"
      message="当前可以创建 Session 和待运行 Run，但 Worker 会以 MODEL_PROVIDER_NOT_CONFIGURED 明确失败。请通过环境变量注入 AGENT_MODEL 与 AGENT_API_KEY；Stub 不能用于验收。"
    />
    <UiAlert v-if="actionError" tone="error" title="操作未完成" :message="actionError" closable />

    <UiLoadingState v-if="loading" title="正在读取 Agent 工作区" />
    <UiErrorState v-else-if="loadError" title="Agent 工作区加载失败" :description="loadError">
      <UiButton variant="secondary" @click="loadInitial">重新加载</UiButton>
    </UiErrorState>

    <div v-else class="agent-workspace">
      <aside class="agent-sessions">
        <UiPanel title="会话" eyebrow="Sessions">
          <div class="agent-session-create">
            <UiSelect
              v-model="selectedProfileSlug"
              label="Agent Profile"
              :options="profileOptions"
              placeholder="选择 Profile"
            />
            <UiButton size="sm" :loading="sessionLoading" @click="createSession">
              新建会话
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
              <span>{{ session.profile_slug }} · {{ formatDate(session.updated_at) }}</span>
            </button>
          </div>
          <p v-else class="agent-muted">尚无 Session。新建后发送任务会创建持久 Run。</p>
        </UiPanel>

        <UiPanel v-if="selectedSession && runs.length" title="Run 历史" eyebrow="Persistent runs">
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
          title="先创建一个 Agent Session"
          description="Agent Definition 和 Tool Scope 会在创建时写入服务端快照。"
        />
        <template v-else>
          <UiPanel :title="selectedSession.title" :description="activeProfile?.description" padded>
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
              <p>此 Session 尚无消息。发送自然语言任务后，API 只返回真实排队 Run。</p>
            </div>

            <form class="agent-composer" @submit.prevent="sendMessage">
              <UiTextarea
                v-model="messageText"
                label="任务"
                :rows="4"
                :max-length="50000"
                placeholder="例如：请基于当前项目，创建一个新剧本，规划 3 集内容，并提取主要角色。"
                hint="写 Tool 会在服务端暂停并进入 waiting_approval。"
              />
              <fieldset v-if="availableSkills.length" class="agent-skill-picker">
                <legend>本次加载 Skill</legend>
                <button
                  v-for="skillId in availableSkills"
                  :key="skillId"
                  type="button"
                  :class="{ active: selectedSkillIds.includes(skillId) }"
                  @click="toggleSkill(skillId)"
                >
                  {{ skillId }}
                </button>
              </fieldset>
              <div class="agent-composer__actions">
                <span>Context 按 Session 历史和选中 Skill 装配，不序列化整个项目。</span>
                <UiButton type="submit" :loading="submitting" :disabled="!messageText.trim()">
                  发送任务
                </UiButton>
              </div>
            </form>
          </UiPanel>

          <div v-if="runApprovals.length" class="agent-approval-stack">
            <UiAlert
              tone="warning"
              title="当前 Run 等待人工审批"
              message="批准只覆盖下列已声明的单次 Tool 调用，不扩大 Tool Scope。"
            />
            <UiPanel
              v-for="approval in runApprovals"
              :key="approval.id"
              :title="approval.tool_id"
              :eyebrow="`Approval · ${approval.risk_level}`"
            >
              <p>{{ approval.impact_summary }}</p>
              <dl class="agent-approval-meta">
                <div>
                  <dt>过期时间</dt>
                  <dd>{{ formatDate(approval.expires_at) }}</dd>
                </div>
                <div>
                  <dt>Tool 版本</dt>
                  <dd>v{{ approval.tool_version }}</dd>
                </div>
              </dl>
              <pre class="agent-json">{{ stringifySummary(approval.parameter_summary, 2400) }}</pre>
              <UiTextarea
                v-model="approvalNotes[approval.id]"
                label="审批理由"
                :rows="2"
                :max-length="500"
                placeholder="可选，会持久化到 Approval"
              />
              <div class="agent-approval-actions">
                <UiButton variant="danger" @click="decide(approval, 'rejected')"> 拒绝 </UiButton>
                <UiButton @click="decide(approval, 'approved')">批准当前调用</UiButton>
              </div>
            </UiPanel>
          </div>
        </template>
      </section>

      <aside class="agent-inspector">
        <UiPanel
          v-if="selectedRun"
          title="Run 检查器"
          :eyebrow="`${selectedRun.profile_slug} · attempt ${selectedRun.attempt_count}`"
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
              <dt>Token</dt>
              <dd>{{ selectedRun.input_tokens }} / {{ selectedRun.output_tokens }}</dd>
            </div>
            <div>
              <dt>Steps</dt>
              <dd>{{ steps.length }}</dd>
            </div>
            <div>
              <dt>Started</dt>
              <dd>{{ selectedRun.started_at ? formatDate(selectedRun.started_at) : "未开始" }}</dd>
            </div>
          </dl>
          <p v-if="selectedRun.result_summary" class="agent-result-summary">
            {{ selectedRun.result_summary }}
          </p>
        </UiPanel>

        <UiPanel v-if="selectedRun" title="计划与步骤" eyebrow="Plan / Steps">
          <UiLoadingState v-if="runLoading" title="刷新 Run" />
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
                <strong>#{{ step.step_no }} {{ step.step_type }}</strong>
              </div>
              <p v-if="step.step_type === 'model_call'">
                {{ String(step.output_summary.plan_summary || "模型调用进行中") }}
              </p>
              <p v-else>
                {{ String(step.input_summary.tool_id || step.step_type) }}
              </p>
              <small v-if="step.error_summary">{{ step.error_summary }}</small>
            </li>
          </ol>
        </UiPanel>

        <UiPanel v-if="toolSteps.length" title="Tool 调用" eyebrow="Trace">
          <article v-for="step in toolSteps" :key="step.id" class="agent-tool-card">
            <header>
              <strong>{{ String(step.input_summary.tool_id) }}</strong>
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
            <pre class="agent-json">{{ stringifySummary(step.input_summary) }}</pre>
            <details v-if="step.output_summary">
              <summary>查看结果摘要</summary>
              <pre class="agent-json">{{ stringifySummary(step.output_summary, 4000) }}</pre>
            </details>
          </article>
        </UiPanel>

        <UiPanel v-if="events.length" title="事件" eyebrow="Append-only">
          <ol class="agent-event-list">
            <li v-for="event in events.slice(-12)" :key="event.id">
              <span>#{{ event.seq }}</span>
              <strong>{{ event.event_type }}</strong>
              <time>{{ formatDate(event.created_at) }}</time>
            </li>
          </ol>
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
