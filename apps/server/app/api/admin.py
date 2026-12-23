"""管理员端路由（admin 前缀）。

依据需求单 A11（管理员查看全部班级）、K2（总管理员跨班查看）、
K3（技术维护人员默认不浏览业务数据）、G9/G10（感悟终审与下架）、
J8/J9（导出人员范围与留痕）。

权限：仅 `role == "admin"` 可访问，教师一律 403。

★ 隐私红线：本文件同样**不得** import `mood_logs` / `diary`。
管理员也不看学生情绪与私人笔记（K4/K5/K7 默认仅本人可见）。
"""
from datetime import datetime

from fastapi import APIRouter, Depends, Query
from sqlalchemy import delete, func, select
from sqlalchemy.orm import Session

from app.core.database import get_db
from app.core.errors import BizCode, BizError, ok
from app.core.security import require_role
from app.models import (
    Assignment,
    Class,
    ClassRoster,
    ClassTeacher,
    EchoPost,
    ExportLog,
    QuizRecord,
    StoryState,
    Submission,
    User,
)
from app.services import echo_service
from app.services import stats_service as ss
from app.services import teacher_service as ts

router = APIRouter(tags=["管理员端"], prefix="/admin")


def _require_admin(user: User = Depends(require_role("admin"))) -> User:
    return user


# ───────────────────── 全局视图（A11 / K2） ─────────────────────


@router.get("/classes", summary="全部班级与基本情况（A11）")
def all_classes(user: User = Depends(_require_admin), db: Session = Depends(get_db)):
    classes = list(db.scalars(select(Class).order_by(Class.class_id)).all())
    out = []
    for c in classes:
        stu_cnt = db.scalar(
            select(func.count(User.id)).where(
                User.class_id == c.class_id, User.role == "student"
            )
        ) or 0
        active_cnt = db.scalar(
            select(func.count(User.id)).where(
                User.class_id == c.class_id,
                User.role == "student",
                User.active.is_(True),
            )
        ) or 0
        teacher_cnt = db.scalar(
            select(func.count(ClassTeacher.id)).where(
                ClassTeacher.class_id == c.class_id
            )
        ) or 0
        out.append(
            {
                "classId": c.class_id,
                "name": c.name,
                "grade": c.grade,
                "studentCount": int(stu_cnt),
                "activeCount": int(active_cnt),
                "teacherCount": int(teacher_cnt),
            }
        )
    return ok({"list": out, "total": len(out)})


@router.post("/classes", summary="新增班级（显式建班，收敛导入时 className 隐式建班）")
def create_class(
    body: dict,
    user: User = Depends(_require_admin),
    db: Session = Depends(get_db),
):
    class_id = str(body.get("classId") or "").strip()
    name = str(body.get("name") or "").strip()
    if not class_id or not name:
        raise BizError(BizCode.BAD_PARAM, "classId 与 name 必填")
    if db.scalar(select(Class).where(Class.class_id == class_id)):
        raise BizError(BizCode.DUP, "该班级代码已存在")
    c = Class(class_id=class_id, name=name, grade=body.get("grade") or None)
    db.add(c)
    db.commit()
    db.refresh(c)
    _audit(db, user, "class_create", {"classId": class_id, "name": name})
    return ok({"classId": c.class_id, "name": c.name, "grade": c.grade})


@router.put("/classes/{class_id}", summary="修改班级名称/年级")
def update_class(
    class_id: str,
    body: dict,
    user: User = Depends(_require_admin),
    db: Session = Depends(get_db),
):
    c = db.scalar(select(Class).where(Class.class_id == class_id))
    if not c:
        raise BizError(BizCode.BAD_PARAM, "班级不存在")
    if body.get("name"):
        c.name = str(body["name"]).strip()
    if "grade" in body:
        c.grade = str(body["grade"]) if body["grade"] else None
    db.commit()
    _audit(db, user, "class_update", {"classId": class_id, "name": c.name})
    return ok({"classId": c.class_id, "name": c.name, "grade": c.grade})


