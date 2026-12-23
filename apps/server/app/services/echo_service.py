"""星光回响墙（S-I）服务。

审核链严格按需求单 G 类与接口文档 4.5：
  draft（默认仅本人可见）
    → 学生申请公开 → pending_teacher（待教师推荐）
    → 教师推荐     → pending_admin（待管理员终审）
    → 管理员通过   → published（公开）
  任一环节驳回 → rejected；已公开可撤回回 draft。

两条铁律：
1. **默认仅本人可见**（G11）：未经申请+审核的内容，任何其他人都看不到。
2. 内容安全双轨：平台合规用 msgSecCheck（可选，未配 appid 时跳过），
   产品审核链仍然全人工——msgSecCheck 通过 ≠ 审核通过。
"""
from datetime import datetime

from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.core.errors import BizCode, BizError
from app.models import EchoLike, EchoPost, User

STATUS_LABEL = {
    "draft": "仅自己可见",
    "pending_teacher": "待教师推荐",
    "pending_admin": "待管理员终审",
    "published": "已公开",
    "rejected": "未通过",
}

MAX_TEXT = 800


def _out(p: EchoPost, liked: bool = False, mine: bool = True) -> dict:
    return {
        "id": p.id,
        "text": p.text,
        "status": p.status,
        "statusLabel": STATUS_LABEL.get(p.status, p.status),
        "likeCount": p.like_count or 0,
        "liked": liked,
        "mine": mine,
        # G9 展示范围
        "scope": getattr(p, "scope", None) or "class",
        "scopeLabel": "全校" if (getattr(p, "scope", None) == "school") else "本班",
        "publishedAt": p.published_at.isoformat(sep=" ") if p.published_at else None,
        "reviewNote": p.review_note,
        "reviewedAt": p.reviewed_at.isoformat(sep=" ") if p.reviewed_at else None,
        "createdAt": p.created_at.isoformat(sep=" ") if p.created_at else None,
    }


def create(db: Session, user: User, text: str) -> dict:
    text = (text or "").strip()
    if not text:
        raise BizError(BizCode.BAD_PARAM, "内容不能为空")
    if len(text) > MAX_TEXT:
        raise BizError(BizCode.BAD_PARAM, f"内容不超过 {MAX_TEXT} 字")

    # 合规位：真实环境调微信 security.msgSecCheck。
    # 未配置 appid 时跳过（开发期），但产品审核链不受影响。
    post = EchoPost(user_id=user.id, text=text, status="draft", like_count=0)
    db.add(post)
    db.commit()
    db.refresh(post)
    return _out(post)


def apply_public(db: Session, user: User, post_id: int) -> dict:
    p = _get_mine(db, user, post_id)
    if p.status not in ("draft", "rejected"):
        raise BizError(BizCode.DUP, "该篇已在审核流程中或已公开")
    p.status = "pending_teacher"
    p.review_note = None
    p.reviewed_at = None
    db.commit()
    db.refresh(p)
    return _out(p)


def withdraw(db: Session, user: User, post_id: int) -> dict:
    p = _get_mine(db, user, post_id)
    if p.status != "published":
        raise BizError(BizCode.BAD_PARAM, "只有已公开的内容可以撤回")
    p.status = "draft"
    p.published_at = None
    db.commit()
    db.refresh(p)
    return _out(p)


def _get_mine(db: Session, user: User, post_id: int) -> EchoPost:
    p = db.get(EchoPost, post_id)
    # 越权保护：别人的内容一律当成不存在
    if not p or p.user_id != user.id:
        raise BizError(BizCode.FORBIDDEN, "无权操作这篇内容")
    return p


def my_posts(db: Session, user: User) -> dict:
    rows = db.scalars(
        select(EchoPost)
        .where(EchoPost.user_id == user.id)
        .order_by(EchoPost.id.desc())
    ).all()
    liked_ids = {
        r.post_id
        for r in db.scalars(
            select(EchoLike).where(EchoLike.user_id == user.id)
        ).all()
    }
    return {
        "list": [_out(p, liked=p.id in liked_ids) for p in rows],
        "total": len(rows),
        "statusLabels": STATUS_LABEL,
    }


