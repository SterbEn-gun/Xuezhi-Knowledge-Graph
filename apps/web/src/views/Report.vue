<script setup lang="ts">
import { ref, computed, onMounted } from "vue";
import { api, DEMO_MODE } from "../api";
import { useWorkspace } from "../stores/workspace";
import type { GraphData, Plan } from "../api/types";
import { useLoad } from "../composables/useLoad";
import PageState from "../components/PageState.vue";
const store = useWorkspace();
const graph = ref<GraphData>({ nodes: [], edges: [] });
const plan = ref<Plan | null>(null);
const { loading, error, run } = useLoad();
const weak = computed(() =>
  [...graph.value.nodes]
    .filter((n) => !n.unassessed && n.p_mastery < 0.45)
    .sort((a, b) => a.p_mastery - b.p_mastery),
);
const done = computed(
  () => plan.value?.tasks.filter((t) => t.status === "done").length || 0,
);
const course = computed(
  () => store.courses.find((c) => c.id === store.courseId)?.title,
);
const date = new Date().toLocaleDateString("zh-CN");
function load() {
  if (store.courseId)
    void run(async () => {
      [graph.value, plan.value] = await Promise.all([
        api.graph(store.courseId),
        api.plan(store.courseId),
      ]);
    });
}
function print() {
  window.print();
}
onMounted(load);
</script>
<template>
  <div class="page-heading">
    <div>
      <h1>回顾进步，找到下一步。</h1>
      <p>从当前掌握度和计划完成情况，整理你的学习回顾。</p>
    </div>
    <el-button class="no-print" :disabled="!graph.nodes.length" @click="print"
      >打印 / 保存 PDF</el-button
    >
  </div>
  <PageState
    :loading="loading"
    :error="error"
    :empty="!graph.nodes.length"
    @retry="load"
    ><section class="card report-sheet">
      <span class="eyebrow">LEARNING REVIEW · {{ date }}</span>
      <h2>{{ course }} · 学习回顾</h2>
      <p class="muted">
        {{ DEMO_MODE ? "演示数据报告" : "当前课程数据快照" }} ·
        {{ store.user?.nickname }}
      </p>
      <div class="stats">
        <article>
          <span>覆盖知识点</span><strong>{{ graph.nodes.length }}</strong>
        </article>
        <article>
          <span>已掌握</span
          ><strong>{{
            graph.nodes.filter((n) => n.p_mastery >= 0.75).length
          }}</strong>
        </article>
        <article>
          <span>待巩固</span><strong>{{ weak.length }}</strong>
        </article>
        <article>
          <span>计划完成</span
          ><strong
            >{{ done }}<small>/ {{ plan?.tasks.length || 0 }}</small></strong
          >
        </article>
      </div>
      <h3>优先巩固的知识</h3>
      <div v-for="n in weak" :key="n.id" class="weak-row">
        <div>
          <strong>{{ n.name }}</strong><small>{{ n.summary }}</small>
        </div>
        <span>{{ Math.round(n.p_mastery * 100) }}%</span
        ><router-link
          v-if="DEMO_MODE"
          class="no-print"
          :to="{ path: '/quiz', query: { kp: n.id } }"
          >去练习 →</router-link
        >
      </div>
      <p v-if="!weak.length">
        {{
          graph.nodes.some((n) => !n.unassessed)
            ? "已评估的知识点中没有低于 45% 的记录。"
            : "尚未评估掌握度，未评估的知识点不计入薄弱项。"
        }}
      </p>
      <h3 style="margin-top: 30px">下一步建议</h3>
      <p>
        先阅读知识点对应的原文，再将需要巩固的内容加入复习计划，完成后更新任务状态。
      </p>
      <p class="fine-print">
        此报告为当前数据回顾，不包含历史周趋势或 AI 分析。{{
          DEMO_MODE
            ? "示例掌握度不代表真实学情。"
            : "自动周报需后端报告服务接入。"
        }}
      </p>
    </section></PageState
  >
</template>
