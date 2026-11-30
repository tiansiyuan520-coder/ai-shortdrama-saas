<script setup lang="ts">
import "@xyflow/vue/style.css";
import {
  Background,
  Controls,
  Handle,
  MarkerType,
  MiniMap,
  Position,
  VueFlow,
  setupVueFlow,
  type Connection,
  type Edge,
  type EdgeMouseEvent,
  type Node,
  type NodeMouseEvent,
  type SelectionChangeEvent,
  type Viewport as FlowViewport,
} from "@xyflow/vue";
import { computed, nextTick, onBeforeUnmount, onMounted, reactive, ref, watch } from "vue";
import { useRoute, useRouter } from "vue-router";

import AppDialog from "../features/studio/components/AppDialog.vue";
import ProjectTabs from "../features/studio/components/ProjectTabs.vue";
import StatePanel from "../features/studio/components/StatePanel.vue";
import { studioApi } from "../features/studio/api";
import { errorMessage, formatDate } from "../features/studio/format";
import { tasksApi } from "../features/tasks/api";
import {
  ASSET_TYPE_LABELS,
  MEDIA_KIND_LABELS,
  type AssetType,
  type Project,
  type StudioAsset,
} from "../features/studio/types";
import { workflowApi } from "../features/workflows/api";
import {
  captureGraphState,
  cloneSelection,
  configInput,
  configurationBytes,
  createId,
  deepClone,
  definitionMap,
  edgeInput,
  isPortCompatible,
  localStructuralErrors,
  materializeClipboard,
  nodeInput,
} from "../features/workflows/graph";
import type {
  BusinessOption,
  JsonSchema,
  NodeCategory,
  NodeDefinition,
  Viewport,
  Workflow,
  WorkflowEdge,
  WorkflowIssue,
  WorkflowNode,
  WorkflowNodeConfig,
  WorkflowVersion,
} from "../features/workflows/types";
import { BUSINESS_REF_LABELS } from "../features/workflows/types";
import { ApiError } from "../shared/api/client";

type CanvasNodeData = {
  node: WorkflowNode;
  config: WorkflowNodeConfig;
  definition: NodeDefinition;
};
type CanvasNode = Node<CanvasNodeData, "workflow"> & { data: CanvasNodeData };
type CanvasEdgeData = { edge: WorkflowEdge };
type CanvasEdge = Edge<CanvasEdgeData> & { data: CanvasEdgeData };
type ContextMenu = {
  visible: boolean;
  x: number;
  y: number;
  nodeId: string | null;
  edgeId: string | null;
  flowX: number;
  flowY: number;
};

const route = useRoute();
const router = useRouter();
const projectId = computed(() => String(route.params.projectId ?? ""));
const workflowId = computed(() => String(route.params.workflowId ?? ""));

const flow = setupVueFlow<CanvasNode, CanvasEdge>({ id: "workflow-editor" });
const { addEdges, fitView, screenToFlowPosition, setViewport, viewport, zoomIn, zoomOut } = flow;

const loading = ref(true);
const loadError = ref("");
const workflow = ref<Workflow | null>(null);
const project = ref<Project | null>(null);
const flowNodes = ref<CanvasNode[]>([]);
const flowEdges = ref<CanvasEdge[]>([]);
const nodeCategories = ref<NodeCategory[]>([]);
const nodeDefinitions = ref<NodeDefinition[]>([]);
const definitions = computed(() => definitionMap(nodeDefinitions.value));
const categoriesById = computed(
  () => new Map(nodeCategories.value.map((category) => [category.id, category])),
);
const currentNode = computed(
  () => flowNodes.value.find((item) => item.id === selectedNodeId.value) ?? null,
);
const selectedDefinition = computed(() =>
  currentNode.value ? definitions.value.get(currentNode.value.data.node.node_type_id) : undefined,
);

const nodeSearch = ref("");
const expandedCategories = ref<Set<string>>(new Set());
const selectedNodeId = ref<string | null>(null);
const selectedNodeIds = ref<string[]>([]);
const selectedEdgeIds = ref<string[]>([]);
const businessOptions = ref<BusinessOption[]>([]);
const businessLoading = ref(false);

const dirty = ref(false);
const metadataDirty = ref(false);
const saving = ref(false);
const saveError = ref("");
const saveConflict = ref(false);
const lastSavedAt = ref<string | null>(null);
const baseRevision = ref(1);
const clientSequence = ref(0);
const currentViewport = ref<Viewport>({ x: 0, y: 0, zoom: 1 });
const hydrating = ref(false);
const changeVersion = ref(0);
const historyBack = ref<ReturnType<typeof captureGraphState>[]>([]);
const historyForward = ref<ReturnType<typeof captureGraphState>[]>([]);
const clipboard = ref<ReturnType<typeof cloneSelection> | null>(null);
const feedback = ref("");
const canvasHost = ref<HTMLElement | null>(null);
const contextMenu = reactive<ContextMenu>({
  visible: false,
  x: 0,
  y: 0,
  nodeId: null,
  edgeId: null,
  flowX: 0,
  flowY: 0,
});

const versionsOpen = ref(false);
const validationOpen = ref(false);
const versions = ref<WorkflowVersion[]>([]);
const versionSummary = ref("");
const restoreReason = ref("恢复历史版本");
const versionBusy = ref(false);
const validationIssues = ref<WorkflowIssue[]>([]);
const validationValid = ref(true);

let autoSaveTimer: number | undefined;
let saveQueue: Promise<unknown> = Promise.resolve();
let suppressViewportDirtyUntil = 0;

const zoomPercent = computed(() => Math.round(viewport.value.zoom * 100));
const saveStatus = computed(() => {
  if (loading.value) return "加载中";
  if (saveConflict.value) return "存在版本冲突";
  if (saveError.value) return "保存失败";
  if (saving.value) return "保存中…";
  if (dirty.value || metadataDirty.value) return "有未保存修改";
  return lastSavedAt.value ? "已保存" : "已载入";
});
const saveStatusClass = computed(() => ({
  "save-state--error": Boolean(saveError.value || saveConflict.value),
  "save-state--busy": saving.value,
  "save-state--dirty": dirty.value || metadataDirty.value,
}));
const visiblePaletteGroups = computed(() => {
  const needle = nodeSearch.value.trim().toLocaleLowerCase("zh-CN");
  const groups = new Map<string, NodeDefinition[]>();
  for (const definition of nodeDefinitions.value) {
    if (
      needle &&
      !definition.name.toLocaleLowerCase("zh-CN").includes(needle) &&
      !definition.description.toLocaleLowerCase("zh-CN").includes(needle) &&
      !definition.id.toLocaleLowerCase("en-US").includes(needle)
    ) {
      continue;
    }
    const list = groups.get(definition.category_id) ?? [];
    list.push(definition);
    groups.set(definition.category_id, list);
  }
  return [...groups.entries()].map(([categoryId, items]) => ({
    categoryId,
    name: categoriesById.value.get(categoryId)?.name ?? categoryId,
    items,
  }));
});
const selectedParameterProperties = computed(() => {
  const schema = selectedDefinition.value?.parameter_schema;
  return schema?.properties ? Object.entries(schema.properties) : [];
});
const selectedConfigBytes = computed(() => {
  const node = currentNode.value;
  return node ? configurationBytes(node.data.config) : 0;
});
const businessOptionsForSelected = computed(() => {
  const kind = selectedDefinition.value?.business_ref_kind;
  if (!kind) return [];
  return businessOptions.value.filter((item) => item.kind === kind);
});
const hasUnsavedChanges = computed(() => dirty.value || metadataDirty.value || saving.value);

function configForNode(node: WorkflowNode, existing?: WorkflowNodeConfig): WorkflowNodeConfig {
  return (
    existing ?? {
      node_id: node.id,
      workflow_id: workflow.value?.id ?? workflowId.value,
      parameters: {},
      input_config: {},
      output_config: {},
      text_content: "",
      schema_version: 1,
      config_revision: 1,
      created_at: new Date().toISOString(),
      updated_at: new Date().toISOString(),
    }
  );
}

function toFlowNodes(nodes: WorkflowNode[], configs: WorkflowNodeConfig[]): CanvasNode[] {
  const configMap = new Map(configs.map((item) => [item.node_id, item]));
  return nodes.map((node) => {
    const definition = definitions.value.get(node.node_type_id);
    if (!definition) {
      throw new Error(`节点类型 ${node.node_type_id} 未注册`);
    }
    return {
      id: node.id,
      type: "workflow",
      position: { ...node.position },
      width: node.width,
      data: {
        node: deepClone(node),
        config: deepClone(configForNode(node, configMap.get(node.id))),
        definition: deepClone(definition),
      },
    };
  });
}

function toFlowEdges(edges: WorkflowEdge[]): CanvasEdge[] {
  return edges.map((edge) => ({
    id: edge.id,
    type: "smoothstep",
    source: edge.source_node_id,
    target: edge.target_node_id,
    sourceHandle: edge.source_port_id,
    targetHandle: edge.target_port_id,
    label: edge.data_type,
    markerEnd: { type: MarkerType.ArrowClosed, width: 16, height: 16 },
    style: { strokeWidth: 1.6 },
    data: { edge: deepClone(edge) },
  }));
}

