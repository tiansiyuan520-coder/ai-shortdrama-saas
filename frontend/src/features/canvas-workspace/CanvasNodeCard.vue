<script setup lang="ts">
import { computed } from "vue";

import type { NodeDefinition, WorkflowNode } from "../workflows/types";
import { BUSINESS_REF_LABELS } from "../workflows/types";

const props = defineProps<{
  node: WorkflowNode;
  definition?: NodeDefinition;
  selected?: boolean;
  highlighted?: boolean;
}>();

const emit = defineEmits<{
  openObject: [route: string];
}>();

const projection = computed(() => props.node.business_projection ?? null);
const generation = computed(() => projection.value?.generation ?? null);

const typeLabel = computed(() => {
  if (generation.value) {
    return generation.value.media_type === "IMAGE" ? "图片候选" : "视频候选";
  }
  if (projection.value?.business_type_label) return projection.value.business_type_label;
  if (props.node.business_ref) {
    return BUSINESS_REF_LABELS[props.node.business_ref.kind] ?? "业务对象";
  }
  return props.definition?.name ?? "笔记";
});

const displayTitle = computed(() => props.node.name || projection.value?.name || "未命名节点");

const versionBadge = computed(() => projection.value?.version_label ?? null);

const statusLabel = computed(() => {
  if (props.node.business_ref && !props.node.business_ref.resolved) return "引用失效";
  const raw =
    props.node.task_projection?.status ??
    generation.value?.status ??
    projection.value?.status ??
    null;
  if (!raw) return null;
  const map: Record<string, string> = {
    ACTIVE: "使用中",
    active: "使用中",
    DRAFT: "草稿",
    draft: "草稿",
    ARCHIVED: "已归档",
    SUCCEEDED: "已完成",
    SIMULATED_SUCCEEDED: "模拟完成",
    RUNNING: "执行中",
    QUEUED: "排队中",
    FAILED: "失败",
  };
  return map[raw] ?? raw;
});

const adoptionLabel = computed(() => {
  if (!generation.value) return null;
  if (generation.value.adoption_status === "ADOPTED") return "已采用";
  if (generation.value.adoption_status === "REJECTED") return "已放弃";
  return "待确认";
});

const sourceLabel = computed(() => props.node.generation_source?.relation_label ?? null);

const generationSpec = computed(() => {
  const item = generation.value;
  if (!item) return "";
  const size = item.width && item.height ? `${item.width}×${item.height}` : "";
  if (item.media_type === "VIDEO") {
    return [
      size,
      item.duration_seconds ? `${item.duration_seconds}s` : "",
      item.fps ? `${item.fps}fps` : "",
      item.audio_enabled === null ? "" : item.audio_enabled ? "含音轨" : "静音",
    ]
      .filter(Boolean)
      .join(" · ");
  }
  return size;
});

const outputCount = computed(() => projection.value?.output_count ?? 0);
const thumbnailUrl = computed(() => projection.value?.thumbnail_url ?? null);
const objectRoute = computed(
  () => props.node.task_projection?.route ?? projection.value?.route ?? null,
);
const isOrphaned = computed(() =>
  Boolean(props.node.business_ref && !props.node.business_ref.resolved),
);

function handleDoubleClick() {
  if (objectRoute.value) {
    emit("openObject", objectRoute.value);
  }
}
</script>

<template>
  <div
    class="canvas-card"
    :class="{
      'canvas-card--selected': selected,
      'canvas-card--highlighted': highlighted,
      'canvas-card--orphaned': isOrphaned,
    }"
    :data-node-id="node.id"
    :data-highlighted="highlighted ? 'true' : 'false'"
    @dblclick.stop="handleDoubleClick"
  >
    <div class="canvas-card__media" :class="{ 'canvas-card__media--generation': generation }">
      <video
        v-if="generation?.media_type === 'VIDEO' && thumbnailUrl"
        :src="thumbnailUrl"
        class="canvas-card__video"
        controls
        muted
        playsinline
        preload="metadata"
        @click.stop
        @dblclick.stop
      />
      <img
        v-else-if="thumbnailUrl"
        :src="thumbnailUrl"
        :alt="displayTitle"
        class="canvas-card__thumb"
        loading="lazy"
      />
      <div v-else class="canvas-card__placeholder">
        <span class="canvas-card__type-chip">{{ typeLabel }}</span>
        <span v-if="projection?.episode_label" class="canvas-card__ep-chip">
          {{ projection.episode_label }}
        </span>
      </div>
    </div>

    <div class="canvas-card__body">
      <div class="canvas-card__title-row">
        <strong class="canvas-card__title" :title="displayTitle">{{ displayTitle }}</strong>
        <span v-if="versionBadge" class="canvas-card__version">{{ versionBadge }}</span>
      </div>
      <span v-if="sourceLabel" class="canvas-card__source">{{ sourceLabel }}</span>
      <div class="canvas-card__meta-row">
        <span class="canvas-card__kind">{{ typeLabel }}</span>
        <span v-if="generation" class="canvas-card__status">
          {{ generation.model_display_name }}
        </span>
        <span v-if="generationSpec" class="canvas-card__status">{{ generationSpec }}</span>
        <span v-if="statusLabel" class="canvas-card__status" :class="{ 'is-warn': isOrphaned }">
          {{ statusLabel }}
        </span>
        <span
          v-if="generation"
          class="canvas-card__status"
          :class="{ 'is-adopted': generation.adoption_status === 'ADOPTED' }"
        >
          {{ adoptionLabel }}
        </span>
        <span v-if="generation?.simulation_only" class="canvas-card__status is-warn">
          SIMULATED
        </span>
        <span v-if="outputCount > 0" class="canvas-card__outputs">{{ outputCount }} 个输出</span>
      </div>
    </div>
  </div>
