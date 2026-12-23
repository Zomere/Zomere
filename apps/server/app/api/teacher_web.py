"""教师端网页（Vue3）后端路由，统一挂在 /api/v1。

与学生端 /api 并存：不改学生端接口，不覆盖已有 admin / teacher 路由。
所有接口沿用学生端风格：{code,msg,data} 包裹、list/items 双键、
驼峰字段、Page<T> = {list,total,page,pageSize,updatedAt}。

隐私红线：本模块不引用 MoodLog / Diary / SelfEval 原文。
"""
from datetime import datetime

from fastapi import APIRouter, Depends, Query
from sqlalchemy import delete, func, select
from sqlalchemy.orm import Session

from app.api.admin import _hash_password, verify_password
from app.core.config import get_settings
from app.core.database import get_db
from app.core.errors import BizCode, BizError, ok
from app.core.security import create_token, get_current_user, require_role
from app.models import (
    Assignment,
    Checkin,
    Class,
    ClassRoster,
    ClassTeacher,
    EchoPost,
    EventLog,
    ExportLog,
    Question,
    QuizRecord,
    Score,
    StoryEvent,
    StoryState,
    Submission,
    User,
    WeeklyTask,
)
from app.services import teacher_web_service as tw

router = APIRouter(tags=["教师端网页"])

TEACHER_ROLES = ("teacher", "admin", "tech")
ADMIN_ROLES = ("admin",)
require_teacher_web = require_role(*TEACHER_ROLES)
require_admin_web = require_role(*ADMIN_ROLES)


def _user_dto(db: Session, u: User) -> dict:
    classes = db.scalars(
        select(ClassTeacher.class_id).where(ClassTeacher.user_id == u.id)
    ).all()
    return {
        "id": str(u.id),
        "name": u.real_name or u.nick or "",
        "role": u.role,
        "classIds": list(classes),
        "username": u.employee_no or u.real_name or u.role,
    }


def _assert_student_scope(db: Session, user: User, student_id: int) -> User:
    s = db.get(User, student_id)
    if not s or s.role != "student" or s.class_id not in tw.scope_ids(db, user):
        raise BizError(BizCode.FORBIDDEN, "该学生不在当前账号授权班级内")
    return s


def _assert_class_scope(db: Session, user: User, class_id: str) -> None:
    if class_id not in tw.scope_ids(db, user):
        raise BizError(BizCode.FORBIDDEN, "该班级不在当前账号授权范围内")


# ───────────────────── 认证与系统 ─────────────────────


@router.post("/teacher-auth/login", summary="教师/管理员账号密码登录（独立于学生端 /auth/login）")
def login(body: dict, db: Session = Depends(get_db)):
    username = str(body.get("username") or "").strip()
    password = str(body.get("password") or "")
    if not username or not password:
        raise BizError(BizCode.BAD_PARAM, "请输入账号和密码")

    user = None
    candidates = db.scalars(
        select(User).where(
            (User.employee_no == username) | (User.real_name == username)
        )
    ).all()
    for u in candidates:
        if u.role in TEACHER_ROLES and verify_password(password, u.password_hash):
            user = u
            break

    # 本地演示账号：与前端口径一致 teacher/admin/tech + demo123。
    # 只在 ALLOW_MOCK_LOGIN=true（开发/演示环境）生效，生产必须配真实教师账号。
    if user is None and get_settings().allow_mock_login and password == "demo123":
        role = username if username in TEACHER_ROLES else None
        if role == "tech":
            user = db.scalar(
                select(User).where(User.role == "tech", User.active.is_(True)).limit(1)
            ) or db.scalar(
                select(User).where(User.role == "admin", User.active.is_(True)).limit(1)
            )
        elif role:
            user = db.scalar(
                select(User).where(User.role == role, User.active.is_(True)).limit(1)
            )
    if user is None:
        raise BizError(BizCode.ROSTER_MISMATCH, "账号或密码不正确")

    user.last_login_at = datetime.now()
    db.commit()
    return ok({"user": _user_dto(db, user), "token": create_token(user.id, user.role)})


@router.get("/me", summary="当前登录账号")
def me(user: User = Depends(require_teacher_web), db: Session = Depends(get_db)):
    return ok(_user_dto(db, user))


@router.get("/system/health", summary="系统状态")
def system_health(user: User = Depends(require_teacher_web)):
    settings = get_settings()
    return ok(
        {
            "environment": settings.app_env,
            "version": "0.1.0",
            "api": "/api",
            "dataMode": "server",
            "time": tw.iso(datetime.now()),
        }
    )


# ───────────────────── 班级与学生 ─────────────────────


@router.get("/classes", summary="班级列表")
def classes(
    keyword: str | None = None,
    page: int = 1,
    pageSize: int = 20,
    user: User = Depends(require_teacher_web),
    db: Session = Depends(get_db),
):
    ids = tw.scope_ids(db, user)
    rows = db.scalars(select(Class).where(Class.class_id.in_(ids))).all() if ids else []
    out = [tw.class_dto(db, c) for c in rows]
    if keyword:
        out = [x for x in out if keyword in x["name"] or keyword in x["id"]]
    p, ps = tw.normalized_paging(page, pageSize)
    return ok(tw.paged(out, p, ps))


@router.get("/students", summary="学生名单（跨授权班级，含名册未注册学生）")
def students(
    keyword: str | None = None,
    classId: str | None = None,
    status: str | None = None,
    page: int = 1,
    pageSize: int = 20,
    user: User = Depends(require_teacher_web),
    db: Session = Depends(get_db),
):
    out = _student_rows(db, user, classId)
    if keyword:
        out = [x for x in out if keyword in (x["name"] + x["studentNo"] + x["className"])]
    if status:
        out = [x for x in out if x["status"] == status]
    p, ps = tw.normalized_paging(page, pageSize)
    return ok(tw.paged(out, p, ps))


@router.get("/classes/{class_id}/students", summary="本班学生名单（含名册未注册学生）")
def class_students(
    class_id: str,
    keyword: str | None = None,
    page: int = 1,
    pageSize: int = 20,
    user: User = Depends(require_teacher_web),
    db: Session = Depends(get_db),
):
    _assert_class_scope(db, user, class_id)
    out = _student_rows(db, user, class_id)
    if keyword:
        out = [x for x in out if keyword in (x["name"] + x["studentNo"])]
    p, ps = tw.normalized_paging(page, pageSize)
    return ok(tw.paged(out, p, ps))


# ───────────────────── 名册管理（教师限本班 / 管理员任意班） ─────────────────────


def _roster_rows(db: Session, class_id: str) -> list[ClassRoster]:
    return list(
        db.scalars(
            select(ClassRoster)
            .where(ClassRoster.class_id == class_id)
            .order_by(ClassRoster.student_no)
        ).all()
    )


def _roster_dto(db: Session, class_id: str, rows: list[ClassRoster]) -> list[dict]:
    """名册行 + 注册状态（左 join users：只导入未注册的学生也要可见）。"""
    users = {
        u.student_no: u
        for u in db.scalars(
            select(User).where(User.class_id == class_id, User.role == "student")
        ).all()
    }
    names = tw.class_names(db)
    out = []
    for r in rows:
        u = users.get(r.student_no)
        out.append(
            {
                "studentNo": r.student_no,
                "name": r.name,
                "classId": class_id,
                "className": names.get(class_id, class_id),
                "registered": bool(u),
                "userId": str(u.id) if u else "",
                "status": ("在学" if u.active else "已退出") if u else "未注册",
                "importedAt": tw.iso(r.imported_at) or "",
            }
        )
    return out


