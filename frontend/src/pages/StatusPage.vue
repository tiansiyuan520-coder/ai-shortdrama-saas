<script setup lang="ts">
import { computed, onMounted } from "vue";
import { storeToRefs } from "pinia";

import { UiButton, UiErrorState, UiLoadingState, UiPanel, UiStatusBadge } from "../design-system";
import { useSystemStatusStore } from "../features/system/store";

const systemStatus = useSystemStatusStore();
const { health, loading, error, lastCheckedAt } = storeToRefs(systemStatus);

const dependencyItems = computed(() => {
  if (!health.value) {
    return [];
  }
  return Object.entries(health.value.dependencies).map(([name, dependency]) => ({
    name,
    label: name === "database" ? "PostgreSQL" : name === "cache" ? "Valkey / Redis" : name,
    ...dependency,
  }));
});

onMounted(() => {
  void systemStatus.refresh();
});
</script>

<template>
  <section class="page-heading">
    <div>
      <div class="eyebrow">Runtime Check</div>
      <h1>服务状态</h1>
      <p>该页面只展示脱敏后的依赖健康状态，不返回连接串、密码或内部地址。</p>
    </div>
    <UiButton :loading="loading" @click="systemStatus.refresh()"> 重新检查 </UiButton>
  </section>

  <UiErrorState v-if="error" title="无法连接后端 API" :description="error">
    <UiButton variant="secondary" :loading="loading" @click="systemStatus.refresh()">
      重新检查
    </UiButton>
  </UiErrorState>

  <UiLoadingState v-else-if="loading && !health" title="正在检查服务依赖" />

  <UiPanel v-else-if="health" title="依赖健康状态" eyebrow="Runtime check">
    <div class="status-summary">
      <div>
        <p class="card-label">整体状态</p>
        <h2>{{ health.status === "healthy" ? "服务正常" : "依赖降级" }}</h2>
      </div>
      <UiStatusBadge
        :tone="health.status === 'healthy' ? 'success' : 'warning'"
        :label="health.status"
      />
    </div>

    <div class="dependency-grid">
      <article v-for="item in dependencyItems" :key="item.name" class="dependency-card">
        <div>
          <p class="card-label">{{ item.label }}</p>
          <strong>{{ item.status === "up" ? "连接正常" : "不可用" }}</strong>
        </div>
        <span v-if="item.latency_ms !== null" class="latency">{{ item.latency_ms }} ms</span>
        <UiStatusBadge :tone="item.status === 'up' ? 'success' : 'danger'" :label="item.status" />
      </article>
    </div>

    <p class="checked-at">
      API 版本 {{ health.version }} · 环境 {{ health.environment }}
      <span v-if="lastCheckedAt"> · 检查时间 {{ lastCheckedAt.toLocaleString() }}</span>
    </p>
  </UiPanel>
</template>
