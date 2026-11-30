# 计划模块 · 代码级规格

> 这份文档回答一个问题：**「我负责的那块，具体要写哪些函数、哪些表、哪些接口」**。
> 每个签名都是仓库里真实存在的，照着能写出来、也能对着改。

---

## 0. 模块边界

```
HTTP        router.py        3 个端点，只做参数校验 + 异常转 HTTP
事务        service.py       查图/掌握度 → 调算法 → 落库；五个方法
算法        planner.py       纯函数，输入 dataclass，输出 dataclass
排期        scheduler.py     纯函数，按日装箱 + 触发条件
SQL         gaps.py          一条递归 CTE
存储        db/models/plan.py  三张表
异步        tasks/*.py       celery_app + 7 个任务
```

依赖方向只能从上往下：`router → service → planner/scheduler/gaps → models`。
**planner 不许 import service，service 不许 import router**。

---

## 1. planner.py：四个数据类 + 一个主函数

### 1.1 数据结构

```python
@dataclass(frozen=True)
class KpNode:
    id: str
    name: str
    difficulty: int = 3
    mastery: float = 0.0        # 0–1，来自 user_kp_mastery.p_mastery，没有记录就是 0
    exam_weight: float = 0.0    # 0–1，一期恒为 0，二期接「重点标记」

@dataclass(frozen=True)
class DepEdge:
    source_id: str              # source 依赖 target
    target_id: str              # ← 方向约定，写反了前端图就画反
    confidence: float = 1.0

@dataclass
class PlannedTask:              # 可变：due_date 要后填
    kp_id: str
    title: str                  # "学习「递归思想」" / "复习「栈与队列」"
    est_minutes: int
    due_date: date
    reason: str                 # 直接显示给用户
    kind: str = "learn"         # learn | review | prereq
    sort_order: int = 0

@dataclass
class PlanResult:
    tasks: list[PlannedTask]
    total_minutes: int
    days: int
    truncated: bool
    message: str
    excluded_mastered: int = 0
    dropped_for_cycle: list[str] = field(default_factory=list)
```

### 1.2 主函数

```python
def build_plan(
    nodes: list[KpNode],
    edges: list[DepEdge],
    *,
    today: date,
    exam_date: date,
    daily_minutes: int,
    focus_kp_ids: list[str] | None = None,
    minutes_per_kp: int = 22,
) -> PlanResult:
```

内部执行的 7 步，每一步都可以单独测：

| 步 | 函数 | 规则 |
|---|---|---|
| 1 | `_prereq_map` | 丢掉 `confidence < 0.5` 和指向未知节点的边，得 `{kp: {前置}}` |
| 2 | `_select` | 有 `focus_kp_ids` 就只用它；否则选所有 `mastery < 0.8` |
| 3 | `_close_over_prereqs` | BFS 补前置，最多 5 层，已掌握（≥0.8）的不补 |
| 4 | `_dependents_count` | 统计每个节点被多少 `depends_on` 指向（入度） |
| 5 | `_scores` | `0.5*(1-p) + 0.3*(dependents/max_dep) + 0.2*exam_weight` |
| 6 | `_topo_order` | Kahn；堆的 key 必须是 `(-score, name, id)`，**同分按名字排**否则结果不稳定 |
| 7 | `_trim_to_capacity` | `capacity = max(1, (exam-today).days) * daily_minutes`；`limit = capacity // 22` |

边界分支（直接返回空结果 + 对应 message）：

```python
if not known:     return PlanResult([], 0, 0, False, "课程里还没有知识点，先上传资料并完成抽取")
if not selected:  return PlanResult([], 0, 0, False, "这门课的知识点都已掌握，没有需要安排的内容")
```

环的处理：Kahn 结束后还有剩下的节点 → 按分数追加到末尾，写进 `dropped_for_cycle`，**不能抛异常**（否则一份脏数据让整个计划生成失败）。

---

## 2. scheduler.py：三个纯函数

```python
def schedule_start(today: date) -> date:      # 计划从明天开始
    return today + timedelta(days=1)

def assign_dates(tasks, *, start: date, daily_minutes: int, last_day: date) -> list[PlannedTask]:
    """严格装箱：放不下就整天推到下一天；单条超过预算时独占一天。"""
```

装箱伪代码（照着写就行）：

```python
last_allowed = max(start, last_day - 1天) if last_day > start else start
current, used = start, 0
for task in tasks:
    if used and used + task.est_minutes > daily_minutes and current < last_allowed:
        current += 1天
        used = 0
    task.due_date = min(current, last_allowed)
    used += task.est_minutes
```

