<script setup lang="ts">
export type CanvasRailPanel = "add" | "assets" | "cast" | "history" | "pro" | null;

defineProps<{
  activePanel: CanvasRailPanel;
}>();

const emit = defineEmits<{
  toggle: [panel: Exclude<CanvasRailPanel, null>];
}>();

const items: Array<{ id: Exclude<CanvasRailPanel, null>; icon: string; label: string }> = [
  { id: "add", icon: "＋", label: "添加内容" },
  { id: "assets", icon: "▦", label: "资产" },
  { id: "cast", icon: "◎", label: "角色场景" },
  { id: "history", icon: "◷", label: "画布历史" },
  { id: "pro", icon: "❖", label: "专业节点" },
];
</script>

<template>
  <aside class="canvas-rail" aria-label="画布快捷工具栏">
    <button
      v-for="item in items"
      :key="item.id"
      type="button"
      class="canvas-rail__btn"
      :class="{ 'is-active': activePanel === item.id }"
      :title="item.label"
      :data-testid="`canvas-rail-${item.id}`"
      @click="emit('toggle', item.id)"
    >
      <span class="canvas-rail__icon" aria-hidden="true">{{ item.icon }}</span>
      <span class="canvas-rail__label">{{ item.label }}</span>
    </button>
  </aside>
</template>

<style scoped>
.canvas-rail {
  width: 64px;
  flex-shrink: 0;
  background: var(--color-surface-panel);
  border-right: 1px solid var(--color-border-strong);
  display: flex;
  flex-direction: column;
  align-items: center;
  padding: 10px 6px;
  gap: 8px;
  z-index: 6;
}

.canvas-rail__btn {
  width: 52px;
  padding: 8px 4px;
  border-radius: 10px;
  border: 1px solid transparent;
  background: transparent;
  color: var(--color-text-secondary);
  display: flex;
  flex-direction: column;
  align-items: center;
  gap: 3px;
  cursor: pointer;
  transition:
    background 0.15s ease,
    color 0.15s ease,
    border-color 0.15s ease;
}

.canvas-rail__btn:hover {
  background: var(--color-action-soft);
  color: var(--color-text-primary);
}

.canvas-rail__btn.is-active {
  background: var(--color-selection-soft);
  border-color: var(--color-selection-border);
  color: var(--color-text-primary);
}

.canvas-rail__icon {
  font-size: 16px;
  line-height: 1;
}

.canvas-rail__label {
  font-size: 10px;
  line-height: 1.2;
  text-align: center;
  white-space: nowrap;
}

@media (max-width: 640px) {
  .canvas-rail {
    width: 48px;
    padding: 8px 2px;
  }
  .canvas-rail__btn {
    width: 42px;
    padding: 6px 2px;
  }
  .canvas-rail__label {
    display: none;
  }
}
</style>