function currentGraphState() {
  const nodes: WorkflowNode[] = flowNodes.value.map((item) => ({
    ...item.data.node,
    position: { ...item.position },
    width: item.width ?? item.data.node.width,
    height: item.height ?? item.data.node.height,
  }));
  const configs = flowNodes.value.map((item) => deepClone(item.data.config));
  const edges: WorkflowEdge[] = flowEdges.value.map((item) => ({
    ...item.data.edge,
    source_node_id: item.source,
    target_node_id: item.target,
    source_port_id: item.sourceHandle ?? "",
    target_port_id: item.targetHandle ?? "",
  }));
  return { nodes, configs, edges };
}

function recordHistory() {
  if (hydrating.value) return;
  const state = currentGraphState();
  const snapshot = captureGraphState(state.nodes, state.configs, state.edges);
  historyBack.value.push(snapshot);
  if (historyBack.value.length > 100) historyBack.value.shift();
  historyForward.value = [];
}

async function applyState(state: ReturnType<typeof captureGraphState>) {
  hydrating.value = true;
  flowNodes.value = toFlowNodes(state.nodes, state.configs);
  flowEdges.value = [];
  selectedNodeId.value = null;
  selectedNodeIds.value = [];
  selectedEdgeIds.value = [];
  await nextTick();
  addEdges(toFlowEdges(state.edges));
  hydrating.value = false;
  markDirty();
}

async function undo() {
  const previous = historyBack.value.pop();
  if (!previous) return;
  const state = currentGraphState();
  historyForward.value.push(captureGraphState(state.nodes, state.configs, state.edges));
  await applyState(previous);
}

async function redo() {
  const next = historyForward.value.pop();
  if (!next) return;
  const state = currentGraphState();
  historyBack.value.push(captureGraphState(state.nodes, state.configs, state.edges));
  await applyState(next);
}

function markDirty() {
  if (hydrating.value) return;
  dirty.value = true;
  changeVersion.value += 1;
  saveError.value = "";
  saveConflict.value = false;
  scheduleAutoSave();
}

function scheduleAutoSave() {
  if (autoSaveTimer) window.clearTimeout(autoSaveTimer);
  autoSaveTimer = window.setTimeout(() => {
    void requestSave(false);
  }, 900);
}

function requestSave(force: boolean): Promise<boolean> {
  const operation = saveQueue.then(
    () => performSave(force),
    () => performSave(force),
  );
  saveQueue = operation.then(
    () => undefined,
    () => undefined,
  );
  return operation;
}

async function performSave(force: boolean): Promise<boolean> {
  if (loading.value || !workflow.value) return false;
  if (!force && !dirty.value && !metadataDirty.value) return true;
  if (autoSaveTimer) {
    window.clearTimeout(autoSaveTimer);
    autoSaveTimer = undefined;
  }
  const state = currentGraphState();
  const localErrors = localStructuralErrors(
    state.nodes,
    state.configs,
    state.edges,
    definitions.value,
  );
  if (localErrors.length) {
    saveError.value = localErrors[0] ?? "工作流校验失败";
    saveConflict.value = false;
    dirty.value = true;
    return false;
  }
  const versionAtStart = changeVersion.value;
  saving.value = true;
  saveError.value = "";
  saveConflict.value = false;
  try {
    if (metadataDirty.value && workflow.value) {
      workflow.value = await workflowApi.updateWorkflow(workflow.value.id, {
        name: workflow.value.name,
        description: workflow.value.description,
      });
      metadataDirty.value = false;
    }
    clientSequence.value += 1;
    const result = await workflowApi.saveCanvas(workflow.value.id, {
      base_revision: baseRevision.value,
      client_sequence: clientSequence.value,
      idempotency_key: createId(),
      viewport: { ...currentViewport.value },
      nodes: state.nodes.map(nodeInput),
      node_configs: state.configs.map(configInput),
      edges: state.edges.map(edgeInput),
    });
    baseRevision.value = result.revision;
    clientSequence.value = Math.max(clientSequence.value, result.client_sequence);
    workflow.value.revision = result.revision;
    workflow.value.node_count = result.node_count;
    workflow.value.edge_count = result.edge_count;
    workflow.value.updated_at = result.saved_at;
    lastSavedAt.value = result.saved_at;
    dirty.value = changeVersion.value !== versionAtStart;
    if (dirty.value) scheduleAutoSave();
    return true;
  } catch (cause) {
    dirty.value = true;
    saveError.value = errorMessage(cause);
    if (
      cause instanceof ApiError &&
      ["WORKFLOW_REVISION_CONFLICT", "STALE_CLIENT_SEQUENCE"].includes(cause.code)
    ) {
      saveConflict.value = true;
    }
    const issues = extractWorkflowIssues(cause);
    if (issues.length) validationIssues.value = issues;
    return false;
  } finally {
    saving.value = false;
  }
}

function extractWorkflowIssues(cause: unknown): WorkflowIssue[] {
  if (!(cause instanceof ApiError)) return [];
  const issues = cause.details.issues;
  if (!Array.isArray(issues)) return [];
  return issues.filter((item): item is WorkflowIssue => {
    return Boolean(item && typeof item === "object" && "message" in item);
  });
}

function updateWorkflowName(event: Event) {
  if (!workflow.value) return;
  workflow.value.name = (event.target as HTMLInputElement).value;
  metadataDirty.value = true;
  markDirty();
}

function openContextMenu(
  event: MouseEvent,
  nodeId: string | null,
  edgeId: string | null = null,
  flowPoint?: { x: number; y: number },
) {
  event.preventDefault();
  if (nodeId) {
    selectedNodeId.value = nodeId;
    if (!selectedNodeIds.value.includes(nodeId)) {
      selectedNodeIds.value = [nodeId];
    }
    for (const node of flowNodes.value) {
      node.selected = selectedNodeIds.value.includes(node.id);
    }
  }
  const point = flowPoint ?? screenToFlowPosition({ x: event.clientX, y: event.clientY });
  Object.assign(contextMenu, {
    visible: true,
    x: event.clientX,
    y: event.clientY,
    nodeId,
    edgeId,
    flowX: point.x,
    flowY: point.y,
  });
}

function closeContextMenu() {
  contextMenu.visible = false;
  contextMenu.nodeId = null;
  contextMenu.edgeId = null;
}

function eventPoint(event: MouseEvent | TouchEvent): { x: number; y: number } {
  if (event instanceof MouseEvent) {
    return { x: event.clientX, y: event.clientY };
  }
  const touch = event.touches[0] ?? event.changedTouches[0];
  return { x: touch?.clientX ?? 0, y: touch?.clientY ?? 0 };
}

function onNodeContextMenu(event: NodeMouseEvent<CanvasNode>) {
  const point = eventPoint(event.event);
  openContextMenu(
    new MouseEvent("contextmenu", { clientX: point.x, clientY: point.y }),
    event.node.id,
    null,
    { x: event.node.position.x, y: event.node.position.y },
  );
}

function onEdgeContextMenu(event: EdgeMouseEvent<CanvasEdge>) {
  const point = eventPoint(event.event);
  openContextMenu(
    new MouseEvent("contextmenu", { clientX: point.x, clientY: point.y }),
    null,
    event.edge.id,
  );
}

function onPaneContextMenu(event: MouseEvent) {
  openContextMenu(event, null);
}

function onNodeClick(event: NodeMouseEvent<CanvasNode>) {
  const pointer = event.event;
  const additive =
    pointer instanceof MouseEvent && (pointer.ctrlKey || pointer.metaKey || pointer.shiftKey);
  if (additive) {
    const next = new Set(selectedNodeIds.value);
    if (next.has(event.node.id)) next.delete(event.node.id);
    else next.add(event.node.id);
    selectedNodeIds.value = [...next];
    selectedNodeId.value = event.node.id;
  } else {
    selectedNodeIds.value = [event.node.id];
    selectedNodeId.value = event.node.id;
  }
  selectedEdgeIds.value = [];
  for (const node of flowNodes.value) {
    node.selected = selectedNodeIds.value.includes(node.id);
  }
  closeContextMenu();
}

function centerCanvasPoint() {
  const rect = canvasHost.value?.getBoundingClientRect();
  if (!rect) return { x: 0, y: 0 };
  return screenToFlowPosition({
    x: rect.left + rect.width / 2,
    y: rect.top + rect.height / 2,
  });
}

function addNode(definition: NodeDefinition, position?: { x: number; y: number }) {
  recordHistory();
  const point = position ?? centerCanvasPoint();
  const count = flowNodes.value.filter(
    (node) => node.data.node.node_type_id === definition.id,
  ).length;
  const now = new Date().toISOString();
  const node: WorkflowNode = {
    id: createId(),
    workflow_id: workflowId.value,
    node_type_id: definition.id,
    node_type_version: definition.version,
    name: `${definition.name}${count ? ` ${count + 1}` : ""}`,
    position: { x: point.x + count * 24, y: point.y + count * 18 },
    width: 270,
    height: Math.max(150, 110 + Math.max(definition.inputs.length, definition.outputs.length) * 28),
    z_index: flowNodes.value.length,
    parent_node_id: null,
    business_ref: null,
    task_projection: null,
    execution_status: "not_executable",
    revision: 1,
    created_at: now,
    updated_at: now,
  };
  const config = configForNode(node);
  config.parameters = deepClone(definition.default_parameters);
  flowNodes.value = [...flowNodes.value, toFlowNodes([node], [config])[0]!];
  selectedNodeId.value = node.id;
  selectedNodeIds.value = [node.id];
  closeContextMenu();
  markDirty();
  feedback.value = `已添加${definition.name}节点`;
}

