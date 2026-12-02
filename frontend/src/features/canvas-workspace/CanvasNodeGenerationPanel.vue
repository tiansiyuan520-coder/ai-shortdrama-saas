<script setup lang="ts">
import { computed, ref } from "vue";

import { UiAlert, UiButton } from "../../design-system";
import ContextImageGenerationPanel from "../context-image-generation/components/ContextImageGenerationPanel.vue";
import type { ContextImageTargetContext } from "../context-image-generation/model";
import type { ContextImageTargetType } from "../context-image-generation/types";
import ContextVideoGenerationPanel from "../context-video-generation/components/ContextVideoGenerationPanel.vue";
import type { ContextVideoTargetContext } from "../context-video-generation/model";
import type { ContextVideoTargetType } from "../context-video-generation/types";
import { errorMessage } from "../studio/format";
import type { MediaAsset, StudioAsset } from "../studio/types";
import { workflowApi } from "../workflows/api";
import type {
  CanvasBusinessProjection,
  WorkflowGenerationReferenceSyncResult,
  WorkflowNode,
} from "../workflows/types";

const props = defineProps<{
  projectId: string;
  workflowId: string;
  node: WorkflowNode;
  projectMedia: MediaAsset[];
  disabled?: boolean;
}>();

const emit = defineEmits<{
  "canvas-updated": [nodeId: string | null];
  "source-object": [route: string];
}>();

const activeMode = ref<"IMAGE" | "VIDEO">("IMAGE");
const syncing = ref(false);
const syncError = ref("");
const lastSyncNodeId = ref<string | null>(null);
let pendingSyncKey = "";
let completedSyncKey = "";

const projection = computed<CanvasBusinessProjection | null>(
  () => props.node.business_projection ?? null,
);
const supportsImage = computed(
  () =>
    projection.value !== null &&
    ["ASSET", "SCENE", "SHOT", "STORYBOARD"].includes(projection.value.target_type),
);
const supportsVideo = computed(
  () => projection.value !== null && ["SHOT", "STORYBOARD"].includes(projection.value.target_type),
);
const sourceError = computed(() => {
  if (!projection.value) return "节点没有服务端业务投影，生成入口保持关闭。";
  if (!projection.value.target_id) return "节点缺少真实业务对象 ID，生成入口保持关闭。";
  if (!projection.value.version_id) {
    return "节点没有可用 current version，请先在对应业务对象中保存正式版本。";
  }
  return null;
});

const assetType = computed<StudioAsset["asset_type"] | undefined>(() => {
  const kind = props.node.business_ref?.kind;
  return kind === "character" || kind === "scene" || kind === "prop" ? kind : undefined;
});

const imageTarget = computed<ContextImageTargetContext | null>(() => {
  const item = projection.value;
  if (!item || !supportsImage.value) return null;
  return {
    targetType: item.target_type as ContextImageTargetType,
    targetId: item.target_id,
    targetVersionId: item.version_id,
    targetLabel: `${item.business_type_label} · ${item.name}`,
    versionLabel: item.version_label ?? "缺少当前版本",
    assetType: assetType.value,
    missingReason: sourceError.value,
  };
});

const videoTarget = computed<ContextVideoTargetContext | null>(() => {
  const item = projection.value;
  if (!item || !supportsVideo.value) return null;
  return {
    targetType: item.target_type as ContextVideoTargetType,
    targetId: item.target_id,
    targetVersionId: item.version_id,
    targetLabel: `${item.business_type_label} · ${item.name}`,
    versionLabel: item.version_label ?? "缺少当前版本",
    missingReason: sourceError.value,
  };
});

function errorText(cause: unknown): string {
  return errorMessage(cause);
}

async function syncReferences(jobIds: string[], snapshotKey: string) {
  if (!jobIds.length || !projection.value || sourceError.value) return;
  const key = `${props.workflowId}:${props.node.id}:${snapshotKey}`;
  const hadCompletedSnapshot = completedSyncKey !== "";
  if (completedSyncKey === key || pendingSyncKey === key || syncing.value) return;
  pendingSyncKey = key;
  syncing.value = true;
  syncError.value = "";
  try {
    const result: WorkflowGenerationReferenceSyncResult =
      await workflowApi.syncGenerationReferences(props.projectId, props.workflowId, {
        source_node_id: props.node.id,
        job_ids: jobIds.slice(0, 8),
      });
    const locate =
      result.items.find((item) => item.reference_kind === "media")?.node_id ??
      result.items.find((item) => item.reference_kind === "task")?.node_id ??
      null;
    if (result.changed && locate) {
      lastSyncNodeId.value = locate;
      emit("canvas-updated", locate);
    } else if (hadCompletedSnapshot && locate) {
      emit("canvas-updated", null);
    }
  } catch (cause) {
    syncError.value = errorText(cause);
  } finally {
    if (!syncError.value) completedSyncKey = key;
    syncing.value = false;
    pendingSyncKey = "";
  }
}

