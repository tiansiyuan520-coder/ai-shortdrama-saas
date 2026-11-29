<script setup lang="ts">
import { computed } from "vue";
import { useRoute, useRouter } from "vue-router";

const route = useRoute();
const router = useRouter();
const activeRoute = computed(() => String(route.name ?? ""));
const inWorkspace = computed(
  () =>
    activeRoute.value === "projects" ||
    activeRoute.value.startsWith("project-") ||
    activeRoute.value === "project-workflow-editor",
);

function navigate(name: string) {
  void router.push({ name });
}
</script>

<template>
  <div class="app-shell">
    <header class="app-header">
      <div class="brand">
        <span class="brand-mark">AI</span>
        <div>
          <strong>短剧创作 SaaS</strong>
          <small>Creative Studio</small>
        </div>
      </div>

      <nav aria-label="主导航" class="app-nav">
        <button :class="{ active: inWorkspace }" type="button" @click="navigate('projects')">
          项目工作台
        </button>
        <button
          :class="{ active: activeRoute === 'status' }"
          type="button"
          @click="navigate('status')"
        >
          服务状态
        </button>
        <button
          :class="{ active: activeRoute === 'canvas-lab' }"
          type="button"
          @click="navigate('canvas-lab')"
        >
          画布验证
        </button>
        <button
          :class="{ active: activeRoute === 'foundation' }"
          type="button"
          @click="navigate('foundation')"
        >
          工程说明
        </button>
      </nav>
    </header>

    <main class="app-main">
      <RouterView />
    </main>
  </div>
</template>
