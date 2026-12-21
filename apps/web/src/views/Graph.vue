<script setup lang="ts">
import { ref, onMounted, computed, watch } from "vue";
import { useRouter } from "vue-router";
import { ElMessage, ElMessageBox } from "element-plus";
import { api, DEMO_MODE } from "../api";
import { json, request } from "../api/http";
import { useWorkspace } from "../stores/workspace";
import type { Edge, GraphData, KnowledgePoint, Source } from "../api/types";
import GraphCanvas from "../components/GraphCanvas.vue";
import PageState from "../components/PageState.vue";
import CitationPanel from "../components/CitationPanel.vue";
import { useLoad } from "../composables/useLoad";
const store = useWorkspace();
const router = useRouter();
const graph = ref<GraphData>({ nodes: [], edges: [] });
const selected = ref<KnowledgePoint | null>(null);
const search = ref("");
const filter = ref("all");
const source = ref<Source | null>(null);
const canvas = ref<InstanceType<typeof GraphCanvas>>();
const { loading, error, run } = useLoad();
const canEdit = computed(() => {
  const course = store.courses.find((c) => c.id === store.courseId);
  return (
    !!course &&
    (DEMO_MODE || (!!course.owner_id && course.owner_id === store.user?.id))
  );
});
const editing = ref<"create" | "update" | "link" | "">("");
const saving = ref(false);
const edit = ref({ name: "", summary: "", difficulty: 3 });
const relationNames: Record<Edge["type"], string> = {
  depends_on: "依赖",
  contains: "包含",
  related: "关联",
  analogy: "类比",
};
const relation = ref<Edge["type"]>("depends_on");
const target = ref("");
const targets = computed(() =>
  graph.value.nodes.filter((n) => n.id !== selected.value?.id),
);
const duplicate = computed(() =>
  graph.value.edges.some(
    (e) =>
      e.source_id === selected.value?.id &&
      e.target_id === target.value &&
      e.type === relation.value,
  ),
);
const nodes = computed(() =>
  graph.value.nodes.filter(
    (n) =>
      n.name.includes(search.value) &&
      (filter.value !== "weak" || (!n.unassessed && n.p_mastery < 0.45)),
  ),
);
const edges = computed(() =>
  graph.value.edges.filter(
    (e) =>
      e.source_id === selected.value?.id || e.target_id === selected.value?.id,
  ),
);
const name = (id: string) =>
  graph.value.nodes.find((n) => n.id === id)?.name || id;
