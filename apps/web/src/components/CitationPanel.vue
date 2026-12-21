<script setup lang="ts">
import { computed } from "vue";
import { ElMessage, ElMessageBox } from "element-plus";
import { api, DEMO_MODE } from "../api";
import { fetchApi } from "../api/http";
import { useWorkspace } from "../stores/workspace";
import type { Source } from "../api/types";
const props = defineProps<{ source: Source | null; fragments?: Source[] }>();
defineEmits<{ close: []; change: [source: Source] }>();
const store = useWorkspace();
const writable = computed(
  () =>
    !DEMO_MODE &&
    store.courses.find((c) => c.id === store.courseId)?.owner_id ===
      store.user?.id,
);
const current = computed(
  () =>
    props.fragments?.findIndex((s) => s.chunk_id === props.source?.chunk_id) ??
    -1,
);
async function savePoint() {
  if (!props.source) return;
  const selected = props.source,
    course = store.courseId;
  try {
    const { value } = await ElMessageBox.prompt(
      "此片段会作为来源，前 500 字将作为知识点摘要。",
      "保存为知识点",
      {
        inputPlaceholder: "输入知识点名称",
        inputValidator: (v) =>
          (!!v?.trim() && v.trim().length <= 200) || "请输入 1 到 200 个字",
      },
    );
    await api.savePoint(course, value.trim(), selected);
    ElMessage.success("已保存，可在知识图谱中编辑和添加关系");
  } catch (e) {
    if (e instanceof Error) ElMessage.error(e.message);
  }
}
async function download() {
  if (!props.source?.material_id) return;
  try {
    const res = await fetchApi(
      "/materials/" + encodeURIComponent(props.source.material_id) + "/file",
    );
    const header = res.headers.get("content-disposition") || "";
    const encoded = header.match(/filename\*=utf-8''([^;]+)/i)?.[1];
    const a = document.createElement("a");
    a.download = encoded
      ? decodeURIComponent(encoded)
      : header.match(/filename="([^"]+)"/i)?.[1] || "课程资料";
    a.href = URL.createObjectURL(await res.blob());
    a.click();
    setTimeout(() => URL.revokeObjectURL(a.href), 30000);
  } catch (e) {
    ElMessage.error((e as Error).message);
  }
}
const safeUrl = computed(() => {
  if (!props.source?.file_url) return "";
  try {
    const u = new URL(props.source.file_url, location.origin);
    return ["http:", "https:"].includes(u.protocol)
      ? `${u.href.split("#")[0]}#page=${props.source.page_no}`
      : "";
  } catch {
    return "";
  }
});
</script>
<template>
  <el-drawer
    :model-value="!!source"
    title="原文出处"
    size="min(560px, 94vw)"
    @close="$emit('close')"
    ><template v-if="source"
      ><span class="eyebrow">{{
        source.page_no ? "第 " + source.page_no + " 页" : "原文片段"
      }}</span>
      <el-pagination
        v-if="fragments && fragments.length > 1"
        layout="prev, pager, next"
        :pager-count="5"
        :page-size="1"
        :total="fragments.length"
        :current-page="current + 1"
        @current-change="
          (i: number) =>
            fragments?.[i - 1] && $emit('change', fragments[i - 1]!)
        "
      />
      <h2>{{ source.heading }}</h2>
      <p class="muted">以下为引用的原文片段</p>
      <blockquote class="source-quote">
        <mark>{{ source.snippet }}</mark>
      </blockquote>
      <a
        v-if="safeUrl"
        :href="safeUrl"
        target="_blank"
        rel="noopener noreferrer"
        class="button-link"
        >打开原文第 {{ source.page_no }} 页 ↗</a
      ><el-button v-else-if="!DEMO_MODE && source.material_id" @click="download"
        >下载原文件</el-button
      ><el-alert
        v-else
        title="当前提供片段定位；原 PDF 文件链接尚未接入。"
        :closable="false"
        type="info"
      /><el-button v-if="writable" type="primary" @click="savePoint"
        >保存为知识点</el-button
      ></template
    ></el-drawer
  >
</template>
