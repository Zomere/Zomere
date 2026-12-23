"""教师端路由（teacher 前缀）。

依据《教师端功能与数据需求确认单 V2.0》A~L 类本期需要项。

隐私红线（接口文档第五节，物理隔离要求）：
本文件**不得** import 或查询 `mood_logs`、`diary` 两张表。
情绪记录与私人笔记仅学生本人可见，教师任何模式都不可见（K4 / K5）。
做 code review 时请把这一条作为红线检查项。
"""
from datetime import datetime

from fastapi import APIRouter, Depends, Query
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.database import get_db
from app.core.errors import BizCode, BizError, ok
from app.core.security import require_teacher
from app.models import Assignment, ExportLog, Question, QuizRecord, Submission, User
from app.services import stats_service as ss
from app.services import teacher_service as ts

router = APIRouter(tags=["教师端"], prefix="/teacher")


# ───────────────────── 班级与学生（A 类） ─────────────────────


@router.get("/classes", summary="我的授课班级（A1/A9）")
def my_classes(user: User = Depends(require_teacher), db: Session = Depends(get_db)):
    return ok({"list": ts.allowed_class_ids(db, user)})


@router.get("/class/{class_id}/students", summary="本班学生名单与学习概况（A2/A3/A5/A6/A7/A8 · H2/H10/H11）")
def class_students(
    class_id: str,
    keyword: str | None = Query(None, description="按姓名/学号/昵称搜索（H2）"),
    active_only: bool = Query(False, description="只看在学学生（H6）"),
    sort: str = Query("studentNo", description="studentNo / name / stars / progress（H10）"),
    order: str = Query("asc", description="asc / desc"),
    min_stars: int | None = Query(None, description="星数下限（H11 组合条件）"),
    week_from: int | None = Query(None, description="周次范围起点（H5/H11）"),
    week_to: int | None = Query(None, description="周次范围终点"),
    user: User = Depends(require_teacher),
    db: Session = Depends(get_db),
):
    """学生名单。

    支持 H2 搜索、H6 状态筛选、H10 排序、H11 组合条件、H12 结果条数。
    """
    ts.assert_class(db, user, class_id)
    data = ts.student_overview(
        db, class_id, keyword, active_only,
        sort=sort, order=order,
        min_stars=min_stars, week_from=week_from, week_to=week_to,
    )
    return ok(data)


@router.get("/class/{class_id}/students/{user_id}", summary="单个学生详情（A4）")
def student_detail(
    class_id: str,
    user_id: int,
    user: User = Depends(require_teacher),
    db: Session = Depends(get_db),
):
    ts.assert_class(db, user, class_id)
    return ok(ts.student_detail(db, class_id, user_id))


# ───────────────────── 答题情况（B / C 类） ─────────────────────


@router.get("/class/{class_id}/quiz", summary="本班答题明细（B1~B14 / C1~C12）")
def class_quiz(
    class_id: str,
    source: str | None = Query(None, description="tower / npc / midterm（C12 按类型分开）"),
    week: int | None = Query(None, description="按周筛选（H3）"),
    user_id: int | None = Query(None, description="只看某个学生"),
    only_wrong: bool = Query(False, description="只看答错的"),
    user: User = Depends(require_teacher),
    db: Session = Depends(get_db),
):
    ts.assert_class(db, user, class_id)
    return ok(ts.class_quiz_detail(db, class_id, source, week, user_id, only_wrong))


@router.get("/class/{class_id}/quiz/unanswered", summary="未作答清单（B13）")
def class_unanswered(
    class_id: str,
    source: str = Query("tower"),
    user: User = Depends(require_teacher),
    db: Session = Depends(get_db),
):
    ts.assert_class(db, user, class_id)
    return ok(ts.unanswered(db, class_id, source))


# ───────────────────── 剧情与签到（D 类） ─────────────────────


@router.get("/class/{class_id}/story", summary="本班剧情进度与签到（D1/D2/D5/D6/D7）")
def class_story(
    class_id: str,
    user: User = Depends(require_teacher),
    db: Session = Depends(get_db),
):
    ts.assert_class(db, user, class_id)
    return ok(ts.class_story_progress(db, class_id))


