<script setup lang="ts">
import { computed, onBeforeUnmount, ref } from "vue";

import type {
  AgentApproval,
  AgentBusinessLink,
  AgentMessage,
  AgentRun,
  AgentSession,
  AgentSkill,
  AgentStep,
} from "../agent/types";
import CanvasContextChips from "./CanvasContextChips.vue";
import type { ExplicitCanvasMention, FloatingWindowPref } from "./useCanvasAgentSession";

const props = defineProps<{
  pref: FloatingWindowPref;
  sessions: AgentSession[];
  activeSession: AgentSession | null;
  messages: AgentMessage[];
  activeRun: AgentRun | null;
  steps: AgentStep[];
  pendingApprovals: AgentApproval[];
  businessLinks: AgentBusinessLink[];
  draft: string;
  sending: boolean;
  approvalBusyId: string | null;
  error: string;
  refreshError: string;
  episodeLabel?: string | null;
  canvasName: string;
  selectedNodeLabel?: string | null;
  selectedNodeVersion?: string | null;
  profileName: string;
  modelPolicyLabel: string;
  allowedSkills: AgentSkill[];
  selectedSkillIds: string[];
  mentions: ExplicitCanvasMention[];
  launcherHidden?: boolean;
}>();

const emit = defineEmits<{
  open: [];
  close: [];
  toggleMinimize: [];
  updateRect: [patch: Partial<FloatingWindowPref>];
  selectSession: [sessionId: string];
  createSession: [];
  "update:draft": [value: string];
  send: [];
  decideApproval: [approvalId: string, decision: "approved" | "rejected"];
  locateNode: [nodeId: string];
  openRoute: [route: string];
  removeMention: [key: string];
}>();

const dragState = ref<{ startX: number; startY: number; origX: number; origY: number } | null>(
  null,
);
const resizeState = ref<{
  startX: number;
  startY: number;
  origW: number;
  origH: number;
} | null>(null);

const windowStyle = computed(() => {
  if (typeof window !== "undefined" && window.innerWidth <= 640) {
    return {};
  }
  const style: Record<string, string> = {
    width: `${props.pref.width}px`,
    height: props.pref.minimized ? "auto" : `${props.pref.height}px`,
  };
  if (props.pref.x >= 0 && props.pref.y >= 0) {
    style.left = `${props.pref.x}px`;
    style.top = `${props.pref.y}px`;
    style.right = "auto";
    style.bottom = "auto";
  }
  return style;
});

const runStatusLabel = computed(() => {
  const status = props.activeRun?.status;
  if (!status) return "就绪";
  const map: Record<string, string> = {
    queued: "排队中",
    planning: "规划中",
    running: "执行中",
    waiting_approval: "待人工确认",
    waiting_user: "等待回复",
    completed: "已完成",
    failed: "失败",
    cancelled: "已取消",
  };
  return map[status] ?? status;
});

function startDrag(event: PointerEvent) {
  if (typeof window !== "undefined" && window.innerWidth <= 640) return;
  const target = event.currentTarget as HTMLElement | null;
  const host = target?.closest(".agent-float") as HTMLElement | null;
  if (!host) return;
  const rect = host.getBoundingClientRect();
  dragState.value = {
    startX: event.clientX,
    startY: event.clientY,
    origX: rect.left,
    origY: rect.top,
  };
  window.addEventListener("pointermove", onPointerMove);
  window.addEventListener("pointerup", onPointerUp);
}

function startResize(event: PointerEvent) {
  if (typeof window !== "undefined" && window.innerWidth <= 640) return;
  event.stopPropagation();
  resizeState.value = {
    startX: event.clientX,
    startY: event.clientY,
    origW: props.pref.width,
    origH: props.pref.height,
  };
  window.addEventListener("pointermove", onPointerMove);
  window.addEventListener("pointerup", onPointerUp);
}

