"""将 feat/plan-worker-deploy 的纯算法接入业务分支的三条计划路由。

generate / active 的课程权限和重点范围由 delegated.py 先校验。只给出任务 ID
的 PATCH 还要在这里检查归属和当前课程权限。事务由 get_db 统一提交。
"""
from dataclasses import asdict
from datetime import date

from sqlalchemy import and_, select, update
from sqlalchemy.orm import Session

from app.core.security import course_access, error
from app.db.models.business import Edge, KnowledgePoint, Mastery, User
from app.domains.plan import DepEdge, KpNode, build_plan
from app.domains.plan.constants import MIN_EDGE_CONFIDENCE
from app.domains.plan.models import PlanTask, StudyPlan
from app.domains.plan.scheduler import summarize
from app.services.integrations import handlers


def _task_out(task: PlanTask):
    return {
        "id": task.id, "kp_id": task.kp_id, "title": task.title,
        "est_minutes": task.est_minutes, "due_date": task.due_date.isoformat(),
        "kind": task.kind, "reason": task.reason, "status": task.status,
        "sort_order": task.sort_order,
    }


def _plan_out(plan: StudyPlan, tasks: list[PlanTask]):
    return {
        "id": plan.id, "course_id": plan.course_id, "exam_date": plan.exam_date.isoformat(),
        "daily_minutes": plan.daily_minutes, "message": plan.message,
        "total_minutes": sum(task.est_minutes for task in tasks),
        "progress": summarize(tasks), "tasks": [_task_out(task) for task in tasks],
    }


def _active_filter(user_id, course_id):
    return and_(StudyPlan.user_id == user_id, StudyPlan.course_id == course_id,
                StudyPlan.status == "active", StudyPlan.deleted_at.is_(None))


def generate(db: Session, user: User, payload: dict):
    cid = payload["course_id"]
    exam = date.fromisoformat(payload["exam_date"])
    today = date.today()
    if exam <= today:
        error(422, "EXAM_DATE_INVALID", "请选择今天之后的考试日期。")

    focus = set(payload["focus_kp_ids"])
    points = db.execute(
        select(KnowledgePoint, Mastery.p_mastery)
        .outerjoin(Mastery, and_(
            Mastery.kp_id == KnowledgePoint.id, Mastery.user_id == user.id,
            Mastery.deleted_at.is_(None),
        ))
        .where(KnowledgePoint.course_id == cid, KnowledgePoint.deleted_at.is_(None))
    )
    nodes = []
    for kp, score in points:
        nodes.append(KpNode(
            id=kp.id, name=kp.name, difficulty=kp.difficulty,
            mastery=score if score is not None else 0.3, rated=score is not None,
            exam_weight=float(kp.id in focus),
        ))
    if not nodes:
        error(422, "PLAN_NO_KPS", "这门课程还没有知识点，请先在知识图谱中添加。")
    ids = {n.id for n in nodes}
    edges = [
        DepEdge(edge.source_id, edge.target_id, edge.confidence)
        for edge in db.scalars(select(Edge).where(
            Edge.course_id == cid, Edge.deleted_at.is_(None),
            Edge.type == "depends_on", Edge.confidence >= MIN_EDGE_CONFIDENCE,
        ))
        if edge.source_id in ids and edge.target_id in ids
    ]
    result = build_plan(nodes, edges, today=today, exam_date=exam,
                        daily_minutes=payload["daily_minutes"], focus_kp_ids=sorted(focus))
    if not result.tasks:
        error(422, "PLAN_NO_TASKS", result.message)

    # 只有新计划可生成时，才归档同一学生在该课程的旧计划。
    db.execute(update(StudyPlan).where(_active_filter(user.id, cid)).values(status="archived"))
    plan = StudyPlan(course_id=cid, user_id=user.id, exam_date=exam,
                     daily_minutes=payload["daily_minutes"], message=result.message)
    db.add(plan)
    db.flush()
    tasks = [PlanTask(plan_id=plan.id, **asdict(draft)) for draft in result.tasks]
    db.add_all(tasks)
    db.flush()
    return _plan_out(plan, tasks)


def active(db: Session, user: User, payload: dict):
    plan = db.scalar(select(StudyPlan).where(_active_filter(user.id, payload["course_id"])))
    if plan is None:
        return None
    tasks = db.scalars(select(PlanTask).where(
        PlanTask.plan_id == plan.id, PlanTask.deleted_at.is_(None),
    ).order_by(PlanTask.sort_order))
    return _plan_out(plan, list(tasks))


def update_task(db: Session, user: User, payload: dict):
    row = db.execute(
        select(PlanTask, StudyPlan.course_id).join(StudyPlan, PlanTask.plan_id == StudyPlan.id)
        .where(PlanTask.id == payload["task_id"], PlanTask.deleted_at.is_(None),
               StudyPlan.user_id == user.id, StudyPlan.status == "active",
               StudyPlan.deleted_at.is_(None)).with_for_update()
    ).one_or_none()
    if row is None:
        error(404, "PLAN_TASK_NOT_FOUND", "任务不存在或计划已更新，请刷新后重试。")
    task, course_id = row
    course_access(db, course_id, user)
    task.status = payload["status"]
    db.flush()
    return _task_out(task)


def register_plan_handlers():
    handlers.update({
        "plans.generate": generate, "plans.active": active, "plans.update_task": update_task,
    })
