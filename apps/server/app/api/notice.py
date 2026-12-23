"""公告栏与 NPC 来信（S-B-04 / S-B-05）路由。"""
from datetime import datetime

from fastapi import APIRouter, Depends, Query
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.core.database import get_db
from app.core.errors import BizError, ok
from app.core.security import require_student
from app.models import Letter, Notice, User

router = APIRouter(tags=["公告与来信"])


# ───────────────────── 公告栏 ─────────────────────


@router.get("/notices", summary="本班公告（含全站公告）")
def notices(
    user: User = Depends(require_student), db: Session = Depends(get_db)
):
    rows = db.scalars(
        select(Notice)
        .where(
            (Notice.class_id == user.class_id) | (Notice.class_id.is_(None))
        )
        .order_by(Notice.published_at.desc())
        .limit(50)
    ).all()

    return ok(
        {
            "list": [
                {
                    "id": n.id,
                    "title": n.title,
                    "body": n.body,
                    "from": n.from_role,
                    "date": n.published_at.strftime("%m.%d")
                    if n.published_at
                    else None,
                    "publishedAt": n.published_at.isoformat(sep=" ")
                    if n.published_at
                    else None,
                    # world.js 公告栏读 n.at || n.created_at：补两个别名，
                    # 否则时间列永远为空。规范字段 date / publishedAt 保持不变。
                    "at": n.published_at.isoformat(sep=" ")
                    if n.published_at
                    else None,
                    "created_at": n.published_at.isoformat(sep=" ")
                    if n.published_at
                    else None,
                }
                for n in rows
            ],
            "total": len(rows),
        }
    )


# ───────────────────── NPC 来信 ─────────────────────


@router.get("/letters/mine", summary="NPC 来信列表与未读数")
def my_letters(
    user: User = Depends(require_student), db: Session = Depends(get_db)
):
    rows = db.scalars(
        select(Letter).where(Letter.user_id == user.id).order_by(Letter.id.desc())
    ).all()
    unread = sum(1 for r in rows if not r.read)
    return ok(
        {
            "list": [
                {
                    "id": r.id,
                    "npcId": r.npc_id,
                    "title": r.title,
                    "read": r.read,
                    "favorited": r.favorited,
                    "createdAt": r.created_at.isoformat(sep=" ")
                    if r.created_at
                    else None,
                }
                for r in rows
            ],
            "unread": unread,
            "total": len(rows),
        }
    )


@router.get("/letters/{letter_id}", summary="读一封信（含正文，自动标已读）")
def read_letter(
    letter_id: int,
    user: User = Depends(require_student),
    db: Session = Depends(get_db),
):
    row = db.get(Letter, letter_id)
    # 越权保护：别人的信一律当成不存在
    if not row or row.user_id != user.id:
        raise BizError(403, "无权查看这封信")
    if not row.read:
        row.read = True
        db.commit()
    return ok(
        {
            "id": row.id,
            "npcId": row.npc_id,
            "title": row.title,
            "body": row.body,
            "read": True,
            "favorited": row.favorited,
        }
    )


@router.put("/letters/{letter_id}", summary="标记已读 / 收藏")
def update_letter(
    letter_id: int,
    body: dict,
    user: User = Depends(require_student),
    db: Session = Depends(get_db),
):
    row = db.get(Letter, letter_id)
    if not row or row.user_id != user.id:
        raise BizError(403, "无权操作这封信")
    if "read" in body:
        row.read = bool(body["read"])
    if "favorited" in body:
        row.favorited = bool(body["favorited"])
    db.commit()
    return ok(
        {"id": row.id, "read": row.read, "favorited": row.favorited}
    )


@router.post("/letters/grant", summary="按剧情进度下发信件（14 关全通后发终章信等）")
def grant_letters(
    user: User = Depends(require_student), db: Session = Depends(get_db)
):
    """把尚未下发的信件补齐。

    规则：信件按 npc_id 唯一，不重复下发。前端 mock/story/letters.js 里的七封
    会由种子脚本写入 letters 模板表，这里按用户补发。
    """
    from app.services.letter_service import grant_missing

    granted = grant_missing(db, user)
    return ok({"granted": granted})