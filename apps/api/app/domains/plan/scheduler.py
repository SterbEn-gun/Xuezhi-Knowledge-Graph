"""计划的「按日分桶」与「动态插入」规则。

``planner.py`` 决定排哪些、什么顺序；本模块决定哪天做，以及什么时候
该把前置复习任务插进已有计划（F5.4）。

同样是纯函数：不碰数据库，方便单测和回放。
"""

from __future__ import annotations

from dataclasses import dataclass
from datetime import date, timedelta
from typing import TYPE_CHECKING, Iterable

if TYPE_CHECKING:  # 只为类型标注，避免与 planner 循环 import
    from .planner import PlannedTask

DEFAULT_DAILY_MINUTES = 60

#: 同一知识点连续答错这么多次 → 触发前置插入
REMEDIAL_CONSECUTIVE_WRONG = 2
#: 观察窗口（天）
REMEDIAL_WINDOW_DAYS = 7
#: 窗口内至少做过这么多题才判定「没有进步」
REMEDIAL_MIN_ATTEMPTS = 3


def schedule_start(today: date) -> date:
    """计划从明天开始，今天留给用户自己安排。"""
    return today + timedelta(days=1)


def assign_dates(
    tasks: list["PlannedTask"],
    *,
    start: date,
    daily_minutes: int,
    last_day: date,
) -> list["PlannedTask"]:
    """按每日可用分钟数把任务铺到日期上，且不越过考前一天。

    严格装箱：一天放不下就整天推到下一天（单条任务本身超过预算时独占一天），
    这样「每天 60 分钟」这句话在界面上是成立的，而不是 66 分钟。
    """
    if not tasks:
        return tasks

    daily = max(1, daily_minutes)
    last_allowed = max(start, last_day - timedelta(days=1)) if last_day > start else start

    current = start
    used = 0
    for task in tasks:
        if used and used + task.est_minutes > daily and current < last_allowed:
            current += timedelta(days=1)
            used = 0
        task.due_date = min(current, last_allowed)
        used += task.est_minutes
    return tasks


def next_remedial_date(today: date) -> date:
    """插进来的补课任务统一排到明天，用户一刷新就能看到变化。"""
    return today + timedelta(days=1)


def should_insert_remedial(
    *,
    consecutive_wrong: int,
    attempts_in_window: int,
    improved_in_window: bool,
) -> bool:
    """F5.4 的触发条件（满足其一即可）。

    1. 同一知识点连续答错 ≥ 2 次；
    2. 最近 7 天做过 ≥ 3 题，但掌握度没有提升。
    """
    if consecutive_wrong >= REMEDIAL_CONSECUTIVE_WRONG:
        return True
    return attempts_in_window >= REMEDIAL_MIN_ATTEMPTS and not improved_in_window


def summarize(tasks: Iterable["PlannedTask"]) -> dict[str, int]:
    """计划进度：给前端顶部那行「已完成 3/7，还剩 92 分钟」。"""
    total = done = skipped = minutes_left = 0
    for task in tasks:
        total += 1
        if getattr(task, "status", "todo") == "done":
            done += 1
        elif getattr(task, "status", "todo") == "skipped":
            skipped += 1
        else:
            minutes_left += task.est_minutes
    return {
        "total": total,
        "done": done,
        "skipped": skipped,
        "todo": total - done - skipped,
        "minutes_left": minutes_left,
    }


def group_by_day(tasks: Iterable["PlannedTask"]) -> dict[date, list["PlannedTask"]]:
    """按 due_date 分组，保持原顺序（拓扑序不能被打乱）。"""
    grouped: dict[date, list["PlannedTask"]] = {}
    for task in tasks:
        grouped.setdefault(task.due_date, []).append(task)
    return dict(sorted(grouped.items()))


@dataclass(frozen=True)
class AttemptSignal:
    """动态调整需要的答题信号，由 service 从 kp_attempts 聚合出来。"""

    kp_id: str
    kp_name: str
    p_mastery: float
    consecutive_wrong: int
    attempts_in_window: int
    improved_in_window: bool

    @property
    def needs_remedial(self) -> bool:
        return should_insert_remedial(
            consecutive_wrong=self.consecutive_wrong,
            attempts_in_window=self.attempts_in_window,
            improved_in_window=self.improved_in_window,
        )

    @property
    def reason(self) -> str:
        if self.consecutive_wrong >= REMEDIAL_CONSECUTIVE_WRONG:
            head = f"「{self.kp_name}」连续答错 {self.consecutive_wrong} 次"
        else:
            head = f"「{self.kp_name}」7 天内做了 {self.attempts_in_window} 题但掌握度没涨"
        return f"{head}（当前掌握度 {self.p_mastery:.2f}），插入前置复习"
