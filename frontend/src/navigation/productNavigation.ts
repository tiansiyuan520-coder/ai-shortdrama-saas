export type ProductNavigationItem = {
  key: "projects" | "assets" | "workflows" | "tasks" | "ai" | "account";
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
  activeRoutes: ["projects", "project-detail", "project-scripts", "project-episodes"],
};

const tasksItem: ProductNavigationItem = {
  key: "tasks",
  mark: "任",
  label: "任务",
  hint: "即将开放",
  disabled: true,
};

const aiItem: ProductNavigationItem = {
  key: "ai",
  mark: "AI",
  label: "助手",
  disabled: true,
  hint: "先选择项目",
};

const accountItem: ProductNavigationItem = {
  key: "account",
  mark: "PL",
  label: "账户",
  hint: "未开放",
  disabled: true,
};

export function buildProductNavigation(projectId?: string | null): ProductNavigation {
  const main: ProductNavigationItem[] = [projectItem];

  if (projectId) {
    main.push(
      {
        key: "assets",
        mark: "资",
        label: "资产",
        disabled: false,
        routeName: "project-characters",
        requiresProject: true,
        activeRoutes: ["project-characters", "project-scenes", "project-props", "project-media"],
      },
      {
        key: "workflows",
        mark: "流",
        label: "工作流",
        disabled: false,
        routeName: "project-workflows",
        requiresProject: true,
        activeRoutes: ["project-workflows", "project-workflow-editor"],
      },
      {
        key: "ai",
        mark: "AI",
        label: "助手",
        hint: "开发版",
        disabled: false,
        routeName: "project-agent",
        requiresProject: true,
        activeRoutes: ["project-agent", "project-agent-admin"],
      },
    );
  }

  main.push(tasksItem);
  if (!projectId) {
    main.push(aiItem);
  }
  return { main, account: accountItem };
}

export function isProductNavigationItemActive(
  item: ProductNavigationItem,
  activeRoute: string,
): boolean {
  return item.activeRoutes?.includes(activeRoute) ?? false;
}