def _student_rows(db: Session, user: User, class_id: str | None = None) -> list[dict]:
    """已注册学生 + 名册中未注册学生的并集，带 registered / inRoster 标记。"""
    rows = tw.students_in(db, user, class_id)
    names = tw.class_names(db)
    ids = [class_id] if class_id else tw.scope_ids(db, user)
    roster = {(r.class_id, r.student_no): r for cid in ids for r in _roster_rows(db, cid)}
    out = []
    for s in rows:
        d = tw.student_dto(db, s, names)
        d["registered"] = True
        d["inRoster"] = (s.class_id, s.student_no) in roster
        out.append(d)
    seen = {(x["classId"], x["studentNo"]) for x in out}
    for (cid, no), r in roster.items():
        if (cid, no) in seen:
            continue
        out.append(
            {
                "id": "",
                "name": r.name,
                "studentNo": no,
                "classId": cid,
                "className": names.get(cid, cid),
                "heroName": "",
                "avatarIndex": 1,
                "status": "未注册",
                "registered": False,
                "inRoster": True,
                "currentWeek": 0,
                "currentLevel": 0,
                "chapter": "未入场",
                "progress": 0.0,
                "totalScore": 0.0,
                "stars": 0,
                "updatedAt": tw.iso(r.imported_at) or "",
            }
        )
    out.sort(key=lambda x: (x["classId"], x["studentNo"]))
    return out


def _roster_class(db: Session, user: User, class_id: str, class_name: str | None) -> Class:
    """名册操作前的班级校验：范围 + 存在性（管理员可借 className 隐式建班，兼容旧前端）。"""
    _assert_class_scope(db, user, class_id)
    c = db.scalar(select(Class).where(Class.class_id == class_id))
    if not c:
        if user.role == "admin" and class_name:
            c = Class(class_id=class_id, name=str(class_name))
            db.add(c)
            db.flush()
        else:
            raise BizError(BizCode.BAD_PARAM, "班级不存在，请先由管理员在班级维护中建班")
    return c


@router.get("/roster/{class_id}", summary="查看本班名册（含注册状态）")
def roster_get(
    class_id: str,
    user: User = Depends(require_teacher_web),
    db: Session = Depends(get_db),
):
    _assert_class_scope(db, user, class_id)
    rows = _roster_rows(db, class_id)
    dto = _roster_dto(db, class_id, rows)
    return ok(
        {
            "classId": class_id,
            "className": tw.class_names(db).get(class_id, class_id),
            "list": dto,
            "total": len(dto),
            "registeredCount": sum(1 for x in dto if x["registered"]),
        }
    )


@router.post("/roster/{class_id}/import", summary="导入名册（覆盖式替换，前端需二次确认）")
def roster_import(
    class_id: str,
    body: dict,
    user: User = Depends(require_teacher_web),
    db: Session = Depends(get_db),
):
    _roster_class(db, user, class_id, body.get("className"))
    rows = body.get("rows") or []
    if not isinstance(rows, list) or not rows:
        raise BizError(BizCode.BAD_PARAM, "rows 不能为空")
    db.execute(delete(ClassRoster).where(ClassRoster.class_id == class_id))
    count = 0
    for r in rows:
        if not isinstance(r, dict):
            continue
        no = str(r.get("studentNo") or r.get("student_no") or "").strip()
        name = str(r.get("name") or "").strip()
        if not no or not name:
            continue
        db.add(
            ClassRoster(
                class_id=class_id,
                class_name=body.get("className"),
                student_no=no,
                name=name,
                imported_by=user.id,
            )
        )
        count += 1
    if not count:
        raise BizError(BizCode.BAD_PARAM, "没有解析出有效的学号+姓名行")
    db.add(
        ExportLog(
            user_id=user.id,
            scope="teacher_roster_import",
            class_id=class_id,
            detail={"imported": count, "replaced": True},
        )
    )
    db.commit()
    return ok({"classId": class_id, "imported": count, "replaced": True})


@router.post("/roster/{class_id}/students", summary="名册单人新增")
def roster_add(
    class_id: str,
    body: dict,
    user: User = Depends(require_teacher_web),
    db: Session = Depends(get_db),
):
    _roster_class(db, user, class_id, None)
    no = str(body.get("studentNo") or "").strip()
    name = str(body.get("name") or "").strip()
    if not no or not name:
        raise BizError(BizCode.BAD_PARAM, "学号与姓名必填")
    if db.scalar(
        select(ClassRoster).where(
            ClassRoster.class_id == class_id, ClassRoster.student_no == no
        )
    ):
        raise BizError(BizCode.DUP, "该学号已在名册中")
    row = ClassRoster(
        class_id=class_id, student_no=no, name=name, imported_by=user.id
    )
    db.add(row)
    db.add(
        ExportLog(
            user_id=user.id,
            scope="teacher_roster_add",
            class_id=class_id,
            detail={"studentNo": no},
        )
    )
    db.commit()
    db.refresh(row)
    return ok(_roster_dto(db, class_id, [row])[0])


@router.put("/roster/{class_id}/students/{student_no}", summary="名册单人修改（姓名/学号）")
def roster_update(
    class_id: str,
    student_no: str,
    body: dict,
    user: User = Depends(require_teacher_web),
    db: Session = Depends(get_db),
):
    _assert_class_scope(db, user, class_id)
    row = db.scalar(
        select(ClassRoster).where(
            ClassRoster.class_id == class_id, ClassRoster.student_no == student_no
        )
    )
    if not row:
        raise BizError(BizCode.BAD_PARAM, "名册中没有该学号")
    new_no = str(body.get("studentNo") or row.student_no).strip()
    new_name = str(body.get("name") or row.name).strip()
    if not new_no or not new_name:
        raise BizError(BizCode.BAD_PARAM, "学号与姓名必填")
    if new_no != row.student_no and db.scalar(
        select(ClassRoster).where(
            ClassRoster.class_id == class_id, ClassRoster.student_no == new_no
        )
    ):
        raise BizError(BizCode.DUP, "目标学号已在名册中")
    row.student_no = new_no
    row.name = new_name
    db.add(
        ExportLog(
            user_id=user.id,
            scope="teacher_roster_update",
            class_id=class_id,
            detail={"from": student_no, "to": new_no},
        )
    )
    db.commit()
    db.refresh(row)
    return ok(_roster_dto(db, class_id, [row])[0])


@router.delete("/roster/{class_id}/students/{student_no}", summary="名册单人删除（不影响已注册账号）")
def roster_delete(
    class_id: str,
    student_no: str,
    user: User = Depends(require_teacher_web),
    db: Session = Depends(get_db),
):
    _assert_class_scope(db, user, class_id)
    row = db.scalar(
        select(ClassRoster).where(
            ClassRoster.class_id == class_id, ClassRoster.student_no == student_no
        )
    )
    if not row:
        raise BizError(BizCode.BAD_PARAM, "名册中没有该学号")
    db.delete(row)
    db.add(
        ExportLog(
            user_id=user.id,
            scope="teacher_roster_delete",
            class_id=class_id,
            detail={"studentNo": student_no},
        )
    )
    db.commit()
    return ok({"classId": class_id, "studentNo": student_no, "deleted": True})


@router.get("/students/{student_id}/profile", summary="学生档案")
def student_profile(
    student_id: int,
    user: User = Depends(require_teacher_web),
    db: Session = Depends(get_db),
):
    s = _assert_student_scope(db, user, student_id)
    db.add(EventLog(user_id=user.id, type="profile_view", ref_id=str(student_id)))
    db.commit()
    return ok(tw.student_dto(db, s))


