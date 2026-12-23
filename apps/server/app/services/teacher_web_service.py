"""教师端网页（Vue3）专用 DTO 映射与数据范围服务。

命名、结构与学生端接口保持一致：{code:0,msg,data} 包裹、list/items 双键、
fields 驼峰、列表统一 Page<T> = {list,total,page,pageSize,updatedAt}。

隐私红线：本模块**不引用** MoodLog / Diary / SelfEval 原文，
只从作业、答题、剧情、回响审核链等业务表取教学数据。
"""
from datetime import datetime

from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.core.security import teacher_class_ids
from app.models import (
    Assignment,
    Bond,
    Checkin,
    Class,
    ClassTeacher,
    EchoPost,
    EventLog,
    ExportLog,
    Profile,
    Question,
    QuizRecord,
    Score,
    StoryEvent,
    StoryProgress,
    StoryState,
    Submission,
    User,
    WeeklyTask,
)


def iso(v) -> str | None:
    return v.isoformat(sep=" ") if isinstance(v, datetime) else v


def normalized_paging(page: int | None, page_size: int | None) -> tuple[int, int]:
    return max(1, int(page or 1)), min(500, max(1, int(page_size or 20)))


def paged(items: list, page: int, page_size: int, updated_at: str | None = None) -> dict:
    start = (page - 1) * page_size
    return {
        "list": items[start : start + page_size],
        "total": len(items),
        "page": page,
        "pageSize": page_size,
        "updatedAt": updated_at or iso(datetime.now()),
    }


def scope_ids(db: Session, user: User) -> list[str]:
    return teacher_class_ids(db, user)


def class_names(db: Session) -> dict[str, str]:
    return {c.class_id: c.name for c in db.scalars(select(Class)).all()}


def students_in(db: Session, user: User | None, class_id: str | None = None) -> list[User]:
    ids = scope_ids(db, user) if user is not None else [c.class_id for c in db.scalars(select(Class)).all()]
    if class_id:
        ids = [c for c in ids if c == class_id]
    if not ids:
        return []
    return list(
        db.scalars(
            select(User)
            .where(User.role == "student", User.class_id.in_(ids))
            .order_by(User.class_id, User.student_no)
        ).all()
    )


def student_dto(db: Session, s: User, names: dict[str, str] | None = None) -> dict:
    names = names if names is not None else class_names(db)
    data = _score_of(db, s.id)
    stars = _stars_of(db, s.id)
    week = db.scalar(
        select(StoryProgress.current_week).where(StoryProgress.user_id == s.id).limit(1)
    ) or _last_story_week(db, s.id)
    return {
        "id": str(s.id),
        "name": s.real_name or s.nick or "旅人",
        "studentNo": s.student_no or "",
        "classId": s.class_id or "",
        "className": names.get(s.class_id or "", s.class_id or ""),
        "heroName": s.nick or "",
        "avatarIndex": (ord((s.hero_id or "h1")[-1]) % 8) + 1,
        "status": "在学" if s.active else "已退出",
        "currentWeek": int(week or 1),
        "currentLevel": min(14, max(1, int(week or 1))),
        "chapter": f"第 {week or 1} 周",
        "progress": round((data["total"] or 0), 1),
        "totalScore": round(data["total"] or 0, 1),
        "stars": stars,
        "updatedAt": iso(s.updated_at) or iso(s.created_at) or "",
    }


def _score_of(db: Session, user_id: int) -> dict:
    row = db.scalar(
        select(Score).where(Score.user_id == user_id).order_by(Score.id.desc()).limit(1)
    )
    if not row:
        return {"star": 0.0, "story": 0.0, "hw": 0.0, "total": 0.0}
    return {
        "star": row.star_score or 0.0,
        "story": row.story_score or 0.0,
        "hw": row.hw_score or 0.0,
        "total": row.total or 0.0,
    }


def _stars_of(db: Session, user_id: int) -> int:
    return int(
        db.scalar(
            select(func.count(func.distinct(QuizRecord.term))).where(
                QuizRecord.user_id == user_id,
                QuizRecord.correct.is_(True),
                QuizRecord.source == "tower",
            )
        )
        or 0
    )


