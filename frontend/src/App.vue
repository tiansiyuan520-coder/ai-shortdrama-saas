<script setup lang="ts">
import { computed, watch } from "vue";
import { useRoute, useRouter } from "vue-router";

import { UiButton } from "./design-system";
import ProjectContextRail from "./features/studio/components/ProjectContextRail.vue";
import {
  buildProductNavigation,
  isProductNavigationItemActive,
  type ProductNavigationItem,
} from "./navigation/productNavigation";
import { resolveProjectWorkspaceGroup } from "./navigation/projectNavigation";
import { workspaceModeForRoute, workingObjectUpdate } from "./features/studio/projectWorkspace";
import { WORKSPACE_MODE_LABELS, type ProjectWorkspaceStateUpdate } from "./features/studio/types";
import { useProjectWorkspaceStore } from "./stores/projectWorkspace";

const route = useRoute();
const router = useRouter();
const activeRoute = computed(() => String(route.name ?? ""));
const activeWorkspaceGroup = computed(() => resolveProjectWorkspaceGroup(activeRoute.value));
const activeLabel = computed(() =>
  typeof route.meta.title === "string" ? route.meta.title : "项目工作台",
);
const hasProjectContext = computed(() => Boolean(route.params.projectId));
const projectId = computed(() => {
  const value = route.params.projectId;
  return typeof value === "string" && value ? value : null;
});
const productNavigation = computed(() => buildProductNavigation(projectId.value));
const workspaceStore = useProjectWorkspaceStore();
const compactContext = computed(
  () =>
    activeWorkspaceGroup.value?.key === "director" || activeWorkspaceGroup.value?.key === "canvas",
);
const showContextRail = computed(
  () => hasProjectContext.value && activeRoute.value !== "project-workbench",
);
const activeWorkspaceLabel = computed(
  () => activeWorkspaceGroup.value?.label ?? WORKSPACE_MODE_LABELS[workspaceStore.workspaceMode],
);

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

watch(
  [projectId, activeRoute, () => route.query, () => route.params],
  async () => {
    if (!projectId.value) {
      await workspaceStore.load("");
      return;
    }
    await workspaceStore.load(projectId.value);
    const mode = workspaceModeForRoute(activeRoute.value);
    const objectUpdate = workingObjectUpdate(route);
    const patch: ProjectWorkspaceStateUpdate = { ...objectUpdate };
    if (mode && mode !== "OVERVIEW") patch.workspace_mode = mode;
    if (Object.keys(patch).length) {
      await workspaceStore.update(patch);
    }
  },
  { immediate: true },
);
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
        <span>{{ hasProjectContext ? activeWorkspaceLabel : "当前工作区" }}</span>
        <strong>{{ activeLabel }}</strong>
      </div>

      <div class="app-commandbar__actions">
        <UiButton size="sm" @click="startCreate">开始创作</UiButton>
      </div>
    </header>

    <div
      class="app-workspace-shell"
      :class="{
        'app-workspace-shell--context': showContextRail,
        'app-workspace-shell--compact-context': showContextRail && compactContext,
      }"
    >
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

      <ProjectContextRail v-if="showContextRail" />

      <main class="app-main">
        <RouterView />
      </main>
    </div>
  </div>
</template>
