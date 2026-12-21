<script setup lang="ts">
import { ref, onMounted, onUnmounted, computed } from "vue";
import { useRoute } from "vue-router";
import { ElMessage } from "element-plus";
import { api, DEMO_MODE } from "../api";
import { useWorkspace } from "../stores/workspace";
import type {
  KnowledgePoint,
  Quiz,
  QuizResult,
  QuizConfig,
} from "../api/types";
import PageState from "../components/PageState.vue";
import { useLoad } from "../composables/useLoad";
const store = useWorkspace();
const route = useRoute();
const nodes = ref<KnowledgePoint[]>([]);
const quiz = ref<Quiz | null>(null);
const result = ref<QuizResult | null>(null);
const answers = ref<Record<string, string | string[]>>({});
const busy = ref(false);
const actionError = ref("");
const { loading, error, run } = useLoad();
const elapsed = ref(0);
let timer: ReturnType<typeof setInterval> | undefined;
const typeNames: Record<string, string> = {
  single: "单选",
  multiple: "多选",
  blank: "填空",
  short: "简答",
  calc: "计算",
  variant: "变式",
};
const config = ref<QuizConfig>({
  course_id: store.courseId,
  kp_ids: [],
  types: ["single", "multiple", "blank", "short", "calc"],
  difficulty: 3,
  count: 5,
});
const completed = computed(
  () =>
    quiz.value?.items.filter((i) => answers.value[i.item_id]?.length).length ||
    0,
);
function load() {
  if (store.courseId)
    void run(async () => {
      nodes.value = (await api.graph(store.courseId)).nodes;
      const requested = String(route.query.kp || "");
      config.value.kp_ids = nodes.value.some((n) => n.id === requested)
        ? [requested]
        : nodes.value.some((n) => n.id === "kp-9")
          ? ["kp-9"]
          : nodes.value.slice(0, 1).map((n) => n.id);
    });
}
async function generate() {
  busy.value = true;
  actionError.value = "";
  try {
    quiz.value = await api.generate(config.value);
    answers.value = {};
    for (const q of quiz.value.items)
      answers.value[q.item_id] = q.type === "multiple" ? [] : "";
    result.value = null;
    elapsed.value = 0;
    clearInterval(timer);
    timer = setInterval(() => elapsed.value++, 1000);
  } catch (e) {
    actionError.value = (e as Error).message;
  } finally {
    busy.value = false;
  }
}
async function submit() {
  if (!quiz.value || busy.value || result.value) return;
  if (completed.value !== quiz.value.items.length) {
    ElMessage.warning("还有未作答的题目，请完成后提交。");
    return;
  }
  busy.value = true;
  actionError.value = "";
  try {
    result.value = await api.submit(
      quiz.value.id,
      quiz.value.items.map((i) => {
        const value = answers.value[i.item_id];
        return {
          item_id: i.item_id,
          answer: Array.isArray(value)
            ? [...value].sort().join("")
            : value || "",
        };
      }),
    );
    clearInterval(timer);
  } catch (e) {
    actionError.value = (e as Error).message;
  } finally {
    busy.value = false;
  }
}
onMounted(load);
onUnmounted(() => clearInterval(timer));
</script>
<template>
  <div class="page-heading">
    <div>
      <h1>每一道题，都让理解更进一步。</h1>
      <p>选择知识点，完成练习，再从错因回到前置概念。</p>
    </div>
    <span v-if="quiz" class="tag"
      >已作答 {{ completed }} / {{ quiz.items.length }} ·
      {{ Math.floor(elapsed / 60) }}:{{
        String(elapsed % 60).padStart(2, "0")
      }}</span
    >
  </div>
  <PageState
    :loading="loading"
    :error="error"
    :empty="!nodes.length"
    @retry="load"
    ><el-alert
      v-if="DEMO_MODE"
      title="演示使用固定的数据结构题库与参考答案；难度和范围用于展示配置，真实生成与 AI 评分需后端接入。"
      type="info"
      :closable="false"
    />
    <section v-if="!quiz" class="card quiz-config">
      <h2>创建一组专项练习</h2>
      <label
        >知识点<el-select
          v-model="config.kp_ids"
          multiple
          placeholder="选择知识点"
          aria-label="练习知识点"
          ><el-option
            v-for="n in nodes"
            :key="n.id"
            :label="n.name"
            :value="n.id" /></el-select></label
      ><label>题型</label
      ><el-checkbox-group v-model="config.types"
        ><el-checkbox
          v-for="(label, value) in typeNames"
          :key="value"
          :value="value"
          >{{ label }}</el-checkbox
        ></el-checkbox-group
      >
      <div class="form-grid">
        <label
          >难度<el-select v-model="config.difficulty"
            ><el-option
              v-for="(name, i) in ['入门', '简单', '中等', '较难', '挑战']"
              :key="i"
              :label="name"
              :value="i + 1" /></el-select></label
        ><label
          >题目数量<el-input-number v-model="config.count" :min="1" :max="10"
        /></label>
      </div>
      <el-button
        type="primary"
        :loading="busy"
        :disabled="!config.kp_ids.length || !config.types.length"
        @click="generate"
        >生成练习</el-button
      >
    </section>
    <div v-if="result" class="result-banner">
      <div>
        <span class="eyebrow">PRACTICE COMPLETED</span>
        <h2>练习完成，看看这次的收获。</h2>
        <router-link to="/plan">查看复习计划 →</router-link>
      </div>
      <strong>{{ Math.round(result.score * 100) }}<small>分</small></strong>
    </div>
    <section
      v-for="(q, index) in quiz?.items"
      :key="q.item_id"
      class="card question-card"
    >
      <span class="eyebrow"
        >QUESTION {{ String(index + 1).padStart(2, "0") }} ·
        {{ typeNames[q.type] }}</span
      >
      <h3>{{ q.stem }}</h3>
      <el-radio-group
        v-if="q.type === 'single'"
        v-model="answers[q.item_id]"
        :disabled="!!result"
        ><el-radio v-for="o in q.options" :key="o.key" :value="o.key" border
          >{{ o.key }}. {{ o.text }}</el-radio
        ></el-radio-group
      ><el-checkbox-group
        v-else-if="q.type === 'multiple'"
        v-model="answers[q.item_id]"
        :disabled="!!result"
        ><el-checkbox v-for="o in q.options" :key="o.key" :value="o.key" border
          >{{ o.key }}. {{ o.text }}</el-checkbox
        ></el-checkbox-group
      ><el-input
        v-else
        v-model="answers[q.item_id]"
        :disabled="!!result"
        :type="q.type === 'short' ? 'textarea' : 'text'"
        :aria-label="'第 ' + (index + 1) + ' 题答案'"
        placeholder="填写你的答案"
      /><template v-if="result"
        ><div
          v-for="r in result.items.filter((i) => i.item_id === q.item_id)"
          :key="r.item_id"
          class="explanation"
          :class="{ incorrect: !r.is_correct }"
        >
          <strong>{{ r.is_correct ? "回答正确" : "还需要巩固" }}</strong>
          <p>{{ r.explanation }}</p>
          <p v-if="r.attribution">{{ r.attribution.reason }}</p>
          <router-link
            v-for="g in r.attribution?.gap"
            :key="g.kp_id"
            to="/graph"
            >前置缺口：{{ g.name }} · 掌握度
            {{ Math.round(g.p_mastery * 100) }}% →</router-link
          >
        </div></template
      >
    </section>
    <p v-if="actionError" class="error-text" role="alert">{{ actionError }}</p>
    <div class="action-row">
      <el-button
        v-if="quiz && !result"
        type="primary"
        :loading="busy"
        @click="submit"
        >提交答卷</el-button
      ><el-button
        v-if="result"
        @click="
          quiz = null;
          result = null;
        "
        >再练一组</el-button
      ><router-link v-if="result" to="/graph" class="button-link"
        >查看更新后的掌握度 →</router-link
      >
    </div></PageState
  >
</template>
