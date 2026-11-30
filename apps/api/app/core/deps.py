"""FastAPI 依赖：数据库会话 + 当前登录用户。

认证模块（users 表、注册登录接口）还没落地时，这个文件也要保证能 import——
否则整个 app 起不来。所以 ``User`` 模型是函数内延迟 import 的。
"""

from __future__ import annotations

from typing import Annotated
from uuid import UUID

from fastapi import Depends, HTTPException, status
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer
from jose import JWTError, jwt
from sqlalchemy.orm import Session

from app.core.config import settings
from app.db.session import get_db

_bearer = HTTPBearer(auto_error=False, description="Authorization: Bearer <jwt>")


def _unauthorized(message: str) -> HTTPException:
    return HTTPException(
        status_code=status.HTTP_401_UNAUTHORIZED,
        detail={"error": {"code": "UNAUTHORIZED", "message": message}},
        headers={"WWW-Authenticate": "Bearer"},
    )


def get_current_user(
    credentials: Annotated[HTTPAuthorizationCredentials | None, Depends(_bearer)],
    db: Annotated[Session, Depends(get_db)],
):
    """解析 Bearer token，返回当前 User。"""
    if credentials is None:
        raise _unauthorized("请先登录")

    try:
        payload = jwt.decode(
            credentials.credentials,
            settings.JWT_SECRET,
            algorithms=[settings.JWT_ALGORITHM],
        )
    except JWTError as exc:
        raise _unauthorized("登录已过期，请重新登录") from exc

    subject = payload.get("sub")
    if not subject:
        raise _unauthorized("令牌缺少 sub 字段")
    try:
        user_id = UUID(str(subject))
    except ValueError as exc:
        raise _unauthorized("令牌格式不正确") from exc

    try:
        from app.db.models.user import User
    except ImportError as exc:  # 认证模块尚未落地
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail={
                "error": {
                    "code": "AUTH_NOT_READY",
                    "message": "认证模块尚未就绪（app.db.models.user 不存在）",
                }
            },
        ) from exc

    user = db.get(User, user_id)
    if user is None:
        raise _unauthorized("用户不存在或已注销")
    return user