```python
def should_insert_remedial(*, consecutive_wrong: int, attempts_in_window: int,
                           improved_in_window: bool) -> bool:
    return consecutive_wrong >= 2 or (attempts_in_window >= 3 and not improved_in_window)
```

```python
def summarize(tasks) -> dict:   # {"total","done","todo","skipped","minutes_left"}
```

---

## 3. 表结构（DDL 级）

```sql
CREATE TABLE study_plans (
    id            uuid PRIMARY KEY,
    user_id       uuid NOT NULL,            -- → users(id) ON DELETE CASCADE
    course_id     uuid NOT NULL,            -- → courses(id) ON DELETE CASCADE
    exam_date     date NOT NULL,
    daily_minutes int  NOT NULL DEFAULT 60,
    status        varchar(16) NOT NULL DEFAULT 'active',   -- active | done | archived
    total_minutes int  NOT NULL DEFAULT 0,
    message       text,
    created_at    timestamptz NOT NULL DEFAULT now(),
    updated_at    timestamptz NOT NULL DEFAULT now()
);
CREATE INDEX ix_study_plans_user_id   ON study_plans(user_id);
CREATE INDEX ix_study_plans_course_id ON study_plans(course_id);

CREATE TABLE plan_tasks (
    id          uuid PRIMARY KEY,
    plan_id     uuid NOT NULL REFERENCES study_plans(id) ON DELETE CASCADE,
    kp_id       uuid,                        -- → knowledge_points(id) ON DELETE SET NULL
    title       text NOT NULL,
    est_minutes int  NOT NULL DEFAULT 22,
    due_date    date NOT NULL,
    status      varchar(16) NOT NULL DEFAULT 'todo',   -- todo | done | skipped
    kind        varchar(16) NOT NULL DEFAULT 'learn',  -- learn | review | prereq
    reason      text,
    sort_order  int  NOT NULL DEFAULT 0,
    created_at  timestamptz NOT NULL DEFAULT now()
);
CREATE INDEX ix_plan_tasks_plan_due  ON plan_tasks(plan_id, due_date);
CREATE INDEX ix_plan_tasks_plan_kind ON plan_tasks(plan_id, kind);

-- 计划域自带，F5.4 需要逐次流水
CREATE TABLE kp_attempts (
    id         uuid PRIMARY KEY,
    user_id    uuid NOT NULL,
    course_id  uuid NOT NULL,
    kp_id      uuid NOT NULL,
    is_correct boolean NOT NULL,
    p_mastery  float NOT NULL DEFAULT 0,     -- 答题后 BKT 的快照
    created_at timestamptz NOT NULL DEFAULT now()
);
CREATE INDEX ix_kp_attempts_user_kp_ts     ON kp_attempts(user_id, kp_id, created_at);
CREATE INDEX ix_kp_attempts_user_course_ts ON kp_attempts(user_id, course_id, created_at);
```

---

## 4. 三个接口

### POST `/api/v1/plans/generate` → 201

```json
// 请求
{"course_id": "c_01H...", "exam_date": "2026-12-20", "daily_minutes": 60, "focus_kp_ids": []}
```

```json
// 响应
{"id": "p_01H...", "course_id": "c_01H...", "exam_date": "2026-12-20", "daily_minutes": 60,
 "status": "active", "message": "已排 9 个知识点，共 198 分钟，覆盖到 2026-12-20",
 "total_minutes": 198,
 "days": [{"date": "2026-12-02", "minutes": 44,
           "tasks": [{"id": "t1", "kp_id": "kp_rec", "kp_name": "递归思想",
                      "title": "学习「递归思想」", "est_minutes": 22,
                      "due_date": "2026-12-02", "status": "todo", "kind": "learn",
                      "reason": "掌握度 0.28，且被 2 个知识点依赖", "sort_order": 0}]}],
 "progress": {"total": 9, "done": 0, "todo": 9, "skipped": 0, "minutes_left": 198}}
```

错误码：`COURSE_NOT_FOUND`(404)、`EXAM_DATE_INVALID`(422，日期早于今天)。

### GET `/api/v1/plans/active?course_id=...` → 200 / `null`

没有 active 计划返回 `null`，前端显示空态；**不要返回 404**。

### PATCH `/api/v1/plan-tasks/{task_id}`

```json
{"status": "done"}     // todo | done | skipped
```

返回单条 `PlanTaskOut`。错误码：`PLAN_TASK_NOT_FOUND`(404)、`FORBIDDEN`(403，别人的计划)。

---

## 5. service 的五个方法

