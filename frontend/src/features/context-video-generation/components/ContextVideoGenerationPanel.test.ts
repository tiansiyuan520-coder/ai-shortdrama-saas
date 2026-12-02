import { flushPromises, mount } from "@vue/test-utils";
import { describe, expect, it, vi } from "vitest";
import { nextTick } from "vue";

import { contextVideoGenerationApi } from "../api";
import type { ContextVideoCapability } from "../types";
import ContextVideoGenerationPanel from "./ContextVideoGenerationPanel.vue";

function capability(): ContextVideoCapability {
  return {
    models: [
      {
        id: "video-model",
        provider_key: "simulated_video",
        model_key: "simulated-video-v1",
        provider_model_key: "simulated-video-v1",
        endpoint_url: "",
        display_name: "本地模拟视频",
        verification_status: "VERIFIED",
        pricing_status: "SIMULATED_NO_CHARGE",
        enabled: true,
        project_enabled: true,
        provider_configured: true,
        default: true,
        available: true,
        simulation_only: true,
        unavailable_reason: null,
        capability_snapshot: {
          media_type: "VIDEO",
          generation_modes: ["TEXT_TO_VIDEO"],
          input_modalities: ["TEXT"],
          size_options: [{ label: "16:9", width: 960, height: 540 }],
          duration_options_seconds: [5],
          fps_options: [30],
          audio_options: [true],
          video_count_options: [1],
          seed_supported: false,
          output_formats: ["mp4"],
          reference_images: false,
          supports_first_last_frames: false,
          pricing_note: "SIMULATED_NO_CHARGE",
          real_provider: false,
          simulation_only: true,
          external_network_required: false,
          capability_verified: false,
        },
      },
    ],
    total_models: 1,
    default_model_id: "video-model",
    simulation_enabled: true,
    production_blocked: false,
    external_video_provider_calls_allowed: false,
    cost_status: "SIMULATED_NO_CHARGE",
    cost_note: "本地模拟不计费",
    estimated_time_note: "由 Provider 决定",
    supported_target_types: ["SHOT", "STORYBOARD"],
    supported_purposes: ["SHOT_VIDEO_CLIP", "STORYBOARD_VIDEO_PREVIEW"],
    supported_generation_modes: ["TEXT_TO_VIDEO"],
    supported_parameters: ["width", "height", "duration_seconds", "fps", "audio_enabled"],
  };
}

describe("ContextVideoGenerationPanel canvas confirmation", () => {
  it("labels SIMULATED submissions as creating a mock task", async () => {
    vi.spyOn(contextVideoGenerationApi, "capability").mockResolvedValue(capability());
    vi.spyOn(contextVideoGenerationApi, "listJobs").mockResolvedValue({ items: [], total: 0 });

    const wrapper = mount(ContextVideoGenerationPanel, {
      props: {
        projectId: "project-1",
        target: {
          targetType: "SHOT",
          targetId: "shot-1",
          targetVersionId: "shot-version-1",
          targetLabel: "镜头 · 镜头03",
          versionLabel: "v1",
          missingReason: null,
        },
        projectMedia: [],
        requireConfirmation: true,
        embedded: true,
      },
      global: { stubs: { RouterLink: true } },
    });
    await flushPromises();

    await wrapper.get(".context-video-panel textarea").setValue("雨夜镜头缓慢推进");
    await nextTick();
    const preview = wrapper
      .findAll("button")
      .find((button) => button.text().includes("预览并确认"));
    expect(preview).toBeTruthy();
    await preview?.trigger("click");
    await nextTick();

    const confirmation = wrapper.get("[data-testid='context-video-confirmation']");
    expect(confirmation.text()).toContain("SIMULATED · 非真实视频模型");
    expect(confirmation.text()).toContain("格式 MP4");
    expect(wrapper.get(".context-video-confirm__actions button").text()).toBe("确认创建模拟任务");

    wrapper.unmount();
    vi.restoreAllMocks();
  });
});
