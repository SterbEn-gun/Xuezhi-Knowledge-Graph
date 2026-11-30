"""学习计划业务编排。

职责边界：
- 读图与掌握度、落库、事务 —— 在这里；
- 排序算法 —— ``planner.py``（纯函数）；
- 分日期与触发条件 —— ``scheduler.py``（纯函数）；
- 前置缺口 —— ``gaps.py``（递归 CTE）。

这样算法部分可以单测，数据库部分只有一层很薄的编排。
"""

from __future__ import annotations

import logging
from datetime import date, datetime, timedelta
from uuid import UUID

from sqlalchemy import select, update
from sqlalchemy.orm import Session

from app.db.models.course import Course
from app.db.models.graph import KPEdge, KnowledgePoint
from app.db.models.mastery import UserKPMastery
from app.db.models.plan import KpAttempt, PlanTask, StudyPlan

from .constants import (
    DEFAULT_MINUTES_PER_KP,
    MAX_TASKS_PER_PLAN,
    MIN_EDGE_CONFIDENCE,
)
from .errors import (
    CourseNotFound,
    ExamDateInvalid,
    PlanForbidden,
    PlanNotFound,
    PlanTaskNotFound,
)
from .gaps import find_gaps
from .planner import DepEdge, KpNode, build_plan
from .scheduler import AttemptSignal, next_remedial_date, summarize
from .schemas import (
    PlanDayOut,
    PlanGenerateIn,
    PlanOut,
    PlanTaskOut,
    PlanTaskPatchIn,
    ProgressOut,
)

logger = logging.getLogger(__name__)


def _as_uuid(value: UUID | str) -> UUID:
    return value if isinstance(value, UUID) else UUID(str(value))


