"""D 类群体统计与排名（校方确认稿 2026-11-25：D1/D2/D3 本期全做）。

校方原文与边界：
  · D1「班级平均分、分数分布」：仅授权教学人员可见，供教学分析。
  · D2「学生排名」：可以同步同年级排名，作为激励参与。
  · D3「班级整体完成率」：按班级、周次统计剧情、能力星和作业完成率。
  · 自由填写区：「本期保留基础班级汇总统计，仅用于教学管理，不作心理诊断」。

★ 隐私红线（与 teacher_service / api/teacher.py 同一条）：
  本文件**不得** import 或查询 mood_logs / diary / self_eval 三张表。
  情绪、私人日记、自评分仅学生本人可见，教师与管理员均无内容查看权限。
  这里只统计「教学行为」（分数、完成数量、提交状态），不输出任何心理数据。

分数口径统一走 score_service.compute，保证与学生端 /scores/mine 一致。
"""
from datetime import datetime

from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.models import (
    Assignment,
    Class,
    QuizRecord,
    StoryState,
    Submission,
    User,
)
from app.services import score_service

# 分数分布档位（平时分 0~100）
SCORE_BUCKETS = [
    ("0-59", 0, 59.999),
    ("60-69", 60, 69.999),
    ("70-79", 70, 79.999),
    ("80-89", 80, 89.999),
    ("90-100", 90, 100.0),
]


def _students(db: Session, class_id: str) -> list[User]:
    return list(
        db.scalars(
            select(User)
            .where(User.class_id == class_id, User.role == "student")
            .order_by(User.student_no)
        ).all()
    )


def _distribution(totals: list[float]) -> list[dict]:
    out = []
    for label, lo, hi in SCORE_BUCKETS:
        cnt = sum(1 for t in totals if lo <= t <= hi)
        out.append({"label": label, "min": lo, "max": hi, "count": cnt})
    return out


def _rank_rows(entries: list[dict]) -> list[dict]:
    """按 total 降序排名，同分并列（标准竞赛排名 1/2/2/4）。"""
    ordered = sorted(entries, key=lambda x: x["total"], reverse=True)
    rows = []
    prev_total = None
    prev_rank = 0
    for idx, e in enumerate(ordered, start=1):
        if e["total"] == prev_total:
            rank = prev_rank
        else:
            rank = idx
            prev_total = e["total"]
            prev_rank = idx
        rows.append(
            {
                "rank": rank,
                "userId": e["userId"],
                "studentNo": e["studentNo"],
                "realName": e["realName"],
                "total": e["total"],
            }
        )
    return rows


def _entry(db: Session, s: User) -> dict:
    data = score_service.compute(db, s.id, s.class_id)
    return {
        "userId": s.id,
        "studentNo": s.student_no,
        "realName": s.real_name or s.nick,
        "total": data["total"],
    }


# ───────────────────── D1 班级平均分与分数分布 ─────────────────────


def class_score_stats(db: Session, class_id: str) -> dict:
    students = _students(db, class_id)
    entries = [_entry(db, s) for s in students]
    totals = [e["total"] for e in entries]
    avg = round(sum(totals) / len(totals), 1) if totals else 0.0
    return {
        "classId": class_id,
        "studentCount": len(students),
        "average": avg,
        "max": max(totals) if totals else 0.0,
        "min": min(totals) if totals else 0.0,
        "distribution": _distribution(totals),
        "generatedAt": datetime.now().isoformat(sep=" "),
        "note": "仅用于教学分析，不作心理评估或诊断",
    }


# ───────────────────── D2 排名（班级 / 同年级） ─────────────────────


def class_ranking(db: Session, class_id: str) -> dict:
    students = _students(db, class_id)
    rows = _rank_rows([_entry(db, s) for s in students])
    return {
        "classId": class_id,
        "scope": "class",
        "total": len(rows),
        "list": rows,
        "generatedAt": datetime.now().isoformat(sep=" "),
        "note": "仅授权教学人员可见，不作公开排名或心理评估",
    }


def grade_ranking(db: Session, grade: str) -> dict:
    """同年级跨班排名。年级取 Class.grade；无年级标注的班级不计入。"""
    class_ids = list(
        db.scalars(select(Class.class_id).where(Class.grade == grade)).all()
    )
    students = []
    for cid in class_ids:
        students.extend(_students(db, cid))
    rows = _rank_rows([_entry(db, s) for s in students])
    return {
        "grade": grade,
        "scope": "grade",
        "classIds": class_ids,
        "total": len(rows),
        "list": rows,
        "generatedAt": datetime.now().isoformat(sep=" "),
        "note": "仅授权教学人员可见，不作公开排名或心理评估",
    }


# ───────────────────── D3 按班级 + 周次的整体完成率 ─────────────────────


