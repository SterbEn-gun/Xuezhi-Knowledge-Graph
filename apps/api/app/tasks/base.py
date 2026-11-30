"""任务基座：会话作用域、分布式锁、状态回写。

每个任务都遵循同一个形状：

1. 拿锁（同一份资料被点两次 / 重试时不会并发跑）；
2. ``with session_scope() as db``；
3. 推进状态 → 调领域函数 → 结束前落库；
4. 失败写 ``stage_error``，可重试的抛 ``self.retry``。
"""

from __future__ import annotations

import logging
import uuid
from contextlib import contextmanager
from typing import Iterator

import redis
from sqlalchemy.orm import Session

from app.core.config import settings
from app.db.session import SessionLocal

logger = logging.getLogger(__name__)

_redis: redis.Redis | None = None


def _client() -> redis.Redis:
    global _redis
    if _redis is None:
        _redis = redis.Redis.from_url(settings.REDIS_URL, decode_responses=True)
    return _redis


@contextmanager
def session_scope() -> Iterator[Session]:
    db = SessionLocal()
    try:
        yield db
        db.commit()
    except Exception:
        db.rollback()
        raise
    finally:
        db.close()


@contextmanager
def task_lock(name: str, ttl: int = 900) -> Iterator[bool]:
    """返回是否拿到锁；拿不到就让任务安静地退出（下一次触发会重排）。"""
    key = f"lock:{name}"
    token = uuid.uuid4().hex
    acquired = bool(_client().set(key, token, nx=True, ex=ttl))
    try:
        yield acquired
    finally:
        if acquired and _client().get(key) == token:
            _client().delete(key)


def set_status(db: Session, obj: object, status: str, *, error: str | None = None) -> None:
    """统一的状态回写：materials.status / stage_error。

    用 setattr 而不是写死字段，是为了同一套代码也能给别的长任务表复用。
    """
    setattr(obj, "status", status)
    if hasattr(obj, "stage_error"):
        setattr(obj, "stage_error", error)
    db.add(obj)
    db.commit()
    logger.info("status -> %s (%s)", status, getattr(obj, "id", "?"))
