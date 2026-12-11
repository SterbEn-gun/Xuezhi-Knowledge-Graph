from app.api.v1.responses import UserOut, TokenOut, CourseOut, Page, KpOut, GraphOut, KpDetail, EdgeOut, PrerequisitesOut
from app.api.v1.schemas import CoursePatch
import secrets
from uuid import UUID
from fastapi import APIRouter, Depends, Query
from sqlalchemy import select, func
from sqlalchemy.orm import Session
from app.db.session import get_db
from app.db.models.business import (User, Course, KnowledgePoint, Edge, Mastery, MasteryLog,
                                   ClassRoom, ClassMember, Answer, Feedback, Chunk, Material, now)
from app.core.security import (current_user, course_access, error, password_hash,
                               password_matches, tokens, token_user, signing_key)
from app.api.v1.schemas import (Register, Login, Refresh, CourseInput, KpInput, KpPatch,
                                EdgeInput, ClassInput, JoinClass, FeedbackInput)
from app.domains.graph.service import point, canonical, add_edge, prerequisites, validate_sources

router = APIRouter()
DB = Depends(get_db)
USER = Depends(current_user)

def public(obj):
    return {c.name: getattr(obj, c.name) for c in obj.__table__.columns
            if c.name not in ('password_hash', 'storage_key')}

@router.post('/auth/register', status_code=201, response_model=UserOut, tags=['auth'])
def register(data: Register, db: Session = DB):
    signing_key()
    if db.scalar(select(User.id).where(User.email == data.email)):
        error(409, 'EMAIL_EXISTS', '邮箱已注册。')
    user = User(email=data.email, password_hash=password_hash(data.password), nickname=data.nickname)
    db.add(user)
    db.flush()
    return public(user)

@router.post('/auth/login', response_model=TokenOut, tags=['auth'])
def login(data: Login, db: Session = DB):
    user = db.scalar(select(User).where(User.email == data.email.casefold(), User.deleted_at.is_(None)))
    valid = password_matches(data.password, user.password_hash if user else password_hash('dummy-password'))
    if not user or not valid:
        error(401, 'INVALID_CREDENTIALS', '账号或密码错误。')
    return tokens(user)

@router.post('/auth/refresh', response_model=TokenOut, tags=['auth'])
def refresh(data: Refresh, db: Session = DB):
    return tokens(token_user(data.refresh_token, db, 'refresh'))

@router.get('/auth/me', response_model=UserOut, tags=['auth'])
def me(user: User = USER):
    return public(user)

@router.post('/courses', response_model=CourseOut, status_code=201, tags=['courses'])
def create_course(data: CourseInput, db: Session = DB, user: User = USER):
    course = Course(owner_id=user.id, **data.model_dump())
    db.add(course)
    db.flush()
    return public(course)

@router.get('/courses', response_model=Page[CourseOut], tags=['courses'])
def courses(page: int = Query(1, ge=1), size: int = Query(20, ge=1, le=100), db: Session = DB, user: User = USER):
    joined = select(ClassRoom.course_id).join(ClassMember, ClassMember.class_id == ClassRoom.id).where(
        ClassMember.student_id == user.id, ClassMember.deleted_at.is_(None), ClassRoom.deleted_at.is_(None))
    condition = (Course.deleted_at.is_(None), (Course.owner_id == user.id) | Course.id.in_(joined))
    total = db.scalar(select(func.count()).select_from(Course).where(*condition))
    rows = db.scalars(select(Course).where(*condition).order_by(Course.created_at, Course.id).offset((page-1)*size).limit(size))
    return {'items': [public(row) for row in rows], 'total': total, 'page': page, 'size': size}

@router.get('/courses/{course_id}', response_model=CourseOut, tags=['courses'])
def course(course_id: UUID, db: Session = DB, user: User = USER):
    return public(course_access(db, course_id, user))

@router.patch('/courses/{course_id}', response_model=CourseOut, tags=['courses'])
def update_course(course_id: UUID, data: CoursePatch, db: Session = DB, user: User = USER):
    row = course_access(db, course_id, user, True)
    values = data.model_dump(exclude_unset=True)
    if any(v is None for v in values.values()):
        error(422, 'INVALID_PATCH', '修改值不能为 null。')
    for key, value in values.items():
        setattr(row, key, value)
    return public(row)

@router.delete('/courses/{course_id}', status_code=204, tags=['courses'])
def delete_course(course_id: UUID, db: Session = DB, user: User = USER):
    course_access(db, course_id, user, True).deleted_at = now()

