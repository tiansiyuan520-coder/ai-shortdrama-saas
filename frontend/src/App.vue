<script setup lang="ts">
import { computed } from "vue";
import { useRoute, useRouter } from "vue-router";

import { UiButton } from "./design-system";
import ProjectContextRail from "./features/studio/components/ProjectContextRail.vue";
import {
  buildProductNavigation,
  isProductNavigationItemActive,
  type ProductNavigationItem,
} from "./navigation/productNavigation";

const route = useRoute();
const router = useRouter();
const activeRoute = computed(() => String(route.name ?? ""));
const activeLabel = computed(() =>
  typeof route.meta.title === "string" ? route.meta.title : "项目工作台",
);
const hasProjectContext = computed(() => Boolean(route.params.projectId));
const projectId = computed(() => {
  const value = route.params.projectId;
  return typeof value === "string" && value ? value : null;
});
const productNavigation = computed(() => buildProductNavigation(projectId.value));

function navigate(name: string) {
  void router.push({ name });
}

function startCreate() {
  void router.push({ name: "projects", query: { create: "1" } });
}

function navigateProductItem(item: ProductNavigationItem) {
  if (item.disabled || !item.routeName) return;
  void router.push({
    name: item.routeName,
    params: item.requiresProject && projectId.value ? { projectId: projectId.value } : {},
  });
}
</script>

<template>
  <div class="app-shell">
    <header class="app-commandbar">
      <div class="brand">
        <span class="brand-mark">AI</span>
        <div>
          <strong>短剧片场</strong>
          <small>AI Drama Studio</small>
        </div>
      </div>

      <div class="app-commandbar__context">
        <span>{{ hasProjectContext ? "当前项目工作区" : "当前工作区" }}</span>
        <strong>{{ activeLabel }}</strong>
      </div>

      <div class="app-commandbar__actions">
        <button class="service-state" type="button" @click="navigate('status')">
          <span aria-hidden="true" />
          本地服务
        </button>
        <UiButton size="sm" @click="startCreate">新建</UiButton>
      </div>
    </header>

    <div class="app-workspace-shell" :class="{ 'app-workspace-shell--context': hasProjectContext }">
      <aside class="app-rail">
        <nav aria-label="应用导航">
          <button
            v-for="item in productNavigation.main"
            :key="item.key"
            type="button"
            :disabled="item.disabled"
            :class="{
              active: isProductNavigationItemActive(item, activeRoute),
            }"
            :title="item.hint ? `${item.label}：${item.hint}` : item.label"
            @click="navigateProductItem(item)"
          >
            <span aria-hidden="true">{{ item.mark }}</span>
            <small>{{ item.label }}</small>
            <em v-if="item.hint">{{ item.hint }}</em>
          </button>
          <button
            class="app-rail__account"
            type="button"
            disabled
            :title="`${productNavigation.account.label}：${productNavigation.account.hint}`"
          >
            <span aria-hidden="true">{{ productNavigation.account.mark }}</span>
            <small>{{ productNavigation.account.label }}</small>
            <em>{{ productNavigation.account.hint }}</em>
          </button>
        </nav>
      </aside>

      <ProjectContextRail v-if="hasProjectContext" />

      <main class="app-main">
        <RouterView />
      </main>
    </div>
  </div>
</template>