# ───────────────────── D 类群体统计与排名（校方 2026-11-25 确认本期做） ─────────────────────


@router.get("/stats/class/{class_id}/score", summary="D1 班级平均分与分数分布")
def stats_class_score(
    class_id: str,
    user: User = Depends(require_teacher),
    db: Session = Depends(get_db),
):
    """班级平均分与分数分布，仅授权教学人员可见，供教学分析，不作心理诊断。"""
    ts.assert_class(db, user, class_id)
    return ok(ss.class_score_stats(db, class_id))


@router.get("/stats/class/{class_id}/ranking", summary="D2 学生排名（本班）")
def stats_class_ranking(
    class_id: str,
    user: User = Depends(require_teacher),
    db: Session = Depends(get_db),
):
    ts.assert_class(db, user, class_id)
    return ok(ss.class_ranking(db, class_id))


@router.get("/stats/grade/{grade}/ranking", summary="D2 学生排名（同年级）")
def stats_grade_ranking(
    grade: str,
    user: User = Depends(require_teacher),
    db: Session = Depends(get_db),
):
    """同年级排名。教师仅能查看自己授课班级所属的年级，防止越权看外校数据。"""
    allowed = set(ts.allowed_class_ids(db, user))
    grade_ids = set(ss.grade_ranking_scope(db, grade))
    if not grade_ids.issubset(allowed):
        raise BizError(BizCode.FORBIDDEN, "只能查看本人所授班级所在年级的排名")
    return ok(ss.grade_ranking(db, grade))


@router.get("/stats/grade/options", summary="可选年级列表（限本人授课范围）")
def stats_grade_options(
    user: User = Depends(require_teacher),
    db: Session = Depends(get_db),
):
    return ok({"list": ss.grade_options(db, ts.allowed_class_ids(db, user))})


@router.get("/stats/class/{class_id}/completion", summary="D3 班级整体完成率（按周次）")
def stats_class_completion(
    class_id: str,
    user: User = Depends(require_teacher),
    db: Session = Depends(get_db),
):
    ts.assert_class(db, user, class_id)
    return ok(ss.class_completion(db, class_id))


@router.get("/class/{class_id}/students/{user_id}/timeline",
            summary="学生个人进度时间线（D9 中断停留 / D12 时间线 / D10 集中完成）")
def student_timeline(
    class_id: str,
    user_id: int,
    user: User = Depends(require_teacher),
    db: Session = Depends(get_db),
):
    ts.assert_class(db, user, class_id)
    return ok(ts.story_timeline(db, class_id, user_id))


@router.get("/class/{class_id}/quiz/expired", summary="NPC 题过期未作答名单（C6）")
def expired_unanswered(
    class_id: str,
    user: User = Depends(require_teacher),
    db: Session = Depends(get_db),
):
    """过期未作答名单（C6）。

    NPC 题当周有效，过期未答即失效。这里列出「已过期但没答」的记录，
    供教师掌握漏答情况。
    """
    ts.assert_class(db, user, class_id)
    students = {s.id: s for s in ts.class_students(db, class_id)}
    if not students:
        return ok({"list": [], "total": 0})

    rows = list(
        db.scalars(
            select(QuizRecord).where(
                QuizRecord.user_id.in_(list(students.keys())),
                QuizRecord.source == "npc",
                QuizRecord.expired.is_(True),
                QuizRecord.answered_at.is_(None),
            )
        ).all()
    )
    out = []
    for r in rows:
        s = students.get(r.user_id)
        out.append(
            {
                "userId": r.user_id,
                "realName": s.real_name if s else None,
                "studentNo": s.student_no if s else None,
                "qId": r.q_id,
                "term": r.term,
                "week": r.week,
                "pushedAt": r.pushed_at.isoformat(sep=" ") if r.pushed_at else None,
            }
        )
    return ok({"list": out, "total": len(out)})


