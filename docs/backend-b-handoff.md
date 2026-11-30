# 后端 B 交付说明：plan / worker / 主程序 / compose

> 对应《学智图谱 · 从 0 构建指南》的 6.7 学习规划、7.1 目录结构、8 Stage 6。
> 本文只写「这块怎么接、假设了什么、还差什么」，实现细节看代码注释。
> 最近更新：2026-11-30（补了 main.py、core/db 基础设施、alembic 迁移）

---

## 1. 这次写了什么

| 路径 | 作用 | 依赖谁 |
|---|---|---|
| `apps/api/app/domains/plan/planner.py` | 选点 → 补前置 → 优先级 → 拓扑排序 → 按容量裁剪（纯函数） | 无 |
| `apps/api/app/domains/plan/scheduler.py` | 按日严格装箱、考前钳制、F5.4 触发条件（纯函数） | 无 |
| `apps/api/app/domains/plan/gaps.py` | 递归 CTE 找未掌握前置（F2.4 复用） | `kp_edges` / `user_kp_mastery` |
| `apps/api/app/domains/plan/service.py` | 落库、替换 active 计划、勾选、答题后插任务 | 其他人的模型 |
| `apps/api/app/domains/plan/router.py` | 3 个接口 | `get_db` / `get_current_user` |
| `apps/api/app/domains/plan/{constants,schemas,errors}.py` | 阈值、契约、错误码 | — |
| `apps/api/app/db/models/plan.py` | `study_plans` / `plan_tasks` / `kp_attempts` | `app.db.base.Base` |
| `apps/api/app/main.py` | FastAPI 实例、CORS、健康检查、错误体统一、路由挂载 | 全部 |
| `apps/api/app/core/config.py` | pydantic-settings，所有环境变量 | `.env` |
| `apps/api/app/core/deps.py` | `get_current_user`（JWT）+ `get_db` | `app.db.models.user` |
| `apps/api/app/db/{base,session}.py` | 声明式基类、引擎与会话 | `settings.DATABASE_URL` |
| `apps/api/alembic/{env.py,script.py.mako}` + `alembic.ini` | 迁移环境 | — |
| `apps/api/alembic/versions/0001_plan_tables.py` | 计划三张表的初始迁移 | 可单独跑 |
| `apps/api/app/tasks/*` | Celery：配置、锁、5 组任务 | 各领域函数 |
| `apps/api/tests/test_planner.py` | 10 个纯函数用例（全部通过） | 无 |
| `infra/docker-compose.yml` / `nginx.conf` / `.env.example` | 整套部署 | Dockerfile |
| `apps/api/Dockerfile` / `apps/web/Dockerfile` | 两个镜像 | requirements / package.json |
| `apps/api/requirements.txt` | 从根目录补到正确位置（Dockerfile 和 README 都指向这里） | — |

**已验证**：`python apps/api/tests/test_planner.py` → 10/10 PASS；全部 py 文件 `compileall` 通过。
**未验证**：本机没装 Docker / FastAPI / Postgres，`docker compose config`、`alembic upgrade`、`uvicorn` 都没真跑过。

---

## 2. 我假设别人会提供的接口

其中 `config / Base / SessionLocal / get_db / get_current_user` **这次已经落地**，
剩下的等后端 A / 前端补。

```python
# app/db/models/user.py       User(id, email)                    ← 认证同学
# app/db/models/course.py     Course(id, owner_id, title)        ← 课程同学
# app/db/models/material.py   Material(id, course_id, status, stage_error)
# app/db/models/graph.py      KnowledgePoint(id, course_id, name, difficulty)
#                             KPEdge(id, course_id, source_id, target_id, type, confidence)
# app/db/models/mastery.py    UserKPMastery(user_id, kp_id, p_mastery)

# app/domains/ingestion/pipeline.py
def run(db, material, progress: Callable[[str], None]) -> None
def embed_only(db, material, force: bool = True) -> None   # 可选，没有就退化成 run()

# app/domains/quiz/generator.py
def generate_for_session(db, session_id: str, count: int = 10) -> int

# app/domains/report/builder.py
def build(db, report_id: UUID) -> None
```

`progress` 会被调用 `parsing / chunking / extracting / embedding`，任务负责写回
`materials.status` —— 前端进度条读的就是这个字段。

模型就绪后，**记得在 `app/db/models/__init__.py` 里 import**，否则 Alembic 看不见它们。

---

## 3. 主程序与路由

`app/main.py` 已经挂好计划路由，启动后 `http://localhost:8080/docs` 能看到 3 个接口。

新增模块照这个格式加：

```python
from app.api.v1 import auth, courses, materials, graph, qa, quiz, mastery

for module in (auth, courses, materials, graph, qa, quiz, mastery):
    app.include_router(module.router, prefix=API_PREFIX)
```

