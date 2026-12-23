"""教师端与管理员端业务服务。

依据《教师端功能与数据需求确认单 V2.0》A~L 类中标注「本期需要」的项。
只做本期需要的，暂不做班级排名与群体统计（E13/E14 明确暂不做）。

★ 隐私红线：本文件**不得** import `mood_logs` / `diary`。
情绪天气与私人日记仅学生本人可见（K4/K5），教师任何模式都不可见。
"""
from datetime import datetime, timedelta

from sqlalchemy import distinct, func, select
from sqlalchemy.orm import Session

from app.core.errors import BizCode, BizError
from app.models import (
    Assignment,
    Checkin,
    Class,
    ClassRoster,
    ClassTeacher,
    EchoPost,
    Question,
    QuizRecord,
    StoryEvent,
    StoryProgress,
    StoryState,
    Submission,
    User,
)
from app.services import score_service

NPC_NAME = {
    "ada": "阿达",
    "xiaolin": "小林",
    "azhe": "阿哲",
    "xiaoman": "小满",
    "nanqiao": "南乔",
    "wenshan": "闻山",
    "xingye": "星野",
    "zhiyuan": "知远",
}


def allowed_class_ids(db: Session, user: User) -> list[str]:
    """教师可见班级范围（A9 / K1）。管理员返回全部。"""
    if user.role == "admin":
        return list(db.scalars(select(Class.class_id)).all())
    return list(
        db.scalars(
            select(ClassTeacher.class_id).where(ClassTeacher.user_id == user.id)
        ).all()
    )


def assert_class(db: Session, user: User, class_id: str) -> None:
    if class_id not in allowed_class_ids(db, user):
        raise BizError(BizCode.FORBIDDEN, "只能查看本人所授班级")


def class_students(db: Session, class_id: str) -> list[User]:
    return list(
        db.scalars(
            select(User)
            .where(User.class_id == class_id, User.role == "student")
            .order_by(User.student_no)
        ).all()
    )


# ───────────────────── 学生列表与概况（A 类） ─────────────────────


def _last_active(db: Session, user_id: int) -> datetime | None:
    """数据最后更新时间（A8）。

    ★ 不能只看 `users.updated_at`——学生答题、交作业、推进剧情时该字段不会变，
    那样显示的是「档案被改的时间」而不是「最后学习的时间」，是错的。
    这里取四张业务表的最大时间，都取不到才退回账号本身的更新时间。
    """
    candidates: list[datetime] = []

    for q in (
        select(func.max(QuizRecord.answered_at)).where(QuizRecord.user_id == user_id),
        select(func.max(Submission.submitted_at)).where(Submission.user_id == user_id),
        select(func.max(StoryState.done_at)).where(
            StoryState.user_id == user_id, StoryState.done_at.is_not(None)
        ),
        select(func.max(Checkin.at)).where(Checkin.user_id == user_id),
    ):
        t = db.scalar(q)
        if t:
            candidates.append(t)

    if candidates:
        return max(candidates)

    user = db.get(User, user_id)
    return user.updated_at if user else None