@router.get("/class/{class_id}/quiz/pushed", summary="每周推送题目清单（C7）")
def pushed_questions(
    class_id: str,
    week: int | None = Query(None),
    user: User = Depends(require_teacher),
    db: Session = Depends(get_db),
):
    """每周推送的 NPC 题目清单（C7），可选按周筛选。

    只统计本班学生实际收到过的推送，不列出「理论上该推」的题。
    """
    ts.assert_class(db, user, class_id)
    students = {s.id: s for s in ts.class_students(db, class_id)}
    if not students:
        return ok({"list": [], "total": 0})

    q = select(QuizRecord).where(
        QuizRecord.user_id.in_(list(students.keys())),
        QuizRecord.source == "npc",
    )
    if week is not None:
        q = q.where(QuizRecord.week == week)
    rows = list(db.scalars(q.order_by(QuizRecord.week).limit(1000)).all())

    questions = {
        x.q_id: x
        for x in db.scalars(
            select(Question).where(Question.q_id.in_({r.q_id for r in rows}))
        ).all()
    } if rows else {}

    out = []
    for r in rows:
        qq = questions.get(r.q_id)
        out.append(
            {
                "userId": r.user_id,
                "realName": students[r.user_id].real_name if r.user_id in students else None,
                "qId": r.q_id,
                "term": r.term,
                "week": r.week,
                "topic": qq.topic if qq else None,
                "pushedAt": r.pushed_at.isoformat(sep=" ") if r.pushed_at else None,
                "answered": r.answered_at is not None,
                "expired": bool(r.expired),
            }
        )
    return ok({"list": out, "total": len(out)})


# ───────────────────── 作业（F 类） ─────────────────────


@router.get("/class/{class_id}/assignments", summary="本班作业清单与提交统计（F1/F7）")
def class_assignments(
    class_id: str,
    user: User = Depends(require_teacher),
    db: Session = Depends(get_db),
):
    ts.assert_class(db, user, class_id)
    return ok(ts.class_assignments(db, class_id))


@router.get("/class/{class_id}/submissions", summary="本班作业提交明细（F7~F12）")
def class_submissions(
    class_id: str,
    status: str | None = Query(None, description="pending / approved / rejected"),
    a_id: str | None = Query(None, alias="aId", description="只看某份作业"),
    user: User = Depends(require_teacher),
    db: Session = Depends(get_db),
):
    ts.assert_class(db, user, class_id)
    return ok(ts.class_submissions(db, class_id, status, a_id))


@router.get("/class/{class_id}/unsubmitted", summary="未提交作业名单（F13）")
def class_unsubmitted(
    class_id: str,
    user: User = Depends(require_teacher),
    db: Session = Depends(get_db),
):
    ts.assert_class(db, user, class_id)
    return ok(ts.unsubmitted(db, class_id))


@router.post("/assignments", summary="教师发布/激活作业（F2 / L11）")
def create_assignment(
    body: dict,
    user: User = Depends(require_teacher),
    db: Session = Depends(get_db),
):
    class_id = str(body.get("classId") or "").strip()
    title = str(body.get("title") or "").strip()
    if not class_id or not title:
        raise BizError(BizCode.BAD_PARAM, "classId 与 title 必填")
    ts.assert_class(db, user, class_id)

    a_id = str(body.get("aId") or "").strip()
    if not a_id:
        import time

        a_id = f"hw_{int(time.time() * 1000)}"

    if db.scalar(select(Assignment).where(Assignment.a_id == a_id)):
        raise BizError(BizCode.DUP, "作业编号已存在")

    deadline = body.get("deadline")
    try:
        deadline_dt = datetime.fromisoformat(str(deadline)) if deadline else None
    except ValueError:
        raise BizError(BizCode.BAD_PARAM, "deadline 日期格式不正确")

    row = Assignment(
        a_id=a_id,
        class_id=class_id,
        title=title,
        desc=body.get("desc"),
        term=body.get("term"),
        type=body.get("type") or "text",
        word_limit=body.get("wordLimit"),
        status=body.get("status") or "published",
        released_at=datetime.now()
        if (body.get("status") or "published") == "published"
        else None,
        deadline=deadline_dt,
        created_by=user.id,
    )
    db.add(row)
    db.commit()
    db.refresh(row)
    return ok({"aId": row.a_id, "id": row.a_id, "status": row.status})