@router.get("/students/{student_id}/score", summary="学生平时分明细")
def student_score(
    student_id: int,
    user: User = Depends(require_teacher_web),
    db: Session = Depends(get_db),
):
    s = _assert_student_scope(db, user, student_id)
    score = tw._score_of(db, s.id)
    stars = tw._stars_of(db, s.id)
    total_stars = 14
    assigns = db.scalar(
        select(func.count(Assignment.id)).where(Assignment.class_id == s.class_id)
    ) or 0
    subs = db.scalar(
        select(func.count(Submission.id)).where(Submission.user_id == s.id)
    ) or 0
    weeks = tw._last_story_week(db, s.id) or 0
    return ok(
        {
            "studentId": str(s.id),
            "stars": stars,
            "maxStars": total_stars,
            "starScore": round(score["star"], 1),
            "storyScore": round(score["story"], 1),
            "homeworkScore": round(score["hw"], 1),
            "total": round(score["total"], 1),
            "completedWeeks": weeks,
            "totalWeeks": 52,
            "submittedCount": subs,
            "homeworkCount": assigns,
            "weights": {"star": 30, "story": 40, "homework": 30},
            "note": "待批改作业不计分，批改通过后计满分；NPC 答题不计入平时分。",
            "towerStars": stars,
            "towerMaxStars": total_stars,
            "checkinCount": db.scalar(
                select(func.count(EventLog.id)).where(
                    EventLog.user_id == s.id, EventLog.type == "story"
                )
            ) or 0,
        }
    )


@router.get("/students/{student_id}/answers", summary="某学生答题记录")
def student_answers(
    student_id: int,
    page: int = 1,
    pageSize: int = 20,
    user: User = Depends(require_teacher_web),
    db: Session = Depends(get_db),
):
    s = _assert_student_scope(db, user, student_id)
    rows = db.scalars(select(QuizRecord).where(QuizRecord.user_id == s.id)).all()
    out = [tw.answer_dto(db, r) for r in rows]
    p, ps = tw.normalized_paging(page, pageSize)
    return ok(tw.paged(out, p, ps))


@router.get("/students/{student_id}/story-weeks", summary="某学生剧情周进度")
def student_story_weeks(
    student_id: int,
    page: int = 1,
    pageSize: int = 100,
    user: User = Depends(require_teacher_web),
    db: Session = Depends(get_db),
):
    s = _assert_student_scope(db, user, student_id)
    done = {
        r.event_id
        for r in db.scalars(
            select(StoryState).where(StoryState.user_id == s.id, StoryState.done_at.is_not(None))
        ).all()
    }
    events = db.scalars(select(StoryEvent).order_by(StoryEvent.week, StoryEvent.order_idx)).all()
    out = [tw.story_dto(db, e, s, e.event_id in done) for e in events]
    p, ps = tw.normalized_paging(page, pageSize)
    return ok(tw.paged(out, p, ps))


@router.get("/students/{student_id}/timeline", summary="学生学习时间线")
def student_timeline(
    student_id: int,
    user: User = Depends(require_teacher_web),
    db: Session = Depends(get_db),
):
    s = _assert_student_scope(db, user, student_id)
    items = []
    for r in db.scalars(select(QuizRecord).where(QuizRecord.user_id == s.id)).all():
        items.append(
            {
                "id": f"answer:{r.id}",
                "time": tw.iso(r.answered_at) or "",
                "title": "完成答题",
                "description": r.q_id,
                "type": "answer",
            }
        )
    for r in db.scalars(select(StoryState).where(StoryState.user_id == s.id)).all():
        items.append(
            {
                "id": f"story:{r.id}",
                "time": tw.iso(r.done_at) or "",
                "title": "推进剧情",
                "description": r.event_id,
                "type": "story",
            }
        )
    for r in db.scalars(select(Submission).where(Submission.user_id == s.id)).all():
        items.append(
            {
                "id": f"homework:{r.id}",
                "time": tw.iso(r.submitted_at) or "",
                "title": "提交作业",
                "description": str(r.assignment_id),
                "type": "homework",
            }
        )
    items.sort(key=lambda x: x["time"], reverse=True)
    return ok({"list": items[:200], "total": len(items)})


@router.get("/students/{student_id}/homework", summary="某学生作业提交")
def student_homework(
    student_id: int,
    page: int = 1,
    pageSize: int = 100,
    user: User = Depends(require_teacher_web),
    db: Session = Depends(get_db),
):
    s = _assert_student_scope(db, user, student_id)
    rows = db.scalars(select(Submission).where(Submission.user_id == s.id)).all()
    out = [tw.submission_dto(db, r) for r in rows]
    p, ps = tw.normalized_paging(page, pageSize)
    return ok(tw.paged(out, p, ps))


@router.get("/students/{student_id}/trends", summary="某学生趋势")
def student_trends(
    student_id: int,
    user: User = Depends(require_teacher_web),
    db: Session = Depends(get_db),
):
    s = _assert_student_scope(db, user, student_id)
    return ok(tw.trend_dto(db, s))


@router.get("/students/{student_id}/checkins", summary="某学生签到统计")
def student_checkins(
    student_id: int,
    user: User = Depends(require_teacher_web),
    db: Session = Depends(get_db),
):
    s = _assert_student_scope(db, user, student_id)
    return ok(tw.checkin_dto(db, s))


@router.get("/dashboard", summary="教师工作台概览")
def dashboard(
    user: User = Depends(require_teacher_web),
    db: Session = Depends(get_db),
):
    students = tw.students_in(db, user)
    ids = [s.id for s in students]
    pending_reflections = 0
    if ids:
        pending_reflections = db.scalar(
            select(func.count(EchoPost.id)).where(
                EchoPost.user_id.in_(ids), EchoPost.status == "pending_teacher"
            )
        ) or 0
    pending_submissions = 0
    if ids:
        pending_submissions = db.scalar(
            select(func.count(Submission.id)).where(
                Submission.user_id.in_(ids), Submission.status == "pending"
            )
        ) or 0
    alerts = _reminder_rows(db, user)
    scores = [tw._score_of(db, s.id)["total"] for s in students]
    return ok(
        {
            "studentCount": len(students),
            "activeCount": sum(1 for s in students if s.active),
            "pendingReflections": pending_reflections,
            "pendingSubmissions": pending_submissions,
            "pendingReminders": len(alerts),
            "weeklyCompletion": round(sum(scores) / len(scores), 1) if scores else 0.0,
            "weeklyTrend": [],
            "recentActivity": [],
        }
    )


# ───────────────────── 答题与剧情 ─────────────────────


def _answer_rows(
    db: Session, user: User, source: str | None, student_id: int | None,
    week_no: int | None, status: str | None, keyword: str | None,
) -> list[dict]:
    students = tw.students_in(db, user)
    if student_id:
        students = [s for s in students if s.id == _assert_student_scope(db, user, student_id)]
    ids = [s.id for s in students]
    if not ids:
        return []
    q = select(QuizRecord).where(QuizRecord.user_id.in_(ids))
    if source:
        q = q.where(QuizRecord.source == source)
    if week_no:
        q = q.where(QuizRecord.week == week_no)
    rows = db.scalars(q.order_by(QuizRecord.answered_at.desc())).all()
    out = [tw.answer_dto(db, r) for r in rows]
    if status:
        out = [x for x in out if x["status"] == status]
    if keyword:
        out = [x for x in out if keyword in (x["studentName"] + x["studentNo"] + x["question"]["stem"])]
    return out


@router.get("/answers", summary="答题记录")
def answers(
    classId: str | None = None,
    studentId: int | None = None,
    keyword: str | None = None,
    weekNo: int | None = None,
    levelNo: int | None = None,
    source: str | None = None,
    status: str | None = None,
    page: int = 1,
    pageSize: int = 20,
    user: User = Depends(require_teacher_web),
    db: Session = Depends(get_db),
):
    if classId:
        _assert_class_scope(db, user, classId)
    out = _answer_rows(db, user, source, studentId, weekNo or levelNo, status, keyword)
    if classId:
        out = [x for x in out if x["classId"] == classId]
    p, ps = tw.normalized_paging(page, pageSize)
    return ok(tw.paged(out, p, ps))