def student_overview(
    db: Session,
    class_id: str,
    keyword: str | None = None,
    active_only: bool = False,
    sort: str = "studentNo",
    order: str = "asc",
    min_stars: int | None = None,
    week_from: int | None = None,
    week_to: int | None = None,
) -> dict:
    """本班学生名单 + 学习概况。

    对应 A1/A2/A3/A5/A6/A7/A8，并支持 H2 搜索、H5 周次筛选、
    H6 状态筛选、H10 排序、H11 组合条件、H12 结果条数。
    """
    q = select(User).where(User.class_id == class_id, User.role == "student")
    if active_only:
        q = q.where(User.active.is_(True))
    students = list(db.scalars(q.order_by(User.student_no)).all())

    roster = {
        r.student_no: r.name
        for r in db.scalars(
            select(ClassRoster).where(ClassRoster.class_id == class_id)
        ).all()
    }

    if keyword:
        kw = keyword.strip()
        students = [
            s for s in students
            if kw in (s.real_name or "") or kw in (s.student_no or "")
            or kw in (s.nick or "")
        ]

    out = []
    latest: datetime | None = None
    for s in students:
        data = score_service.compute(db, s.id, class_id)
        ex = data["_extra"]

        cur_week = db.scalar(
            select(StoryState.week)
            .where(StoryState.user_id == s.id, StoryState.week.is_not(None))
            .order_by(StoryState.week.desc())
            .limit(1)
        )
        # A8 数据最后更新时间：取答题/作业/剧情/打卡四表的最大时间
        last_act = _last_active(db, s.id)
        if last_act and (latest is None or last_act > latest):
            latest = last_act

        out.append(
            {
                "userId": s.id,
                "studentNo": s.student_no,
                "realName": s.real_name or roster.get(s.student_no or ""),
                "nick": s.nick,
                "heroId": s.hero_id,
                "avatar": s.avatar,
                "classId": s.class_id,
                "active": s.active,
                "stars": ex["stars"],
                "starTotal": score_service.STAR_TOTAL,
                "weekDone": ex["done_weeks"],
                "weekOpen": ex["opened_weeks"],
                "hwApproved": ex["hw_approved"],
                "hwTotal": ex["hw_total"],
                "totalScore": data["total"],
                "currentWeek": cur_week,
                "lastActiveAt": last_act.isoformat(sep=" ") if last_act else None,
            }
        )

    # ── H11 组合条件：星数下限 ──
    if min_stars is not None:
        out = [x for x in out if x["stars"] >= min_stars]

    # ── H5 周次范围筛选（按当前周次）──
    if week_from is not None:
        out = [x for x in out if (x["currentWeek"] or 0) >= week_from]
    if week_to is not None:
        out = [x for x in out if (x["currentWeek"] or 0) <= week_to]

    # ── H10 排序 ──
    sort_key = {
        "studentNo": lambda x: x["studentNo"] or "",
        "name": lambda x: x["realName"] or "",
        "stars": lambda x: x["stars"],
        "progress": lambda x: x["weekDone"],
    }.get(sort, lambda x: x["studentNo"] or "")
    out.sort(key=sort_key, reverse=(order == "desc"))

    return {
        "list": out,
        "total": len(out),
        "classId": class_id,
        "lastUpdatedAt": latest.isoformat(sep=" ") if latest else None,
        "serverNow": datetime.now().isoformat(sep=" "),
        "filters": {
            "keyword": keyword,
            "activeOnly": active_only,
            "sort": sort,
            "order": order,
            "minStars": min_stars,
            "weekFrom": week_from,
            "weekTo": week_to,
        },
    }


def student_detail(db: Session, class_id: str, user_id: int) -> dict:
    """单个学生详情（A4）。

    只返回学习类数据；情绪与私人日记**不在其中**（K4/K5）。
    """
    s = db.get(User, user_id)
    if not s or s.class_id != class_id or s.role != "student":
        raise BizError(BizCode.BAD_PARAM, "该学生不在本班")

    data = score_service.compute(db, s.id, class_id)
    ex = data["_extra"]

    # 剧情完成情况（D 类）
    weeks_done = db.scalar(
        select(func.count(distinct(StoryState.week))).where(
            StoryState.user_id == s.id,
            StoryState.done_at.is_not(None),
            StoryState.week.is_not(None),
        )
    ) or 0
    segments_done = db.scalar(
        select(func.count(StoryState.id)).where(
            StoryState.user_id == s.id, StoryState.done_at.is_not(None)
        )
    ) or 0

    # 答题（B/C 类）
    quiz_total = db.scalar(
        select(func.count(QuizRecord.id)).where(QuizRecord.user_id == s.id)
    ) or 0
    quiz_correct = db.scalar(
        select(func.count(QuizRecord.id)).where(
            QuizRecord.user_id == s.id, QuizRecord.correct.is_(True)
        )
    ) or 0

    # 作业（F 类）
    subs = list(
        db.scalars(select(Submission).where(Submission.user_id == s.id)).all()
    )
    hw_approved = sum(1 for x in subs if x.status == "approved")
    hw_pending = sum(1 for x in subs if x.status == "pending")

    return {
        "userId": s.id,
        "studentNo": s.student_no,
        "realName": s.real_name,
        "nick": s.nick,
        "heroId": s.hero_id,
        "active": s.active,
        "score": {
            "total": data["total"],
            "starScore": data["star_score"],
            "storyScore": data["story_score"],
            "hwScore": data["hw_score"],
            "weights": data["weights"],
            "weightText": data["weight_text"],
            "parts": data["parts"],
            "ruleText": data["rule_text"],
        },
        "story": {
            "segmentsDone": int(segments_done),
            "weeksDone": int(weeks_done),
            "weeksOpen": ex["opened_weeks"],
        },
        "quiz": {
            "answered": int(quiz_total),
            "correct": int(quiz_correct),
            "correctRate": round(quiz_correct / quiz_total, 4) if quiz_total else 0.0,
            "starsSolved": ex["stars"],
        },
        "homework": {
            "submitted": len(subs),
            "approved": hw_approved,
            "pending": hw_pending,
        },
        # 明确告知前端：教师端看不到情绪与日记
        "privateFieldsVisible": False,
    }


