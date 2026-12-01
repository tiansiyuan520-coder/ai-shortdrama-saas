<script setup lang="ts">
import { computed } from "vue";

import type { StageKey, WorkbenchStage } from "../model";
import {
  buildWorkbenchPipelineGroups,
  pipelineKeyForStage,
  type WorkbenchPipelineKey,
} from "../pipeline";

const props = defineProps<{
  stages: WorkbenchStage[];
  activeStageKey: StageKey;
}>();

const emit = defineEmits<{
  selectStage: [stageKey: StageKey];
}>();

const groups = computed(() => buildWorkbenchPipelineGroups(props.stages));
const activeGroupKey = computed(() => pipelineKeyForStage(props.activeStageKey));
const activeGroupStages = computed(() => {
  const group = groups.value.find((item) => item.key === activeGroupKey.value);
  if (!group) return [];
  return props.stages.filter((stage) => group.stageKeys.includes(stage.key));
});

function selectGroup(key: WorkbenchPipelineKey) {
  if (key === activeGroupKey.value) return;
  const group = groups.value.find((item) => item.key === key);
  if (group) emit("selectStage", group.entryStage);
}

function selectStage(key: StageKey) {
  emit("selectStage", key);
}
</script>

<template>
  <nav class="workbench-pipeline" aria-label="制作流水线">
    <button
      v-for="group in groups"
      :key="group.key"
      type="button"
      class="pipeline-station"
      :class="[`pipeline-station--${group.tone}`, { active: group.key === activeGroupKey }]"
      :aria-current="group.key === activeGroupKey ? 'step' : undefined"
      @click="selectGroup(group.key)"
    >
      <span>{{ String(group.index).padStart(2, "0") }}</span>
      <div>
        <strong>{{ group.label }}</strong>
        <small>{{ group.stateLabel }}</small>
      </div>
      <i aria-hidden="true" />
    </button>
  </nav>

  <div v-if="activeGroupStages.length > 1" class="pipeline-detail-nav" aria-label="当前流水线细项">
    <button
      v-for="stage in activeGroupStages"
      :key="stage.key"
      type="button"
      :class="{ active: stage.key === activeStageKey }"
      :aria-current="stage.key === activeStageKey ? 'step' : undefined"
      @click="selectStage(stage.key)"
    >
      {{ stage.label }}
      <small>{{ stage.stateLabel }}</small>
    </button>
  </div>
</template>

<style scoped>
.workbench-pipeline {
  display: grid;
  grid-template-columns: repeat(4, minmax(0, 1fr));
  gap: 1px;
  overflow: hidden;
  margin-top: var(--space-md);
  border: 1px solid var(--color-border-subtle);
  border-radius: var(--radius-lg);
  background: var(--color-border-subtle);
}

.pipeline-station {
  display: grid;
  min-width: 0;
  grid-template-columns: auto minmax(0, 1fr) auto;
  gap: var(--space-sm);
  align-items: center;
  padding: var(--space-md);
  border: 0;
  color: var(--color-text-secondary);
  background: var(--color-surface-panel);
  font: inherit;
  text-align: left;
  cursor: pointer;
  transition:
    color var(--motion-fast) var(--motion-easing),
    background-color var(--motion-fast) var(--motion-easing);
}

.pipeline-station:hover {
  color: var(--color-text-primary);
  background: var(--color-surface-raised);
}

.pipeline-station.active {
  color: var(--color-text-primary);
  background:
    linear-gradient(120deg, var(--color-selection-soft), transparent 72%),
    var(--color-surface-raised);
}

.pipeline-station > span {
  display: grid;
  width: 28px;
  height: 28px;
  place-items: center;
  border: 1px solid var(--color-border-subtle);
  border-radius: 50%;
  color: var(--color-text-tertiary);
  font-family: var(--font-code);
  font-size: var(--text-xs);
}

.pipeline-station.active > span {
  border-color: var(--color-selection-border);
  color: var(--color-text-primary);
  background: var(--color-selection-soft);
}

.pipeline-station > div {
  display: grid;
  min-width: 0;
  gap: 2px;
}

.pipeline-station strong,
.pipeline-station small {
  overflow: hidden;
  text-overflow: ellipsis;
  white-space: nowrap;
}

.pipeline-station strong {
  font-size: var(--text-md);
}

.pipeline-station small {
  color: var(--color-text-tertiary);
  font-size: var(--text-xs);
}

.pipeline-station > i {
  width: 7px;
  height: 7px;
  border-radius: 50%;
  background: var(--color-text-tertiary);
}

.pipeline-station--success > i {
  background: var(--color-status-success);
}

.pipeline-station--warning > i {
  background: var(--color-status-warning);
}

.pipeline-station--danger > i {
  background: var(--color-danger-text);
}

.pipeline-station--info > i {
  background: var(--color-status-info);
}

.pipeline-detail-nav {
  display: flex;
  flex-wrap: wrap;
  gap: var(--space-xs);
  margin-top: var(--space-sm);
}

.pipeline-detail-nav button {
  display: inline-flex;
  align-items: baseline;
  gap: var(--space-sm);
  min-height: var(--control-sm);
  padding: 0 var(--space-md);
  border: 1px solid transparent;
  border-radius: var(--radius-full);
  color: var(--color-text-secondary);
  background: transparent;
  font: inherit;
  font-size: var(--text-sm);
  cursor: pointer;
}

.pipeline-detail-nav button:hover,
.pipeline-detail-nav button.active {
  border-color: var(--color-border-subtle);
  color: var(--color-text-primary);
  background: var(--color-surface-raised);
}

.pipeline-detail-nav button.active {
  border-color: var(--color-selection-border);
  background: var(--color-selection-soft);
}

.pipeline-detail-nav small {
  color: var(--color-text-tertiary);
  font-size: var(--text-xs);
}

@media (max-width: 760px) {
  .workbench-pipeline {
    grid-template-columns: repeat(2, minmax(0, 1fr));
  }

  .pipeline-station {
    padding: var(--space-sm) var(--space-md);
  }
}
</style>