@router.get("/tower/levels", summary="星塔关卡列表")
def tower_levels(
    user: User = Depends(require_teacher_web),
    db: Session = Depends(get_db),
):
    terms = db.scalars(
        select(Question.term).where(Question.source == "tower").distinct().order_by(Question.term)
    ).all()
    out = [{"id": t, "name": f"第 {int(t)} 关"} for t in terms if t]
    return ok({"list": out, "total": len(out)})


@router.get("/tower/unanswered", summary="星塔未作答题目")
def tower_unanswered(
    page: int = 1,
    pageSize: int = 20,
    user: User = Depends(require_teacher_web),
    db: Session = Depends(get_db),
):
    return ok(_unanswered(db, user, "tower", page, pageSize))


@router.get("/npc/unanswered", summary="NPC 未作答题目")
def npc_unanswered(
    page: int = 1,
    pageSize: int = 20,
    user: User = Depends(require_teacher_web),
    db: Session = Depends(get_db),
):
    return ok(_unanswered(db, user, "npc", page, pageSize))


def _unanswered(db: Session, user: User, source: str, page: int, page_size: int) -> dict:
    students = tw.students_in(db, user)
    answered = {
        r.q_id
        for r in db.scalars(
            select(QuizRecord).where(QuizRecord.user_id.in_([s.id for s in students] or [0]))
        ).all()
    }
    questions = db.scalars(
        select(Question).where(Question.source == source, Question.enabled.is_(True))
    ).all()
    out = []
    for s in students[:5]:
        for q in questions:
            if q.q_id in answered:
                continue
            out.append(
                {
                    "id": f"{s.id}:{q.q_id}",
                    "studentId": str(s.id),
                    "studentName": s.real_name or "",
                    "studentNo": s.student_no or "",
                    "classId": s.class_id or "",
                    "className": "",
                    "question": {
                        "id": q.q_id,
                        "source": q.source,
                        "levelNo": int(q.term or 0) if (q.term or "").isdigit() else 0,
                        "weekNo": q.week or 0,
                        "knowledgePoint": q.topic or "",
                        "stem": q.question,
                        "options": q.options or [],
                        "answerIndex": q.answer,
                        "analysis": q.explain or "",
                        "version": str(q.version),
                        "updatedAt": tw.iso(q.updated_at) or "",
                        "node": q.event_id or "",
                    },
                    "selectedIndex": None,
                    "correct": None,
                    "answeredAt": None,
                    "durationSec": None,
                    "status": "未作答",
                    "pushedAt": None,
                    "expireAt": None,
                    "windowWeeks": 0,
                    "suddenFlag": False,
                    "earnedStars": 0,
                }
            )
    p, ps = tw.normalized_paging(page, page_size)
    return tw.paged(out, p, ps)


@router.get("/npc/pushes", summary="NPC 题推送记录")
def npc_pushes(
    weekNo: int | None = None,
    page: int = 1,
    pageSize: int = 20,
    user: User = Depends(require_teacher_web),
    db: Session = Depends(get_db),
):
    rows = db.scalars(select(WeeklyTask)).all()
    out = []
    for t in rows:
        if weekNo and t.week != weekNo:
            continue
        for qid in t.question_ids or []:
            out.append(
                {
                    "id": f"{t.id}:{qid}",
                    "question": {"id": qid, "source": "npc", "stem": qid, "options": []},
                    "weekNo": t.week,
                    "pushedAt": tw.iso(t.created_at) or "",
                    "expireAt": tw.iso(t.deadline) or "",
                    "windowWeeks": 2,
                    "status": "已过期" if t.deadline and t.deadline < datetime.now() else "有效",
                }
            )
    p, ps = tw.normalized_paging(page, pageSize)
    return ok(tw.paged(out, p, ps))


@router.get("/teacher/story", summary="剧情进度（教师端，避开学生端 /story）")
def story(
    classId: str | None = None,
    studentId: int | None = None,
    weekNo: int | None = None,
    status: str | None = None,
    page: int = 1,
    pageSize: int = 20,
    user: User = Depends(require_teacher_web),
    db: Session = Depends(get_db),
):
    students = tw.students_in(db, user, classId)
    if studentId:
        students = [s for s in students if s.id == _assert_student_scope(db, user, studentId)]
    events = db.scalars(select(StoryEvent).order_by(StoryEvent.week, StoryEvent.order_idx)).all()
    out = []
    for s in students:
        done = {
            r.event_id
            for r in db.scalars(select(StoryState).where(StoryState.user_id == s.id)).all()
        }
        for e in events:
            if weekNo and e.week != weekNo:
                continue
            row = tw.story_dto(db, e, s, e.event_id in done)
            if status and row["status"] != status:
                continue
            out.append(row)
    p, ps = tw.normalized_paging(page, pageSize)
    return ok(tw.paged(out, p, ps))


@router.get("/stats/checkins", summary="签到次数统计")
def stats_checkins(
    classId: str | None = None,
    studentId: int | None = None,
    page: int = 1,
    pageSize: int = 20,
    user: User = Depends(require_teacher_web),
    db: Session = Depends(get_db),
):
    students = tw.students_in(db, user, classId)
    if studentId:
        students = [s for s in students if s.id == _assert_student_scope(db, user, studentId)]
    rows = [tw.checkin_dto(db, s) for s in students]
    total = sum(r["checkinCount"] for r in rows)
    weeks = sorted({w for r in rows for w in r["completedWeeks"]})
    p, ps = tw.normalized_paging(page, pageSize)
    return ok(
        {
            "summary": {
                "totalCheckins": total,
                "students": len(rows),
                "activeWeeks": len(weeks),
                "byWeek": [{"name": f"第 {w} 周", "value": sum(1 for r in rows if w in r["completedWeeks"])} for w in weeks],
                "updatedAt": tw.iso(datetime.now()),
            },
            "rows": tw.paged(rows, p, ps),
        }
    )


# ───────────────────── 作业 ─────────────────────


@router.get("/homework", summary="作业列表")
def homework_list(
    classId: str | None = None,
    status: str | None = None,
    page: int = 1,
    pageSize: int = 20,
    user: User = Depends(require_teacher_web),
    db: Session = Depends(get_db),
):
    ids = tw.scope_ids(db, user)
    if classId:
        _assert_class_scope(db, user, classId)
        ids = [classId]
    rows = db.scalars(select(Assignment).where(Assignment.class_id.in_(ids or []))).all() if ids else []
    out = [tw.homework_dto(db, a) for a in rows]
    if status:
        out = [x for x in out if x["status"] == status]
    p, ps = tw.normalized_paging(page, pageSize)
    return ok(tw.paged(out, p, ps))


@router.post("/homework", summary="新建作业草稿")
def homework_create(
    body: dict,
    user: User = Depends(require_teacher_web),
    db: Session = Depends(get_db),
):
    title = str(body.get("title") or "").strip()
    if not title:
        raise BizError(BizCode.BAD_PARAM, "作业标题不能为空")
    class_ids = body.get("classIds") or []
    class_id = str(class_ids[0]) if class_ids else (body.get("classId") or "")
    if not class_id:
        raise BizError(BizCode.BAD_PARAM, "请选择发布班级")
    _assert_class_scope(db, user, class_id)
    types = body.get("submitTypes") or ["text"]
    kind = "both" if len(types) > 1 else ("image" if "photo" in types else "text")
    a = Assignment(
        a_id=f"HW-{int(datetime.now().timestamp())}",
        class_id=class_id,
        title=title,
        desc=str(body.get("requirement") or ""),
        term=str(body.get("weekNo") or "") or None,
        type=kind,
        status="draft",
        released_at=None,
        deadline=_parse_dt(body.get("dueAt")),
        created_by=user.id,
    )
    db.add(a)
    db.commit()
    db.refresh(a)
    return ok(tw.homework_dto(db, a))


