import { createRouter, createWebHistory } from "vue-router";

const router = createRouter({
  history: createWebHistory(),
  routes: [
    {
      path: "/",
      name: "projects",
      component: () => import("../pages/ProjectsPage.vue"),
      meta: { title: "项目工作台" },
    },
    {
      path: "/projects/:projectId",
      name: "project-detail",
      component: () => import("../pages/ProjectDetailPage.vue"),
      meta: { title: "项目概览" },
    },
    {
      path: "/projects/:projectId/scripts",
      name: "project-scripts",
      component: () => import("../pages/ScriptsPage.vue"),
      meta: { title: "剧本管理" },
    },
    {
      path: "/projects/:projectId/episodes",
      name: "project-episodes",
      component: () => import("../pages/EpisodesPage.vue"),
      meta: { title: "分集管理" },
    },
    {
      path: "/projects/:projectId/characters",
      name: "project-characters",
      component: () => import("../pages/AssetsPage.vue"),
      meta: { title: "角色管理" },
    },
    {
      path: "/projects/:projectId/scenes",
      name: "project-scenes",
      component: () => import("../pages/AssetsPage.vue"),
      meta: { title: "场景管理" },
    },
    {
      path: "/projects/:projectId/props",
      name: "project-props",
      component: () => import("../pages/AssetsPage.vue"),
      meta: { title: "道具管理" },
    },
    {
      path: "/projects/:projectId/media",
      name: "project-media",
      component: () => import("../pages/MediaPage.vue"),
      meta: { title: "素材管理" },
    },
    {
      path: "/projects/:projectId/workflows",
      name: "project-workflows",
      component: () => import("../pages/WorkflowsPage.vue"),
      meta: { title: "工作流" },
    },
    {
      path: "/projects/:projectId/agent",
      name: "project-agent",
      component: () => import("../pages/AgentPage.vue"),
      meta: { title: "Agent 工作室" },
    },
    {
      path: "/projects/:projectId/agent-admin",
      name: "project-agent-admin",
      component: () => import("../pages/AgentAdminPage.vue"),
      meta: { title: "AI 运行诊断" },
    },
    {
      path: "/projects/:projectId/workflows/:workflowId",
      name: "project-workflow-editor",
      component: () => import("../pages/WorkflowEditorPage.vue"),
      meta: { title: "无限画布" },
    },
    {
      path: "/foundation",
      name: "foundation",
      component: () => import("../pages/HomePage.vue"),
      meta: { title: "工程底座" },
    },
    {
      path: "/status",
      name: "status",
      component: () => import("../pages/StatusPage.vue"),
      meta: { title: "服务状态" },
    },
    {
      path: "/canvas-lab",
      name: "canvas-lab",
      component: () => import("../pages/CanvasLabPage.vue"),
      meta: { title: "画布验证" },
    },
    {
      path: "/design-system",
      name: "design-system",
      component: () => import("../pages/DesignSystemPage.vue"),
      meta: { title: "设计系统预览" },
    },
  ],
  scrollBehavior: () => ({ top: 0 }),
});

router.afterEach((route) => {
  const pageTitle = typeof route.meta.title === "string" ? route.meta.title : "工作台";
  document.title = `${pageTitle} · AI 短剧 SaaS`;
});

export default router;
