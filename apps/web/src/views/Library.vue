<script setup lang="ts">
import { ref, onMounted, onUnmounted, computed } from "vue";
import { UploadCloud, FileText, Trash2, RefreshCw } from "lucide-vue-next";
import { ElMessage, ElMessageBox } from "element-plus";
import { api, DEMO_MODE, LOCAL_MODE } from "../api";
import { useWorkspace } from "../stores/workspace";
import type { Material, Source } from "../api/types";
import PageState from "../components/PageState.vue";
import CitationPanel from "../components/CitationPanel.vue";
import { useLoad } from "../composables/useLoad";
const store = useWorkspace();
const writable = computed(
  () =>
    DEMO_MODE ||
    store.courses.find((c) => c.id === store.courseId)?.owner_id ===
      store.user?.id,
);
const fragments = ref<Source[]>([]);
const limit = LOCAL_MODE ? 20 : 50;
const materials = ref<Material[]>([]);
const { loading, error, run } = useLoad();
const busy = ref(false);
const source = ref<Source | null>(null);
let timer: ReturnType<typeof setTimeout> | undefined;
let disposed = false;
const pollError = ref("");
let started = Date.now();
const slow = ref(false);
const labels: Record<Material["status"], string> = {
  queued: "排队中",
  parsing: "解析中",
  chunking: "分块中",
  extracting: "抽取知识点",
  embedding: "向量化中",
  merging: "合并中",
  ready: "就绪",
  failed: "解析失败",
};
function schedule() {
  clearTimeout(timer);
  if (
    !disposed &&
    materials.value.some((m) => !["ready", "failed"].includes(m.status))
  )
    timer = setTimeout(poll, 2000);
}
async function poll() {
  try {
    const pending = materials.value.filter(
      (m) => !["ready", "failed"].includes(m.status),
    );
    const values = await Promise.all(pending.map((m) => api.material(m.id)));
    if (disposed) return;
    materials.value = materials.value.map(
      (m) => values.find((v) => v.id === m.id) || m,
    );
    pollError.value = "";
    slow.value = Date.now() - started > 300000;
    schedule();
  } catch (e) {
    if (!disposed) pollError.value = (e as Error).message;
  }
}
function load() {
  if (store.courseId)
    void run(async () => {
      const data = await api.materials(store.courseId);
      if (!disposed) {
        materials.value = data;
        schedule();
      }
    });
}
async function upload(files: FileList | null) {
  if (!files || busy.value || !store.courseId) return;
  busy.value = true;
  try {
    for (const file of Array.from(files)) {
      if (
        !(
          LOCAL_MODE
            ? /\.(pdf|docx|md|txt)$/i
            : /\.(pdf|docx?|md|txt|png|jpe?g|webp)$/i
        ).test(file.name)
      ) {
        ElMessage.warning(`${file.name}：不支持的格式`);
        continue;
      }
      if (file.size > limit * 1024 * 1024 || file.size === 0) {
        ElMessage.warning(`${file.name}：文件必须大于 0 且不超过 ${limit} MB`);
        continue;
      }
      if (disposed) break;
      try {
        materials.value.unshift(await api.upload(store.courseId, file));
      } catch (e) {
        ElMessage.error(file.name + " · " + (e as Error).message);
      }
    }
    started = Date.now();
    schedule();
  } catch (e) {
    ElMessage.error((e as Error).message);
  } finally {
    busy.value = false;
  }
}
function inputFiles(e: Event) {
  const input = e.target as HTMLInputElement;
  void upload(input.files);
  input.value = "";
}
async function remove(m: Material) {
  try {
    await ElMessageBox.confirm(
      `删除“${m.filename}”及其解析内容？`,
      "删除资料",
      { type: "warning", confirmButtonText: "删除", cancelButtonText: "取消" },
    );
    await api.deleteMaterial(m.id);
    materials.value = materials.value.filter((x) => x.id !== m.id);
  } catch (e) {
    if (e instanceof Error) ElMessage.error(e.message);
  }
}
async function preview(m: Material) {
  try {
    const chunks = await api.chunks(m.id);
    fragments.value = chunks;
    if (chunks.length) source.value = chunks[0]!;
    else
      ElMessage.info(
        DEMO_MODE
          ? "演示上传仅模拟状态，不解析真实文件；可查看预置课件的引用。"
          : "暂时没有解析片段。",
      );
  } catch (e) {
    ElMessage.error((e as Error).message);
  }
}
async function retry(m: Material) {
  try {
    await api.reparse(m.id);
    if (!DEMO_MODE) {
      Object.assign(m, await api.material(m.id));
      schedule();
      return;
    }
    m.status = "queued";
    m.progress = 0;
    schedule();
  } catch (e) {
    ElMessage.error((e as Error).message);
  }
}
onMounted(load);
onUnmounted(() => {
  disposed = true;
  clearTimeout(timer);
});
</script>
<template>
  <div class="page-heading">
    <div>
      <h1>让每份资料，都成为知识的起点。</h1>
      <p>
        {{
          LOCAL_MODE
            ? "上传后点击「查看片段」，可将原文保存为知识点。"
            : "集中管理课件、笔记和截图，追踪解析进度。"
        }}
      </p>
    </div>
    <span class="tag">{{ materials.length }} 份资料</span>
  </div>
  <PageState
    :loading="loading"
    :error="error"
    :empty="!store.courseId"
    @retry="load"
    ><label
      v-if="writable"
      class="upload-zone"
      :class="{ disabled: busy }"
      @dragover.prevent
      @drop.prevent="upload($event.dataTransfer?.files || null)"
      ><input
        type="file"
        multiple
        :accept="
          LOCAL_MODE
            ? '.pdf,.docx,.md,.txt'
            : '.pdf,.doc,.docx,.md,.txt,.png,.jpg,.jpeg,.webp'
        "
        :disabled="busy"
        aria-label="上传资料"
        @change="inputFiles"
      /><UploadCloud :size="34" />
      <h3>{{ busy ? "正在添加资料…" : "拖入资料，或者点击上传" }}</h3>
      <p>
        {{
          LOCAL_MODE
            ? "文字版 PDF / DOCX / Markdown / TXT · 每份最多 20 MB，暂不支持扫描件"
            : "PDF / Word / Markdown / TXT / 图片 · 单个文件不超过 50 MB"
        }}
      </p>
      <span class="tag">{{
        DEMO_MODE
          ? "演示：只模拟进度，不上传或解析文件"
          : "自动解析 · 按课程归档"
      }}</span></label
    >
    <p v-else class="muted">班级共享课程，资料仅供查看。</p>
    <el-alert v-if="pollError" :title="pollError" type="error" :closable="false"
      ><el-button size="small" @click="poll">重试进度查询</el-button></el-alert
    ><el-alert
      v-if="slow"
      title="文件较大，处理超过 5 分钟，请稍候。"
      :closable="false" />
    <section class="card">
      <div class="section-heading">
        <h2>课程资料</h2>
        <button class="icon-button" aria-label="刷新资料" @click="load">
          <RefreshCw :size="17" />
        </button>
      </div>
      <el-empty
        v-if="!materials.length"
        description="还没有资料，试着上传第一份课件吧"
      />
      <article v-for="m in materials" :key="m.id" class="material-row">
        <span class="file-icon"><FileText :size="23" /></span>
        <div class="material-info">
          <strong>{{ m.filename }}</strong><small
            >{{ m.size ? `${(m.size / 1024).toFixed(1)} KB · ` : ""
            }}{{
              m.status === "ready"
                ? `${m.chunk_count || 0} 个片段` +
                  (m.kp_count == null ? "" : " · " + m.kp_count + " 个知识点")
                : labels[m.status]
            }}</small
          ><el-progress
            v-if="!['ready', 'failed'].includes(m.status)"
            :percentage="Math.round(m.progress * 100)"
          />
          <p v-if="m.stage_error" class="error-text">{{ m.stage_error }}</p>
        </div>
        <span class="status" :class="m.status">{{
          labels[m.status]
        }}</span><el-button v-if="m.status === 'ready'" text @click="preview(m)"
          >查看片段</el-button
        ><el-button
          v-if="
            writable &&
            (m.status === 'failed' || (!DEMO_MODE && m.status === 'ready'))
          "
          text
          @click="retry(m)"
          >重新解析</el-button
        ><button
          class="icon-button"
          v-if="writable"
          :aria-label="'删除 ' + m.filename"
          @click="remove(m)"
        >
          <Trash2 :size="17" />
        </button>
      </article></section></PageState
  ><CitationPanel
    :source="source"
    :fragments="fragments"
    @change="source = $event"
    @close="source = null"
  />
</template>