@router.patch("/assignments/{a_id}", summary="调整作业（F6 截止时间灵活调整）")
def update_assignment(
    a_id: str,
    body: dict,
    user: User = Depends(require_teacher),
    db: Session = Depends(get_db),
):
    a = db.scalar(select(Assignment).where(Assignment.a_id == a_id))
    if not a:
        raise BizError(BizCode.BAD_PARAM, "作业不存在")
    ts.assert_class(db, user, a.class_id)

    if "deadline" in body:
        v = body.get("deadline")
        if v:
            try:
                a.deadline = datetime.fromisoformat(str(v))
            except ValueError:
                raise BizError(BizCode.BAD_PARAM, "deadline 日期格式不正确")
        else:
            a.deadline = None

    for field in ("title", "desc", "type", "wordLimit"):
        if field in body:
            setattr(a, field, body[field])

    if "status" in body:
        new_status = str(body["status"])
        if new_status not in ("draft", "published", "closed"):
            raise BizError(BizCode.BAD_PARAM, "status 只能是 draft / published / closed")
        a.status = new_status
        if new_status == "published" and not a.released_at:
            a.released_at = datetime.now()

    db.commit()
    db.refresh(a)
    return ok(
        {
            "aId": a.a_id,
            "status": a.status,
            "deadline": a.deadline.isoformat(sep=" ") if a.deadline else None,
        }
    )


@router.post("/assignments/{a_id}/review", summary="教师批改作业（F11/F12 · M11~M19）")
def review_assignment(
    a_id: str,
    body: dict,
    user: User = Depends(require_teacher),
    db: Session = Depends(get_db),
):
    """批改作业。

    支持三种处理（对应需求单 M13/M14/M15/M16）：
    - `status="approved"`：通过，可同时给 `score`（百分制）与/或 `grade`（等级）
    - `status="rejected"`：驳回，`revise_count` +1，学生可重交（M16）
    - `status="returned"`：退回重交，与驳回同义但语义更明确

    每次批改都会追加一条 `review_history`，保留批改人、时间、结果与意见（M19）。
    """
    a = db.scalar(select(Assignment).where(Assignment.a_id == a_id))
    if not a:
        raise BizError(BizCode.BAD_PARAM, "作业不存在")
    ts.assert_class(db, user, a.class_id)

    user_id = body.get("userId")
    if not user_id:
        raise BizError(BizCode.BAD_PARAM, "userId 必填")

    sub = db.scalar(
        select(Submission).where(
            Submission.assignment_id == a.id, Submission.user_id == int(user_id)
        )
    )
    if not sub:
        raise BizError(BizCode.BAD_PARAM, "该学生还没有提交记录")

    status = str(body.get("status") or "")
    if status not in ("approved", "rejected", "returned"):
        raise BizError(
            BizCode.BAD_PARAM, "status 只能是 approved / rejected / returned"
        )

    # ── 评分（M14）：百分制与等级都可选，至少给一个才更有意义，但不强制 ──
    score = body.get("score")
    if score is not None:
        try:
            score = int(score)
        except (TypeError, ValueError):
            raise BizError(BizCode.BAD_PARAM, "score 必须是 0-100 的整数")
        if score < 0 or score > 100:
            raise BizError(BizCode.BAD_PARAM, "score 必须在 0-100 之间")
        sub.score = score

    grade = body.get("grade")
    if grade is not None:
        grade = str(grade)
        if grade and grade not in ("excellent", "good", "pass", "fail"):
            raise BizError(
                BizCode.BAD_PARAM, "grade 只能是 excellent / good / pass / fail"
            )
        sub.grade = grade or None

    note = body.get("note")
    now = datetime.now()

    sub.status = status
    sub.review_note = note
    sub.reviewed_at = now
    sub.reviewed_by = user.id

    # 退回重交计数（M16）
    if status in ("rejected", "returned"):
        sub.revise_count = (sub.revise_count or 0) + 1

    # 批改留痕（M19）：追加而非覆盖，有异议可追溯
    history = list(sub.review_history or [])
    history.append(
        {
            "at": now.isoformat(sep=" "),
            "by": user.id,
            "byName": user.real_name or user.nick,
            "status": status,
            "score": sub.score,
            "grade": sub.grade,
            "note": note,
        }
    )
    sub.review_history = history

    db.commit()
    return ok(
        {
            "aId": a_id,
            "userId": int(user_id),
            "status": status,
            "score": sub.score,
            "grade": sub.grade,
            "reviseCount": sub.revise_count,
            "reviewHistory": sub.review_history,
            "canResubmit": status in ("rejected", "returned"),
        }
    )


