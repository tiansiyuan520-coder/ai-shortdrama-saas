<script setup lang="ts">
import { computed, ref, watch } from "vue";
import { useRoute, useRouter } from "vue-router";

import { UiButton, UiStatusBadge } from "../../../design-system";
import { studioApi } from "../api";
import { errorMessage } from "../format";
import type { Project, StudioAsset } from "../types";
import { PROJECT_STATUS_LABELS, PROJECT_TYPE_LABELS } from "../types";

const route = useRoute();
const router = useRouter();
const projectId = computed(() => String(route.params.projectId ?? ""));
const project = ref<Project | null>(null);
const assets = ref<StudioAsset[]>([]);
const loading = ref(false);
const error = ref("");
let requestSequence = 0;

async function loadContext() {
  const currentId = projectId.value;
  if (!currentId) {
    project.value = null;
    assets.value = [];
    error.value = "";
    return;
  }
  const sequence = ++requestSequence;
  loading.value = true;
  error.value = "";
  try {
    const [projectData, characterData, sceneData, propData] = await Promise.all([
      studioApi.getProject(currentId),
      studioApi.listAssets(currentId, "character"),
      studioApi.listAssets(currentId, "scene"),
      studioApi.listAssets(currentId, "prop"),
    ]);
    if (sequence !== requestSequence) return;
    project.value = projectData;
    assets.value = [...characterData.items, ...sceneData.items, ...propData.items];
  } catch (cause) {
    if (sequence !== requestSequence) return;
    error.value = errorMessage(cause);
  } finally {
    if (sequence === requestSequence) loading.value = false;
  }
}

function statusTone(status: Project["status"]) {
  if (status === "completed") return "success";
  if (status === "in_production") return "info";
  if (status === "planning") return "warning";
  return "neutral";
}

function openProject() {
  if (!projectId.value) return;
  void router.push({ name: "project-detail", params: { projectId: projectId.value } });
}

watch(projectId, loadContext, { immediate: true });
</script>

<template>
  <aside v-if="projectId" class="project-context-rail" aria-label="项目制作上下文">
    <div class="project-context-rail__heading">
      <p>PROJECT / CONTEXT</p>
      <span>制作上下文</span>
    </div>

    <template v-if="loading">
      <div class="context-loading" role="status" aria-live="polite">
        <span class="context-loading__dot" aria-hidden="true">…</span>
        正在读取项目
      </div>
    </template>

    <p v-else-if="error" class="context-error">{{ error }}</p>

    <template v-else-if="project">
      <UiStatusBadge
        :tone="statusTone(project.status)"
        :label="PROJECT_STATUS_LABELS[project.status]"
      />
      <h2>{{ project.name }}</h2>
      <p class="context-meta">
        {{ PROJECT_TYPE_LABELS[project.project_type] }} · {{ project.planned_episode_count }} 集
      </p>

      <div class="context-stat">
        <span>资产</span>
        <strong>{{ assets.length }}</strong>
      </div>
      <div class="context-stat">
        <span>角色</span>
        <strong>{{ assets.filter((item) => item.asset_type === "character").length }}</strong>
      </div>
      <div class="context-stat">
        <span>场景 / 道具</span>
        <strong>{{ assets.filter((item) => item.asset_type !== "character").length }}</strong>
      </div>

      <section class="context-risk">
        <span>RISK</span>
        <strong>制作依赖检查</strong>
        <p>项目任务页展示真实依赖、blocker、失败和取消事件；不展示模拟进度或虚拟成本。</p>
        <RouterLink
          class="context-link"
          :to="{ name: 'project-production-tasks', params: { projectId } }"
        >
          检查制作任务 →
        </RouterLink>
      </section>

      <div class="context-actions">
        <UiButton variant="ghost" size="sm" @click="openProject"> 打开项目概览 </UiButton>
      </div>
    </template>
  </aside>
</template>
