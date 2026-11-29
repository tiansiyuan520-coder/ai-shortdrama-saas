import { mount } from "@vue/test-utils";
import { describe, expect, it } from "vitest";

import AgentRunState from "./AgentRunState.vue";

describe("AgentRunState", () => {
  it("shows waiting approval and exposes cancellation for an active run", async () => {
    const wrapper = mount(AgentRunState, {
      props: { status: "waiting_approval", approvalCount: 2 },
    });

    expect(wrapper.text()).toContain("等待确认");
    expect(wrapper.text()).toContain("2 项待确认");
    await wrapper.get("button").trigger("click");
    expect(wrapper.emitted("cancel")).toHaveLength(1);
  });

  it("does not expose cancellation after completion", () => {
    const wrapper = mount(AgentRunState, { props: { status: "completed" } });

    expect(wrapper.text()).toContain("已完成");
    expect(wrapper.find("button").exists()).toBe(false);
  });
});