# ───────────────────── 答题情况（B / C 类） ─────────────────────


def class_quiz_detail(
    db: Session,
    class_id: str,
    source: str | None = None,
    week: int | None = None,
    user_id: int | None = None,
    only_wrong: bool = False,
) -> dict:
    """本班答题明细。

    对应 B1~B14 / C1~C12：按类型分开（C12）、按周筛选、可只看错题。
    题面、选项、正确答案与解析一并给出，便于讲评（B5/B6）。
    """
    students = {s.id: s for s in class_students(db, class_id)}
    if not students:
        return {"list": [], "total": 0, "summary": {}}

    ids = list(students.keys())
    q = select(QuizRecord).where(QuizRecord.user_id.in_(ids))
    if source:
        q = q.where(QuizRecord.source == source)
    if week is not None:
        q = q.where(QuizRecord.week == week)
    if user_id:
        q = q.where(QuizRecord.user_id == user_id)
    if only_wrong:
        q = q.where(QuizRecord.correct.is_(False))

    recs = list(db.scalars(q.order_by(QuizRecord.answered_at.desc()).limit(1000)).all())

    # 一次性取题库，避免 N+1
    qids = {r.q_id for r in recs}
    questions = {
        x.q_id: x
        for x in db.scalars(select(Question).where(Question.q_id.in_(qids))).all()
    } if qids else {}

    out = []
    for r in recs:
        s = students.get(r.user_id)
        qq = questions.get(r.q_id)
        out.append(
            {
                "userId": r.user_id,
                "realName": s.real_name if s else None,
                "studentNo": s.student_no if s else None,
                "qId": r.q_id,
                "source": r.source,
                "term": r.term,
                "week": r.week,
                "topic": qq.topic if qq else None,
                "question": qq.question if qq else None,
                "options": qq.options if qq else None,
                "correctAnswer": qq.answer if qq else None,
                "explain": qq.explain if qq else None,
                "answer": r.answer,
                "correct": bool(r.correct),
                "tries": r.tries,
                "durationMs": r.duration_ms,
                "answeredAt": r.answered_at.isoformat(sep=" ") if r.answered_at else None,
            }
        )

    tower = [x for x in out if x["source"] == "tower"]
    npc = [x for x in out if x["source"] == "npc"]

    def rate(items: list) -> float:
        return round(sum(1 for x in items if x["correct"]) / len(items), 4) if items else 0.0

    return {
        "list": out,
        "total": len(out),
        "summary": {
            "towerAnswered": len(tower),
            "towerCorrectRate": rate(tower),
            "npcAnswered": len(npc),
            "npcCorrectRate": rate(npc),
        },
    }


def unanswered(db: Session, class_id: str, source: str = "tower") -> dict:
    """未作答清单（B13）。

    只针对服务端题库里已启用的题目；没有题目记录的学生不误判。
    """
    students = class_students(db, class_id)
    questions = list(
        db.scalars(
            select(Question).where(Question.source == source, Question.enabled.is_(True))
        ).all()
    )
    if not students or not questions:
        return {"list": [], "total": 0}

    answered = {
        (r.user_id, r.q_id)
        for r in db.scalars(
            select(QuizRecord).where(
                QuizRecord.user_id.in_([s.id for s in students])
            )
        ).all()
    }

    out = []
    for s in students:
        missing = [q for q in questions if (s.id, q.q_id) not in answered]
        if missing:
            out.append(
                {
                    "userId": s.id,
                    "realName": s.real_name,
                    "studentNo": s.student_no,
                    "missingCount": len(missing),
                    "missing": [
                        {"qId": q.q_id, "term": q.term, "topic": q.topic}
                        for q in missing[:20]
                    ],
                }
            )
    return {"list": out, "total": len(out), "questionTotal": len(questions)}