def _parse_dt(v):
    if not v:
        return None
    try:
        return datetime.fromisoformat(str(v))
    except ValueError:
        return None


@router.put("/homework/{hw_id}/publish", summary="发布作业")
def homework_publish(
    hw_id: int,
    user: User = Depends(require_teacher_web),
    db: Session = Depends(get_db),
):
    a = db.get(Assignment, hw_id)
    if not a:
        raise BizError(BizCode.BAD_PARAM, "作业不存在")
    _assert_class_scope(db, user, a.class_id)
    if a.status != "draft":
        raise BizError(BizCode.DUP, "作业已发布，不能重复发布")
    a.status = "published"
    a.released_at = datetime.now()
    db.commit()
    return ok(tw.homework_dto(db, a))


@router.put("/homework/{hw_id}/unpublish", summary="撤回作业")
def homework_unpublish(
    hw_id: int,
    user: User = Depends(require_teacher_web),
    db: Session = Depends(get_db),
):
    a = db.get(Assignment, hw_id)
    if not a:
        raise BizError(BizCode.BAD_PARAM, "作业不存在")
    _assert_class_scope(db, user, a.class_id)
    if db.scalar(select(func.count(Submission.id)).where(Submission.assignment_id == a.id)):
        raise BizError(BizCode.DUP, "已有学生提交，不能撤回发布")
    a.status = "draft"
    a.released_at = None
    db.commit()
    return ok(tw.homework_dto(db, a))


@router.put("/homework/{hw_id}/due", summary="修改截止时间")
def homework_due(
    hw_id: int,
    body: dict,
    user: User = Depends(require_teacher_web),
    db: Session = Depends(get_db),
):
    a = db.get(Assignment, hw_id)
    if not a:
        raise BizError(BizCode.BAD_PARAM, "作业不存在")
    _assert_class_scope(db, user, a.class_id)
    a.deadline = _parse_dt(body.get("dueAt"))
    db.add(ExportLog(user_id=user.id, scope="teacher_homework_due", detail={"id": hw_id, "dueAt": str(body.get("dueAt"))}))
    db.commit()
    return ok(tw.homework_dto(db, a))


@router.get("/homework/{hw_id}/submissions", summary="作业提交列表")
def homework_submissions(
    hw_id: int,
    status: str | None = None,
    reviewStatus: str | None = None,
    page: int = 1,
    pageSize: int = 20,
    user: User = Depends(require_teacher_web),
    db: Session = Depends(get_db),
):
    a = db.get(Assignment, hw_id)
    if not a:
        raise BizError(BizCode.BAD_PARAM, "作业不存在")
    _assert_class_scope(db, user, a.class_id)
    rows = db.scalars(select(Submission).where(Submission.assignment_id == a.id)).all()
    out = [tw.submission_dto(db, r) for r in rows]
    if status:
        out = [x for x in out if x["status"] == status]
    if reviewStatus:
        out = [x for x in out if x["reviewStatus"] == reviewStatus]
    p, ps = tw.normalized_paging(page, pageSize)
    return ok(tw.paged(out, p, ps))


def _submission_action(db: Session, user: User, sub_id: int, action: str, body: dict) -> dict:
    sub = db.get(Submission, sub_id)
    if not sub:
        raise BizError(BizCode.BAD_PARAM, "提交记录不存在")
    a = db.get(Assignment, sub.assignment_id)
    if a:
        _assert_class_scope(db, user, a.class_id)
    opinion = str(body.get("feedback") or body.get("opinion") or "")
    history = list(sub.review_history or [])
    if action == "feedback":
        sub.review_note = opinion
    elif action == "return":
        sub.status = "rejected"
        sub.review_note = opinion
        sub.revise_count = (sub.revise_count or 0) + 1
    elif action == "excellent":
        sub.grade = "excellent" if body.get("excellent") else None
    elif action == "grade":
        sub.grade = str(body.get("grade") or sub.grade or "")
        if body.get("score") is not None:
            sub.score = int(body["score"])
        # 评分即表示批改完成，学生端应看到「已通过」而非一直待审核
        sub.status = "approved"
    else:
        raise BizError(BizCode.BAD_PARAM, "不支持的批改动作")
    sub.reviewed_by = user.id
    sub.reviewed_at = datetime.now()
    history.append(
        {"at": tw.iso(sub.reviewed_at), "by": user.id, "status": sub.status, "score": sub.score, "grade": sub.grade, "note": opinion}
    )
    sub.review_history = history
    db.add(
        ExportLog(
            user_id=user.id,
            scope=f"teacher_submission_{action}",
            class_id=a.class_id if a else None,
            detail={"submissionId": sub_id, "note": opinion},
        )
    )
    db.commit()
    return tw.submission_dto(db, sub)


@router.put("/submissions/{sub_id}/feedback", summary="填写批阅意见")
def submission_feedback(sub_id: int, body: dict, user: User = Depends(require_teacher_web), db: Session = Depends(get_db)):
    return ok(_submission_action(db, user, sub_id, "feedback", body))


@router.put("/submissions/{sub_id}/return", summary="退回重交")
def submission_return(sub_id: int, body: dict, user: User = Depends(require_teacher_web), db: Session = Depends(get_db)):
    return ok(_submission_action(db, user, sub_id, "return", body))


@router.put("/submissions/{sub_id}/excellent", summary="标记优秀作品")
def submission_excellent(sub_id: int, body: dict, user: User = Depends(require_teacher_web), db: Session = Depends(get_db)):
    return ok(_submission_action(db, user, sub_id, "excellent", body))


@router.put("/submissions/{sub_id}/grade", summary="评分与等级")
def submission_grade(sub_id: int, body: dict, user: User = Depends(require_teacher_web), db: Session = Depends(get_db)):
    return ok(_submission_action(db, user, sub_id, "grade", body))


# ───────────────────── 感悟审核 ─────────────────────


@router.get("/reflections", summary="感悟审核列表")
def reflections(
    classId: str | None = None,
    status: str | None = None,
    scope: str | None = None,
    keyword: str | None = None,
    page: int = 1,
    pageSize: int = 20,
    user: User = Depends(require_teacher_web),
    db: Session = Depends(get_db),
):
    students = tw.students_in(db, user, classId)
    ids = [s.id for s in students]
    rows = db.scalars(
        select(EchoPost).where(
            EchoPost.status.in_(["pending_teacher", "pending_admin", "published", "rejected"]),
            EchoPost.user_id.in_(ids or [0]),
        )
    ).all() if ids else []
    out = [tw.reflection_dto(db, p) for p in rows]
    if status:
        out = [x for x in out if x["status"] == status or x["statusCode"] == status]
    if scope:
        out = [x for x in out if x["scope"] == scope]
    if keyword:
        out = [x for x in out if keyword in (x["studentName"] + x["content"])]
    p, ps = tw.normalized_paging(page, pageSize)
    return ok(tw.paged(out, p, ps))