```python
class PlanService:
    def __init__(self, db: Session): ...

    def generate(self, user_id: UUID, req: PlanGenerateIn) -> PlanOut
        # 1) 校验课程归属（owner_id == user_id）
        # 2) 读 nodes/edges，build_plan
        # 3) 一个事务里：旧 active → archived；插入 plan + tasks
        # 4) commit 后组装 PlanOut（按 due_date 分组）

    def active(self, user_id: UUID, course_id: UUID | None) -> PlanOut | None

    def update_task(self, user_id: UUID, task_id: UUID, payload: PlanTaskPatchIn) -> PlanTaskOut
        # 校验 plan.user_id == user_id

    def record_attempts(self, user_id, course_id, outcomes: list[tuple[UUID, bool]]) -> None
        # 同步写 kp_attempts（很便宜，别丢队列）

    def on_quiz_submitted(self, user_id, course_id, outcomes) -> list[PlanTaskOut]
        # = record_attempts + maybe_insert_remedial

    def maybe_insert_remedial(self, user_id, course_id) -> list[PlanTaskOut]
        # 查 7 天流水 → 聚合 AttemptSignal → 过滤 needs_remedial → find_gaps
        # 有缺口：每个人插一条 kind=prereq，due=明天
        # 无缺口：插一条 kind=review（"重做错题 3 道"）
        # 已有同 (kp_id, kind) 的 todo 就跳过（幂等）
```

**事务边界**：`generate` 的三步写操作必须在同一个事务；`maybe_insert_remedial` 是一个事务。
`session.commit()` 手动调用，项目没有自动事务（`expire_on_commit=False`，commit 后对象仍可读）。

---

## 6. worker：一个配置 + 七个任务

```python
celery_app = Celery("xuezhi")   # broker=backend=settings.REDIS_URL
# 队列：default（轻量）| parse（解析/向量化）| ai（等 token）| report（周报）
# beat：每天 00:10 跑 tasks.sweep_overdue
```

| 任务名 | 签名 | 队列 | 幂等手段 |
|---|---|---|---|
| `tasks.parse_material` | `(material_id: str, force=False)` | parse | Redis 锁 `lock:material:{id}:parse` |
| `tasks.embed_material` | `(material_id: str, force=True)` | parse | 锁 `lock:material:{id}:embed` |
| `tasks.generate_quiz` | `(session_id: str, count=10)` | ai | 锁 `lock:quiz:{id}:generate` |
| `tasks.weekly_report` | `(report_id: str)` | report | 锁 `lock:report:{id}` |
| `tasks.refresh_plan_after_quiz` | `(user_id: str, course_id: str)` | default | 锁 `lock:plan:refresh:{uid}:{cid}` |
| `tasks.rebuild_plan` | `(plan_id: str)` | default | — |
| `tasks.sweep_overdue` | `()` | default | — |

解析任务的状态机（写回 `materials.status`，前端进度条读它）：

```
queued → parsing → chunking → extracting → embedding → ready
                     ↘ 任何一步抛异常 → failed + stage_error（人话）
```

重试策略：`max_retries=2`，`countdown=15*(n+1)`；最终失败不抛（记录日志 + 状态置 failed）。

---

## 7. 如果从零写：按这个顺序 + 每步的断言

```python
# ① 最小闭环
plan = build_plan([KpNode("a", "A", mastery=0.2)], [], today=T, exam_date=T+7, daily_minutes=60)
assert [t.kp_id for t in plan.tasks] == ["a"]

# ② 前置优先（拓扑压过分数）
assert order.index("rec") < order.index("tree")

# ③ 已掌握不排
assert build_plan([KpNode("a","A",mastery=0.92)], [], ...).excluded_mastered == 1

# ④ 时间不够要截断
plan = build_plan(4_nodes_chain, today=T, exam_date=T+1, daily_minutes=60)
assert plan.truncated and len(plan.tasks) == 2

# ⑤ 环不崩
assert set(plan.dropped_for_cycle) == {"x", "y"}

# ⑥ 每天不超预算
assert max(per_day_minutes.values()) <= 60 + 22

# ⑦ 触发条件
assert should_insert_remedial(consecutive_wrong=2, attempts_in_window=2, improved_in_window=True)
```

⑦ 之后才写表 → service → router → worker → compose。
**每一条断言跑绿之前，不要碰数据库。**

---

## 8. 你要能回答的五个问题

1. `depends_on` 的边方向是谁依赖谁？（source 依赖 target，target 先学）
2. 时间不够时，先砍谁？（拓扑序的尾部，不是分数最低的）
3. 为什么环不能抛异常？（一份脏数据会让整份计划生成失败）
4. 交卷后为什么要异步？（递归 CTE + 多次查询，同步会让交卷接口从 200ms 变 600ms）
5. 为什么 `kp_attempts` 不用 `user_kp_mastery` 代替？（聚合值判不了“连续 2 次”）
