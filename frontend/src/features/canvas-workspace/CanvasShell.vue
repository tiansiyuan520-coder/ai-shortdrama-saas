<script setup lang="ts">
import { ref } from "vue";

import type { Workflow } from "../workflows/types";

defineProps<{
  projectName: string;
  episodeLabel?: string | null;
  workflows: Workflow[];
  currentWorkflow: Workflow | null;
  saveStatus: string;
  saveConflict: boolean;
  canUndo: boolean;
  canRedo: boolean;
  hasSelection: boolean;
  zoomPercent: number;
  showMiniMap: boolean;
}>();

const emit = defineEmits<{
  switchWorkflow: [workflowId: string];
  createWorkflow: [];
  editWorkflow: [];
  copyWorkflow: [];
  deleteWorkflow: [];
  openAdd: [];
  autoArrange: [];
  undo: [];
  redo: [];
  saveNow: [];
  openInspector: [];
  openHistory: [];
  zoomIn: [];
  zoomOut: [];
  fitView: [];
  toggleMiniMap: [];
  reloadLatest: [];
}>();

const switcherMenuOpen = ref(false);
</script>

<template>
  <div class="canvas-shell" data-testid="canvas-shell">
    <header class="canvas-topbar">
      <div class="canvas-topbar__left">
        <span class="canvas-topbar__project">{{ projectName || "项目" }}</span>
        <span v-if="episodeLabel" class="canvas-topbar__episode">{{ episodeLabel }}</span>

        <div class="canvas-switcher">
          <select
            class="canvas-switcher__select"
            data-testid="canvas-switcher-select"
            :value="currentWorkflow?.id || ''"
            @change="emit('switchWorkflow', ($event.target as HTMLSelectElement).value)"
          >
            <option v-for="wf in workflows" :key="wf.id" :value="wf.id">
              {{ wf.name }}
            </option>
          </select>
          <button
            type="button"
            class="topbar-btn topbar-btn--ghost"
            title="画布管理（新建/编辑/复制/删除）"
            data-testid="canvas-switcher-manage-btn"
            @click="switcherMenuOpen = !switcherMenuOpen"
          >
            管理 ▾
          </button>
          <div v-if="switcherMenuOpen" class="canvas-switcher__menu">
            <button
              type="button"
              @click="
                switcherMenuOpen = false;
                emit('createWorkflow');
              "
            >
              新建画布
            </button>
            <button
              type="button"
              :disabled="!currentWorkflow"
              @click="
                switcherMenuOpen = false;
                emit('editWorkflow');
              "
            >
              编辑画布信息
            </button>
            <button
              type="button"
              :disabled="!currentWorkflow"
              @click="
                switcherMenuOpen = false;
                emit('copyWorkflow');
              "
            >
              复制当前画布
            </button>
            <button
              type="button"
              class="is-danger"
              :disabled="!currentWorkflow"
              @click="
                switcherMenuOpen = false;
                emit('deleteWorkflow');
              "
            >
              删除当前画布
            </button>
          </div>
        </div>
      </div>

      <div class="canvas-topbar__actions">
        <button type="button" class="topbar-btn topbar-btn--primary" @click="emit('openAdd')">
          ＋ 添加内容
        </button>
        <button type="button" class="topbar-btn" @click="emit('autoArrange')">自动整理</button>
        <button type="button" class="topbar-btn" :disabled="!canUndo" @click="emit('undo')">
          撤销
        </button>
        <button type="button" class="topbar-btn" :disabled="!canRedo" @click="emit('redo')">
          重做
        </button>
        <button
          type="button"
          class="topbar-btn"
          :class="{ 'is-conflict': saveConflict }"
          data-testid="canvas-save-status"
          @click="saveConflict ? emit('reloadLatest') : emit('saveNow')"
        >
          {{ saveStatus }}
        </button>
        <button type="button" class="topbar-btn" @click="emit('openHistory')">历史</button>
        <button v-if="hasSelection" type="button" class="topbar-btn" @click="emit('openInspector')">
          检查器
        </button>
      </div>
    </header>

    <div class="canvas-shell__workspace">
      <slot />
    </div>

    <footer class="canvas-bottombar">
      <div class="canvas-bottombar__group">
        <button type="button" class="bottom-btn" @click="emit('zoomOut')">−</button>
        <span class="bottom-zoom">{{ zoomPercent }}%</span>
        <button type="button" class="bottom-btn" @click="emit('zoomIn')">＋</button>
        <button type="button" class="bottom-btn" @click="emit('fitView')">适应视口</button>
        <button
          type="button"
          class="bottom-btn"
          :class="{ 'is-active': showMiniMap }"
          @click="emit('toggleMiniMap')"
        >
          小地图
        </button>
      </div>
      <div class="canvas-bottombar__hint">快捷键：Ctrl/⌘+Z 撤销 · Ctrl/⌘+Shift+Z 重做</div>
    </footer>
  </div>
