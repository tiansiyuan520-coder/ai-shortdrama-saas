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
      path: "/projects/:projectId/director",
      name: "project-director",
      component: () => import("../pages/DirectorWorkspacePage.vue"),
      meta: { title: "AI 导演" },
    },
    {
      path: "/projects/:projectId/workbench",
      name: "project-workbench",
      component: () => import("../pages/StandardWorkbenchPage.vue"),
      meta: { title: "标准制作台" },
    },
    {
      path: "/projects/:projectId/scripts",
      name: "project-scripts",
      component: () => import("../pages/ScriptsPage.vue"),
      meta: { title: "剧本管理" },
    },
    {
      path: "/projects/:projectId/story",
      name: "project-story",
      component: () => import("../pages/StoryPage.vue"),
      meta: { title: "故事与源文" },
    },
    {
      path: "/projects/:projectId/episodes",
      name: "project-episodes",
      component: () => import("../pages/EpisodesPage.vue"),
      meta: { title: "分集管理" },
    },
    {
      path: "/projects/:projectId/episodes/:episodeId/outline",
      name: "project-episode-outline",
      component: () => import("../pages/EpisodeOutlinePage.vue"),
      meta: { title: "分集大纲" },
    },
    {
      path: "/projects/:projectId/episodes/:episodeId/script",
      name: "project-episode-script",
      component: () => import("../pages/StructuredScriptPage.vue"),
      meta: { title: "结构化剧本" },
    },
    {
      path: "/projects/:projectId/storyboard",
      name: "project-storyboard",
      component: () => import("../pages/StoryboardWorkspacePage.vue"),
      meta: { title: "分镜工作台" },
    },
    {
      path: "/projects/:projectId/completeness",
      name: "project-completeness",
      component: () => import("../pages/CompletenessPage.vue"),
      meta: { title: "解析与连续性" },
    },
    {
      path: "/projects/:projectId/production-review",
      name: "project-production-review",
      component: () => import("../pages/ProductionReviewPage.vue"),
      meta: { title: "制作审核与失效传播" },
    },
    {
      path: "/projects/:projectId/tasks",
      name: "project-production-tasks",
      component: () => import("../pages/ProductionTasksPage.vue"),
      meta: { title: "制作任务" },
    },
    {
      path: "/projects/:projectId/exports",
      name: "project-exports",
      component: () => import("../pages/ExportPage.vue"),
      meta: { title: "交付导出" },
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
      path: "/projects/:projectId/media-generation",
      name: "project-media-generation",
      component: () => import("../pages/MediaGenerationPage.vue"),
      meta: { title: "AI 图片与视频生成" },
    },
    {
      path: "/projects/:projectId/professional-assets",
      name: "project-professional-assets",
      component: () => import("../pages/ProfessionalAssetsPage.vue"),
      meta: { title: "专业制作资料" },
    },
    {
      path: "/projects/:projectId/assets/:assetId",
      name: "project-asset-detail",
      component: () => import("../pages/AssetDetailPage.vue"),
      meta: { title: "资产版本" },
    },
    {
      path: "/projects/:projectId/workflows",
      name: "project-workflows",
      component: () => import("../pages/WorkflowsPage.vue"),
      meta: { title: "无限画布" },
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