def _last_story_week(db: Session, user_id: int) -> int | None:
    return db.scalar(
        select(StoryState.week)
        .where(StoryState.user_id == user_id, StoryState.week.is_not(None))
        .order_by(StoryState.week.desc())
        .limit(1)
    )


def class_dto(db: Session, c: Class, students: list[User] | None = None) -> dict:
    students = students if students is not None else students_in(db, None, c.class_id)  # type: ignore[arg-type]
    teacher = db.scalar(
        select(User.real_name)
        .join(ClassTeacher, ClassTeacher.user_id == User.id)
        .where(ClassTeacher.class_id == c.class_id)
        .limit(1)
    )
    active = sum(1 for s in students if s.active)
    completion = round(active * 100 / len(students), 1) if students else 0.0
    return {
        "id": c.class_id,
        "name": c.name,
        "grade": c.grade or "",
        "teacherName": teacher or "未分配",
        "studentCount": len(students),
        "activeCount": active,
        "completionRate": completion,
        "updatedAt": iso(c.updated_at) or "",
    }


def homework_dto(db: Session, a: Assignment) -> dict:
    subs = db.scalars(select(Submission).where(Submission.assignment_id == a.id)).all()
    students = db.scalar(
        select(func.count(func.distinct(User.id))).where(
            User.class_id == a.class_id, User.role == "student"
        )
    ) or 0
    teacher = db.get(User, a.created_by or 0)
    status = {"draft": "草稿", "published": "已发布", "closed": "已截止"}.get(a.status, "草稿")
    return {
        "id": str(a.id),
        "title": a.title,
        "requirement": a.desc or "",
        "classIds": [a.class_id],
        "weekNo": int(a.term or 0) if (a.term or "").isdigit() else 0,
        "openAt": iso(a.released_at) or "",
        "dueAt": iso(a.deadline) or "",
        "status": status,
        "createdBy": teacher.real_name if teacher else "",
        "submittedCount": len(subs),
        "totalCount": students,
        "canManage": True,
        "submitTypes": (
            (["text"] if a.type in ("text", "both") else [])
            + (["photo"] if a.type in ("image", "both") else [])
        ),
        "scopeMode": "class",
        "studentIds": [],
        "updatedAt": iso(a.updated_at) or "",
    }


def submission_dto(db: Session, sub: Submission) -> dict:
    a = db.get(Assignment, sub.assignment_id)
    s = db.get(User, sub.user_id)
    names = class_names(db)
    status = "已提交" if sub.status == "pending" else ("逾期" if sub.status == "rejected" else "已提交")
    review = {"pending": "待批阅", "approved": "已批阅", "rejected": "已退回"}.get(sub.status, "待批阅")
    history = [
        {"time": iso(h.get("at")) or "", "action": h.get("status") or "", "note": h.get("note") or ""}
        for h in (sub.review_history or [])
        if isinstance(h, dict)
    ]
    return {
        "id": str(sub.id),
        "homeworkId": str(sub.assignment_id),
        "homeworkTitle": a.title if a else "",
        "studentId": str(sub.user_id),
        "studentName": (s.real_name if s else "") or "",
        "studentNo": (s.student_no if s else "") or "",
        "classId": (s.class_id if s else "") or "",
        "className": names.get((s.class_id if s else "") or "", ""),
        "type": "photo" if (a and a.type in ("image", "both")) else "text",
        "content": sub.text or "",
        "imageUrls": sub.image_urls or [],
        "submittedAt": iso(sub.submitted_at),
        "status": status,
        "feedback": sub.review_note or "",
        "reviewStatus": review,
        "excellent": sub.grade == "excellent",
        "grade": sub.grade or "",
        "score": sub.score,
        "gradedBy": str(sub.reviewed_by or ""),
        "gradedAt": iso(sub.reviewed_at),
        "history": history,
    }


