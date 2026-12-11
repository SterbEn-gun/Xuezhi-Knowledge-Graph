"""计划、练习和任务模块的 HTTP 接口契约，具体算法由对应负责人实现。"""
from uuid import UUID
from fastapi import APIRouter, Depends
from sqlalchemy.orm import Session
from app.api.v1.schemas import PlanInput, TaskPatch, QuizInput, Submission, ReportInput
from app.db.models.business import User, ClassRoom, KnowledgePoint
from sqlalchemy import select
from app.db.session import get_db
from app.core.security import current_user, course_access, error
from app.services.integrations import dispatch

router = APIRouter(tags=['integrations'])
DB, USER = Depends(get_db), Depends(current_user)

def validate_kps(db, course_id, ids):
    ids = {str(i) for i in ids}
    found = set(db.scalars(select(KnowledgePoint.id).where(KnowledgePoint.id.in_(ids),
        KnowledgePoint.course_id == str(course_id), KnowledgePoint.deleted_at.is_(None))))
    if found != ids:
        error(422, 'INVALID_KP_SCOPE', '知识点必须属于当前课程。')

@router.post('/plans/generate')
def generate_plan(data: PlanInput, db: Session = DB, user: User = USER):
    course_access(db, data.course_id, user)
    validate_kps(db, data.course_id, data.focus_kp_ids)
    return dispatch('plans.generate', db, user, data.model_dump(mode='json'))

@router.get('/plans/active')
def active_plan(course_id: UUID, db: Session = DB, user: User = USER):
    course_access(db, course_id, user)
    return dispatch('plans.active', db, user, {'course_id': str(course_id)})

@router.patch('/plan-tasks/{task_id}')
def update_task(task_id: UUID, data: TaskPatch, db: Session = DB, user: User = USER):
    # 适配器必须校验任务归属；仅有任务 ID 时，路由无法在缺少计划模块
    # 数据模型的情况下判断用户是否有权操作该任务。
    return dispatch('plans.update_task', db, user, {'task_id': str(task_id), **data.model_dump()})

@router.post('/quiz/generate', status_code=202)
def generate_quiz(data: QuizInput, db: Session = DB, user: User = USER):
    course_access(db, data.course_id, user)
    validate_kps(db, data.course_id, data.kp_ids)
    return dispatch('quiz.generate', db, user, data.model_dump(mode='json'))

@router.get('/quiz/{session_id}')
def quiz(session_id: UUID, db: Session = DB, user: User = USER):
    return dispatch('quiz.get', db, user, {'session_id': str(session_id)})

@router.post('/quiz/{session_id}/submit')
def submit_quiz(session_id: UUID, data: Submission, db: Session = DB, user: User = USER):
    if len({a.item_id for a in data.answers}) != len(data.answers):
        error(422, 'DUPLICATE_ITEM', '同一道题不能重复提交。')
    return dispatch('quiz.submit', db, user, {'session_id': str(session_id), **data.model_dump(mode='json')})

@router.get('/quiz/{session_id}/result')
def result(session_id: UUID, db: Session = DB, user: User = USER):
    return dispatch('quiz.result', db, user, {'session_id': str(session_id)})

@router.post('/teacher/classes/{class_id}/assignments', status_code=202)
def assignment(class_id: UUID, data: QuizInput, db: Session = DB, user: User = USER):
    room = db.get(ClassRoom, str(class_id))
    if user.role != 'teacher' or room is None or room.deleted_at or room.teacher_id != user.id:
        error(404, 'CLASS_NOT_FOUND', '班级不存在。')
    if room.course_id != str(data.course_id):
        error(422, 'COURSE_MISMATCH', '作业课程必须与班级课程一致。')
    course_access(db, data.course_id, user, True)
    validate_kps(db, data.course_id, data.kp_ids)
    return dispatch('teacher.assign', db, user, {'class_id': room.id, **data.model_dump(mode='json')})

@router.post('/reports/weekly', status_code=202)
def weekly(data: ReportInput, db: Session = DB, user: User = USER):
    course_access(db, data.course_id, user)
    return dispatch('reports.weekly', db, user, data.model_dump(mode='json'))

@router.get('/reports/{report_id}')
def report(report_id: UUID, db: Session = DB, user: User = USER):
    return dispatch('reports.get', db, user, {'report_id': str(report_id)})
