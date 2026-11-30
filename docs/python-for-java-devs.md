# 给 Java 开发者的 Python 速查（本仓库专用）

> 读这一份就够上手 `domains/plan` + `tasks`，不用先学完整门语言。
> 你熟的东西（分层、DTO、事务、队列）这里都有，只是换了写法。

---

## 1. 心智映射：Java 里叫什么，这里叫什么

| Java / Spring | 本项目 | 差别 |
|---|---|---|
| `@RestController` | `router.py` 里的 `@router.post(...)` | 装饰器代替注解，路由前缀写在 `APIRouter(prefix=...)` |
| `@Service` | `service.py` 里的普通类 | 没有 IoC 容器，`PlanService(db)` 直接 new |
| `@Entity` + JPA | `db/models/*.py` 的 `Base` 子类 | `mapped_column` 代替 `@Column` |
| `Repository` / `JpaRepository` | `session.scalars(select(X).where(...))` | 没有 Repository 层，SQL 直接写在 service |
| `@Transactional` | `db.commit()` / `db.rollback()` 手动 | **没有自动事务**，这是最容易踩的 |
| `@Valid` + `@NotNull` | Pydantic `Field(ge=..., le=...)` | 请求体自动校验，失败返回 422 |
| `application.yml` | `.env` + `pydantic-settings` | 字段名大写，自动映射环境变量 |
| `@Scheduled` / Quartz | Celery + `beat_schedule` | 任务体是普通函数 |
| Maven / Gradle | `pip` + `requirements.txt` + `venv` | 没有依赖树管理，装完 `pip freeze` 锁版本 |
| JUnit | `pytest`（或直接 `assert`） | `tests/test_planner.py` 没 pytest 也能跑 |
| Lombok `@Data` | `@dataclass` | 自动生成 `__init__`/`__repr__` |
| `Optional<T>` | `T \| None` | 空值就是 `None` |
| `@ControllerAdvice` | `@app.exception_handler(...)` | 见 `main.py` |
| Stream API | 列表推导 + `sorted(key=...)` | 见下面第 2 节 |

---

## 2. 语法对照：十个够用的点

```python
# 1) 类型提示：只是标注，运行时不检查（像 Java 的泛型擦除）
def build_plan(nodes: list[KpNode], *, today: date) -> PlanResult: ...

# 2) self 就是 this，但必须显式写在参数第一位
class PlanService:
    def __init__(self, db: Session) -> None:
        self.db = db

# 3) 没有 new，直接调用类名
plan = StudyPlan(user_id=uid, exam_date=day)

# 4) 列表/字典/集合 = ArrayList/HashMap/HashSet
prereqs: dict[str, set[str]] = {}
prereqs.setdefault("kp1", set()).add("kp0")

# 5) 列表推导式 ≈ stream().filter().map().toList()
titles = [t.title for t in tasks if t.status == "todo"]

# 6) 排序：key 返回元组 = thenComparing
tasks = sorted(tasks, key=lambda t: (t.due_date, t.sort_order))

# 7) 字符串
reason = f"掌握度 {p:.2f}，且被 {n} 个知识点依赖"

# 8) 空值
if value is None:      # 判空用 is None，不要用 == None
    ...

# 9) 异常
raise ExamDateInvalid("考试日期不能早于今天")
try:
    ...
except PlanError as exc:
    ...

# 10) 枚举式常量：本项目用模块级常量，不用 enum
MASTERED_THRESHOLD = 0.8
```

---

## 3. 你这块按什么顺序读

| 顺序 | 文件 | 行数 | 当成 Java 里的什么 |
|---|---|---|---|
| 1 | `domains/plan/planner.py` | 238 | 无状态的工具类 `PlanCalculator`，**纯函数，最好读** |
| 2 | `domains/plan/scheduler.py` | 101 | 日期分桶 + 触发规则，也是纯函数 |
| 3 | `domains/plan/schemas.py` | 52 | DTO + Bean Validation |
| 4 | `domains/plan/service.py` | 391 | Service 层 + 手写 Repository |
| 5 | `domains/plan/router.py` | 59 | Controller |
| 6 | `domains/plan/gaps.py` | 62 | 一条递归 SQL（`WITH RECURSIVE`） |
| 7 | `tasks/*.py` | 322 | 消息队列消费者 + 定时任务 |
| 8 | `infra/docker-compose.yml` | 150 | 部署（和语言无关） |

**读 planner 的正确姿势**：先看 `build_plan()` 那 60 行主流程，再回头看 `_topo_order`
（就是 Kahn 算法 + 优先队列），其余都是小工具函数。

---

## 4. Java 思维容易踩的坑

1. **没有自动事务**：`session.add()` 不会写库，必须 `db.commit()`。
   service 里每个写操作后面都有 commit，改代码时别漏。
2. **session 是请求作用域**：`get_db()` 用 `yield` 在请求结束时关闭，
   别把 ORM 对象塞进 Celery 任务里跨进程传——只传 id。
3. **可变默认参数**：`def f(xs=[])` 会共享同一个 list。
   这里一律用 `field(default_factory=list)`（见 `PlanResult`）。
4. **`is` 和 `==` 不是一回事**：`==` 比值，`is` 比身份；判空永远 `is None`。
5. **缩进就是花括号**：4 个空格一层，缩错就报 `IndentationError`。
6. **Celery 任务必须可序列化**：参数只能是 str/int/list/dict，
   所以任务签名都是 `material_id: str`，不是 `Material` 对象。
7. **Windows 上 Celery 必须 `-P solo`**：prefork 池起不来（脚本里已写死）。
8. **异常别吞**：`except Exception` 只允许出现在任务边界（`tasks/*.py`），
   业务代码里吞异常会让前端拿到 200 但数据没写。

---

## 5. 还是想写 Java 的话

**可以做的**：在 `tools/planner-java/` 里用 Java 复刻 `build_plan`，
读同一份 JSON 输入、输出同一份 JSON，和 Python 版比对。这是最划算的练手方式——
不影响主线，还能当答辩素材（"算法用两种语言交叉验证过"）。

**不建议做的**：用 Java 替换 `service.py` 或 Celery worker。
代价见 `docs/backend-b-handoff.md` 第 7 节：双 ORM、队列协议不兼容、多一个 JVM。

---

## 6. 一句话总结

这块代码 60% 是纯逻辑（循环、排序、字典），20% 是 SQLAlchemy 查询，
20% 是 Celery 胶水。**纯逻辑部分你读 Java 的经验完全够用**，
剩下 40% 是套路，照着现有代码改就行，不需要"会 Python"才能维护。