def reflection_dto(db: Session, p: EchoPost) -> dict:
    s = db.get(User, p.user_id)
    names = class_names(db)
    status_map = {
        "draft": "待审核",
        "pending_teacher": "待审核",
        "pending_admin": "已推荐待超管审",
        "published": "已公开(全校)" if p.scope == "school" else "已通过(班级)",
        "rejected": "未通过",
    }
    label_map = {
        "pending_teacher": "待教师推荐",
        "pending_admin": "待超管审",
        "published": "已公开" if p.scope == "school" else "本班公开",
        "rejected": "未通过",
    }
    return {
        "id": str(p.id),
        "studentId": str(p.user_id),
        "studentName": (s.real_name if s else "") or "",
        "classId": (s.class_id if s else "") or "",
        "className": names.get((s.class_id if s else "") or "", ""),
        "title": (p.text or "")[:24],
        "content": p.text,
        "applyPublicAt": iso(p.created_at) or "",
        "likes": p.like_count or 0,
        "status": status_map.get(p.status, "待审核"),
        "statusCode": p.status,
        "statusLabel": label_map.get(p.status, status_map.get(p.status, "待审核")),
        "scope": "全校" if p.scope == "school" else "班级",
        "scopeLabel": "全校" if p.scope == "school" else "本班",
        "audits": [
            {
                "operator": "教师",
                "role": "teacher",
                "time": iso(p.reviewed_at) or "",
                "action": p.status,
                "opinion": p.review_note or "",
            }
        ] if p.reviewed_at else [],
        "notice": "仅展示学生主动申请公开的内容；草稿原文不进入教师端。",
    }


def answer_dto(db: Session, r: QuizRecord) -> dict:
    q = db.get(Question, int(r.q_id)) if r.q_id.isdigit() else None
    if q is None:
        q = db.scalar(select(Question).where(Question.q_id == r.q_id).limit(1))
    s = db.get(User, r.user_id)
    names = class_names(db)
    status = "未作答"
    if r.expired:
        status = "过期未答"
    elif r.answered_at:
        status = "已完成"
    return {
        "id": str(r.id),
        "studentId": str(r.user_id),
        "studentName": (s.real_name if s else "") or "",
        "studentNo": (s.student_no if s else "") or "",
        "classId": (s.class_id if s else "") or "",
        "className": names.get((s.class_id if s else "") or "", ""),
        "question": {
            "id": r.q_id,
            "source": r.source,
            "levelNo": int(r.term or 0) if (r.term or "").isdigit() else 0,
            "weekNo": r.week or 0,
            "knowledgePoint": (q.topic if q else "") or "",
            "stem": (q.question if q else "") or "",
            "options": (q.options if q else []) or [],
            "answerIndex": (q.answer if q else None),
            "analysis": (q.explain if q else "") or "",
            "version": str(q.version) if q else "",
            "updatedAt": iso(q.updated_at) if q else "",
            "node": (q.event_id if q else "") or "",
        },
        "selectedIndex": r.answer,
        "correct": bool(r.correct) if r.answered_at else None,
        "answeredAt": iso(r.answered_at),
        "durationSec": round((r.duration_ms or 0) / 1000, 1) if r.duration_ms else None,
        "status": status,
        "pushedAt": iso(r.pushed_at),
        "expireAt": None,
        "windowWeeks": 0,
        "suddenFlag": False,
        "earnedStars": 1 if r.correct else 0,
    }


def story_dto(db: Session, e: StoryEvent, s: User, done: bool) -> dict:
    names = class_names(db)
    return {
        "id": f"{s.id}:{e.event_id}",
        "studentId": str(s.id),
        "studentName": s.real_name or "",
        "classId": s.class_id or "",
        "className": names.get(s.class_id or "", ""),
        "weekNo": e.week or 0,
        "title": e.title,
        "openAt": "",
        "unlockAt": "",
        "completed": done,
        "completedAt": "" if not done else iso(e.created_at),
        "status": "已完成" if done else "进行中",
        "chapter": e.week_code or "",
        "stoppedAt": None,
        "suddenFlag": False,
    }


