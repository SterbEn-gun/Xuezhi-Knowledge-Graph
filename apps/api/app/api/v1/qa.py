import asyncio
import hmac
import json
import logging
from uuid import uuid4

from fastapi import APIRouter, Header, HTTPException, Depends
from sqlalchemy.orm import Session
from app.db.session import get_db
from app.db.models.business import Answer
from app.core.security import token_user, course_access, signing_key
from fastapi.responses import StreamingResponse

from app.core.config import get_settings
from app.domains.qa.answer import QaService
from app.domains.qa.schemas import AskRequest

router = APIRouter(prefix="/qa", tags=["qa"])
logger = logging.getLogger(__name__)


def fail(status: int, code: str, message: str):
    raise HTTPException(status, detail={"error": {"code": code, "message": message}, "trace_id": str(uuid4())})


@router.post("/ask", response_class=StreamingResponse,
             responses={200: {"content": {"text/event-stream": {}}}})
async def ask(request: AskRequest, authorization: str | None = Header(default=None), db: Session = Depends(get_db)):
    settings = get_settings()
    if not settings.demo_mode:
        signing_key()
        if not authorization or not authorization.startswith('Bearer '):
            fail(401, 'UNAUTHORIZED', '请先登录。')
        user = token_user(authorization[7:], db)
        if str(request.course_id) == "demo-ds":
            fail(422, "INVALID_COURSE", "真实模式需要课程 UUID。")
        course_access(db, request.course_id, user)
    elif str(request.course_id) != "demo-ds":
        fail(404, "COURSE_NOT_FOUND", "离线演示仅支持课程 demo-ds。")
    if settings.demo_mode and request.kp_id is not None:
        fail(422, "KP_FILTER_NOT_READY", "离线样例暂不提供知识点范围过滤。")
    service = QaService(settings)
    if request.kp_id is not None:
        from app.domains.graph.service import point
        kp = point(db, request.kp_id, user)
        if kp.course_id != str(request.course_id):
            fail(404, 'KP_NOT_FOUND', '知识点不属于当前课程。')
        service.allowed_chunk_ids = set(kp.source_chunk_ids)
    try:
        async with asyncio.timeout(settings.qa_timeout_seconds):
            chunks, sources = await service.prepare(request)
    except Exception:
        logger.exception("QA retrieval failed")
        fail(503, "QA_RETRIEVAL_FAILED", "资料检索暂不可用，请检查资料库与向量化服务。")

    async def stream():
        text_parts, source_items = [], []
        try:
            async with asyncio.timeout(settings.qa_timeout_seconds):
                async for event, data in service.events(request, chunks, sources):
                    if event == 'token':
                        text_parts.append(data['text'])
                    elif event == 'citations':
                        source_items = data['sources']
                    elif event == 'done' and not settings.demo_mode:
                        db.add(Answer(id=data['answer_id'], user_id=user.id, course_id=str(request.course_id),
                                      question=request.question, content=''.join(text_parts), citations=source_items))
                        db.commit()
                    yield encode_event(event, data)
        except Exception:
            logger.exception("QA generation failed")
            yield encode_event("error", {"code": "QA_GENERATION_FAILED",
                                          "message": "回答生成失败或超时，请稍后重试。"})

    return StreamingResponse(stream(), media_type="text/event-stream",
                             headers={"Cache-Control": "no-cache", "X-Accel-Buffering": "no"})


def encode_event(event: str, data: dict) -> str:
    return f"event: {event}\ndata: {json.dumps(data, ensure_ascii=False)}\n\n"
