import type {
  GraphState,
  NodeDataType,
  NodeDefinition,
  WorkflowCanvasData,
  WorkflowEdge,
  WorkflowNode,
  WorkflowNodeConfig,
  WorkflowNodeConfigInput,
  WorkflowNodeInput,
} from "./types";

const COMPATIBLE_TYPES: Record<NodeDataType, readonly NodeDataType[]> = {
  string: ["string"],
  number: ["number"],
  boolean: ["boolean"],
  object: ["object"],
  array: ["array"],
  image: ["image", "file", "media"],
  video: ["video", "file", "media"],
  audio: ["audio", "file", "media"],
  file: ["file", "media", "image", "video", "audio"],
  media: ["media", "file", "image", "video", "audio"],
  project: ["project"],
  script: ["script"],
  episode: ["episode"],
  character: ["character"],
  scene: ["scene"],
  prop: ["prop"],
  shot: ["shot"],
  storyboard: ["storyboard"],
  task: ["task"],
};

export function createId(): string {
  return crypto.randomUUID();
}

export function deepClone<T>(value: T): T {
  return JSON.parse(JSON.stringify(value)) as T;
}

export function isPortCompatible(source: NodeDataType, target: NodeDataType): boolean {
  return COMPATIBLE_TYPES[source].includes(target) || COMPATIBLE_TYPES[target].includes(source);
}

export function nodeInput(node: WorkflowNode): WorkflowNodeInput {
  return {
    id: node.id,
    node_type_id: node.node_type_id,
    node_type_version: node.node_type_version,
    name: node.name,
    position: { ...node.position },
    width: node.width,
    height: node.height,
    z_index: node.z_index,
    parent_node_id: node.parent_node_id,
    business_ref: node.business_ref
      ? { kind: node.business_ref.kind, id: node.business_ref.id }
      : null,
  };
}

export function configInput(config: WorkflowNodeConfig): WorkflowNodeConfigInput {
  return {
    node_id: config.node_id,
    parameters: deepClone(config.parameters),
    input_config: deepClone(config.input_config),
    output_config: deepClone(config.output_config),
    text_content: config.text_content,
    schema_version: config.schema_version,
  };
}

export function edgeInput(
  edge: WorkflowEdge,
): Omit<WorkflowEdge, "workflow_id" | "data_type" | "created_at"> {
  return {
    id: edge.id,
    source_node_id: edge.source_node_id,
    source_port_id: edge.source_port_id,
    target_node_id: edge.target_node_id,
    target_port_id: edge.target_port_id,
    edge_type: edge.edge_type,
  };
}

export function captureGraphState(
  nodes: WorkflowNode[],
  configs: WorkflowNodeConfig[],
  edges: WorkflowEdge[],
): GraphState {
  return {
    nodes: deepClone(nodes),
    configs: deepClone(configs),
    edges: deepClone(edges),
  };
}

export function mergeCanvasPages(pages: WorkflowCanvasData[]): WorkflowCanvasData {
  const last = pages[pages.length - 1];
  if (!last) {
    throw new Error("no workflow canvas page");
  }
  return {
    workflow: last.workflow,
    nodes: pages.flatMap((page) => page.nodes),
    node_configs: pages.flatMap((page) => page.node_configs),
    edges: pages.flatMap((page) => page.edges),
  };
}

export function definitionMap(definitions: NodeDefinition[]): Map<string, NodeDefinition> {
  return new Map(definitions.map((definition) => [definition.id, definition]));
}

export function configurationBytes(config: WorkflowNodeConfig | WorkflowNodeConfigInput): number {
  const payload = JSON.stringify({
    parameters: config.parameters,
    input_config: config.input_config,
    output_config: config.output_config,
  });
  return new TextEncoder().encode(payload).length;
}