function onPointerMove(event: PointerEvent) {
  if (dragState.value) {
    const nextX = Math.max(
      12,
      Math.min(
        window.innerWidth - props.pref.width - 12,
        dragState.value.origX + (event.clientX - dragState.value.startX),
      ),
    );
    const nextY = Math.max(
      12,
      Math.min(
        window.innerHeight - 80,
        dragState.value.origY + (event.clientY - dragState.value.startY),
      ),
    );
    emit("updateRect", { x: Math.round(nextX), y: Math.round(nextY) });
  } else if (resizeState.value) {
    const nextW = Math.max(
      320,
      Math.min(720, resizeState.value.origW + (event.clientX - resizeState.value.startX)),
    );
    const nextH = Math.max(
      360,
      Math.min(
        window.innerHeight - 60,
        resizeState.value.origH + (event.clientY - resizeState.value.startY),
      ),
    );
    emit("updateRect", { width: Math.round(nextW), height: Math.round(nextH) });
  }
}

function onPointerUp() {
  dragState.value = null;
  resizeState.value = null;
  window.removeEventListener("pointermove", onPointerMove);
  window.removeEventListener("pointerup", onPointerUp);
}

function handleSend() {
  if (!props.draft.trim() || props.sending) return;
  emit("send");
}

function handleKeydown(event: KeyboardEvent) {
  if (event.key === "Enter" && !event.shiftKey) {
    event.preventDefault();
    handleSend();
  }
}

onBeforeUnmount(() => {
  onPointerUp();
});
</script>

