"""数据库连接与会话。

``expire_on_commit=False``：提交后对象不失效，路由层可以继续读字段做序列化，
省掉一堆「commit 之后再查一次」的样板（计划域的 service 依赖这一点）。
"""

from __future__ import annotations

from collections.abc import Iterator

from sqlalchemy import create_engine
from sqlalchemy.orm import Session, sessionmaker

from app.core.config import settings

engine = create_engine(
    settings.DATABASE_URL,
    pool_pre_ping=True,
    pool_size=5,
    max_overflow=10,
    echo=False,
    future=True,
)

SessionLocal = sessionmaker(
    bind=engine,
    autoflush=False,
    autocommit=False,
    expire_on_commit=False,
    class_=Session,
)


def get_db() -> Iterator[Session]:
    """FastAPI 依赖：一个请求一个会话，结束必关。"""
    db = SessionLocal()
    try:
        yield db
    finally:
        db.close()
