import hashlib
import hmac
import secrets
from datetime import datetime, timedelta, timezone
from uuid import UUID
from fastapi import Depends, Header, HTTPException
from jose import jwt, JWTError
from sqlalchemy.orm import Session
from app.core.config import get_settings
from app.db.session import get_db
from app.db.models.business import User, Course, ClassRoom, ClassMember
from sqlalchemy import select

def error(status, code, message):
    raise HTTPException(status, {'error': {'code': code, 'message': message}, 'trace_id': secrets.token_hex(16)})

def password_hash(password):
    salt = secrets.token_hex(16)
    digest = hashlib.scrypt(password.encode(), salt=salt.encode(), n=16384, r=8, p=1).hex()
    return f'scrypt${salt}${digest}'

def password_matches(password, stored):
    try:
        kind, salt, digest = stored.split('$')
        return kind == 'scrypt' and hmac.compare_digest(
            hashlib.scrypt(password.encode(), salt=salt.encode(), n=16384, r=8, p=1).hex(), digest)
    except (ValueError, TypeError):
        return False

def signing_key():
    secret = get_settings().jwt_secret.get_secret_value()
    if len(secret) < 32:
        error(503, 'AUTH_NOT_CONFIGURED', '请配置至少 32 字符的 JWT_SECRET。')
    return secret

def tokens(user):
    key = signing_key()
    def issue(kind, hours):
        return jwt.encode({'sub': user.id, 'type': kind, 'exp': datetime.now(timezone.utc)+timedelta(hours=hours),
                           'jti': secrets.token_hex(16)}, key, algorithm='HS256')
    return {'access_token': issue('access', 2), 'refresh_token': issue('refresh', 336), 'token_type': 'bearer'}

def token_user(token, db, kind='access'):
    try:
        payload = jwt.decode(token, signing_key(), algorithms=['HS256'], options={'require_exp': True, 'require_sub': True})
        uid = str(UUID(payload['sub']))
        if payload.get('type') != kind:
            raise ValueError()
    except (JWTError, ValueError, KeyError):
        error(401, 'UNAUTHORIZED', '登录状态无效或已过期。')
    user = db.get(User, uid)
    if user is None or user.deleted_at:
        error(401, 'UNAUTHORIZED', '账号不可用。')
    return user

def current_user(authorization: str | None = Header(default=None), db: Session = Depends(get_db)):
    if not authorization or not authorization.startswith('Bearer '):
        error(401, 'UNAUTHORIZED', '请先登录。')
    return token_user(authorization[7:], db)

def course_access(db, course_id, user, write=False):
    course = db.scalar(select(Course).where(Course.id == str(course_id)).with_for_update()) if write else db.get(Course, str(course_id))
    if course is None or course.deleted_at:
        error(404, 'COURSE_NOT_FOUND', '课程不存在。')
    if course.owner_id != user.id:
        member = db.scalar(select(ClassMember.id).join(ClassRoom, ClassMember.class_id == ClassRoom.id).where(
            ClassRoom.course_id == course.id, ClassRoom.deleted_at.is_(None), ClassMember.deleted_at.is_(None),
            ClassMember.student_id == user.id))
        if write or member is None:
            error(404, 'COURSE_NOT_FOUND', '课程不存在。')
    return course