function addDefinitionById(nodeTypeId: string, position?: { x: number; y: number }) {
  const definition = definitions.value.get(nodeTypeId);
  if (definition) addNode(definition, position);
}

function findNode(nodeId: string | null | undefined) {
  return nodeId ? flowNodes.value.find((item) => item.id === nodeId) : undefined;
}

function connectionIssue(connection: Connection): string | null {
  if (!connection.source || !connection.target) return "连接端点不完整";
  if (!connection.sourceHandle || !connection.targetHandle) return "请从端口连接";
  if (connection.source === connection.target) return "节点不能连接到自身";
  const sourceNode = findNode(connection.source);
  const targetNode = findNode(connection.target);
  if (!sourceNode || !targetNode) return "连接节点不存在";
  const sourcePort = sourceNode.data.definition.outputs.find(
    (port) => port.id === connection.sourceHandle,
  );
  const targetPort = targetNode.data.definition.inputs.find(
    (port) => port.id === connection.targetHandle,
  );
  if (!sourcePort || !targetPort) return "连接端口不存在";
  if (!isPortCompatible(sourcePort.data_type, targetPort.data_type)) {
    return `${sourcePort.data_type} 不能连接到 ${targetPort.data_type}`;
  }
  const duplicate = flowEdges.value.some(
    (item) =>
      item.source === connection.source &&
      item.target === connection.target &&
      item.sourceHandle === connection.sourceHandle &&
      item.targetHandle === connection.targetHandle,
  );
  if (duplicate) return "相同端口之间不能重复连接";
  if (
    !targetPort.multiple &&
    flowEdges.value.some(
      (item) => item.target === connection.target && item.targetHandle === connection.targetHandle,
    )
  ) {
    return `端口“${targetPort.name}”只允许一条连接`;
  }
  return null;
}

function isConnectionValid(connection: Connection | Edge): boolean {
  return connectionIssue(connection as Connection) === null;
}

function onConnect(connection: Connection) {
  const issue = connectionIssue(connection);
  if (issue) {
    feedback.value = issue;
    return;
  }
  const sourceNode = findNode(connection.source);
  if (!sourceNode || !connection.sourceHandle || !connection.targetHandle) return;
  const sourcePort = sourceNode.data.definition.outputs.find(
    (port) => port.id === connection.sourceHandle,
  );
  if (!sourcePort) return;
  recordHistory();
  const edge: WorkflowEdge = {
    id: createId(),
    workflow_id: workflowId.value,
    source_node_id: connection.source,
    source_port_id: connection.sourceHandle,
    target_node_id: connection.target,
    target_port_id: connection.targetHandle,
    edge_type: "dependency",
    data_type: sourcePort.data_type,
    created_at: new Date().toISOString(),
  };
  addEdges(toFlowEdges([edge]));
  markDirty();
  feedback.value = "连接已创建";
}

function onNodeDragStart() {
  recordHistory();
}

function onNodeDragStop() {
  markDirty();
}

function onSelectionChange(event: SelectionChangeEvent<CanvasNode, CanvasEdge>) {
  selectedNodeIds.value = event.nodes.map((node) => node.id);
  selectedEdgeIds.value = event.edges.map((edge) => edge.id);
  selectedNodeId.value = event.nodes[0]?.id ?? null;
}

function onPaneClick() {
  selectedNodeId.value = null;
  selectedNodeIds.value = [];
  selectedEdgeIds.value = [];
  closeContextMenu();
}

function deleteSelected() {
  if (!selectedNodeIds.value.length && !selectedEdgeIds.value.length) return;
  recordHistory();
  const nodeIds = new Set(selectedNodeIds.value);
  const edgeIds = new Set(selectedEdgeIds.value);
  flowNodes.value = flowNodes.value.filter((node) => !nodeIds.has(node.id));
  flowEdges.value = flowEdges.value.filter(
    (edge) => !edgeIds.has(edge.id) && !nodeIds.has(edge.source) && !nodeIds.has(edge.target),
  );
  selectedNodeId.value = null;
  selectedNodeIds.value = [];
  selectedEdgeIds.value = [];
  markDirty();
  feedback.value = `已删除 ${nodeIds.size + edgeIds.size} 个元素`;
}

function copySelected() {
  const state = currentGraphState();
  const nodes = state.nodes.filter((node) => selectedNodeIds.value.includes(node.id));
  if (!nodes.length) {
    feedback.value = "请先选择要复制的节点";
    return;
  }
  clipboard.value = cloneSelection(nodes, state.configs, state.edges);
  feedback.value = `已复制 ${nodes.length} 个节点及其显式配置`;
}

function pasteClipboard(position?: { x: number; y: number }) {
  if (!clipboard.value?.nodes.length) return;
  recordHistory();
  const { nodes, configs, edges } = materializeClipboard(
    clipboard.value,
    workflowId.value,
    position,
  );
  flowNodes.value = [...flowNodes.value, ...toFlowNodes(nodes, configs)];
  addEdges(toFlowEdges(edges));
  selectedNodeIds.value = nodes.map((node) => node.id);
  selectedNodeId.value = nodes[0]?.id ?? null;
  closeContextMenu();
  markDirty();
  feedback.value = `已粘贴 ${nodes.length} 个节点`;
}

function duplicateNode(nodeId: string) {
  selectedNodeIds.value = [nodeId];
  copySelected();
  pasteClipboard();
}

function deleteNode(nodeId: string) {
  selectedNodeIds.value = [nodeId];
  deleteSelected();
}

function deleteEdge(edgeId: string) {
  recordHistory();
  flowEdges.value = flowEdges.value.filter((edge) => edge.id !== edgeId);
  closeContextMenu();
  markDirty();
  feedback.value = "连接已删除";
}

function focusNode(nodeId: string) {
  const node = findNode(nodeId);
  if (!node) return;
  void setViewport(
    {
      x: 360 - node.position.x * currentViewport.value.zoom,
      y: 260 - node.position.y * currentViewport.value.zoom,
      zoom: currentViewport.value.zoom,
    },
    { duration: 250 },
  );
  closeContextMenu();
}

function handleViewportChangeEnd(next: FlowViewport) {
  currentViewport.value = { ...next };
  if (!hydrating.value && Date.now() >= suppressViewportDirtyUntil) markDirty();
}

function handleKeyboard(event: KeyboardEvent) {
  const target = event.target as HTMLElement | null;
  if (
    target?.tagName === "INPUT" ||
    target?.tagName === "TEXTAREA" ||
    target?.tagName === "SELECT" ||
    target?.isContentEditable
  ) {
    return;
  }
  const modifier = event.ctrlKey || event.metaKey;
  if (modifier && event.key.toLowerCase() === "z") {
    event.preventDefault();
    if (event.shiftKey) void redo();
    else void undo();
  } else if (modifier && event.key.toLowerCase() === "y") {
    event.preventDefault();
    void redo();
  } else if (modifier && event.key.toLowerCase() === "c") {
    event.preventDefault();
    copySelected();
  } else if (modifier && event.key.toLowerCase() === "v") {
    event.preventDefault();
    pasteClipboard();
  } else if (event.key === "Delete" || event.key === "Backspace") {
    event.preventDefault();
    deleteSelected();
  }
}

function beforeUnload(event: BeforeUnloadEvent) {
  if (!hasUnsavedChanges.value) return;
  event.preventDefault();
  event.returnValue = "";
}

async function loadBusinessContext() {
  businessLoading.value = true;
  try {
    const [projectData, scripts, episodes, characters, scenes, props, media, tasks] =
      await Promise.all([
        studioApi.getProject(projectId.value),
        studioApi.listScripts(projectId.value),
        studioApi.listEpisodes(projectId.value),
        studioApi.listAssets(projectId.value, "character"),
        studioApi.listAssets(projectId.value, "scene"),
        studioApi.listAssets(projectId.value, "prop"),
        studioApi.listMedia(projectId.value),
        tasksApi.listTasks(projectId.value),
      ]);
    project.value = projectData;
    const options: BusinessOption[] = [
      { kind: "project", id: projectData.id, label: projectData.name, meta: "当前项目" },
      ...scripts.items.map((item) => ({
        kind: "script" as const,
        id: item.id,
        label: item.title,
        meta: `第 ${item.current_revision} 版 · ${item.content.length.toLocaleString("zh-CN")} 字`,
      })),
      ...episodes.items.map((item) => ({
        kind: "episode" as const,
        id: item.id,
        label: item.title,
        meta: `EP${String(item.episode_no).padStart(2, "0")} · ${item.status}`,
      })),
    ];
    const addAssets = (items: StudioAsset[], type: AssetType) => {
      options.push(
        ...items.map((item) => ({
          kind: type,
          id: item.id,
          label: item.name,
          meta: ASSET_TYPE_LABELS[type],
        })),
      );
    };
    addAssets(characters.items, "character");
    addAssets(scenes.items, "scene");
    addAssets(props.items, "prop");
    options.push(
      ...media.items.map((item) => ({
        kind: "media" as const,
        id: item.id,
        label: item.display_name,
        meta: `${MEDIA_KIND_LABELS[item.media_kind]} · ${item.original_filename}`,
      })),
    );
    options.push(
      ...tasks.items.map((item) => ({
        kind: "task" as const,
        id: item.id,
        label: item.title,
        meta: `${item.task_type} · ${item.status}`,
      })),
    );
    businessOptions.value = options;
    refreshReferenceLabels();
  } finally {
    businessLoading.value = false;
  }
}

