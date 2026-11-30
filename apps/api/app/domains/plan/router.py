"""计划路由。

契约（指南 5.2）：
- ``POST /api/v1/plans/generate``
- ``GET  /api/v1/plans/active``
- ``PATCH /api/v1/plan-tasks/{id}``

错误体固定 ``{"error": {"code", "message"}}``，前端按 code 分支。
"""

from __future__ import annotations

from uuid import UUID

from fastapi import APIRouter, Depends, HTTPException, Query, status
from sqlalchemy.orm import Session

from app.core.deps import get_current_user, get_db
from app.db.models.user import User

from .errors import PlanError
from .schemas import PlanGenerateIn, PlanOut, PlanTaskOut, PlanTaskPatchIn
from .service import PlanService

router = APIRouter(prefix="/plans", tags=["plans"])
tasks_router = APIRouter(prefix="/plan-tasks", tags=["plans"])


def _http_error(exc: PlanError) -> HTTPException:
    return HTTPException(
        status_code=exc.status_code,
        detail={"error": {"code": exc.code, "message": exc.message}},
    )


@router.post(
    "/generate",
    response_model=PlanOut,
    status_code=status.HTTP_201_CREATED,
    summary="生成学习计划（覆盖旧的 active 计划）",
)
def generate_plan(
    req: PlanGenerateIn,
    db: Session = Depends(get_db),
    user: User = Depends(get_current_user),
) -> PlanOut:
    try:
        return PlanService(db).generate(user.id, req)
    except PlanError as exc:
        raise _http_error(exc) from exc


@router.get("/active", response_model=PlanOut | None, summary="当前生效的计划")
def get_active_plan(
    course_id: UUID | None = Query(default=None, description="不传则取最近一份 active 计划"),
    db: Session = Depends(get_db),
    user: User = Depends(get_current_user),
) -> PlanOut | None:
    return PlanService(db).active(user.id, course_id)


@tasks_router.patch(
    "/{task_id}",
    response_model=PlanTaskOut,
    summary="完成 / 跳过一条计划任务",
)
def patch_plan_task(
    task_id: UUID,
    payload: PlanTaskPatchIn,
    db: Session = Depends(get_db),
    user: User = Depends(get_current_user),
) -> PlanTaskOut:
    try:
        return PlanService(db).update_task(user.id, task_id, payload)
    except PlanError as exc:
        raise _http_error(exc) from exc
