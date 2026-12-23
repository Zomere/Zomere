"""行动工坊（S-E）：作业与打卡路由。

作业由任课教师激活发布（F2 / L11），截止时间可灵活调整（F6）。
学生只看已发布作业，未发布不下发。
"""
from datetime import datetime

from fastapi import APIRouter, Depends, Query
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.database import get_db
from app.core.errors import BizCode, BizError, ok
from app.core.security import require_student, require_teacher
from app.models import Assignment, Checkin, Submission, User

router = APIRouter(tags=["行动工坊"])


def _fmt(dt: datetime | None) -> str | None:
    return dt.isoformat(sep=" ") if dt else None


@router.get("/assignments", summary="本班已发布作业")
def list_assignments(
    user: User = Depends(require_student),
    db: Session = Depends(get_db),
):
    rows = db.scalars(
        select(Assignment)
        .where(
            Assignment.class_id == user.class_id,
            Assignment.status.in_(("published", "closed")),
        )
        .order_by(Assignment.id.desc())
    ).all()

    now = datetime.now()
    out = []
    for a in rows:
        out.append(
            {
                # 规范字段
                "aId": a.a_id,
                # 前端读取的别名字段（assignments.js 读 a.id）
                "id": a.a_id,
                "title": a.title,
                "desc": a.desc,
                "term": a.term,
                "type": a.type,
                "status": a.status,
                "releasedAt": _fmt(a.released_at),
                "deadline": _fmt(a.deadline),
                # 前端读 a.due
                "due": _fmt(a.deadline),
                "wordLimit": a.word_limit,
                "expired": bool(a.deadline and now > a.deadline),
            }
        )
    return ok({"list": out, "total": len(out), "serverNow": _fmt(now)})


@router.post("/assignments/{a_id}/submit", summary="提交作业（文本 / 图片）")
def submit_assignment(
    a_id: str,
    body: dict,
    user: User = Depends(require_student),
    db: Session = Depends(get_db),
):
    a = db.scalar(
        select(Assignment).where(
            Assignment.a_id == a_id, Assignment.class_id == user.class_id
        )
    )
    if not a or a.status == "draft":
        raise BizError(BizCode.BAD_PARAM, "作业不存在或尚未发布")

    now = datetime.now()
    if a.deadline and now > a.deadline:
        raise BizError(BizCode.EXPIRED, "该作业已截止，不可再提交")

    text = str(body.get("text") or "").strip()
    # 兼容前端旧字段：单张图片可能以字符串 `image` 传入（mock/assignments.js 的形态），
    # 统一归一成数组，避免只传字符串时图片被静默丢弃。
    images = body.get("imageUrls")
    if images is None:
        images = body.get("image")
    if isinstance(images, str):
        images = [images] if images.strip() else []
    images = [u for u in (images or []) if isinstance(u, str) and u.strip()]
    if not text and not images:
        raise BizError(BizCode.BAD_PARAM, "文本与图片不能同时为空")
    if a.type == "text" and not text:
        raise BizError(BizCode.BAD_PARAM, "该作业需提交文字内容")
    if a.word_limit and len(text) > a.word_limit:
        raise BizError(BizCode.BAD_PARAM, f"文字超出上限 {a.word_limit} 字")

    sub = db.scalar(
        select(Submission).where(
            Submission.assignment_id == a.id, Submission.user_id == user.id
        )
    )
    if sub:
        # 截止前允许修改重交，重交后回到待审（F12）
        if sub.status == "approved":
            raise BizError(BizCode.DUP, "该作业已通过审核，如需修改请联系老师")
        sub.text = text or None
        sub.image_urls = images or None
        sub.status = "pending"
        sub.submitted_at = now
    else:
        sub = Submission(
            assignment_id=a.id,
            user_id=user.id,
            text=text or None,
            image_urls=images or None,
            status="pending",
            submitted_at=now,
        )
        db.add(sub)
    db.commit()
    db.refresh(sub)
    return ok({"aId": a.a_id, "status": sub.status, "submittedAt": _fmt(sub.submitted_at)})


@router.get("/assignments/mine", summary="我的作业与审核状态")
def my_assignments(
    user: User = Depends(require_student),
    db: Session = Depends(get_db),
):
    rows = db.scalars(
        select(Assignment)
        .where(
            Assignment.class_id == user.class_id,
            Assignment.status.in_(("published", "closed")),
        )
        .order_by(Assignment.id.desc())
    ).all()
    subs = {
        s.assignment_id: s
        for s in db.scalars(
            select(Submission).where(Submission.user_id == user.id)
        ).all()
    }
    now = datetime.now()
    out = []
    for a in rows:
        s = subs.get(a.id)
        if s:
            status = s.status
        elif a.deadline and now > a.deadline:
            status = "overdue"
        else:
            status = "pending_submit"
        out.append(
            {
                # 规范字段
                "aId": a.a_id,
                # 前端读取的别名字段（assignments.js 读 m.assignment_id）
                "assignment_id": a.a_id,
                "assignmentId": a.a_id,
                "id": a.a_id,
                "title": a.title,
                "desc": a.desc,
                "type": a.type,
                "deadline": _fmt(a.deadline),
                "due": _fmt(a.deadline),
                "status": status,
                "text": s.text if s else None,
                "imageUrls": (s.image_urls if s else None) or [],
                # 前端读 m.image_urls
                "image_urls": (s.image_urls if s else None) or [],
                "reviewNote": s.review_note if s else None,
                "score": s.score if s else None,
                "grade": s.grade if s else None,
                "submittedAt": _fmt(s.submitted_at) if s else None,
                "overdue": bool(a.deadline and now > a.deadline and not s),
                "submitted": bool(s),
            }
        )
    return ok({"list": out, "total": len(out)})


@router.post("/checkins", summary="微行动打卡")
def create_checkin(
    body: dict,
    user: User = Depends(require_student),
    db: Session = Depends(get_db),
):
    text = str(body.get("text") or "").strip()
    if len(text) > 500:
        raise BizError(BizCode.BAD_PARAM, "内容过长，最多 500 字")
    row = Checkin(user_id=user.id, text=text or None)
    db.add(row)
    db.commit()
    db.refresh(row)
    return ok({"id": row.id, "at": _fmt(row.at)})


@router.get("/checkins/mine", summary="我的打卡足迹时间线")
def my_checkins(
    user: User = Depends(require_student),
    db: Session = Depends(get_db),
):
    rows = db.scalars(
        select(Checkin).where(Checkin.user_id == user.id).order_by(Checkin.id.desc()).limit(100)
    ).all()
    return ok(
        {
            "list": [
                {"id": r.id, "text": r.text, "at": _fmt(r.at)} for r in rows
            ],
            "total": len(rows),
        }
    )

# 教师侧发布与审核路由已迁至 app/api/teacher.py（含截止时间调整、练习统计），
# 避免同一路径在多个 router 重复注册。
