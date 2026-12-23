"""鉴权：从 Authorization 头解出 user，**绝不接受外部传入的 userId**。

对应接口文档第五节「实现层强制要求」第 1 条：
mood_logs / diary 的所有查询，userId 一律从 token 解出。
"""
from datetime import datetime, timedelta, timezone

from fastapi import Depends, Header
from jose import JWTError, jwt
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.config import get_settings
from app.core.database import get_db
from app.core.errors import BizCode, BizError
from app.models import User

settings = get_settings()


def create_token(user_id: int, role: str) -> str:
    now = datetime.now(timezone.utc)
    payload = {
        "sub": str(user_id),
        "role": role,
        "iat": int(now.timestamp()),
        "exp": int((now + timedelta(minutes=settings.token_expire_minutes)).timestamp()),
    }
    return jwt.encode(payload, settings.jwt_secret, algorithm=settings.jwt_algorithm)


def decode_token(token: str) -> dict:
    try:
        return jwt.decode(token, settings.jwt_secret, algorithms=[settings.jwt_algorithm])
    except JWTError:
        raise BizError(BizCode.UNAUTHORIZED)


def get_current_user(
    authorization: str | None = Header(default=None),
    db: Session = Depends(get_db),
) -> User:
    if not authorization or not authorization.lower().startswith("bearer "):
        raise BizError(BizCode.UNAUTHORIZED)
    payload = decode_token(authorization.split(" ", 1)[1].strip())
    user = db.get(User, int(payload.get("sub", 0)))
    if not user or not user.active:
        raise BizError(BizCode.UNAUTHORIZED)
    return user


def require_role(*roles: str):
    """路由级角色校验。权限必须前后端都做，前端隐藏按钮不等于安全。"""

    def _guard(user: User = Depends(get_current_user)) -> User:
        if user.role not in roles:
            raise BizError(BizCode.FORBIDDEN)
        return user

    return _guard


def require_student(user: User = Depends(get_current_user)) -> User:
    if user.role != "student":
        raise BizError(BizCode.FORBIDDEN)
    return user


def require_teacher(user: User = Depends(get_current_user)) -> User:
    if user.role not in ("teacher", "admin"):
        raise BizError(BizCode.FORBIDDEN)
    return user


def teacher_class_ids(db: Session, user: User) -> list[str]:
    """任课教师可查看的班级范围（A9 / K1）。管理员返回全部。"""
    from app.models import Class, ClassTeacher

    if user.role == "admin":
        return [c.class_id for c in db.scalars(select(Class)).all()]
    rows = db.scalars(
        select(ClassTeacher.class_id).where(ClassTeacher.user_id == user.id)
    ).all()
    return list(rows)