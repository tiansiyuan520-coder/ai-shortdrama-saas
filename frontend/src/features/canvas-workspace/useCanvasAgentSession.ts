import { computed, onBeforeUnmount, ref, type Ref } from "vue";

import { agentApi, openAgentEventStream } from "../agent/api";
import type {
  AgentApproval,
  AgentBusinessLink,
  AgentContextSelection,
  AgentMessage,
  AgentProfile,
  AgentRun,
  AgentRunCanvasContextInput,
  AgentSession,
  AgentSkill,
  AgentStep,
} from "../agent/types";
import { errorMessage } from "../studio/format";

export type ExplicitCanvasMention = {
  key: string;
  target_type: AgentContextSelection["target_type"];
  target_id: string;
  target_version_id?: string | null;
  label: string;
  typeLabel: string;
  sourceLabel: string;
  thumbnailUrl?: string | null;
};

export type FloatingWindowPref = {
  open: boolean;
  minimized: boolean;
  x: number;
  y: number;
  width: number;
  height: number;
};

const DEFAULT_FLOATING_PREF: FloatingWindowPref = {
  open: false,
  minimized: false,
  x: -1,
  y: -1,
  width: 420,
  height: 620,
};

function prefStorageKey(projectId: string): string {
  return `canvas-agent-ui-pref:v1:${projectId}`;
}

function sessionStorageKey(projectId: string): string {
  return `canvas-agent-session:v1:${projectId}`;
}

function loadFloatingPref(projectId: string): FloatingWindowPref {
  try {
    const raw = window.localStorage.getItem(prefStorageKey(projectId));
    if (!raw) return { ...DEFAULT_FLOATING_PREF };
    const parsed = JSON.parse(raw) as Partial<FloatingWindowPref>;
    return {
      open: Boolean(parsed.open),
      minimized: Boolean(parsed.minimized),
      x: typeof parsed.x === "number" ? parsed.x : -1,
      y: typeof parsed.y === "number" ? parsed.y : -1,
      width: typeof parsed.width === "number" ? Math.max(320, Math.min(760, parsed.width)) : 420,
      height: typeof parsed.height === "number" ? Math.max(380, Math.min(860, parsed.height)) : 620,
    };
  } catch {
    return { ...DEFAULT_FLOATING_PREF };
  }
}

function saveFloatingPref(projectId: string, pref: FloatingWindowPref): void {
  try {
    window.localStorage.setItem(prefStorageKey(projectId), JSON.stringify(pref));
  } catch {
    // Ignore storage quota errors in restricted browsers.
  }
}

