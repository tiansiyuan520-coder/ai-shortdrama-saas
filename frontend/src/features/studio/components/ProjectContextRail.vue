<script setup lang="ts">
import { computed, ref, watch } from "vue";
import { useRoute, useRouter } from "vue-router";

import { UiButton, UiStatusBadge } from "../../../design-system";
import {
  resolveProjectWorkspaceChild,
  resolveProjectWorkspaceGroup,
} from "../../../navigation/projectNavigation";
import { useProjectWorkspaceStore } from "../../../stores/projectWorkspace";
import { studioApi } from "../api";
import { errorMessage } from "../format";
import type { Episode, Project, StudioAsset } from "../types";
import { PRODUCTION_TYPE_LABELS, PROJECT_STATUS_LABELS, WORKSPACE_MODE_LABELS } from "../types";

const route = useRoute();
const router = useRouter();
const workspaceStore = useProjectWorkspaceStore();
const projectId = computed(() => String(route.params.projectId ?? ""));
const activeGroup = computed(() => resolveProjectWorkspaceGroup(String(route.name ?? "")));
const activeChild = computed(() =>
  resolveProjectWorkspaceChild(activeGroup.value, String(route.name ?? "")),
);
const project = ref<Project | null>(null);
const episodes = ref<Episode[]>([]);
const assets = ref<StudioAsset[]>([]);
const loading = ref(false);
const error = ref("");
let requestSequence = 0;

const currentEpisode = computed(
  () =>
    episodes.value.find((episode) => episode.id === workspaceStore.state?.current_episode_id) ??
    episodes.value[0] ??
    null,
);
const activeWorkspaceLabel = computed(
  () =>
    activeGroup.value?.label ??
    WORKSPACE_MODE_LABELS[workspaceStore.state?.workspace_mode ?? "STANDARD_WORKBENCH"],
);
const activeStageLabel = computed(
  () => activeChild.value?.label ?? (typeof route.meta.title === "string" ? route.meta.title : ""),
);