export function localStructuralErrors(
  nodes: WorkflowNode[],
  configs: WorkflowNodeConfig[],
  edges: WorkflowEdge[],
  definitions: Map<string, NodeDefinition>,
): string[] {
  const errors: string[] = [];
  const nodeMap = new Map(nodes.map((node) => [node.id, node]));
  const configMap = new Map(configs.map((config) => [config.node_id, config]));
  const duplicateEdges = new Set<string>();

  for (const node of nodes) {
    const definition = definitions.get(node.node_type_id);
    const config = configMap.get(node.id);
    if (!definition) {
      errors.push(`节点“${node.name}”的类型未注册`);
      continue;
    }
    if (!config) {
      errors.push(`节点“${node.name}”缺少配置`);
      continue;
    }
    if (configurationBytes(config) > definition.max_config_bytes) {
      errors.push(`节点“${node.name}”配置超过 ${definition.max_config_bytes} 字节`);
    }
    if (config.text_content.length > 32_768) {
      errors.push(`节点“${node.name}”文本超过 32,768 字符`);
    }
    if (definition.reference_required && !node.business_ref) {
      errors.push(`节点“${node.name}”尚未选择${definition.name}业务对象`);
    }
    if (node.business_ref && !node.business_ref.resolved) {
      errors.push(`节点“${node.name}”的业务引用已失效，请重新选择`);
    }
  }

  for (const edge of edges) {
    const source = nodeMap.get(edge.source_node_id);
    const target = nodeMap.get(edge.target_node_id);
    if (!source || !target) {
      errors.push("连接端点节点不存在");
      continue;
    }
    if (source.id === target.id) {
      errors.push("节点不能连接到自身");
    }
    const sourcePort = definitions
      .get(source.node_type_id)
      ?.outputs.find((port) => port.id === edge.source_port_id);
    const targetPort = definitions
      .get(target.node_type_id)
      ?.inputs.find((port) => port.id === edge.target_port_id);
    if (!sourcePort || !targetPort) {
      errors.push("连接端口不存在");
      continue;
    }
    if (!isPortCompatible(sourcePort.data_type, targetPort.data_type)) {
      errors.push(`${sourcePort.data_type} 不能连接到 ${targetPort.data_type}`);
    }
    const key = [
      edge.source_node_id,
      edge.source_port_id,
      edge.target_node_id,
      edge.target_port_id,
    ].join("|");
    if (duplicateEdges.has(key)) errors.push("存在重复连接");
    duplicateEdges.add(key);
  }
  return [...new Set(errors)];
}

export function cloneSelection(
  selectedNodes: WorkflowNode[],
  configs: WorkflowNodeConfig[],
  edges: WorkflowEdge[],
) {
  const selectedIds = new Set(selectedNodes.map((node) => node.id));
  return {
    nodes: deepClone(selectedNodes),
    configs: deepClone(configs.filter((config) => selectedIds.has(config.node_id))),
    edges: deepClone(
      edges.filter(
        (edge) => selectedIds.has(edge.source_node_id) && selectedIds.has(edge.target_node_id),
      ),
    ),
  };
}

export function materializeClipboard(
  clipboard: ReturnType<typeof cloneSelection>,
  workflowId: string,
  position?: { x: number; y: number },
  now = new Date().toISOString(),
) {
  const idMap = new Map<string, string>();
  for (const node of clipboard.nodes) idMap.set(node.id, createId());
  const nodes: WorkflowNode[] = clipboard.nodes.map((node, index) => ({
    ...deepClone(node),
    id: idMap.get(node.id)!,
    workflow_id: workflowId,
    name: `${node.name} 副本`,
    position: {
      x: node.position.x + (position ? position.x - node.position.x : 48),
      y: node.position.y + (position ? position.y - node.position.y : 48) + index * 4,
    },
    parent_node_id: node.parent_node_id ? (idMap.get(node.parent_node_id) ?? null) : null,
    created_at: now,
    updated_at: now,
  }));
  const configs: WorkflowNodeConfig[] = clipboard.configs.map((config) => ({
    ...deepClone(config),
    node_id: idMap.get(config.node_id)!,
    workflow_id: workflowId,
    config_revision: 1,
    created_at: now,
    updated_at: now,
  }));
  const edges: WorkflowEdge[] = clipboard.edges.map((edge) => ({
    ...deepClone(edge),
    id: createId(),
    workflow_id: workflowId,
    source_node_id: idMap.get(edge.source_node_id)!,
    target_node_id: idMap.get(edge.target_node_id)!,
    created_at: now,
  }));
  return { nodes, configs, edges };
}