@router.get("/overview", summary="全局数据概览（不含心理数据）")
def overview(user: User = Depends(_require_admin), db: Session = Depends(get_db)):
    """全站规模概览。

    只统计教学类数据（人数、作业、答题、剧情段），
    **不含任何情绪或私人笔记统计**——那部分对管理员也不可见。
    """
    return ok(
        {
            "classes": db.scalar(select(func.count(Class.id))) or 0,
            "students": db.scalar(
                select(func.count(User.id)).where(User.role == "student")
            )
            or 0,
            "teachers": db.scalar(
                select(func.count(User.id)).where(User.role == "teacher")
            )
            or 0,
            "assignments": db.scalar(select(func.count(Assignment.id))) or 0,
            "submissions": db.scalar(select(func.count(Submission.id))) or 0,
            "quizRecords": db.scalar(select(func.count(QuizRecord.id))) or 0,
            "storyDone": db.scalar(
                select(func.count(StoryState.id)).where(
                    StoryState.done_at.is_not(None)
                )
            )
            or 0,
            "echoPublished": db.scalar(
                select(func.count(EchoPost.id)).where(EchoPost.status == "published")
            )
            or 0,
            "exportLogs": db.scalar(select(func.count(ExportLog.id))) or 0,
            "serverNow": datetime.now().isoformat(sep=" "),
        }
    )


# ───────────────────── D 类群体统计与排名（管理员：非隐私数据可见） ─────────────────────


@router.get("/stats/grades", summary="可选年级列表")
def stats_grades(user: User = Depends(_require_admin), db: Session = Depends(get_db)):
    return ok({"list": ss.grade_options(db)})


@router.get("/stats/classes", summary="可统计班级列表")
def stats_classes(user: User = Depends(_require_admin), db: Session = Depends(get_db)):
    rows = db.execute(select(Class.class_id, Class.name, Class.grade)).all()
    return ok(
        {
            "list": [
                {"classId": r[0], "name": r[1], "grade": r[2]}
                for r in rows
            ]
        }
    )


@router.get("/stats/overview", summary="D1 全局平均分与分数分布")
def stats_overview(user: User = Depends(_require_admin), db: Session = Depends(get_db)):
    """全站平时分汇总，仅教学行为，不含任何心理数据。"""
    students = list(
        db.scalars(select(User).where(User.role == "student")).all()
    )
    entries = [ss._entry(db, s) for s in students]
    totals = [e["total"] for e in entries]
    avg = round(sum(totals) / len(totals), 1) if totals else 0.0
    return ok(
        {
            "studentCount": len(students),
            "average": avg,
            "max": max(totals) if totals else 0.0,
            "min": min(totals) if totals else 0.0,
            "distribution": ss._distribution(totals),
            "generatedAt": datetime.now().isoformat(sep=" "),
            "note": "仅用于教学分析，不作心理诊断",
        }
    )


@router.get("/stats/class/{class_id}/score", summary="D1 班级平均分与分数分布")
def stats_class_score(
    class_id: str,
    user: User = Depends(_require_admin),
    db: Session = Depends(get_db),
):
    return ok(ss.class_score_stats(db, class_id))


@router.get("/stats/class/{class_id}/ranking", summary="D2 班级排名")
def stats_class_ranking(
    class_id: str,
    user: User = Depends(_require_admin),
    db: Session = Depends(get_db),
):
    return ok(ss.class_ranking(db, class_id))


@router.get("/stats/grade/{grade}/ranking", summary="D2 同年级排名")
def stats_grade_ranking(
    grade: str,
    user: User = Depends(_require_admin),
    db: Session = Depends(get_db),
):
    return ok(ss.grade_ranking(db, grade))


