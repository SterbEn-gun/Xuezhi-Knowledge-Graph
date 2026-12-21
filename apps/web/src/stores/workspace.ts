import { defineStore } from "pinia";
import { ref } from "vue";
import { api, DEMO_MODE } from "../api";
import type { User, Course } from "../api/types";
function storedUser(): User | null {
  try {
    return JSON.parse(sessionStorage.getItem("xuezhi-user") || "null");
  } catch {
    return null;
  }
}
export const useWorkspace = defineStore("workspace", () => {
  const user = ref<User | null>(storedUser());
  const courses = ref<Course[]>([]);
  const courseId = ref(sessionStorage.getItem("xuezhi-course") || "");
  function setUser(value: User, token?: string) {
    user.value = value;
    sessionStorage.setItem("xuezhi-user", JSON.stringify(value));
    if (token) sessionStorage.setItem("xuezhi-token", token);
  }
  function enterDemo(role: "student" | "teacher" = "student") {
    if (DEMO_MODE)
      setUser({
        id: "demo-user",
        nickname: role === "teacher" ? "演示老师" : "学习者",
        role,
      });
  }
  function logout() {
    user.value = null;
    sessionStorage.removeItem("xuezhi-user");
    sessionStorage.removeItem("xuezhi-token");
    sessionStorage.removeItem("xuezhi-refresh");
    courses.value = [];
    courseId.value = "";
    sessionStorage.removeItem("xuezhi-course");
  }
  async function loadCourses() {
    courses.value = await api.courses();
    if (!courses.value.some((c) => c.id === courseId.value))
      selectCourse(courses.value[0]?.id || "");
  }
  function selectCourse(cid: string) {
    courseId.value = cid;
    sessionStorage.setItem("xuezhi-course", cid);
  }
  return {
    user,
    courses,
    courseId,
    setUser,
    enterDemo,
    logout,
    loadCourses,
    selectCourse,
  };
});