# ───────────────────── 剧情与签到（D 类） ─────────────────────


def class_story_progress(db: Session, class_id: str) -> dict:
    """本班剧情进度（D1/D2/D5/D6/D7）。

    签到不单设，剧情完成即签到（M1 / D2 / L12）。
    """
    students = class_students(db, class_id)
    total_events = db.scalar(
        select(func.count(StoryEvent.id)).where(StoryEvent.is_year.is_(True))
    ) or 0

    out = []
    for s in students:
        done = db.scalar(
            select(func.count(StoryState.id)).where(
                StoryState.user_id == s.id, StoryState.done_at.is_not(None)
            )
        ) or 0
        weeks = db.scalar(
            select(func.count(distinct(StoryState.week))).where(
                StoryState.user_id == s.id,
                StoryState.done_at.is_not(None),
                StoryState.week.is_not(None),
            )
        ) or 0

        # 未完成周次清单（D7）：已完成周之后的周
        done_week_nums = set(
            db.scalars(
                select(StoryState.week).where(
                    StoryState.user_id == s.id,
                    StoryState.done_at.is_not(None),
                    StoryState.week.is_not(None),
                )
            ).all()
        )
        max_week = max(done_week_nums) if done_week_nums else 0
        missing = [w for w in range(1, max_week + 1) if w not in done_week_nums]

        out.append(
            {
                "userId": s.id,
                "realName": s.real_name,
                "studentNo": s.student_no,
                "segmentsDone": int(done),
                "segmentsTotal": int(total_events),
                "weeksDone": int(weeks),
                "percent": round(done * 100 / total_events, 1) if total_events else 0.0,
                "currentWeek": max_week,
                "missingWeeks": missing[:20],
                # D2：签到状态 = 本周是否有剧情完成
                "signedThisWeek": bool(max_week and max_week in done_week_nums),
            }
        )

    return {"list": out, "total": len(out), "segmentsTotal": int(total_events)}


# ───────────────────── 作业（F 类） ─────────────────────


def class_assignments(db: Session, class_id: str) -> dict:
    """本班作业清单与提交统计（F1/F7/F13）。"""
    assigns = list(
        db.scalars(
            select(Assignment)
            .where(Assignment.class_id == class_id)
            .order_by(Assignment.id.desc())
        ).all()
    )
    students = class_students(db, class_id)
    now = datetime.now()

    out = []
    for a in assigns:
        subs = list(
            db.scalars(
                select(Submission).where(Submission.assignment_id == a.id)
            ).all()
        )
        submitted_ids = {x.user_id for x in subs}
        approved = sum(1 for x in subs if x.status == "approved")
        pending = sum(1 for x in subs if x.status == "pending")
        rejected = sum(1 for x in subs if x.status == "rejected")

        out.append(
            {
                "aId": a.a_id,
                "id": a.a_id,
                "title": a.title,
                "desc": a.desc,
                "term": a.term,
                "type": a.type,
                "status": a.status,
                "releasedAt": a.released_at.isoformat(sep=" ") if a.released_at else None,
                "deadline": a.deadline.isoformat(sep=" ") if a.deadline else None,
                "due": a.deadline.isoformat(sep=" ") if a.deadline else None,
                "expired": bool(a.deadline and now > a.deadline),
                "submittedCount": len(subs),
                "approvedCount": approved,
                "pendingCount": pending,
                "rejectedCount": rejected,
                "studentTotal": len(students),
                "unsubmittedCount": max(0, len(students) - len(submitted_ids)),
            }
        )
    return {"list": out, "total": len(out)}


