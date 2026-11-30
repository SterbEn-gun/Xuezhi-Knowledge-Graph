"""Celery 应用与队列配置。

队列按「贵不贵、久不久」切，而不是按业务切：

- ``parse``   解析 / 切块 / 向量化（CPU 重、耗时长）
- ``ai``      LLM 相关（等 token，占并发但不占 CPU）
- ``report``  周报、导出（低频、可排队）
- ``default`` 轻量任务（计划重建、过期清理）
"""

from __future__ import annotations

from celery import Celery
from celery.schedules import crontab

from app.core.config import settings

celery_app = Celery("xuezhi")

celery_app.conf.update(
    broker_url=settings.REDIS_URL,
    result_backend=settings.REDIS_URL,
    task_serializer="json",
    result_serializer="json",
    accept_content=["json"],
    timezone="Asia/Shanghai",
    enable_utc=False,
    # 任务被 worker 领走再崩，消息不丢
    task_acks_late=True,
    worker_prefetch_multiplier=1,
    task_track_started=True,
    # 单任务超过 15 分钟基本是出问题了，别让它占着 worker
    task_soft_time_limit=13 * 60,
    task_time_limit=15 * 60,
    result_expires=24 * 3600,
    broker_connection_retry_on_startup=True,
    task_default_queue="default",
    task_routes={
        "tasks.parse_material": {"queue": "parse"},
        "tasks.embed_material": {"queue": "parse"},
        "tasks.generate_quiz": {"queue": "ai"},
        "tasks.weekly_report": {"queue": "report"},
        "tasks.rebuild_plan": {"queue": "default"},
        "tasks.refresh_plan_after_quiz": {"queue": "default"},
        "tasks.sweep_overdue": {"queue": "default"},
    },
    beat_schedule={
        # 每天 00:10 收掉过期计划，避免「考试都过了还挂着 active」
        "sweep-overdue-plans": {
            "task": "tasks.sweep_overdue",
            "schedule": crontab(hour=0, minute=10),
        },
    },
)


@celery_app.on_after_finalize.connect
def _log_routes(**_: object) -> None:  # pragma: no cover - 启动日志，方便排查
    import logging

    logging.getLogger(__name__).info("celery queues: %s", celery_app.conf.task_routes)


# 显式 import 保证 worker 能发现任务（celery autodiscover 只认 tasks.py）
from . import embed, parse, plan, quiz, report  # noqa: E402,F401