<template>
  <!-- Collapsed launcher button -->
  <button
    v-if="!pref.open"
    type="button"
    class="agent-launcher"
    :class="{ 'agent-launcher--inspector-hidden': launcherHidden }"
    data-testid="canvas-agent-launcher"
    @click="emit('open')"
  >
    <span>AI 助手</span>
    <span v-if="pendingApprovals.length > 0" class="agent-launcher__badge">
      {{ pendingApprovals.length }}
    </span>
  </button>

  <!-- Floating window -->
  <section
    v-else
    class="agent-float"
    :class="{ 'agent-float--minimized': pref.minimized }"
    :style="windowStyle"
    data-testid="canvas-agent-floating-window"
    :data-session-id="activeSession?.id || ''"
    :data-run-id="activeRun?.id || ''"
  >
    <header class="agent-float__header" @pointerdown="startDrag">
      <div class="agent-float__title-group">
        <strong>画布 Agent</strong>
        <span class="agent-float__status" data-testid="canvas-agent-run-status">
          {{ runStatusLabel }}
        </span>
      </div>
      <div class="agent-float__controls" @pointerdown.stop>
        <button
          type="button"
          class="agent-float__ctrl"
          title="新建对话"
          @click="emit('createSession')"
        >
          ＋
        </button>
        <button
          type="button"
          class="agent-float__ctrl"
          :title="pref.minimized ? '展开' : '最小化'"
          @click="emit('toggleMinimize')"
        >
          {{ pref.minimized ? "□" : "—" }}
        </button>
        <button
          type="button"
          class="agent-float__ctrl"
          title="关闭窗口"
          data-testid="canvas-agent-close-btn"
          @click="emit('close')"
        >
          ×
        </button>
      </div>
    </header>

    <template v-if="!pref.minimized">
      <div class="agent-float__subbar">
        <select
          class="agent-float__session-select"
          :value="activeSession?.id || ''"
          @change="emit('selectSession', ($event.target as HTMLSelectElement).value)"
        >
          <option v-if="!sessions.length" value="">首次发送将自动创建会话</option>
          <option v-for="s in sessions" :key="s.id" :value="s.id">
            {{ s.title }}
          </option>
        </select>
        <span class="agent-float__policy">{{ profileName }} · {{ modelPolicyLabel }}</span>
      </div>

      <div class="agent-float__context">
        <CanvasContextChips
          :episode-label="episodeLabel"
          :canvas-name="canvasName"
          :selected-node-label="selectedNodeLabel"
          :selected-node-version="selectedNodeVersion"
          :mentions="mentions"
          @remove-mention="emit('removeMention', $event)"
        />
      </div>

      <div v-if="error" class="agent-float__error" data-testid="canvas-agent-error">
        {{ error }}
      </div>
      <div
        v-if="refreshError"
        class="agent-float__error agent-float__error--refresh"
        data-testid="canvas-agent-refresh-error"
      >
        {{ refreshError }}
      </div>

      <div class="agent-float__body">
        <!-- Pending Approvals -->
        <div
          v-for="approval in pendingApprovals"
          :key="approval.id"
          class="agent-approval-card"
          data-testid="canvas-agent-approval-card"
        >
          <div class="agent-approval-card__head">
            <strong>需要人工确认</strong>
            <span>{{ approval.tool_id }}</span>
          </div>
          <p class="agent-approval-card__impact">{{ approval.impact_summary }}</p>
          <div class="agent-approval-card__actions">
            <button
              type="button"
              class="btn-approve"
              data-testid="canvas-agent-approve-btn"
              :disabled="approvalBusyId === approval.id"
              @click="emit('decideApproval', approval.id, 'approved')"
            >
              {{ approvalBusyId === approval.id ? "处理中…" : "批准执行" }}
            </button>
            <button
              type="button"
              class="btn-reject"
              data-testid="canvas-agent-reject-btn"
              :disabled="approvalBusyId === approval.id"
              @click="emit('decideApproval', approval.id, 'rejected')"
            >
              拒绝
            </button>
          </div>
        </div>

        <!-- Messages -->
        <div v-if="!messages.length" class="agent-float__empty">
          选中画布节点后，直接在此或画布底部输入框告诉 Agent 你想做的事。
        </div>

        <div
          v-for="msg in messages"
          :key="msg.id"
          class="agent-msg"
          :class="`agent-msg--${msg.role}`"
          data-testid="canvas-agent-message"
        >
          <span class="agent-msg__role">{{ msg.role === "user" ? "你" : "Agent" }}</span>
          <p class="agent-msg__content">{{ msg.content }}</p>
        </div>

        <!-- Business Links / Locate to node -->
        <div v-if="businessLinks.length" class="agent-links" data-testid="canvas-agent-links">
          <p class="agent-links__title">执行结果</p>
          <div v-for="link in businessLinks" :key="link.id" class="agent-link-row">
            <span class="agent-link-row__label">{{ link.label }}</span>
            <button
              v-if="link.target_type === 'CANVAS_NODE'"
              type="button"
              class="agent-link-row__btn"
              data-testid="canvas-agent-locate-node-btn"
              @click="emit('locateNode', link.target_id)"
            >
              定位到节点
            </button>
            <button
              v-else
              type="button"
              class="agent-link-row__btn"
              @click="emit('openRoute', link.route)"
            >
              查看对象
            </button>
          </div>
        </div>

        <!-- Execution steps summary -->
        <details v-if="steps.length" class="agent-steps">
          <summary>执行步骤（{{ steps.length }}）</summary>
          <ul>
            <li v-for="step in steps" :key="step.id">
              #{{ step.step_no }} {{ step.step_type }} · {{ step.status }}
              <template v-if="step.input_summary?.tool_id">
                ({{ step.input_summary.tool_id }})
              </template>
            </li>
          </ul>
        </details>
      </div>

      <footer class="agent-float__footer">
        <textarea
          :value="draft"
          rows="2"
          class="agent-float__textarea"
          data-testid="canvas-agent-floating-input"
          placeholder="继续对话，与画布底部输入共享同一会话…"
          :disabled="sending"
          @input="emit('update:draft', ($event.target as HTMLTextAreaElement).value)"
          @keydown="handleKeydown"
        />
        <button
          type="button"
          class="agent-float__send"
          data-testid="canvas-agent-floating-send-btn"
          :disabled="sending || !draft.trim()"
          @click="handleSend"
        >
          {{ sending ? "发送中…" : "发送" }}
        </button>
      </footer>

      <div class="agent-float__resize-handle" title="拖动调整窗口大小" @pointerdown="startResize" />
    </template>
  </section>
</template>

<style scoped>
.agent-launcher {
  position: fixed;
  right: 20px;
  bottom: 48px;
  z-index: 25;
  border: none;
  background: var(--color-action-primary);
  color: var(--color-text-on-accent);
  border-radius: 999px;
  padding: 10px 16px;
  font-size: 13px;
  font-weight: 600;
  box-shadow: var(--shadow-float);
  cursor: pointer;
  display: inline-flex;
  align-items: center;
  gap: 6px;
}

