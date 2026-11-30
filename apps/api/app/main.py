"""FastAPI 入口。

    uvicorn app.main:app --reload --port 8080

错误体统一成指南 5.1 的 ``{"error": {"code", "message"}}``：
前端按 code 分支，不去解析 message。
"""

from __future__ import annotations

import logging

from fastapi import FastAPI, Request
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse
from starlette.exceptions import HTTPException as StarletteHTTPException

from app.core.config import settings
from app.domains.plan.errors import PlanError
from app.domains.plan.router import router as plan_router
from app.domains.plan.router import tasks_router as plan_tasks_router

logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s %(levelname)s %(name)s: %(message)s",
)

app = FastAPI(
    title=settings.APP_NAME,
    version=settings.APP_VERSION,
    docs_url="/docs",
    redoc_url=None,
    openapi_url="/openapi.json",
)

app.add_middleware(
    CORSMiddleware,
    allow_origins=settings.cors_origin_list,
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)


@app.get("/healthz", tags=["ops"], summary="健康检查")
def healthz() -> dict[str, bool]:
    return {"ok": True}


def _error(code: str, message: str) -> dict[str, dict[str, str]]:
    return {"error": {"code": code, "message": message}}


@app.exception_handler(PlanError)
async def plan_error_handler(request: Request, exc: PlanError) -> JSONResponse:
    return JSONResponse(status_code=exc.status_code, content=_error(exc.code, exc.message))


@app.exception_handler(StarletteHTTPException)
async def http_error_handler(
    request: Request, exc: StarletteHTTPException
) -> JSONResponse:
    """把 FastAPI 默认的 ``{"detail": ...}`` 统一成项目约定的错误体。"""
    if isinstance(exc.detail, dict) and "error" in exc.detail:
        content = exc.detail
    else:
        content = _error(f"HTTP_{exc.status_code}", str(exc.detail))
    return JSONResponse(
        status_code=exc.status_code,
        content=content,
        headers=getattr(exc, "headers", None),
    )


API_PREFIX = settings.API_PREFIX

app.include_router(plan_router, prefix=API_PREFIX)
app.include_router(plan_tasks_router, prefix=API_PREFIX)

# 其他模块就绪后照这个格式挂进来（路由文件写在 app/api/v1/ 下）：
# from app.api.v1 import auth, courses, materials, graph, qa, quiz, mastery
# app.include_router(auth.router, prefix=API_PREFIX)