@router.post('/courses/{course_id}/kps', response_model=KpOut, status_code=201, tags=['graph'])
def create_kp(course_id: UUID, data: KpInput, db: Session = DB, user: User = USER):
    course_access(db, course_id, user, True)
    name = canonical(data.name)
    if not name:
        error(422, 'INVALID_NAME', '知识点名称需要包含文字或数字。')
    validate_sources(db, str(course_id), data.source_chunk_ids)
    if db.scalar(select(KnowledgePoint.id).where(KnowledgePoint.course_id == str(course_id), KnowledgePoint.canonical_name == name)):
        error(409, 'KP_EXISTS', '该课程中已有同名知识点。')
    kp = KnowledgePoint(course_id=str(course_id), **data.model_dump(exclude={'source_chunk_ids'}),
                        canonical_name=name, source_chunk_ids=[str(i) for i in data.source_chunk_ids])
    db.add(kp)
    db.flush()
    return public(kp)

@router.get('/courses/{course_id}/graph', response_model=GraphOut, tags=['graph'])
def graph(course_id: UUID, db: Session = DB, user: User = USER):
    course_access(db, course_id, user)
    nodes = db.scalars(select(KnowledgePoint).where(KnowledgePoint.course_id == str(course_id), KnowledgePoint.deleted_at.is_(None))).all()
    ids = [n.id for n in nodes]
    mastery = {m.kp_id: m.p_mastery for m in db.scalars(select(Mastery).where(Mastery.user_id == user.id, Mastery.kp_id.in_(ids)))}
    edges = db.scalars(select(Edge).where(Edge.course_id == str(course_id), Edge.deleted_at.is_(None),
                                        Edge.confidence >= 0.5, Edge.source_id.in_(ids), Edge.target_id.in_(ids)))
    return {'nodes': [{**public(n), 'p_mastery': mastery.get(n.id)} for n in nodes], 'edges': [public(e) for e in edges]}

@router.get('/kps/{kp_id}', response_model=KpDetail, tags=['graph'])
def kp_detail(kp_id: UUID, db: Session = DB, user: User = USER):
    kp = point(db, kp_id, user)
    chunks = db.scalars(select(Chunk).join(Material, Chunk.material_id == Material.id).where(
        Chunk.id.in_(kp.source_chunk_ids), Chunk.deleted_at.is_(None), Material.deleted_at.is_(None), Material.course_id == kp.course_id))
    mastery = db.scalar(select(Mastery).where(Mastery.user_id == user.id, Mastery.kp_id == kp.id))
    return {**public(kp), 'sources': [public(c) for c in chunks], 'p_mastery': mastery.p_mastery if mastery else None}

@router.patch('/kps/{kp_id}', response_model=KpOut, tags=['graph'])
def patch_kp(kp_id: UUID, data: KpPatch, db: Session = DB, user: User = USER):
    kp = point(db, kp_id, user, True)
    values = data.model_dump(exclude_unset=True)
    if any(v is None for v in values.values()):
        error(422, 'INVALID_PATCH', '修改值不能为 null。')
    if 'name' in values:
        kp.aliases = sorted(set(kp.aliases or []) | {kp.name})
        normalized = canonical(values['name'])
        if not normalized:
            error(422, 'INVALID_NAME', '名称无效。')
        if db.scalar(select(KnowledgePoint.id).where(KnowledgePoint.course_id == kp.course_id,
                KnowledgePoint.canonical_name == normalized, KnowledgePoint.id != kp.id)):
            error(409, 'KP_EXISTS', '同名知识点已存在。')
        kp.canonical_name = normalized
    for key, value in values.items():
        setattr(kp, key, value)
    kp.source = 'manual'
    return public(kp)

@router.delete('/kps/{kp_id}', status_code=204, tags=['graph'])
def delete_kp(kp_id: UUID, db: Session = DB, user: User = USER):
    kp = point(db, kp_id, user, True)
    kp.deleted_at = now()
    for edge in db.scalars(select(Edge).where((Edge.source_id == kp.id) | (Edge.target_id == kp.id))):
        edge.deleted_at = now()

@router.post('/kps/{kp_id}/edges', response_model=EdgeOut, status_code=201, tags=['graph'])
def edge(kp_id: UUID, data: EdgeInput, db: Session = DB, user: User = USER):
    return public(add_edge(db, point(db, kp_id, user, True), data))

@router.delete('/kp-edges/{edge_id}', status_code=204, tags=['graph'])
def delete_edge(edge_id: UUID, db: Session = DB, user: User = USER):
    edge = db.get(Edge, str(edge_id))
    if edge is None or edge.deleted_at:
        error(404, 'EDGE_NOT_FOUND', '关系不存在。')
    course_access(db, edge.course_id, user, True)
    edge.deleted_at = now()
    edge.source = 'manual'

@router.get('/kps/{kp_id}/prerequisites', response_model=PrerequisitesOut, tags=['graph'])
def prereq(kp_id: UUID, db: Session = DB, user: User = USER):
    kp = point(db, kp_id, user)
    rows = prerequisites(db, kp)
    mastery = {m.kp_id: m.p_mastery for m in db.scalars(select(Mastery).where(Mastery.user_id == user.id))}
    return {'items': [{**public(node), 'depth': depth, 'p_mastery': mastery.get(node.id),
                       'is_gap': mastery.get(node.id, 0.3) < 0.45} for node, depth in rows]}

