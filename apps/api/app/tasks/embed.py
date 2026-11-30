"""向量化任务。

平时向量化跟着 ``parse_material`` 一起跑；这个任务只用于「换了 embedding
模型后重建索引」——指南 4.3 特别强调过：换模型 = 重建 collection。
"""

from __future__ import annotations

import logging
from uuid import UUID

from .base import session_scope, set_status, task_lock
from .celery_app import celery_app

logger = logging.getLogger(__name__)


@celery_app.task(bind=True, name="tasks.embed_material", max_retries=2)
def embed_material(self, material_id: str, force: bool = True) -> dict:
    """只重跑向量化，不重新解析。

    依赖后端 A 提供 ``pipeline.embed_only(db, material)``；如果暂时没有，
    这里退化成整条流水线重跑（``pipeline.run``）。
    """
    from app.db.models.material import Material
    from app.domains.ingestion import pipeline

    mid = UUID(material_id)
    with task_lock(f"material:{mid}:embed") as acquired:
        if not acquired:
            return {"ok": True, "skipped": "locked"}

        with session_scope() as db:
            material = db.get(Material, mid)
            if material is None:
                return {"ok": False, "reason": "material_not_found"}

            try:
                set_status(db, material, "embedding")
                embed_only = getattr(pipeline, "embed_only", None)
                if embed_only is not None:
                    embed_only(db, material, force=force)
                else:
                    pipeline.run(db, material, progress=lambda _stage: None)
                set_status(db, material, "ready")
            except Exception as exc:  # noqa: BLE001
                db.rollback()
                set_status(db, material, "failed", error=f"向量化失败：{str(exc)[:200]}")
                if self.request.retries < self.max_retries:
                    raise self.retry(exc=exc, countdown=20) from exc
                raise

        return {"ok": True, "material_id": material_id}