.agent-launcher__badge {
  background: var(--color-danger-background);
  color: var(--color-danger-text);
  border: 1px solid var(--color-danger-border);
  border-radius: 999px;
  font-size: 11px;
  padding: 1px 6px;
}

.agent-float {
  position: fixed;
  right: 20px;
  bottom: 48px;
  width: 420px;
  height: 620px;
  max-width: calc(100vw - 24px);
  max-height: calc(100vh - 80px);
  background: var(--color-surface-raised);
  border: 1px solid var(--color-border-strong);
  border-radius: 16px;
  box-shadow: var(--shadow-dialog);
  display: flex;
  flex-direction: column;
  overflow: hidden;
  z-index: 40;
}

.agent-float--minimized {
  height: auto !important;
}

.agent-float__header {
  padding: 10px 12px;
  background: var(--color-surface-panel);
  color: var(--color-text-primary);
  border-bottom: 1px solid var(--color-border-strong);
  display: flex;
  align-items: center;
  justify-content: space-between;
  gap: 8px;
  cursor: move;
  user-select: none;
}

.agent-float__title-group {
  display: flex;
  align-items: center;
  gap: 8px;
  font-size: 13px;
}

.agent-float__status {
  font-size: 11px;
  padding: 2px 8px;
  border-radius: 999px;
  background: var(--color-neutral-background);
  border: 1px solid var(--color-neutral-border);
}

.agent-float__controls {
  display: flex;
  align-items: center;
  gap: 4px;
}

.agent-float__ctrl {
  width: 26px;
  height: 26px;
  border-radius: 6px;
  border: none;
  background: var(--color-action-soft);
  color: var(--color-text-primary);
  border: 1px solid var(--color-border-strong);
  cursor: pointer;
  font-size: 13px;
}

.agent-float__ctrl:hover {
  background: var(--color-action-soft-strong);
}

.agent-float__subbar {
  padding: 8px 12px;
  border-bottom: 1px solid var(--color-border-strong);
  display: flex;
  align-items: center;
  justify-content: space-between;
  gap: 8px;
  background: var(--color-surface-panel);
}

.agent-float__session-select {
  flex: 1;
  min-width: 0;
  font-size: 12px;
  border: 1px solid var(--color-border-strong);
  border-radius: 6px;
  padding: 4px 6px;
  background: var(--color-surface-editor);
  color: var(--color-text-primary);
}

.agent-float__policy {
  font-size: 11px;
  color: var(--color-text-secondary);
  white-space: nowrap;
}

.agent-float__context {
  padding: 8px 12px;
  border-bottom: 1px solid var(--color-border-subtle);
}

.agent-float__error {
  margin: 8px 12px 0;
  padding: 8px 10px;
  border-radius: 8px;
  background: var(--color-danger-background);
  color: var(--color-danger-text);
  border: 1px solid var(--color-danger-border);
  font-size: 12px;
}

.agent-float__error--refresh {
  background: var(--color-warning-background);
  color: var(--color-warning-text);
  border-color: var(--color-warning-border);
}

.agent-float__body {
  flex: 1;
  min-height: 0;
  overflow-y: auto;
  padding: 12px;
  display: flex;
  flex-direction: column;
  gap: 10px;
}

.agent-float__empty {
  color: var(--color-text-secondary);
  font-size: 12px;
  text-align: center;
  padding: 20px 8px;
}

.agent-approval-card {
  border: 1px solid var(--color-warning-border);
  background: var(--color-warning-background);
  border-radius: 10px;
  padding: 10px;
  display: flex;
  flex-direction: column;
  gap: 6px;
}

.agent-approval-card__head {
  display: flex;
  justify-content: space-between;
  align-items: center;
  font-size: 12px;
  color: var(--color-warning-text);
}

.agent-approval-card__impact {
  margin: 0;
  font-size: 12px;
  color: var(--color-text-primary);
}

.agent-approval-card__actions {
  display: flex;
  gap: 8px;
}