@router.get("/stats/class/{class_id}/completion", summary="D3 班级完成率（按周次）")
def stats_class_completion(
    class_id: str,
    user: User = Depends(_require_admin),
    db: Session = Depends(get_db),
):
    return ok(ss.class_completion(db, class_id))


@router.get("/classes/{class_id}/students", summary="跨班查看学生（K2）")
def class_students(
    class_id: str,
    keyword: str | None = Query(None),
    user: User = Depends(_require_admin),
    db: Session = Depends(get_db),
):
    return ok(ts.student_overview(db, class_id, keyword))


@router.get("/search/students", summary="全站学生搜索（按姓名/学号）")
def search_students(
    keyword: str = Query(min_length=1),
    user: User = Depends(_require_admin),
    db: Session = Depends(get_db),
):
    kw = keyword.strip()
    rows = list(
        db.scalars(
            select(User)
            .where(
                User.role == "student",
                (User.real_name.contains(kw))
                | (User.student_no.contains(kw))
                | (User.nick.contains(kw)),
            )
            .limit(50)
        ).all()
    )
    return ok(
        {
            "list": [
                {
                    "userId": r.id,
                    "studentNo": r.student_no,
                    "realName": r.real_name,
                    "nick": r.nick,
                    "classId": r.class_id,
                    "active": r.active,
                }
                for r in rows
            ],
            "total": len(rows),
        }
    )


# ───────────────────── 名册管理 ─────────────────────


@router.post("/roster/import", summary="导入班级名册（覆盖式替换）")
def import_roster(
    body: dict,
    user: User = Depends(_require_admin),
    db: Session = Depends(get_db),
):
    """导入名册。

    body: {classId, className?, rows: [{studentNo, name}, ...]}
    覆盖式替换该班名册——与教师端行为一致，避免新旧名册混杂。
    """
    class_id = str(body.get("classId") or "").strip()
    rows = body.get("rows") or []
    if not class_id:
        raise BizError(BizCode.BAD_PARAM, "classId 必填")
    if not isinstance(rows, list) or not rows:
        raise BizError(BizCode.BAD_PARAM, "rows 不能为空")

    class_name = body.get("className")
    if class_name:
        c = db.scalar(select(Class).where(Class.class_id == class_id))
        if not c:
            db.add(Class(class_id=class_id, name=str(class_name)))
        else:
            c.name = str(class_name)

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
                class_name=class_name,
                student_no=no,
                name=name,
                imported_by=user.id,
            )
        )
        count += 1
    db.commit()
    return ok({"classId": class_id, "imported": count, "replaced": True})


@router.get("/roster/{class_id}", summary="查看班级名册")
def get_roster(
    class_id: str,
    user: User = Depends(_require_admin),
    db: Session = Depends(get_db),
):
    rows = list(
        db.scalars(
            select(ClassRoster)
            .where(ClassRoster.class_id == class_id)
            .order_by(ClassRoster.student_no)
        ).all()
    )
    return ok(
        {
            "classId": class_id,
            "list": [
                {
                    "studentNo": r.student_no,
                    "name": r.name,
                    "importedAt": r.imported_at.isoformat(sep=" ")
                    if r.imported_at
                    else None,
                }
                for r in rows
            ],
            "total": len(rows),
        }
    )


# ───────────────────── 账号状态 ─────────────────────


@router.patch("/students/{user_id}/status", summary="设置学生在学/退出状态（A7）")
def set_student_status(
    user_id: int,
    body: dict,
    user: User = Depends(_require_admin),
    db: Session = Depends(get_db),
):
    s = db.get(User, user_id)
    if not s or s.role != "student":
        raise BizError(BizCode.BAD_PARAM, "学生不存在")
    if "active" not in body:
        raise BizError(BizCode.BAD_PARAM, "active 必填")
    s.active = bool(body["active"])
    db.commit()
    return ok({"userId": s.id, "active": s.active})


