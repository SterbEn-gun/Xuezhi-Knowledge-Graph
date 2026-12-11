# 后端交付说明

状态：你负责的 HTTP 接口、图谱业务和 QA 接入代码已扩展完成；依赖队友算法、worker 和实际基础服务的功能仍待联合验收。本地代码未提交 Git。

## 已实现并有测试覆盖

- 账号：注册、登录、当前用户、刷新令牌；JWT access 2 小时 / refresh 14 天，刷新令牌不能当 access 使用。
- 密码采用标准库 scrypt（与原指南 bcrypt 不同）；当前没有旧账号数据迁移。JWT_SECRET 至少 32 字符，缺失时认证返回 503。
- 注册始终创建 student，不接受用户指定 teacher/admin。教师角色通过本地 `app.manage promote-teacher 邮箱` 设置。
- 课程：创建、分页查询、详情、修改、软删除；所有者可写，加入该课程班级的学生只读。
- 图谱：查询节点/有效边、知识点详情和原文、人工创建/修改/删除、增删关系、前置知识递归查询（最多五层）、个人掌握度及历史读取。
- depends_on：source 依赖 target；contains：source 包含 target。关系禁止跨课程、自环和 contains/depends_on 循环；低于 0.5 的关系不显示。
- 图谱增量合并：NFKC 名称归一化、同义词精确合并、去重、来源合并、边置信度合并、人工修改/删除保护。语义相似候选和 LLM 抽取仍由 ingestion/AI 组提供。
- 资料：上传大小/扩展名检查、流式保存、进度读取、切块分页、鉴权下载、重解析入口、删除与清理入口。文件落盘路径不出现在业务 JSON 中。
- 上传、重解析、删除必须先有对应 worker 适配器，否则返回 503；未接入时不会假报 queued/success。
- 教师：创建班级、邀请码、学生加入、班级列表、人数/平均掌握度薄弱点概览；学生不能修改共享课程。
- QA：离线样例；真实模式 JWT 与课程权限；课程内 SQL 读取 + BM25 + 向量召回 + RRF + 规则重排 + LangChain 生成 + SSE 引用；按 kp_id 限定引用片段；保存完成的回答及本人反馈。
- 主业务响应包含 Pydantic 模型，`docs/openapi.json` 已导出供前端生成类型。

## 数据库与运行

默认仍为 PostgreSQL，SQLAlchemy 模型在 `app/db/models/business.py`。Alembic 初始迁移已冻结，应用启动不会隐式建表。不要调用 create_all 修改真实业务数据库。

仓库根目录：

```powershell
Copy-Item .env.example .env
# 编辑 .env：DATABASE_URL 指向可用数据库，JWT_SECRET 设置为随机长字符串。
# 生成密钥后自行写入 .env（不要提交）：
.\apps\api\.venv\Scripts\python.exe -c "import secrets; print(secrets.token_urlsafe(48))"
.\apps\api\.venv\Scripts\python.exe -m alembic -c apps/api/alembic.ini upgrade head
.\apps\api\.venv\Scripts\python.exe -m uvicorn app.main:app --app-dir apps/api --host 127.0.0.1 --port 8080
```

`Copy-Item` 只在没有现存 .env 时使用。角色设置需在 `apps/api` 目录运行：

```powershell
.\.venv\Scripts\python.exe -m app.manage promote-teacher teacher@example.com
```

前端入口为 `/api/v1`。请求头 `Authorization: Bearer <access_token>`。注册/登录无需登录，其余业务要求有效账号。DEMO_MODE=1 时仅 QA 的 demo-ds 样例允许匿名访问；其他业务仍要求登录。

## 交给队友的适配器契约

计划、出题、报告和 worker 目录目前没有实现。路由已写好，但这些接口会明确返回 `503 MODULE_NOT_READY`，不能算已经实现对应算法。

在应用初始化时，由负责人向 `app.services.integrations.handlers` 注册 callable：

```python
from app.services.integrations import handlers
handlers['plans.generate'] = your_generate_plan
# def your_generate_plan(db, user, payload): ...
```

每个 handler 接收同一 SQLAlchemy Session、已认证用户和验证过的 payload，返回 JSON 可序列化结果。handler 不应自行提交；事务由请求统一控制。