async function loadContext() {
  const currentId = projectId.value;
  if (!currentId) {
    project.value = null;
    episodes.value = [];
    assets.value = [];
    error.value = "";
    return;
  }
  const sequence = ++requestSequence;
  loading.value = true;
  error.value = "";
  try {
    await workspaceStore.load(currentId);
    const [projectData, episodeData, characterData, sceneData, propData] = await Promise.all([
      studioApi.getProject(currentId),
      studioApi.listEpisodes(currentId),
      studioApi.listAssets(currentId, "character"),
      studioApi.listAssets(currentId, "scene"),
      studioApi.listAssets(currentId, "prop"),
    ]);
    if (sequence !== requestSequence) return;
    project.value = projectData;
    episodes.value = episodeData.items;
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
      <p>当前作品</p>
      <span>{{ activeWorkspaceLabel }}</span>
    </div>

    <div v-if="loading && !project" class="context-loading" role="status" aria-live="polite">
      <span class="context-loading__dot" aria-hidden="true">…</span>
      正在读取项目
    </div>

    <p v-else-if="error" class="context-error">{{ error }}</p>

    <template v-else-if="project">
      <UiStatusBadge
        :tone="statusTone(project.status)"
        :label="PROJECT_STATUS_LABELS[project.status]"
      />
      <h2>{{ project.name }}</h2>
      <p class="context-type">
        {{
          project.production_type === "UNSPECIFIED"
            ? "作品类型待确认"
            : PRODUCTION_TYPE_LABELS[project.production_type]
        }}
      </p>

      <dl class="context-continuation">
        <div>
          <dt>当前工作空间</dt>
          <dd>{{ activeWorkspaceLabel }}</dd>
        </div>
        <div>
          <dt>当前阶段</dt>
          <dd>{{ activeStageLabel || "项目资料" }}</dd>
        </div>
        <div>
          <dt>当前分集</dt>
          <dd>
            {{
              currentEpisode
                ? `第 ${currentEpisode.episode_no} 集 · ${currentEpisode.title}`
                : "尚未创建分集"
            }}
          </dd>
        </div>
      </dl>

      <details class="context-secondary">
        <summary>更多项目信息</summary>
        <div class="context-summary-grid">
          <span>角色</span>
          <strong>{{ assets.filter((item) => item.asset_type === "character").length }}</strong>
          <span>场景</span>
          <strong>{{ assets.filter((item) => item.asset_type === "scene").length }}</strong>
          <span>道具</span>
          <strong>{{ assets.filter((item) => item.asset_type === "prop").length }}</strong>
        </div>
        <RouterLink
          class="context-link"
          :to="{ name: 'project-production-tasks', params: { projectId } }"
        >
          查看任务、阻塞与失败记录
        </RouterLink>
        <RouterLink
          class="context-link"
          :to="{ name: 'project-agent-admin', params: { projectId } }"
        >
          打开项目设置与诊断
        </RouterLink>
      </details>

      <div class="context-actions">
        <UiButton variant="ghost" size="sm" @click="openProject">返回继续创作</UiButton>
      </div>
    </template>
  </aside>
</template>

<style scoped>
.project-context-rail {
  position: sticky;
  top: 60px;
  display: grid;
  min-height: calc(100vh - 60px);
  align-content: start;
  gap: var(--space-sm);
  padding: var(--space-md);
  border-right: 1px solid var(--color-border-subtle);
  background: var(--color-bg-deep);
}

.project-context-rail__heading {
  display: flex;
  align-items: baseline;
  justify-content: space-between;
  gap: var(--space-sm);
}

.project-context-rail__heading p {
  margin: 0;
  color: var(--color-action-primary);
  font-family: var(--font-code);
  font-size: 0.65rem;
  font-weight: var(--weight-bold);
  letter-spacing: 0.08em;
}

.project-context-rail__heading span,
.context-type {
  overflow: hidden;
  color: var(--color-text-tertiary);
  font-size: var(--text-xs);
  text-overflow: ellipsis;
  white-space: nowrap;
}

.project-context-rail h2 {
  margin: 0;
  font-family: var(--font-editorial);
  font-size: var(--text-xl);
  letter-spacing: -0.03em;
}

.context-type {
  margin: 0;
}

.context-continuation {
  display: grid;
  gap: var(--space-xs);
  margin: var(--space-sm) 0 0;
}

.context-continuation div {
  display: grid;
  gap: 2px;
  padding: var(--space-sm) 0;
  border-bottom: 1px solid var(--color-divider);
}

.context-continuation dt {
  color: var(--color-text-tertiary);
  font-size: var(--text-xs);
}

.context-continuation dd {
  overflow: hidden;
  margin: 0;
  color: var(--color-text-secondary);
  font-size: var(--text-sm);
  text-overflow: ellipsis;
  white-space: nowrap;
}

.context-secondary {
  margin-top: var(--space-xs);
  padding: var(--space-sm);
  border: 1px solid var(--color-border-subtle);
  border-radius: var(--radius-md);
  color: var(--color-text-secondary);
  background: var(--color-surface-panel);
  font-size: var(--text-xs);
}

.context-secondary summary {
  cursor: pointer;
}

.context-summary-grid {
  display: grid;
  grid-template-columns: minmax(0, 1fr) auto;
  gap: var(--space-xs) var(--space-sm);
  margin-top: var(--space-sm);
}

.context-summary-grid strong {
  color: var(--color-text-primary);
  font-family: var(--font-code);
}

.context-link {
  display: block;
  margin-top: var(--space-sm);
  color: var(--color-action-primary);
  font-size: var(--text-xs);
  font-weight: var(--weight-semibold);
  text-decoration: none;
}

.context-loading,
.context-error {
  padding: var(--space-sm);
  border: 1px solid var(--color-border-subtle);
  border-radius: var(--radius-md);
  color: var(--color-text-secondary);
  background: var(--color-surface-panel);
  font-size: var(--text-xs);
}

.context-loading {
  display: flex;
  align-items: center;
  gap: var(--space-sm);
}

.context-loading__dot {
  color: var(--color-action-primary);
  font-family: var(--font-code);
}

.context-actions {
  margin-top: auto;
  padding-top: var(--space-md);
}

@media (max-width: 960px) {
  .project-context-rail {
    display: none;
  }
}
</style>
