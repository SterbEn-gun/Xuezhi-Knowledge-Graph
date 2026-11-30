"""计划模块的业务异常。

路由层统一转成 ``{"error": {"code", "message", "trace_id"}}``（见指南 5.1），
前端只认 ``code``，不解析 message。
"""

from __future__ import annotations

from uuid import UUID


class PlanError(Exception):
    """所有计划相关错误的基类，路由层按 status_code 转 HTTP。"""

    code = "PLAN_ERROR"
    status_code = 400

    def __init__(self, message: str) -> None:
        super().__init__(message)
        self.message = message


class CourseNotFound(PlanError):
    code = "COURSE_NOT_FOUND"
    status_code = 404


class PlanNotFound(PlanError):
    code = "PLAN_NOT_FOUND"
    status_code = 404


class PlanTaskNotFound(PlanError):
    code = "PLAN_TASK_NOT_FOUND"
    status_code = 404


class PlanForbidden(PlanError):
    code = "FORBIDDEN"
    status_code = 403


class ExamDateInvalid(PlanError):
    code = "EXAM_DATE_INVALID"
    status_code = 422


def not_found(kind: str, ident: UUID | str) -> PlanError:
    return PlanError(f"{kind} 不存在：{ident}")