错误体已在 `main.py` 里统一成 `{"error": {"code", "message"}}`：
`PlanError` 走专用 handler，`HTTPException` 也会被包一层，前端不用两套解析。

交卷后的钩子（在 quiz 的 submit 里）：

```python
from app.tasks.plan import refresh_plan_after_quiz

service = PlanService(db)
service.record_attempts(user.id, course.id, [(kp_id, is_correct), ...])   # 同步，很便宜
refresh_plan_after_quiz.delay(str(user.id), str(course.id))               # 异步插任务
```

---

## 4. 数据库迁移

```bash
cd apps/api
alembic upgrade head          # 建表
alembic current               # 看当前版本
alembic downgrade -1          # 回滚一步
alembic revision --autogenerate -m "add xxx"   # 以后加了模型再生成
```

`0001_plan_tables` 的两个约定：

1. **外键按需创建**：`users / courses / knowledge_points` 不存在时跳过对应 FK。
   这是为了并行开发期这条迁移能单独跑通；等全员 schema 齐了，建议
   `alembic revision --autogenerate` 重生成一次初始迁移，把这条删掉。
2. **不要 `create_all`**：指南 4.4 明确要求走 Alembic，改列不会丢。

如果出现 `Multiple head revisions`，说明别人也生成了一条 `down_revision=None`
的初始迁移，用 `alembic merge -m "merge" <rev1> <rev2>` 合并即可。

---

## 5. 怎么跑

```bash
# 本地
docker compose up -d                                   # 根目录那份，只起中间件
cd apps/api && alembic upgrade head
uvicorn app.main:app --reload --port 8080
celery -A app.tasks.celery_app worker -l info -P solo   # Windows 必须 -P solo

# 一套起齐
cd infra
cp .env.example .env        # 填 LLM_API_KEY
docker compose up -d --build
docker compose ps           # 全 healthy 后 http://localhost
docker compose --profile beat up -d
```

队列：`default`（轻量）、`parse`（解析/向量化，CPU 重）、`ai`（等 token）、`report`。

---

## 6. Stage 6 验收对照

| 指南要求 | 现在的实现 | 怎么验 |
|---|---|---|
| 拓扑排序 | `planner._topo_order`：Kahn + 优先级堆 | `test_prerequisite_always_scheduled_first` |
| 时间不够要明说 | 超出容量裁剪 + message 写「时间紧张，优先覆盖前 N 个」 | `test_capacity_truncation_when_time_is_short` |
| 环不能死循环 | 环内节点降级追加并记 `dropped_for_cycle` | `test_cycle_does_not_hang_or_drop_nodes` |
| 连续答错 → 插前置 | `maybe_insert_remedial` + `kp_attempts` 流水 | 答错两题后刷新计划，多一条 `kind=prereq` |
| reason 要说人话 | 「掌握度 0.28，且被 4 个知识点依赖」 | 前端任务卡片 |
| 前置都过关时 | 插 `kind=review`「重做错题 3 道」 | `_signals` 里 gaps 为空的分支 |

演示动作：生成计划 → 答错「中序遍历」两题 → 刷新计划页 → 明天出现「补前置『递归思想』」。

---

## 7. 已知取舍（答辩时可以直接说）

1. **计划做完不自动置 `done`**：置了 `/plans/active` 就返回 null，计划页会空。
   用 `progress.done == total` 表达完成；过期由 `tasks.sweep_overdue` 归档。
2. **`exam_weight` 暂时恒为 0**：等 graph 域给「重点标记」或「资料出现频次」，
   在 `_load_nodes` 里填 0–1 的值，公式不用改。
3. **`gap` 有两份**：`domains/plan/gaps.py` 与 `domains/mastery/gap.py`，二选一。
4. **`kp_attempts` 是计划域自带的表**：BKT 要聚合值，动态调整要逐次流水。
5. **`get_current_user` 依赖 `app.db.models.user`**：模型没落地时返回 503
   `AUTH_NOT_READY`，不会让 app 起不来。
6. **`web` 镜像等前端**：约定 `apps/web` 有 `package.json` + `pnpm build` → `dist/`。

---

## 8. 下一步（按优先级）

1. 后端 A 按第 2 节签名补 `pipeline.run`，worker 就能真跑起来。
2. 认证同学补 `User` + 登录接口，`get_current_user` 立刻可用。
3. `alembic upgrade head` 跑一次，确认三张表建出来。
4. 前端接 `/plans/generate` 与 `/plan-tasks/{id}`，计划页先做「按天分组 + 勾选」。
5. 补 `fixtures/` 一份预置计划，答辩时不点生成也能看到界面。