function refreshReferenceLabels() {
  for (const item of flowNodes.value) {
    const reference = item.data.node.business_ref;
    if (!reference) continue;
    const option = businessOptions.value.find(
      (candidate) => candidate.kind === reference.kind && candidate.id === reference.id,
    );
    reference.resolved = Boolean(option);
    reference.label = option?.label ?? "orphaned · 引用已失效";
  }
}

async function loadGraph() {
  const canvas = await workflowApi.loadCanvas(workflowId.value);
  workflow.value = canvas.workflow;
  baseRevision.value = canvas.workflow.revision;
  clientSequence.value = canvas.workflow.last_save_client_sequence;
  currentViewport.value = { ...canvas.workflow.viewport };
  hydrating.value = true;
  flowNodes.value = toFlowNodes(canvas.nodes, canvas.node_configs);
  flowEdges.value = [];
  historyBack.value = [];
  historyForward.value = [];
  selectedNodeId.value = null;
  selectedNodeIds.value = [];
  dirty.value = false;
  metadataDirty.value = false;
  saveError.value = "";
  saveConflict.value = false;
  lastSavedAt.value = canvas.workflow.updated_at;
  return canvas;
}

async function initializeCanvasGraph(edges: WorkflowEdge[], savedViewport: Viewport) {
  await nextTick();
  flowEdges.value = [];
  await nextTick();
  addEdges(toFlowEdges(edges));
  suppressViewportDirtyUntil = Date.now() + 300;
  await setViewport(savedViewport, { duration: 0 });
  await nextTick();
  hydrating.value = false;
}

async function reloadCanvas() {
  hydrating.value = true;
  try {
    const canvas = await loadGraph();
    await initializeCanvasGraph(canvas.edges, canvas.workflow.viewport);
  } catch (cause) {
    hydrating.value = false;
    saveError.value = errorMessage(cause);
  }
}

async function load() {
  loading.value = true;
  loadError.value = "";
  try {
    const [categories, definitions] = await Promise.all([
      workflowApi.listCategories(),
      workflowApi.listNodeTypes(),
      loadBusinessContext(),
    ]);
    nodeCategories.value = categories.items;
    nodeDefinitions.value = definitions.items;
    expandedCategories.value = new Set(
      definitions.items.map((definition) => definition.category_id),
    );
    const canvas = await loadGraph();
    loading.value = false;
    await initializeCanvasGraph(canvas.edges, canvas.workflow.viewport);
  } catch (cause) {
    hydrating.value = false;
    loadError.value = errorMessage(cause);
  } finally {
    loading.value = false;
  }
}

function businessReferenceChanged(node: CanvasNode, event: Event) {
  recordHistory();
  const id = (event.target as HTMLSelectElement).value;
  const kind = node.data.definition.business_ref_kind;
  if (!id || !kind) {
    node.data.node.business_ref = null;
  } else {
    const option = businessOptions.value.find(
      (candidate) => candidate.kind === kind && candidate.id === id,
    );
    if (!option) return;
    node.data.node.business_ref = { kind, id, resolved: true, label: option.label };
  }
  markDirty();
}

function updateNodeName(node: CanvasNode, event: Event) {
  node.data.node.name = (event.target as HTMLInputElement).value;
  markDirty();
}

function schemaValue(node: CanvasNode, key: string): unknown {
  return node.data.config.parameters[key] ?? selectedSchemaDefault(key);
}

function selectedSchemaDefault(key: string): unknown {
  return selectedDefinition.value?.parameter_schema.properties?.[key]?.default;
}

function parameterText(node: CanvasNode, key: string): string {
  const value = schemaValue(node, key);
  if (value === undefined || value === null) return "";
  if (typeof value === "object") return JSON.stringify(value, null, 2);
  return String(value);
}

function parameterInput(node: CanvasNode, key: string, schema: JsonSchema, event: Event) {
  recordHistory();
  const raw = (event.target as HTMLInputElement | HTMLTextAreaElement).value;
  if (schema.type === "number" || schema.type === "integer") {
    node.data.config.parameters[key] = raw === "" ? undefined : Number(raw);
  } else if (schema.type === "boolean") {
    node.data.config.parameters[key] = (event.target as HTMLInputElement).checked;
  } else if (schema.type === "object" || schema.type === "array") {
    try {
      node.data.config.parameters[key] = JSON.parse(raw);
    } catch {
      saveError.value = `参数 ${key} 必须是合法 JSON`;
      return;
    }
  } else {
    node.data.config.parameters[key] = raw;
  }
  markDirty();
}

function updateTextContent(node: CanvasNode, event: Event) {
  node.data.config.text_content = (event.target as HTMLTextAreaElement).value;
  markDirty();
}

function parseJsonObject(value: string): Record<string, unknown> {
  const parsed: unknown = JSON.parse(value);
  if (!parsed || typeof parsed !== "object" || Array.isArray(parsed)) {
    throw new Error("必须输入 JSON 对象");
  }
  return parsed as Record<string, unknown>;
}

function updateNodeJsonConfig(
  node: CanvasNode,
  field: "input_config" | "output_config",
  event: Event,
) {
  recordHistory();
  try {
    node.data.config[field] = parseJsonObject((event.target as HTMLTextAreaElement).value);
    markDirty();
  } catch {
    saveError.value = `${field === "input_config" ? "输入" : "输出"}配置必须是 JSON 对象`;
  }
}

async function openVersions() {
  versionsOpen.value = true;
  versionBusy.value = true;
  try {
    versions.value = await workflowApi.listVersions(workflowId.value);
  } catch (cause) {
    saveError.value = errorMessage(cause);
  } finally {
    versionBusy.value = false;
  }
}

async function createVersion() {
  if (!versionSummary.value.trim()) {
    saveError.value = "请输入版本说明";
    return;
  }
  versionBusy.value = true;
  try {
    if (!(await requestSave(true))) return;
    await workflowApi.createVersion(workflowId.value, versionSummary.value.trim());
    versions.value = await workflowApi.listVersions(workflowId.value);
    versionSummary.value = "";
    feedback.value = "已创建不可变版本";
  } catch (cause) {
    saveError.value = errorMessage(cause);
  } finally {
    versionBusy.value = false;
  }
}

async function restoreVersion(versionNo: number) {
  if (!workflow.value || !restoreReason.value.trim()) {
    saveError.value = "请填写恢复原因";
    return;
  }
  versionBusy.value = true;
  try {
    if (dirty.value || metadataDirty.value) {
      if (!(await requestSave(true))) return;
    }
    await workflowApi.restoreVersion(
      workflowId.value,
      versionNo,
      baseRevision.value,
      restoreReason.value.trim(),
    );
    const canvas = await loadGraph();
    await initializeCanvasGraph(canvas.edges, canvas.workflow.viewport);
    versions.value = await workflowApi.listVersions(workflowId.value);
    feedback.value = `已恢复第 ${versionNo} 版，并生成新版本`;
  } catch (cause) {
    saveError.value = errorMessage(cause);
  } finally {
    versionBusy.value = false;
  }
}

async function validateCurrentWorkflow() {
  validationOpen.value = true;
  try {
    const validation = await workflowApi.validateWorkflow(workflowId.value);
    validationIssues.value = validation.issues;
    validationValid.value = validation.valid;
  } catch (cause) {
    validationValid.value = false;
    validationIssues.value = extractWorkflowIssues(cause);
    saveError.value = errorMessage(cause);
  }
}

function issueTarget(issue: WorkflowIssue) {
  if (issue.node_id) selectedNodeId.value = issue.node_id;
}

function openWorkflowDetails(node: CanvasNode) {
  const reference = node.data.node.business_ref;
  if (!reference?.resolved) return;
  if (reference.kind === "project") {
    void router.push({ name: "project-detail", params: { projectId: projectId.value } });
  } else if (reference.kind === "script") {
    void router.push({ name: "project-scripts", params: { projectId: projectId.value } });
  } else if (reference.kind === "episode") {
    void router.push({ name: "project-episodes", params: { projectId: projectId.value } });
  } else if (reference.kind === "character") {
    void router.push({ name: "project-characters", params: { projectId: projectId.value } });
  } else if (reference.kind === "scene") {
    void router.push({ name: "project-scenes", params: { projectId: projectId.value } });
  } else if (reference.kind === "prop") {
    void router.push({ name: "project-props", params: { projectId: projectId.value } });
  } else if (reference.kind === "task") {
    void router.push({
      name: "project-production-tasks",
      params: { projectId: projectId.value },
      query: { taskId: reference.id },
    });
  } else {
    void router.push({ name: "project-media", params: { projectId: projectId.value } });
  }
}

function toggleCategory(categoryId: string) {
  const next = new Set(expandedCategories.value);
  if (next.has(categoryId)) next.delete(categoryId);
  else next.add(categoryId);
  expandedCategories.value = next;
}

function refreshBusinessContext() {
  void loadBusinessContext().then(() => {
    feedback.value = "业务摘要已刷新";
  });
}

onMounted(() => {
  document.addEventListener("keydown", handleKeyboard);
  window.addEventListener("beforeunload", beforeUnload);
  void load();
});