# ───────────────────── 教学提醒（I 类） ─────────────────────


@router.get("/class/{class_id}/alerts", summary="教学提醒清单（I4~I9，不构成心理评估）")
def class_alerts(
    class_id: str,
    user: User = Depends(require_teacher),
    db: Session = Depends(get_db),
):
    ts.assert_class(db, user, class_id)
    return ok(ts.teaching_alerts(db, class_id))


# ───────────────────── 回响墙推荐（G 类） ─────────────────────


@router.get("/echo/pending", summary="待教师推荐的感悟（G1~G4）")
def echo_pending(
    user: User = Depends(require_teacher), db: Session = Depends(get_db)
):
    class_ids = None if user.role == "admin" else ts.allowed_class_ids(db, user)
    return ok(ts.echo_pending(db, "pending_teacher", class_ids))


@router.post("/echo/{post_id}/review", summary="教师推荐 / 驳回感悟（G6~G10）")
def echo_review(
    post_id: int,
    body: dict,
    user: User = Depends(require_teacher),
    db: Session = Depends(get_db),
):
    from app.services import echo_service

    return ok(
        echo_service.teacher_review(
            db, user, post_id, bool(body.get("approve")), body.get("note"),
            scope=body.get("scope"),
        )
    )


# ───────────────────── 导出（J 类） ─────────────────────


@router.get("/export/student/{user_id}", summary="导出学生个人明细（J1）")
def export_student(
    class_id: str,
    user_id: int,
    user: User = Depends(require_teacher),
    db: Session = Depends(get_db),
):
    ts.assert_class(db, user, class_id)
    data = ts.export_student_detail(db, class_id, user_id)
    _log_export(db, user, "student_detail", class_id, {"userId": user_id})
    return ok(data)


@router.get("/export/class-quiz", summary="导出本班答题情况表（J2）")
def export_class_quiz(
    class_id: str,
    user: User = Depends(require_teacher),
    db: Session = Depends(get_db),
):
    ts.assert_class(db, user, class_id)
    data = ts.export_class_quiz(db, class_id)
    _log_export(db, user, "class_quiz", class_id, {})
    return ok(data)


@router.get("/export/score-detail", summary="导出平时分明细表（J4）")
def export_score(
    class_id: str,
    user: User = Depends(require_teacher),
    db: Session = Depends(get_db),
):
    ts.assert_class(db, user, class_id)
    data = ts.export_score_detail(db, class_id)
    _log_export(db, user, "score_detail", class_id, {})
    return ok(data)


@router.get("/export/submissions", summary="导出作业提交清单（J3）")
def export_submissions(
    class_id: str,
    status: str | None = Query(None),
    user: User = Depends(require_teacher),
    db: Session = Depends(get_db),
):
    ts.assert_class(db, user, class_id)
    data = ts.class_submissions(db, class_id, status)
    _log_export(db, user, "submission_list", class_id, {"status": status})
    return ok(
        {
            "title": "作业提交清单",
            "generatedAt": datetime.now().isoformat(sep=" "),
            "classId": class_id,
            "rows": data["list"],
            "total": data["total"],
        }
    )


