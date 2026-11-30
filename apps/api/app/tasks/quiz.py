"""出题任务。

默认出题走同步接口（5 题以内，2 秒能出来）；这个任务用于：
- 一次要 10 题以上（指南 10.2：出题一次最多 10 题，分批生成）；
- 教师端「一键下发」需要给全班预生成。

依赖后端 A 的 ``domains/quiz/generator.py``。
"""

from __future__ import annotations

import logging

from .base import session_scope, task_lock
from .celery_app import celery_app

logger = logging.getLogger(__name__)


@celery_app.task(bind=True, name="tasks.generate_quiz", max_retries=1)
def generate_quiz(self, session_id: str, count: int = 10) -> dict:
    """按 quiz_session 的 config 批量生成题目。

    任务结束时把 ``quiz_sessions`` 的题目补满，前端轮询 session 即可。
    """
    from app.domains.quiz import generator

    with task_lock(f"quiz:{session_id}:generate", ttl=600) as acquired:
        if not acquired:
            return {"ok": True, "skipped": "locked"}

        with session_scope() as db:
            try:
                created = generator.generate_for_session(db, session_id, count=count)
            except Exception as exc:  # noqa: BLE001
                logger.exception("quiz %s 生成失败", session_id)
                if self.request.retries < self.max_retries:
                    raise self.retry(exc=exc, countdown=30) from exc
                raise
        return {"ok": True, "session_id": session_id, "created": created}