def checkin_dto(db: Session, s: User) -> dict:
    rows = db.scalars(
        select(EventLog).where(EventLog.user_id == s.id, EventLog.type == "story")
    ).all()
    weeks = sorted({r.week for r in rows if r.week is not None})
    names = class_names(db)
    return {
        "studentId": str(s.id),
        "studentName": s.real_name or "",
        "studentNo": s.student_no or "",
        "classId": s.class_id or "",
        "className": names.get(s.class_id or "", ""),
        "checkinCount": len(rows),
        "completedWeeks": weeks,
        "lastCheckinAt": iso(max((r.created_at for r in rows), default=None)),
    }


def trend_dto(db: Session, s: User) -> dict:
    records = db.scalars(select(QuizRecord).where(QuizRecord.user_id == s.id)).all()
    buckets: dict[str, list[bool]] = {}
    for r in records:
        key = f"第 {r.week or '?'} 周"
        buckets.setdefault(key, []).append(bool(r.correct))
    accuracy = [
        {"name": k, "value": round(sum(v) * 100 / len(v), 1)} for k, v in buckets.items()
    ]
    score = _score_of(db, s.id)
    participation = [
        {"name": "平时分", "value": round(score["total"], 1)},
        {"name": "能力星", "value": _stars_of(db, s.id)},
    ]
    return {
        "studentId": str(s.id),
        "completionRate": round(score["total"], 1),
        "accuracy": accuracy,
        "participation": participation,
    }


def class_stat_dto(db: Session, c: Class) -> dict:
    students = students_in(db, None, c.class_id)  # type: ignore[arg-type]
    scores = [_score_of(db, s.id)["total"] for s in students]
    avg = round(sum(scores) / len(scores), 1) if scores else 0.0
    dist = [
        {"name": "优秀", "value": sum(1 for x in scores if x >= 90)},
        {"name": "良好", "value": sum(1 for x in scores if 75 <= x < 90)},
        {"name": "合格", "value": sum(1 for x in scores if 60 <= x < 75)},
        {"name": "待改进", "value": sum(1 for x in scores if x < 60)},
    ]
    return {
        "classId": c.class_id,
        "className": c.name,
        "completionRate": round(sum(1 for x in scores if x >= 60) * 100 / len(scores), 1) if scores else 0.0,
        "avgScore": avg,
        "studentCount": len(students),
        "rank": 0,
        "scoreDist": dist,
        "weekTrend": [],
    }


def teacher_dto(db: Session, u: User) -> dict:
    classes = db.scalars(
        select(ClassTeacher.class_id).where(ClassTeacher.user_id == u.id)
    ).all()
    return {
        "id": str(u.id),
        "name": u.real_name or "",
        "staffNo": u.employee_no or "",
        "username": u.employee_no or u.real_name or "",
        "phone": u.phone or "",
        "email": u.email or "",
        "status": "启用" if u.active else "停用",
        "classIds": list(classes),
        "course": "",
        "weekRange": "",
        "createdAt": iso(u.created_at) or "",
        "updatedAt": iso(u.updated_at) or "",
        "createdBy": "",
        "lastResetAt": None,
    }


def report_dto(db: Session, report_type: str, scope: str, rows: list[list]) -> dict:
    columns_map = {
        "learning": ["学生", "学号", "班级", "平时分", "能力星"],
        "answers": ["学生", "题目", "结果", "作答时间"],
        "homework": ["学生", "作业", "状态", "提交时间"],
        "scores": ["学生", "星数分", "剧情分", "作业分", "总分"],
        "reflections": ["学生", "内容摘要", "状态", "申请时间"],
        "summary": ["班级", "人数", "平均分", "完成率"],
        "checkins": ["学生", "签到次数", "完成周次", "最近签到"],
    }
    return {
        "title": f"栖光镇 · {report_type} 报表",
        "columns": columns_map.get(report_type, ["项目", "值"]),
        "rows": rows,
        "scope": scope,
        "generatedAt": iso(datetime.now()),
        "note": "导出内容不含情绪记录、私人笔记与自评原文。",
    }
