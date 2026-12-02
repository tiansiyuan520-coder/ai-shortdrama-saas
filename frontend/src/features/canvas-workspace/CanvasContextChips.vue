<script setup lang="ts">
import { computed } from "vue";

import type { ExplicitCanvasMention } from "./useCanvasAgentSession";

const props = defineProps<{
  episodeLabel?: string | null;
  canvasName: string;
  selectedNodeLabel?: string | null;
  selectedNodeVersion?: string | null;
  mentions: ExplicitCanvasMention[];
}>();

const primaryLabel = computed(() => {
  const parts: string[] = [];
  if (props.episodeLabel) parts.push(props.episodeLabel);
  parts.push(props.canvasName || "当前画布");
  if (props.selectedNodeLabel) {
    parts.push(
      props.selectedNodeVersion
        ? `${props.selectedNodeLabel} ${props.selectedNodeVersion}`
        : props.selectedNodeLabel,
    );
  }
  return parts.join(" / ");
});

const emit = defineEmits<{
  removeMention: [key: string];
}>();
</script>

<template>
  <div class="ctx-chips" data-testid="canvas-context-chips">
    <span class="ctx-chip ctx-chip--primary" data-testid="canvas-implicit-context">
      {{ primaryLabel }}
    </span>

    <span
      v-for="item in mentions"
      :key="item.key"
      class="ctx-chip ctx-chip--mention"
      :title="`${item.typeLabel} · ${item.sourceLabel}`"
    >
      <span class="ctx-chip__prefix">@{{ item.typeLabel }}</span>
      <span>{{ item.label }}</span>
      <button
        type="button"
        class="ctx-chip__remove"
        aria-label="移除引用"
        @click="emit('removeMention', item.key)"
      >
        ×
      </button>
    </span>
  </div>
</template>

<style scoped>
.ctx-chips {
  display: flex;
  align-items: center;
  flex-wrap: wrap;
  gap: 6px;
}

.ctx-chip {
  display: inline-flex;
  align-items: center;
  gap: 4px;
  font-size: 11px;
  line-height: 1.3;
  padding: 3px 8px;
  border-radius: 999px;
  max-width: 100%;
  overflow: hidden;
  text-overflow: ellipsis;
  white-space: nowrap;
}

.ctx-chip--primary {
  background: var(--color-selection-soft);
  color: var(--color-text-primary);
  border: 1px solid var(--color-selection-border);
  font-weight: 500;
}

.ctx-chip--mention {
  background: var(--color-neutral-background);
  color: var(--color-text-primary);
  border: 1px solid var(--color-neutral-border);
}

.ctx-chip__prefix {
  color: var(--color-text-secondary);
  font-weight: 600;
}

.ctx-chip__remove {
  border: none;
  background: transparent;
  color: var(--color-text-secondary);
  cursor: pointer;
  padding: 0 2px;
  font-size: 13px;
  line-height: 1;
}

.ctx-chip__remove:hover {
  color: var(--color-danger-text);
}
</style>