def class_submissions(
    db: Session, class_id: str, status: str | None = None,
    a_id: str | None = None,
) -> dict:
    """本班作业提交明细（F7~F12）。"""
    assigns = {
        a.id: a
        for a in db.scalars(
            select(Assignment).where(Assignment.class_id == class_id)
        ).all()
    }
    if a_id:
        assigns = {k: v for k, v in assigns.items() if v.a_id == a_id}
    if not assigns:
        return {"list": [], "total": 0}

    q = select(Submission).where(Submission.assignment_id.in_(list(assigns.keys())))
    if status:
        q = q.where(Submission.status == status)
    subs = list(db.scalars(q.order_by(Submission.submitted_at.desc())).all())

    students = {u.id: u for u in class_students(db, class_id)}

    out = []
    for s in subs:
        a = assigns.get(s.assignment_id)
        stu = students.get(s.user_id)
        out.append(
            {
                "aId": a.a_id if a else None,
                "assignment_id": a.a_id if a else None,
                "id": a.a_id if a else None,
                "title": a.title if a else None,
                "userId": s.user_id,
                "realName": stu.real_name if stu else None,
                "studentNo": stu.student_no if stu else None,
                "nick": stu.nick if stu else None,
                "text": s.text,
                "imageUrls": s.image_urls or [],
                "image_urls": s.image_urls or [],
                "status": s.status,
                "reviewNote": s.review_note,
                "submittedAt": s.submitted_at.isoformat(sep=" ") if s.submitted_at else None,
                "reviewedAt": s.reviewed_at.isoformat(sep=" ") if s.reviewed_at else None,
            }
        )
    return {"list": out, "total": len(out)}


def unsubmitted(db: Session, class_id: str) -> dict:
    """未提交名单（F13）。只统计已发布作业。"""
    students = class_students(db, class_id)
    assigns = list(
        db.scalars(
            select(Assignment).where(
                Assignment.class_id == class_id,
                Assignment.status.in_(("published", "closed")),
            )
        ).all()
    )
    out = []
    for a in assigns:
        submitted = {
            s.user_id
            for s in db.scalars(
                select(Submission).where(Submission.assignment_id == a.id)
            ).all()
        }
        for s in students:
            if s.id not in submitted:
                out.append(
                    {
                        "aId": a.a_id,
                        "id": a.a_id,
                        "title": a.title,
                        "userId": s.id,
                        "realName": s.real_name,
                        "studentNo": s.student_no,
                        "deadline": a.deadline.isoformat(sep=" ") if a.deadline else None,
                    }
                )
    return {"list": out, "total": len(out)}


# ───────────────────── 教学提醒（I 类） ─────────────────────


def teaching_alerts(db: Session, class_id: str) -> dict:
    """教学提醒清单（I4/I5/I6/I7/I8/I9）。

    ★ 只作教学提示，**不构成心理评估或诊断**（K13）。
    全部基于客观行为数据（未完成周数、未提交作业、错题），不下判断。
    """
    students = class_students(db, class_id)
    if not students:
        return {"list": [], "total": 0, "disclaimer": _ALERT_DISCLAIMER}

    now = datetime.now()
    week_ago = now - timedelta(days=7)

    # 已发布作业
    assigns = list(
        db.scalars(
            select(Assignment).where(
                Assignment.class_id == class_id,
                Assignment.status.in_(("published", "closed")),
            )
        ).all()
    )

    out = []
    for s in students:
        items: list[dict] = []

        # I4 连续多周未完成：以剧情记录的最新周为基准，看是否久未推进
        last_done = db.scalar(
            select(func.max(StoryState.done_at)).where(
                StoryState.user_id == s.id, StoryState.done_at.is_not(None)
            )
        )
        if last_done and last_done < week_ago:
            gap = (now - last_done).days
            items.append(
                {"type": "no_recent_story", "level": "warn",
                 "text": f"已有 {gap} 天没有推进剧情"}
            )
        elif not last_done:
            items.append(
                {"type": "never_started", "level": "info", "text": "还没有开始剧情"}
            )

        # I7 作业未提交/逾期
        submitted = {
            x.assignment_id
            for x in db.scalars(
                select(Submission).where(Submission.user_id == s.id)
            ).all()
        }
        overdue = [
            a for a in assigns
            if a.id not in submitted and a.deadline and now > a.deadline
        ]
        if overdue:
            items.append(
                {"type": "hw_overdue", "level": "warn",
                 "text": f"有 {len(overdue)} 份作业已逾期未交",
                 "aIds": [a.a_id for a in overdue][:5]}
            )

        # I6 同一知识点反复答错
        wrong = list(
            db.scalars(
                select(QuizRecord).where(
                    QuizRecord.user_id == s.id, QuizRecord.correct.is_(False)
                )
            ).all()
        )
        if len(wrong) >= 3:
            terms = {w.term for w in wrong if w.term}
            items.append(
                {"type": "repeated_wrong", "level": "info",
                 "text": f"有 {len(wrong)} 次答错，涉及 {len(terms)} 个知识点",
                 "terms": sorted(terms)[:5]}
            )

        # I8 期末集中完成预警：同一周内完成的剧情段数异常多
        recent = db.scalar(
            select(func.count(StoryState.id)).where(
                StoryState.user_id == s.id,
                StoryState.done_at >= now - timedelta(days=2),
            )
        ) or 0
        if recent >= 10:
            items.append(
                {"type": "burst_completion", "level": "warn",
                 "text": f"近 2 天内集中完成了 {recent} 段剧情"}
            )

        if items:
            out.append(
                {
                    "userId": s.id,
                    "realName": s.real_name,
                    "studentNo": s.student_no,
                    "items": items,
                    "count": len(items),
                }
            )

    out.sort(key=lambda x: -x["count"])
    return {
        "list": out,
        "total": len(out),
        "disclaimer": _ALERT_DISCLAIMER,
    }