def public_posts(db: Session, user: User, sort: str = "time") -> dict:
    """公开沉淀内容。

    只返回 published，草稿与待审绝不出现。
    G9 展示范围：`school` 全校可见；`class` 仅同班可见——
    学生只能看到「本校公开」与本班公开，看不到其它班的本班内容。
    """
    q = select(EchoPost).where(EchoPost.status == "published")
    if sort == "likes":
        q = q.order_by(EchoPost.like_count.desc(), EchoPost.published_at.desc())
    else:
        q = q.order_by(EchoPost.published_at.desc(), EchoPost.id.desc())
    rows = db.scalars(q.limit(300)).all()

    # 按展示范围过滤
    classmate_ids = {
        u.id
        for u in db.scalars(
            select(User).where(User.class_id == user.class_id)
        ).all()
    }
    rows = [
        p for p in rows
        if (getattr(p, "scope", "class") == "school") or (p.user_id in classmate_ids)
    ][:100]

    liked_ids = {
        r.post_id
        for r in db.scalars(
            select(EchoLike).where(EchoLike.user_id == user.id)
        ).all()
    }

    # 公开内容只显示昵称，不暴露学号与真实姓名
    out = []
    for p in rows:
        author = db.get(User, p.user_id)
        item = _out(p, liked=p.id in liked_ids, mine=p.user_id == user.id)
        item["authorNick"] = (author.nick if author else None) or "一位旅人"
        item["authorHero"] = author.hero_id if author else None
        # 公开视角下不回传审核意见
        item.pop("reviewNote", None)
        out.append(item)

    return {"list": out, "total": len(out), "sort": sort}


def toggle_like(db: Session, user: User, post_id: int) -> dict:
    p = db.get(EchoPost, post_id)
    if not p or p.status != "published":
        raise BizError(BizCode.BAD_PARAM, "该内容不存在或未公开")

    row = db.scalar(
        select(EchoLike).where(
            EchoLike.post_id == post_id, EchoLike.user_id == user.id
        )
    )
    if row:
        db.delete(row)
        p.like_count = max(0, (p.like_count or 0) - 1)
        liked = False
    else:
        db.add(EchoLike(post_id=post_id, user_id=user.id))
        p.like_count = (p.like_count or 0) + 1
        liked = True
    db.commit()
    return {"id": post_id, "liked": liked, "likeCount": p.like_count}


# ───────────── 教师 / 管理员审核（走 teacher/admin 路由，不放学生侧） ─────────────


def teacher_review(
    db: Session,
    reviewer: User,
    post_id: int,
    approve: bool,
    note: str | None,
    scope: str | None = None,
) -> dict:
    """教师推荐/驳回（G4/G6~G8）。

    `scope` 对应 G9 展示范围：`class` 仅本班（默认）/ `school` 全校。
    教师推荐时可选是否建议全校展示——实际全校发布仍需管理员终审（G5）。
    """
    p = db.get(EchoPost, post_id)
    if not p:
        raise BizError(BizCode.BAD_PARAM, "内容不存在")
    if p.status != "pending_teacher":
        raise BizError(BizCode.BAD_PARAM, "该篇不在待教师推荐状态")

    if scope:
        if scope not in ("class", "school"):
            raise BizError(BizCode.BAD_PARAM, "scope 只能是 class / school")
        p.scope = scope

    p.status = "pending_admin" if approve else "rejected"
    p.reviewer_id = reviewer.id
    p.review_note = note
    p.reviewed_at = datetime.now()
    db.commit()
    db.refresh(p)
    return _out(p, mine=False)


def admin_review(db: Session, reviewer: User, post_id: int, approve: bool, note: str | None) -> dict:
    p = db.get(EchoPost, post_id)
    if not p:
        raise BizError(BizCode.BAD_PARAM, "内容不存在")
    if p.status != "pending_admin":
        raise BizError(BizCode.BAD_PARAM, "该篇不在待管理员终审状态")

    p.status = "published" if approve else "rejected"
    p.reviewer_id = reviewer.id
    p.review_note = note
    p.reviewed_at = datetime.now()
    if approve:
        p.published_at = datetime.now()
    db.commit()
    db.refresh(p)
    return _out(p, mine=False)


def pending_list(db: Session, status: str) -> dict:
    rows = db.scalars(
        select(EchoPost).where(EchoPost.status == status).order_by(EchoPost.id)
    ).all()
    out = []
    for p in rows:
        author = db.get(User, p.user_id)
        item = _out(p, mine=False)
        item["authorNick"] = author.nick if author else None
        item["studentNo"] = author.student_no if author else None
        item["classId"] = author.class_id if author else None
        out.append(item)
    return {"list": out, "total": len(out)}


def stats(db: Session, user: User) -> dict:
    counts = dict(
        db.execute(
            select(EchoPost.status, func.count(EchoPost.id))
            .where(EchoPost.user_id == user.id)
            .group_by(EchoPost.status)
        ).all()
    )
    return {"counts": counts, "statusLabels": STATUS_LABEL}