@router.patch("/users/{user_id}/role", summary="调整账号角色（teacher / admin）")
def set_role(
    user_id: int,
    body: dict,
    user: User = Depends(_require_admin),
    db: Session = Depends(get_db),
):
    target = db.get(User, user_id)
    if not target:
        raise BizError(BizCode.BAD_PARAM, "账号不存在")
    role = str(body.get("role") or "")
    if role not in ("student", "teacher", "admin"):
        raise BizError(BizCode.BAD_PARAM, "role 只能是 student / teacher / admin")
    # 防止管理员把自己降级导致无人可管
    if target.id == user.id and role != "admin":
        raise BizError(BizCode.FORBIDDEN, "不能降级自己的管理员权限")
    target.role = role
    db.commit()
    return ok({"userId": target.id, "role": target.role})


@router.post("/teachers/{user_id}/classes", summary="给教师绑定授课班级")
def bind_teacher_class(
    user_id: int,
    body: dict,
    user: User = Depends(_require_admin),
    db: Session = Depends(get_db),
):
    t = db.get(User, user_id)
    if not t or t.role != "teacher":
        raise BizError(BizCode.BAD_PARAM, "该账号不是教师")
    class_id = str(body.get("classId") or "").strip()
    if not class_id:
        raise BizError(BizCode.BAD_PARAM, "classId 必填")

    exists = db.scalar(
        select(ClassTeacher).where(
            ClassTeacher.class_id == class_id, ClassTeacher.user_id == user_id
        )
    )
    if exists:
        return ok({"userId": user_id, "classId": class_id, "already": True})

    db.add(ClassTeacher(class_id=class_id, user_id=user_id))
    db.commit()
    return ok({"userId": user_id, "classId": class_id, "already": False})


# ───────────────────── 回响墙终审（G 类） ─────────────────────


@router.get("/echo/pending", summary="待管理员终审的感悟（G2/G3）")
def echo_pending(
    user: User = Depends(_require_admin), db: Session = Depends(get_db)
):
    return ok(ts.echo_pending(db, "pending_admin", None))


@router.post("/echo/{post_id}/review", summary="管理员终审通过 / 驳回（G5~G10）")
def echo_review(
    post_id: int,
    body: dict,
    user: User = Depends(_require_admin),
    db: Session = Depends(get_db),
):
    return ok(
        echo_service.admin_review(
            db, user, post_id, bool(body.get("approve")), body.get("note")
        )
    )


@router.post("/echo/{post_id}/unpublish", summary="下架已公开内容（G10）")
def echo_unpublish(
    post_id: int,
    body: dict | None = None,
    user: User = Depends(_require_admin),
    db: Session = Depends(get_db),
):
    p = db.get(EchoPost, post_id)
    if not p:
        raise BizError(BizCode.BAD_PARAM, "内容不存在")
    if p.status != "published":
        raise BizError(BizCode.BAD_PARAM, "只有已公开的内容可以下架")
    p.status = "rejected"
    p.published_at = None
    p.reviewed_at = datetime.now()
    p.reviewer_id = user.id
    if body and body.get("note"):
        p.review_note = str(body["note"])
    db.commit()
    return ok({"id": post_id, "status": p.status})


# ───────────────────── 教师管理（N 类） ─────────────────────