_ALERT_DISCLAIMER = (
    "以上仅为教学提示，依据学生的客观完成记录生成，"
    "不构成对学生心理状态的评估或诊断（K13）。是否需要跟进由教师自行判断。"
)


# ───────────────────── 回响墙审核（G 类） ─────────────────────


def echo_pending(db: Session, status: str, class_ids: list[str] | None = None) -> dict:
    """待审核感悟列表（G1~G4）。

    教师只能看到自己班里学生的投稿；管理员不限班级。
    """
    q = select(EchoPost).where(EchoPost.status == status)
    if class_ids is not None:
        # 先取本班学生 id，再过滤
        sids = list(
            db.scalars(
                select(User.id).where(User.class_id.in_(class_ids))
            ).all()
        )
        if not sids:
            return {"list": [], "total": 0}
        q = q.where(EchoPost.user_id.in_(sids))

    rows = list(db.scalars(q.order_by(EchoPost.id)).all())
    out = []
    for p in rows:
        author = db.get(User, p.user_id)
        out.append(
            {
                "id": p.id,
                "text": p.text,
                "status": p.status,
                "likeCount": p.like_count or 0,
                "authorNick": author.nick if author else None,
                "studentNo": author.student_no if author else None,
                "classId": author.class_id if author else None,
                "createdAt": p.created_at.isoformat(sep=" ") if p.created_at else None,
                "reviewNote": p.review_note,
            }
        )
    return {"list": out, "total": len(out)}


# ───────────────────── 导出（J 类） ─────────────────────


def export_student_detail(db: Session, class_id: str, user_id: int) -> dict:
    """学生个人学习明细（J1）。"""
    detail = student_detail(db, class_id, user_id)
    return {
        "title": "学生个人学习明细",
        "generatedAt": datetime.now().isoformat(sep=" "),
        "data": detail,
    }


def export_class_quiz(db: Session, class_id: str) -> dict:
    """本班答题完成情况表（J2）。"""
    students = class_students(db, class_id)
    total_q = db.scalar(
        select(func.count(Question.id)).where(
            Question.source == "tower", Question.enabled.is_(True)
        )
    ) or 0

    rows = []
    for s in students:
        answered = db.scalar(
            select(func.count(QuizRecord.id)).where(
                QuizRecord.user_id == s.id, QuizRecord.source == "tower"
            )
        ) or 0
        correct = db.scalar(
            select(func.count(QuizRecord.id)).where(
                QuizRecord.user_id == s.id,
                QuizRecord.source == "tower",
                QuizRecord.correct.is_(True),
            )
        ) or 0
        rows.append(
            {
                "studentNo": s.student_no,
                "realName": s.real_name,
                "answered": int(answered),
                "correct": int(correct),
                "correctRate": round(correct / answered, 3) if answered else 0,
                "questionTotal": int(total_q),
            }
        )
    return {
        "title": "本班答题完成情况表",
        "generatedAt": datetime.now().isoformat(sep=" "),
        "classId": class_id,
        "rows": rows,
        "total": len(rows),
    }


