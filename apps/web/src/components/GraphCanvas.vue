<script setup lang="ts">
import { ref, onMounted, onUnmounted, watch } from "vue";
import { Graph, NodeEvent } from "@antv/g6";
import { DEMO_MODE } from "../api/http";
import type { GraphData } from "../api/types";
const props = defineProps<{ data: GraphData }>();
const emit = defineEmits<{ select: [id: string] }>();
const host = ref<HTMLDivElement>();
const error = ref("");
let graph: Graph | undefined;
let observer: ResizeObserver | undefined;
let disposed = false;
const color = (p: number) =>
  p >= (DEMO_MODE ? 0.75 : 0.8) ? "#5b9d84" : p >= 0.45 ? "#cfb25e" : "#cf8069";
async function draw() {
  if (!host.value || disposed) return;
  error.value = "";
  graph?.destroy();
  const data = props.data;
  const instance = new Graph({
    container: host.value,
    width: host.value.clientWidth,
    height: 520,
    autoFit: data.nodes.length <= 2 ? "center" : "view",
    padding: 45,
    animation: false,
    data: {
      nodes: data.nodes.map((n, index) => ({
        id: n.id,
        data: { name: n.name },
        style: {
          x:
            host.value!.clientWidth / 2 +
            (index === 0
              ? 0
              : Math.cos(
                  (index < 8
                    ? index / 7
                    : (index - 8) / Math.max(1, data.nodes.length - 8)) *
                    Math.PI *
                    2,
                ) * (index < 8 ? 95 : 205)),
          y:
            250 +
            (index === 0
              ? 0
              : Math.sin(
                  (index < 8
                    ? index / 7
                    : (index - 8) / Math.max(1, data.nodes.length - 8)) *
                    Math.PI *
                    2,
                ) * (index < 8 ? 95 : 205)),
          fill: n.unassessed ? "#9ca9b3" : color(n.p_mastery),
          size: index === 0 ? 44 : 22,
          labelText: n.name.length > 16 ? n.name.slice(0, 15) + "…" : n.name,
          labelFill: "#34483f",
          labelFontSize: 11,
          labelPlacement: "bottom",
          lineWidth: 3,
          stroke: "#fff",
        },
      })),
      edges: data.edges
        .filter((e) => e.confidence >= 0.5)
        .map((e) => ({
          id: e.id,
          source: e.source_id,
          target: e.target_id,
          style: {
            stroke: e.type === "depends_on" ? "#c68a72" : "#bfd4ca",
            lineWidth: e.type === "depends_on" ? 2 : 1,
            endArrow: e.type === "depends_on",
            lineDash: e.type === "depends_on" ? [5, 4] : undefined,
          },
        })),
    },

    behaviors: ["drag-canvas", "zoom-canvas", "drag-element"],
  });
  graph = instance;
  instance.on(NodeEvent.CLICK, (e) => {
    if ("target" in e && e.target && "id" in e.target)
      emit("select", String(e.target.id));
  });
  try {
    await instance.render();
  } catch (e) {
    if (!disposed && graph === instance) error.value = (e as Error).message;
  }
}
onMounted(() => {
  void draw();
  observer = new ResizeObserver(() => {
    if (graph && host.value) graph.setSize(host.value.clientWidth, 520);
  });
  if (host.value) observer.observe(host.value);
});
watch(
  () => props.data,
  () => void draw(),
);
onUnmounted(() => {
  disposed = true;
  observer?.disconnect();
  graph?.destroy();
});
async function force() {
  const current = graph;
  if (!current || props.data.nodes.length < 2) return;
  try {
    current.setLayout({
      type: "d3-force",
      preventOverlap: true,
      linkDistance: 70,
      nodeStrength: -80,
    });
    await current.layout();
    if (!disposed && current === graph) await current.fitView();
  } catch (e) {
    if (!disposed && current === graph) error.value = (e as Error).message;
  }
}
defineExpose({ fit: () => graph?.fitView(), force, reset: draw });
</script>
<template>
  <div>
    <div
      ref="host"
      class="graph-canvas"
      role="img"
      aria-label="知识图谱，可拖动和缩放；也可使用右侧列表选择知识点"
    />
    <p v-if="error" class="error-text">
      图谱显示失败：{{ error }}。仍可使用知识点列表。
    </p>
  </div>
</template>
