"""计划模块的请求 / 响应模型（API 契约，5.2 的「计划」部分）。

字段名一经确定就不要改：前端类型由 openapi-typescript 生成，改名等于联调返工。
"""

from __future__ import annotations

from datetime import date
from typing import Literal
from uuid import UUID

from pydantic import BaseModel, ConfigDict, Field

TaskStatus = Literal["todo", "done", "skipped"]


class PlanGenerateIn(BaseModel):
    """POST /plans/generate 的请求体。"""

    course_id: UUID
    exam_date: date = Field(description="考试日期，含当天")
    daily_minutes: int = Field(default=60, ge=15, le=480, description="每天可投入分钟数")
    focus_kp_ids: list[UUID] = Field(
        default_factory=list, description="重点知识点；为空则自动选未掌握的全部"
    )


class PlanTaskOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: UUID
    kp_id: UUID | None = None
    kp_name: str | None = None
    title: str
    est_minutes: int
    due_date: date
    status: TaskStatus = "todo"
    kind: str = "learn"
    reason: str | None = None
    sort_order: int = 0


class PlanDayOut(BaseModel):
    """一天的任务；前端按它渲染时间轴。"""

    date: date
    minutes: int
    tasks: list[PlanTaskOut]


class ProgressOut(BaseModel):
    total: int = 0
    done: int = 0
    todo: int = 0
    skipped: int = 0
    minutes_left: int = 0


class PlanOut(BaseModel):
    id: UUID
    course_id: UUID
    exam_date: date
    daily_minutes: int
    status: str
    message: str | None = None
    total_minutes: int = 0
    days: list[PlanDayOut] = Field(default_factory=list)
    progress: ProgressOut = Field(default_factory=ProgressOut)


class PlanTaskPatchIn(BaseModel):
    """PATCH /plan-tasks/{id}：只有勾选/跳过两种操作。"""

    status: TaskStatus