@router.get('/courses/{course_id}/mastery', tags=['mastery'])
def mastery(course_id: UUID, db: Session = DB, user: User = USER):
    course_access(db, course_id, user)
    rows = db.execute(select(KnowledgePoint.id, Mastery.p_mastery).outerjoin(Mastery,
        (Mastery.kp_id == KnowledgePoint.id) & (Mastery.user_id == user.id)).where(
        KnowledgePoint.course_id == str(course_id), KnowledgePoint.deleted_at.is_(None)))
    return {'items': [{'kp_id': kp, 'p_mastery': score, 'status': 'unlearned' if score is None else
                      'weak' if score < 0.45 else 'learning' if score < 0.8 else 'mastered'} for kp, score in rows]}

@router.get('/courses/{course_id}/mastery/history', tags=['mastery'])
def mastery_history(course_id: UUID, kp_id: UUID, db: Session = DB, user: User = USER):
    course_access(db, course_id, user)
    kp = point(db, kp_id, user)
    if kp.course_id != str(course_id):
        error(404, 'KP_NOT_FOUND', '知识点不存在。')
    return {'items': [public(m) for m in db.scalars(select(MasteryLog).where(
        MasteryLog.kp_id == str(kp_id), MasteryLog.user_id == user.id).order_by(MasteryLog.created_at).limit(500))]}

def teacher(user):
    if user.role != 'teacher':
        error(403, 'TEACHER_REQUIRED', '仅教师可操作。')

@router.post('/teacher/classes', status_code=201, tags=['teacher'])
def create_class(data: ClassInput, db: Session = DB, user: User = USER):
    teacher(user)
    course_access(db, data.course_id, user, True)
    room = ClassRoom(teacher_id=user.id, course_id=str(data.course_id), name=data.name, join_code=secrets.token_urlsafe(12))
    db.add(room)
    db.flush()
    return public(room)

@router.get('/teacher/classes', tags=['teacher'])
def classes(db: Session = DB, user: User = USER):
    teacher(user)
    return {'items': [public(c) for c in db.scalars(select(ClassRoom).where(ClassRoom.teacher_id == user.id, ClassRoom.deleted_at.is_(None)))]}

@router.post('/classes/join', tags=['teacher'])
def join_class(data: JoinClass, db: Session = DB, user: User = USER):
    if user.role != 'student':
        error(403, 'STUDENT_REQUIRED', '仅学生可加入班级。')
    room = db.scalar(select(ClassRoom).join(Course, Course.id == ClassRoom.course_id).where(
        ClassRoom.join_code == data.join_code, ClassRoom.deleted_at.is_(None), Course.deleted_at.is_(None)))
    if room is None:
        error(404, 'CLASS_NOT_FOUND', '班级不存在。')
    existing = db.scalar(select(ClassMember).where(ClassMember.class_id == room.id, ClassMember.student_id == user.id))
    if existing is None:
        db.add(ClassMember(class_id=room.id, student_id=user.id))
    else:
        existing.deleted_at = None
    return {'class_id': room.id}

@router.get('/teacher/classes/{class_id}/overview', tags=['teacher'])
def overview(class_id: UUID, db: Session = DB, user: User = USER):
    teacher(user)
    room = db.get(ClassRoom, str(class_id))
    if room is None or room.deleted_at or room.teacher_id != user.id:
        error(404, 'CLASS_NOT_FOUND', '班级不存在。')
    rows = db.execute(select(KnowledgePoint.id, KnowledgePoint.name, func.avg(Mastery.p_mastery)).join(
        Mastery, Mastery.kp_id == KnowledgePoint.id).join(ClassMember, ClassMember.student_id == Mastery.user_id).where(
        KnowledgePoint.course_id == room.course_id, KnowledgePoint.deleted_at.is_(None), ClassMember.class_id == room.id,
        ClassMember.deleted_at.is_(None)).group_by(KnowledgePoint.id, KnowledgePoint.name).order_by(func.avg(Mastery.p_mastery)).limit(10))
    return {'class_id': room.id, 'student_count': db.scalar(select(func.count()).select_from(ClassMember).where(
        ClassMember.class_id == room.id, ClassMember.deleted_at.is_(None))),
        'weak_points': [{'kp_id': kp, 'name': name, 'p_mastery': score} for kp, name, score in rows],
        'score_distribution': [], 'score_distribution_ready': False}

@router.post('/qa/feedback', tags=['qa'])
def feedback(data: FeedbackInput, db: Session = DB, user: User = USER):
    answer = db.get(Answer, str(data.answer_id))
    if answer is None or answer.user_id != user.id:
        error(404, 'ANSWER_NOT_FOUND', '回答不存在。')
    course_access(db, answer.course_id, user)
    row = db.scalar(select(Feedback).where(Feedback.answer_id == answer.id, Feedback.user_id == user.id))
    if row is None:
        row = Feedback(answer_id=answer.id, user_id=user.id)
        db.add(row)
    row.helpful, row.comment = data.helpful, data.comment
    db.flush()
    return public(row)
