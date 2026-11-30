"""计划相关的异步任务。

为什么要异步：
- 交卷时「判断要不要插补救任务」会跑一次递归 CTE + 若干查询，放同步会让
  交卷接口从 200ms 变 600ms，演示时手感很明显；
- 计划重建要读全课程图谱，可能几百个节点，不适合放在 HTTP 里。
"""

from __future__ import annotations

import logging
from datetime import date
from uuid import UUID

from sqlalchemy import select

from .base import session_scope, task_lock
from .celery_app import celery_app

logger = logging.getLogger(__name__)


@celery_app.task(bind=True, name="tasks.refresh_plan_after_quiz", max_retries=1)
def refresh_plan_after_quiz(self, user_id: str, course_id: str) -> dict:
    """交卷后异步检查是否要插前置复习。

    约定：答题流水（``kp_attempts``）由接口层**同步**写入（很便宜），
    这里只做「判断 + 插任务」。
    """
    from app.domains.plan.service import PlanService

    with task_lock(f"plan:refresh:{user_id}:{course_id}", ttl=120) as acquired:
        if not acquired:
            return {"ok": True, "skipped": "locked"}

        with session_scope() as db:
            created = PlanService(db).maybe_insert_remedial(
                UUID(user_id), UUID(course_id)
            )
        return {"ok": True, "inserted": len(created)}


@celery_app.task(bind=True, name="tasks.rebuild_plan", max_retries=1)
def rebuild_plan(self, plan_id: str) -> dict:
    """按当前掌握度重排一份计划。

    语义：旧计划归档，按同样的参数生成一份新的（前端读 /plans/active 自动切换）。
    适合「导入了一批新资料」「手动改过掌握度」之后触发。
    """
    from app.db.models.plan import StudyPlan
    from app.domains.plan.schemas import PlanGenerateIn
    from app.domains.plan.service import PlanService

    with session_scope() as db:
        old = db.get(StudyPlan, UUID(plan_id))
        if old is None:
            return {"ok": False, "reason": "plan_not_found"}

        req = PlanGenerateIn(
            course_id=old.course_id,
            exam_date=old.exam_date,
            daily_minutes=old.daily_minutes,
        )
        plan = PlanService(db).generate(old.user_id, req)
        return {"ok": True, "plan_id": str(plan.id), "tasks": sum(len(d.tasks) for d in plan.days)}


@celery_app.task(name="tasks.sweep_overdue")
def sweep_overdue() -> dict:
    """每天收掉考试已过期的计划，别让它们一直占着 /plans/active。"""
    from app.db.models.plan import StudyPlan

    with session_scope() as db:
        rows = list(
            db.scalars(
                select(StudyPlan).where(
                    StudyPlan.status == "active",
                    StudyPlan.exam_date < date.today(),
                )
            ).all()
        )
        for plan in rows:
            plan.status = "done"
        db.commit()
    if rows:
        logger.info("归档了 %d 份过期计划", len(rows))
    return {"closed": len(rows)}
