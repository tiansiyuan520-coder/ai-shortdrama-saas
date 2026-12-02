import { mount } from "@vue/test-utils";
import { describe, expect, it, vi } from "vitest";
import { ref } from "vue";

import { agentApi } from "../agent/api";
import CanvasNodeCard from "./CanvasNodeCard.vue";
import CanvasContextChips from "./CanvasContextChips.vue";
import { saveBeforeCanvasSwitch } from "./canvasPersistence";
import { useCanvasAgentSession } from "./useCanvasAgentSession";
import type { WorkflowNode } from "../workflows/types";

describe("Canvas + Agent V1 components", () => {
  it("renders business projection on CanvasNodeCard without exposing UUID or not_executable", () => {
    const node: WorkflowNode = {
      id: "11111111-2222-3333-4444-555555555555",
      workflow_id: "aaaaaaaa-bbbb-cccc-dddd-eeeeeeeeeeee",
      node_type_id: "business.shot",
      node_type_version: 1,
      name: "镜头03",
      position: { x: 100, y: 120 },
      width: 260,
      height: 140,
      z_index: 0,
      parent_node_id: null,
      business_ref: {
        kind: "shot",
        id: "99999999-8888-7777-6666-555555555555",
        resolved: true,
        label: "镜头03",
      },
      business_projection: {
        target_type: "SHOT",
        target_id: "99999999-8888-7777-6666-555555555555",
        name: "镜头03",
        business_type_label: "镜头",
        version_label: "v4",
        version_id: "77777777-6666-5555-4444-333333333333",
        status: "ACTIVE",
        thumbnail_url: null,
        output_count: 2,
        route: "/projects/p1/storyboard",
        episode_id: "ep1",
        episode_label: "EP03",
      },
      execution_status: "not_executable",
      revision: 1,
      created_at: "2026-12-02T00:00:00Z",
      updated_at: "2026-12-02T00:00:00Z",
    };

    const wrapper = mount(CanvasNodeCard, {
      props: { node, selected: true, highlighted: true },
    });

    const text = wrapper.text();
    expect(text).toContain("镜头03");
    expect(text).toContain("镜头");
    expect(text).toContain("v4");
    expect(text).toContain("EP03");
    expect(text).toContain("2 个输出");
    expect(text).not.toContain("11111111-2222");
    expect(text).not.toContain("不可执行");
    expect(text).not.toContain("not_executable");
    expect(wrapper.attributes("data-highlighted")).toBe("true");
  });

  it("renders implicit context label and removable @mentions in CanvasContextChips", async () => {
    const wrapper = mount(CanvasContextChips, {
      props: {
        episodeLabel: "EP03",
        canvasName: "主创作画布",
        selectedNodeLabel: "镜头03",
        selectedNodeVersion: "v4",
        mentions: [
          {
            key: "ASSET:a1",
            target_type: "ASSET",
            target_id: "a1",
            label: "林夏",
            typeLabel: "角色",
            sourceLabel: "项目资料",
          },
        ],
      },
    });

    expect(wrapper.get("[data-testid='canvas-implicit-context']").text()).toContain(
      "EP03 / 主创作画布 / 镜头03 v4",
    );
    expect(wrapper.text()).toContain("@角色");
    expect(wrapper.text()).toContain("林夏");

    await wrapper.get("button[aria-label='移除引用']").trigger("click");
    expect(wrapper.emitted("removeMention")).toEqual([["ASSET:a1"]]);
  });

  it("renders real generated video candidate metadata and SIMULATED boundary", () => {
    const node: WorkflowNode = {
      id: "candidate-node",
      workflow_id: "wf-1",
      node_type_id: "business.media",
      node_type_version: 1,
      name: "镜头03 · 视频候选 1",
      position: { x: 440, y: 120 },
      width: 260,
      height: 176,
      z_index: 1,
      parent_node_id: null,
      business_ref: {
        kind: "media",
        id: "media-output",
        resolved: true,
        label: "镜头03 · 视频候选 1",
      },
      business_projection: {
        target_type: "MEDIA",
        target_id: "media-output",
        name: "镜头03 · 视频候选 1",
        business_type_label: "素材",
        version_label: null,
        version_id: null,
        status: "active",
        thumbnail_url: "/api/v1/media/media-output/content",
        output_count: 1,
        route: "/projects/p1/media",
        episode_id: null,
        episode_label: null,
        generation: {
          job_id: "job-1",
          task_id: "task-1",
          output_id: "output-1",
          media_type: "VIDEO",
          model_key: "simulated-video-v1",
          model_display_name: "本地模拟视频 · 非真实 Provider",
          provider_key: "simulated_video",
          width: 960,
          height: 540,
          duration_seconds: 5,
          fps: 30,
          audio_enabled: true,
          status: "SIMULATED_SUCCEEDED",
          simulation_only: true,
          cost_status: "SIMULATED_NO_CHARGE",
          adoption_status: "PENDING",
          adoption_role: null,
        },
      },
      generation_source: {
        source_node_id: "shot-node",
        source_node_name: "镜头03",
        source_version_label: "v1",
        relation_label: "来源：镜头03 v1",
      },
      execution_status: "not_executable",
      revision: 1,
      created_at: "2026-12-02T00:00:00Z",
      updated_at: "2026-12-02T00:00:00Z",
    };

    const wrapper = mount(CanvasNodeCard, { props: { node } });
    expect(wrapper.find("video").attributes("src")).toBe("/api/v1/media/media-output/content");
    expect(wrapper.text()).toContain("视频候选");
    expect(wrapper.text()).toContain("本地模拟视频 · 非真实 Provider");
    expect(wrapper.text()).toContain("960×540");
    expect(wrapper.text()).toContain("5s");
    expect(wrapper.text()).toContain("SIMULATED");
    expect(wrapper.text()).toContain("待确认");
    expect(wrapper.text()).toContain("来源：镜头03 v1");
  });

  it("shares one Agent Session across bottom composer and floating window without creating duplicates", async () => {
    const createSpy = vi.spyOn(agentApi, "createSession").mockResolvedValue({
      id: "sess-1",
      project_id: "proj-1",
      user_ref: "dev",
      profile_slug: "director",
      title: "画布协作对话",
      status: "created",
      model_policy: { provider: "openai", model: "gpt-4o-mini" },
      tool_scope_snapshot: ["canvas.get_state", "canvas.create_reference_node"],
      skill_allowlist: ["episode-planning"],
      budget_limit_tokens: 100000,
      production_type: "LIVE_ACTION",
      generation_route: "STANDARD",
      capability_status: "AVAILABLE",
      context: [],
      created_at: "2026-12-02T00:00:00Z",
      updated_at: "2026-12-02T00:00:00Z",
    });
    const postSpy = vi.spyOn(agentApi, "postMessage").mockResolvedValue({
      message: {
        id: "msg-1",
        session_id: "sess-1",
        run_id: "run-1",
        role: "user",
        content: "添加引用节点",
        created_at: "2026-12-02T00:00:00Z",
      },
      run: {
        id: "run-1",
        project_id: "proj-1",
        session_id: "sess-1",
        parent_run_id: null,
        profile_slug: "director",
        goal: "添加引用节点",
        status: "completed",
        plan: {},
        result_summary: "",
        model_policy: {},
        tool_scope_snapshot: [],
        input_tokens: 0,
        output_tokens: 0,
        attempt_count: 1,
        created_at: "2026-12-02T00:00:00Z",
        updated_at: "2026-12-02T00:00:00Z",
        started_at: null,
        finished_at: null,
        cancel_requested_at: null,
      },
    });

    const state = useCanvasAgentSession({
      projectId: ref("proj-1"),
      workflowId: ref("wf-1"),
      workflowRevision: ref(2),
      currentEpisodeId: ref("ep-1"),
      selectedNodeIds: ref(["node-1"]),
    });

    expect(state.floatingPref.value.open).toBe(false);
    state.addMention({
      key: "CANVAS_NODE:node-1",
      target_type: "CANVAS_NODE",
      target_id: "node-1",
      target_version_id: null,
      label: "镜头03",
      typeLabel: "镜头",
      sourceLabel: "当前画布",
    });
    state.addMention({
      key: "MEDIA:media-1",
      target_type: "MEDIA",
      target_id: "media-1",
      label: "雨夜参考.png",
      typeLabel: "图片",
      sourceLabel: "项目素材",
    });
    state.composerDraft.value = "添加引用节点";
    await state.sendMessage();

    expect(createSpy).toHaveBeenCalledTimes(1);
    expect(postSpy).toHaveBeenCalledTimes(1);
    expect(state.activeSession.value?.id).toBe("sess-1");
    expect(state.floatingPref.value.open).toBe(true);
    const canvasContext = postSpy.mock.calls[0]?.[3];
    const nodeContext = canvasContext?.explicit_contexts?.find(
      (item) => item.target_type === "CANVAS_NODE",
    );
    expect(nodeContext).toBeTruthy();
    expect(nodeContext).not.toHaveProperty("target_version_id");
    expect(canvasContext?.explicit_contexts?.some((item) => item.target_type === "MEDIA")).toBe(
      true,
    );

    // Closing floating window keeps session; sending again reuses sess-1
    state.closeFloatingWindow();
    expect(state.floatingPref.value.open).toBe(false);
    expect(state.activeSession.value?.id).toBe("sess-1");

    state.composerDraft.value = "第二条消息";
    await state.sendMessage();
    expect(createSpy).toHaveBeenCalledTimes(1);
    expect(postSpy).toHaveBeenCalledTimes(2);
    expect(state.floatingPref.value.open).toBe(true);

    vi.restoreAllMocks();
  });

  it("saves a dragged canvas before switching and stays put when save fails", async () => {
    const save = vi.fn().mockResolvedValue(false);
    const commitSwitch = vi.fn().mockResolvedValue(undefined);
    const onSaveFailed = vi.fn();

    const switched = await saveBeforeCanvasSwitch({
      hasUnsavedChanges: true,
      save,
      commitSwitch,
      onSaveFailed,
    });

    expect(switched).toBe(false);
    expect(save).toHaveBeenCalledWith();
    expect(commitSwitch).not.toHaveBeenCalled();
    expect(onSaveFailed).toHaveBeenCalledTimes(1);
  });

  it("surfaces refresh failures and coalesces event-triggered refresh storms", async () => {
    vi.useFakeTimers();
    const getRunSpy = vi.spyOn(agentApi, "getRun").mockRejectedValue(new Error("network down"));
    const listStepsSpy = vi.spyOn(agentApi, "listSteps").mockResolvedValue([]);
    const listLinksSpy = vi.spyOn(agentApi, "listBusinessLinks").mockResolvedValue([]);
    const listApprovalsSpy = vi.spyOn(agentApi, "listApprovals").mockResolvedValue([]);

    const state = useCanvasAgentSession({
      projectId: ref("proj-1"),
      workflowId: ref("wf-1"),
      workflowRevision: ref(2),
      currentEpisodeId: ref("ep-1"),
      selectedNodeIds: ref([]),
    });

    for (let index = 0; index < 8; index += 1) {
      state.refreshRunArtifacts("run-refresh");
    }
    await vi.advanceTimersByTimeAsync(800);

    expect(getRunSpy.mock.calls.length).toBeLessThanOrEqual(2);
    expect(listStepsSpy).toHaveBeenCalled();
    expect(listLinksSpy).toHaveBeenCalled();
    expect(listApprovalsSpy).toHaveBeenCalled();
    expect(state.refreshError.value).toContain("Agent 状态刷新失败");
    expect(state.refreshError.value).toContain("正在保留当前画布并自动重试");

    vi.useRealTimers();
    vi.restoreAllMocks();
  });
});
