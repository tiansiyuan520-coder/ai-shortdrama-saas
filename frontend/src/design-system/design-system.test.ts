import { flushPromises, mount, type VueWrapper } from "@vue/test-utils";
import { afterEach, describe, expect, it } from "vitest";
import { defineComponent, nextTick, ref } from "vue";

import { UiAlert, UiButton, UiDialog, UiInput, UiStatusBadge, UiTabs } from "./index";

let wrapper: VueWrapper | null = null;

afterEach(() => {
  wrapper?.unmount();
  wrapper = null;
  document.body.className = "";
  document.body.innerHTML = "";
});

describe("design system components", () => {
  it("exposes disabled and loading button states", () => {
    wrapper = mount(UiButton, {
      props: { disabled: true },
      slots: { default: "不可用" },
    });
    const disabledButton = wrapper.get("button");
    expect(disabledButton.attributes("disabled")).toBeDefined();

    wrapper = mount(UiButton, {
      props: { loading: true },
      slots: { default: "保存中" },
    });
    expect(wrapper.get("button").attributes("aria-busy")).toBe("true");
    expect(wrapper.get("button").attributes("disabled")).toBeDefined();
    expect(wrapper.find(".ui-spinner").exists()).toBe(true);

    wrapper = mount(UiButton, {
      props: { iconOnly: true, ariaLabel: "关闭" },
      slots: { default: "×" },
    });
    expect(wrapper.get("button").attributes("aria-label")).toBe("关闭");
  });

  it("shows field hints and text errors with accessible descriptions", () => {
    wrapper = mount(UiInput, {
      props: {
        label: "项目名称",
        modelValue: "",
        hint: "用于项目列表标题。",
        error: "项目名称不能为空。",
        required: true,
      },
    });

    expect(wrapper.text()).toContain("用于项目列表标题。");
    expect(wrapper.text()).toContain("项目名称不能为空。");
    expect(wrapper.get("input").attributes("aria-invalid")).toBe("true");
    expect(wrapper.get("input").attributes("aria-describedby")).toContain(
      wrapper.get(".ui-field__message--error").attributes("id"),
    );
  });

  it("closes a dialog with Escape and returns focus to the trigger", async () => {
    const DialogHarness = defineComponent({
      components: { UiDialog },
      setup() {
        const open = ref(false);
        return { open };
      },
      template: `
        <div>
          <button id="dialog-trigger" type="button" @click="open = true">打开</button>
          <UiDialog
            :open="open"
            title="示例弹窗"
            description="测试键盘关闭。"
            @close="open = false"
          >
            <button type="button">弹窗内容</button>
          </UiDialog>
        </div>
      `,
    });

    wrapper = mount(DialogHarness, {
      attachTo: document.body,
      global: { stubs: { teleport: true } },
    });
    const trigger = wrapper.get("#dialog-trigger");
    const triggerElement = trigger.element as HTMLElement;
    triggerElement.focus();
    await trigger.trigger("click");
    await nextTick();
    await flushPromises();

    const dialog = wrapper.get('[role="dialog"]');
    expect(dialog.attributes("aria-modal")).toBe("true");
    expect(dialog.attributes("aria-labelledby")).toBe(
      wrapper.get(".ui-dialog__title").attributes("id"),
    );
    expect(document.activeElement).toBe(wrapper.get('[aria-label="关闭弹窗"]').element);

    document.dispatchEvent(new KeyboardEvent("keydown", { key: "Escape" }));
    await nextTick();
    expect(wrapper.find('[role="dialog"]').exists()).toBe(false);
    expect(document.activeElement).toBe(triggerElement);
  });

  it("moves tabs with arrow keys and skips disabled tabs", async () => {
    const TabsHarness = defineComponent({
      components: { UiTabs },
      setup() {
        const activeTab = ref("overview");
        const tabs = [
          { id: "overview", label: "概览" },
          { id: "disabled", label: "禁用", disabled: true },
          { id: "assets", label: "资产" },
        ];
        return { activeTab, tabs };
      },
      template: '<UiTabs v-model="activeTab" :tabs="tabs" />',
    });
    wrapper = mount(TabsHarness);
    const firstTab = wrapper.findAll('[role="tab"]')[0];
    expect(firstTab).toBeDefined();

    await firstTab!.trigger("keydown", { key: "ArrowRight" });
    expect(wrapper.findAll('[role="tab"]')[2]!.attributes("aria-selected")).toBe("true");
  });

  it("closes an alert and keeps status meaning visible without color alone", async () => {
    wrapper = mount(UiAlert, {
      props: { tone: "error", title: "保存失败", message: "请重试。", closable: true },
    });
    expect(wrapper.get(".ui-alert").attributes("role")).toBe("alert");
    expect(wrapper.text()).toContain("!");

    wrapper = mount(UiStatusBadge, {
      props: { tone: "success", label: "已完成" },
    });
    expect(wrapper.text()).toContain("✓");
    expect(wrapper.text()).toContain("已完成");

    wrapper = mount(UiAlert, {
      props: { tone: "error", title: "保存失败", message: "请重试。", closable: true },
    });
    await wrapper.get('[aria-label="关闭提示"]').trigger("click");
    expect(wrapper.find(".ui-alert").exists()).toBe(false);
    expect(wrapper.emitted("close")).toHaveLength(1);
  });
});
