"""心绪湖（情绪天气 + 私人日记）路由。

★ 隐私红线：本文件是 mood_logs / diary 的唯一访问入口。
所有查询的 userId 都从 token 解出，接口不接受外部传入的 userId。
"""
from fastapi import APIRouter, Depends, Query
from sqlalchemy.orm import Session

from app.core.database import get_db
from app.core.errors import ok
from app.core.security import require_student
from app.models import User
from app.services import xuhu_service

router = APIRouter(tags=["心绪湖"], prefix="/xuhu")


@router.get("/overview", summary="心绪湖概览（今日情绪 + 本周记录 + 笔记数）")
def overview(user: User = Depends(require_student), db: Session = Depends(get_db)):
    return ok(xuhu_service.overview(db, user))


@router.post("/moods", summary="记录今日情绪天气（一天一条，重复覆盖）")
def log_mood(
    body: dict,
    user: User = Depends(require_student),
    db: Session = Depends(get_db),
):
    return ok(xuhu_service.log_mood(db, user, str(body.get("moodKey") or "")))


@router.get("/moods/mine", summary="我的情绪天气（仅本人可见）")
def my_moods(
    days: int = Query(30, ge=1, le=365),
    user: User = Depends(require_student),
    db: Session = Depends(get_db),
):
    return ok(xuhu_service.my_moods(db, user, days))


@router.post("/diary", summary="写一篇私人笔记（仅本人可见）")
def create_diary(
    body: dict,
    user: User = Depends(require_student),
    db: Session = Depends(get_db),
):
    return ok(xuhu_service.create_diary(db, user, str(body.get("text") or "")))


@router.get("/diary/mine", summary="我的私人笔记列表（仅本人可见）")
def my_diaries(
    page: int = Query(1, ge=1),
    page_size: int = Query(20, ge=1, le=100, alias="pageSize"),
    user: User = Depends(require_student),
    db: Session = Depends(get_db),
):
    return ok(xuhu_service.my_diaries(db, user, page, page_size))


@router.delete("/diary/{diary_id}", summary="删除我的私人笔记")
def delete_diary(
    diary_id: int,
    user: User = Depends(require_student),
    db: Session = Depends(get_db),
):
    return ok(xuhu_service.delete_diary(db, user, diary_id))