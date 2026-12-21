import { DEMO_MODE, fetchApi, json, request } from "./http";
import { readSSE } from "./sse";
import type {
  User,
  Course,
  Material,
  GraphData,
  KnowledgePoint,
  Source,
  Quiz,
  QuizConfig,
  QuizResult,
  Plan,
  PlanTask,
  ClassInfo,
  Overview,
} from "./types";
import * as demo from "./demo";
export { DEMO_MODE };
export { LOCAL_MODE } from "./http";
const id = encodeURIComponent;
type ChunkRow = {
  id: string;
  material_id: string;
  heading_path: string;
  page_no: number | null;
  seq: number;
  content: string;
};
async function pages<T>(path: string): Promise<T[]> {
  const items: T[] = [];
  for (let page = 1; ; page++) {
    const data = await request<{ items: T[]; total: number }>(
      path + "?page=" + page + "&size=100",
    );
    items.push(...data.items);
    if (!data.items.length || items.length >= data.total) return items;
  }
}
export const api = {
  async login(
    email: string,
    password: string,
  ): Promise<{ user: User; access_token: string }> {
    const pair = await request<{ access_token: string; refresh_token: string }>(
      "/auth/login",
      {
        method: "POST",
        body: json({ email, password }),
      },
    );
    const user = await request<User & { email: string }>("/auth/me", {
      headers: { Authorization: "Bearer " + pair.access_token },
    });
    sessionStorage.setItem("xuezhi-refresh", pair.refresh_token);
    return {
      user: { ...user, nickname: user.nickname || user.email },
      access_token: pair.access_token,
    };
  },
  async register(email: string, password: string, nickname: string) {
    return request("/auth/register", {
      method: "POST",
      body: json({ email, password, nickname }),
    });
  },
  async courses(): Promise<Course[]> {
    return DEMO_MODE ? demo.copy(demo.db.courses) : pages<Course>("/courses");
  },
  async createCourse(title: string): Promise<Course> {
    if (!DEMO_MODE)
      return request("/courses", {
        method: "POST",
        body: json({ title, school: "", term: "" }),
      });
    const c = { id: demo.uid(), title, school: "个人课程", term: "自主学习" };
    demo.db.courses.push(c);
    demo.db.graphs[c.id] = { nodes: [], edges: [] };
    demo.save();
    return demo.copy(c);
  },
  async materials(cid: string): Promise<Material[]> {
    return DEMO_MODE
      ? demo.copy(demo.db.materials.filter((m) => m.course_id === cid))
      : pages<Material>(`/courses/${id(cid)}/materials`);
  },
  async upload(cid: string, file: File): Promise<Material> {
    if (!DEMO_MODE) {
      const form = new FormData();
      form.append("file", file);
      return request(`/courses/${id(cid)}/materials`, {
        method: "POST",
        body: form,
      });
    }
    const m: Material = {
      id: demo.uid(),
      course_id: cid,
      filename: file.name,
      size: file.size,
      status: "queued",
      progress: 0,
      created_at: new Date().toISOString(),
    };
    demo.db.materials.push(m);
    demo.save();
    return demo.copy(m);
  },
  async material(mid: string): Promise<Material> {
    if (!DEMO_MODE) return request(`/materials/${id(mid)}`);
    const m = demo.db.materials.find((m) => m.id === mid);
    if (!m) throw new Error("资料不存在");
    const stages: Material["status"][] = [
      "queued",
      "parsing",
      "chunking",
      "extracting",
      "embedding",
      "ready",
    ];
    if (m.status !== "ready" && m.status !== "failed") {
      const i = stages.indexOf(m.status) + 1;
      m.status = stages[Math.min(i, 5)]!;
      m.progress = i / 5;
      if (m.status === "ready") {
        m.chunk_count = 0;
        m.kp_count = 0;
      }
    }
    demo.save();
    return demo.copy(m);
  },
  async deleteMaterial(mid: string) {
    if (!DEMO_MODE)
      return request<void>(`/materials/${id(mid)}`, { method: "DELETE" });
    demo.db.materials = demo.db.materials.filter((m) => m.id !== mid);
    demo.save();
  },
  async reparse(mid: string) {
    if (!DEMO_MODE)
      return request(`/materials/${id(mid)}/reparse`, { method: "POST" });
    const m = demo.db.materials.find((m) => m.id === mid)!;
    m.status = "queued";
    m.progress = 0;
    demo.save();
  },
  async chunks(mid: string): Promise<Source[]> {
    return DEMO_MODE
      ? mid === "material-tree"
        ? [demo.source]
        : []
      : (await pages<ChunkRow>(`/materials/${id(mid)}/chunks`)).map((c) => ({
          chunk_id: c.id,
          material_id: c.material_id,
          heading: c.heading_path || "原文片段",
          page_no: c.page_no ?? 0,
          snippet: c.content,
        }));
  },
  async savePoint(cid: string, name: string, source: Source) {
    return request(`/courses/${id(cid)}/kps`, {
      method: "POST",
      body: json({
        name,
        summary: source.snippet.slice(0, 500),
        source_chunk_ids: [source.chunk_id],
      }),
    });
  },
  async graph(cid: string): Promise<GraphData> {
    if (DEMO_MODE)
      return demo.copy(demo.db.graphs[cid] || { nodes: [], edges: [] });
    const graph = await request<GraphData>(`/courses/${id(cid)}/graph`);
    return {
      edges: graph.edges,
      nodes: graph.nodes.map((n) => ({
        ...n,
        unassessed: n.p_mastery == null,
        p_mastery: n.p_mastery ?? 0,
        sources: n.sources ?? [],
      })),
    };
  },
  async updateKp(
    cid: string,
    kid: string,
    patch: Pick<KnowledgePoint, "name" | "summary" | "difficulty">,
  ) {
    if (!DEMO_MODE)
      return request(`/kps/${id(kid)}`, { method: "PATCH", body: json(patch) });
    const kp = demo.db.graphs[cid]?.nodes.find((n) => n.id === kid);
    if (kp) Object.assign(kp, patch);
    demo.save();
  },
  async deleteEdge(cid: string, eid: string) {
    if (!DEMO_MODE)
      return request(`/kp-edges/${id(eid)}`, { method: "DELETE" });
    const g = demo.db.graphs[cid];
    if (g) g.edges = g.edges.filter((e) => e.id !== eid);
    demo.save();
  },
  async generate(config: QuizConfig): Promise<Quiz> {
    if (DEMO_MODE) return demo.generateQuiz(config);
    const job = await request<{ session_id: string }>("/quiz/generate", {
      method: "POST",
      body: json(config),
    });
    return request(`/quiz/${id(job.session_id)}`);
  },
  async submit(
    qid: string,
    answers: { item_id: string; answer: string }[],
  ): Promise<QuizResult> {
    return DEMO_MODE
      ? demo.submitQuiz(qid, answers)
      : request(`/quiz/${id(qid)}/submit`, {
          method: "POST",
          body: json({ answers }),
        });
  },
  async plan(cid: string): Promise<Plan | null> {
    return DEMO_MODE
      ? demo.copy(demo.db.plans[cid] || null)
      : request(`/plans/active?course_id=${id(cid)}`);
  },
  async createPlan(
    cid: string,
    exam_date: string,
    daily_minutes: number,
  ): Promise<Plan> {
    if (!DEMO_MODE)
      return request("/plans/generate", {
        method: "POST",
        body: json({
          course_id: cid,
          exam_date,
          daily_minutes,
          focus_kp_ids: [],
        }),
      });
    const p = demo.makePlan(cid, exam_date, daily_minutes);
    demo.addRemediation(cid);
    demo.save();
    return demo.copy(p);
  },
  async updateTask(cid: string, tid: string, status: PlanTask["status"]) {
    if (!DEMO_MODE)
      return request(`/plan-tasks/${id(tid)}`, {
        method: "PATCH",
        body: json({ status }),
      });
    const task = demo.db.plans[cid]?.tasks.find((t) => t.id === tid);
    if (task) task.status = status;
    demo.save();
  },
  async classes(): Promise<ClassInfo[]> {
    return DEMO_MODE
      ? [{ id: "class-demo", name: "数据结构 · 演示班级" }]
      : (await request<{ items: ClassInfo[] }>("/teacher/classes")).items;
  },
  async overview(cid: string): Promise<Overview> {
    if (DEMO_MODE) return demo.overview();
    const row = await request<{
      student_count: number;
      weak_points: { name: string; p_mastery: number }[];
      score_distribution: Overview["distribution"];
    }>(`/teacher/classes/${id(cid)}/overview`);
    return {
      student_count: row.student_count,
      averages: row.weak_points,
      students: [],
      weak_points: [],
      distribution: row.score_distribution,
      assignments: [],
    };
  },
  async createClass(course_id: string, name: string) {
    return request<ClassInfo>("/teacher/classes", {
      method: "POST",
      body: json({ course_id, name }),
    });
  },
  async joinClass(join_code: string) {
    return request("/classes/join", {
      method: "POST",
      body: json({ join_code }),
    });
  },
  async feedback(answer_id: string, helpful: boolean) {
    return request("/qa/feedback", {
      method: "POST",
      body: json({ answer_id, helpful }),
    });
  },
  async assign(cid: string, title: string, due_at: string, kp_ids: string[]) {
    if (!DEMO_MODE)
      return request(`/teacher/classes/${id(cid)}/assignments`, {
        method: "POST",
        body: json({
          title,
          due_at,
          quiz_config: { kp_ids, count: 5, difficulty: 3, types: ["single"] },
        }),
      });
    demo.db.assignments.push({ id: demo.uid(), title, due_at });
    demo.save();
  },
  async ask(
    cid: string,
    question: string,
    onToken: (text: string) => void,
    onSources: (sources: Source[]) => void,
    signal: AbortSignal,
  ) {
    if (DEMO_MODE) {
      const relevant =
        cid === "course-ds" && /树|遍历|递归|有序/.test(question);
      const text = relevant
        ? "二叉搜索树的中序遍历会得到递增序列，而普通二叉树不一定有序。因为左子树关键字小于根、右子树关键字大于根，中序遍历依次访问“左 → 根 → 右”，递归地应用这一规则便可得到递增序列。[S1]"
        : "当前演示资料未涉及这个问题。请试试“为什么二叉搜索树的中序遍历有序？”，或接入真实后端后基于自己的资料提问。";
      for (const char of text) {
        signal.throwIfAborted();
        await new Promise((r) => setTimeout(r, 16));
        signal.throwIfAborted();
        onToken(char);
      }
      if (relevant) onSources([demo.source]);
      return;
    }
    const response = await fetchApi("/qa/ask", {
      method: "POST",
      headers: {
        "Content-Type": "application/json",
        Accept: "text/event-stream",
      },
      body: json({ course_id: cid, question }),
      signal,
    });
    if (!response.ok || !response.body)
      throw new Error(`问答请求失败（${response.status}），请重试。`);
    let done = false;
    let answerId: string | undefined;
    await readSSE(
      response.body,
      (event) => {
        if (event.data === "[DONE]") {
          done = true;
          return;
        }
        const data = JSON.parse(event.data);
        if (event.event === "token") onToken(data.text);
        if (event.event === "citations")
          onSources(
            data.sources.map((s: Source) => ({
              ...s,
              heading: s.heading || "原文片段",
              page_no: s.page_no ?? 0,
            })),
          );
        if (event.event === "error")
          throw new Error(data.message || "回答生成失败");
        if (event.event === "done") {
          done = true;
          answerId = data.answer_id;
        }
      },
      signal,
    );
    if (!done) throw new Error("回答意外中断，请重新提问。");
    return answerId;
  },
};