onBeforeUnmount(() => {
  document.removeEventListener("keydown", handleKeyboard);
  window.removeEventListener("beforeunload", beforeUnload);
  if (autoSaveTimer) window.clearTimeout(autoSaveTimer);
});

watch(
  () => workflowId.value,
  (next, previous) => {
    if (next !== previous) void load();
  },
);
</script>

<template>
  <section class="workflow-editor-page">
    <div class="breadcrumb-row editor-breadcrumb">
      <RouterLink :to="{ name: 'project-workflows', params: { projectId } }">
        ← 工作流列表
      </RouterLink>
      <ProjectTabs :project-id="projectId" />
    </div>

    <div v-if="loadError" class="inline-alert inline-alert--error" role="alert">
      <span>{{ loadError }}</span>
      <RouterLink :to="{ name: 'project-workflows', params: { projectId } }">返回列表</RouterLink>
    </div>
    <StatePanel v-if="loading" kind="loading" title="正在加载工作流画布" />

    <template v-else-if="workflow">
      <header class="workflow-toolbar">
        <div class="workflow-title-block">
          <span class="eyebrow">{{ project?.name || "项目" }} · Workflow</span>
          <input
            :value="workflow.name"
            aria-label="工作流名称"
            maxlength="160"
            @focus="recordHistory"
            @input="updateWorkflowName"
          />
        </div>
        <div class="workflow-toolbar__actions">
          <span class="save-state" :class="saveStatusClass"> <i></i>{{ saveStatus }} </span>
          <button class="toolbar-button toolbar-button--text" type="button" @click="undo">
            撤销
          </button>
          <button class="toolbar-button toolbar-button--text" type="button" @click="redo">
            重做
          </button>
          <button class="toolbar-button" type="button" @click="zoomOut()">−</button>
          <span class="zoom-readout">{{ zoomPercent }}%</span>
          <button class="toolbar-button" type="button" @click="zoomIn()">+</button>
          <button class="toolbar-button" type="button" @click="fitView({ padding: 0.18 })">
            适应
          </button>
          <button class="toolbar-button" type="button" @click="validateCurrentWorkflow">
            校验
          </button>
          <button class="toolbar-button" type="button" @click="openVersions">版本</button>
          <button
            class="button-primary toolbar-save"
            type="button"
            :disabled="saving || !hasUnsavedChanges"
            @click="requestSave(true)"
          >
            {{ saving ? "保存中…" : "保存" }}
          </button>
        </div>
      </header>

      <div v-if="saveError" class="inline-alert inline-alert--error editor-alert" role="alert">
        <span>{{ saveError }}</span>
        <button
          v-if="saveConflict"
          type="button"
          @click="
            saveConflict = false;
            reloadCanvas();
          "
        >
          重新加载
        </button>
        <button type="button" @click="saveError = ''">关闭</button>
      </div>
      <div v-if="feedback" class="editor-toast">
        {{ feedback }}
        <button type="button" @click="feedback = ''">×</button>
      </div>

      <div class="workflow-workspace">
        <aside class="workflow-palette">
          <div class="palette-heading">
            <div>
              <span class="eyebrow">Node palette</span>
              <h2>节点库</h2>
            </div>
            <span>{{ nodeDefinitions.length }}</span>
          </div>
          <label class="palette-search">
            <span>⌕</span>
            <input v-model="nodeSearch" placeholder="搜索节点名称或类型" />
          </label>
          <div class="palette-groups">
            <section v-for="group in visiblePaletteGroups" :key="group.categoryId">
              <button
                class="palette-category"
                type="button"
                @click="toggleCategory(group.categoryId)"
              >
                <span>{{ group.name }}</span>
                <small>{{ group.items.length }}</small>
                <b>{{ expandedCategories.has(group.categoryId) ? "−" : "+" }}</b>
              </button>
              <div
                v-if="expandedCategories.has(group.categoryId) || nodeSearch"
                class="palette-items"
              >
                <button
                  v-for="definition in group.items"
                  :key="definition.id"
                  class="palette-node"
                  type="button"
                  :title="definition.description"
                  @click="addNode(definition)"
                >
                  <span class="palette-node__icon">{{ definition.name.slice(0, 1) }}</span>
                  <span>
                    <strong>{{ definition.name }}</strong>
                    <small>{{ definition.description }}</small>
                  </span>
                  <b>+</b>
                </button>
              </div>
            </section>
          </div>
          <div class="palette-footer">
            <button
              class="text-button"
              type="button"
              :disabled="businessLoading"
              @click="refreshBusinessContext"
            >
              {{ businessLoading ? "刷新业务摘要…" : "刷新业务摘要" }}
            </button>
            <p>业务节点只保存真实对象 ID，名称与状态实时读取。</p>
          </div>
        </aside>

        <main
          ref="canvasHost"
          class="workflow-canvas"
          @contextmenu.prevent
          @click="closeContextMenu"
        >
          <VueFlow
            v-model:nodes="flowNodes"
            v-model:edges="flowEdges"
            :min-zoom="0.12"
            :max-zoom="2.5"
            :delete-key-code="null"
            :selection-key-code="null"
            selection-on-drag
            multi-selection-key-code="Control"
            :pan-on-drag="[1]"
            :pan-on-scroll="true"
            :is-valid-connection="isConnectionValid"
            @connect="onConnect"
            @node-click="onNodeClick"
            @pane-click="onPaneClick"
            @node-drag-start="onNodeDragStart"
            @node-drag-stop="onNodeDragStop"
            @selection-change="onSelectionChange"
            @node-context-menu="onNodeContextMenu"
            @edge-context-menu="onEdgeContextMenu"
            @pane-context-menu="onPaneContextMenu"
            @viewport-change-end="handleViewportChangeEnd"
          >
            <Background :gap="18" variant="dots" />
            <MiniMap pannable zoomable />
            <Controls />

            <template #node-workflow="{ id, data, selected }">
              <div
                class="workflow-node-card"
                :class="{
                  selected,
                  orphaned: data.node.business_ref && !data.node.business_ref.resolved,
                }"
                :style="{ minHeight: `${data.node.height}px` }"
                :data-node-id="id"
              >
                <Handle
                  v-for="(port, index) in data.definition.inputs"
                  :id="port.id"
                  :key="`in-${port.id}`"
                  type="target"
                  :position="Position.Left"
                  :style="{ top: `${72 + index * 28}px` }"
                  class="workflow-handle workflow-handle--target"
                />
                <Handle
                  v-for="(port, index) in data.definition.outputs"
                  :id="port.id"
                  :key="`out-${port.id}`"
                  type="source"
                  :position="Position.Right"
                  :style="{ top: `${72 + index * 28}px` }"
                  class="workflow-handle workflow-handle--source"
                />
                <div class="workflow-node-card__header">
                  <span class="node-symbol">{{ data.definition.name.slice(0, 1) }}</span>
                  <span>
                    <small>{{ data.definition.name }}</small>
                    <strong>{{ data.node.name }}</strong>
                  </span>
                  <i v-if="data.node.business_ref" class="node-reference-dot"></i>
                </div>
                <div class="workflow-node-card__body">
                  <p v-if="data.node.business_ref" class="node-reference">
                    <span>{{ BUSINESS_REF_LABELS[data.node.business_ref.kind] }}</span>
                    <strong>{{ data.node.business_ref.label }}</strong>
                  </p>
                  <p
                    v-if="data.node.task_projection"
                    class="node-task-projection"
                    data-task-projection
                  >
                    <span>只读任务投影</span>
                    <strong>{{ data.node.task_projection.status }}</strong>
                    <small v-if="data.node.task_projection.latest_event_type">
                      #{{ data.node.task_projection.latest_event_seq }} ·
                      {{ data.node.task_projection.latest_event_type }}
                    </small>
                  </p>
                  <p v-else-if="data.node.node_type_id === 'data.text'" class="node-text-preview">
                    {{ data.config.text_content || "点击节点编辑文本" }}
                  </p>
                  <p v-else class="node-description">{{ data.definition.description }}</p>
                </div>
                <div class="workflow-node-ports">
                  <div>
                    <span v-for="port in data.definition.inputs" :key="port.id">
                      {{ port.name }}
                    </span>
                  </div>
                  <div>
                    <span v-for="port in data.definition.outputs" :key="port.id">
                      {{ port.name }}
                    </span>
                  </div>
                </div>
                <footer>
                  <span>{{ data.node.node_type_id }}</span>
                  <span>未执行</span>
                </footer>
              </div>
            </template>
          </VueFlow>

          <div class="canvas-statusbar">
            <span>{{ flowNodes.length }} 节点</span>
            <span>{{ flowEdges.length }} 连接</span>
            <span>拖拽空白框选 · Ctrl 多选 · 右键菜单</span>
          </div>
        </main>

        <aside class="workflow-inspector">
          <div v-if="!currentNode" class="inspector-empty">
            <span class="inspector-empty__mark">◎</span>
            <h2>节点配置</h2>
            <p>选择画布节点后，在这里编辑参数、业务对象引用和端口配置。</p>
            <p class="inspector-hint">
              本阶段没有运行按钮。执行状态只保留给后续任务系统，当前统一为不可执行。
            </p>
          </div>

          <template v-else>
            <header class="inspector-header">
              <div>
                <span class="eyebrow">Node inspector</span>
                <h2>{{ currentNode.data.definition.name }}</h2>
                <p>
                  {{ currentNode.data.node.node_type_id }} · v{{
                    currentNode.data.node.node_type_version
                  }}
                </p>
              </div>
              <button
                class="text-button text-button--danger"
                type="button"
                @click="deleteNode(currentNode.id)"
              >
                删除节点
              </button>
            </header>

            <div class="inspector-section">
              <label class="field field--full">
                <span>显示名称</span>
                <input
                  :value="currentNode.data.node.name"
                  maxlength="160"
                  @focus="recordHistory"
                  @input="updateNodeName(currentNode, $event)"
                />
              </label>
              <div class="node-status-row">
                <span class="status-pill">not_executable</span>
                <span>
                  {{ selectedDefinition?.cycle_policy === "forbid" ? "禁止循环" : "预留受控循环" }}
                </span>
              </div>
            </div>

            <div v-if="currentNode.data.definition.business_ref_kind" class="inspector-section">
              <div class="section-heading">
                <div>
                  <span class="eyebrow">Business reference</span>
                  <h3>
                    {{ BUSINESS_REF_LABELS[currentNode.data.definition.business_ref_kind] }}对象
                  </h3>
                </div>
                <button
                  v-if="currentNode.data.node.business_ref?.resolved"
                  class="text-button"
                  type="button"
                  @click="openWorkflowDetails(currentNode)"
                >
                  查看业务数据
                </button>
              </div>
              <label class="field field--full">
                <span>现有业务对象 *</span>
                <select
                  :value="currentNode.data.node.business_ref?.id ?? ''"
                  @change="businessReferenceChanged(currentNode, $event)"
                >
                  <option value="">请选择</option>
                  <option
                    v-if="
                      currentNode.data.node.business_ref &&
                      !currentNode.data.node.business_ref.resolved
                    "
                    :value="currentNode.data.node.business_ref.id"
                  >
                    {{ currentNode.data.node.business_ref.label }}
                  </option>
                  <option
                    v-for="option in businessOptionsForSelected"
                    :key="option.id"
                    :value="option.id"
                  >
                    {{ option.label }} · {{ option.meta }}
                  </option>
                </select>
              </label>
              <p v-if="currentNode.data.node.business_ref" class="reference-id">
                ID: <code>{{ currentNode.data.node.business_ref.id }}</code>
              </p>
            </div>

            <div
              v-if="currentNode.data.node.node_type_id === 'data.text'"
              class="inspector-section"
            >
              <label class="field field--full">
                <span>节点文本</span>
                <textarea
                  :value="currentNode.data.config.text_content"
                  rows="9"
                  maxlength="32768"
                  @focus="recordHistory"
                  @input="updateTextContent(currentNode, $event)"
                />
              </label>
              <p class="field-help">这是文本节点自身的有限内容，不会复制剧本或角色档案正文。</p>
            </div>

            <div v-if="selectedParameterProperties.length" class="inspector-section">
              <div class="section-heading">
                <div>
                  <span class="eyebrow">Parameters</span>
                  <h3>参数 Schema</h3>
                </div>
                <span class="byte-readout">
                  {{ selectedConfigBytes.toLocaleString("zh-CN") }} /
                  {{ selectedDefinition?.max_config_bytes?.toLocaleString("zh-CN") }} B
                </span>
              </div>
              <label
                v-for="[key, schema] in selectedParameterProperties"
                :key="key"
                class="field field--full"
              >
                <span>
                  {{ key }}
                  <small v-if="selectedDefinition?.parameter_schema.required?.includes(key)">
                    *
                  </small>
                </span>
                <select
                  v-if="schema.enum"
                  :value="String(schemaValue(currentNode, key) ?? '')"
                  @change="parameterInput(currentNode, key, schema, $event)"
                >
                  <option v-for="choice in schema.enum" :key="String(choice)" :value="choice">
                    {{ choice }}
                  </option>
                </select>
                <input
                  v-else-if="schema.type === 'boolean'"
                  type="checkbox"
                  :checked="Boolean(schemaValue(currentNode, key))"
                  @change="parameterInput(currentNode, key, schema, $event)"
                />
                <input
                  v-else-if="schema.type === 'number' || schema.type === 'integer'"
                  type="number"
                  :value="parameterText(currentNode, key)"
                  :min="schema.minimum"
                  :max="schema.maximum"
                  @focus="recordHistory"
                  @input="parameterInput(currentNode, key, schema, $event)"
                />
                <textarea
                  v-else-if="
                    schema.type === 'object' ||
                    schema.type === 'array' ||
                    Number(schema.maxLength ?? 0) > 400
                  "
                  :value="parameterText(currentNode, key)"
                  rows="5"
                  @focus="recordHistory"
                  @change="parameterInput(currentNode, key, schema, $event)"
                />
                <input
                  v-else
                  :value="parameterText(currentNode, key)"
                  :maxlength="schema.maxLength"
                  @focus="recordHistory"
                  @input="parameterInput(currentNode, key, schema, $event)"
                />
              </label>
            </div>

            <div class="inspector-section">
              <div class="section-heading">
                <div>
                  <span class="eyebrow">Ports</span>
                  <h3>输入与输出</h3>
                </div>
              </div>
              <div class="port-summary">
                <article>
                  <span>输入</span>
                  <div v-if="!currentNode.data.definition.inputs.length">无</div>
                  <div
                    v-for="port in currentNode.data.definition.inputs"
                    :key="port.id"
                    class="port-line"
                  >
                    <strong>{{ port.name }}</strong>
                    <code>{{ port.data_type }}</code>
                    <small>{{ port.required ? "必填" : "可选" }}</small>
                  </div>
                </article>
                <article>
                  <span>输出</span>
                  <div v-if="!currentNode.data.definition.outputs.length">无</div>
                  <div
                    v-for="port in currentNode.data.definition.outputs"
                    :key="port.id"
                    class="port-line"
                  >
                    <strong>{{ port.name }}</strong>
                    <code>{{ port.data_type }}</code>
                    <small>{{ port.multiple ? "可多连" : "单连" }}</small>
                  </div>
                </article>
              </div>
            </div>

            <div class="inspector-section">
              <div class="section-heading">
                <div>
                  <span class="eyebrow">Advanced</span>
                  <h3>端口配置</h3>
                </div>
              </div>
              <label class="field field--full">
                <span>输入配置 JSON</span>
                <textarea
                  :value="JSON.stringify(currentNode.data.config.input_config, null, 2)"
                  rows="4"
                  spellcheck="false"
                  @focus="recordHistory"
                  @change="updateNodeJsonConfig(currentNode, 'input_config', $event)"
                />
              </label>
              <label class="field field--full">
                <span>输出配置 JSON</span>
                <textarea
                  :value="JSON.stringify(currentNode.data.config.output_config, null, 2)"
                  rows="4"
                  spellcheck="false"
                  @focus="recordHistory"
                  @change="updateNodeJsonConfig(currentNode, 'output_config', $event)"
                />
              </label>
            </div>
          </template>
        </aside>
      </div>

      <div
        v-if="contextMenu.visible"
        class="workflow-context-menu"
        :style="{ left: `${contextMenu.x}px`, top: `${contextMenu.y}px` }"
        @click.stop
      >
        <template v-if="contextMenu.edgeId">
          <button class="danger" type="button" @click="deleteEdge(contextMenu.edgeId!)">
            删除连接
          </button>
        </template>
        <template v-else-if="contextMenu.nodeId">
          <button
            type="button"
            @click="
              copySelected();
              closeContextMenu();
            "
          >
            复制选中节点
          </button>
          <button type="button" @click="duplicateNode(contextMenu.nodeId!)">复制并粘贴节点</button>
          <button type="button" @click="focusNode(contextMenu.nodeId!)">定位节点</button>
          <button class="danger" type="button" @click="deleteNode(contextMenu.nodeId!)">
            删除节点
          </button>
        </template>
        <template v-else>
          <button
            type="button"
            @click="addDefinitionById('data.text', { x: contextMenu.flowX, y: contextMenu.flowY })"
          >
            在此添加文本
          </button>
          <button
            type="button"
            @click="addDefinitionById('data.input', { x: contextMenu.flowX, y: contextMenu.flowY })"
          >
            在此添加输入
          </button>
          <button
            type="button"
            @click="
              addDefinitionById('data.output', { x: contextMenu.flowX, y: contextMenu.flowY })
            "
          >
            在此添加输出
          </button>
          <hr />
          <button
            type="button"
            :disabled="!clipboard"
            @click="pasteClipboard({ x: contextMenu.flowX, y: contextMenu.flowY })"
          >
            粘贴节点
          </button>
          <button
            type="button"
            @click="
              fitView({ padding: 0.18 });
              closeContextMenu();
            "
          >
            适应画布
          </button>
        </template>
      </div>

      <AppDialog
        :open="validationOpen"
        title="工作流结构校验"
        description="校验由后端节点注册表、端口类型和循环策略统一执行。"
        :wide="true"
        @close="validationOpen = false"
      >
        <div class="validation-summary" :class="{ invalid: !validationValid }">
          <strong>{{ validationValid ? "结构有效" : "存在阻断错误" }}</strong>
          <span>{{ validationIssues.length }} 条结果</span>
        </div>
        <div v-if="validationIssues.length" class="issue-list">
          <button
            v-for="issue in validationIssues"
            :key="`${issue.code}-${issue.node_id}-${issue.edge_id}-${issue.path}`"
            type="button"
            :class="{ warning: issue.severity === 'warning' }"
            @click="issueTarget(issue)"
          >
            <span>{{ issue.severity === "error" ? "错误" : "提示" }}</span>
            <strong>{{ issue.message }}</strong>
            <code>{{ issue.code }}{{ issue.path ? ` · ${issue.path}` : "" }}</code>
          </button>
        </div>
        <p v-else class="dialog-note">没有发现结构、参数、端口或业务引用问题。</p>
      </AppDialog>

      <AppDialog
        :open="versionsOpen"
        title="工作流版本"
        description="自动保存只更新当前工作流；这里显式创建的版本不可变。"
        :wide="true"
        @close="versionsOpen = false"
      >
        <form class="version-create" @submit.prevent="createVersion">
          <label class="field field--full">
            <span>版本说明 *</span>
            <input
              v-model="versionSummary"
              maxlength="240"
              placeholder="例如：第一集资产编排完成"
            />
          </label>
          <button class="button-primary" type="submit" :disabled="versionBusy">
            {{ versionBusy ? "处理中…" : "创建版本快照" }}
          </button>
        </form>
        <label class="field field--full">
          <span>恢复原因</span>
          <input v-model="restoreReason" maxlength="240" />
        </label>
        <div v-if="versions.length" class="version-list">
          <article v-for="version in versions" :key="version.id">
            <div>
              <strong>第 {{ version.version_no }} 版</strong>
              <span>{{ formatDate(version.created_at) }}</span>
            </div>
            <p>{{ version.summary }}</p>
            <small>
              base revision {{ version.base_revision }}
              <template v-if="version.restored_from_version">
                · 恢复自第 {{ version.restored_from_version }} 版
              </template>
              <template v-if="version.restore_reason"> · {{ version.restore_reason }}</template>
            </small>
            <button
              class="text-button"
              type="button"
              :disabled="versionBusy"
              @click="restoreVersion(version.version_no)"
            >
              恢复此版本
            </button>
          </article>
        </div>
        <p v-else class="dialog-note">还没有显式版本。</p>
      </AppDialog>
    </template>
  </section>
