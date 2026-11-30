"""前置缺口检测（F2.4 在计划侧的复用）。

用一条递归 CTE 从某个知识点往上找 ``depends_on`` 的前置，过滤掉已掌握的，
按图谱深度从浅到深返回——这就是「补齐顺序」。

为什么放在 plan 域：计划插任务需要它；mastery/gap.py 若先落地，两边二选一，
不要都改（见 docs/backend-b-handoff.md 的接口约定）。
"""

from __future__ import annotations

from dataclasses import dataclass
from uuid import UUID

from sqlalchemy import text
from sqlalchemy.orm import Session

from .constants import (
    MAX_PREREQ_DEPTH,
    MIN_EDGE_CONFIDENCE,
    WEAK_THRESHOLD,
)

_GAP_SQL = text(
    """
    WITH RECURSIVE prereq AS (
        SELECT e.target_id AS kp_id, 1 AS depth
        FROM kp_edges e
        WHERE e.source_id = :kp_id
          AND e.type = 'depends_on'
          AND e.confidence >= :min_conf
        UNION
        SELECT e.target_id, p.depth + 1
        FROM kp_edges e
        JOIN prereq p ON e.source_id = p.kp_id
        WHERE e.type = 'depends_on'
          AND e.confidence >= :min_conf
          AND p.depth < :max_depth
    )
    SELECT DISTINCT kp.id, kp.name, COALESCE(m.p_mastery, 0.0) AS p_mastery, p.depth
    FROM prereq p
    JOIN knowledge_points kp ON kp.id = p.kp_id
    LEFT JOIN user_kp_mastery m ON m.kp_id = kp.id AND m.user_id = :user_id
    WHERE COALESCE(m.p_mastery, 0.0) < :threshold
    ORDER BY p.depth ASC, p_mastery ASC
    """
)


@dataclass(frozen=True)
class Gap:
    kp_id: str
    name: str
    p_mastery: float
    depth: int


def find_gaps(
    db: Session, *, user_id: UUID, kp_id: UUID, limit: int = 5
) -> list[Gap]:
    """返回某个知识点「没掌握的、越浅越先补」的前置列表。"""
    rows = db.execute(
        _GAP_SQL,
        {
            "kp_id": kp_id,
            "user_id": user_id,
            "min_conf": MIN_EDGE_CONFIDENCE,
            "max_depth": MAX_PREREQ_DEPTH,
            "threshold": WEAK_THRESHOLD,  # 掌握度 < 0.45 视为「没掌握」，需要补
        },
    ).all()
    return [
        Gap(kp_id=str(row.id), name=row.name, p_mastery=float(row.p_mastery), depth=int(row.depth))
        for row in rows[:limit]
    ]
