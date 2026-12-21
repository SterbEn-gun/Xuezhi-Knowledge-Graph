import { createRouter, createWebHashHistory } from "vue-router";
import { DEMO_MODE, LOCAL_MODE } from "../api";
const router = createRouter({
  history: createWebHashHistory(),
  routes: [
    { path: "/login", component: () => import("../views/Login.vue") },
    { path: "/", redirect: "/overview" },
    {
      path: "/overview",
      component: () => import("../views/Overview.vue"),
      meta: { title: "学习概览" },
    },
    {
      path: "/library",
      component: () => import("../views/Library.vue"),
      meta: { title: "课程资料" },
    },
    {
      path: "/graph",
      component: () => import("../views/Graph.vue"),
      meta: { title: "知识图谱" },
    },
    {
      path: "/chat",
      component: () => import("../views/Chat.vue"),
      meta: { title: LOCAL_MODE ? "资料问答" : "智能问答" },
    },
    {
      path: "/quiz",
      component: () => import("../views/Quiz.vue"),
      meta: { title: "专项练习" },
    },
    {
      path: "/plan",
      component: () => import("../views/Plan.vue"),
      meta: { title: "学习计划" },
    },
    {
      path: "/report",
      component: () => import("../views/Report.vue"),
      meta: { title: "学习报告" },
    },
    {
      path: "/teacher",
      component: () => import("../views/Teacher.vue"),
      meta: { title: "班级概览", teacher: true },
    },
    { path: "/:pathMatch(.*)*", redirect: "/overview" },
  ],
});
router.beforeEach((to) => {
  let user;
  try {
    user = JSON.parse(sessionStorage.getItem("xuezhi-user") || "null");
  } catch {}
  if (
    to.path !== "/login" &&
    (!user || (!DEMO_MODE && !sessionStorage.getItem("xuezhi-token")))
  )
    return "/login";
  if (to.meta.teacher && user?.role !== "teacher") return "/overview";
  if (LOCAL_MODE && to.path === "/quiz") return "/graph";
});
export default router;