</template>

<style scoped>
.workflow-editor-page {
  position: relative;
}

.editor-breadcrumb {
  margin-bottom: 0.75rem;
}

.workflow-toolbar {
  display: flex;
  align-items: center;
  justify-content: space-between;
  gap: 1rem;
  margin-bottom: 0.75rem;
  padding: 0.8rem 0.9rem;
  border: 1px solid var(--line);
  border-radius: 18px;
  background: var(--color-surface-raised);
  box-shadow: var(--shadow-float);
}

.workflow-title-block {
  min-width: 220px;
}

.workflow-title-block input {
  width: min(360px, 32vw);
  padding: 0.25rem 0;
  border: 0;
  border-bottom: 1px solid transparent;
  color: var(--ink);
  background: transparent;
  font-size: 1.25rem;
  font-weight: 750;
}

.workflow-title-block input:focus {
  border-bottom-color: var(--accent);
  outline: none;
}

.workflow-toolbar__actions {
  display: flex;
  align-items: center;
  justify-content: flex-end;
  gap: 0.4rem;
  flex-wrap: wrap;
}

.save-state {
  display: inline-flex;
  align-items: center;
  gap: 0.4rem;
  margin-right: 0.35rem;
  padding: 0.35rem 0.65rem;
  border-radius: 999px;
  border: 1px solid var(--color-success-border);
  color: var(--color-success-text);
  background: var(--color-success-background);
  font-size: 0.76rem;
}

