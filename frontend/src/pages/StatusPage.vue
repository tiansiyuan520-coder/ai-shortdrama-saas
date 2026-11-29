<script setup lang="ts">
import { computed, onMounted } from "vue";
import { storeToRefs } from "pinia";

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
    <el-button :loading="loading" type="primary" @click="systemStatus.refresh()">
      重新检查
    </el-button>
  </section>

  <section v-if="error" class="status-error">
    <h2>无法连接后端 API</h2>
    <p>{{ error }}</p>
  </section>

  <section v-else-if="health" class="status-panel" :class="`status-${health.status}`">
    <div class="status-summary">
      <div>
        <p class="card-label">整体状态</p>
        <h2>{{ health.status === "healthy" ? "服务正常" : "依赖降级" }}</h2>
      </div>
      <el-tag :type="health.status === 'healthy' ? 'success' : 'warning'" effect="dark">
        {{ health.status }}
      </el-tag>
    </div>

    <div class="dependency-grid">
      <article v-for="item in dependencyItems" :key="item.name" class="dependency-card">
        <div>
          <p class="card-label">{{ item.label }}</p>
          <strong>{{ item.status === "up" ? "连接正常" : "不可用" }}</strong>
        </div>
        <span v-if="item.latency_ms !== null" class="latency">{{ item.latency_ms }} ms</span>
        <el-tag :type="item.status === 'up' ? 'success' : 'danger'" effect="plain">
          {{ item.status }}
        </el-tag>
      </article>
    </div>

    <p class="checked-at">
      API 版本 {{ health.version }} · 环境 {{ health.environment }}
      <span v-if="lastCheckedAt"> · 检查时间 {{ lastCheckedAt.toLocaleString() }}</span>
    </p>
  </section>
</template>
