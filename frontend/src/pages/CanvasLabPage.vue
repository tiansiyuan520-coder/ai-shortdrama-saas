<script setup lang="ts">
import "@xyflow/vue/style.css";
import {
  addEdge,
  Background,
  Controls,
  Handle,
  MarkerType,
  MiniMap,
  Position,
  VueFlow,
  type Connection,
  type Edge,
  type Node,
  type NodeMouseEvent,
} from "@xyflow/vue";
import { computed, ref } from "vue";

import { UiButton } from "../design-system";

type LabNodeData = {
  label: string;
  kind: "source" | "business" | "task";
  refId: string;
};

type LabNode = Node<LabNodeData, "lab">;

const nodes = ref<LabNode[]>([
  {
    id: "source-1",
    type: "lab",
    position: { x: 80, y: 120 },
    data: {
      label: "小说源文",
      kind: "source",
      refId: "source-demo-1",
    },
  },
  {
    id: "script-1",
    type: "lab",
    position: { x: 400, y: 120 },
    data: {
      label: "剧本版本",
      kind: "business",
      refId: "script-demo-1",
    },
  },
]);

const edges = ref<Edge[]>([
  {
    id: "source-1-script-1",
    source: "source-1",
    target: "script-1",
    label: "SOURCE_REF",
    markerEnd: { type: MarkerType.ArrowClosed },
  },
]);

const nodeSequence = ref(2);
const snapGrid: [number, number] = [16, 16];
const selectedNodeId = ref<string | null>("script-1");

const selectedNode = computed(() => nodes.value.find((node) => node.id === selectedNodeId.value));

function onConnect(connection: Connection) {
  edges.value = addEdge(
    {
      ...connection,
      markerEnd: { type: MarkerType.ArrowClosed },
      label: "REF",
    },
    edges.value,
  );
}

function addDemoNode() {
  nodeSequence.value += 1;
  const index = nodeSequence.value;
  const newNode: LabNode = {
    id: `task-${index}`,
    type: "lab",
    position: {
      x: 100 + (index % 3) * 330,
      y: 120 + Math.floor(index / 3) * 180,
    },
    data: {
      label: `任务节点 ${index}`,
      kind: "task",
      refId: `task-demo-${index}`,
    },
  };
  nodes.value = [...nodes.value, newNode];
  selectedNodeId.value = newNode.id;
}

function selectNode(event: NodeMouseEvent<LabNode>) {
  selectedNodeId.value = event.node.id;
}

function clearCanvas() {
  nodes.value = [];
  edges.value = [];
  selectedNodeId.value = null;
}
</script>

<template>
  <section class="page-heading">
    <div>
      <div class="eyebrow">Vue Flow 2.0.3 · MIT</div>
      <h1>画布最小验证</h1>
      <p>仅验证节点创建、拖拽、连线、缩放和平移，以及业务引用数据读取。这里不是正式业务画布。</p>
    </div>
    <div class="hero-actions">
      <UiButton @click="addDemoNode">添加节点</UiButton>
      <UiButton variant="secondary" @click="clearCanvas">清空验证画布</UiButton>
    </div>
  </section>

  <section class="canvas-lab-shell">
    <div class="canvas-toolbar">
      <span>拖动节点 · 拖动 Handle 连线 · 滚轮缩放 · 拖动画布平移</span>
      <strong>{{ nodes.length }} 节点 / {{ edges.length }} 边</strong>
    </div>

    <div class="flow-canvas">
      <VueFlow
        v-model:nodes="nodes"
        v-model:edges="edges"
        :default-viewport="{ x: 0, y: 0, zoom: 1 }"
        :min-zoom="0.25"
        :max-zoom="2.5"
        fit-view
        fit-view-on-init
        snap-to-grid
        :snap-grid="snapGrid"
        @connect="onConnect"
        @node-click="selectNode"
      >
        <Background :gap="16" variant="dots" />
        <Controls />
        <MiniMap pannable zoomable />

        <template #node-lab="{ id, data, selected }">
          <div class="lab-node" :class="{ selected }" :data-node-id="id">
            <Handle type="target" :position="Position.Left" />
            <span class="node-kind">{{ data.kind }}</span>
            <strong>{{ data.label }}</strong>
            <code>{{ data.refId }}</code>
            <Handle type="source" :position="Position.Right" />
          </div>
        </template>
      </VueFlow>
    </div>

    <aside class="node-inspector">
      <div>
        <p class="card-label">选中节点数据</p>
        <p class="inspector-hint">点击节点读取其业务引用，不把业务正文写入画布节点。</p>
      </div>
      <pre v-if="selectedNode">{{ JSON.stringify(selectedNode.data, null, 2) }}</pre>
      <span v-else>请选择节点</span>
    </aside>
  </section>
</template>
