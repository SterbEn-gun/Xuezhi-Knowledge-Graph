"""SQLAlchemy 2.0 声明式基类。

所有模型 ``from app.db.base import Base``；Alembic 的 ``target_metadata`` 也是它。
"""

from __future__ import annotations

from sqlalchemy.orm import DeclarativeBase


class Base(DeclarativeBase):
    """项目里所有 ORM 模型的基类。"""
