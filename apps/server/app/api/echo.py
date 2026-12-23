"""星光回响墙（S-I）路由。"""
from fastapi import APIRouter, Depends, Query
from sqlalchemy.orm import Session

from app.core.database import get_db
from app.core.errors import ok
from app.core.security import require_role, require_student
from app.models import User
from app.services import echo_service

router = APIRouter(tags=["星光回响墙"])


@router.post("/echo", summary="撰写感悟（默认仅本人可见）")
def create(
    body: dict,
    user: User = Depends(require_student),
    db: Session = Depends(get_db),
):
    return ok(echo_service.create(db, user, str(body.get("text") or "")))


@router.get("/echo/mine", summary="我的投稿与四状态")
def mine(user: User = Depends(require_student), db: Session = Depends(get_db)):
    return ok(echo_service.my_posts(db, user))


@router.post("/echo/{post_id}/apply", summary="申请公开 → 待教师推荐")
def apply_public(
    post_id: int,
    user: User = Depends(require_student),
    db: Session = Depends(get_db),
):
    return ok(echo_service.apply_public(db, user, post_id))


@router.post("/echo/{post_id}/withdraw", summary="撤回已公开作品")
def withdraw(
    post_id: int,
    user: User = Depends(require_student),
    db: Session = Depends(get_db),
):
    return ok(echo_service.withdraw(db, user, post_id))


@router.get("/echo/public", summary="浏览公开沉淀内容（按点赞或时间排序）")
def public(
    sort: str = Query("time", pattern="^(time|likes)$"),
    user: User = Depends(require_student),
    db: Session = Depends(get_db),
):
    return ok(echo_service.public_posts(db, user, sort))


@router.post("/echo/{post_id}/like", summary="点赞 / 取消点赞")
def like(
    post_id: int,
    user: User = Depends(require_student),
    db: Session = Depends(get_db),
):
    return ok(echo_service.toggle_like(db, user, post_id))


@router.get("/echo/stats", summary="我的投稿状态统计")
def stats(user: User = Depends(require_student), db: Session = Depends(get_db)):
    return ok(echo_service.stats(db, user))

# 教师推荐与管理员终审路由已迁至 app/api/teacher.py 与 app/api/admin.py，
# 避免同一路径在多个 router 重复注册。
