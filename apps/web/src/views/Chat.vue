<script setup lang="ts">
import { ref, onUnmounted, nextTick } from "vue";
import { Send, Square, MessagesSquare } from "lucide-vue-next";
import { api, DEMO_MODE, LOCAL_MODE } from "../api";
import { ElMessage } from "element-plus";
import { useWorkspace } from "../stores/workspace";
import type { Source } from "../api/types";
import CitationPanel from "../components/CitationPanel.vue";
const store = useWorkspace();
const question = ref("");
const messages = ref<
  {
    role: "user" | "assistant";
    text: string;
    sources: Source[];
    answerId?: string;
    rated?: boolean;
    sending?: boolean;
  }[]
>([]);
async function rate(
  message: (typeof messages.value)[number],
  helpful: boolean,
) {
  if (!message.answerId || message.sending || message.rated) return;
  message.sending = true;
  try {
    await api.feedback(message.answerId, helpful);
    message.rated = true;
  } catch (e) {
    ElMessage.error((e as Error).message);
  } finally {
    message.sending = false;
  }
}
const busy = ref(false);
const error = ref("");
const source = ref<Source | null>(null);
const bottom = ref<HTMLElement>();
let controller: AbortController | undefined;
async function ask(text = question.value) {
  if (!text.trim() || busy.value || !store.courseId) return;
  question.value = "";
  error.value = "";
  messages.value.push(
    { role: "user", text: text.trim(), sources: [] },
    { role: "assistant", text: "", sources: [] },
  );
  const message = messages.value[messages.value.length - 1]!;
  busy.value = true;
  controller = new AbortController();
  const timeout = setTimeout(() => controller?.abort("timeout"), 120000);
  try {
    message.answerId = await api.ask(
      store.courseId,
      text,
      (t) => {
        message.text += t;
        void nextTick(() => bottom.value?.scrollIntoView({ block: "nearest" }));
      },
      (s) => (message.sources = s),
      controller.signal,
    );
  } catch (e) {
    if (!message.text) message.text = "本次请求未完成。";
    error.value = controller.signal.aborted
      ? controller.signal.reason === "timeout"
        ? "回答超时，请重试。"
        : "已停止生成，可重新提问。"
      : (e as Error).message;
  } finally {
    clearTimeout(timeout);
    busy.value = false;
  }
}
onUnmounted(() => controller?.abort());
</script>
<template>
  <div class="page-heading">
    <div>
      <h1>带着问题，回到知识的源头。</h1>
      <p>
        {{
          LOCAL_MODE
            ? "输入关键词，在当前课程资料中查找相关原文并查看出处。"
            : "基于课程资料回答，每条引用都可以查看出处。"
        }}
      </p>
    </div>
    <span class="tag">{{
      DEMO_MODE
        ? "示例回答 · 非实时 AI"
        : LOCAL_MODE
          ? "本地原文检索 · 未启用大模型"
          : "知识库问答"
    }}</span>
  </div>
  <section class="card chat-card">
    <div class="chat-history">
      <div v-if="!messages.length" class="chat-welcome">
        <span class="chat-symbol"><MessagesSquare :size="30" /></span>
        <h2>今天，有什么想弄明白的？</h2>
        <p>
          {{
            LOCAL_MODE
              ? "先上传资料，再输入笔记里的术语或问题。"
              : "从一个具体问题开始，建立更牢固的理解。"
          }}
        </p>
        <router-link v-if="LOCAL_MODE" to="/library" class="button-link"
          >查看课程资料</router-link
        ><template v-else>
          <button
            class="suggestion"
            @click="ask('为什么二叉搜索树的中序遍历有序？')"
          >
            为什么二叉搜索树的中序遍历有序？ ↗</button
          ><button class="suggestion" @click="ask('这份资料介绍量子力学吗？')">
            试试资料未涉及的问题 ↗
          </button>
        </template>
      </div>
      <article
        v-for="(m, i) in messages"
        :key="i"
        class="message"
        :class="m.role"
      >
        <span class="message-avatar">{{
          m.role === "user" ? "我" : "知"
        }}</span>
        <div>
          <small>{{ m.role === "user" ? "你" : "学智学伴" }}</small>
          <p class="answer-text">{{ m.text || "正在检索与整理…" }}</p>
          <button
            v-for="(s, j) in m.sources"
            :key="s.chunk_id"
            class="citation"
            @click="source = s"
          >
            [S{{ j + 1 }}] {{ s.heading
            }}{{ s.page_no ? " · 第 " + s.page_no + " 页" : "" }} ↗
          </button>
          <div v-if="m.answerId">
            <small v-if="m.rated">反馈已保存</small>
            <template v-else>
              <el-button
                size="small"
                text
                :disabled="m.sending"
                @click="rate(m, true)"
                >有帮助</el-button
              >
              <el-button
                size="small"
                text
                :disabled="m.sending"
                @click="rate(m, false)"
                >没帮助</el-button
              >
            </template>
          </div>
        </div>
      </article>
      <p v-if="error" class="error-text" role="alert">{{ error }}</p>
      <div ref="bottom" />
    </div>
    <form class="chat-compose" @submit.prevent="ask()">
      <el-input
        v-model="question"
        type="textarea"
        :rows="2"
        resize="none"
        maxlength="2000"
        placeholder="提出你的问题…（Ctrl + Enter 发送）"
        aria-label="输入问题"
        @keydown.ctrl.enter.prevent="ask()"
      />
      <div>
        <small>{{
          store.courseId ? "回答可能有误，请结合原文核验。" : "请先创建课程。"
        }}</small><el-button v-if="busy" @click="controller?.abort()"
          ><Square :size="14" />停止</el-button
        ><el-button
          v-else
          type="primary"
          native-type="submit"
          :disabled="!question.trim() || !store.courseId"
          ><Send :size="15" />发送</el-button
        >
      </div>
    </form>
  </section>
  <CitationPanel :source="source" @close="source = null" />
</template>