| handler | 接口/职责 |
|---|---|
| plans.generate | POST /plans/generate：课程、考试日期、每日分钟数、focus_kp_ids |
| plans.active | GET /plans/active?course_id=... |
| plans.update_task | PATCH /plan-tasks/{id}：必须检查任务属于 user.id |
| quiz.generate | POST /quiz/generate：必须校验所有 kp_ids 属于当前课程；创建任务/练习会话 |
| quiz.get / quiz.submit / quiz.result | 必须校验 session 所有权；get 不返回标准答案；submit 需要幂等、评分、掌握度与计划联动 |
| teacher.assign | 班级所有权和课程一致性已在路由校验，handler 实现下发与持久化 |
| reports.weekly / reports.get | 必须校验报告所有权，生成任务/读状态 |
| materials.parse / materials.reparse / materials.delete | 在同一 db 会话写入事务 outbox，提交后由 dispatcher 发布给 Celery |

worker 不能在数据库提交前直接发送 Redis 任务，否则可能读取不到资料。接口本身不实现 outbox dispatcher；这部分需要 worker 负责人交付。重解析需幂等清理旧 chunks/向量，保留人工图谱记录；删除 handler 负责清理向量与磁盘文件。文件扩展名只是输入检查，不表示资料已解析或可信。

教师概览当前不伪造练习成绩：score_distribution=[]，score_distribution_ready=false；待 quiz 会话/成绩模型交付后对接真实分布。

## QA 与 Chroma

原 Compose 固定 Chroma 0.5.20。设置 `CHROMA_API_VERSION=v1` 使用旧版只读 REST 查询适配；新版本服务设置 v2 使用 langchain-chroma 客户端。两条路径均通过 LangChain OllamaEmbeddings 生成查询向量，实际端点仍需联调。

collection 名称 `course_{course_uuid}`。向量 id 对应 chunk UUID。原文保存在 material_chunks；SQL 会过滤删除资料和未 ready 资料，所有引用正文由 SQL 记录提供，不直接信任向量文本。

旧版 L2 分数使用 1/(1+distance)，cosine 使用 1-distance；新版使用 LangChain relevance score。阈值 0.35 只是初值，不同距离度量必须实测校准，不能直接比较或宣称准确率。

真实 QA 不再接受 QA_ACCESS_TOKEN。需要数据库中真实课程和资料、登录 JWT、Ollama embedding 及模型密钥/本地模型。模型调用都集中在 app/ai/provider.py。

答案完整生成并成功保存后才发送 done；失败/超时发送 error，不持久化半截回答。当前 usage=null，未实现真实 token 用量账本和刷新令牌撤销/轮换。kp_id 过滤发生在召回之后，因此范围很窄时可能保守拒答。

## 验证范围与剩余事项

测试使用临时 SQLite 数据库验证业务事务、权限、图谱递归/合并、上传、反馈。HTTP 外部服务通过 MockTransport 和假模型替身测试；这不等于真实模型或向量服务已经验收。

已检查 Alembic SQLite 升级/回滚，并生成 PostgreSQL 建表 SQL；尚未在真实 PostgreSQL 实例执行。本机 Docker 引擎未运行，Ollama 未就绪。

联合验收前需要：启动并配置 PostgreSQL/Chroma/Ollama；在新测试库跑迁移；解析组按模型产出资料；队友注册算法和 outbox 适配器；前端按 OpenAPI 和 SSE 契约联调。共享模型与迁移需要团队确认后使用，不能未经检查对已有数据的数据库套用初始迁移。

## 本轮验收记录

- OpenAPI 已导出：36 个路径、43 个 HTTP 操作（含健康接口）；算法/worker 适配入口包含在数量内，不代表这些算法已就绪。
- 全部 26 项测试通过；pip check 无依赖冲突。
- 实际 Uvicorn HTTP 检查通过注册、登录、创建课程、创建知识点、增边、图谱查询、递归前置知识及 OpenAPI；测试服务已停止。
- 真实 QA 数据库读取/知识点范围/SSE/答案保存有替身测试；未调用付费在线模型。
- Alembic SQLite 升级/回滚通过；PostgreSQL 离线 SQL 生成通过，尚无实际 PostgreSQL 实例验收。
- 当前代码保持本地未提交状态，未创建 Git commit 或 push。
