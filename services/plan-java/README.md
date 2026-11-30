# plan-service（Java）

学习计划服务，Spring Boot + JdbcTemplate，**只负责 plan 域**：

- 三张表：`study_plans` / `plan_tasks` / `kp_attempts`
- 三个接口：`POST /api/v1/plans/generate`、`GET /api/v1/plans/active`、`PATCH /api/v1/plan-tasks/{id}`
- 一套算法：拓扑排序 + 优先级打分 + 按日装箱（`domain/PlanBuilder.java`）

其余模块（认证、解析、问答、出题）仍在 Python 那边，两边共用同一个 Postgres。

---

## 跑起来（不需要数据库）

```bash
cd services/plan-java
mvn spring-boot:run
# 默认 dev profile：H2 内存库 + 演示数据，8081 端口
```

打开 <http://127.0.0.1:8081/api/v1/plans/active> 会先返回 401 —— 因为这个服务
要求 `X-User-Id` 头（见「鉴权」一节）。

```bash
# 生成计划（考试 2026-12-20，每天 60 分钟）
curl -s -X POST http://127.0.0.1:8081/api/v1/plans/generate \
  -H "Content-Type: application/json" \
  -H "X-User-Id: 22222222-2222-2222-2222-222222222222" \
  -d '{"course_id":"11111111-1111-1111-1111-111111111111","exam_date":"2026-12-20","daily_minutes":60}'

# 查当前计划（没有就返回 JSON null）
curl -s "http://127.0.0.1:8081/api/v1/plans/active?course_id=11111111-1111-1111-1111-111111111111" \
  -H "X-User-Id: 22222222-2222-2222-2222-222222222222"

# 勾掉一条任务（task_id 从上面的响应里拿）
curl -s -X PATCH http://127.0.0.1:8081/api/v1/plan-tasks/<task-id> \
  -H "Content-Type: application/json" \
  -H "X-User-Id: 22222222-2222-2222-2222-222222222222" \
  -d '{"status":"done"}'
```

演示数据：一门「数据结构」、8 个知识点、7 条 `depends_on` 边、掌握度已铺好
（见 `src/main/resources/db/data-h2.sql`）。

## 跑测试

```bash
mvn test
```

10 个用例，和 Python 版 `apps/api/tests/test_planner.py` 一一对应。
两边都绿，才说明移植没走样。

## 连真库（prod）

```bash
$env:SPRING_PROFILES_ACTIVE="prod"
$env:PLAN_DB_URL="jdbc:postgresql://127.0.0.1:5432/xuezhi"
$env:POSTGRES_USER="xuezhi"
$env:POSTGRES_PASSWORD="xuezhi"
mvn spring-boot:run
```

表由 Python 那边的 Alembic 建（`apps/api/alembic/versions/0001_plan_tables.py`），
本服务不建表、也不改表结构。

## 鉴权（当前是临时方案）

现在从 `X-User-Id` 请求头取用户，**接进团队前必须换成 JWT**：

- 算法：HS256，`sub` = user uuid，密钥和 Python 的 `JWT_SECRET` 一致
- 坑：jjwt 的 `Keys.hmacShaKeyFor` 要求密钥 ≥ 32 字节，现有 secret 只有 16 字节，
  要用 `new SecretKeySpec(secret.getBytes(UTF_8), "HmacSHA256")` 绕过长度校验
- 位置：`security/UserContextFilter.java`，注释里写了做法

## 还没做的

- `maybe_insert_remedial`（交卷后插前置复习）—— 算法和表都齐了，差一个触发入口
- 接进 `infra/docker-compose.yml`（现在只有 Python 那套）
- nginx 把 `/api/v1/plans*` 转过来（规划中：`location ^~ /api/v1/plans` 与 `/api/v1/plan-tasks`）