</template>

<style scoped>
.canvas-shell {
  display: flex;
  flex-direction: column;
  height: 100%;
  min-height: 0;
  width: 100%;
  max-width: 100%;
  overflow: hidden;
  background: var(--color-surface-editor);
}

.canvas-topbar {
  min-height: 48px;
  padding: 6px 12px;
  background: var(--color-surface-raised);
  border-bottom: 1px solid var(--color-border-strong);
  display: flex;
  align-items: center;
  justify-content: space-between;
  gap: 10px;
  flex-wrap: wrap;
  z-index: 16;
}

.canvas-topbar__left,
.canvas-topbar__actions {
  display: flex;
  align-items: center;
  gap: 8px;
  flex-wrap: wrap;
  min-width: 0;
}

.canvas-topbar__project {
  font-size: 13px;
  font-weight: 700;
  color: var(--color-text-primary);
}

.canvas-topbar__episode {
  font-size: 11px;
  font-weight: 600;
  padding: 2px 8px;
  border-radius: 999px;
  background: var(--color-info-background);
  border: 1px solid var(--color-info-border);
  color: var(--color-info-text);
}

.canvas-switcher {
  position: relative;
  display: inline-flex;
  align-items: center;
  gap: 4px;
}

.canvas-switcher__select {
  border: 1px solid var(--color-border-strong);
  border-radius: 8px;
  padding: 5px 8px;
  font-size: 12px;
  background: var(--color-surface-panel);
  color: var(--color-text-primary);
  max-width: 180px;
}

.canvas-switcher__menu {
  position: absolute;
  top: calc(100% + 6px);
  left: 0;
  min-width: 150px;
  background: var(--color-surface-raised);
  border: 1px solid var(--color-border-strong);
  border-radius: 10px;
  box-shadow: var(--shadow-dropdown);
  padding: 4px;
  display: flex;
  flex-direction: column;
  z-index: 30;
}

.canvas-switcher__menu button {
  border: none;
  background: transparent;
  text-align: left;
  padding: 7px 10px;
  border-radius: 6px;
  font-size: 12px;
  cursor: pointer;
  color: var(--color-text-primary);
}

.canvas-switcher__menu button:hover:not(:disabled) {
  background: var(--color-action-soft);
}

.canvas-switcher__menu button.is-danger {
  color: var(--color-danger-text);
}

.topbar-btn {
  border: 1px solid var(--color-border-strong);
  background: var(--color-surface-panel);
  color: var(--color-text-primary);
  border-radius: 8px;
  padding: 5px 10px;
  font-size: 12px;
  cursor: pointer;
  white-space: nowrap;
}

.topbar-btn:disabled {
  opacity: 0.45;
  cursor: not-allowed;
}

.topbar-btn--primary {
  background: var(--color-action-primary);
  border-color: var(--color-action-primary);
  color: var(--color-text-on-accent);
  font-weight: 600;
}

.topbar-btn--ghost {
  background: var(--color-surface-raised);
}

.topbar-btn.is-conflict {
  background: var(--color-danger-background);
  border-color: var(--color-danger-border);
  color: var(--color-danger-text);
  font-weight: 600;
}

.canvas-shell__workspace {
  flex: 1;
  min-height: 0;
  display: flex;
  position: relative;
  overflow: hidden;
}

.canvas-bottombar {
  height: 36px;
  padding: 0 12px;
  background: var(--color-surface-raised);
  border-top: 1px solid var(--color-border-strong);
  display: flex;
  align-items: center;
  justify-content: space-between;
  gap: 8px;
  font-size: 11px;
  color: var(--color-text-secondary);
  z-index: 10;
}

.canvas-bottombar__group {
  display: flex;
  align-items: center;
  gap: 6px;
}

.bottom-btn {
  border: 1px solid var(--color-border-strong);
  background: var(--color-surface-panel);
  color: var(--color-text-primary);
  border-radius: 6px;
  padding: 2px 8px;
  font-size: 11px;
  cursor: pointer;
}

.bottom-btn.is-active {
  background: var(--color-selection-soft);
  border-color: var(--color-selection-border);
  color: var(--color-text-primary);
}

.bottom-zoom {
  min-width: 38px;
  text-align: center;
  font-weight: 600;
  color: var(--color-text-primary);
}

@media (max-width: 640px) {
  .canvas-bottombar__hint {
    display: none;
  }
}
</style>
