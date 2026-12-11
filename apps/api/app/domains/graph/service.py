import re
import unicodedata
from sqlalchemy import select, literal, func
from app.db.models.business import KnowledgePoint, Edge, Chunk, Material, Mastery
from app.core.security import error, course_access

def canonical(name):
    return ''.join(c for c in unicodedata.normalize('NFKC', name).casefold() if c.isalnum())

def point(db, kp_id, user, write=False):
    kp = db.get(KnowledgePoint, str(kp_id))
    if kp is None or kp.deleted_at:
        error(404, 'KP_NOT_FOUND', '知识点不存在。')
    course_access(db, kp.course_id, user, write)
    return kp

def prerequisites(db, kp, max_depth=5):
    edge = Edge.__table__
    q = select(edge.c.target_id.label('kp_id'), literal(1).label('depth')).where(
        edge.c.source_id == kp.id, edge.c.course_id == kp.course_id, edge.c.type == 'depends_on',
        edge.c.confidence >= 0.5, edge.c.deleted_at.is_(None)).cte('prereq', recursive=True)
    q = q.union_all(select(edge.c.target_id, q.c.depth+1).join(q, edge.c.source_id == q.c.kp_id).where(
        edge.c.course_id == kp.course_id, edge.c.type == 'depends_on', edge.c.confidence >= 0.5,
        edge.c.deleted_at.is_(None), q.c.depth < max_depth))
    return db.execute(select(KnowledgePoint, func.min(q.c.depth)).join(q, KnowledgePoint.id == q.c.kp_id).where(
        KnowledgePoint.deleted_at.is_(None), KnowledgePoint.id != kp.id,
        KnowledgePoint.course_id == kp.course_id).group_by(KnowledgePoint.id).order_by(func.min(q.c.depth), KnowledgePoint.id)).all()

def add_edge(db, kp, data):
    target = db.get(KnowledgePoint, str(data.target_id))
    if target is None or target.deleted_at or target.course_id != kp.course_id:
        error(422, 'INVALID_TARGET', '关系两端必须属于同一课程。')
    if target.id == kp.id:
        error(422, 'SELF_EDGE', '不允许自身关系。')
    if data.type in ('depends_on', 'contains'):
        edges = db.scalars(select(Edge).where(Edge.course_id == kp.course_id, Edge.type == data.type, Edge.deleted_at.is_(None))).all()
        adjacency = {}
        for e in edges:
            adjacency.setdefault(e.source_id, []).append(e.target_id)
        todo, seen = [target.id], set()
        while todo:
            node = todo.pop()
            if node == kp.id:
                error(409, 'GRAPH_CYCLE', '该关系会形成循环。')
            if node not in seen:
                seen.add(node)
                todo.extend(adjacency.get(node, []))
    existing = db.scalar(select(Edge).where(Edge.source_id == kp.id, Edge.target_id == target.id, Edge.type == data.type))
    if existing:
        existing.deleted_at = None
        existing.confidence = data.confidence
        existing.source = 'manual'
        return existing
    edge = Edge(course_id=kp.course_id, source_id=kp.id, target_id=target.id, type=data.type,
                confidence=data.confidence, source='manual')
    db.add(edge)
    db.flush()
    return edge

def validate_sources(db, course_id, ids):
    ids = {str(i) for i in ids}
    found = set(db.scalars(select(Chunk.id).join(Material, Chunk.material_id == Material.id).where(
        Chunk.id.in_(ids), Material.course_id == course_id, Chunk.deleted_at.is_(None), Material.deleted_at.is_(None))))
    if ids != found:
        error(422, 'INVALID_SOURCE', '知识点出处必须来自当前课程的有效资料。')
