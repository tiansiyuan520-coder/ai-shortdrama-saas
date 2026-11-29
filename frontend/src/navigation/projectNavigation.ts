export type ProjectWorkspaceGroupKey = "overview" | "create" | "assets" | "assistant" | "advanced";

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
    label: "概览",
    routeName: "project-detail",
    activeRoutes: ["project-detail"],
    children: [],
  },
  {
    key: "create",
    label: "创作",
    routeName: "project-scripts",
    activeRoutes: ["project-scripts", "project-episodes"],
    children: [
      {
        label: "剧本",
        routeName: "project-scripts",
        activeRoutes: ["project-scripts"],
      },
      {
        label: "分集",
        routeName: "project-episodes",
        activeRoutes: ["project-episodes"],
      },
    ],
  },
  {
    key: "assets",
    label: "资产",
    routeName: "project-characters",
    activeRoutes: ["project-characters", "project-scenes", "project-props", "project-media"],
    children: [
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
    ],
  },
  {
    key: "assistant",
    label: "助手",
    routeName: "project-agent",
    activeRoutes: ["project-agent"],
    children: [
      {
        label: "Agent 工作室",
        routeName: "project-agent",
        activeRoutes: ["project-agent"],
      },
    ],
  },
  {
    key: "advanced",
    label: "高级",
    routeName: "project-workflows",
    activeRoutes: ["project-workflows", "project-workflow-editor", "project-agent-admin"],
    children: [
      {
        label: "工作流",
        routeName: "project-workflows",
        activeRoutes: ["project-workflows", "project-workflow-editor"],
      },
      {
        label: "AI 运行诊断",
        routeName: "project-agent-admin",
        activeRoutes: ["project-agent-admin"],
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
