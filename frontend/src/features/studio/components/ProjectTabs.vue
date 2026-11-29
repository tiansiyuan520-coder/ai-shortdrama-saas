<script setup lang="ts">
import { computed } from "vue";
import { useRoute } from "vue-router";

const props = defineProps<{ projectId: string }>();
const route = useRoute();

const tabs = computed(() => [
  { label: "概览", route: "project-detail", exact: true },
  { label: "剧本", route: "project-scripts", exact: false },
  { label: "分集", route: "project-episodes", exact: false },
  { label: "角色", route: "project-characters", exact: false },
  { label: "场景", route: "project-scenes", exact: false },
  { label: "道具", route: "project-props", exact: false },
  { label: "素材", route: "project-media", exact: false },
  {
    label: "工作流",
    route: "project-workflows",
    exact: false,
    matches: ["project-workflows", "project-workflow-editor"],
  },
  {
    label: "助手",
    route: "project-agent",
    exact: false,
    matches: ["project-agent", "project-agent-admin"],
  },
]);

const activeRoute = computed(() => String(route.name ?? ""));
</script>

<template>
  <nav class="project-tabs" aria-label="项目工作区">
    <RouterLink
      v-for="tab in tabs"
      :key="tab.route"
      :to="{ name: tab.route, params: { projectId: props.projectId } }"
      :class="{
        active: tab.matches ? tab.matches.includes(activeRoute) : activeRoute === tab.route,
      }"
    >
      {{ tab.label }}
    </RouterLink>
  </nav>
</template>
