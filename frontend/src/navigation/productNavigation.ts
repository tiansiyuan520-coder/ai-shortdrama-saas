export type ProductNavigationItem = {
  key:
    "projects" | "overview" | "director" | "workbench" | "canvas" | "assets" | "tasks" | "account";
  mark: string;
  label: string;
  hint?: string;
  disabled: boolean;
  routeName?: string;
  requiresProject?: boolean;
  activeRoutes?: string[];
};

export type ProductNavigation = {
  main: ProductNavigationItem[];
  account: ProductNavigationItem;
};

const projectItem: ProductNavigationItem = {
  key: "projects",
  mark: "项",
  label: "项目",
  disabled: false,
  routeName: "projects",
  activeRoutes: ["projects"],
};

const tasksItem: ProductNavigationItem = {
  key: "tasks",
  mark: "任",
  label: "任务中心",
  hint: "未开放",
  disabled: true,
};

const accountItem: ProductNavigationItem = {
  key: "account",
  mark: "PL",
  label: "账户",
  hint: "未开放",
  disabled: true,
};

const projectWorkspaceItems: ProductNavigationItem[] = [
  {
    key: "overview",
    mark: "概",
    label: "概览",
    disabled: false,
    routeName: "project-detail",
    requiresProject: true,
    activeRoutes: ["project-detail"],
  },
  {
    key: "director",
    mark: "导",
    label: "AI导演",
    disabled: false,
    routeName: "project-director",
    requiresProject: true,
    activeRoutes: ["project-director", "project-agent"],
  },
  {
    key: "workbench",
    mark: "制",
    label: "制作台",
    disabled: false,
    routeName: "project-workbench",
    requiresProject: true,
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
      "project-production-review",
      "project-production-tasks",
      "project-exports",
      "project-agent-admin",
    ],
  },
  {
    key: "canvas",
    mark: "画",
    label: "画布",
    disabled: false,
    routeName: "project-workflows",
    requiresProject: true,
    activeRoutes: ["project-workflows", "project-workflow-editor"],
  },
  {
    key: "assets",
    mark: "资",
    label: "资产",
    disabled: false,
    routeName: "project-characters",
    requiresProject: true,
    activeRoutes: [
      "project-characters",
      "project-scenes",
      "project-props",
      "project-media",
      "project-professional-assets",
      "project-asset-detail",
    ],
  },
  {
    key: "tasks",
    mark: "任",
    label: "任务",
    disabled: false,
    routeName: "project-production-tasks",
    requiresProject: true,
    activeRoutes: ["project-production-tasks"],
  },
];

export function buildProductNavigation(projectId?: string | null): ProductNavigation {
  return {
    main: projectId ? [projectItem, ...projectWorkspaceItems] : [projectItem, tasksItem],
    account: accountItem,
  };
}

export function isProductNavigationItemActive(
  item: ProductNavigationItem,
  activeRoute: string,
): boolean {
  return item.activeRoutes?.includes(activeRoute) ?? false;
}
