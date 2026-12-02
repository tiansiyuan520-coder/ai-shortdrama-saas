<script setup lang="ts">
import { computed, ref } from "vue";

import type { ExplicitCanvasMention } from "./useCanvasAgentSession";

const props = defineProps<{
  open: boolean;
  candidates: ExplicitCanvasMention[];
  selectedKeys: string[];
}>();

const emit = defineEmits<{
  select: [mention: ExplicitCanvasMention];
  close: [];
}>();

const query = ref("");

const filtered = computed(() => {
  const needle = query.value.trim().toLowerCase();
  return props.candidates.filter((item) => {
    if (!needle) return true;
    return (
      item.label.toLowerCase().includes(needle) ||
      item.typeLabel.toLowerCase().includes(needle) ||
      item.sourceLabel.toLowerCase().includes(needle)
    );
  });
});
</script>

<template>
  <div v-if="open" class="mention-picker" data-testid="canvas-mention-picker">
    <div class="mention-picker__head">
      <input
        v-model="query"
        type="search"
        class="mention-picker__search"
        placeholder="搜索画布节点、节点输出或项目图片/视频/声音…"
      />
      <button type="button" class="mention-picker__close" @click="emit('close')">关闭</button>
    </div>

    <div v-if="!filtered.length" class="mention-picker__empty">没有找到可引用的真实对象</div>

    <ul v-else class="mention-picker__list">
      <li v-for="item in filtered.slice(0, 30)" :key="item.key">
        <button
          type="button"
          class="mention-picker__item"
          :class="{ 'is-selected': selectedKeys.includes(item.key) }"
          @click="emit('select', item)"
        >
          <img
            v-if="item.thumbnailUrl"
            :src="item.thumbnailUrl"
            :alt="item.label"
            class="mention-picker__thumb"
          />
          <span v-else class="mention-picker__badge">{{ item.typeLabel }}</span>
          <span class="mention-picker__info">
            <strong>{{ item.label }}</strong>
            <small>{{ item.typeLabel }} · {{ item.sourceLabel }}</small>
          </span>
          <span v-if="selectedKeys.includes(item.key)" class="mention-picker__check">已加入</span>
        </button>
      </li>
    </ul>
  </div>
</template>

<style scoped>
.mention-picker {
  position: absolute;
  bottom: calc(100% + 8px);
  left: 0;
  width: min(360px, 100%);
  max-height: 280px;
  background: var(--color-surface-raised);
  border: 1px solid var(--color-border-strong);
  border-radius: 12px;
  box-shadow: var(--shadow-dropdown);
  display: flex;
  flex-direction: column;
  overflow: hidden;
  z-index: 30;
}

.mention-picker__head {
  display: flex;
  gap: 6px;
  padding: 8px;
  border-bottom: 1px solid var(--color-border-strong);
}

.mention-picker__search {
  flex: 1;
  min-width: 0;
  border: 1px solid var(--color-border-strong);
  border-radius: 8px;
  padding: 6px 10px;
  font-size: 12px;
  color: var(--color-text-primary);
  background: var(--color-surface-editor);
}

.mention-picker__close {
  border: 1px solid var(--color-border-strong);
  background: var(--color-surface-panel);
  color: var(--color-text-primary);
  border-radius: 8px;
  padding: 4px 10px;
  font-size: 12px;
  cursor: pointer;
}

.mention-picker__empty {
  padding: 16px;
  font-size: 12px;
  color: var(--color-text-secondary);
  text-align: center;
}

.mention-picker__list {
  list-style: none;
  margin: 0;
  padding: 6px;
  overflow-y: auto;
  display: flex;
  flex-direction: column;
  gap: 4px;
}

.mention-picker__item {
  width: 100%;
  border: 1px solid transparent;
  background: transparent;
  border-radius: 8px;
  padding: 6px 8px;
  display: flex;
  align-items: center;
  gap: 8px;
  text-align: left;
  cursor: pointer;
}

.mention-picker__item:hover {
  background: var(--color-action-soft);
}

.mention-picker__item.is-selected {
  background: var(--color-selection-soft);
  border-color: var(--color-selection-border);
}

.mention-picker__thumb {
  width: 28px;
  height: 28px;
  border-radius: 6px;
  object-fit: cover;
  flex-shrink: 0;
}

.mention-picker__badge {
  font-size: 10px;
  font-weight: 600;
  padding: 4px 6px;
  border-radius: 6px;
  background: var(--color-neutral-background);
  color: var(--color-text-primary);
  flex-shrink: 0;
}

.mention-picker__info {
  min-width: 0;
  flex: 1;
  display: flex;
  flex-direction: column;
}

.mention-picker__info strong {
  font-size: 12px;
  color: var(--color-text-primary);
  overflow: hidden;
  text-overflow: ellipsis;
  white-space: nowrap;
}

.mention-picker__info small {
  font-size: 11px;
  color: var(--color-text-secondary);
}

.mention-picker__check {
  font-size: 11px;
  color: var(--color-info-text);
  font-weight: 600;
}
</style>
