"""学习计划表使用业务数据库已有的 UUID 和时间戳格式。"""
from datetime import date

from sqlalchemy import ForeignKey, Index, String, Text, text
from sqlalchemy.orm import Mapped, mapped_column

from app.db.models.business import Base, Record


class StudyPlan(Record, Base):
    __tablename__ = "study_plans"
    __table_args__ = (
        Index("uq_study_plans_active", "user_id", "course_id", unique=True,
              sqlite_where=text("status = 'active' AND deleted_at IS NULL"),
              postgresql_where=text("status = 'active' AND deleted_at IS NULL")),
    )

    user_id: Mapped[str] = mapped_column(ForeignKey("users.id"))
    course_id: Mapped[str] = mapped_column(ForeignKey("courses.id"))
    exam_date: Mapped[date]
    daily_minutes: Mapped[int]
    status: Mapped[str] = mapped_column(String(16), default="active")
    message: Mapped[str] = mapped_column(Text)


class PlanTask(Record, Base):
    __tablename__ = "plan_tasks"
    __table_args__ = (Index("ix_plan_tasks_plan_order", "plan_id", "sort_order"),)

    plan_id: Mapped[str] = mapped_column(ForeignKey("study_plans.id"))
    kp_id: Mapped[str] = mapped_column(ForeignKey("knowledge_points.id"))
    title: Mapped[str] = mapped_column(Text)
    est_minutes: Mapped[int]
    due_date: Mapped[date]
    status: Mapped[str] = mapped_column(String(16), default="todo")
    reason: Mapped[str] = mapped_column(Text)
    kind: Mapped[str] = mapped_column(String(16))
    sort_order: Mapped[int]
