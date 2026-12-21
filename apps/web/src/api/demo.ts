import type {
  Course,
  Material,
  GraphData,
  Quiz,
  QuizConfig,
  QuizResult,
  Plan,
  Overview,
  Source,
} from "./types";
export const source: Source = {
  chunk_id: "chunk-tree",
  material_id: "material-tree",
  page_no: 42,
  heading: "第 3 章 · 二叉搜索树与中序遍历",
  snippet:
    "二叉搜索树中，左子树所有结点的关键字小于根结点，右子树所有结点的关键字大于根结点。中序遍历依次访问左子树、根结点和右子树，因而得到递增的关键字序列。",
};
const names = [
  "数据结构",
  "线性表",
  "栈与队列",
  "树与二叉树",
  "图",
  "查找",
  "排序",
  "递归思想",
  "二叉树遍历",
  "中序遍历",
  "先序遍历",
  "后序遍历",
  "层序遍历",
  "二叉搜索树",
  "平衡二叉树",
  "顺序表",
  "链表",
  "双向链表",
  "循环链表",
  "栈",
  "队列",
  "循环队列",
  "邻接矩阵",
  "邻接表",
  "深度优先搜索",
  "广度优先搜索",
  "二分查找",
  "哈希表",
  "快速排序",
  "归并排序",
  "堆排序",
  "时间复杂度",
];
const seedGraph = (): GraphData => ({
  nodes: names.map((name, i) => ({
    id: `kp-${i}`,
    name,
    summary:
      i === 7
        ? "把问题拆成规模更小的同类问题，并通过终止条件结束调用。"
        : i === 9
          ? "按左子树、根结点、右子树的顺序访问二叉树；只有二叉搜索树才保证有序。"
          : `${name}是数据结构学习中的重要概念。结合定义、适用条件与例题理解其联系。`,
    p_mastery: i === 7 ? 0.28 : [0.82, 0.71, 0.52, 0.38, 0.65][i % 5]!,
    difficulty: 3,
    sources: i === 9 || i === 14 || i === 13 ? [source] : [],
  })),
  edges: names
    .slice(1)
    .map((_, i) => ({
      id: `e-${i + 1}`,
      source_id: `kp-${[0, 0, 0, 0, 0, 0, 0, 3, 8, 8, 8, 8, 3, 3, 1, 1, 16, 16, 2, 2, 20, 4, 4, 4, 4, 5, 5, 6, 6, 6, 0][i]}`,
      target_id: `kp-${i + 1}`,
      type: "contains" as GraphData["edges"][number]["type"],
      confidence: 1,
    }))
    .concat([
      {
        id: "dependency-1",
        source_id: "kp-9",
        target_id: "kp-7",
        type: "depends_on",
        confidence: 1,
      },
      {
        id: "dependency-2",
        source_id: "kp-8",
        target_id: "kp-7",
        type: "depends_on",
        confidence: 1,
      },
    ] as GraphData["edges"]),
});
interface DemoState {
  courses: Course[];
  materials: Material[];
  graphs: Record<string, GraphData>;
  plans: Record<string, Plan>;
  results: Record<string, QuizResult>;
  quizzes: Record<string, Quiz>;
  quizCourses: Record<string, string>;
  assignments: Overview["assignments"];
  wrong: Record<string, number>;
}
const key = "xuezhi-demo-v1";
function initial(): DemoState {
  return {
    courses: [
      {
        id: "course-ds",
        title: "数据结构",
        school: "计算机学院",
        term: "2026 秋季",
      },
    ],
    materials: [
      {
        id: "material-tree",
        course_id: "course-ds",
        filename: "第 3 章 · 树与二叉树.pdf（示例）",
        status: "ready",
        progress: 1,
        created_at: new Date().toISOString(),
        kp_count: 32,
        chunk_count: 1,
      },
    ],
    graphs: { "course-ds": seedGraph() },
    plans: {},
    results: {},
    quizzes: {},
    quizCourses: {},
    assignments: [],
    wrong: {},
  };
}
function load(): DemoState {
  try {
    const parsed = JSON.parse(localStorage.getItem(key) || "null");
    if (
      parsed &&
      Array.isArray(parsed.courses) &&
      parsed.graphs &&
      parsed.plans &&
      parsed.quizzes &&
      parsed.wrong
    )
      return parsed;
  } catch {
    /* unusable local cache: start from seed */
  }
  return initial();
}
export const db = load();
export function save() {
  try {
    localStorage.setItem(key, JSON.stringify(db));
  } catch {
    throw new Error("浏览器存储已满或被禁用，请清理本站数据后重试。");
  }
}
export const copy = <T>(value: T): T => JSON.parse(JSON.stringify(value)) as T;
export const uid = () => crypto.randomUUID();
export function localDate(date = new Date()) {
  return `${date.getFullYear()}-${String(date.getMonth() + 1).padStart(2, "0")}-${String(date.getDate()).padStart(2, "0")}`;
}
export function makePlan(cid: string, exam: string, minutes: number): Plan {
  const graph = db.graphs[cid];
  const days = Math.min(
    7,
    Math.max(
      1,
      Math.ceil(
        (new Date(exam + "T00:00:00").getTime() -
          new Date(localDate() + "T00:00:00").getTime()) /
          86400000,
      ),
    ),
  );
  const ordered = [...(graph?.nodes || [])].sort(
    (a, b) => a.p_mastery - b.p_mastery,
  );
  const tasks: Plan["tasks"] = [];
  let day = 0;
  let used = 0;
  for (const kp of ordered) {
    const duration = Math.min(22, minutes);
    if (used + duration > minutes) {
      day++;
      used = 0;
    }
    if (day >= days) break;
    const d = new Date();
    d.setDate(d.getDate() + day);
    tasks.push({
      id: uid(),
      kp_id: kp.id,
      title: `复习${kp.name}`,
      est_minutes: duration,
      due_date: localDate(d),
      status: "todo",
      reason: `演示排序：当前掌握度 ${Math.round(kp.p_mastery * 100)}%，优先巩固薄弱知识。`,
    });
    used += duration;
  }
  return (db.plans[cid] = { id: uid(), tasks });
}
const bank: Array<{
  type: string;
  stem: string;
  options?: { key: string; text: string }[];
  answer: string;
  explanation: string;
}> = [
  {
    type: "single",
    stem: "二叉搜索树的中序遍历，得到怎样的关键字序列？",
    options: [
      { key: "A", text: "递减序列" },
      { key: "B", text: "递增序列" },
      { key: "C", text: "任意序列" },
      { key: "D", text: "按层排列的序列" },
    ],
    answer: "B",
    explanation:
      "二叉搜索树满足左子树 < 根 < 右子树，中序遍历按左、根、右访问，因此得到递增序列。普通二叉树不保证有序。",
  },
  {
    type: "multiple",
    stem: "递归算法正确结束通常需要哪些条件？",
    options: [
      { key: "A", text: "明确的终止条件" },
      { key: "B", text: "问题规模逐步缩小" },
      { key: "C", text: "无限重复调用" },
    ],
    answer: "AB",
    explanation: "递归必须有终止条件，并使问题逐步向终止条件靠近。",
  },
  {
    type: "blank",
    stem: "中序遍历顺序为：左子树、____、右子树。（填“根”）",
    answer: "根",
    explanation: "中序指根结点在左右子树之间访问。",
  },
  {
    type: "short",
    stem: "用三个字写出先序遍历的访问顺序。",
    answer: "根左右",
    explanation:
      "先序遍历先访问根，再访问左子树、右子树。演示使用固定参考答案，真实简答题由后端评分。",
  },
  {
    type: "calc",
    stem: "一棵满二叉树有 3 层（根为第 1 层），共有多少个结点？",
    answer: "7",
    explanation: "满二叉树结点数为 2^h - 1，因此为 2^3 - 1 = 7。",
  },
  {
    type: "variant",
    stem: "二叉搜索树依次插入 2、1、3，中序遍历结果是什么？（用英文逗号分隔）",
    answer: "1,2,3",
    explanation: "左子树 1 → 根结点 2 → 右子树 3，得到 1,2,3。",
  },
];
const answers = new Map(bank.map((q, i) => [`question-${i}`, q]));
export function generateQuiz(config: QuizConfig): Quiz {
  const selected = bank
    .map((q, i) => ({ ...q, id: `question-${i}` }))
    .filter((q) => config.types.includes(q.type));
  if (!selected.length) throw new Error("请至少选择一种题型。");
  if (!config.kp_ids.length) throw new Error("请至少选择一个知识点。");
  const items = Array.from({ length: config.count }, (_, i) => {
    const q = selected[i % selected.length]!;
    return {
      id: q.id,
      item_id: uid(),
      kp_ids: [config.kp_ids[i % config.kp_ids.length]!],
      type: q.type as Quiz["items"][number]["type"],
      stem: q.stem,
      options: q.options,
    };
  });
  const quiz = { id: uid(), items };
  db.quizzes[quiz.id] = quiz;
  db.quizCourses[quiz.id] = config.course_id;
  save();
  return copy(quiz);
}
export function submitQuiz(
  id: string,
  submitted: { item_id: string; answer: string }[],
): QuizResult {
  if (db.results[id]) return copy(db.results[id]);
  const quiz = db.quizzes[id];
  if (!quiz) throw new Error("练习不存在，请重新生成。");
  const cid = db.quizCourses[id]!;
  const graph = db.graphs[cid];
  const items = quiz.items.map((item) => {
    const q = answers.get(item.id)!;
    const answer =
      submitted.find((a) => a.item_id === item.item_id)?.answer || "";
    const correct = answer.replace(/\s/g, "") === q.answer;
    for (const kpId of item.kp_ids) {
      const kp = graph?.nodes.find((k) => k.id === kpId);
      if (kp)
        kp.p_mastery = Math.max(
          0.05,
          Math.min(0.98, kp.p_mastery + (correct ? 0.08 : -0.12)),
        );
    }
    if (!correct) db.wrong[cid] = (db.wrong[cid] || 0) + 1;
    return {
      item_id: item.item_id,
      is_correct: correct,
      explanation: q.explanation,
      kp_ids: item.kp_ids,
      ...(!correct
        ? {
            attribution: {
              kp_id: item.kp_ids[0]!,
              reason: "演示归因：需要巩固递归与遍历顺序。",
              gap: graph?.nodes.some((k) => k.id === "kp-7")
                ? [
                    {
                      kp_id: "kp-7",
                      name: "递归思想",
                      p_mastery: graph.nodes.find((k) => k.id === "kp-7")!
                        .p_mastery,
                    },
                  ]
                : [],
            },
          }
        : {}),
    };
  });
  const result = {
    score: items.filter((i) => i.is_correct).length / items.length,
    items,
  };
  db.results[id] = result;
  addRemediation(cid);
  save();
  return copy(result);
}
export function addRemediation(cid: string) {
  const plan = db.plans[cid];
  if (
    plan &&
    (db.wrong[cid] || 0) >= 2 &&
    !plan.tasks.some((t) => t.reason.includes("答错"))
  ) {
    const tomorrow = new Date();
    tomorrow.setDate(tomorrow.getDate() + 1);
    const due = localDate(tomorrow);
    const replacement = plan.tasks.findIndex(
      (t) => t.due_date === due && t.status === "todo" && t.est_minutes >= 15,
    );
    if (replacement >= 0) plan.tasks.splice(replacement, 1);
    plan.tasks.unshift({
      id: uid(),
      kp_id: "kp-7",
      title: "补齐前置：递归思想",
      est_minutes: 15,
      due_date: localDate(tomorrow),
      status: "todo",
      reason: "演示反馈：练习中累计答错两题，插入递归前置复习。",
    });
  }
}
export function overview(): Overview {
  return {
    students: ["同学 A", "同学 B", "同学 C"],
    weak_points: names.slice(7, 17).map((name, i) => ({
      name,
      values: [0.2 + i * 0.04, 0.35 + i * 0.03, 0.18 + i * 0.05],
    })),
    distribution: [
      { label: "0–59", count: 1 },
      { label: "60–79", count: 1 },
      { label: "80–100", count: 1 },
    ],
    assignments: copy(db.assignments),
  };
}