.save-state i {
  width: 0.45rem;
  height: 0.45rem;
  border-radius: 50%;
  background: currentColor;
}

.save-state--busy,
.save-state--dirty {
  border-color: var(--color-warning-border);
  color: var(--color-warning-text);
  background: var(--color-warning-background);
}

.save-state--error {
  border-color: var(--color-danger-border);
  color: var(--color-danger-text);
  background: var(--color-danger-background);
}

.toolbar-button {
  display: grid;
  min-width: 2.1rem;
  height: 2.1rem;
  place-items: center;
  padding: 0 0.55rem;
  border: 1px solid var(--line);
  border-radius: 9px;
  color: var(--ink);
  background: var(--color-surface-panel);
  cursor: pointer;
}

.toolbar-button:hover {
  border-color: var(--color-focus-ring);
}

.toolbar-button--text {
  font-size: 0.78rem;
}

.zoom-readout {
  min-width: 3.2rem;
  color: var(--muted);
  font-size: 0.76rem;
  text-align: center;
}

.toolbar-save {
  min-width: 5rem;
}

.editor-alert {
  margin-bottom: 0.75rem;
}

.editor-toast {
  position: fixed;
  z-index: 80;
  right: 1.4rem;
  bottom: 1.4rem;
  display: flex;
  align-items: center;
  gap: 0.75rem;
  max-width: 420px;
  padding: 0.75rem 0.9rem;
  border: 1px solid var(--color-success-border);
  border-radius: 12px;
  color: var(--color-text-primary);
  background: var(--color-surface-raised);
  box-shadow: var(--shadow-dropdown);
  font-size: 0.82rem;
}

.editor-toast button {
  border: 0;
  color: var(--color-text-primary);
  background: transparent;
  cursor: pointer;
}

.workflow-workspace {
  display: grid;
  grid-template-columns: 218px minmax(420px, 1fr) 292px;
  height: min(72vh, 760px);
  min-height: 580px;
  overflow: hidden;
  border: 1px solid var(--line);
  border-radius: 22px;
  background: var(--color-surface-editor);
  box-shadow: var(--shadow-float);
}

.workflow-palette,
.workflow-inspector {
  min-height: 0;
  overflow: auto;
  background: var(--color-surface-panel);
}

.workflow-palette {
  border-right: 1px solid var(--line);
}

.workflow-inspector {
  border-left: 1px solid var(--line);
}

.palette-heading,
.inspector-header,
.section-heading {
  display: flex;
  align-items: flex-start;
  justify-content: space-between;
  gap: 0.75rem;
}

.palette-heading,
.inspector-header {
  padding: 1rem;
}

.palette-heading h2,
.inspector-header h2 {
  margin: 0.1rem 0 0;
  font-size: 1.05rem;
}

.palette-heading > span {
  padding: 0.2rem 0.5rem;
  border-radius: 999px;
  color: var(--muted);
  background: var(--color-bg-deep);
  font-size: 0.72rem;
}

.palette-search {
  display: flex;
  align-items: center;
  gap: 0.45rem;
  margin: 0 0.8rem 0.75rem;
  padding: 0.55rem 0.65rem;
  border: 1px solid var(--line);
  border-radius: 10px;
  background: var(--color-surface-raised);
}

.palette-search input {
  width: 100%;
  border: 0;
  outline: none;
  background: transparent;
}

.palette-groups {
  padding: 0 0.55rem;
}

.palette-groups section + section {
  margin-top: 0.25rem;
}

.palette-category {
  display: flex;
  align-items: center;
  gap: 0.45rem;
  width: 100%;
  padding: 0.45rem 0.55rem;
  border: 0;
  border-radius: 8px;
  color: var(--ink);
  background: transparent;
  cursor: pointer;
}

.palette-category:hover {
  background: var(--color-surface-raised);
}

.palette-category span {
  flex: 1;
  font-weight: 650;
  text-align: left;
}

.palette-category small {
  color: var(--muted);
}

.palette-category b {
  color: var(--accent-dark);
}

.palette-items {
  display: grid;
  gap: 0.35rem;
  padding: 0.15rem 0 0.45rem 0.5rem;
}

.palette-node {
  display: grid;
  grid-template-columns: 1.8rem 1fr auto;
  align-items: center;
  gap: 0.55rem;
  padding: 0.55rem;
  border: 1px solid transparent;
  border-radius: 10px;
  background: var(--color-surface-raised);
  text-align: left;
  cursor: pointer;
}

.palette-node:hover {
  border-color: var(--color-focus-ring);
  transform: translateX(1px);
}

.palette-node__icon {
  display: grid;
  width: 1.8rem;
  height: 1.8rem;
  place-items: center;
  border-radius: 7px;
  color: var(--color-text-on-accent);
  background: var(--color-action-primary);
  font-size: 0.78rem;
  font-weight: 750;
}

.palette-node strong,
.palette-node small {
  display: block;
}

.palette-node strong {
  font-size: 0.82rem;
}

.palette-node small {
  overflow: hidden;
  color: var(--muted);
  font-size: 0.68rem;
  text-overflow: ellipsis;
  white-space: nowrap;
}

.palette-node b {
  color: var(--accent);
}

.palette-footer {
  padding: 0.8rem 1rem 1rem;
  border-top: 1px solid var(--line);
}

.palette-footer p {
  margin: 0.35rem 0 0;
  color: var(--muted);
  font-size: 0.7rem;
  line-height: 1.5;
}

.workflow-canvas {
  position: relative;
  min-width: 0;
  background: var(--color-surface-canvas);
}

.workflow-canvas :deep(.vue-flow) {
  background:
    radial-gradient(circle at 50% 20%, var(--color-action-soft), transparent 25rem),
    var(--color-surface-canvas);
}

.workflow-node-card {
  width: 270px;
  overflow: visible;
  border: 1px solid var(--color-border-strong);
  border-radius: 15px;
  background: var(--color-surface-raised);
  box-shadow: var(--shadow-float);
}

