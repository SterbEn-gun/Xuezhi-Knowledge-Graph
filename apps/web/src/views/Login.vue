<script setup lang="ts">
import { ref } from "vue";
import { useRouter } from "vue-router";
import { Network, ArrowRight } from "lucide-vue-next";
import { api, DEMO_MODE, LOCAL_MODE } from "../api";
import { useWorkspace } from "../stores/workspace";
const store = useWorkspace();
const router = useRouter();
const email = ref("");
const password = ref("");
const nickname = ref("");
const register = ref(false);
const role = ref<"student" | "teacher">("student");
const error = ref("");
const busy = ref(false);
async function submit() {
  error.value = "";
  busy.value = true;
  try {
    if (DEMO_MODE) store.enterDemo(role.value);
    else {
      if (!/^[^@\s]+@[^@\s]+\.[^@\s]+$/.test(email.value))
        throw new Error("请输入有效邮箱");
      if (password.value.trim().length < 10 || password.value.length > 128)
        throw new Error("密码需要 10 到 128 位");
      if (register.value) {
        if (!nickname.value.trim()) throw new Error("请填写昵称");
        await api.register(email.value, password.value, nickname.value.trim());
      }
      const result = await api.login(email.value, password.value);
      store.setUser(result.user, result.access_token);
    }
    await router.push("/overview");
  } catch (e) {
    error.value = (e as Error).message;
  } finally {
    busy.value = false;
  }
}
</script>
<template>
  <div class="login-page">
    <section class="login-story">
      <div class="brand">
        <span class="brand-symbol"><Network /></span>学智图谱
      </div>
      <span class="eyebrow">CONNECT KNOWLEDGE. GROW TOGETHER.</span>
      <h1>把零散的知识，<br />连成你的<span>学习地图。</span></h1>
      <p>
        从一份课件出发，理解知识之间的联系。<br />看见薄弱点，让每一次练习都有方向。
      </p>
      <div class="orbit">
        <span class="orbit-center">知识，开始连接</span><i>资料</i><i>图谱</i
        ><i>练习</i><i>成长</i>
      </div>
      <small>笺澜科创 · AI 个性化学伴系统</small>
    </section>
    <section class="login-form">
      <div>
        <span class="eyebrow">YOUR LEARNING STARTS HERE</span>
        <h2>
          {{
            DEMO_MODE
              ? "开始探索学智图谱"
              : register
                ? "创建你的学习空间"
                : "欢迎回来"
          }}
        </h2>
        <p class="muted">
          {{
            DEMO_MODE
              ? "无需账号，先体验完整的学习路径。"
              : LOCAL_MODE
                ? "本机联调版 · 首次使用请注册，数据保存在这台电脑上。"
                : "登录后继续你的学习旅程。"
          }}
        </p>
        <form @submit.prevent="submit">
          <template v-if="!DEMO_MODE"
            ><label
              >邮箱<el-input
                v-model="email"
                type="email"
                autocomplete="username"
                placeholder="name@example.com" /></label
            ><label v-if="register"
              >昵称<el-input v-model="nickname" maxlength="30" /></label
            ><label
              >密码<el-input
                v-model="password"
                type="password"
                show-password
                placeholder="至少 10 位"
                :autocomplete="
                  register ? 'new-password' : 'current-password'
                " /></label></template
          ><template v-else
            ><label>选择体验身份</label
            ><el-radio-group v-model="role"
              ><el-radio-button value="student">学生空间</el-radio-button
              ><el-radio-button value="teacher"
                >教师空间</el-radio-button
              ></el-radio-group
            >
            <div class="demo-info">
              这里使用预置示例，不会发送真实文件、调用 AI 或创建线上账号。
            </div></template
          >
          <p v-if="error" class="error-text" role="alert">{{ error }}</p>
          <el-button
            type="primary"
            native-type="submit"
            :loading="busy"
            class="login-submit"
            >{{ DEMO_MODE ? "进入演示空间" : register ? "注册并登录" : "登录"
            }}<ArrowRight :size="18" /></el-button
          ><el-button
            v-if="!DEMO_MODE"
            text
            @click="
              register = !register;
              error = '';
            "
            >{{ register ? "已有账号？去登录" : "还没有账号？注册" }}</el-button
          >
        </form>
      </div>
    </section>
  </div>
</template>