.btn-approve {
  border: none;
  background: var(--color-action-primary);
  color: var(--color-text-on-accent);
  border-radius: 6px;
  padding: 5px 12px;
  font-size: 12px;
  font-weight: 600;
  cursor: pointer;
}

.btn-reject {
  border: 1px solid var(--color-border-strong);
  background: var(--color-surface-raised);
  color: var(--color-text-primary);
  border-radius: 6px;
  padding: 5px 12px;
  font-size: 12px;
  cursor: pointer;
}

.agent-msg {
  padding: 8px 10px;
  border-radius: 10px;
  font-size: 13px;
  line-height: 1.5;
  display: flex;
  flex-direction: column;
  gap: 2px;
}

.agent-msg--user {
  background: var(--color-selection-soft);
  border: 1px solid var(--color-selection-border);
  align-self: flex-end;
  max-width: 90%;
}

.agent-msg--assistant {
  background: var(--color-surface-panel);
  border: 1px solid var(--color-border-strong);
  align-self: flex-start;
  max-width: 94%;
}

.agent-msg__role {
  font-size: 10px;
  font-weight: 600;
  color: var(--color-text-secondary);
}

.agent-msg__content {
  margin: 0;
  color: var(--color-text-primary);
  white-space: pre-wrap;
  word-break: break-word;
}

.agent-links {
  border: 1px solid var(--color-success-border);
  background: var(--color-success-background);
  border-radius: 10px;
  padding: 8px 10px;
  display: flex;
  flex-direction: column;
  gap: 6px;
}

.agent-links__title {
  margin: 0;
  font-size: 11px;
  font-weight: 600;
  color: var(--color-success-text);
}

.agent-link-row {
  display: flex;
  align-items: center;
  justify-content: space-between;
  gap: 8px;
  font-size: 12px;
}

.agent-link-row__label {
  overflow: hidden;
  text-overflow: ellipsis;
  white-space: nowrap;
}

.agent-link-row__btn {
  border: 1px solid var(--color-success-border);
  background: var(--color-surface-panel);
  color: var(--color-success-text);
  border-radius: 6px;
  padding: 3px 8px;
  font-size: 11px;
  font-weight: 600;
  cursor: pointer;
  white-space: nowrap;
}

.agent-steps {
  font-size: 11px;
  color: var(--color-text-secondary);
  border-top: 1px dashed var(--color-border-strong);
  padding-top: 6px;
}

.agent-steps ul {
  margin: 6px 0 0;
  padding-left: 16px;
}

.agent-float__footer {
  padding: 8px 10px;
  border-top: 1px solid var(--color-border-strong);
  display: flex;
  gap: 8px;
  align-items: flex-end;
  background: var(--color-surface-panel);
}

.agent-float__textarea {
  flex: 1;
  min-width: 0;
  resize: none;
  border: 1px solid var(--color-border-strong);
  border-radius: 8px;
  padding: 6px 8px;
  font-size: 13px;
  color: var(--color-text-primary);
  background: var(--color-surface-editor);
}

.agent-float__send {
  border: none;
  background: var(--color-action-primary);
  color: var(--color-text-on-accent);
  border-radius: 8px;
  padding: 8px 14px;
  font-size: 12px;
  font-weight: 600;
  cursor: pointer;
}

.agent-float__send:disabled {
  opacity: 0.5;
  cursor: not-allowed;
}

.agent-float__resize-handle {
  position: absolute;
  right: 0;
  bottom: 0;
  width: 14px;
  height: 14px;
  cursor: nwse-resize;
}

@media (max-width: 640px) {
  .agent-float {
    left: 0 !important;
    right: 0 !important;
    bottom: 0 !important;
    top: auto !important;
    width: 100vw !important;
    max-width: 100vw;
    height: 70vh !important;
    border-radius: 16px 16px 0 0;
  }
  .agent-float__resize-handle {
    display: none;
  }
}

@media (max-width: 980px) {
  .agent-launcher--inspector-hidden {
    display: none;
  }

  .agent-launcher {
    bottom: 260px;
  }
}
</style>