def export_score_detail(db: Session, class_id: str) -> dict:
    """平时分明细表（J4）。"""
    students = class_students(db, class_id)
    rows = []
    for s in students:
        data = score_service.compute(db, s.id, class_id)
        rows.append(
            {
                "studentNo": s.student_no,
                "realName": s.real_name,
                "starScore": data["star_score"],
                "storyScore": data["story_score"],
                "hwScore": data["hw_score"],
                "total": data["total"],
            }
        )
    return {
        "title": "平时分明细表",
        "generatedAt": datetime.now().isoformat(sep=" "),
        "classId": class_id,
        "weights": score_service.WEIGHTS,
        "weightText": score_service.weight_text(),
        "ruleText": score_service.rule_text(),
        "rows": rows,
        "total": len(rows),
    }

def echo_audit_rows(
    db: Session, class_id: str | None, viewer: User
) -> list[dict]:
    """感悟审核记录（J5）。

    列出已进入审核流程的感悟及其审核轨迹。教师只看到自己班的；
    管理员不限班级（传 class_id=None）。
    """
    q = select(EchoPost).where(EchoPost.status != "draft")
    rows = list(db.scalars(q.order_by(EchoPost.id.desc()).limit(500)).all())

    out = []
    for p in rows:
        author = db.get(User, p.user_id)
        if class_id and (not author or author.class_id != class_id):
            continue
        if class_id is None and viewer.role != "admin":
            if author and author.class_id not in allowed_class_ids(db, viewer):
                continue
        reviewer = db.get(User, p.reviewer_id) if p.reviewer_id else None
        out.append(
            {
                "id": p.id,
                "text": p.text,
                "status": p.status,
                "authorNick": author.nick if author else None,
                "authorNo": author.student_no if author else None,
                "classId": author.class_id if author else None,
                "reviewer": (reviewer.real_name or reviewer.nick) if reviewer else None,
                "reviewNote": p.review_note,
                "reviewedAt": p.reviewed_at.isoformat(sep=" ") if p.reviewed_at else None,
                "publishedAt": p.published_at.isoformat(sep=" ") if p.published_at else None,
                "createdAt": p.created_at.isoformat(sep=" ") if p.created_at else None,
            }
        )
    return out