@router.get("/export/echo-review", summary="导出感悟审核记录（J5）")
def export_echo_review(
    class_id: str | None = Query(None),
    user: User = Depends(require_teacher),
    db: Session = Depends(get_db),
):
    if class_id:
        ts.assert_class(db, user, class_id)
    data = ts.echo_audit_rows(db, class_id, user)
    _log_export(db, user, "echo_review", class_id, {})
    return ok(
        {
            "title": "感悟审核记录表",
            "generatedAt": datetime.now().isoformat(sep=" "),
            "classId": class_id,
            "list": data,
            "total": len(data),
        }
    )


@router.get("/export/class-summary", summary="导出班级统计汇总表（J10）")
def export_class_summary(
    class_id: str,
    week_from: int | None = Query(None, description="起始周次（J7 导出范围）"),
    week_to: int | None = Query(None, description="结束周次"),
    user: User = Depends(require_teacher),
    db: Session = Depends(get_db),
):
    """班级统计汇总（J10）。

    仅**教学行为**的汇总（人数、提交数、完成数），不含分数排名——
    需求单 M2/M5 明确不做群体排名与全局统计。
    """
    ts.assert_class(db, user, class_id)
    data = ts.class_summary(db, class_id, week_from, week_to)
    _log_export(
        db, user, "class_summary", class_id,
        {"weekFrom": week_from, "weekTo": week_to},
    )
    return ok(data)


@router.post("/export/log", summary="导出留痕（J9 / K10）")
def log_export(
    body: dict,
    user: User = Depends(require_teacher),
    db: Session = Depends(get_db),
):
    class_id = body.get("classId")
    if class_id:
        ts.assert_class(db, user, class_id)
    row = ExportLog(
        user_id=user.id,
        scope=str(body.get("scope") or "unknown"),
        class_id=class_id,
        detail=body.get("detail") or {},
    )
    db.add(row)
    db.commit()
    return ok({"logged": True, "id": row.id})


def _log_export(
    db: Session, user: User, scope: str, class_id: str | None, detail: dict
) -> None:
    db.add(
        ExportLog(
            user_id=user.id, scope=scope, class_id=class_id, detail=detail or {}
        )
    )
    db.commit()

# ───────────────────── 题库管理（B3/B5/B6/B7/B8） ─────────────────────
#
# 2026-11-25 补充：此前题目只有「读取」没有「写入」通道，老师无法放题进去。
# 题目内容本身由内容方后续提供，这里只保证导入通道可用且校验严格。


@router.post("/questions/import", summary="导入题库（按 qId 幂等更新，教师端 B3）")
def import_questions(
    body: dict,
    user: User = Depends(require_teacher),
    db: Session = Depends(get_db),
):
    """老师把题目放进去的唯一入口。

    请求体：
        { "source": "tower", "items": [ {qId, term, question, options, answer, ...} ] }

    为什么不整表覆盖：题目被作答后 quiz_records 以 q_id 关联，整表删重建
    会让历史答题记录变孤儿。因此按 qId upsert，重复导入同一份不会产生重复题。
    """
    from app.services.question_service import import_questions as _import

    return ok(_import(db, body))


@router.get("/questions", summary="查看题库（含答案与解析，教师专用）")
def list_questions(
    source: str | None = Query(None, description="tower / npc / midterm"),
    enabled: bool | None = Query(None),
    user: User = Depends(require_teacher),
    db: Session = Depends(get_db),
):
    from app.services.question_service import list_questions as _list

    return ok(_list(db, source, enabled))


@router.patch("/questions/{q_id}", summary="启用/停用某道题")
def patch_question(
    q_id: str,
    body: dict,
    user: User = Depends(require_teacher),
    db: Session = Depends(get_db),
):
    """停用不删除：保留历史答题记录可追溯。"""
    row = db.scalar(select(Question).where(Question.q_id == q_id))
    if not row:
        raise BizError(BizCode.NOT_FOUND, f"题目不存在：{q_id}")
    if "enabled" in body:
        row.enabled = bool(body["enabled"])
    db.commit()
    return ok({"qId": row.q_id, "enabled": row.enabled})
