<script setup lang="ts">
import { ref, onMounted, computed } from "vue";
import { ElMessage } from "element-plus";
import { api, DEMO_MODE } from "../api";
import { localDate } from "../api/demo";
import { useWorkspace } from "../stores/workspace";
import type { Plan, PlanTask } from "../api/types";
import PageState from "../components/PageState.vue";
import { useLoad } from "../composables/useLoad";
const store = useWorkspace();
const plan = ref<Plan | null>(null);
const { loading, error, run } = useLoad();
const date = new Date();
date.setDate(date.getDate() + 7);
const exam = ref(localDate(date));
const minutes = ref(45);
const busy = ref(false);
const saving = ref("");
const groups = computed(() =>
  [...new Set(plan.value?.tasks.map((t) => t.due_date) || [])]
    .sort()
    .map((date) => ({
      date,
      tasks: plan.value!.tasks.filter((t) => t.due_date === date),
    })),
);
const done = computed(
  () => plan.value?.tasks.filter((t) => t.status === "done").length || 0,
);
function load() {
  if (store.courseId)
    void run(async () => {
      plan.value = await api.plan(store.courseId);
    });
}
async function generate() {
  if (!exam.value || exam.value <= localDate()) {
    ElMessage.warning("请选择今天之后的考试日期");
    return;
  }
  busy.value = true;
  try {
    plan.value = await api.createPlan(
      store.courseId,
      exam.value,
      minutes.value,
    );
    ElMessage.success("复习计划已生成");
  } catch (e) {
    ElMessage.error((e as Error).message);
  } finally {
    busy.value = false;
  }
}
async function toggle(task: PlanTask) {
  saving.value = task.id;
  try {
    const status = task.status === "done" ? "todo" : "done";
    await api.updateTask(store.courseId, task.id, status);
    task.status = status;
  } catch (e) {
    ElMessage.error((e as Error).message);
  } finally {
    saving.value = "";
  }
}
onMounted(load);
</script>
<template>
  <div class="page-heading">
    <div>
      <h1>把目标，拆成每天的小进步。</h1>
      <p>先补薄弱基础，再走向更复杂的知识。</p>
    </div>
    <span class="tag"
      >{{ done }} / {{ plan?.tasks.length || 0 }} 个任务已完成</span
    >
  </div>
  <PageState
    :loading="loading"
    :error="error"
    :empty="!store.courseId"
    @retry="load"
    ><section class="card plan-config">
      <label
        >考试日期<el-date-picker
          v-model="exam"
          type="date"
          value-format="YYYY-MM-DD"
          :disabled-date="(d: Date) => localDate(d) <= localDate()"
          placeholder="选择日期"
          aria-label="考试日期" /></label
      ><label
        >每天可用时长<el-input-number
          v-model="minutes"
          :min="15"
          :max="240"
          :step="15"
        /><small>分钟</small></label
      ><el-button type="primary" :loading="busy" @click="generate">{{
        plan ? "重新生成计划" : "生成学习计划"
      }}</el-button>
    </section>
    <p v-if="!DEMO_MODE && !plan" class="fine-print">
      请先在「知识图谱」中新建知识点，或将课程资料中的片段保存为知识点。
    </p>
    <p v-if="DEMO_MODE" class="fine-print">
      演示计划按薄弱程度分配最多 7
      天任务；重新生成会替换当前演示计划。真实拓扑排序与动态调整由后端提供。
    </p>
    <el-empty
      v-if="!plan?.tasks.length"
      description="设定考试日期，生成第一份学习计划"
    />
    <div v-else>
      <div class="plan-progress">
        <span>你的学习进度</span
        ><el-progress
          :percentage="Math.round((done / plan.tasks.length) * 100)"
          color="#39816a"
        />
      </div>
      <section v-for="group in groups" :key="group.date" class="plan-day">
        <div class="day-label">
          <strong>{{ group.date.slice(5).replace("-", " / ") }}</strong><span
            >{{
              group.tasks.reduce((sum, t) => sum + t.est_minutes, 0)
            }}
            分钟</span
          >
        </div>
        <div class="day-tasks">
          <article
            v-for="task in group.tasks"
            :key="task.id"
            class="card task-card"
            :class="{ done: task.status === 'done' }"
          >
            <el-checkbox
              :model-value="task.status === 'done'"
              :disabled="!!saving"
              :aria-label="'完成 ' + task.title"
              @change="toggle(task)"
            />
            <div>
              <h3>{{ task.title }}</h3>
              <p>{{ task.reason }}</p>
            </div>
            <span class="tag">{{ task.est_minutes }} 分钟</span>
          </article>
        </div>
      </section>
    </div></PageState
  >
</template>