function onJobsUpdated(jobs: Array<{ id: string; outputs?: unknown[]; status?: string }>) {
  const visible = jobs
    .filter(
      (job) =>
        (job.outputs?.length ?? 0) > 0 ||
        !["FAILED", "CANCELLED", "TIMED_OUT"].includes(job.status ?? ""),
    )
    .slice(0, 8);
  if (visible.length) {
    const snapshotKey = visible
      .map((job) => {
        const outputs = job.outputs ?? [];
        const outputIds = outputs
          .map((output) =>
            typeof output === "object" && output && "id" in output ? String(output.id) : "",
          )
          .filter(Boolean)
          .join(".");
        return `${job.id}:${job.status ?? ""}:${outputIds}`;
      })
      .join(",");
    void syncReferences(
      visible.map((job) => job.id),
      snapshotKey,
    );
  }
}

function onAdopted() {
  emit("canvas-updated", lastSyncNodeId.value);
}
</script>

<template>
  <section class="canvas-generation-panel" data-testid="canvas-node-generation-panel">
    <div class="canvas-generation-panel__head">
      <div>
        <h4>生成</h4>
        <span>来源：{{ projection?.name }} {{ projection?.version_label }}</span>
      </div>
      <span v-if="syncing" class="canvas-generation-panel__sync">正在同步画布引用…</span>
    </div>

    <UiAlert v-if="sourceError" tone="warning" title="生成入口已关闭" :message="sourceError" />
    <UiAlert v-if="syncError" tone="error" title="候选回流画布失败" :message="syncError" />

    <div v-if="supportsVideo" class="canvas-generation-panel__modes" role="tablist">
      <UiButton
        size="sm"
        :variant="activeMode === 'IMAGE' ? 'primary' : 'secondary'"
        @click="activeMode = 'IMAGE'"
      >
        图片生成
      </UiButton>
      <UiButton
        size="sm"
        :variant="activeMode === 'VIDEO' ? 'primary' : 'secondary'"
        @click="activeMode = 'VIDEO'"
      >
        视频生成
      </UiButton>
    </div>

    <ContextImageGenerationPanel
      v-if="activeMode === 'IMAGE' && imageTarget"
      :project-id="projectId"
      :target="imageTarget"
      :project-media="projectMedia"
      :disabled="disabled || Boolean(sourceError)"
      require-confirmation
      embedded
      @jobs-updated="onJobsUpdated"
      @adopted="onAdopted"
    />
    <ContextVideoGenerationPanel
      v-else-if="activeMode === 'VIDEO' && videoTarget"
      :project-id="projectId"
      :target="videoTarget"
      :project-media="projectMedia"
      :disabled="disabled || Boolean(sourceError)"
      require-confirmation
      embedded
      @jobs-updated="onJobsUpdated"
      @adopted="onAdopted"
    />
  </section>
</template>

<style scoped>
.canvas-generation-panel {
  display: grid;
  grid-template-columns: minmax(0, 1fr);
  gap: 10px;
  min-width: 0;
  width: 100%;
  max-width: 100%;
}

.canvas-generation-panel__head {
  display: flex;
  align-items: flex-start;
  justify-content: space-between;
  gap: 8px;
  padding: 10px;
  border: 1px solid var(--color-border-strong);
  border-radius: 10px;
  background: var(--color-surface-raised);
  min-width: 0;
  max-width: 100%;
  box-sizing: border-box;
}

.canvas-generation-panel__head h4 {
  margin: 0 0 2px;
  color: var(--color-text-primary);
  font-size: 14px;
}

.canvas-generation-panel__head > div > span {
  color: var(--color-text-secondary);
  font-size: 10px;
}

.canvas-generation-panel__sync {
  color: var(--color-text-secondary);
  font-size: 10px;
}

.canvas-generation-panel__modes {
  display: flex;
  flex-wrap: wrap;
  gap: 6px;
  min-width: 0;
  max-width: 100%;
}

.canvas-generation-panel :deep(.context-image-panel),
.canvas-generation-panel :deep(.context-video-panel) {
  margin-top: 0;
  padding: 10px;
  width: 100%;
  min-width: 0;
  max-width: 100%;
}

.canvas-generation-panel :deep(.advanced-grid),
.canvas-generation-panel :deep(.video-advanced-grid),
.canvas-generation-panel :deep(.reference-picker-row),
.canvas-generation-panel :deep(.candidate-actions),
.canvas-generation-panel :deep(.video-output-actions) {
  grid-template-columns: minmax(0, 1fr);
}

.canvas-generation-panel :deep(img),
.canvas-generation-panel :deep(video) {
  max-width: 100%;
}
</style>
