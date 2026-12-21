<script setup lang="ts">
import { ref, onMounted, computed } from "vue";
import {
  ArrowUpRight,
  Network,
  Files,
  Target,
  CalendarCheck,
} from "lucide-vue-next";
import { useWorkspace } from "../stores/workspace";
import { api, DEMO_MODE } from "../api";
import type { GraphData, Material, Plan } from "../api/types";
import PageState from "../components/PageState.vue";
import { useLoad } from "../composables/useLoad";
const store = useWorkspace();
const graph = ref<GraphData>({ nodes: [], edges: [] });
const materials = ref<Material[]>([]);
const plan = ref<Plan | null>(null);
const { loading, error, run } = useLoad();
const assessed = computed(() => graph.value.nodes.filter((n) => !n.unassessed));
const weak = computed(() =>
  [...assessed.value].sort((a, b) => a.p_mastery - b.p_mastery).slice(0, 4),
);
const mastery = computed(() =>
  assessed.value.length
    ? Math.round(
        (assessed.value.reduce((s, n) => s + n.p_mastery, 0) /
          assessed.value.length) *
          100,
      )
    : 0,
);
function load() {
  if (store.courseId)
    void run(async () => {
      [graph.value, materials.value, plan.value] = await Promise.all([
        api.graph(store.courseId),
        api.materials(store.courseId),
        api.plan(store.courseId),
      ]);
    });
}
onMounted(load);
</script>
<template>
  <div class="page-heading">
    <div>
      <h1>每一点进步，都有迹可循<span class="title-dot">。</span></h1>
      <p>从知识的联系出发，找到今天的学习方向。</p>
    </div>
    <router-link to="/library" class="button-link"
      >上传学习资料 <ArrowUpRight :size="17"
    /></router-link>
  </div>
  <PageState
    :loading="loading"
    :error="error"
    :empty="!store.courseId"
    @retry="load"
    ><div class="hero">
      <div>
        <span class="eyebrow">YOUR NEXT STEP</span>
        <h2>先理解联系，<br />再攻克难点。</h2>
        <p>
          打开你的知识图谱，看看哪些知识已经掌握，<br />哪些前置概念值得再温习一次。
        </p>
        <router-link to="/graph" class="button-link dark"
          >探索知识图谱 <ArrowUpRight :size="18"
        /></router-link>
      </div>
      <div class="hero-map" aria-hidden="true">
        <svg viewBox="0 0 380 230">
          <path
            d="M190 115L70 65M190 115L300 45M190 115L325 160M190 115L120 200M70 65L30 145M300 45L325 160M120 200L30 145"
          />
          <circle cx="190" cy="115" r="40" />
          <circle cx="70" cy="65" r="24" />
          <circle cx="300" cy="45" r="20" />
          <circle cx="325" cy="160" r="30" />
          <circle cx="120" cy="200" r="21" />
          <circle cx="30" cy="145" r="14" />
          <text x="190" y="120">{{DEMO_MODE ? "数据结构" : "课程"}}</text>
          <text x="70" y="70">{{DEMO_MODE ? "递归" : "资料"}}</text>
          <text x="325" y="165">{{DEMO_MODE ? "二叉树" : "知识点"}}</text></svg
        ><span>知识从来不是孤立的。</span>
      </div>
    </div>
    <div class="stats">
      <article>
        <Files /><span>学习资料</span
        ><strong>{{ materials.length }}<small>份</small></strong>
      </article>
      <article>
        <Network /><span>知识节点</span
        ><strong>{{ graph.nodes.length }}<small>个</small></strong>
      </article>
      <article>
        <Target /><span>平均掌握度</span
        ><strong v-if="assessed.length">{{ mastery }}<small>%</small></strong
        ><strong v-else>—</strong>
      </article>
      <article>
        <CalendarCheck /><span>已完成计划</span
        ><strong
          >{{ plan?.tasks.filter((t) => t.status === "done").length || 0
          }}<small>/ {{ plan?.tasks.length || 0 }}</small></strong
        >
      </article>
    </div>
    <div class="two-columns">
      <section class="card">
        <div class="section-heading">
          <h2>值得再巩固一下</h2>
          <router-link to="/graph">查看全部 ↗</router-link>
        </div>
        <div v-for="kp in weak" :key="kp.id" class="weak-row">
          <div>
            <strong>{{ kp.name }}</strong><small
              >掌握度 {{ Math.round(kp.p_mastery * 100) }}%</small
            >
          </div>
          <el-progress
            :percentage="Math.round(kp.p_mastery * 100)"
            :show-text="false"
            :color="kp.p_mastery < 0.45 ? '#d98c65' : '#c5aa59'"
          /><router-link
            v-if="DEMO_MODE"
            :to="{ path: '/quiz', query: { kp: kp.id } }"
            >去练习 →</router-link
          >
        </div>
        <el-empty v-if="!weak.length" description="还没有掌握度评估记录" />
      </section>
      <section class="card">
        <div class="section-heading">
          <h2>今天，从这里开始</h2>
          <span class="tag">学习闭环</span>
        </div>
        <router-link
          v-for="(item, index) in [
            ['/library', '整理资料', '把课件、笔记放进同一门课程'],
            ['/chat', '带着问题学习', '从原文中找到有依据的答案'],
            ['/plan', '安排复习节奏', '按薄弱点生成你的任务清单'],
          ]"
          :key="item[0]"
          :to="item[0]!"
          class="step-link"
          ><b>0{{ index + 1 }}</b>
          <div>
            <strong>{{ item[1] }}</strong><small>{{ item[2] }}</small>
          </div>
          <ArrowUpRight :size="17"
        /></router-link>
      </section>
    </div>
    <p v-if="DEMO_MODE" class="fine-print">
      掌握度与统计来自演示数据，用于展示交互流程，不代表真实学情。
    </p></PageState
  >
</template>
