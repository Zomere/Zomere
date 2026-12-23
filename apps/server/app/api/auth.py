"""账号与入场（S-A）路由。"""
from fastapi import APIRouter, Depends
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.database import get_db
from app.core.errors import BizCode, BizError, ok
from app.core.security import get_current_user, require_teacher, teacher_class_ids
from app.models import Class, Profile, User
from app.schemas import (
    GoalIn,
    LoginIn,
    LoginOut,
    ProfileOut,
    ProfileUpdateIn,
    RegisterIn,
)
from app.services import auth_service

router = APIRouter(tags=["账号与入场"])


def _profile_out(u: User) -> dict:
    return ProfileOut.model_validate(u).model_dump(by_alias=True)


@router.post("/auth/register", summary="学号+班级实名注册（名册白名单校验）")
def register(body: RegisterIn, db: Session = Depends(get_db)):
    user, token = auth_service.register(
        db,
        student_no=body.student_no,
        class_id=body.class_id,
        real_name=body.real_name,
        nick=body.nick,
        hero_id=body.hero_id,
        code=body.code,
    )
    return ok(LoginOut(token=token, user=ProfileOut.model_validate(user)).model_dump(by_alias=True))


@router.post("/auth/login", summary="code 换 token（无密码体系）")
def login(body: LoginIn, db: Session = Depends(get_db)):
    user, token = auth_service.login(
        db,
        body.code,
        class_id=body.class_id,
        student_no=body.student_no,
        real_name=body.real_name,
    )
    return ok(LoginOut(token=token, user=ProfileOut.model_validate(user)).model_dump(by_alias=True))


@router.get("/public/classes", summary="公开班级目录（注册页选班用，免登录，仅 id+名称）")
def public_classes(db: Session = Depends(get_db)):
    rows = list(db.scalars(select(Class).order_by(Class.class_id)).all())
    return ok(
        {
            "list": [{"classId": c.class_id, "name": c.name} for c in rows],
            "total": len(rows),
        }
    )


@router.post("/auth/logout", summary="退出登录")
def logout(user: User = Depends(get_current_user)):
    # JWT 无状态，前端清 token 即可；此处保留接口位以备黑名单机制
    return ok({"loggedOut": True})


@router.get("/profile", summary="读取本人档案")
def get_profile(user: User = Depends(get_current_user)):
    return ok(_profile_out(user))


