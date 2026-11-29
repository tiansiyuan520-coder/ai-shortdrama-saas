<script setup lang="ts">
import { computed } from "vue";

import { UiButton, UiStatusBadge } from "../../../design-system";
import { runStatusLabel, runStatusTone } from "../format";
import type { AgentRunStatus } from "../types";

const props = withDefaults(
  defineProps<{
    status: AgentRunStatus;
    approvalCount?: number;
    cancellable?: boolean;
  }>(),
  { approvalCount: 0, cancellable: true },
);

defineEmits<{ cancel: [] }>();

const active = computed(() =>
  ["queued", "planning", "running", "waiting_approval", "waiting_user"].includes(props.status),
);
const showCancel = computed(() => active.value && props.cancellable);
</script>

<template>
  <div class="agent-run-state">
    <div>
      <UiStatusBadge :tone="runStatusTone(status)" :label="runStatusLabel(status)" />
      <span v-if="approvalCount" class="agent-run-state__approval">
        {{ approvalCount }} 项审批
      </span>
    </div>
    <UiButton v-if="showCancel" variant="danger" size="sm" @click="$emit('cancel')">
      取消 Run
    </UiButton>
  </div>
</template>

<style scoped>
.agent-run-state {
  display: flex;
  align-items: center;
  justify-content: space-between;
  gap: var(--space-sm);
}

.agent-run-state > div {
  display: flex;
  align-items: center;
  flex-wrap: wrap;
  gap: var(--space-xs);
}

.agent-run-state__approval {
  color: var(--color-status-warning);
  font-size: var(--text-xs);
}
</style>
