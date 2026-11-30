export type ProjectWorkspaceGroupKey = "overview" | "director" | "workbench" | "canvas";

export type ProjectWorkspaceLink = {
  label: string;
  routeName: string;
  activeRoutes: string[];
};

export type ProjectWorkspaceGroup = {
  key: ProjectWorkspaceGroupKey;
  label: string;
  routeName: string;
  activeRoutes: string[];
  children: ProjectWorkspaceLink[];
};

export const PROJECT_WORKSPACE_GROUPS: ProjectWorkspaceGroup[] = [
  {
    key: "overview",
    label: "项目概览",
    routeName: "project-detail",
    activeRoutes: ["project-detail"],
    children: [],
  },
  {
    key: "director",
    label: "AI 导演",
    routeName: "project-director",
    activeRoutes: ["project-director", "project-agent"],
    children: [
      {
        label: "导演台",
        routeName: "project-director",
        activeRoutes: ["project-director"],
      },
      {
        label: "AI 助手",
        routeName: "project-agent",
        activeRoutes: ["project-agent"],
      },
    ],
  },
  {
    key: "workbench",
    label: "标准制作台",
    routeName: "project-workbench",
    activeRoutes: [
      "project-workbench",
      "project-story",
      "project-scripts",
      "project-episodes",
      "project-episode-outline",
      "project-episode-script",
      "project-storyboard",
      "project-completeness",
      "project-media-generation",
      "project-characters",
      "project-scenes",
      "project-props",
      "project-media",
      "project-professional-assets",
      "project-asset-detail",
      "project-production-review",
      "project-production-tasks",
      "project-exports",
      "project-agent-admin",
    ],
    children: [
      {
        label: "制作阶段",
        routeName: "project-workbench",
        activeRoutes: ["project-workbench"],
      },
      {
        label: "故事与源文",
        routeName: "project-story",
        activeRoutes: ["project-story"],
      },
      {
        label: "剧本",
        routeName: "project-scripts",
        activeRoutes: ["project-scripts"],
      },
      {
        label: "分集",
        routeName: "project-episodes",
        activeRoutes: ["project-episodes", "project-episode-outline", "project-episode-script"],
      },
      {
        label: "解析与连续性",
        routeName: "project-completeness",
        activeRoutes: ["project-completeness"],
      },
      {
        label: "分镜",
        routeName: "project-storyboard",
        activeRoutes: ["project-storyboard"],
      },
      {
        label: "AI 生成",
        routeName: "project-media-generation",
        activeRoutes: ["project-media-generation"],
      },
      {
        label: "角色",
        routeName: "project-characters",
        activeRoutes: ["project-characters"],
      },
      {
        label: "场景",
        routeName: "project-scenes",
        activeRoutes: ["project-scenes"],
      },
      {
        label: "道具",
        routeName: "project-props",
        activeRoutes: ["project-props"],
      },
      {
        label: "素材",
        routeName: "project-media",
        activeRoutes: ["project-media"],
      },
      {
        label: "专业资料",
        routeName: "project-professional-assets",
        activeRoutes: ["project-professional-assets"],
      },
      {
        label: "制作审核",
        routeName: "project-production-review",
        activeRoutes: ["project-production-review"],
      },
      {
        label: "制作任务",
        routeName: "project-production-tasks",
        activeRoutes: ["project-production-tasks"],
      },
      {
        label: "交付导出",
        routeName: "project-exports",
        activeRoutes: ["project-exports"],
      },
      {
        label: "项目设置与诊断",
        routeName: "project-agent-admin",
        activeRoutes: ["project-agent-admin"],
      },
    ],
  },
  {
    key: "canvas",
    label: "无限画布",
    routeName: "project-workflows",
    activeRoutes: ["project-workflows", "project-workflow-editor"],
    children: [
      {
        label: "全部画布",
        routeName: "project-workflows",
        activeRoutes: ["project-workflows", "project-workflow-editor"],
      },
    ],
  },
];

export function resolveProjectWorkspaceGroup(routeName: string): ProjectWorkspaceGroup | null {
  return PROJECT_WORKSPACE_GROUPS.find((group) => group.activeRoutes.includes(routeName)) ?? null;
}

export function resolveProjectWorkspaceChild(
  group: ProjectWorkspaceGroup | null,
  routeName: string,
): ProjectWorkspaceLink | null {
  return group?.children.find((child) => child.activeRoutes.includes(routeName)) ?? null;
}