async function load(activeId = selected.value?.id) {
  if (!store.courseId) return;
  await run(async () => {
    graph.value = await api.graph(store.courseId);
    selected.value = graph.value.nodes.find((n) => n.id === activeId) ?? null;
  });
}
function choose(id: string) {
  if (saving.value) return;
  selected.value = graph.value.nodes.find((n) => n.id === id) || null;
}
type PointDetail = {
  aliases: string[];
  p_mastery: number | null;
  sources: {
    id: string;
    heading_path: string;
    page_no: number | null;
    content: string;
  }[];
};
const detail = ref<PointDetail | null>(null);
const detailError = ref("");
const retryDetail = ref(0);
watch([selected, retryDetail], async ([point], _, cleanup) => {
  detail.value = null;
  detailError.value = "";
  if (!point || DEMO_MODE) return;
  const controller = new AbortController();
  cleanup(() => controller.abort());
  try {
    const data = await request<PointDetail>(
      `/kps/${encodeURIComponent(point.id)}`,
      {
        signal: AbortSignal.any([
          controller.signal,
          AbortSignal.timeout(30000),
        ]),
      },
    );
    if (!controller.signal.aborted) detail.value = data;
  } catch (e) {
    if (!controller.signal.aborted)
      detailError.value =
        e instanceof Error ? e.message : "知识点详情加载失败。";
  }
});
function startEdit(mode: "create" | "update" | "link") {
  if (saving.value || !canEdit.value) return;
  const point = mode === "update" ? selected.value : null;
  edit.value = {
    name: point?.name ?? "",
    summary: point?.summary ?? "",
    difficulty: point?.difficulty ?? 3,
  };
  target.value = "";
  relation.value = "depends_on";
  editing.value = mode;
}
const valid = computed(() =>
  editing.value === "link"
    ? !!target.value && !duplicate.value
    : !!edit.value.name.trim() && Number.isInteger(edit.value.difficulty),
);
async function save() {
  if (saving.value || !valid.value || !editing.value || !canEdit.value) return;
  const mode = editing.value;
  const cid = store.courseId;
  let activeId = selected.value?.id;
  const patch = {
    ...edit.value,
    name: edit.value.name.trim(),
    summary: edit.value.summary.trim(),
  };
  saving.value = true;
  try {
    if (mode === "create" && !DEMO_MODE) {
      const point = await request<{ id: string }>(
        `/courses/${encodeURIComponent(cid)}/kps`,
        {
          method: "POST",
          body: json(patch),
        },
      );
      activeId = point.id;
      search.value = "";
      filter.value = "all";
    } else if (mode === "link" && activeId && !DEMO_MODE) {
      await request(`/kps/${encodeURIComponent(activeId)}/edges`, {
        method: "POST",
        body: json({ target_id: target.value, type: relation.value }),
      });
    } else if (mode === "update" && activeId) {
      await api.updateKp(cid, activeId, patch);
    } else return;
    editing.value = "";
    ElMessage.success(
      { create: "知识点已创建", update: "知识点已更新", link: "关系已添加" }[
        mode
      ],
    );
    if (cid === store.courseId) await load(activeId);
  } catch (e) {
    ElMessage.error((e as Error).message);
  } finally {
    saving.value = false;
  }
}
async function remove(edge?: Edge) {
  const point = selected.value;
  const cid = store.courseId;
  if (saving.value || !canEdit.value || !point || (!edge && DEMO_MODE)) return;
  saving.value = true;
  try {
    const prompt = edge
      ? `删除“${name(edge.source_id)} ${relationNames[edge.type]} ${name(edge.target_id)}”这条关系？`
      : `删除“${point.name}”及其全部关联关系？`;
    await ElMessageBox.confirm(prompt, edge ? "删除关系" : "删除知识点", {
      confirmButtonText: "删除",
      cancelButtonText: "取消",
      type: "warning",
    });
    if (cid !== store.courseId) return;
    if (edge) await api.deleteEdge(cid, edge.id);
    else
      await request(`/kps/${encodeURIComponent(point.id)}`, {
        method: "DELETE",
      });
    ElMessage.success(edge ? "关系已删除" : "知识点已删除");
    if (cid === store.courseId) await load(edge ? point.id : "");
  } catch (e) {
    if (e instanceof Error) ElMessage.error(e.message);
  } finally {
    saving.value = false;
  }
}
onMounted(() => load());
</script>
<template>
  <div class="page-heading">
    <div>
      <h1>看见知识之间的联系。</h1>
      <p>从一个节点出发，把薄弱的前置知识补起来。</p>
    </div>
    <div class="graph-actions">
      <span class="tag">
        {{ graph.nodes.length }} 个节点 ·
        {{ graph.edges.filter((e) => e.confidence >= 0.5).length }} 条关系
      </span>
      <el-button
        v-if="!DEMO_MODE && canEdit && graph.nodes.length"
        type="primary"
        :disabled="saving || loading || !!error"
        @click="startEdit('create')"
      >
        新建知识点
      </el-button>
    </div>
  </div>
  <PageState
    :loading="loading"
    :error="error"
    :empty="!graph.nodes.length && (DEMO_MODE || !store.courseId)"
    @retry="load()"
  >
    <el-empty
      v-if="!graph.nodes.length"
      class="card"
      :description="
        canEdit
          ? '这门课还没有知识点。先创建一个，再添加知识点之间的关系。'
          : '这门课还没有知识点。'
      "
    >
      <el-button
        v-if="canEdit"
        type="primary"
        :disabled="saving"
        @click="startEdit('create')"
      >
        新建知识点
      </el-button>
    </el-empty>
    <div v-else class="graph-layout">
      <section class="card graph-panel">
        <div class="section-heading">
          <div class="legend">
            <span><i class="green" />已掌握 ≥{{ DEMO_MODE ? 75 : 80 }}%</span
            ><span><i class="yellow" />学习中</span
            ><span><i class="red" />待巩固 &lt;45%</span>
            <span v-if="!DEMO_MODE"><i class="unassessed" />未评估</span>
          </div>
          <el-button size="small" @click="canvas?.reset()">重置布局</el-button>
          <el-button
            size="small"
            :disabled="graph.nodes.length < 2"
            @click="canvas?.force()"
            >力导向</el-button
          >
        </div>
        <GraphCanvas ref="canvas" :data="graph" @select="choose" />
        <p class="fine-print">
          拖动节点 · 滚轮缩放 · 虚线箭头：当前知识 → 依赖的前置知识
        </p>
      </section>
      <section class="card node-panel">
        <template v-if="selected"
          ><button
            class="text-button"
            :disabled="saving"
            @click="selected = null"
          >
            ← 全部知识点</button
          ><span class="eyebrow">KNOWLEDGE DETAIL</span>
          <h2>{{ selected.name }}</h2>
          <p v-if="selected.unassessed || detail?.p_mastery === null">
            尚无掌握度记录
          </p>
          <el-progress
            v-else
            :percentage="Math.round(selected.p_mastery * 100)"
            :color="selected.p_mastery < 0.45 ? '#cf8069' : '#5b9d84'"
          />
          <p v-if="!DEMO_MODE">难度 {{ selected.difficulty }} / 5</p>
          <p v-if="detail?.aliases.length">
            别名 {{ detail.aliases.join("、") }}
          </p>
          <p class="summary">{{ selected.summary || "暂无摘要。" }}</p>
          <div v-if="DEMO_MODE || canEdit" class="action-row">
            <el-button
              v-if="DEMO_MODE"
              type="primary"
              @click="
                router.push({ path: '/quiz', query: { kp: selected.id } })
              "
              >专项练习</el-button
            ><el-button
              v-if="canEdit"
              :disabled="saving"
              @click="startEdit('update')"
              >校正知识点</el-button
            >
          </div>
          <h3>原文出处</h3>
          <template v-if="DEMO_MODE">
            <button
              v-for="s in selected.sources"
              :key="s.chunk_id"
              class="citation"
              @click="source = s"
            >
              {{ s.heading }} · 第 {{ s.page_no }} 页 ↗
            </button>
            <p v-if="!selected.sources.length" class="muted">暂无原文出处。</p>
          </template>
          <div v-else-if="detailError" role="alert">
            {{ detailError }}
            <el-button text type="primary" @click="retryDetail++"
              >重试</el-button
            >
          </div>
          <p v-else-if="!detail" role="status">正在读取出处…</p>
          <template v-else>
            <details
              v-for="(chunk, i) in detail.sources"
              :key="chunk.id"
              class="citation"
            >
              <summary>
                {{ chunk.heading_path || `原文片段 ${i + 1}` }}
                <span v-if="chunk.page_no != null">
                  · 第 {{ chunk.page_no }} 页</span
                >
              </summary>
              <p class="summary">{{ chunk.content }}</p>
            </details>
            <p v-if="!detail.sources.length" class="muted">暂无原文出处。</p>
          </template>
          <div class="relation-heading">
            <h3>相关关系</h3>
            <el-button
              v-if="!DEMO_MODE && canEdit"
              text
              type="primary"
              :disabled="saving || !targets.length"
              @click="startEdit('link')"
              >添加关系</el-button
            >
          </div>
          <p v-if="!edges.length" class="muted">
            {{
              !DEMO_MODE && canEdit && !targets.length
                ? "再新建一个知识点即可添加关系。"
                : "暂无关联关系。"
            }}
          </p>
          <div v-for="e in edges" :key="e.id" class="edge-row">
            <span
              >{{ name(e.source_id) }}
              {{ relationNames[e.type] }}
              {{ name(e.target_id) }}</span
            ><el-button
              v-if="canEdit"
              text
              type="danger"
              :disabled="saving"
              @click="remove(e)"
              >删除</el-button
            >
          </div>
          <el-button
            v-if="!DEMO_MODE && canEdit"
            link
            type="danger"
            class="delete-point"
            :disabled="saving"
            @click="remove()"
            >删除知识点</el-button
          > </template
        ><template v-else
          ><h2>知识点索引</h2>
          <el-input
            v-model="search"
            placeholder="搜索知识点"
            aria-label="搜索知识点"
            clearable
          /><el-radio-group v-model="filter" size="small" class="filter-row"
            ><el-radio-button value="all">全部</el-radio-button
            ><el-radio-button value="weak"
              >待巩固</el-radio-button
            ></el-radio-group
          >
          <div class="node-list">
            <button v-for="n in nodes" :key="n.id" @click="choose(n.id)">
              <span>{{ n.name }}</span><small>{{
                n.unassessed ? "未评估" : Math.round(n.p_mastery * 100) + "%"
              }}</small>
            </button>
            <p v-if="!nodes.length" class="muted">没有匹配的知识点</p>
          </div></template
        >
      </section>
    </div>
  </PageState>
  <CitationPanel :source="source" @close="source = null" />
  <el-dialog
    :model-value="!!editing"
    :close-on-click-modal="!saving"
    :close-on-press-escape="!saving"
    :show-close="!saving"
    @update:model-value="editing = ''"
    :title="
      editing === 'create'
        ? '新建知识点'
        : editing === 'link'
          ? '添加关系'
          : '校正知识点'
    "
    width="min(500px, 94vw)"
  >
    <el-form label-position="top" :disabled="saving" @submit.prevent="save">
      <template v-if="editing === 'link'">
        <el-form-item label="起点">{{ selected?.name }}</el-form-item>
        <el-form-item label="关系">
          <el-select v-model="relation">
            <el-option
              v-for="(label, key) in relationNames"
              :key="key"
              :value="key"
              :label="label"
            />
          </el-select>
        </el-form-item>
        <el-form-item
          :label="relation === 'depends_on' ? '前置知识点' : '目标知识点'"
          :error="duplicate ? '这条关系已存在。' : ''"
        >
          <el-select v-model="target" filterable placeholder="选择知识点">
            <el-option
              v-for="n in targets"
              :key="n.id"
              :value="n.id"
              :label="n.name"
            />
          </el-select>
        </el-form-item>
      </template>
      <template v-else>
        <el-form-item label="名称">
          <el-input
            v-model="edit.name"
            maxlength="200"
            placeholder="输入知识点名称"
          />
        </el-form-item>
        <el-form-item label="摘要">
          <el-input
            v-model="edit.summary"
            type="textarea"
            :rows="4"
            maxlength="3000"
          />
        </el-form-item>
        <el-form-item label="难度">
          <el-input-number
            v-model="edit.difficulty"
            :min="1"
            :max="5"
            :precision="0"
          />
        </el-form-item>
      </template>
    </el-form>
    <template #footer>
      <el-button :disabled="saving" @click="editing = ''">取消</el-button>
      <el-button
        type="primary"
        :loading="saving"
        :disabled="!valid"
        @click="save"
      >
        保存
      </el-button>
    </template>
  </el-dialog>
</template>
<style scoped>
.graph-actions,
.relation-heading {
  display: flex;
  align-items: center;
  flex-wrap: wrap;
  gap: 10px;
}
.relation-heading {
  margin-top: 20px;
  justify-content: space-between;
}
.relation-heading h3 {
  margin: 0;
}
.unassessed {
  background: #9ca9b3;
}
.node-panel {
  min-width: 0;
  overflow-wrap: anywhere;
}
.summary {
  white-space: pre-wrap;
  max-height: 240px;
  overflow: auto;
}
.delete-point {
  margin-top: 24px;
}
</style>