export function useCanvasAgentSession(options: {
  projectId: Ref<string>;
  workflowId: Ref<string>;
  workflowRevision: Ref<number>;
  currentEpisodeId: Ref<string | null>;
  selectedNodeIds: Ref<string[]>;
  onCanvasNodeCreated?: (nodeId: string, workflowId: string) => Promise<void> | void;
  onCanvasUpdated?: () => Promise<void> | void;
}) {
  const profiles = ref<AgentProfile[]>([]);
  const skills = ref<AgentSkill[]>([]);
  const sessions = ref<AgentSession[]>([]);
  const activeSession = ref<AgentSession | null>(null);
  const messages = ref<AgentMessage[]>([]);
  const runs = ref<AgentRun[]>([]);
  const activeRun = ref<AgentRun | null>(null);
  const steps = ref<AgentStep[]>([]);
  const approvals = ref<AgentApproval[]>([]);
  const businessLinks = ref<AgentBusinessLink[]>([]);

  const selectedProfileSlug = ref("director");
  const selectedSkillIds = ref<string[]>([]);
  const explicitMentions = ref<ExplicitCanvasMention[]>([]);
  const composerDraft = ref("");

  const loading = ref(false);
  const sending = ref(false);
  const approvalBusyId = ref<string | null>(null);
  const error = ref("");
  const refreshError = ref("");
  const floatingPref = ref<FloatingWindowPref>({ ...DEFAULT_FLOATING_PREF });

  let eventSource: EventSource | null = null;
  let pollTimer: number | undefined;
  let refreshTimer: number | undefined;
  let refreshInFlight = false;
  let refreshQueued = false;
  let lastRefreshStartedAt = 0;
  const handledNodeLinkIds = new Set<string>();

  const activeProfile = computed<AgentProfile | null>(() => {
    const slug = activeSession.value?.profile_slug ?? selectedProfileSlug.value;
    return profiles.value.find((item) => item.slug === slug) ?? profiles.value[0] ?? null;
  });

  const allowedSkills = computed<AgentSkill[]>(() => {
    const allowlist = new Set(
      activeSession.value?.skill_allowlist ?? activeProfile.value?.skill_allowlist ?? [],
    );
    return skills.value.filter((skill) => allowlist.has(skill.skill_id));
  });

  const modelPolicyLabel = computed(() => {
    const policy = (activeSession.value?.model_policy ?? activeProfile.value?.model_policy) as
      Record<string, unknown> | undefined;
    if (!policy) return "服务端策略";
    const provider = typeof policy.provider === "string" ? policy.provider : "";
    const model = typeof policy.model === "string" ? policy.model : "";
    if (provider && model) return `${provider} · ${model}`;
    if (model) return model;
    return "自动 / 服务端策略";
  });

  const sessionPendingApprovals = computed(() => {
    const runIds = new Set(runs.value.map((r) => r.id));
    if (activeRun.value) runIds.add(activeRun.value.id);
    return approvals.value.filter(
      (item) => item.status === "pending" && (runIds.size === 0 || runIds.has(item.run_id)),
    );
  });

  function updateFloatingPref(patch: Partial<FloatingWindowPref>) {
    floatingPref.value = { ...floatingPref.value, ...patch };
    if (options.projectId.value) {
      saveFloatingPref(options.projectId.value, floatingPref.value);
    }
  }

  function openFloatingWindow() {
    updateFloatingPref({ open: true, minimized: false });
  }

  function closeFloatingWindow() {
    updateFloatingPref({ open: false, minimized: false });
  }

  function toggleMinimizeFloatingWindow() {
    updateFloatingPref({ minimized: !floatingPref.value.minimized });
  }

  function toggleSkill(skillId: string) {
    const allowed = new Set(allowedSkills.value.map((s) => s.skill_id));
    if (!allowed.has(skillId)) return;
    if (selectedSkillIds.value.includes(skillId)) {
      selectedSkillIds.value = selectedSkillIds.value.filter((id) => id !== skillId);
    } else {
      selectedSkillIds.value = [...selectedSkillIds.value, skillId];
    }
  }

  function addMention(mention: ExplicitCanvasMention) {
    if (explicitMentions.value.some((item) => item.key === mention.key)) return;
    explicitMentions.value = [...explicitMentions.value, mention];
  }

  function removeMention(key: string) {
    explicitMentions.value = explicitMentions.value.filter((item) => item.key !== key);
  }

  function stopStreaming() {
    if (eventSource) {
      eventSource.close();
      eventSource = null;
    }
    if (pollTimer !== undefined) {
      window.clearInterval(pollTimer);
      pollTimer = undefined;
    }
    if (refreshTimer !== undefined) {
      window.clearTimeout(refreshTimer);
      refreshTimer = undefined;
    }
    refreshQueued = false;
  }

  async function fetchRunArtifacts(runId: string) {
    if (!options.projectId.value) return;
    try {
      const [runData, stepList, linkList, pendingApprovals, sessionMessages] = await Promise.all([
        agentApi.getRun(runId),
        agentApi.listSteps(runId),
        agentApi.listBusinessLinks(runId, options.projectId.value),
        agentApi.listApprovals(options.projectId.value, "pending"),
        activeSession.value ? agentApi.listMessages(activeSession.value.id) : Promise.resolve([]),
      ]);
      activeRun.value = runData;
      const runIdx = runs.value.findIndex((item) => item.id === runData.id);
      if (runIdx >= 0) {
        runs.value[runIdx] = runData;
      } else {
        runs.value = [runData, ...runs.value];
      }
      steps.value = stepList;
      businessLinks.value = linkList;
      approvals.value = pendingApprovals;
      if (activeSession.value) {
        messages.value = sessionMessages;
      }
      refreshError.value = "";

      // Check for newly created CANVAS_NODE links to auto-refresh & focus canvas
      for (const link of linkList) {
        if (handledNodeLinkIds.has(link.id)) continue;
        if (link.target_type === "CANVAS_NODE" && link.action === "CREATED") {
          handledNodeLinkIds.add(link.id);
          await options.onCanvasNodeCreated?.(link.target_id, options.workflowId.value);
        } else if (link.target_type === "CANVAS" && link.action === "UPDATED") {
          handledNodeLinkIds.add(link.id);
          await options.onCanvasUpdated?.();
        }
      }

      if (["completed", "failed", "cancelled"].includes(runData.status)) {
        stopStreaming();
      }
    } catch (cause) {
      refreshError.value = `Agent 状态刷新失败：${errorMessage(cause)}。正在保留当前画布并自动重试。`;
    }
  }

  function refreshRunArtifacts(runId: string): void {
    if (!runId) return;
    if (refreshInFlight) {
      refreshQueued = true;
      return;
    }
    const waitMs = 700 - (Date.now() - lastRefreshStartedAt);
    if (waitMs > 0) {
      if (refreshTimer === undefined) {
        refreshTimer = window.setTimeout(() => {
          refreshTimer = undefined;
          refreshRunArtifacts(runId);
        }, waitMs);
      }
      return;
    }
    refreshInFlight = true;
    lastRefreshStartedAt = Date.now();
    void fetchRunArtifacts(runId).finally(() => {
      refreshInFlight = false;
      if (refreshQueued) {
        refreshQueued = false;
        refreshRunArtifacts(runId);
      }
    });
  }

  function watchRun(runId: string) {
    stopStreaming();
    try {
      eventSource = openAgentEventStream(
        runId,
        () => {
          refreshRunArtifacts(runId);
        },
        () => {
          refreshError.value = "Agent 实时更新连接中断，正在通过轮询恢复状态。";
        },
      );
    } catch {
      // EventSource may not exist in jsdom tests.
    }
    pollTimer = window.setInterval(() => {
      refreshRunArtifacts(runId);
    }, 1500);
  }

  async function selectSession(sessionId: string) {
    if (!options.projectId.value) return;
    stopStreaming();
    loading.value = true;
    error.value = "";
    try {
      const [sessionData, msgList, runList, pendingApprovals] = await Promise.all([
        agentApi.getSession(sessionId),
        agentApi.listMessages(sessionId),
        agentApi.listRuns(sessionId),
        agentApi.listApprovals(options.projectId.value, "pending"),
      ]);
      activeSession.value = sessionData;
      selectedProfileSlug.value = sessionData.profile_slug;
      selectedSkillIds.value = selectedSkillIds.value.filter((id) =>
        sessionData.skill_allowlist.includes(id),
      );
      messages.value = msgList;
      runs.value = runList;
      approvals.value = pendingApprovals;
      try {
        window.localStorage.setItem(sessionStorageKey(options.projectId.value), sessionData.id);
      } catch {
        // Ignore storage errors.
      }
      const latestRun = runList[0] ?? null;
      activeRun.value = latestRun;
      if (latestRun) {
        const [stepList, linkList] = await Promise.all([
          agentApi.listSteps(latestRun.id),
          agentApi.listBusinessLinks(latestRun.id, options.projectId.value),
        ]);
        steps.value = stepList;
        businessLinks.value = linkList;
        for (const link of linkList) {
          handledNodeLinkIds.add(link.id);
        }
        if (!["completed", "failed", "cancelled"].includes(latestRun.status)) {
          watchRun(latestRun.id);
        }
      } else {
        steps.value = [];
        businessLinks.value = [];
      }
    } catch (cause) {
      error.value = errorMessage(cause);
    } finally {
      loading.value = false;
    }
  }

  async function initialize() {
    if (!options.projectId.value) return;
    floatingPref.value = loadFloatingPref(options.projectId.value);
    loading.value = true;
    error.value = "";
    try {
      const [profileList, skillList, sessionList, pendingApprovals] = await Promise.all([
        agentApi.listProfiles(),
        agentApi.listSkills(),
        agentApi.listSessions(options.projectId.value),
        agentApi.listApprovals(options.projectId.value, "pending"),
      ]);
      profiles.value = profileList;
      skills.value = skillList;
      sessions.value = sessionList.items;
      approvals.value = pendingApprovals;

      let preferredSessionId: string | null = null;
      try {
        preferredSessionId = window.localStorage.getItem(
          sessionStorageKey(options.projectId.value),
        );
      } catch {
        preferredSessionId = null;
      }
      const matched =
        (preferredSessionId && sessionList.items.find((item) => item.id === preferredSessionId)) ||
        sessionList.items.find((item) =>
          item.context.some(
            (ctx) => ctx.target_type === "CANVAS" && ctx.target_id === options.workflowId.value,
          ),
        ) ||
        sessionList.items[0] ||
        null;

      if (matched) {
        await selectSession(matched.id);
      } else {
        activeSession.value = null;
        messages.value = [];
        runs.value = [];
        activeRun.value = null;
        steps.value = [];
        businessLinks.value = [];
      }
    } catch (cause) {
      error.value = errorMessage(cause);
    } finally {
      loading.value = false;
    }
  }

  async function ensureSession(): Promise<AgentSession> {
    if (activeSession.value) return activeSession.value;
    const context: AgentContextSelection[] = [];
    if (options.workflowId.value) {
      context.push({
        target_type: "CANVAS",
        target_id: options.workflowId.value,
        role: "PRIMARY",
      });
    }
    const created = await agentApi.createSession(
      options.projectId.value,
      selectedProfileSlug.value,
      "画布协作对话",
      context,
    );
    sessions.value = [created, ...sessions.value];
    activeSession.value = created;
    try {
      window.localStorage.setItem(sessionStorageKey(options.projectId.value), created.id);
    } catch {
      // Ignore storage errors.
    }
    return created;
  }

  async function createNewSession(profileSlug?: string) {
    if (!options.projectId.value) return;
    loading.value = true;
    error.value = "";
    try {
      const slug = profileSlug || selectedProfileSlug.value;
      const context: AgentContextSelection[] = options.workflowId.value
        ? [{ target_type: "CANVAS", target_id: options.workflowId.value, role: "PRIMARY" }]
        : [];
      const created = await agentApi.createSession(
        options.projectId.value,
        slug,
        "画布协作对话",
        context,
      );
      sessions.value = [created, ...sessions.value];
      await selectSession(created.id);
    } catch (cause) {
      error.value = errorMessage(cause);
    } finally {
      loading.value = false;
    }
  }

  async function sendMessage(rawText?: string) {
    const content = (rawText ?? composerDraft.value).trim();
    if (!content || sending.value || !options.projectId.value) return;
    sending.value = true;
    error.value = "";
    // Always open/activate the shared floating Agent window when sending from either surface
    openFloatingWindow();
    try {
      const session = await ensureSession();
      const canvasContext: AgentRunCanvasContextInput = {
        workspace_type: "CANVAS",
        episode_id: options.currentEpisodeId.value || null,
        workflow_id: options.workflowId.value || null,
        canvas_revision: options.workflowRevision.value || 1,
        selected_node_ids: [...options.selectedNodeIds.value],
        explicit_contexts: explicitMentions.value.map((item) => ({
          target_type: item.target_type,
          target_id: item.target_id,
          ...(item.target_version_id ? { target_version_id: item.target_version_id } : {}),
          role: "REFERENCE",
        })),
      };
      const posted = await agentApi.postMessage(
        session.id,
        content,
        [...selectedSkillIds.value],
        canvasContext,
      );
      composerDraft.value = "";
      messages.value = [...messages.value, posted.message];
      activeRun.value = posted.run;
      runs.value = [posted.run, ...runs.value.filter((item) => item.id !== posted.run.id)];
      steps.value = [];
      businessLinks.value = [];
      watchRun(posted.run.id);
      void refreshRunArtifacts(posted.run.id);
    } catch (cause) {
      error.value = errorMessage(cause);
    } finally {
      sending.value = false;
    }
  }

  async function decideApproval(approvalId: string, decision: "approved" | "rejected", note = "") {
    if (!options.projectId.value || approvalBusyId.value) return;
    approvalBusyId.value = approvalId;
    error.value = "";
    try {
      await agentApi.decideApproval(options.projectId.value, approvalId, decision, note);
      approvals.value = approvals.value.filter((item) => item.id !== approvalId);
      if (activeRun.value) {
        watchRun(activeRun.value.id);
        refreshRunArtifacts(activeRun.value.id);
      }
    } catch (cause) {
      error.value = errorMessage(cause);
    } finally {
      approvalBusyId.value = null;
    }
  }

  onBeforeUnmount(() => {
    stopStreaming();
  });

  return {
    profiles,
    skills,
    sessions,
    activeSession,
    messages,
    runs,
    activeRun,
    steps,
    approvals,
    sessionPendingApprovals,
    businessLinks,
    selectedProfileSlug,
    selectedSkillIds,
    allowedSkills,
    activeProfile,
    modelPolicyLabel,
    explicitMentions,
    composerDraft,
    floatingPref,
    loading,
    sending,
    approvalBusyId,
    error,
    refreshError,
    initialize,
    selectSession,
    createNewSession,
    sendMessage,
    decideApproval,
    toggleSkill,
    addMention,
    removeMention,
    openFloatingWindow,
    closeFloatingWindow,
    toggleMinimizeFloatingWindow,
    updateFloatingPref,
    refreshRunArtifacts,
  };
}
