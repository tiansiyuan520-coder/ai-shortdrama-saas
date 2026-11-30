export type ProductNavigationItem = {
  key: "projects" | "tasks" | "account";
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
  label: "项目库",
  disabled: false,
  routeName: "projects",
  activeRoutes: [
    "projects",
    "project-detail",
    "project-director",
    "project-workbench",
    "project-scripts",
    "project-story",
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
    "project-workflows",
    "project-workflow-editor",
    "project-agent",
    "project-agent-admin",
  ],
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

export function buildProductNavigation(projectId?: string | null): ProductNavigation {
  void projectId;
  return { main: [projectItem, tasksItem], account: accountItem };
}

export function isProductNavigationItemActive(
  item: ProductNavigationItem,
  activeRoute: string,
): boolean {
  return item.activeRoutes?.includes(activeRoute) ?? false;
}