@router.put("/profile", summary="更新昵称/头像/宣言/提醒开关")
def update_profile(
    body: ProfileUpdateIn,
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    if body.nick is not None:
        user.nick = body.nick
    if body.avatar is not None:
        user.avatar = body.avatar
    if body.motto is not None:
        user.motto = body.motto
    if body.notify_on is not None:
        user.notify_on = body.notify_on
    if body.dark_mode is not None:
        user.dark_mode = body.dark_mode
    db.commit()
    db.refresh(user)
    return ok(_profile_out(user))


@router.get("/profile/goal", summary="一年之约目标与自评节点（★ 自评仅本人可见）")
def get_goal(user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    from app.models import SelfEval

    p = db.get(Profile, user.id)
    # ★ 自评分已从 profile 拆到 self_eval（隐私表），只按当前登录用户 id 读。
    ev = db.get(SelfEval, user.id)
    nodes = (ev.self_eval_nodes if ev else []) or []
    latest = nodes[-1] if nodes else {}
    return ok(
        {
            "goalText": p.goal_text if p else None,
            "selfEvalNodes": nodes,
            # 前端读取的字段名（world.js 读 text / selfScore / savedAt）
            "text": p.goal_text if p else None,
            "selfScore": latest.get("score"),
            "savedAt": latest.get("at"),
        }
    )


@router.put("/profile/goal", summary="写入目标与自评（保留历史节点）")
def put_goal(
    body: dict,
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    """写入一年之约。

    字段兼容：前端当前传 `{text, selfScore, savedAt}`，规范为
    `{goalText, selfEvalNodes}`。两者都接受；前端形态会被转换成一条自评节点
    追加进历史，不覆盖既有记录。
    """
    from datetime import datetime

    from app.models import SelfEval

    p = db.get(Profile, user.id)
    if not p:
        p = Profile(user_id=user.id)
        db.add(p)

    # ★ 自评走独立的隐私表，与 profile（可公开档案）分开存
    ev = db.get(SelfEval, user.id)
    if not ev:
        ev = SelfEval(user_id=user.id, self_eval_nodes=[])
        db.add(ev)

    goal_text = body.get("goalText")
    if goal_text is None:
        goal_text = body.get("text")
    if goal_text is not None:
        p.goal_text = str(goal_text)

    # 规范形态：直接追加节点数组
    nodes = body.get("selfEvalNodes")
    appended: list[dict] = []
    if isinstance(nodes, list):
        appended.extend([n for n in nodes if isinstance(n, dict)])

    # 前端形态：{selfScore, savedAt} → 转成一个节点
    if body.get("selfScore") is not None:
        score = body.get("selfScore")
        try:
            score = int(score)
        except (TypeError, ValueError):
            score = None
        if score is not None:
            appended.append(
                {
                    "node": body.get("node") or "goal",
                    "score": max(0, min(10, score)),
                    "at": body.get("savedAt") or datetime.now().isoformat(sep=" "),
                }
            )

    if appended:
        ev.self_eval_nodes = list(ev.self_eval_nodes or []) + appended

    db.commit()
    latest = (ev.self_eval_nodes or [{}])[-1] if ev.self_eval_nodes else {}
    return ok(
        {
            "goalText": p.goal_text,
            "selfEvalNodes": ev.self_eval_nodes or [],
            "text": p.goal_text,
            "selfScore": latest.get("score"),
            "savedAt": latest.get("at"),
        }
    )


@router.get("/profile/privacy", summary="首次入场隐私说明（K8）")
def privacy(user: User = Depends(get_current_user)):
    return ok(
        {
            "title": "我们如何对待你的记录",
            "items": [
                "心绪湖的情绪天气、私人笔记、自评原文，默认只有你自己能看到，任课教师在任何模式下都看不到。",
                "作业是你主动提交给老师批阅的内容，教师可以看到并给出反馈。",
                "感悟墙的内容默认只有你自己可见；只有你主动申请公开、并经教师推荐与管理员终审后，才会公开展示。",
                "平台不做心理评估，也不做心理诊断。学习提醒只是教学提示。",
            ],
        }
    )


@router.post("/profile/privacy/consent", summary="记录隐私说明同意（K8：留痕时间与版本）")
def record_consent(
    body: dict | None = None,
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    """记录学生对隐私说明的同意动作。

    前端登录页的勾选目前只控制按钮样式，没有留痕；学校若要求可追溯
    「何时同意了哪一版说明」，用这个接口落库。
    """
    from datetime import datetime

    from app.models import Consent

    body = body or {}
    version = str(body.get("version") or "v1")
    row = Consent(user_id=user.id, version=version, agreed_at=datetime.now())
    db.add(row)
    db.commit()
    db.refresh(row)
    return ok(
        {
            "version": row.version,
            "agreedAt": row.agreed_at.isoformat(sep=" ") if row.agreed_at else None,
        }
    )


@router.get("/profile/privacy/consent", summary="查询本人隐私同意记录")
def get_consent(
    user: User = Depends(get_current_user), db: Session = Depends(get_db)
):
    from sqlalchemy import select

    from app.models import Consent

    rows = db.scalars(
        select(Consent)
        .where(Consent.user_id == user.id)
        .order_by(Consent.id.desc())
    ).all()
    return ok(
        {
            "list": [
                {
                    "version": r.version,
                    "agreedAt": r.agreed_at.isoformat(sep=" ") if r.agreed_at else None,
                }
                for r in rows
            ],
            "total": len(rows),
        }
    )


@router.post("/teacher/roster/import", summary="教师导入班级名册（覆盖式替换）")
def import_roster(
    rows: list[dict],
    class_id: str,
    class_name: str | None = None,
    user: User = Depends(require_teacher),
    db: Session = Depends(get_db),
):
    from sqlalchemy import delete

    from app.models import ClassRoster

    # 班级范围校验：教师只能导本人授课班，管理员任意班（上线前安全洞整改）
    if class_id not in teacher_class_ids(db, user):
        raise BizError(BizCode.FORBIDDEN, "该班级不在您的授课范围内，请联系管理员绑定班级")
    if not db.scalar(select(Class).where(Class.class_id == class_id)):
        if user.role == "admin" and class_name:
            db.add(Class(class_id=class_id, name=str(class_name)))
        else:
            raise BizError(BizCode.BAD_PARAM, "班级不存在，请先由管理员在班级维护中建班")
    if not rows:
        raise BizError(1004, "名册为空")
    db.execute(delete(ClassRoster).where(ClassRoster.class_id == class_id))
    count = 0
    for r in rows:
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