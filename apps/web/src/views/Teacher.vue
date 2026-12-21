<script setup lang="ts">
import { computed, ref, onMounted } from "vue";
import { ElMessage } from "element-plus";
import { api, DEMO_MODE } from "../api";
import { localDate } from "../api/demo";
import { useWorkspace } from "../stores/workspace";
import type { ClassInfo, Overview } from "../api/types";
import PageState from "../components/PageState.vue";
import { useLoad } from "../composables/useLoad";
const store = useWorkspace();
const classes = ref<ClassInfo[]>([]);
const selected = ref("");
const data = ref<Overview | null>(null);
const { loading, error, run } = useLoad();
const dialog = ref(false);
const title = ref("二叉树遍历巩固练习");
const date = new Date();
date.setDate(date.getDate() + 7);
const due = ref(localDate(date));
const busy = ref(false);
const newClass = ref(false);
const className = ref("");
const currentClass = computed(() => classes.value.find((c) => c.id === selected.value));
const course = computed(() => store.courses.find((c) => c.id === store.courseId));
const canCreate = computed(() =>
  !!course.value && course.value.owner_id === store.user?.id,
);
function load() {
  void run(async () => {
    const list = await api.classes();
    classes.value = DEMO_MODE ? list : list.filter((c) => c.course_id === store.courseId);
    if (!currentClass.value) selected.value = classes.value[0]?.id || "";
    data.value = selected.value ? await api.overview(selected.value) : null;
  });
}
async function createClass() {
  const name = className.value.trim();
  if (!canCreate.value || busy.value || !name) return;
  busy.value = true;
  try {
    const room = await api.createClass(store.courseId, name);
    selected.value = room.id;
    newClass.value = false;
    className.value = "";
    ElMessage.success("班级已创建，可以邀请学生加入了");
    load();
  } catch (e) {
    ElMessage.error((e as Error).message);
  } finally {
    busy.value = false;
  }
}
async function assign() {
  if (!title.value.trim() || !due.value || due.value < localDate()) {
    ElMessage.warning("请填写标题和有效截止日期");
    return;
  }
  busy.value = true;
  try {
    const graph = await api.graph(store.courseId);
    await api.assign(
      selected.value,
      title.value.trim(),
      due.value + "T23:59:59",
      graph.nodes.slice(0, 1).map((n) => n.id),
    );
    dialog.value = false;
    load();
    ElMessage.success("练习已下发");
  } catch (e) {
    ElMessage.error((e as Error).message);
  } finally {
    busy.value = false;
  }
}
onMounted(load);
</script>
<template>
  <div class="page-heading">
    <div>
      <h1>看见班级共同的薄弱点。</h1>
      <p v-if="DEMO_MODE">从整体学情出发，为学生安排更有针对性的练习。</p>
      <p v-else>邀请学生加入当前课程，按班级查看知识点的平均掌握度。</p>
    </div>
    <el-button v-if="DEMO_MODE" type="primary" :disabled="!selected" @click="dialog = true"
      >下发练习</el-button
    >
    <el-button v-else-if="canCreate" type="primary" :disabled="loading" @click="newClass = true">
      创建班级
    </el-button>
  </div>
  <PageState :loading="loading" :error="error" :empty="DEMO_MODE && !data" @retry="load">
    <el-empty v-if="!DEMO_MODE && !classes.length" class="card"
      :description="canCreate ? '这门课还没有班级。创建班级后，即可获取邀请码。' : '请切换到自己创建的课程，再创建和管理班级。'"
    />
    <el-select v-if="classes.length" v-model="selected" aria-label="选择班级" @change="load"
      ><el-option
        v-for="c in classes"
        :key="c.id"
        :value="c.id"
        :label="c.name"
    /></el-select>
    <div v-if="!DEMO_MODE && data && currentClass" class="two-columns teacher-grid">
      <section class="card">
        <div class="section-heading">
          <h2>知识点平均掌握度</h2>
          <el-button text @click="load">刷新</el-button>
        </div>
        <el-empty v-if="!data.student_count" description="还没有学生加入这个班级" :image-size="90" />
        <el-empty v-else-if="!data.averages?.length" description="学生已加入，暂时还没有掌握度记录" :image-size="90" />
        <template v-else>
          <p class="muted">按平均掌握度从低到高排列，最多显示 10 个知识点。每项只统计有记录的学生。</p>
          <div v-for="row in data.averages" :key="row.name" class="average-row">
            <span>{{ row.name }}</span>
            <el-progress :percentage="Math.round(row.p_mastery * 100)" color="#39816a" />
          </div>
        </template>
      </section>
      <section class="card room-details">
        <div class="section-heading">
          <h2>{{ currentClass.name }}</h2>
          <span class="tag">{{ data.student_count ?? 0 }} 位学生</span>
        </div>
        <h3>班级邀请码</h3>
        <strong class="invite-code">{{ currentClass.join_code || "暂无邀请码" }}</strong>
        <p class="muted">学生登录后，选择“加入班级”并输入邀请码，即可查看课程。</p>
      </section>
    </div>
    <p v-if="!DEMO_MODE" class="fine-print">练习下发和成绩分布暂未开放。</p>
    <div v-if="DEMO_MODE && data" class="two-columns teacher-grid">
      <section class="card">
        <div class="section-heading">
          <h2>知识掌握热力图</h2>
          <span class="tag">{{ data.students.length }} 位学生</span>
        </div>
        <div class="heatmap-scroll">
          <table class="heatmap">
            <thead>
              <tr>
                <th>知识点</th>
                <th v-for="s in data.students" :key="s">{{ s }}</th>
              </tr>
            </thead>
            <tbody>
              <tr v-for="row in data.weak_points" :key="row.name">
                <th>{{ row.name }}</th>
                <td v-for="(value, i) in row.values" :key="i">
                  <span
                    :style="{
                      background:
                        value < 0.45
                          ? '#f4d8c8'
                          : value < 0.75
                            ? '#eee6c2'
                            : '#c9e2d4',
                    }"
                    >{{ Math.round(value * 100) }}%</span
                  >
                </td>
              </tr>
            </tbody>
          </table>
        </div>
      </section>
      <section class="card">
        <h2>得分分布</h2>
        <div v-for="d in data.distribution" :key="d.label" class="distribution">
          <span>{{ d.label }} 分</span
          ><el-progress
            :percentage="
              Math.round((d.count / Math.max(1, data.students.length)) * 100)
            "
            :show-text="false"
          /><b>{{ d.count }} 人</b>
        </div>
        <h2 class="assign-heading">已下发练习</h2>
        <article v-for="a in data.assignments" :key="a.id" class="assignment">
          <strong>{{ a.title }}</strong
          ><small>截止 {{ a.due_at.replace("T", " ") }}</small>
        </article>
        <el-empty
          v-if="!data.assignments.length"
          description="还没有下发练习"
          :image-size="70"
        />
      </section></div>
  </PageState>
  <el-dialog v-if="!DEMO_MODE" v-model="newClass" title="创建班级" width="min(460px,94vw)"
    :close-on-click-modal="false" :show-close="!busy" :close-on-press-escape="!busy">
    <p class="muted">所属课程 · {{ course?.title }}</p>
    <label>班级名称
      <el-input v-model="className" maxlength="100" placeholder="例如，数据结构一班"
        :disabled="busy" @keyup.enter="createClass" />
    </label>
    <template #footer>
      <el-button :disabled="busy" @click="newClass = false">取消</el-button>
      <el-button type="primary" :loading="busy" :disabled="!className.trim()" @click="createClass">
        确认创建
      </el-button>
    </template>
  </el-dialog>
  <el-dialog v-else v-model="dialog" title="下发班级练习" width="min(500px,94vw)"
    ><label>练习标题<el-input v-model="title" maxlength="80" /></label
    ><label
      >截止日期<el-date-picker
        v-model="due"
        type="date"
        value-format="YYYY-MM-DD"
    /></label>
    <p class="muted">5 道中等难度单选题 · 当前课程知识点</p>
    <template #footer
      ><el-button @click="dialog = false">取消</el-button
      ><el-button type="primary" :loading="busy" @click="assign"
        >确认下发</el-button
      ></template
    ></el-dialog
  >
</template>

<style scoped>
.room-details h2, .average-row span {
  overflow-wrap: anywhere;
}
.room-details .tag {
  flex-shrink: 0;
}
.invite-code {
  display: inline-block;
  max-width: 100%;
  overflow-wrap: anywhere;
  margin: 6px 0;
  color: #287c67;
  font-size: 1.45rem;
  letter-spacing: 0.1em;
  user-select: all;
}
.average-row {
  display: grid;
  grid-template-columns: minmax(0, 1fr) minmax(115px, 1.25fr);
  align-items: center;
  gap: 12px;
  padding: 14px 0;
  border-bottom: 1px solid #ebf1e3;
}
</style>
