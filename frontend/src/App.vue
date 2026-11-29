<script setup lang="ts">
import { computed } from "vue";
import { useRoute, useRouter } from "vue-router";

const route = useRoute();
const router = useRouter();
const activeRoute = computed(() => route.name);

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
          <small>Engineering Foundation</small>
        </div>
      </div>

      <nav aria-label="主导航" class="app-nav">
        <button :class="{ active: activeRoute === 'home' }" type="button" @click="navigate('home')">
          工程底座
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
      </nav>
    </header>

    <main class="app-main">
      <RouterView />
    </main>
  </div>
</template>
