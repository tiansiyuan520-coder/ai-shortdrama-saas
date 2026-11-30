import type { StyleCatalogItem, StyleMedia } from "./types";

export const STYLE_DIMENSION_LABELS: Record<string, string> = {
  COLOR: "色彩",
  LIGHTING: "光线",
  MATERIAL: "材质",
  PROPORTION: "人物比例",
  CAMERA: "镜头语言",
  RENDER: "渲染特征",
  TONE: "气质",
};

export const STYLE_MEDIA_ROLE_LABELS: Record<StyleMedia["media_role"], string> = {
  COVER: "完整样例",
  CHARACTER: "角色与动作",
  SCENE: "场景与构图",
  ATMOSPHERE: "氛围与光线",
};

export function deterministicBadges(item: StyleCatalogItem): string[] {
  const badges: string[] = [];
  if (item.ai_recommended) badges.push("AI 推荐");
  if (item.beginner_friendly) badges.push("适合新手");
  if (item.popular) badges.push("热门");
  return badges;
}

export function styleSampleNotice(item: StyleCatalogItem): string {
  if (item.production_type === "ANIME_3D") {
    return "这里展示的是经人工分类核验的 3D 视觉样例，不是二维图片或 3D 白模预演；真实 3D 渲染制作仍未开放。";
  }
  if (item.production_type === "MOTION_COMIC") {
    return "这里展示的是动态漫的二维画面与分格方向，不代表已经生成动态视频。";
  }
  return "这里展示的是开发期视觉方向样例，不代表已经生成正式成片。";
}