@router.put("/reflections/{post_id}/{action}", summary="感悟审核动作")
def reflection_action(
    post_id: int,
    action: str,
    body: dict,
    user: User = Depends(require_teacher_web),
    db: Session = Depends(get_db),
):
    p = db.get(EchoPost, post_id)
    if not p:
        raise BizError(BizCode.BAD_PARAM, "感悟不存在")
    author = db.get(User, p.user_id)
    if not author or author.class_id not in tw.scope_ids(db, user):
        raise BizError(BizCode.FORBIDDEN, "该感悟不在授权班级内")
    opinion = str(body.get("opinion") or "")
    if action == "approve":
        p.status = "published"
        p.scope = "class"
        p.published_at = datetime.now()
    elif action == "reject":
        p.status = "rejected"
        p.published_at = None
    elif action == "recommend":
        p.status = "pending_admin"
    elif action == "recall":
        p.status = "rejected"
        p.published_at = None
    elif action == "publish-school":
        if user.role != "admin":
            raise BizError(BizCode.FORBIDDEN, "只有管理员可以全校发布")
        p.status = "published"
        p.scope = "school"
        p.published_at = datetime.now()
    else:
        raise BizError(BizCode.BAD_PARAM, "不支持的审核动作")
    p.review_note = opinion
    p.reviewed_at = datetime.now()
    p.reviewer_id = user.id
    db.add(ExportLog(user_id=user.id, scope=f"teacher_reflection_{action}", class_id=author.class_id, detail={"postId": post_id, "opinion": opinion}))
    db.commit()
    return ok(tw.reflection_dto(db, p))


# ───────────────────── 统计与提醒 ─────────────────────


@router.get("/stats/student/{student_id}", summary="学生学习趋势")
def stats_student(student_id: int, user: User = Depends(require_teacher_web), db: Session = Depends(get_db)):
    s = _assert_student_scope(db, user, student_id)
    return ok(tw.trend_dto(db, s))


@router.get("/stats/class/{class_id}/completion", summary="班级完成率")
def stats_class_completion(class_id: str, user: User = Depends(require_teacher_web), db: Session = Depends(get_db)):
    _assert_class_scope(db, user, class_id)
    c = db.scalar(select(Class).where(Class.class_id == class_id))
    if not c:
        raise BizError(BizCode.BAD_PARAM, "班级不存在")
    return ok(tw.class_stat_dto(db, c))


@router.get("/stats/class/{class_id}/score-dist", summary="班级分数分布")
def stats_class_score_dist(class_id: str, user: User = Depends(require_teacher_web), db: Session = Depends(get_db)):
    return stats_class_completion(class_id, user, db)


@router.get("/stats/cross-class", summary="跨班统计")
def stats_cross_class(
    page: int = 1,
    pageSize: int = 20,
    user: User = Depends(require_teacher_web),
    db: Session = Depends(get_db),
):
    ids = tw.scope_ids(db, user)
    classes = db.scalars(select(Class).where(Class.class_id.in_(ids or []))).all() if ids else []
    out = [tw.class_stat_dto(db, c) for c in classes]
    for i, row in enumerate(sorted(out, key=lambda x: -x["avgScore"]), 1):
        row["rank"] = i
    p, ps = tw.normalized_paging(page, pageSize)
    return ok(tw.paged(out, p, ps))


@router.get("/stats/question-error-rate", summary="题目错误率")
def stats_question_error_rate(
    classId: str | None = None,
    page: int = 1,
    pageSize: int = 20,
    user: User = Depends(require_teacher_web),
    db: Session = Depends(get_db),
):
    students = tw.students_in(db, user, classId)
    ids = [s.id for s in students]
    rows = db.scalars(select(QuizRecord).where(QuizRecord.user_id.in_(ids or [0]))).all() if ids else []
    by_q: dict[str, list[bool]] = {}
    for r in rows:
        by_q.setdefault(r.q_id, []).append(bool(r.correct))
    questions = {q.q_id: q for q in db.scalars(select(Question)).all()}
    out = []
    for qid, vals in by_q.items():
        q = questions.get(qid)
        wrong = sum(1 for v in vals if not v)
        out.append(
            {
                "questionId": qid,
                "stem": q.question if q else qid,
                "knowledgePoint": (q.topic if q else "") or "",
                "errorRate": round(wrong * 100 / len(vals), 1),
                "answerCount": len(vals),
                "wrongCount": wrong,
            }
        )
    p, ps = tw.normalized_paging(page, pageSize)
    return ok(tw.paged(out, p, ps))


_TYPE_MAP = {
    "no_recent_story": "长期未参与",
    "never_started": "长期未参与",
    "hw_overdue": "作业逾期",
    "repeated_wrong": "知识点反复错",
    "burst_completion": "突击预警",
}


def _reminder_rows(db: Session, user: User) -> list[dict]:
    rows = []
    handled = {
        r.ref_id: r
        for r in db.scalars(
            select(EventLog).where(EventLog.user_id == user.id, EventLog.type == "reminder_handled")
        ).all()
    }
    for cid in tw.scope_ids(db, user):
        for student in tw.students_in(db, user, cid):
            last = db.scalar(
                select(StoryState.done_at)
                .where(StoryState.user_id == student.id, StoryState.done_at.is_not(None))
                .order_by(StoryState.done_at.desc())
                .limit(1)
            )
            types = []
            if not last:
                types.append("never_started")
            elif (datetime.now() - last).days >= 7:
                types.append("no_recent_story")
            assigns = db.scalars(
                select(Assignment).where(Assignment.class_id == cid, Assignment.status.in_(("published", "closed")))
            ).all()
            submitted = {x.assignment_id for x in db.scalars(select(Submission).where(Submission.user_id == student.id)).all()}
            if any(a.id not in submitted and a.deadline and a.deadline < datetime.now() for a in assigns):
                types.append("hw_overdue")
            wrong = db.scalar(
                select(func.count(QuizRecord.id)).where(QuizRecord.user_id == student.id, QuizRecord.correct.is_(False))
            ) or 0
            if wrong >= 3:
                types.append("repeated_wrong")
            for t in types:
                key = f"{student.id}:{t}"
                h = handled.get(key)
                extra = h.extra if h else {}
                rows.append(
                    {
                        "id": key,
                        "type": _TYPE_MAP.get(t, "长期未参与"),
                        "studentId": str(student.id),
                        "studentName": student.real_name or "",
                        "classId": cid,
                        "className": tw.class_names(db).get(cid, cid),
                        "reason": {
                            "no_recent_story": "已超过 7 天没有推进剧情",
                            "never_started": "还没有开始剧情",
                            "hw_overdue": "有作业逾期未交",
                            "repeated_wrong": "同一知识点反复答错",
                        }.get(t, "教学提示"),
                        "createdAt": tw.iso(h.created_at if h else datetime.now()) or "",
                        "handled": h is not None,
                        "handleNote": (extra or {}).get("note", ""),
                        "handledBy": str(user.id) if h else "",
                        "handledAt": tw.iso(h.created_at) if h else None,
                        "focus": bool((extra or {}).get("focus")),
                    }
                )
    return rows


@router.get("/reminders", summary="教学提醒")
def reminders(
    classId: str | None = None,
    type: str | None = None,
    handled: str | None = None,
    focus: str | None = None,
    page: int = 1,
    pageSize: int = 20,
    user: User = Depends(require_teacher_web),
    db: Session = Depends(get_db),
):
    out = _reminder_rows(db, user)
    if classId:
        out = [x for x in out if x["classId"] == classId]
    if type:
        out = [x for x in out if x["type"] == type]
    if handled is not None:
        want = str(handled).lower() == "true"
        out = [x for x in out if x["handled"] == want]
    if focus is not None:
        want = str(focus).lower() == "true"
        out = [x for x in out if x["focus"] == want]
    p, ps = tw.normalized_paging(page, pageSize)
    return ok(tw.paged(out, p, ps))


