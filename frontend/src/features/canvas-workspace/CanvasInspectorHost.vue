<script setup lang="ts">
import { computed, ref, watch } from "vue";

import type { NodeDefinition, WorkflowNode, WorkflowNodeConfig } from "../workflows/types";
import { BUSINESS_REF_LABELS } from "../workflows/types";

const props = defineProps<{
  node: WorkflowNode | null;
  config?: WorkflowNodeConfig | null;
  definition?: NodeDefinition;
}>();

const emit = defineEmits<{
  close: [];
  openObject: [route: string];
  rename: [name: string];
  focusName: [];
  updateText: [text: string];
  focusText: [];
}>();

const projection = computed(() => props.node?.business_projection ?? null);
const generationOpen = ref(false);
const canGenerate = computed(() =>
  Boolean(
    props.node &&
    projection.value &&
    ["ASSET", "SCENE", "SHOT", "STORYBOARD"].includes(projection.value.target_type),
  ),
);

watch(
  () => props.node?.id,
  () => {
    generationOpen.value = false;
  },
);

const businessTypeLabel = computed(() => {
  if (!props.node) return "";
  if (projection.value?.business_type_label) return projection.value.business_type_label;
  if (props.node.business_ref) {
    return BUSINESS_REF_LABELS[props.node.business_ref.kind] ?? "业务对象";
  }
  return props.definition?.name ?? "笔记";
});

const objectRoute = computed(
  () => props.node?.task_projection?.route ?? projection.value?.route ?? null,
);
</script>

<template>
  <aside
    v-if="node"
    class="canvas-inspector"
    :class="{ 'canvas-inspector--generation': generationOpen }"
    data-testid="canvas-inspector-host"
  >
    <div class="canvas-inspector__head">
      <div>
        <span class="canvas-inspector__eyebrow">{{ businessTypeLabel }}</span>
        <h3>{{ node.name }}</h3>
      </div>
      <button type="button" class="canvas-inspector__close" @click="emit('close')">关闭</button>
    </div>

    <div class="canvas-inspector__body">
      <img
        v-if="projection?.thumbnail_url"
        :src="projection.thumbnail_url"
        :alt="node.name"
        class="canvas-inspector__thumb"
      />

      <label class="inspector-field">
        <span>显示名称</span>
        <input
          :value="node.name"
          type="text"
          maxlength="160"
          @focus="emit('focusName')"
          @input="emit('rename', ($event.target as HTMLInputElement).value)"
        />
      </label>

      <div class="inspector-meta-grid">
        <div>
          <small>业务类型</small>
          <strong>{{ businessTypeLabel }}</strong>
        </div>
        <div v-if="projection?.version_label">
          <small>当前版本</small>
          <strong>{{ projection.version_label }}</strong>
        </div>
        <div v-if="projection?.status">
          <small>状态</small>
          <strong>{{ projection.status }}</strong>
        </div>
        <div>
          <small>可用输出</small>
          <strong>{{ projection?.output_count ?? 0 }}</strong>
        </div>
      </div>

      <div v-if="node.generation_source" class="inspector-generation-source">
        <small>生成来源</small>
        <strong>{{ node.generation_source.relation_label }}</strong>
      </div>

      <button
        v-if="objectRoute"
        type="button"
        class="inspector-open-btn"
        @click="emit('openObject', objectRoute)"
      >
        打开对应业务对象 →
      </button>

      <button
        v-if="canGenerate"
        type="button"
        class="inspector-generate-btn"
        data-testid="canvas-node-generation-entry"
        @click="generationOpen = !generationOpen"
      >
        {{ generationOpen ? "收起生成面板" : "生成图片 / 视频" }}
      </button>

      <slot v-if="generationOpen" name="generation" />

      <label v-if="node.node_type_id === 'data.text' && config" class="inspector-field">
        <span>笔记正文</span>
        <textarea
          :value="config.text_content"
          rows="5"
          @focus="emit('focusText')"
          @input="emit('updateText', ($event.target as HTMLTextAreaElement).value)"
        />
      </label>

      <!-- Engineering / technical details collapsed by default -->
      <details class="inspector-tech-details" data-testid="canvas-inspector-tech-details">
        <summary>技术参数 / 专业编辑（默认折叠）</summary>
        <dl class="inspector-tech-dl">
          <dt>节点标识</dt>
          <dd>{{ node.id }}</dd>
          <dt>节点类型</dt>
          <dd>{{ node.node_type_id }} v{{ node.node_type_version }}</dd>
          <dt>画布坐标</dt>
          <dd>x: {{ Math.round(node.position.x) }}, y: {{ Math.round(node.position.y) }}</dd>
          <template v-if="node.business_ref">
            <dt>引用 ID</dt>
            <dd>{{ node.business_ref.kind }} / {{ node.business_ref.id }}</dd>
          </template>
        </dl>
        <slot name="technical" />
      </details>
    </div>
  </aside>
