<script setup lang="ts">
import { computed } from "vue";
import { useRoute } from "vue-router";

import {
  PROJECT_WORKSPACE_GROUPS,
  resolveProjectWorkspaceChild,
  resolveProjectWorkspaceGroup,
} from "../../../navigation/projectNavigation";

const props = defineProps<{ projectId: string }>();
const route = useRoute();
const activeRoute = computed(() => String(route.name ?? ""));
const activeGroup = computed(() => resolveProjectWorkspaceGroup(activeRoute.value));
const activeChild = computed(() =>
  resolveProjectWorkspaceChild(activeGroup.value, activeRoute.value),
);
</script>

<template>
  <div class="project-workspace-navigation">
    <nav class="project-workspace-navigation__primary" aria-label="项目一级导航">
      <RouterLink
        v-for="group in PROJECT_WORKSPACE_GROUPS"
        :key="group.key"
        :to="{ name: group.routeName, params: { projectId: props.projectId } }"
        :class="{ active: activeGroup?.key === group.key }"
        :aria-current="activeGroup?.key === group.key ? 'page' : undefined"
      >
        {{ group.label }}
      </RouterLink>
    </nav>

    <nav
      v-if="activeGroup?.children.length"
      class="project-workspace-navigation__secondary"
      :aria-label="`${activeGroup.label}子项`"
    >
      <RouterLink
        v-for="child in activeGroup.children"
        :key="child.label"
        :to="{ name: child.routeName, params: { projectId: props.projectId } }"
        :class="{ active: activeChild?.label === child.label }"
        :aria-current="activeChild?.label === child.label ? 'page' : undefined"
      >
        {{ child.label }}
      </RouterLink>
    </nav>
  </div>
</template>

<style scoped>
.project-workspace-navigation {
  display: grid;
  min-width: 0;
  margin-left: auto;
  justify-items: end;
  gap: 6px;
}

.project-workspace-navigation__primary,
.project-workspace-navigation__secondary {
  display: flex;
  max-width: 100%;
  gap: 2px;
  overflow-x: auto;
  scrollbar-width: none;
}

.project-workspace-navigation__primary::-webkit-scrollbar,
.project-workspace-navigation__secondary::-webkit-scrollbar {
  display: none;
}

.project-workspace-navigation__primary a,
.project-workspace-navigation__secondary a {
  min-height: var(--control-sm);
  display: inline-flex;
  align-items: center;
  border: 1px solid transparent;
  color: var(--color-text-secondary);
  text-decoration: none;
  white-space: nowrap;
}

.project-workspace-navigation__primary a {
  padding: 0 var(--space-md);
  border-radius: var(--radius-full);
  font-size: var(--text-sm);
  font-weight: var(--weight-semibold);
}

.project-workspace-navigation__primary a:hover,
.project-workspace-navigation__primary a.active {
  border-color: var(--color-border-subtle);
  color: var(--color-text-primary);
  background: var(--color-surface-raised);
}

.project-workspace-navigation__primary a.active {
  border-color: var(--color-action-soft-strong);
  color: var(--color-action-primary-hover);
  background: var(--color-action-soft);
}

.project-workspace-navigation__secondary a {
  padding: 0 10px;
  border-radius: var(--radius-sm);
  font-size: var(--text-xs);
}

.project-workspace-navigation__secondary a:hover,
.project-workspace-navigation__secondary a.active {
  border-color: var(--color-border-subtle);
  color: var(--color-text-primary);
  background: var(--color-bg-deep);
}

.project-workspace-navigation__secondary a.active {
  color: var(--color-action-primary);
}

@media (max-width: 900px) {
  .project-workspace-navigation {
    width: 100%;
    justify-items: stretch;
  }

  .project-workspace-navigation__primary,
  .project-workspace-navigation__secondary {
    justify-content: flex-start;
  }
}
</style>
