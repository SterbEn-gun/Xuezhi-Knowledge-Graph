"""供资料处理任务调用，按名称或同义词精确匹配，并在事务内合并图谱。

大模型抽取与语义候选匹配由资料解析或 AI 模块负责。
本函数接收已抽取的数据，本身不调用模型。
"""
from sqlalchemy import select
from app.db.models.business import Course, KnowledgePoint, Edge
from app.domains.graph.service import canonical, validate_sources, add_edge
from app.api.v1.schemas import KpInput, EdgeInput
from app.core.security import error

def merge_graph(db, course_id, extracted_points, extracted_edges):
    course_id = str(course_id)
    course = db.scalar(select(Course).where(Course.id == course_id).with_for_update())
    if course is None or course.deleted_at:
        error(404, 'COURSE_NOT_FOUND', '课程不存在。')
    rows = db.scalars(select(KnowledgePoint).where(KnowledgePoint.course_id == course_id)).all()
    index = {}
    for kp in rows:
        for name in [kp.name, *kp.aliases]:
            index[canonical(name)] = kp
    mapping, created = {}, 0
    # 使用保存点，避免关系或出处无效时留下只合并了一部分的图谱。
    with db.begin_nested():
        for raw in extracted_points:
            data = KpInput.model_validate(raw)
            name = canonical(data.name)
            if not name:
                error(422, 'INVALID_NAME', '抽取的知识点名称无效。')
            validate_sources(db, course_id, data.source_chunk_ids)
            candidates = {index[n].id: index[n] for n in [canonical(v) for v in [data.name, *data.aliases]] if n in index}
            if len(candidates) > 1:
                error(409, 'AMBIGUOUS_ALIAS', '同义名指向多个知识点，需要人工确认。')
            kp = next(iter(candidates.values()), None)
            if kp is not None and kp.deleted_at:
                continue  # 保留人工删除记录，不自动恢复该知识点。
            if kp is None:
                kp = KnowledgePoint(course_id=course_id, canonical_name=name, name=data.name,
                                    summary=data.summary, difficulty=data.difficulty, source='llm', aliases=[], source_chunk_ids=[])
                db.add(kp)
                db.flush()
                created += 1
            kp.aliases = sorted(set(kp.aliases or []) | set(data.aliases) | ({data.name} if kp.name != data.name else set()))
            kp.source_chunk_ids = sorted(set(kp.source_chunk_ids or []) | {str(i) for i in data.source_chunk_ids})
            if kp.source != 'manual':
                kp.summary = data.summary
                kp.difficulty = max(kp.difficulty, data.difficulty)
            for label in [data.name, *data.aliases]:
                index[canonical(label)] = kp
                mapping[label] = kp
        for raw in extracted_edges:
            source, target = mapping.get(raw['source']), mapping.get(raw['target'])
            if source is None or target is None:
                error(422, 'UNKNOWN_EDGE_POINT', '关系必须引用本次抽取的有效知识点。')
            data = EdgeInput(target_id=target.id, type=raw['type'], confidence=raw.get('confidence', 1))
            old = db.scalar(select(Edge).where(Edge.source_id == source.id, Edge.target_id == target.id, Edge.type == data.type))
            if old and old.source == 'manual':
                continue
            confidence = max(old.confidence if old else 0, data.confidence)
            edge = add_edge(db, source, data)
            edge.source, edge.confidence = 'llm', confidence
        db.flush()
    return {'created_points': created, 'matched_points': len({p.id for p in mapping.values()})-created}
