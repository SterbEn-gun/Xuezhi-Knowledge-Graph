"""资料解析流水线任务（Stage 1 / Stage 2）。

业务逻辑归后端 A：``app/domains/ingestion/pipeline.py`` 提供::

    def run(db: Session, material: Material, progress: Callable[[str], None]) -> None

``progress`` 会被调用 ``parsing / chunking / extracting / embedding``，
任务负责把状态写回 materials 表（前端进度条读的就是它）。

这里只做四件事：状态机、幂等、分布式锁、失败重试。
"""

from __future__ import annotations

import logging
from uuid import UUID

from .base import session_scope, set_status, task_lock
from .celery_app import celery_app

logger = logging.getLogger(__name__)


def _humanize(exc: Exception) -> str:
    """把异常翻译成用户看得懂的一句话（前端直接展示 stage_error）。"""
    text = str(exc) or exc.__class__.__name__
    lowered = text.lower()
    if "encrypted" in lowered or "password" in lowered:
        return "PDF 已加密，无法解析，请上传未加密的版本"
    if "image" in lowered or "scanned" in lowered:
        return "这看起来是扫描件，请改用拍照 OCR 入口"
    if "timeout" in lowered:
        return "解析超时，文件可能过大，请尝试拆分后上传"
    if "unsupported" in lowered:
        return "暂不支持该文件格式，请上传 PDF / Word / Markdown / TXT"
    return f"解析失败：{text[:200]}"


@celery_app.task(
    bind=True,
    name="tasks.parse_material",
    max_retries=2,
    default_retry_delay=15,
)
def parse_material(self, material_id: str, force: bool = False) -> dict:
    """把一份资料从 queued 推到 ready。

    幂等：已经 ready 且 ``force=False`` 时直接返回；重跑前先清旧 chunks
    由 ``pipeline.run`` 负责（它知道自己的表）。
    """
    from app.db.models.material import Material
    from app.domains.ingestion import pipeline

    mid = UUID(material_id)
    with task_lock(f"material:{mid}:parse") as acquired:
        if not acquired:
            logger.info("material %s 已在解析中，跳过重复任务", mid)
            return {"ok": True, "skipped": "locked"}

        with session_scope() as db:
            material = db.get(Material, mid)
            if material is None:
                logger.warning("material %s 不存在", mid)
                return {"ok": False, "reason": "material_not_found"}
            if material.status == "ready" and not force:
                return {"ok": True, "skipped": "already_ready"}

            def progress(stage: str) -> None:
                set_status(db, material, stage)

            try:
                set_status(db, material, "parsing")
                pipeline.run(db, material, progress=progress)
                set_status(db, material, "ready")
            except Exception as exc:  # noqa: BLE001 - 任务边界，必须兜住
                db.rollback()
                set_status(db, material, "failed", error=_humanize(exc))
                if self.request.retries < self.max_retries:
                    raise self.retry(
                        exc=exc, countdown=15 * (self.request.retries + 1)
                    ) from exc
                logger.exception("material %s 解析最终失败", mid)
                raise

        return {"ok": True, "material_id": material_id}