def class_summary(
    db: Session,
    class_id: str,
    week_from: int | None = None,
    week_to: int | None = None,
) -> dict:
    """班级统计汇总（J10）。

    ★ 只做**教学行为汇总**（人数、提交、完成），**不做分数排名与平均分分布**——
    需求单 M2/M5 明确「暂不做群体全局统计」，E13/E14 的勾选与会议结论冲突，
    在口径确认前不实现排名类统计。

    支持按周次范围筛选（J7）。
    """
    students = class_students(db, class_id)
    if not students:
        return {
            "title": "班级统计汇总表",
            "classId": class_id,
            "studentCount": 0,
            "rows": [],
            "total": 0,
            "scope": {"weekFrom": week_from, "weekTo": week_to},
        }

    ids = [s.id for s in students]

    # 作业统计
    assigns = list(
        db.scalars(
            select(Assignment).where(Assignment.class_id == class_id)
        ).all()
    )
    sub_total = 0
    if assigns:
        sub_total = db.scalar(
            select(func.count(Submission.id)).where(
                Submission.assignment_id.in_([a.id for a in assigns])
            )
        ) or 0

    # 剧情完成统计（可按周筛）
    sq = select(StoryState).where(
        StoryState.user_id.in_(ids), StoryState.done_at.is_not(None)
    )
    if week_from is not None:
        sq = sq.where(StoryState.week >= week_from)
    if week_to is not None:
        sq = sq.where(StoryState.week <= week_to)
    story_done = len(list(db.scalars(sq).all()))

    # 答题统计
    quiz_cnt = db.scalar(
        select(func.count(QuizRecord.id)).where(QuizRecord.user_id.in_(ids))
    ) or 0
    quiz_correct = db.scalar(
        select(func.count(QuizRecord.id)).where(
            QuizRecord.user_id.in_(ids), QuizRecord.correct.is_(True)
        )
    ) or 0

    # 打卡统计
    checkin_cnt = db.scalar(
        select(func.count(Checkin.id)).where(Checkin.user_id.in_(ids))
    ) or 0

    rows = []
    for s in students:
        done = db.scalar(
            select(func.count(StoryState.id)).where(
                StoryState.user_id == s.id,
                StoryState.done_at.is_not(None),
                *([StoryState.week >= week_from] if week_from is not None else []),
                *([StoryState.week <= week_to] if week_to is not None else []),
            )
        ) or 0
        subs = db.scalar(
            select(func.count(Submission.id)).where(Submission.user_id == s.id)
        ) or 0
        rows.append(
            {
                "studentNo": s.student_no,
                "realName": s.real_name,
                "segmentsDone": int(done),
                "submissions": int(subs),
                "active": s.active,
            }
        )

    return {
        "title": "班级统计汇总表",
        "generatedAt": datetime.now().isoformat(sep=" "),
        "classId": class_id,
        "scope": {"weekFrom": week_from, "weekTo": week_to},
        "studentCount": len(students),
        "assignmentCount": len(assigns),
        "totals": {
            "storySegmentsDone": story_done,
            "submissions": int(sub_total),
            "quizAnswered": int(quiz_cnt),
            "quizCorrect": int(quiz_correct),
            "checkins": int(checkin_cnt),
        },
        "rows": rows,
        "total": len(rows),
        "note": "本表只统计教学行为数量，不含分数排名与平均分分布（依据需求 M2/M5）",
    }


def story_timeline(db: Session, class_id: str, user_id: int) -> dict:
    """学生个人进度时间线（D12）。

    按时间顺序列出该生完成的所有剧情段，用于看推进节奏、
    也用于识别「期末集中完成」（D10）。
    """
    s = db.get(User, user_id)
    if not s or s.class_id != class_id:
        raise BizError(BizCode.BAD_PARAM, "该学生不在本班")

    rows = list(
        db.scalars(
            select(StoryState)
            .where(StoryState.user_id == user_id, StoryState.done_at.is_not(None))
            .order_by(StoryState.done_at)
        ).all()
    )

    metas = {
        e.event_id: e
        for e in db.scalars(
            select(StoryEvent).where(
                StoryEvent.event_id.in_([r.event_id for r in rows])
            )
        ).all()
    } if rows else {}

    items = []
    for r in rows:
        m = metas.get(r.event_id)
        items.append(
            {
                "eventId": r.event_id,
                "title": m.title if m else None,
                "week": r.week,
                "location": m.location if m else None,
                "doneAt": r.done_at.isoformat(sep=" ") if r.done_at else None,
            }
        )

    # D9 剧情中断/停留：相邻两段之间的最大间隔
    max_gap_days = 0
    max_gap_at = None
    for i in range(1, len(rows)):
        prev, cur = rows[i - 1].done_at, rows[i].done_at
        if prev and cur:
            gap = (cur - prev).days
            if gap > max_gap_days:
                max_gap_days = gap
                max_gap_at = prev

    # D10 期末集中：任意 2 天窗口内完成 >= 10 段
    burst = []
    for i, r in enumerate(rows):
        if not r.done_at:
            continue
        window_end = r.done_at + timedelta(days=2)
        cnt = sum(
            1 for x in rows
            if x.done_at and r.done_at <= x.done_at <= window_end
        )
        if cnt >= 10:
            burst.append(
                {"from": r.done_at.isoformat(sep=" "), "segments": cnt}
            )
            break

    return {
        "userId": s.id,
        "realName": s.real_name,
        "items": items,
        "total": len(items),
        "maxGapDays": max_gap_days,
        "maxGapAfter": max_gap_at.isoformat(sep=" ") if max_gap_at else None,
        "burstCompletion": burst[0] if burst else None,
    }
