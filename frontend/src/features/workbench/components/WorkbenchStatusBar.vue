<script setup lang="ts">
import { UiButton } from "../../../design-system";

defineProps<{
  projectId: string;
  failedCount: number;
  blockedCount: number;
  productionApprovalCount: number;
  productionApprovalTaskId: string | null;
  agentApprovalCount: number;
  agentApprovalRunId: string | null;
  runningCount: number;
  generatedJobCount: number;
  refreshedAt: string;
  refreshing: boolean;
}>();

const emit = defineEmits<{
  refresh: [];
}>();
</script>

<template>
  <footer class="workbench-statusbar" aria-label="项目任务与审批状态">
    <div class="workbench-statusbar__primary">
      <RouterLink
        class="status-signal"
        :class="{ active: failedCount }"
        :to="{ name: 'project-production-tasks', params: { projectId } }"
      >
        <span>失败</span>
        <strong>{{ failedCount }}</strong>
      </RouterLink>
      <RouterLink
        class="status-signal"
        :class="{ active: blockedCount }"
        :to="{ name: 'project-production-tasks', params: { projectId } }"
      >
        <span>阻塞</span>
        <strong>{{ blockedCount }}</strong>
      </RouterLink>
      <RouterLink
        class="status-signal"
        :class="{ active: productionApprovalCount }"
        :to="{
          name: 'project-production-tasks',
          params: { projectId },
          query: productionApprovalTaskId ? { taskId: productionApprovalTaskId } : undefined,
        }"
      >
        <span>制作待审批</span>
        <strong>{{ productionApprovalCount }}</strong>
      </RouterLink>
      <RouterLink
        class="status-signal"
        :class="{ active: agentApprovalCount }"
        :to="{
          name: 'project-agent',
          params: { projectId },
          query: agentApprovalRunId ? { runId: agentApprovalRunId } : undefined,
        }"
      >
        <span>AI 待审批</span>
        <strong>{{ agentApprovalCount }}</strong>
      </RouterLink>
      <RouterLink
        class="status-signal"
        :class="{ active: runningCount }"
        :to="{ name: 'project-production-tasks', params: { projectId } }"
      >
        <span>运行中</span>
        <strong>{{ runningCount }}</strong>
      </RouterLink>
    </div>

    <p class="workbench-statusbar__cost">
      {{ generatedJobCount ? "成本账本尚未接入，工作台不显示估算金额" : "尚未产生生成费用" }}
    </p>

    <div class="workbench-statusbar__refresh">
      <small>{{ refreshedAt ? `状态读取 ${refreshedAt}` : "状态尚未读取" }}</small>
      <UiButton variant="ghost" size="sm" :loading="refreshing" @click="emit('refresh')">
        刷新状态
      </UiButton>
    </div>
  </footer>
</template>

<style scoped>
.workbench-statusbar {
  position: sticky;
  z-index: var(--layer-float);
  bottom: 0;
  display: flex;
  flex-wrap: wrap;
  align-items: center;
  justify-content: space-between;
  gap: var(--space-md);
  padding: var(--space-sm) var(--space-md);
  border: 1px solid var(--color-border-subtle);
  border-radius: var(--radius-md);
  background: color-mix(in srgb, var(--color-bg-deep) 94%, transparent);
  box-shadow: var(--shadow-float);
  backdrop-filter: blur(14px);
}

.workbench-statusbar__primary {
  display: flex;
  flex-wrap: wrap;
  gap: 4px;
}

.status-signal {
  display: inline-flex;
  min-height: 28px;
  align-items: center;
  gap: 6px;
  padding: 0 9px;
  border: 1px solid var(--color-border-subtle);
  border-radius: var(--radius-full);
  color: var(--color-text-tertiary);
  background: var(--color-surface-panel);
  font-size: 0.68rem;
  text-decoration: none;
}

.status-signal strong {
  color: var(--color-text-secondary);
  font-family: var(--font-code);
}

.status-signal.active {
  border-color: color-mix(in srgb, var(--color-status-warning) 55%, transparent);
  color: var(--color-status-warning);
  background: color-mix(in srgb, var(--color-status-warning) 9%, var(--color-surface-panel));
}

.status-signal.active strong {
  color: inherit;
}

.workbench-statusbar__cost {
  flex: 1 1 260px;
  margin: 0;
  color: var(--color-text-tertiary);
  font-size: var(--text-xs);
  text-align: center;
}

.workbench-statusbar__refresh {
  display: flex;
  align-items: center;
  gap: var(--space-xs);
}

.workbench-statusbar__refresh small {
  color: var(--color-text-tertiary);
  font-size: 0.64rem;
}

@media (max-width: 780px) {
  .workbench-statusbar {
    align-items: flex-start;
    flex-direction: column;
  }

  .workbench-statusbar__cost {
    flex-basis: auto;
    text-align: left;
  }
}
</style>
