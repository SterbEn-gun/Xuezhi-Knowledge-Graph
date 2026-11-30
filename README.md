# 学智图谱 · AI 个性化学伴系统

> 软件创新大赛项目（方向：AI + 学习生产力）
> 以个人知识图谱为核心，把零散课件变成「可问答、可出题、可规划」的学习闭环。

## 仓库状态

**目前只完成了目录骨架与本地开发配置，还没有业务代码。**
后续按《从 0 构建指南》的 Stage 0–8 逐段填充。

## 目录结构

```
Xuezhi/
├─ apps/
│  ├─ api/                        FastAPI 后端
│  │  ├─ app/
│  │  │  ├─ core/                 配置、鉴权、依赖、统一错误
│  │  │  ├─ db/models/            SQLAlchemy 模型
│  │  │  ├─ api/v1/               路由层
│  │  │  ├─ domains/              领域服务
│  │  │  │  ├─ ingestion/         解析、切块
│  │  │  │  ├─ graph/             抽取、归一化、合并
│  │  │  │  ├─ qa/                检索、重排、回答
│  │  │  │  ├─ quiz/              出题、校验、判分
│  │  │  │  ├─ mastery/           BKT、前置缺口
│  │  │  │  └─ plan/              计划生成与重排
│  │  │  ├─ ai/                   LLM 适配层（换模型只改这里）
│  │  │  │  └─ prompts/           Prompt 模板
│  │  │  ├─ tasks/                Celery 任务
│  │  │  └─ services/             文件存储、向量库封装
│  │  ├─ alembic/versions/        数据库迁移
│  │  └─ tests/                   单元测试
│  └─ web/                        Vue 3 前端
│     └─ src/
│        ├─ api/                  接口封装（由 OpenAPI 生成）
│        ├─ views/                页面
│        ├─ components/           组件（图谱画布、引用面板…）
│        ├─ stores/               Pinia
│        └─ router/               路由
├─ infra/                         部署相关（nginx 等）
├─ fixtures/                      演示数据：样例课程包、精选题库、LLM 缓存
├─ docs/                          需求、设计、API、答辩材料
├─ docker-compose.yml             本地中间件
├─ requirements.txt               后端依赖
└─ .env.example                   环境变量模板
```

## 快速开始

### 1. 起中间件

```bash
docker compose up -d
docker compose ps        # 三个服务应为 running / healthy
```

### 2. 后端

```bash
cd apps/api
python -m venv .venv && source .venv/bin/activate    # Windows: .venv\Scripts\Activate.ps1
pip install -r requirements.txt
uvicorn app.main:app --reload --port 8080
```

### 3. 前端（尚未初始化）

```bash
cd apps/web
pnpm install
pnpm dev
```

### 4. 环境变量

```bash
cp .env.example .env     # 然后填入自己的 LLM_API_KEY
```

## 端口约定

| 服务 | 地址 |
|---|---|
| 前端 dev | http://localhost:5173 |
| 后端 API | http://localhost:8080（文档 `/docs`） |
| PostgreSQL | 127.0.0.1:5432（xuezhi / xuezhi） |
| Redis | 127.0.0.1:6379 |
| Chroma | http://localhost:8001 |

## 团队约定

- **契约先行**：改接口先改 OpenAPI（Pydantic schema），前端类型由 `openapi-typescript` 生成，不手抄字段。
- **AI 调用只出现在 `apps/api/app/ai/`**，业务代码里不直接调模型 —— 换模型、加缓存、开 DEMO_MODE 都只动这一层。
- **每个 Stage 结束打 tag**（`v0.1` … `v0.8`），答辩前可一键回滚。
- 分支：`main` 保护，功能走 `feat/xxx`，合入需 1 人 review。

## 相关文档

- 需求文档：`笺澜科创-AI个性化学伴系统-需求文档.docx`（在上级目录）
- 构建指南：`学智图谱-从0构建指南.md` / `.pdf`（在上级目录）