@router.put("/reminders/{reminder_id}/handled", summary="处理教学提醒")
def reminder_handled(
    reminder_id: str,
    body: dict,
    user: User = Depends(require_teacher_web),
    db: Session = Depends(get_db),
):
    student_id = reminder_id.split(":")[0]
    _assert_student_scope(db, user, int(student_id))
    db.add(
        EventLog(
            user_id=user.id,
            type="reminder_handled",
            ref_id=reminder_id,
            extra={"note": str(body.get("note") or ""), "focus": bool(body.get("focus"))},
        )
    )
    db.commit()
    rows = {x["id"]: x for x in _reminder_rows(db, user)}
    row = rows.get(reminder_id)
    if not row:
        raise BizError(BizCode.BAD_PARAM, "提醒不存在")
    return ok(row)


# ───────────────────── 报表与导出 ─────────────────────


def _report(db: Session, user: User, params: dict) -> dict:
    report_type = str(params.get("type") or "summary")
    students = tw.students_in(db, user, params.get("classId"))
    if params.get("studentId"):
        students = [s for s in students if s.id == int(params["studentId"])]
    rows: list[list] = []
    for s in students:
        score = tw._score_of(db, s.id)
        if report_type == "learning":
            rows.append([s.real_name or "", s.student_no or "", s.class_id or "", score["total"], tw._stars_of(db, s.id)])
        elif report_type == "scores":
            rows.append([s.real_name or "", score["star"], score["story"], score["hw"], score["total"]])
        elif report_type == "checkins":
            c = tw.checkin_dto(db, s)
            rows.append([c["studentName"], c["checkinCount"], "、".join(map(str, c["completedWeeks"])), c["lastCheckinAt"]])
        elif report_type == "homework":
            subs = db.scalars(select(Submission).where(Submission.user_id == s.id)).all()
            for sub in subs:
                rows.append([s.real_name or "", str(sub.assignment_id), sub.status, tw.iso(sub.submitted_at)])
        elif report_type == "answers":
            recs = db.scalars(select(QuizRecord).where(QuizRecord.user_id == s.id)).all()
            for r in recs:
                rows.append([s.real_name or "", r.q_id, "正确" if r.correct else "错误", tw.iso(r.answered_at)])
        elif report_type == "reflections":
            posts = db.scalars(
                select(EchoPost).where(EchoPost.user_id == s.id, EchoPost.status != "draft")
            ).all()
            for p in posts:
                rows.append([s.real_name or "", (p.text or "")[:30], p.status, tw.iso(p.created_at)])
        else:
            rows.append([s.class_id or "", 1, score["total"], 0])
    return tw.report_dto(db, report_type, params.get("classId") or "授权班级", rows)


@router.get("/reports/preview", summary="报表预览")
def reports_preview(
    type: str = "summary",
    classId: str | None = None,
    studentId: int | None = None,
    weekNo: int | None = None,
    user: User = Depends(require_teacher_web),
    db: Session = Depends(get_db),
):
    return ok(_report(db, user, {"type": type, "classId": classId, "studentId": studentId, "weekNo": weekNo}))


@router.post("/exports", summary="导出并留痕")
def exports(
    body: dict,
    user: User = Depends(require_teacher_web),
    db: Session = Depends(get_db),
):
    data = _report(db, user, body)
    db.add(
        ExportLog(
            user_id=user.id,
            scope=f"teacher_export_{body.get('type')}",
            class_id=body.get("classId"),
            detail={"format": body.get("format") or "xlsx", "rows": len(data["rows"])},
        )
    )
    db.commit()
    return ok(data)


@router.get("/export-logs", summary="导出日志")
def export_logs(
    page: int = 1,
    pageSize: int = 20,
    user: User = Depends(require_teacher_web),
    db: Session = Depends(get_db),
):
    rows = db.scalars(select(ExportLog).order_by(ExportLog.id.desc())).all()
    operators = {u.id: u for u in db.scalars(select(User)).all()}
    out = []
    for r in rows:
        op = operators.get(r.user_id)
        out.append(
            {
                "id": str(r.id),
                "reportType": r.scope,
                "scope": r.class_id or "全部",
                "operator": (op.real_name if op else "") or "",
                "time": tw.iso(r.at) or "",
                "format": (r.detail or {}).get("format", ""),
            }
        )
    p, ps = tw.normalized_paging(page, pageSize)
    return ok(tw.paged(out, p, ps))


# ───────────────────── 权限与数据安全 ─────────────────────


@router.get("/audit-trails", summary="审计轨迹")
def audit_trails(
    keyword: str | None = None,
    action: str | None = None,
    page: int = 1,
    pageSize: int = 20,
    user: User = Depends(require_teacher_web),
    db: Session = Depends(get_db),
):
    rows = db.scalars(select(ExportLog).order_by(ExportLog.id.desc())).all()
    operators = {u.id: u for u in db.scalars(select(User)).all()}
    out = []
    for r in rows:
        op = operators.get(r.user_id)
        item = {
            "id": str(r.id),
            "action": r.scope,
            "operator": (op.real_name if op else "") or "",
            "target": r.class_id or "",
            "time": tw.iso(r.at) or "",
            "note": str((r.detail or {}).get("note") or ""),
        }
        if keyword and keyword not in (item["operator"] + item["action"]):
            continue
        if action and action != item["action"]:
            continue
        out.append(item)
    p, ps = tw.normalized_paging(page, pageSize)
    return ok(tw.paged(out, p, ps))


@router.get("/permission-matrix", summary="权限矩阵")
def permission_matrix(user: User = Depends(require_teacher_web)):
    out = [
        {"role": "任课教师", "scope": "所授班级", "homework": "增删改查", "reflection": "本班审核与推荐", "export": "本班", "security": "只读"},
        {"role": "学校管理员", "scope": "全校", "homework": "全部", "reflection": "终审与全校发布", "export": "全部", "security": "完整"},
        {"role": "技术维护", "scope": "无业务数据", "homework": "无", "reflection": "无", "export": "无", "security": "系统状态"},
    ]
    return ok({"list": out, "total": len(out)})


@router.get("/permission-checks", summary="权限自检记录")
def permission_checks(page: int = 1, pageSize: int = 20, user: User = Depends(require_teacher_web), db: Session = Depends(get_db)):
    rows = db.scalars(
        select(EventLog).where(EventLog.user_id == user.id, EventLog.type == "permission_check").order_by(EventLog.id.desc())
    ).all()
    out = [
        {
            "id": str(r.id),
            "operator": user.real_name or "",
            "time": tw.iso(r.created_at) or "",
            "note": (r.extra or {}).get("note", ""),
            "status": "已登记",
        }
        for r in rows
    ]
    p, ps = tw.normalized_paging(page, pageSize)
    return ok(tw.paged(out, p, ps))


@router.post("/permission-check", summary="登记权限自检")
def permission_check(body: dict, user: User = Depends(require_teacher_web), db: Session = Depends(get_db)):
    r = EventLog(user_id=user.id, type="permission_check", ref_id="permission_check", extra={"note": str(body.get("note") or "")})
    db.add(r)
    db.commit()
    return ok(
        {
            "id": str(r.id),
            "operator": user.real_name or "",
            "time": tw.iso(r.created_at) or "",
            "note": str(body.get("note") or ""),
            "status": "已登记",
        }
    )


@router.get("/data-corrections", summary="数据更正申请列表")
def data_corrections(page: int = 1, pageSize: int = 20, user: User = Depends(require_teacher_web), db: Session = Depends(get_db)):
    rows = db.scalars(
        select(EventLog).where(EventLog.type == "data_correction").order_by(EventLog.id.desc())
    ).all()
    out = []
    for r in rows:
        e = r.extra or {}
        out.append(
            {
                "id": str(r.id),
                "type": e.get("type", "更正"),
                "target": e.get("target", ""),
                "reason": e.get("reason", ""),
                "operator": (db.get(User, r.user_id).real_name if db.get(User, r.user_id) else ""),
                "time": tw.iso(r.created_at) or "",
                "status": "待处理",
            }
        )
    p, ps = tw.normalized_paging(page, pageSize)
    return ok(tw.paged(out, p, ps))


