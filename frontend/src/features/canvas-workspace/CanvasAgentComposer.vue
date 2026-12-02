<script setup lang="ts">
import { ref } from "vue";

import type { AgentSkill } from "../agent/types";
import CanvasContextChips from "./CanvasContextChips.vue";
import CanvasMentionPicker from "./CanvasMentionPicker.vue";
import type { ExplicitCanvasMention } from "./useCanvasAgentSession";

const props = defineProps<{
  draft: string;
  sending: boolean;
  episodeLabel?: string | null;
  canvasName: string;
  selectedNodeLabel?: string | null;
  selectedNodeVersion?: string | null;
  profileName: string;
  modelPolicyLabel: string;
  allowedSkills: AgentSkill[];
  selectedSkillIds: string[];
  mentions: ExplicitCanvasMention[];
  mentionCandidates: ExplicitCanvasMention[];
  pendingApprovalCount: number;
  sessionId?: string | null;
  runId?: string | null;
}>();

const emit = defineEmits<{
  "update:draft": [value: string];
  send: [];
  toggleSkill: [skillId: string];
  addMention: [mention: ExplicitCanvasMention];
  removeMention: [key: string];
  openFloating: [];
}>();

const mentionOpen = ref(false);
const skillMenuOpen = ref(false);

function handleSubmit() {
  if (!props.draft.trim() || props.sending) return;
  mentionOpen.value = false;
  skillMenuOpen.value = false;
  emit("send");
}

function handleKeydown(event: KeyboardEvent) {
  if (event.key === "Enter" && !event.shiftKey) {
    event.preventDefault();
    handleSubmit();
  }
}

function onSelectMention(item: ExplicitCanvasMention) {
  emit("addMention", item);
  mentionOpen.value = false;
}
</script>

<template>
  <div
    class="canvas-composer-wrap"
    data-testid="canvas-agent-composer"
    :data-session-id="sessionId || ''"
    :data-run-id="runId || ''"
  >
    <div class="canvas-composer">
      <CanvasMentionPicker
        :open="mentionOpen"
        :candidates="mentionCandidates"
        :selected-keys="mentions.map((item) => item.key)"
        @select="onSelectMention"
        @close="mentionOpen = false"
      />

      <div class="canvas-composer__top">
        <CanvasContextChips
          :episode-label="episodeLabel"
          :canvas-name="canvasName"
          :selected-node-label="selectedNodeLabel"
          :selected-node-version="selectedNodeVersion"
          :mentions="mentions"
          @remove-mention="emit('removeMention', $event)"
        />
        <div class="canvas-composer__policy" data-testid="canvas-agent-policy">
          <span>{{ profileName }}</span>
          <span class="dot">·</span>
          <span>{{ modelPolicyLabel }}</span>
        </div>
      </div>

      <div class="canvas-composer__input-row">
        <button
          type="button"
          class="composer-icon-btn"
          title="引用当前/其他画布节点、节点输出或项目媒体"
          data-testid="canvas-composer-mention-btn"
          @click="mentionOpen = !mentionOpen"
        >
          @
        </button>

        <div class="composer-skill-wrap">
          <button
            type="button"
            class="composer-icon-btn"
            :class="{ 'is-active': selectedSkillIds.length > 0 }"
            title="选择已允许的 Skill"
            data-testid="canvas-composer-skill-btn"
            @click="skillMenuOpen = !skillMenuOpen"
          >
            Skill{{ selectedSkillIds.length ? ` (${selectedSkillIds.length})` : "" }}
          </button>
          <div v-if="skillMenuOpen" class="composer-skill-popover">
            <p class="composer-skill-popover__title">当前模式允许的 Skill</p>
            <p v-if="!allowedSkills.length" class="composer-skill-popover__empty">暂无可用 Skill</p>
            <label
              v-for="skill in allowedSkills"
              :key="skill.skill_id"
              class="composer-skill-option"
            >
              <input
                type="checkbox"
                :checked="selectedSkillIds.includes(skill.skill_id)"
                @change="emit('toggleSkill', skill.skill_id)"
              />
              <span>
                <strong>{{ skill.name }}</strong>
                <small>{{ skill.summary }}</small>
              </span>
            </label>
          </div>
        </div>

        <input
          :value="draft"
          type="text"
          class="canvas-composer__input"
          data-testid="canvas-composer-input"
          placeholder="描述你想让 Agent 在画布上做什么（如：把当前角色添加为引用节点）…"
          :disabled="sending"
          @input="emit('update:draft', ($event.target as HTMLInputElement).value)"
          @keydown="handleKeydown"
        />

        <button
          type="button"
          class="composer-send-btn"
          data-testid="canvas-composer-send-btn"
          :disabled="sending || !draft.trim()"
          @click="handleSubmit"
        >
          {{ sending ? "发送中…" : "发送" }}
        </button>

        <button
          type="button"
          class="composer-open-btn"
          data-testid="canvas-composer-open-floating-btn"
          title="打开悬浮 Agent 窗口"
          @click="emit('openFloating')"
        >
          悬浮窗
          <span v-if="pendingApprovalCount > 0" class="composer-badge">
            {{ pendingApprovalCount }}
          </span>
        </button>
      </div>
    </div>
  </div>
