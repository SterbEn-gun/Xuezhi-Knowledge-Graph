"""周报任务（Stage 7）。

前端 POST /reports/weekly 拿 202 + report_id，然后轮询这个任务的结果。
依赖后端 A 的 ``domains/report/builder.py``::

    def build(db: Session, report_id: UUID) -> None

生成 Markdown 与统计 JSON，落库后由 ``GET /reports/{id}`` 读取。
"""

from __future__ import annotations

import logging
from uuid import UUID

from .base import session_scope, task_lock
from .celery_app import celery_app

logger = logging.getLogger(__name__)


@celery_app.task(bind=True, name="tasks.weekly_report", max_retries=1)
def weekly_report(self, report_id: str) -> dict:
    from app.domains.report import builder

    rid = UUID(report_id)
    with task_lock(f"report:{rid}", ttl=600) as acquired:
        if not acquired:
            return {"ok": True, "skipped": "locked"}

        with session_scope() as db:
            try:
                builder.build(db, rid)
            except Exception as exc:  # noqa: BLE001
                logger.exception("report %s 生成失败", rid)
                if self.request.retries < self.max_retries:
                    raise self.retry(exc=exc, countdown=30) from exc
                raise
        return {"ok": True, "report_id": report_id}