@router.get("/teachers", summary="教师列表与检索（N9 / N2 / N10）")
def teachers_list(
    keyword: str | None = Query(None, description="按姓名/工号/手机号搜索"),
    role: str | None = Query(None, description="teacher / admin"),
    active: bool | None = Query(None),
    user: User = Depends(_require_admin),
    db: Session = Depends(get_db),
):
    """教师与管理员的账号列表。

    对应 N9「教师列表查看与检索」、N2「基本信息维护」、N10「账号状态与最近登录」。
    """
    q = select(User).where(User.role.in_(("teacher", "admin")))
    if role:
        q = q.where(User.role == role)
    if active is not None:
        q = q.where(User.active.is_(active))
    rows = list(db.scalars(q.order_by(User.id)).all())

    if keyword:
        kw = keyword.strip()
        rows = [
            r for r in rows
            if kw in (r.real_name or "") or kw in (r.employee_no or "")
            or kw in (r.phone or "") or kw in (r.nick or "")
        ]

    # 附带授课班级，便于确认范围（N6/N7）
    bindings: dict[int, list[str]] = {}
    for b in db.scalars(select(ClassTeacher)).all():
        bindings.setdefault(b.user_id, []).append(b.class_id)

    return ok(
        {
            "list": [
                {
                    "userId": r.id,
                    "realName": r.real_name,
                    "employeeNo": r.employee_no,
                    "phone": r.phone,
                    "email": r.email,
                    "role": r.role,
                    "active": r.active,
                    "classIds": bindings.get(r.id, []),
                    "lastLoginAt": r.last_login_at.isoformat(sep=" ")
                    if r.last_login_at
                    else None,
                    "hasPassword": bool(r.password_hash),
                }
                for r in rows
            ],
            "total": len(rows),
        }
    )


@router.post("/teachers", summary="新增教师账号（N1）")
def create_teacher(
    body: dict,
    user: User = Depends(_require_admin),
    db: Session = Depends(get_db),
):
    """开通教师账号。

    N1 新增 + N2 基本信息（姓名、工号、联系方式）。
    若学校采用账号密码登录，同时设置初始密码（N5 后续可重置）；
    微信登录模式则留空，由教师首次登录时自动绑定 openid。
    """
    real_name = str(body.get("realName") or body.get("real_name") or "").strip()
    if not real_name:
        raise BizError(BizCode.BAD_PARAM, "教师姓名必填")

    employee_no = str(body.get("employeeNo") or body.get("employee_no") or "").strip()
    if employee_no:
        exists = db.scalar(select(User).where(User.employee_no == employee_no))
        if exists:
            raise BizError(BizCode.DUP, "该工号已被使用")

    role = str(body.get("role") or "teacher")
    if role not in ("teacher", "admin"):
        raise BizError(BizCode.BAD_PARAM, "role 只能是 teacher / admin")

    import secrets

    pwd_hash = None
    password = body.get("password")
    if password:
        pwd_hash = _hash_password(str(password))

    row = User(
        openid=f"staff_{secrets.token_hex(8)}",
        real_name=real_name,
        employee_no=employee_no or None,
        phone=body.get("phone"),
        email=body.get("email"),
        nick=body.get("nick") or real_name,
        role=role,
        active=True,
        password_hash=pwd_hash,
    )
    db.add(row)
    db.commit()
    db.refresh(row)

    # 可同时绑定班级（N6）
    class_ids = body.get("classIds") or []
    bound = 0
    for cid in class_ids if isinstance(class_ids, list) else []:
        cid = str(cid).strip()
        if not cid:
            continue
        if not db.scalar(
            select(ClassTeacher).where(
                ClassTeacher.class_id == cid, ClassTeacher.user_id == row.id
            )
        ):
            db.add(ClassTeacher(class_id=cid, user_id=row.id))
            bound += 1
    if bound:
        db.commit()

    _audit(db, user, "teacher_create", {"userId": row.id, "realName": real_name})
    return ok(
        {
            "userId": row.id,
            "realName": row.real_name,
            "employeeNo": row.employee_no,
            "role": row.role,
            "classIds": class_ids,
            "boundClasses": bound,
        }
    )


