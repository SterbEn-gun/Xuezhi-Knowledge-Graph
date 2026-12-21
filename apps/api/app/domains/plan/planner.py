"""学习规划（F5.1 / F5.2 / F5.4）的核心纯函数。

约定（与《从 0 构建指南》4.1 的边方向一致）：

- ``depends_on``：``source`` 依赖 ``target``，即「学 source 之前要先学 target」，
  所以 target 必须排在 source 前面。
- 本模块**不 import 数据库 / FastAPI / LLM**，只接收 dataclass 并返回 dataclass，
  这样 ``tests/test_planner.py`` 可以纯函数跑（1 秒内），CI 不需要起 Postgres。
"""

from __future__ import annotations

import heapq
import logging
from dataclasses import dataclass, field
from datetime import date

from .constants import (
    DEFAULT_MINUTES_PER_KP,
    MASTERED_THRESHOLD,
    MAX_PREREQ_DEPTH,
    MAX_TASKS_PER_PLAN,
    MIN_EDGE_CONFIDENCE,
    PRIORITY_W_DEPENDENTS,
    PRIORITY_W_EXAM,
    PRIORITY_W_MASTERY,
)
from .scheduler import assign_dates, schedule_start

logger = logging.getLogger(__name__)


@dataclass(frozen=True)
class KpNode:
    """规划需要的知识点视图（从 knowledge_points + user_kp_mastery 拼出来）。"""

    id: str
    name: str
    difficulty: int = 3
    mastery: float = 0.0
    exam_weight: float = 0.0
    rated: bool = True


@dataclass(frozen=True)
class DepEdge:
    """只保留 depends_on 边；contains/related 不参与排序。"""

    source_id: str
    target_id: str
    confidence: float = 1.0


@dataclass
class PlannedTask:
    kp_id: str
    title: str
    est_minutes: int
    due_date: date
    reason: str
    kind: str = "learn"  # learn | review | prereq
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


# --------------------------------------------------------------------------- #
# 内部工具
# --------------------------------------------------------------------------- #
def _prereq_map(
    edges: list[DepEdge], known: dict[str, KpNode]
) -> dict[str, set[str]]:
    """kp -> 它依赖的前置集合。过滤低置信度边与指向未知节点的边。"""
    prereqs: dict[str, set[str]] = {}
    for edge in edges:
        if edge.confidence < MIN_EDGE_CONFIDENCE:
            continue
        if edge.source_id not in known or edge.target_id not in known:
            continue
        prereqs.setdefault(edge.source_id, set()).add(edge.target_id)
    return prereqs


def _select(known: dict[str, KpNode], focus_kp_ids: list[str] | None) -> set[str]:
    """选要排进计划的知识点：指定重点就只排重点，否则排所有未掌握的。"""
    if focus_kp_ids:
        return {kp for kp in focus_kp_ids if kp in known}
    return {kp for kp, node in known.items() if node.mastery < MASTERED_THRESHOLD}


def _close_over_prereqs(
    selected: set[str],
    prereqs: dict[str, set[str]],
    known: dict[str, KpNode],
) -> set[str]:
    """把未掌握的前置知识点补进计划（最多 MAX_PREREQ_DEPTH 层）。"""
    result = set(selected)
    frontier = [(kp, 0) for kp in selected]
    while frontier:
        kp, depth = frontier.pop()
        if depth >= MAX_PREREQ_DEPTH:
            continue
        for pre in prereqs.get(kp, ()):
            if pre in result or known[pre].mastery >= MASTERED_THRESHOLD:
                continue  # 已排进计划 / 已掌握的前置不占用时间
            result.add(pre)
            frontier.append((pre, depth + 1))
    return result


def _dependents_count(edges: list[DepEdge], known: dict[str, KpNode]) -> dict[str, int]:
    """每个知识点被多少个知识点依赖（depends_on 的入度）。"""
    counts = {kp: 0 for kp in known}
    for edge in edges:
        if edge.confidence < MIN_EDGE_CONFIDENCE:
            continue
        if edge.target_id in counts:
            counts[edge.target_id] += 1
    return counts


def _scores(
    selected: set[str],
    known: dict[str, KpNode],
    dependents: dict[str, int],
) -> dict[str, float]:
    max_dep = max(dependents.values(), default=0) or 1
    scores: dict[str, float] = {}
    for kp in selected:
        node = known[kp]
        scores[kp] = (
            PRIORITY_W_MASTERY * (1 - node.mastery)
            + PRIORITY_W_DEPENDENTS * (dependents.get(kp, 0) / max_dep)
            + PRIORITY_W_EXAM * node.exam_weight
        )
    return scores