</template>

<style scoped>
.canvas-composer-wrap {
  position: absolute;
  left: 50%;
  bottom: 44px;
  transform: translateX(-50%);
  width: min(640px, calc(100% - 32px));
  z-index: 15;
  pointer-events: none;
}

.canvas-composer {
  pointer-events: auto;
  position: relative;
  background: var(--color-surface-glass);
  backdrop-filter: blur(10px);
  border: 1px solid var(--color-border-strong);
  border-radius: 14px;
  padding: 8px 10px;
  box-shadow: var(--shadow-canvas-toolbar);
  display: flex;
  flex-direction: column;
  gap: 8px;
}

.canvas-composer__top {
  display: flex;
  align-items: center;
  justify-content: space-between;
  gap: 8px;
  flex-wrap: wrap;
}

.canvas-composer__policy {
  display: inline-flex;
  align-items: center;
  gap: 4px;
  font-size: 11px;
  color: var(--color-text-secondary);
  white-space: nowrap;
}

.canvas-composer__input-row {
  display: flex;
  align-items: center;
  gap: 6px;
}

.composer-icon-btn {
  border: 1px solid var(--color-border-strong);
  background: var(--color-surface-panel);
  color: var(--color-text-primary);
  border-radius: 8px;
  padding: 6px 9px;
  font-size: 12px;
  font-weight: 600;
  cursor: pointer;
  white-space: nowrap;
}

.composer-icon-btn:hover {
  background: var(--color-action-soft);
}

.composer-icon-btn.is-active {
  background: var(--color-selection-soft);
  border-color: var(--color-selection-border);
  color: var(--color-text-primary);
}

.composer-skill-wrap {
  position: relative;
}

.composer-skill-popover {
  position: absolute;
  bottom: calc(100% + 8px);
  left: 0;
  width: 260px;
  background: var(--color-surface-raised);
  border: 1px solid var(--color-border-strong);
  border-radius: 10px;
  padding: 8px;
  box-shadow: var(--shadow-dropdown);
  z-index: 30;
  display: flex;
  flex-direction: column;
  gap: 6px;
}

.composer-skill-popover__title {
  margin: 0;
  font-size: 11px;
  font-weight: 600;
  color: var(--color-text-secondary);
}

.composer-skill-popover__empty {
  margin: 4px 0;
  font-size: 12px;
  color: var(--color-text-tertiary);
}

.composer-skill-option {
  display: flex;
  align-items: flex-start;
  gap: 6px;
  font-size: 12px;
  cursor: pointer;
}

.composer-skill-option span {
  display: flex;
  flex-direction: column;
}

.composer-skill-option small {
  font-size: 11px;
  color: var(--color-text-secondary);
}

.canvas-composer__input {
  flex: 1;
  min-width: 0;
  border: 1px solid var(--color-border-strong);
  border-radius: 8px;
  padding: 7px 10px;
  font-size: 13px;
  color: var(--color-text-primary);
  background: var(--color-surface-editor);
}

.canvas-composer__input:focus {
  outline: none;
  border-color: var(--color-focus-ring);
}

.composer-send-btn {
  border: none;
  background: var(--color-action-primary);
  color: var(--color-text-on-accent);
  border-radius: 8px;
  padding: 7px 14px;
  font-size: 12px;
  font-weight: 600;
  cursor: pointer;
  white-space: nowrap;
}

.composer-send-btn:disabled {
  opacity: 0.5;
  cursor: not-allowed;
}

.composer-open-btn {
  border: 1px solid var(--color-border-strong);
  background: var(--color-surface-panel);
  color: var(--color-text-primary);
  border-radius: 8px;
  padding: 6px 10px;
  font-size: 12px;
  cursor: pointer;
  display: inline-flex;
  align-items: center;
  gap: 4px;
  white-space: nowrap;
}

.composer-badge {
  background: var(--color-danger-background);
  color: var(--color-danger-text);
  border: 1px solid var(--color-danger-border);
  font-size: 10px;
  font-weight: 700;
  border-radius: 999px;
  padding: 1px 5px;
}

@media (max-width: 640px) {
  .canvas-composer-wrap {
    bottom: 40px;
    width: calc(100% - 16px);
  }
  .canvas-composer__policy {
    display: none;
  }
  .composer-open-btn {
    display: none;
  }
}
</style>