@router.patch("/teachers/{user_id}", summary="维护教师基本信息（N2）")
def update_teacher(
    user_id: int,
    body: dict,
    user: User = Depends(_require_admin),
    db: Session = Depends(get_db),
):
    t = db.get(User, user_id)
    if not t or t.role not in ("teacher", "admin"):
        raise BizError(BizCode.BAD_PARAM, "该账号不是教师")

    for field, key in (
        ("real_name", "realName"),
        ("employee_no", "employeeNo"),
        ("phone", "phone"),
        ("email", "email"),
        ("nick", "nick"),
    ):
        if key in body:
            val = body[key]
            if field == "employee_no" and val:
                dup = db.scalar(
                    select(User).where(
                        User.employee_no == str(val), User.id != user_id
                    )
                )
                if dup:
                    raise BizError(BizCode.DUP, "该工号已被使用")
            setattr(t, field, str(val) if val not in (None, "") else None)

    db.commit()

    changed = [k for k in body if k in
               ("realName", "employeeNo", "phone", "email", "nick")]
    _audit(db, user, "teacher_update", {"userId": user_id, "fields": changed})
    return ok({"userId": t.id, "realName": t.real_name, "employeeNo": t.employee_no})


@router.patch("/teachers/{user_id}/status", summary="启用/停用教师账号（N3）")
def set_teacher_status(
    user_id: int,
    body: dict,
    user: User = Depends(_require_admin),
    db: Session = Depends(get_db),
):
    t = db.get(User, user_id)
    if not t or t.role not in ("teacher", "admin"):
        raise BizError(BizCode.BAD_PARAM, "该账号不是教师")
    if "active" not in body:
        raise BizError(BizCode.BAD_PARAM, "active 必填")
    if t.id == user.id and not body["active"]:
        raise BizError(BizCode.FORBIDDEN, "不能停用自己的账号")

    t.active = bool(body["active"])
    db.commit()
    _audit(db, user, "teacher_status", {"userId": user_id, "active": t.active})
    return ok({"userId": t.id, "active": t.active})


@router.post("/teachers/{user_id}/reset-password", summary="重置教师登录密码（N5）")
def reset_teacher_password(
    user_id: int,
    body: dict | None = None,
    user: User = Depends(_require_admin),
    db: Session = Depends(get_db),
):
    """重置密码。

    若学校采用微信登录（无密码体系），本接口返回 `mode: "wx"` 并说明不适用——
    因为微信登录不依赖密码，重置密码没有意义。
    """
    t = db.get(User, user_id)
    if not t or t.role not in ("teacher", "admin"):
        raise BizError(BizCode.BAD_PARAM, "该账号不是教师")

    from app.core.config import get_settings

    if get_settings().wx_appid:
        return ok(
            {
                "userId": t.id,
                "mode": "wx",
                "applied": False,
                "message": "当前为微信登录模式，教师账号不依赖密码，无需重置",
            }
        )

    new_pwd = (body or {}).get("password")
    if not new_pwd:
        import secrets
        import string

        new_pwd = "".join(
            secrets.choice(string.ascii_letters + string.digits) for _ in range(10)
        )
    t.password_hash = _hash_password(str(new_pwd))
    db.commit()
    _audit(db, user, "teacher_reset_pwd", {"userId": user_id})
    return ok(
        {
            "userId": t.id,
            "mode": "local",
            "applied": True,
            "password": str(new_pwd),
            "message": "密码已重置，请转告教师本人并提醒尽快修改",
        }
    )


@router.delete("/teachers/{user_id}/classes/{class_id}", summary="解绑教师授课班级（N6）")
def unbind_teacher_class(
    user_id: int,
    class_id: str,
    user: User = Depends(_require_admin),
    db: Session = Depends(get_db),
):
    row = db.scalar(
        select(ClassTeacher).where(
            ClassTeacher.class_id == class_id, ClassTeacher.user_id == user_id
        )
    )
    if not row:
        raise BizError(BizCode.BAD_PARAM, "该教师未绑定此班级")
    db.delete(row)
    db.commit()
    _audit(db, user, "teacher_unbind", {"userId": user_id, "classId": class_id})
    return ok({"userId": user_id, "classId": class_id, "unbound": True})


