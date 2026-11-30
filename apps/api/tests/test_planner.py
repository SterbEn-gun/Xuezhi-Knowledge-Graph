"""计划算法的纯函数单测（指南 10.1 要求的 ``plan/planner.py`` 用例）。

不连数据库、不调模型，CI 里 1 秒跑完。
"""

from datetime import date, timedelta

from app.domains.plan.planner import DepEdge, KpNode, PlannedTask, build_plan
from app.domains.plan.scheduler import assign_dates, should_insert_remedial

TODAY = date(2026, 12, 1)
EXAM = date(2026, 12, 8)


def _nodes() -> list[KpNode]:
    return [
        KpNode(id="rec", name="递归思想", mastery=0.20),
        KpNode(id="tree", name="二叉树遍历", mastery=0.30),
        KpNode(id="mid", name="中序遍历", mastery=0.28),
        KpNode(id="bst", name="二叉搜索树", mastery=0.70),
    ]


def _edges() -> list[DepEdge]:
    return [
        DepEdge("tree", "rec"),  # 遍历 依赖 递归
        DepEdge("mid", "tree"),  # 中序 依赖 遍历
        DepEdge("bst", "mid"),   # 二叉搜索树 依赖 中序
    ]


def test_prerequisite_always_scheduled_first() -> None:
    """拓扑序必须压过优先级：递归再简单也要排在中序遍历前面。"""
    plan = build_plan(_nodes(), _edges(), today=TODAY, exam_date=EXAM, daily_minutes=60)
    order = [task.kp_id for task in plan.tasks]
    assert order.index("rec") < order.index("tree") < order.index("mid") < order.index("bst")


def test_mastered_knowledge_point_is_skipped() -> None:
    nodes = [KpNode(id="a", name="已掌握", mastery=0.92), KpNode(id="b", name="没掌握", mastery=0.2)]
    plan = build_plan(nodes, [], today=TODAY, exam_date=EXAM, daily_minutes=60)
    assert [task.kp_id for task in plan.tasks] == ["b"]
    assert plan.excluded_mastered == 1


def test_focus_pulls_in_missing_prerequisites() -> None:
    """只指定「中序遍历」时，没掌握的前置要自动补进来，无关节点不排。"""
    plan = build_plan(
        _nodes(), _edges(), today=TODAY, exam_date=EXAM, daily_minutes=60, focus_kp_ids=["mid"]
    )
    ids = [task.kp_id for task in plan.tasks]
    assert ids == ["rec", "tree", "mid"]
    assert "bst" not in ids


def test_capacity_truncation_when_time_is_short() -> None:
    """只剩 1 天 60 分钟：按 22 分钟/个只能排 2 个，并且要明说时间紧张。"""
    plan = build_plan(
        _nodes(), _edges(), today=TODAY, exam_date=TODAY + timedelta(days=1), daily_minutes=60
    )
    assert plan.truncated is True
    assert len(plan.tasks) == 2
    assert "时间紧张" in plan.message


def test_cycle_does_not_hang_or_drop_nodes() -> None:
    """depends_on 出现环时不能死循环，也不能把节点弄丢。"""
    nodes = [KpNode(id="x", name="X", mastery=0.2), KpNode(id="y", name="Y", mastery=0.2)]
    edges = [DepEdge("x", "y"), DepEdge("y", "x")]
    plan = build_plan(nodes, edges, today=TODAY, exam_date=EXAM, daily_minutes=120)
    assert {task.kp_id for task in plan.tasks} == {"x", "y"}
    assert set(plan.dropped_for_cycle) == {"x", "y"}


def test_dates_never_pass_the_day_before_exam() -> None:
    plan = build_plan(_nodes(), _edges(), today=TODAY, exam_date=EXAM, daily_minutes=30)
    assert plan.tasks
    last_allowed = EXAM - timedelta(days=1)
    assert all(task.due_date <= last_allowed for task in plan.tasks)
    # 日期必须非递减，否则时间轴会跳来跳去
    assert [task.due_date for task in plan.tasks] == sorted(task.due_date for task in plan.tasks)


def test_assign_dates_respects_daily_budget() -> None:
    tasks = [
        PlannedTask(kp_id=f"k{i}", title=f"T{i}", est_minutes=22, due_date=TODAY, reason="")
        for i in range(5)
    ]
    assign_dates(tasks, start=TODAY, daily_minutes=60, last_day=TODAY + timedelta(days=10))

    per_day: dict[date, int] = {}
    for task in tasks:
        per_day[task.due_date] = per_day.get(task.due_date, 0) + task.est_minutes
    assert len(per_day) >= 2
    # 单条任务不可拆分，允许最后一条略微超出当日预算
    assert max(per_day.values()) <= 60 + 22


def test_assign_dates_clamps_to_day_before_exam() -> None:
    tasks = [
        PlannedTask(kp_id=f"k{i}", title=f"T{i}", est_minutes=22, due_date=TODAY, reason="")
        for i in range(5)
    ]
    assign_dates(tasks, start=TODAY, daily_minutes=60, last_day=TODAY + timedelta(days=1))
    assert {task.due_date for task in tasks} == {TODAY}


def test_remedial_triggers() -> None:
    assert should_insert_remedial(
        consecutive_wrong=2, attempts_in_window=2, improved_in_window=True
    )
    assert should_insert_remedial(
        consecutive_wrong=0, attempts_in_window=3, improved_in_window=False
    )
    assert not should_insert_remedial(
        consecutive_wrong=1, attempts_in_window=3, improved_in_window=True
    )


def test_reason_is_human_readable() -> None:
    """reason 会直接显示给用户，必须是人话（指南 6.7）。"""
    plan = build_plan(_nodes(), _edges(), today=TODAY, exam_date=EXAM, daily_minutes=60)
    reasons = {task.kp_id: task.reason for task in plan.tasks}
    assert reasons["mid"].startswith("掌握度 0.28")
    assert "被" in reasons["tree"]  # 遍历被中序依赖


if __name__ == "__main__":
    # 没有 pytest 时也能跑：python tests/test_planner.py
    failures = 0
    for name, func in sorted(globals().items()):
        if name.startswith("test_") and callable(func):
            try:
                func()
                print(f"PASS {name}")
            except AssertionError as exc:  # noqa: PERF203
                failures += 1
                print(f"FAIL {name}: {exc}")
    raise SystemExit(1 if failures else 0)
