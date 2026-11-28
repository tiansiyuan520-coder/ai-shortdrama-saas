<script setup lang="ts">
const foundations = [
  {
    label: "前端",
    value: "Vue 3 · TypeScript · pnpm",
    detail: "Vite 构建、路由、Pinia 与统一 API 客户端",
  },
  {
    label: "后端",
    value: "FastAPI · SQLAlchemy · uv",
    detail: "模块化入口、结构化日志、请求 ID 与统一错误边界",
  },
  {
    label: "数据",
    value: "PostgreSQL + Valkey",
    detail: "PostgreSQL 是业务事实源；缓存只做加速，不承载任务唯一状态",
  },
  {
    label: "工程",
    value: "Compose · Alembic · CI",
    detail: "可迁移数据库、真实健康检查、自动化测试和 GitHub Actions",
  },
];

const boundaries = [
  "不提前实现租户、RBAC 或完整登录",
  "不提前实现 Agent、Tool、Skill 业务",
  "不接入真实 GPU、ComfyUI 或模型 API",
  "不把画布或缓存当作业务事实源",
];
</script>

<template>
  <section class="hero">
    <div class="eyebrow">阶段一 · 工程基础</div>
    <h1>先把底座做正确，再开始生产创作。</h1>
    <p>
      当前交付聚焦可启动、可迁移、可测试和可替换的工程边界。业务能力、资源调度与商业化将在后续阶段逐项验收。
    </p>
    <div class="hero-actions">
      <RouterLink class="primary-link" to="/status">查看服务状态</RouterLink>
      <RouterLink class="secondary-link" to="/canvas-lab">验证画布能力</RouterLink>
    </div>
  </section>

  <section class="section-block">
    <div class="section-heading">
      <span>Foundation</span>
      <h2>工程组成</h2>
    </div>
    <div class="foundation-grid">
      <article v-for="item in foundations" :key="item.label" class="foundation-card">
        <p class="card-label">{{ item.label }}</p>
        <h3>{{ item.value }}</h3>
        <p>{{ item.detail }}</p>
      </article>
    </div>
  </section>

  <section class="section-block boundary-section">
    <div class="section-heading">
      <span>Scope Guard</span>
      <h2>本阶段边界</h2>
    </div>
    <ul class="boundary-list">
      <li v-for="boundary in boundaries" :key="boundary">{{ boundary }}</li>
    </ul>
  </section>
</template>