</template>

<style scoped>
.canvas-card {
  width: 100%;
  min-width: 220px;
  border-radius: 12px;
  background: var(--color-surface-raised);
  border: 1px solid var(--color-border-strong);
  box-shadow: var(--shadow-float);
  overflow: hidden;
  transition:
    border-color 0.18s ease,
    box-shadow 0.18s ease,
    transform 0.18s ease;
  cursor: pointer;
}

.canvas-card--selected {
  border-color: var(--color-selection-border);
  box-shadow: 0 0 0 2px var(--color-selection-soft);
}

.canvas-card--highlighted {
  border-color: var(--color-warning-border);
  box-shadow:
    0 0 0 3px var(--color-warning-background),
    var(--shadow-float);
  animation: canvas-node-pulse 1.2s ease-in-out 2;
}

.canvas-card--orphaned {
  border-color: var(--color-danger-border);
}

@keyframes canvas-node-pulse {
  0%,
  100% {
    box-shadow:
      0 0 0 3px var(--color-warning-background),
      var(--shadow-float);
  }
  50% {
    box-shadow:
      0 0 0 6px var(--color-warning-border),
      var(--shadow-float);
  }
}

.canvas-card__media {
  height: 76px;
  background: linear-gradient(135deg, var(--color-surface-panel) 0%, var(--color-bg-deep) 100%);
  position: relative;
  display: flex;
  align-items: center;
  justify-content: center;
}

.canvas-card__media--generation {
  height: 96px;
}

.canvas-card__video {
  width: 100%;
  height: 100%;
  display: block;
  object-fit: cover;
  background: #000;
}

.canvas-card__thumb {
  width: 100%;
  height: 100%;
  object-fit: cover;
  display: block;
}

.canvas-card__placeholder {
  display: flex;
  align-items: center;
  gap: 6px;
}

.canvas-card__type-chip {
  font-size: 12px;
  font-weight: 600;
  color: var(--color-text-primary);
  background: var(--color-neutral-background);
  padding: 3px 10px;
  border-radius: 999px;
}

.canvas-card__ep-chip {
  font-size: 11px;
  font-weight: 600;
  color: var(--color-info-text);
  background: var(--color-info-background);
  padding: 2px 8px;
  border-radius: 999px;
}

.canvas-card__body {
  padding: 10px 12px;
  display: flex;
  flex-direction: column;
  gap: 6px;
}

.canvas-card__title-row {
  display: flex;
  align-items: center;
  justify-content: space-between;
  gap: 8px;
}

.canvas-card__title {
  font-size: 13px;
  font-weight: 600;
  color: var(--color-text-primary);
  white-space: nowrap;
  overflow: hidden;
  text-overflow: ellipsis;
}

.canvas-card__version {
  font-size: 11px;
  font-weight: 600;
  color: var(--color-info-text);
  background: var(--color-info-background);
  border: 1px solid var(--color-info-border);
  padding: 1px 6px;
  border-radius: 6px;
  flex-shrink: 0;
}

.canvas-card__meta-row {
  display: flex;
  align-items: center;
  flex-wrap: wrap;
  gap: 6px;
  font-size: 11px;
  color: var(--color-text-secondary);
}

.canvas-card__source {
  color: var(--color-info-text);
  font-size: 10px;
  font-weight: 600;
  white-space: nowrap;
  overflow: hidden;
  text-overflow: ellipsis;
}

.canvas-card__status {
  padding: 1px 6px;
  border-radius: 999px;
  background: var(--color-neutral-background);
  color: var(--color-text-primary);
}

.canvas-card__status.is-warn {
  background: var(--color-danger-background);
  color: var(--color-danger-text);
}

.canvas-card__status.is-adopted {
  background: var(--color-success-background);
  color: var(--color-success-text);
}

.canvas-card__outputs {
  margin-left: auto;
  color: var(--color-success-text);
  font-weight: 500;
}
</style>
