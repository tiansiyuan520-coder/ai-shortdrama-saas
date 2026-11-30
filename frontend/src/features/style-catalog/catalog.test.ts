import { describe, expect, it } from "vitest";

import type { StyleCatalogItem } from "./types";
import { deterministicBadges, styleSampleNotice } from "./catalog";

function style(overrides: Partial<StyleCatalogItem> = {}): StyleCatalogItem {
  return {
    style_id: "style",
    style_key: "style",
    production_type: "LIVE_ACTION",
    version_id: "version",
    version_no: 1,
    name: "样例",
    one_line_description: "说明",
    color_palette: "色彩",
    lighting: "光线",
    materials: "材质",
    character_proportion: "比例",
    camera_language: "镜头",
    render_features: "渲染",
    recommendation_reason: "理由",
    ai_recommended: false,
    beginner_friendly: false,
    popular: false,
    sample_status: "DEVELOPMENT_SAMPLE",
    sample_verification_note: "开发期样例",
    commercial_clearance_status: "PENDING_REVIEW",
    cover: {
      id: "cover",
      media_role: "COVER",
      ordinal: 0,
      content_url: "/cover.jpg",
      preview_url: "/preview.jpg",
      alt_text: "封面",
      width: 960,
      height: 640,
      size_bytes: 1,
      sha256: "0".repeat(64),
      source_reference: "source",
      source_sha256: "1".repeat(64),
      rights_status: "USER_PROVIDED_PROTOTYPE_COMMERCIAL_CLEARANCE_PENDING",
      usage_note: "待复核",
    },
    references: [],
    genres: [],
    tags: [],
    ...overrides,
  };
}

describe("style catalog presentation", () => {
  it("only shows finite deterministic badges", () => {
    expect(deterministicBadges(style())).toEqual([]);
    expect(
      deterministicBadges(style({ ai_recommended: true, beginner_friendly: true, popular: true })),
    ).toEqual(["AI 推荐", "适合新手", "热门"]);
  });

  it("does not present 3D or motion-comic samples as finished generation", () => {
    expect(styleSampleNotice(style({ production_type: "ANIME_3D" }))).toContain(
      "真实 3D 渲染制作仍未开放",
    );
    expect(styleSampleNotice(style({ production_type: "MOTION_COMIC" }))).toContain(
      "不代表已经生成动态视频",
    );
  });
});
