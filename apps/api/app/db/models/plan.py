"""学习计划相关的三张表。

放这里而不是散落在 service 里，是为了让 Alembic 能按模块生成迁移：
``alembic revision --autogenerate -m "plan tables"``。

表结构对应《从 0 构建指南》4.1 的 study_plans / plan_tasks；
``kp_attempts`` 是 F5.4 动态调整额外需要的一张轻量表（见文件末尾说明）。
"""

from __future__ import annotations

import uuid
from datetime import date, datetime

from sqlalchemy import (
    Boolean,
    Date,
    DateTime,
    Float,
    ForeignKey,
    Index,
    Integer,
    String,
    Text,
    func,
)
from sqlalchemy.dialects.postgresql import UUID
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.db.base import Base


class StudyPlan(Base):
    __tablename__ = "study_plans"

    id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), primary_key=True, default=uuid.uuid4
    )
    user_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("users.id", ondelete="CASCADE"), index=True
    )
    course_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("courses.id", ondelete="CASCADE"), index=True
    )
    exam_date: Mapped[date] = mapped_column(Date, nullable=False)
    daily_minutes: Mapped[int] = mapped_column(Integer, default=60, nullable=False)
    # active | done | archived（archived = 被新计划替换，保留历史用于回看）
    status: Mapped[str] = mapped_column(String(16), default="active", nullable=False)
    total_minutes: Mapped[int] = mapped_column(Integer, default=0, nullable=False)
    message: Mapped[str | None] = mapped_column(Text)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), nullable=False
    )
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), onupdate=func.now(), nullable=False
    )

    tasks: Mapped[list["PlanTask"]] = relationship(
        back_populates="plan",
        cascade="all, delete-orphan",
        order_by="PlanTask.sort_order",
    )


class PlanTask(Base):
    __tablename__ = "plan_tasks"
    __table_args__ = (
        Index("ix_plan_tasks_plan_due", "plan_id", "due_date"),
        Index("ix_plan_tasks_plan_kind", "plan_id", "kind"),
    )

    id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), primary_key=True, default=uuid.uuid4
    )
    plan_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("study_plans.id", ondelete="CASCADE"), index=True
    )
    # 允许为空：以后可能有「做一套综合卷」这类不绑定单个知识点的任务
    kp_id: Mapped[uuid.UUID | None] = mapped_column(
        UUID(as_uuid=True), ForeignKey("knowledge_points.id", ondelete="SET NULL")
    )
    title: Mapped[str] = mapped_column(Text, nullable=False)
    est_minutes: Mapped[int] = mapped_column(Integer, default=22, nullable=False)
    due_date: Mapped[date] = mapped_column(Date, nullable=False, index=True)
    # todo | done | skipped
    status: Mapped[str] = mapped_column(String(16), default="todo", nullable=False)
    # learn | review | prereq
    kind: Mapped[str] = mapped_column(String(16), default="learn", nullable=False)
    reason: Mapped[str | None] = mapped_column(Text)
    sort_order: Mapped[int] = mapped_column(Integer, default=0, nullable=False)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), nullable=False
    )

    plan: Mapped[StudyPlan] = relationship(back_populates="tasks")


class KpAttempt(Base):
    """答题流水（F5.4 的触发依据）。

    为什么单独建表：``user_kp_mastery`` 只有聚合值，判断「连续答错 2 次」和
    「7 天没进步」需要逐次记录。表很轻（一次答题一行），顺手也方便答辩时讲
    「系统是怎么知道该插任务的」。
    """

    __tablename__ = "kp_attempts"
    __table_args__ = (
        Index("ix_kp_attempts_user_kp_ts", "user_id", "kp_id", "created_at"),
        Index("ix_kp_attempts_user_course_ts", "user_id", "course_id", "created_at"),
    )

    id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), primary_key=True, default=uuid.uuid4
    )
    user_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("users.id", ondelete="CASCADE"), nullable=False
    )
    course_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("courses.id", ondelete="CASCADE"), nullable=False
    )
    kp_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("knowledge_points.id", ondelete="CASCADE"), nullable=False
    )
    is_correct: Mapped[bool] = mapped_column(Boolean, nullable=False)
    # 答题后（BKT 更新后）的掌握度快照，用于「7 天有没有进步」的判断
    p_mastery: Mapped[float] = mapped_column(Float, nullable=False, default=0.0)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), nullable=False
    )
