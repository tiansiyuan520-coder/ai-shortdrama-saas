import { createRouter, createWebHistory } from "vue-router";

const router = createRouter({
  history: createWebHistory(),
  routes: [
    {
      path: "/",
      name: "home",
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
  ],
  scrollBehavior: () => ({ top: 0 }),
});

router.afterEach((route) => {
  const pageTitle = typeof route.meta.title === "string" ? route.meta.title : "工作台";
  document.title = `${pageTitle} · AI 短剧 SaaS`;
});

export default router;
