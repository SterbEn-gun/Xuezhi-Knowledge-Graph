<script setup lang="ts">
import { computed, onMounted, onUnmounted, ref } from "vue";
import { useRoute, useRouter } from "vue-router";
import {
  LayoutDashboard,
  LibraryBig,
  Network,
  MessagesSquare,
  NotebookPen,
  CalendarDays,
  ChartNoAxesCombined,
  Users,
  LogOut,
  PanelLeftClose,
  Leaf,
  Plus,
} from "lucide-vue-next";
import { ElMessage, ElMessageBox } from "element-plus";
import { useWorkspace } from "./stores/workspace";
import { api, DEMO_MODE, LOCAL_MODE } from "./api";
const route = useRoute();
const router = useRouter();
const store = useWorkspace();
const mobile = ref(false);
const shellError = ref("");
const nav = [
  { path: "/overview", label: "学习概览", icon: LayoutDashboard },
  { path: "/library", label: "课程资料", icon: LibraryBig },
  { path: "/graph", label: "知识图谱", icon: Network },
  {
    path: "/chat",
    label: LOCAL_MODE ? "资料问答" : "智能问答",
    icon: MessagesSquare,
  },
  { path: "/quiz", label: "专项练习", icon: NotebookPen },
  { path: "/plan", label: "学习计划", icon: CalendarDays },
  { path: "/report", label: "学习报告", icon: ChartNoAxesCombined },
].filter((item) => !LOCAL_MODE || item.path !== "/quiz");
const course = computed(() =>
  store.courses.find((c) => c.id === store.courseId),
);
async function load() {
  shellError.value = "";
  try {
    await store.loadCourses();
  } catch (e) {
    shellError.value = (e as Error).message;
  }
}
async function createCourse() {
  try {
    const { value } = await ElMessageBox.prompt(
      "为你的新课程取一个名字",
      "创建课程",
      {
        inputValidator: (v) =>
          (!!v?.trim() && v.trim().length <= 60) ||
          "请输入 1–60 个字的课程名称",
      },
    );
    const c = await api.createCourse(value.trim());
    await store.loadCourses();
    store.selectCourse(c.id);
    await router.push("/library");
    ElMessage.success("课程已创建");
  } catch (e) {
    if (e instanceof Error) ElMessage.error(e.message);
  }
}
async function joinClass() {
  try {
    const { value } = await ElMessageBox.prompt(
      "输入老师提供的班级邀请码",
      "加入班级",
      { inputPattern: /^\S{1,32}$/, inputErrorMessage: "请输入有效邀请码" },
    );
    await api.joinClass(value.trim());
    await store.loadCourses();
    ElMessage.success("已加入班级，可在课程列表中选择共享课程");
  } catch (e) {
    if (e instanceof Error) ElMessage.error(e.message);
  }
}
function logout() {
  store.logout();
  void router.push("/login");
}
function expired() {
  logout();
  ElMessage.warning("登录已过期，请重新登录。");
}
onMounted(() => {
  if (store.user) void load();
  window.addEventListener("xuezhi-unauthorized", expired);
});
onUnmounted(() => window.removeEventListener("xuezhi-unauthorized", expired));
router.afterEach((to, from) => {
  mobile.value = false;
  if (from.path === "/login" && to.path !== "/login") void load();
});
</script>
<template>
  <router-view v-if="route.path === '/login'" />
  <div v-else class="app-shell">
    <aside class="sidebar" :class="{ open: mobile }">
      <router-link to="/overview" class="brand"
        ><span class="brand-symbol"><Network :size="23" /></span
        ><span
          >学智图谱<small>XUEZHI · LEARNING SPACE</small></span
        ></router-link
      >
      <div class="space-label">我的学习空间 <span>01</span></div>
      <nav>
        <router-link v-for="item in nav" :key="item.path" :to="item.path"
          ><component :is="item.icon" :size="19" /><span>{{ item.label }}</span
          ><span v-if="item.path === '/graph'" class="nav-tag"
            >探索</span
          ></router-link
        ><router-link v-if="store.user?.role === 'teacher'" to="/teacher"
          ><Users :size="19" />班级概览</router-link
        >
      </nav>
      <el-button
        v-if="!DEMO_MODE && store.user?.role === 'student'"
        text
        @click="joinClass"
        >使用邀请码加入班级</el-button
      >
      <div class="sidebar-note">
        <Leaf :size="22" /><strong>一点连接，一点进步。</strong>
        <p>让零散知识，慢慢长成体系。</p>
      </div>
      <div class="profile">
        <span class="avatar">{{ store.user?.nickname.slice(0, 1) }}</span>
        <div>
          <strong>{{ store.user?.nickname }}</strong><small>{{
            store.user?.role === "teacher" ? "教师空间" : "学生空间"
          }}</small>
        </div>
        <button class="icon-button" aria-label="退出登录" @click="logout">
          <LogOut :size="17" />
        </button>
      </div>
    </aside>
    <button
      v-if="mobile"
      class="backdrop"
      aria-label="收起导航"
      @click="mobile = false"
    />
    <div class="main-shell">
      <header class="topbar">
        <div class="topbar-left">
          <button
            class="icon-button mobile-toggle"
            aria-label="打开导航"
            @click="mobile = !mobile"
          >
            <PanelLeftClose :size="20" /></button
          ><span class="breadcrumb">我的课程</span><span class="muted">/</span
          ><el-select
            :model-value="store.courseId"
            aria-label="选择课程"
            placeholder="选择课程"
            style="width: 160px"
            @change="store.selectCourse"
            ><el-option
              v-for="c in store.courses"
              :key="c.id"
              :value="c.id"
              :label="c.title" /></el-select
          ><button
            class="icon-button"
            aria-label="创建课程"
            @click="createCourse"
          >
            <Plus :size="17" />
          </button>
        </div>
        <span class="mode-pill" :class="{ live: !DEMO_MODE }"
          ><i />{{
            DEMO_MODE
              ? "演示模式 · 本地数据"
              : LOCAL_MODE
                ? "本机服务 · 数据已连接"
                : "真实接口模式"
          }}</span
        >
      </header>
      <main>
        <el-alert
          v-if="shellError"
          :title="shellError"
          type="error"
          :closable="false"
          ><el-button size="small" @click="load">重试</el-button></el-alert
        >
        <div class="page-kicker">
          {{ course?.title || "个人课程" }}
          <span> / {{ route.meta.title }}</span>
        </div>
        <section
          v-if="!DEMO_MODE && !store.courseId && !shellError"
          class="card"
        >
          <h2>创建第一门课程</h2>
          <p>上传笔记后，可以查找原文、整理知识点，再为考试生成学习计划。</p>
          <el-button type="primary" @click="createCourse">新建课程</el-button>
          <el-button v-if="store.user?.role === 'student'" @click="joinClass"
            >加入班级</el-button
          >
        </section>
        <router-view v-else :key="store.courseId" />
      </main>
      <footer>
        学智图谱 <span>把课件变成你的知识地图</span
        ><span v-if="DEMO_MODE"
          >演示数据仅保存在当前浏览器，未上传到服务器</span
        >
      </footer>
    </div>
  </div>
</template>
