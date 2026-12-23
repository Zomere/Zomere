"""心绪湖（S-C / S-G）：情绪天气与私人日记。

★ 隐私红线（接口文档第五节 / 需求单 K4 K5 K7）：
本文件是 `mood_logs` / `diary` 两表**唯一**允许访问的入口。
- userId 一律从 token 解出，接口不接受任何外部传入的 userId；
- `app/api/teacher.py` 不得 import 本文件、不得 import 这两张表；
- 任何导出、日志都不得带出正文。

这两张表的内容**永远不进教师端**，不管学校怎么勾选。需求单 K7 若勾"纳入教师端"，
需要单独评审并修改本节与教师端路由的隔离规则——不是改个参数就行。
"""
from datetime import date, datetime, timedelta

from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.core.errors import BizCode, BizError
from app.models import Diary, MoodLog, User

# 情绪天气固定选项（前端一致）
MOODS = [
    {"key": "sunny", "label": "晴", "desc": "今天心里是亮的"},
    {"key": "cloudy", "label": "多云", "desc": "有点闷，但还过得去"},
    {"key": "rainy", "label": "小雨", "desc": "有点低落"},
    {"key": "storm", "label": "暴雨", "desc": "很难受"},
    {"key": "rainbow", "label": "雨后", "desc": "难受过后，缓过来了"},
]

MAX_DIARY = 5000


# ───────────────────── 情绪天气 ─────────────────────


def log_mood(db: Session, user: User, mood_key: str, at: datetime | None = None) -> dict:
    if mood_key not in {m["key"] for m in MOODS}:
        raise BizError(BizCode.BAD_PARAM, "情绪选项不存在")

    when = at or datetime.now()
    # 一天一条：同日重复记录视为覆盖（不堆同一情绪）
    day_start = datetime.combine(when.date(), datetime.min.time())
    day_end = day_start + timedelta(days=1)
    existing = db.scalar(
        select(MoodLog).where(
            MoodLog.user_id == user.id,
            MoodLog.at >= day_start,
            MoodLog.at < day_end,
        )
    )
    if existing:
        existing.mood_key = mood_key
        existing.at = when
    else:
        db.add(MoodLog(user_id=user.id, mood_key=mood_key, at=when))
    db.commit()
    return {"moodKey": mood_key, "at": when.isoformat(sep=" ")}


def my_moods(db: Session, user: User, days: int = 30) -> dict:
    """我的情绪天气（仅本人可见）。"""
    since = datetime.now() - timedelta(days=days)
    rows = db.scalars(
        select(MoodLog)
        .where(MoodLog.user_id == user.id, MoodLog.at >= since)
        .order_by(MoodLog.at.desc())
    ).all()

    label = {m["key"]: m["label"] for m in MOODS}

    # 按天聚合，供前后端画周视图
    by_day: dict[str, str] = {}
    for r in rows:
        by_day.setdefault(r.at.date().isoformat(), r.mood_key)

    counts = dict(
        db.execute(
            select(MoodLog.mood_key, func.count(MoodLog.id))
            .where(MoodLog.user_id == user.id, MoodLog.at >= since)
            .group_by(MoodLog.mood_key)
        ).all()
    )

    return {
        "options": MOODS,
        "list": [
            {
                "moodKey": r.mood_key,
                "label": label.get(r.mood_key, r.mood_key),
                "at": r.at.isoformat(sep=" "),
            }
            for r in rows
        ],
        "byDay": [
            {"date": d, "moodKey": k, "label": label.get(k, k)}
            for d, k in sorted(by_day.items(), reverse=True)
        ],
        "counts": counts,
        "total": len(rows),
        # 明确告知前端：这份数据教师不可见
        "visibility": "self_only",
    }


# ───────────────────── 私人日记 ─────────────────────


def create_diary(db: Session, user: User, text: str) -> dict:
    text = (text or "").strip()
    if not text:
        raise BizError(BizCode.BAD_PARAM, "内容不能为空")
    if len(text) > MAX_DIARY:
        raise BizError(BizCode.BAD_PARAM, f"内容不超过 {MAX_DIARY} 字")

    row = Diary(user_id=user.id, text=text)
    db.add(row)
    db.commit()
    db.refresh(row)
    return {
        "id": row.id,
        "text": row.text,
        "at": row.at.isoformat(sep=" ") if row.at else None,
        "visibility": "self_only",
    }


def my_diaries(db: Session, user: User, page: int = 1, page_size: int = 20) -> dict:
    """我的私人笔记（仅本人可见）。"""
    page = max(1, page)
    page_size = min(100, max(1, page_size))
    total = db.scalar(
        select(func.count(Diary.id)).where(Diary.user_id == user.id)
    ) or 0
    rows = db.scalars(
        select(Diary)
        .where(Diary.user_id == user.id)
        .order_by(Diary.id.desc())
        .offset((page - 1) * page_size)
        .limit(page_size)
    ).all()
    return {
        "list": [
            {
                "id": r.id,
                "text": r.text,
                "at": r.at.isoformat(sep=" ") if r.at else None,
            }
            for r in rows
        ],
        "total": total,
        "page": page,
        "pageSize": page_size,
        "visibility": "self_only",
    }


def delete_diary(db: Session, user: User, diary_id: int) -> dict:
    row = db.get(Diary, diary_id)
    if not row or row.user_id != user.id:
        raise BizError(BizCode.FORBIDDEN, "无权删除这篇笔记")
    db.delete(row)
    db.commit()
    return {"id": diary_id, "deleted": True}


# ───────────────────── 心绪湖概览 ─────────────────────


def overview(db: Session, user: User) -> dict:
    """心绪湖页面顶部：今日情绪 + 本周记录天数 + 笔记数。"""
    today = date.today()
    day_start = datetime.combine(today, datetime.min.time())
    today_mood = db.scalar(
        select(MoodLog).where(
            MoodLog.user_id == user.id,
            MoodLog.at >= day_start,
            MoodLog.at < day_start + timedelta(days=1),
        )
    )
    week_start = datetime.now() - timedelta(days=7)
    week_days = db.scalar(
        select(func.count(func.distinct(func.date(MoodLog.at)))).where(
            MoodLog.user_id == user.id, MoodLog.at >= week_start
        )
    ) or 0
    diary_cnt = db.scalar(
        select(func.count(Diary.id)).where(Diary.user_id == user.id)
    ) or 0

    label = {m["key"]: m["label"] for m in MOODS}
    return {
        "options": MOODS,
        "today": (
            {
                "moodKey": today_mood.mood_key,
                "label": label.get(today_mood.mood_key, today_mood.mood_key),
                "at": today_mood.at.isoformat(sep=" ") if today_mood.at else None,
            }
            if today_mood
            else None
        ),
        "weekDays": int(week_days),
        "diaryCount": int(diary_cnt),
        "visibility": "self_only",
        "notice": "情绪天气与私人笔记只有你自己能看到，老师在任何模式下都看不到。",
    }