def class_completion(db: Session, class_id: str) -> dict:
    """按周统计剧情、能力星、作业完成率。

    分母一律取本班在学学生数（无学生时各项为 0，但结构完整）。
      · 剧情完成：该周有 done_at 的学生数 / 学生数
      · 能力星完成：该周 tower 题答对过的学生数 / 学生数（每周最多算 1 次）
      · 作业完成：该周已发布作业中被 approved 的份数 / (学生数 × 作业数)
    """
    students = _students(db, class_id)
    ids = [s.id for s in students]
    n = len(ids)
    if not ids:
        return {
            "classId": class_id,
            "studentCount": 0,
            "weeks": [],
            "generatedAt": datetime.now().isoformat(sep=" "),
            "note": "按班级、周次统计剧情/能力星/作业完成率，仅用于教学管理",
        }

    # 已出现的周次（剧情与答题；作业按 released_at 折算 ISO 周）
    week_rows = set()
    for w in db.scalars(
        select(StoryState.week).where(
            StoryState.user_id.in_(ids), StoryState.week.is_not(None)
        ).distinct()
    ).all():
        week_rows.add(int(w))
    for w in db.scalars(
        select(QuizRecord.week).where(
            QuizRecord.user_id.in_(ids), QuizRecord.week.is_not(None)
        ).distinct()
    ).all():
        week_rows.add(int(w))

    assigns = list(
        db.scalars(
            select(Assignment).where(
                Assignment.class_id == class_id,
                Assignment.status.in_(("published", "closed")),
            )
        ).all()
    )
    # 作业按发布周次（ISO 周）归入；没写发布时间的作业不进任何周，
    # 但计入 overall 的作业完成率，避免漏算。
    assign_by_week: dict[int, list[int]] = {}
    for a in assigns:
        if a.released_at:
            assign_by_week.setdefault(a.released_at.isocalendar()[1], []).append(a.id)
    # 仅发布过作业、尚无剧情/答题记录的班级，也必须出现在按周完成率中。
    week_rows.update(assign_by_week)

    weeks = []
    for w in sorted(week_rows):
        story_done = db.scalar(
            select(func.count(func.distinct(StoryState.user_id))).where(
                StoryState.user_id.in_(ids),
                StoryState.week == w,
                StoryState.done_at.is_not(None),
            )
        ) or 0
        star_done = db.scalar(
            select(func.count(func.distinct(QuizRecord.user_id))).where(
                QuizRecord.user_id.in_(ids),
                QuizRecord.week == w,
                QuizRecord.source == "tower",
                QuizRecord.correct.is_(True),
            )
        ) or 0

        a_ids = assign_by_week.get(w, [])
        approved = 0
        if a_ids:
            approved = db.scalar(
                select(func.count(Submission.id)).where(
                    Submission.assignment_id.in_(a_ids),
                    Submission.user_id.in_(ids),
                    Submission.status == "approved",
                )
            ) or 0
        hw_denominator = n * len(a_ids)

        weeks.append(
            {
                "week": w,
                "story": {
                    "done": int(story_done),
                    "total": n,
                    "rate": round(story_done / n, 4) if n else 0.0,
                },
                "star": {
                    "done": int(star_done),
                    "total": n,
                    "rate": round(star_done / n, 4) if n else 0.0,
                },
                "homework": {
                    "approved": int(approved),
                    "total": hw_denominator,
                    "assignmentCount": len(a_ids),
                    "rate": round(approved / hw_denominator, 4) if hw_denominator else 0.0,
                },
            }
        )

    # 总体作业完成率（含未标发布时间的作业）
    all_assign_ids = [a.id for a in assigns]
    all_approved = 0
    if all_assign_ids:
        all_approved = db.scalar(
            select(func.count(Submission.id)).where(
                Submission.assignment_id.in_(all_assign_ids),
                Submission.user_id.in_(ids),
                Submission.status == "approved",
            )
        ) or 0
    overall_hw_den = n * len(all_assign_ids)

    return {
        "classId": class_id,
        "studentCount": n,
        "weeks": weeks,
        "overall": {
            "homeworkApproved": int(all_approved),
            "homeworkTotal": overall_hw_den,
            "homeworkRate": round(all_approved / overall_hw_den, 4) if overall_hw_den else 0.0,
            "assignmentCount": len(all_assign_ids),
        },
        "generatedAt": datetime.now().isoformat(sep=" "),
        "note": "按班级、周次统计剧情/能力星/作业完成率，仅用于教学管理，不作心理诊断",
    }


# ───────────────────── 管理员：全局汇总（非隐私） ─────────────────────


def grade_ranking_scope(db: Session, grade: str) -> list[str]:
    """某年级下的班级 id 列表（供教师端越权校验）。"""
    return list(
        db.scalars(select(Class.class_id).where(Class.grade == grade)).all()
    )


def grade_options(db: Session, allowed_class_ids: list[str] | None = None) -> list[str]:
    """可选年级列表。传 allowed_class_ids 时只返回这些班级所属的年级。"""
    q = select(Class.grade, Class.class_id)
    rows = db.execute(q).all()
    out = set()
    for grade, cid in rows:
        if not grade:
            continue
        if allowed_class_ids is not None and cid not in allowed_class_ids:
            continue
        out.add(grade)
    return sorted(out)