@router.get("/teachers/{user_id}/history", summary="教师变更留痕（N11）")
def teacher_history(
    user_id: int,
    limit: int = Query(50, ge=1, le=200),
    user: User = Depends(_require_admin),
    db: Session = Depends(get_db),
):
    """教师账号的变更记录（N11）。

    取自 `export_logs` 里 scope 以 `teacher_` 开头的条目——这类操作与导出留痕
    共用一张审计表，避免为审计单开一套结构。
    """
    rows = list(
        db.scalars(
            select(ExportLog)
            .where(ExportLog.scope.like("teacher_%"))
            .order_by(ExportLog.id.desc())
            .limit(limit * 5)
        ).all()
    )
    out = []
    for r in rows:
        detail = r.detail or {}
        if detail.get("userId") != user_id:
            continue
        op = db.get(User, r.user_id)
        out.append(
            {
                "id": r.id,
                "action": r.scope,
                "operator": (op.real_name or op.nick) if op else None,
                "operatorId": r.user_id,
                "detail": detail,
                "at": r.at.isoformat(sep=" ") if r.at else None,
            }
        )
        if len(out) >= limit:
            break
    return ok({"userId": user_id, "list": out, "total": len(out)})


# ───────────────────── 内部工具 ─────────────────────


def _hash_password(raw: str) -> str:
    """密码哈希。用 sha256+盐的轻量实现，够本地/内网部署用。

    正式对外部署建议换 bcrypt/argon2；此处避免为此引入额外依赖。
    """
    import hashlib
    import secrets

    salt = secrets.token_hex(8)
    digest = hashlib.sha256(f"{salt}:{raw}".encode()).hexdigest()
    return f"{salt}${digest}"


def verify_password(raw: str, stored: str | None) -> bool:
    if not stored or "$" not in stored:
        return False
    import hashlib

    salt, digest = stored.split("$", 1)
    return hashlib.sha256(f"{salt}:{raw}".encode()).hexdigest() == digest


def _audit(db: Session, operator: User, scope: str, detail: dict) -> None:
    """审计留痕。与导出留痕共用 export_logs 表。"""
    db.add(
        ExportLog(
            user_id=operator.id, scope=scope, class_id=None, detail=detail or {}
        )
    )
    db.commit()


@router.get("/export/logs", summary="导出留痕审计（J9 / K10）")
def export_logs(
    limit: int = Query(100, ge=1, le=500),
    user: User = Depends(_require_admin),
    db: Session = Depends(get_db),
):
    rows = list(
        db.scalars(
            select(ExportLog).order_by(ExportLog.id.desc()).limit(limit)
        ).all()
    )
    operators = {
        u.id: u for u in db.scalars(select(User)).all()
    }
    out = []
    for r in rows:
        op = operators.get(r.user_id)
        out.append(
            {
                "id": r.id,
                "userId": r.user_id,
                "operator": (op.real_name or op.nick) if op else None,
                "operatorRole": op.role if op else None,
                "scope": r.scope,
                "classId": r.class_id,
                "detail": r.detail,
                "at": r.at.isoformat(sep=" ") if r.at else None,
            }
        )
    return ok({"list": out, "total": len(out)})


# ───────────────────── 公告管理 ─────────────────────


@router.post("/notices", summary="发布公告（班级或全站）")
def create_notice(
    body: dict,
    user: User = Depends(_require_admin),
    db: Session = Depends(get_db),
):
    from app.models import Notice

    title = str(body.get("title") or "").strip()
    content = str(body.get("body") or body.get("content") or "").strip()
    if not title or not content:
        raise BizError(BizCode.BAD_PARAM, "title 与 body 必填")

    row = Notice(
        class_id=body.get("classId") or None,
        title=title,
        body=content,
        from_role=body.get("from") or "管理员",
        published_at=datetime.now(),
    )
    db.add(row)
    db.commit()
    db.refresh(row)
    return ok({"id": row.id, "title": row.title})