def _topo_order(
    selected: set[str],
    prereqs: dict[str, set[str]],
    known: dict[str, KpNode],
    scores: dict[str, float],
) -> tuple[list[str], list[str]]:
    """Kahn 拓扑排序 + 优先级堆。

    拓扑约束优先于优先级：前置没排完，后面再「该学」的知识点也不许插队。
    """
    indegree = {kp: 0 for kp in selected}
    children: dict[str, list[str]] = {}
    for kp in selected:
        for pre in prereqs.get(kp, ()):
            if pre in selected:
                indegree[kp] += 1
                children.setdefault(pre, []).append(kp)

    heap = [(-scores[kp], known[kp].name, kp) for kp in selected if indegree[kp] == 0]
    heapq.heapify(heap)

    order: list[str] = []
    while heap:
        _, _, kp = heapq.heappop(heap)
        order.append(kp)
        for child in children.get(kp, ()):
            indegree[child] -= 1
            if indegree[child] == 0:
                heapq.heappush(heap, (-scores[child], known[child].name, child))

    placed = set(order)
    stuck = [kp for kp in selected if kp not in placed]
    if stuck:
        # 环：不能悄悄丢掉，也不能让计划卡死。按分数补在最后并记录。
        logger.warning("depends_on 存在环，%d 个知识点被降级追加：%s", len(stuck), stuck)
        order.extend(sorted(stuck, key=lambda kp: (-scores[kp], known[kp].name)))
    return order, stuck


def _reason(node: KpNode, dependents: int) -> str:
    parts = [f"掌握度 {node.mastery:.2f}" if node.rated else "掌握度尚未评估"]
    if dependents > 0:
        parts.append(f"且被 {dependents} 个知识点依赖")
    if node.exam_weight >= 0.6:
        parts.append("且在重点范围内")
    return "，".join(parts)


def _title(node: KpNode) -> str:
    verb = "复习" if node.mastery >= 0.45 else "学习"
    return f"{verb}「{node.name}」"


# --------------------------------------------------------------------------- #
# 对外入口
# --------------------------------------------------------------------------- #
def build_plan(
    nodes: list[KpNode],
    edges: list[DepEdge],
    *,
    today: date,
    exam_date: date,
    daily_minutes: int,
    focus_kp_ids: list[str] | None = None,
    minutes_per_kp: int = DEFAULT_MINUTES_PER_KP,
) -> PlanResult:
    """生成一份从今天到考前的学习计划。

    步骤：选点 → 补前置 → 优先级打分 → 拓扑排序 → 按容量裁剪 → 按日分桶。
    """
    known = {node.id: node for node in nodes}
    if not known:
        return PlanResult(
            tasks=[],
            total_minutes=0,
            days=0,
            truncated=False,
            message="课程里还没有知识点，先上传资料并完成抽取",
        )

    prereqs = _prereq_map(edges, known)
    selected = _select(known, focus_kp_ids)
    if not selected:
        return PlanResult(
            tasks=[],
            total_minutes=0,
            days=0,
            truncated=False,
            message="这门课的知识点都已掌握，没有需要安排的内容",
        )

    selected = _close_over_prereqs(selected, prereqs, known)
    dependents = _dependents_count(edges, known)
    scores = _scores(selected, known, dependents)
    order, stuck = _topo_order(selected, prereqs, known, scores)
    picked = len(order)

    days = max(1, (exam_date - today).days)
    capacity = days * daily_minutes
    # 任务不可拆分，不能将每日剩余的零碎时间合并为最后一天的额外任务。
    minutes_per_kp = min(minutes_per_kp, daily_minutes)
    slots = daily_minutes // minutes_per_kp
    limit = min(days * slots, MAX_TASKS_PER_PLAN)
    order, truncated = order[:limit], picked > limit
    # 优先从明天开始，需要时启用今天，避免把任务排到考试当天。
    start = today if len(order) > (days - 1) * slots else schedule_start(today)
    tasks = [
        PlannedTask(
            kp_id=kp,
            title=_title(known[kp]),
            est_minutes=minutes_per_kp,
            due_date=start,
            reason=_reason(known[kp], dependents.get(kp, 0)),
            sort_order=index,
        )
        for index, kp in enumerate(order)
    ]
    assign_dates(tasks, start=start, daily_minutes=daily_minutes, last_day=exam_date)

    total = len(tasks) * minutes_per_kp
    if truncated and limit == MAX_TASKS_PER_PLAN:
        message = f"单份计划最多安排 {limit} 个知识点，已按优先级从 {picked} 个中选取"
    elif truncated:
        message = (
            f"时间紧张：到 {exam_date.isoformat()} 只有 {days} 天、共 {capacity} 分钟，"
            f"已优先覆盖前 {len(tasks)} 个知识点（共 {picked} 个）"
        )
    elif days <= 1:
        message = f"明天考试，今天安排了 {len(tasks)} 个知识点，共 {total} 分钟"
    else:
        message = f"已排 {len(tasks)} 个知识点，共 {total} 分钟，覆盖到 {exam_date.isoformat()}"

    excluded = sum(1 for node in known.values() if node.mastery >= MASTERED_THRESHOLD)

    return PlanResult(
        tasks=tasks,
        total_minutes=total,
        days=days,
        truncated=truncated,
        message=message,
        excluded_mastered=excluded,
        dropped_for_cycle=stuck,
    )