class PlanService:
    def __init__(self, db: Session) -> None:
        self.db = db

    # ------------------------------------------------------------------ #
    # 生成 / 查询
    # ------------------------------------------------------------------ #
    def generate(self, user_id: UUID, req: PlanGenerateIn) -> PlanOut:
        """POST /plans/generate：算一份新计划并替换旧的 active 计划。"""
        today = date.today()
        if req.exam_date < today:
            raise ExamDateInvalid(f"考试日期 {req.exam_date} 早于今天，没法排计划")

        course = self._course_or_404(req.course_id, user_id)
        nodes = self._load_nodes(course.id, user_id)
        edges = self._load_edges(course.id)

        result = build_plan(
            nodes,
            edges,
            today=today,
            exam_date=req.exam_date,
            daily_minutes=req.daily_minutes,
            focus_kp_ids=[str(kp) for kp in req.focus_kp_ids] or None,
        )
        if len(result.tasks) > MAX_TASKS_PER_PLAN:
            result.tasks = result.tasks[:MAX_TASKS_PER_PLAN]

        # 旧计划归档：保留历史，前端「计划变更」时还能回看
        self.db.execute(
            update(StudyPlan)
            .where(
                StudyPlan.user_id == user_id,
                StudyPlan.course_id == course.id,
                StudyPlan.status == "active",
            )
            .values(status="archived")
        )

        plan = StudyPlan(
            user_id=user_id,
            course_id=course.id,
            exam_date=req.exam_date,
            daily_minutes=req.daily_minutes,
            status="active",
            total_minutes=result.total_minutes,
            message=result.message,
        )
        self.db.add(plan)
        self.db.flush()

        names = {node.id: node.name for node in nodes}
        tasks = [
            PlanTask(
                plan_id=plan.id,
                kp_id=_as_uuid(draft.kp_id),
                title=draft.title,
                est_minutes=draft.est_minutes,
                due_date=draft.due_date,
                status="todo",
                kind=draft.kind,
                reason=draft.reason,
                sort_order=draft.sort_order,
            )
            for draft in result.tasks
        ]
        self.db.add_all(tasks)
        self.db.commit()
        self.db.refresh(plan)

        logger.info(
            "plan generated user=%s course=%s tasks=%s truncated=%s",
            user_id,
            course.id,
            len(tasks),
            result.truncated,
        )
        return self._to_out(plan, tasks, names)

    def active(self, user_id: UUID, course_id: UUID | None = None) -> PlanOut | None:
        """GET /plans/active：当前生效的计划（没有就返回 null，前端显示空态）。"""
        plan = self._active_plan(user_id, course_id)
        if plan is None:
            return None
        tasks = self._tasks_of(plan.id)
        return self._to_out(plan, tasks, self._names_for(tasks))

    def update_task(
        self, user_id: UUID, task_id: UUID, payload: PlanTaskPatchIn
    ) -> PlanTaskOut:
        """PATCH /plan-tasks/{id}：勾完成 / 跳过。"""
        task = self.db.get(PlanTask, task_id)
        if task is None:
            raise PlanTaskNotFound(f"任务不存在：{task_id}")
        plan = self.db.get(StudyPlan, task.plan_id)
        if plan is None:
            raise PlanNotFound(f"任务所属计划不存在：{task.plan_id}")
        if plan.user_id != user_id:
            raise PlanForbidden("不能修改别人的计划")

        task.status = payload.status
        self.db.commit()
        return self._task_out(task, self._names_for([task]))

    # ------------------------------------------------------------------ #
    # 答题后的动态调整（F5.4）
    # ------------------------------------------------------------------ #
    def record_attempts(
        self, user_id: UUID, course_id: UUID, outcomes: list[tuple[UUID, bool]]
    ) -> None:
        """把一次交卷的逐题结果写进 kp_attempts（quiz 提交时调用）。"""
        if not outcomes:
            return
        mastery = self._mastery_map(user_id, [kp for kp, _ in outcomes])
        rows = [
            KpAttempt(
                user_id=user_id,
                course_id=course_id,
                kp_id=_as_uuid(kp),
                is_correct=ok,
                p_mastery=float(mastery.get(_as_uuid(kp), 0.0)),
            )
            for kp, ok in outcomes
        ]
        self.db.add_all(rows)
        self.db.commit()

    def on_quiz_submitted(
        self, user_id: UUID, course_id: UUID, outcomes: list[tuple[UUID, bool]]
    ) -> list[PlanTaskOut]:
        """交卷后的入口：记录答题 → 判断是否要往计划里插前置复习。

        quiz 域只在提交成功后调这一句，不需要知道计划的任何细节。
        """
        self.record_attempts(user_id, course_id, outcomes)
        return self.maybe_insert_remedial(user_id, course_id)

    def maybe_insert_remedial(self, user_id: UUID, course_id: UUID) -> list[PlanTaskOut]:
        plan = self._active_plan(user_id, course_id)
        if plan is None:
            return []  # 还没生成计划，等用户自己排

        signals = self._signals(user_id, course_id)
        hot = [signal for signal in signals if signal.needs_remedial]
        if not hot:
            return []

        existing = {
            (str(task.kp_id), task.kind)
            for task in self.db.scalars(
                select(PlanTask).where(
                    PlanTask.plan_id == plan.id, PlanTask.status == "todo"
                )
            )
        }
        next_order = (
            self.db.scalar(
                select(PlanTask.sort_order)
                .where(PlanTask.plan_id == plan.id)
                .order_by(PlanTask.sort_order.desc())
                .limit(1)
            )
            or 0
        ) + 1

        due = next_remedial_date(date.today())
        created: list[PlanTask] = []
        for signal in hot:
            gaps = find_gaps(self.db, user_id=user_id, kp_id=_as_uuid(signal.kp_id))
            if gaps:
                for gap in gaps:
                    key = (gap.kp_id, "prereq")
                    if key in existing:
                        continue
                    existing.add(key)
                    created.append(
                        PlanTask(
                            plan_id=plan.id,
                            kp_id=_as_uuid(gap.kp_id),
                            title=f"补前置「{gap.name}」",
                            est_minutes=DEFAULT_MINUTES_PER_KP,
                            due_date=due,
                            status="todo",
                            kind="prereq",
                            reason=(
                                f"{signal.reason}；前置「{gap.name}」掌握度 "
                                f"{gap.p_mastery:.2f}"
                            ),
                            sort_order=next_order,
                        )
                    )
                    next_order += 1
            else:
                # 前置都过关 → 归因为是当前知识点理解偏差：重看 + 再做 3 题
                key = (signal.kp_id, "review")
                if key in existing:
                    continue
                existing.add(key)
                created.append(
                    PlanTask(
                        plan_id=plan.id,
                        kp_id=_as_uuid(signal.kp_id),
                        title=f"重做「{signal.kp_name}」错题 3 道",
                        est_minutes=DEFAULT_MINUTES_PER_KP,
                        due_date=due,
                        status="todo",
                        kind="review",
                        reason=f"{signal.reason}；前置都已过关，问题在当前知识点本身",
                        sort_order=next_order,
                    )
                )
                next_order += 1

        if not created:
            return []
        self.db.add_all(created)
        self.db.commit()
        logger.info("plan %s: 插入 %d 条补救任务", plan.id, len(created))
        names = self._names_for(created)
        return [self._task_out(task, names) for task in created]

    def _signals(self, user_id: UUID, course_id: UUID) -> list[AttemptSignal]:
        since = datetime.now() - timedelta(days=7)
        rows = self.db.scalars(
            select(KpAttempt)
            .where(
                KpAttempt.user_id == user_id,
                KpAttempt.course_id == course_id,
                KpAttempt.created_at >= since,
            )
            .order_by(KpAttempt.created_at)
        ).all()

        grouped: dict[UUID, list[KpAttempt]] = {}
        for row in rows:
            grouped.setdefault(row.kp_id, []).append(row)

        names = self._names_for_ids(list(grouped))
        signals = []
        for kp_id, items in grouped.items():
            consecutive = 0
            for item in reversed(items):  # 从最近一次往前数
                if item.is_correct:
                    break
                consecutive += 1
            improved = items[-1].p_mastery > items[0].p_mastery + 0.02
            signals.append(
                AttemptSignal(
                    kp_id=str(kp_id),
                    kp_name=names.get(kp_id, "未知知识点"),
                    p_mastery=items[-1].p_mastery,
                    consecutive_wrong=consecutive,
                    attempts_in_window=len(items),
                    improved_in_window=improved,
                )
            )
        return signals

    # ------------------------------------------------------------------ #
    # 数据访问
    # ------------------------------------------------------------------ #
    def _course_or_404(self, course_id: UUID, user_id: UUID) -> Course:
        course = self.db.get(Course, course_id)
        if course is None or course.owner_id != user_id:
            raise CourseNotFound(f"课程不存在或无权访问：{course_id}")
        return course

    def _load_nodes(self, course_id: UUID, user_id: UUID) -> list[KpNode]:
        kps = self.db.scalars(
            select(KnowledgePoint).where(KnowledgePoint.course_id == course_id)
        ).all()
        mastery = self._mastery_map(user_id, [kp.id for kp in kps])
        return [
            KpNode(
                id=str(kp.id),
                name=kp.name,
                difficulty=kp.difficulty or 3,
                mastery=mastery.get(kp.id, 0.0),
            )
            for kp in kps
        ]

    def _load_edges(self, course_id: UUID) -> list[DepEdge]:
        edges = self.db.scalars(
            select(KPEdge).where(
                KPEdge.course_id == course_id,
                KPEdge.type == "depends_on",
                KPEdge.confidence >= MIN_EDGE_CONFIDENCE,
            )
        ).all()
        return [
            DepEdge(
                source_id=str(edge.source_id),
                target_id=str(edge.target_id),
                confidence=float(edge.confidence),
            )
            for edge in edges
        ]

    def _mastery_map(self, user_id: UUID, kp_ids: list[UUID]) -> dict[UUID, float]:
        if not kp_ids:
            return {}
        rows = self.db.scalars(
            select(UserKPMastery).where(
                UserKPMastery.user_id == user_id,
                UserKPMastery.kp_id.in_([_as_uuid(kp) for kp in kp_ids]),
            )
        ).all()
        return {row.kp_id: float(row.p_mastery) for row in rows}

    def _active_plan(self, user_id: UUID, course_id: UUID | None) -> StudyPlan | None:
        stmt = select(StudyPlan).where(
            StudyPlan.user_id == user_id, StudyPlan.status == "active"
        )
        if course_id is not None:
            stmt = stmt.where(StudyPlan.course_id == course_id)
        return self.db.scalars(
            stmt.order_by(StudyPlan.created_at.desc()).limit(1)
        ).first()

    def _tasks_of(self, plan_id: UUID) -> list[PlanTask]:
        return list(
            self.db.scalars(
                select(PlanTask)
                .where(PlanTask.plan_id == plan_id)
                .order_by(PlanTask.due_date, PlanTask.sort_order)
            ).all()
        )

    def _names_for(self, tasks: list[PlanTask]) -> dict[UUID, str]:
        return self._names_for_ids([task.kp_id for task in tasks if task.kp_id])

    def _names_for_ids(self, kp_ids: list[UUID]) -> dict[UUID, str]:
        ids = sorted({_as_uuid(kp) for kp in kp_ids})
        if not ids:
            return {}
        rows = self.db.scalars(
            select(KnowledgePoint).where(KnowledgePoint.id.in_(ids))
        ).all()
        return {row.id: row.name for row in rows}

    # ------------------------------------------------------------------ #
    # 序列化
    # ------------------------------------------------------------------ #
    def _task_out(self, task: PlanTask, names: dict[UUID, str]) -> PlanTaskOut:
        return PlanTaskOut(
            id=task.id,
            kp_id=task.kp_id,
            kp_name=names.get(task.kp_id) if task.kp_id else None,
            title=task.title,
            est_minutes=task.est_minutes,
            due_date=task.due_date,
            status=task.status,  # type: ignore[arg-type]
            kind=task.kind,
            reason=task.reason,
            sort_order=task.sort_order,
        )

    def _to_out(
        self, plan: StudyPlan, tasks: list[PlanTask], names: dict[UUID, str]
    ) -> PlanOut:
        grouped: dict[date, list[PlanTask]] = {}
        for task in sorted(tasks, key=lambda t: (t.due_date, t.sort_order)):
            grouped.setdefault(task.due_date, []).append(task)

        days = [
            PlanDayOut(
                date=day,
                minutes=sum(task.est_minutes for task in day_tasks),
                tasks=[self._task_out(task, names) for task in day_tasks],
            )
            for day, day_tasks in sorted(grouped.items())
        ]
        progress = summarize(tasks)
        return PlanOut(
            id=plan.id,
            course_id=plan.course_id,
            exam_date=plan.exam_date,
            daily_minutes=plan.daily_minutes,
            status=plan.status,
            message=plan.message,
            total_minutes=plan.total_minutes,
            days=days,
            progress=ProgressOut(**progress),
        )