.workflow-node-card.selected {
  border-color: var(--accent);
  box-shadow:
    0 0 0 2px var(--color-action-soft-strong),
    var(--shadow-float);
}

.workflow-node-card.orphaned {
  border-color: var(--color-danger-border);
  background: var(--color-danger-background);
}

.workflow-node-card__header {
  display: flex;
  align-items: center;
  gap: 0.6rem;
  padding: 0.75rem;
  border-bottom: 1px solid var(--line);
  border-radius: 15px 15px 0 0;
  background: var(--color-surface-panel);
}

.workflow-node-card__header small,
.workflow-node-card__header strong {
  display: block;
}

.workflow-node-card__header small {
  color: var(--muted);
  font-size: 0.65rem;
}

.workflow-node-card__header strong {
  margin-top: 0.08rem;
  font-size: 0.85rem;
}

.workflow-node-card__header > span:nth-child(2) {
  min-width: 0;
  flex: 1;
}

.node-symbol {
  display: grid;
  width: 1.85rem;
  height: 1.85rem;
  place-items: center;
  border-radius: 7px;
  color: var(--color-text-on-accent);
  background: var(--color-action-primary);
  font-size: 0.75rem;
  font-weight: 800;
}

.node-reference-dot {
  width: 0.55rem;
  height: 0.55rem;
  border-radius: 50%;
  background: var(--color-status-success);
}

.workflow-node-card__body {
  min-height: 50px;
  padding: 0.65rem 0.75rem;
  font-size: 0.72rem;
  line-height: 1.45;
}

.node-reference {
  display: grid;
  gap: 0.1rem;
  margin: 0;
}

.node-reference span {
  color: var(--muted);
  font-size: 0.62rem;
}

.node-reference strong,
.node-text-preview {
  overflow: hidden;
  text-overflow: ellipsis;
  white-space: nowrap;
}

.node-task-projection {
  display: flex;
  flex-wrap: wrap;
  align-items: center;
  gap: 0.35rem;
  margin: 0;
  padding: 0.35rem 0.45rem;
  border-left: 2px solid var(--color-status-info);
  color: var(--muted);
  background: color-mix(in srgb, var(--color-status-info) 8%, transparent);
  font-size: 0.62rem;
}

.node-task-projection span,
.node-task-projection small {
  overflow-wrap: anywhere;
}

.node-task-projection strong {
  color: var(--color-status-info);
}

.node-description {
  margin: 0;
  color: var(--muted);
}

.workflow-node-ports {
  display: flex;
  justify-content: space-between;
  gap: 0.5rem;
  padding: 0.1rem 0.75rem 0.55rem;
  color: var(--muted);
  font-size: 0.62rem;
}

.workflow-node-ports > div {
  display: grid;
  gap: 0.28rem;
}

.workflow-node-ports > div:last-child {
  text-align: right;
}

.workflow-node-ports span {
  display: block;
  height: 1rem;
}

.workflow-node-card footer {
  display: flex;
  justify-content: space-between;
  gap: 0.5rem;
  padding: 0.42rem 0.75rem;
  border-top: 1px solid var(--line);
  color: var(--muted);
  font-size: 0.58rem;
}

.workflow-handle {
  width: 9px;
  height: 9px;
  border: 2px solid var(--color-text-primary);
  background: var(--color-status-success);
}

.workflow-handle--source {
  background: var(--color-action-primary);
}

.canvas-statusbar {
  position: absolute;
  z-index: 4;
  right: 0.75rem;
  bottom: 0.65rem;
  display: flex;
  gap: 0.65rem;
  padding: 0.35rem 0.6rem;
  border: 1px solid var(--line);
  border-radius: 999px;
  color: var(--muted);
  background: var(--color-surface-raised);
  font-size: 0.65rem;
}

.inspector-empty {
  display: grid;
  min-height: 100%;
  place-content: center;
  padding: 1.5rem;
  text-align: center;
}

.inspector-empty__mark {
  color: var(--accent);
  font-size: 2rem;
}

.inspector-empty h2 {
  margin: 0.45rem 0;
}

.inspector-empty p {
  margin: 0.35rem 0;
  color: var(--muted);
  font-size: 0.8rem;
  line-height: 1.65;
}

.inspector-header {
  border-bottom: 1px solid var(--line);
}

.inspector-header p {
  margin: 0.25rem 0 0;
  color: var(--muted);
  font-size: 0.7rem;
}

.inspector-header .text-button {
  padding: 0;
  font-size: 0.7rem;
}

.inspector-section {
  display: grid;
  gap: 0.7rem;
  padding: 0.9rem 1rem;
  border-bottom: 1px solid var(--line);
}

.inspector-section h3 {
  margin: 0.1rem 0 0;
  font-size: 0.9rem;
}

.node-status-row {
  display: flex;
  align-items: center;
  justify-content: space-between;
  gap: 0.5rem;
  color: var(--muted);
  font-size: 0.7rem;
}

.reference-id {
  margin: 0;
  overflow-wrap: anywhere;
  color: var(--muted);
  font-size: 0.65rem;
}

.reference-id code {
  color: var(--ink);
}

.byte-readout {
  color: var(--muted);
  font-size: 0.64rem;
}

.field-help {
  margin: 0;
  color: var(--muted);
  font-size: 0.7rem;
  line-height: 1.5;
}

.port-summary {
  display: grid;
  grid-template-columns: 1fr 1fr;
  gap: 0.55rem;
}

.port-summary article {
  display: grid;
  gap: 0.4rem;
  padding: 0.65rem;
  border: 1px solid var(--line);
  border-radius: 10px;
  background: white;
}

.port-summary article > span {
  color: var(--muted);
  font-size: 0.65rem;
}

.port-line {
  display: grid;
  gap: 0.15rem;
  padding-top: 0.35rem;
  border-top: 1px dashed var(--line);
  font-size: 0.65rem;
}

.port-line code {
  color: var(--accent-dark);
}

.port-line small {
  color: var(--muted);
}

.workflow-context-menu {
  position: fixed;
  z-index: 90;
  display: grid;
  min-width: 170px;
  padding: 0.35rem;
  border: 1px solid var(--line);
  border-radius: 12px;
  background: var(--color-surface-raised);
  box-shadow: var(--shadow-dropdown);
}

.workflow-context-menu button {
  padding: 0.55rem 0.7rem;
  border: 0;
  border-radius: 7px;
  background: transparent;
  text-align: left;
  cursor: pointer;
}

.workflow-context-menu button:hover {
  background: var(--color-bg-deep);
}

.workflow-context-menu button.danger {
  color: var(--color-danger-text);
}

.workflow-context-menu hr {
  width: 100%;
  margin: 0.25rem 0;
  border: 0;
  border-top: 1px solid var(--line);
}

.validation-summary {
  display: flex;
  align-items: center;
  justify-content: space-between;
  margin-bottom: 0.8rem;
  padding: 0.8rem;
  border-radius: 10px;
  border: 1px solid var(--color-success-border);
  color: var(--color-success-text);
  background: var(--color-success-background);
}

.validation-summary.invalid {
  border-color: var(--color-danger-border);
  color: var(--color-danger-text);
  background: var(--color-danger-background);
}

.issue-list {
  display: grid;
  gap: 0.5rem;
  max-height: 420px;
  overflow: auto;
}

.issue-list button {
  display: grid;
  grid-template-columns: auto 1fr;
  gap: 0.25rem 0.7rem;
  padding: 0.7rem;
  border: 1px solid var(--color-danger-border);
  border-radius: 10px;
  background: var(--color-danger-background);
  text-align: left;
  cursor: pointer;
}

.issue-list button.warning {
  border-color: var(--color-warning-border);
  background: var(--color-warning-background);
}

.issue-list button span {
  color: var(--color-danger-text);
  font-size: 0.68rem;
}

.issue-list button.warning span {
  color: var(--color-warning-text);
}

.issue-list button strong {
  font-size: 0.78rem;
}

.issue-list button code {
  grid-column: 2;
  color: var(--muted);
  font-size: 0.65rem;
}

.version-create {
  display: grid;
  grid-template-columns: 1fr auto;
  align-items: end;
  gap: 0.75rem;
  margin-bottom: 0.75rem;
}

.version-list {
  display: grid;
  gap: 0.6rem;
  max-height: 430px;
  overflow: auto;
}

.version-list article {
  display: grid;
  gap: 0.35rem;
  padding: 0.8rem;
  border: 1px solid var(--line);
  border-radius: 12px;
  background: white;
}

.version-list article > div,
.version-list small {
  display: flex;
  justify-content: space-between;
  gap: 0.5rem;
  color: var(--muted);
  font-size: 0.7rem;
}

.version-list p {
  margin: 0;
}

.version-list .text-button {
  justify-self: start;
  padding: 0;
  font-size: 0.72rem;
}

@media (max-width: 980px) {
  .workflow-workspace {
    grid-template-columns: 190px minmax(360px, 1fr);
    height: auto;
  }

  .workflow-inspector {
    grid-column: 1 / -1;
    max-height: 540px;
    border-top: 1px solid var(--line);
    border-left: 0;
  }

  .workflow-toolbar {
    align-items: flex-start;
    flex-direction: column;
  }

  .workflow-title-block input {
    width: 100%;
  }
}
</style>