@router.post("/data-corrections", summary="登记数据更正申请（不直接删除）")
def data_correction_create(body: dict, user: User = Depends(require_teacher_web), db: Session = Depends(get_db)):
    kind = str(body.get("type") or "更正")
    if kind not in ("更正", "删除"):
        raise BizError(BizCode.BAD_PARAM, "type 只能是更正或删除")
    r = EventLog(
        user_id=user.id,
        type="data_correction",
        ref_id=str(body.get("target") or ""),
        extra={"type": kind, "target": str(body.get("target") or ""), "reason": str(body.get("reason") or "")},
    )
    db.add(r)
    db.commit()
    return ok(
        {
            "id": str(r.id),
            "type": kind,
            "target": str(body.get("target") or ""),
            "reason": str(body.get("reason") or ""),
            "operator": user.real_name or "",
            "time": tw.iso(r.created_at) or "",
            "status": "待处理",
        }
    )


# ───────────────────── 教师账号管理（管理员） ─────────────────────


@router.get("/teachers", summary="教师账号列表")
def teachers(
    keyword: str | None = None,
    status: str | None = None,
    classId: str | None = None,
    page: int = 1,
    pageSize: int = 20,
    user: User = Depends(require_admin_web),
    db: Session = Depends(get_db),
):
    rows = db.scalars(select(User).where(User.role.in_(("teacher", "admin", "tech")))).all()
    out = [tw.teacher_dto(db, u) for u in rows]
    if keyword:
        out = [x for x in out if keyword in (x["name"] + x["staffNo"] + x["username"])]
    if status:
        out = [x for x in out if x["status"] == status]
    if classId:
        out = [x for x in out if classId in x["classIds"]]
    p, ps = tw.normalized_paging(page, pageSize)
    return ok(tw.paged(out, p, ps))


@router.post("/teachers", summary="新增教师账号")
def teacher_create(body: dict, user: User = Depends(require_admin_web), db: Session = Depends(get_db)):
    name = str(body.get("name") or "").strip()
    staff_no = str(body.get("staffNo") or "").strip()
    if not name or not staff_no:
        raise BizError(BizCode.BAD_PARAM, "姓名与工号不能为空")
    if db.scalar(select(User).where(User.employee_no == staff_no)):
        raise BizError(BizCode.DUP, "工号已存在")
    raw_pwd = str(body.get("password") or "demo123")
    u = User(
        openid=f"teacher:{staff_no}",
        employee_no=staff_no,
        real_name=name,
        phone=body.get("phone"),
        email=body.get("email"),
        role="teacher",
        password_hash=_hash_password(raw_pwd),
        active=True,
    )
    db.add(u)
    db.commit()
    db.refresh(u)
    for cid in body.get("classIds") or []:
        db.add(ClassTeacher(class_id=str(cid), user_id=u.id))
    db.add(ExportLog(user_id=user.id, scope="teacher_create", detail={"userId": u.id, "name": name}))
    db.commit()
    return ok(tw.teacher_dto(db, u))


def _teacher(db: Session, user_id: int) -> User:
    u = db.get(User, user_id)
    if not u or u.role not in TEACHER_ROLES:
        raise BizError(BizCode.BAD_PARAM, "教师账号不存在")
    return u


@router.put("/teachers/{user_id}", summary="维护教师基本信息")
def teacher_update(user_id: int, body: dict, user: User = Depends(require_admin_web), db: Session = Depends(get_db)):
    u = _teacher(db, user_id)
    for key, attr in (("name", "real_name"), ("phone", "phone"), ("email", "email")):
        if key in body:
            setattr(u, attr, body[key])
    if "staffNo" in body:
        u.employee_no = str(body["staffNo"])
    db.add(ExportLog(user_id=user.id, scope="teacher_update", detail={"userId": user_id, "fields": list(body.keys())}))
    db.commit()
    return ok(tw.teacher_dto(db, u))


@router.put("/teachers/{user_id}/status", summary="启停教师账号")
def teacher_status(user_id: int, body: dict, user: User = Depends(require_admin_web), db: Session = Depends(get_db)):
    u = _teacher(db, user_id)
    u.active = str(body.get("status") or "启用") == "启用"
    db.add(ExportLog(user_id=user.id, scope="teacher_status", detail={"userId": user_id, "status": body.get("status")}))
    db.commit()
    return ok(tw.teacher_dto(db, u))


@router.put("/teachers/{user_id}/password", summary="重置教师密码")
def teacher_password(user_id: int, body: dict, user: User = Depends(require_admin_web), db: Session = Depends(get_db)):
    u = _teacher(db, user_id)
    raw = str(body.get("password") or "demo123")
    u.password_hash = _hash_password(raw)
    db.add(ExportLog(user_id=user.id, scope="teacher_password", detail={"userId": user_id}))
    db.commit()
    return ok(tw.teacher_dto(db, u))


@router.put("/teachers/{user_id}/classes", summary="绑定教师班级")
def teacher_classes(user_id: int, body: dict, user: User = Depends(require_admin_web), db: Session = Depends(get_db)):
    u = _teacher(db, user_id)
    ids = [str(x) for x in (body.get("classIds") or [])]
    db.query(ClassTeacher).filter(ClassTeacher.user_id == u.id).delete()
    for cid in ids:
        db.add(ClassTeacher(class_id=cid, user_id=u.id))
    db.add(ExportLog(user_id=user.id, scope="teacher_classes", detail={"userId": user_id, "classIds": ids}))
    db.commit()
    return ok(tw.teacher_dto(db, u))


@router.put("/teachers/{user_id}/scope", summary="设置教师课程与周次范围")
def teacher_scope(user_id: int, body: dict, user: User = Depends(require_admin_web), db: Session = Depends(get_db)):
    u = _teacher(db, user_id)
    ids = [str(x) for x in (body.get("classIds") or [])]
    if ids:
        db.query(ClassTeacher).filter(ClassTeacher.user_id == u.id).delete()
        for cid in ids:
            db.add(ClassTeacher(class_id=cid, user_id=u.id))
    db.add(
        EventLog(
            user_id=user.id,
            type="teacher_scope",
            ref_id=str(user_id),
            extra={"classIds": ids, "course": str(body.get("course") or ""), "weekRange": str(body.get("weekRange") or "")},
        )
    )
    db.commit()
    return ok(tw.teacher_dto(db, u))


@router.get("/teacher-logs", summary="教师变更日志")
def teacher_logs(page: int = 1, pageSize: int = 20, user: User = Depends(require_admin_web), db: Session = Depends(get_db)):
    rows = db.scalars(
        select(ExportLog).where(ExportLog.scope.like("teacher_%")).order_by(ExportLog.id.desc())
    ).all()
    operators = {u.id: u for u in db.scalars(select(User)).all()}
    out = []
    for r in rows:
        detail = r.detail or {}
        target = db.get(User, int(detail.get("userId") or 0))
        op = operators.get(r.user_id)
        out.append(
            {
                "id": str(r.id),
                "teacherId": str(detail.get("userId") or ""),
                "teacherName": (target.real_name if target else ""),
                "action": r.scope,
                "detail": str(detail),
                "operator": (op.real_name if op else ""),
                "time": tw.iso(r.at) or "",
            }
        )
    p, ps = tw.normalized_paging(page, pageSize)
    return ok(tw.paged(out, p, ps))