</template>

<style scoped>
.canvas-inspector {
  width: 300px;
  min-width: 0;
  max-width: 100%;
  flex-shrink: 0;
  background: var(--color-surface-panel);
  border-left: 1px solid var(--color-border-strong);
  display: flex;
  flex-direction: column;
  z-index: 12;
  box-sizing: border-box;
  overflow-x: hidden;
  overflow-y: auto;
}

.canvas-inspector--generation {
  width: min(440px, 92vw);
}

.canvas-inspector__head {
  min-width: 0;
  max-width: 100%;
  box-sizing: border-box;
  padding: 12px 14px;
  border-bottom: 1px solid var(--color-border-strong);
  display: flex;
  align-items: flex-start;
  justify-content: space-between;
  gap: 8px;
}

.canvas-inspector__eyebrow {
  font-size: 11px;
  color: var(--color-info-text);
  font-weight: 600;
}

.canvas-inspector__head h3 {
  margin: 2px 0 0;
  font-size: 15px;
  color: var(--color-text-primary);
}

.canvas-inspector__close {
  border: 1px solid var(--color-border-strong);
  background: var(--color-surface-raised);
  color: var(--color-text-primary);
  border-radius: 6px;
  padding: 4px 8px;
  font-size: 12px;
  cursor: pointer;
}

.canvas-inspector__body {
  min-width: 0;
  max-width: 100%;
  box-sizing: border-box;
  padding: 12px 14px;
  display: flex;
  flex-direction: column;
  gap: 12px;
}

.canvas-inspector__thumb {
  width: 100%;
  height: 120px;
  object-fit: cover;
  border-radius: 10px;
  border: 1px solid var(--color-border-strong);
}

.inspector-field {
  display: flex;
  flex-direction: column;
  gap: 4px;
  font-size: 12px;
  color: var(--color-text-secondary);
}

.inspector-field input,
.inspector-field textarea {
  border: 1px solid var(--color-border-strong);
  border-radius: 8px;
  padding: 6px 8px;
  font-size: 13px;
  color: var(--color-text-primary);
  background: var(--color-surface-editor);
}

.inspector-meta-grid {
  display: grid;
  grid-template-columns: repeat(2, minmax(0, 1fr));
  gap: 8px;
  background: var(--color-surface-raised);
  border: 1px solid var(--color-border-strong);
  border-radius: 10px;
  padding: 10px;
}

.inspector-meta-grid small {
  display: block;
  font-size: 11px;
  color: var(--color-text-secondary);
}

.inspector-meta-grid strong {
  font-size: 12px;
  color: var(--color-text-primary);
}

.inspector-open-btn {
  border: 1px solid var(--color-border-strong);
  background: var(--color-action-soft);
  color: var(--color-text-primary);
  border-radius: 8px;
  padding: 8px 12px;
  font-size: 12px;
  font-weight: 600;
  cursor: pointer;
}

.inspector-generation-source {
  padding: 8px 10px;
  border-left: 3px solid var(--color-info-border);
  border-radius: 6px;
  background: var(--color-info-background);
}

.inspector-generation-source small {
  display: block;
  color: var(--color-info-text);
  font-size: 10px;
}

.inspector-generation-source strong {
  color: var(--color-text-primary);
  font-size: 12px;
  overflow-wrap: anywhere;
}

.inspector-generate-btn {
  border: 1px solid var(--color-action-primary);
  background: var(--color-action-primary);
  color: var(--color-text-on-accent);
  border-radius: 8px;
  padding: 9px 12px;
  font-size: 12px;
  font-weight: 700;
  cursor: pointer;
}

.inspector-tech-details {
  border-top: 1px solid var(--color-border-strong);
  padding-top: 10px;
  font-size: 12px;
  color: var(--color-text-secondary);
}

.inspector-tech-details summary {
  cursor: pointer;
  font-weight: 600;
}

.inspector-tech-dl {
  margin: 8px 0 0;
  display: grid;
  grid-template-columns: 72px 1fr;
  gap: 4px 8px;
  font-size: 11px;
}

.inspector-tech-dl dt {
  color: var(--color-text-secondary);
}

.inspector-tech-dl dd {
  margin: 0;
  word-break: break-all;
  color: var(--color-text-primary);
}
</style>
