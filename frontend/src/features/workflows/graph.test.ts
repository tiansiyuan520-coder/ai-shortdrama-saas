import { describe, expect, it } from "vitest";

import {
  cloneSelection,
  configurationBytes,
  isPortCompatible,
  localStructuralErrors,
  materializeClipboard,
} from "./graph";
import type { NodeDefinition, WorkflowEdge, WorkflowNode, WorkflowNodeConfig } from "./types";

function node(id: string, type: string, name: string): WorkflowNode {
  return {
    id,
    workflow_id: "workflow-a",
    node_type_id: type,
    node_type_version: 1,
    name,
    position: { x: 0, y: 0 },
    width: 270,
    height: 150,
    z_index: 0,
    parent_node_id: null,
    business_ref: null,
    execution_status: "not_executable",
    revision: 1,
    created_at: "2026-11-29T00:00:00Z",
    updated_at: "2026-11-29T00:00:00Z",
  };
}

function config(nodeId: string, text = ""): WorkflowNodeConfig {
  return {
    node_id: nodeId,
    workflow_id: "workflow-a",
    parameters: {},
    input_config: {},
    output_config: {},
    text_content: text,
    schema_version: 1,
    config_revision: 1,
    created_at: "2026-11-29T00:00:00Z",
    updated_at: "2026-11-29T00:00:00Z",
  };
}

const textDefinition: NodeDefinition = {
  id: "data.text",
  name: "文本",
  category_id: "text",
  description: "文本",
  icon: "text",
  version: 1,
  inputs: [
    {
      id: "text",
      name: "文本",
      direction: "input",
      data_type: "string",
      required: false,
      multiple: false,
      default: null,
      description: "",
      schema: {},
    },
  ],
  outputs: [
    {
      id: "text",
      name: "文本",
      direction: "output",
      data_type: "string",
      required: false,
      multiple: false,
      default: null,
      description: "",
      schema: {},
    },
  ],
  parameter_schema: {},
  default_parameters: {},
  display_config: {},
  business_ref_kind: null,
  reference_required: false,
  cycle_policy: "forbid",
  max_config_bytes: 65_536,
};

const outputDefinition: NodeDefinition = {
  ...textDefinition,
  id: "data.output",
  name: "输出",
  category_id: "io",
  inputs: [{ ...textDefinition.inputs[0]!, id: "value", data_type: "object" }],
  outputs: [],
};

describe("workflow graph helpers", () => {
  it("uses the same explicit port compatibility families as the backend", () => {
    expect(isPortCompatible("image", "media")).toBe(true);
    expect(isPortCompatible("script", "character")).toBe(false);
  });

  it("rejects self, duplicate, and incompatible connections before saving", () => {
    const first = node("node-a", "data.text", "文本一");
    const second = node("node-b", "data.text", "文本二");
    const output = node("node-c", "data.output", "输出");
    const definitions = new Map([
      ["data.text", textDefinition],
      ["data.output", outputDefinition],
    ]);
    const edges: WorkflowEdge[] = [
      {
        id: "edge-a",
        workflow_id: "workflow-a",
        source_node_id: "node-a",
        source_port_id: "text",
        target_node_id: "node-b",
        target_port_id: "text",
        edge_type: "dependency",
        data_type: "string",
        created_at: "2026-11-29T00:00:00Z",
      },
      {
        id: "edge-b",
        workflow_id: "workflow-a",
        source_node_id: "node-a",
        source_port_id: "text",
        target_node_id: "node-b",
        target_port_id: "text",
        edge_type: "dependency",
        data_type: "string",
        created_at: "2026-11-29T00:00:00Z",
      },
      {
        id: "edge-self",
        workflow_id: "workflow-a",
        source_node_id: "node-b",
        source_port_id: "text",
        target_node_id: "node-b",
        target_port_id: "text",
        edge_type: "dependency",
        data_type: "string",
        created_at: "2026-11-29T00:00:00Z",
      },
      {
        id: "edge-type",
        workflow_id: "workflow-a",
        source_node_id: "node-a",
        source_port_id: "text",
        target_node_id: "node-c",
        target_port_id: "value",
        edge_type: "dependency",
        data_type: "string",
        created_at: "2026-11-29T00:00:00Z",
      },
    ];
    const errors = localStructuralErrors(
      [first, second, output],
      [config(first.id), config(second.id, "文本"), config(output.id)],
      edges,
      definitions,
    );
    expect(errors).toEqual(
      expect.arrayContaining(["节点不能连接到自身", "存在重复连接", "string 不能连接到 object"]),
    );
  });

  it("remaps copied nodes, configs, and edges to new IDs", () => {
    const first = node("node-a", "data.text", "文本一");
    const second = node("node-b", "data.text", "文本二");
    const configs = [config(first.id, "一段文本"), config(second.id)];
    const edges: WorkflowEdge[] = [
      {
        id: "edge-a",
        workflow_id: "workflow-a",
        source_node_id: first.id,
        source_port_id: "text",
        target_node_id: second.id,
        target_port_id: "text",
        edge_type: "dependency",
        data_type: "string",
        created_at: "2026-11-29T00:00:00Z",
      },
    ];
    const selection = cloneSelection([first, second], configs, edges);
    const pasted = materializeClipboard(selection, "workflow-b", undefined, "2026-11-29T01:00:00Z");
    expect(new Set(pasted.nodes.map((item) => item.id)).size).toBe(2);
    expect(pasted.nodes.every((item) => !["node-a", "node-b"].includes(item.id))).toBe(true);
    expect(pasted.edges[0]?.id).not.toBe("edge-a");
    expect(pasted.edges[0]?.source_node_id).toBe(pasted.nodes[0]?.id);
    expect(pasted.edges[0]?.target_node_id).toBe(pasted.nodes[1]?.id);
    expect(pasted.configs.find((item) => item.node_id === pasted.nodes[0]?.id)?.text_content).toBe(
      "一段文本",
    );
    expect(configurationBytes(pasted.configs[0]!)).toBeLessThan(65_536);
  });
});
