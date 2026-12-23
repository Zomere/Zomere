"""开发期辅助接口。仅在 APP_ENV=dev 时注册，正式环境不存在。

用途：本地反复联调时清掉某个测试学生的业务数据，
避免"已答对 → DUP"、"已提交 → 已通过"、"已领卡 → DUP"导致的重复跑不通。
"""
from fastapi import APIRouter, Depends
from sqlalchemy import delete, select
from sqlalchemy.orm import Session

from app.core.config import get_settings
from app.core.database import get_db
from app.core.errors import BizError, ok
from app.models import (
    Bond,
    ClassRoster,
    Checkin,
    Diary,
    EchoLike,
    EchoPost,
    EventLog,
    Letter,
    MoodLog,
    QuizRecord,
    Score,
    StoryProgress,
    StoryState,
    Submission,
    TermCard,
    TermClaim,
    User,
)

settings = get_settings()
router = APIRouter(tags=["开发辅助"], prefix="/dev")


def _guard() -> None:
    if settings.app_env != "dev":
        raise BizError(404, "接口不存在")


@router.post("/complete-story/{student_no}", summary="把主线全部标完成（仅 dev，用于测终章）")
def complete_story(
    student_no: str,
    class_id: str = "DEMO-01",
    db: Session = Depends(get_db),
):
    """一次性把 52 周主线全标完成，供测试"全通 → 终章"路径。

    逐条调 /api/story/{id}/done 要 237 次请求，太慢，所以给个 dev 专用捷径。
    """
    _guard()
    from datetime import datetime

    from app.models import StoryEvent, StoryState

    user = db.scalar(
        select(User).where(User.student_no == student_no, User.class_id == class_id)
    )
    if not user:
        raise BizError(1004, "该学生不存在")

    events = db.scalars(
        select(StoryEvent)
        .where(StoryEvent.is_year.is_(True))
        .order_by(StoryEvent.order_idx)
    ).all()
    have = {
        s.event_id
        for s in db.scalars(
            select(StoryState).where(StoryState.user_id == user.id)
        ).all()
    }
    marked = 0
    for e in events:
        if e.event_id in have:
            continue
        db.add(
            StoryState(
                user_id=user.id,
                event_id=e.event_id,
                week=e.week,
                node_state="done",
                choices={},
                done_at=datetime.now(),
            )
        )
        marked += 1
    db.commit()
    return ok({"userId": user.id, "marked": marked, "total": len(events)})


@router.post("/reset/{student_no}", summary="清空某学生的业务数据（仅 dev）")
def reset_student(
    student_no: str,
    class_id: str = "DEMO-01",
    db: Session = Depends(get_db),
):
    """把该学生的业务数据清空，但保留账号与名册。

    覆盖全部学生侧数据表，保证测试可无限重复执行。
    """
    _guard()
    user = db.scalar(
        select(User).where(User.student_no == student_no, User.class_id == class_id)
    )
    if not user:
        raise BizError(1004, "该学生不存在")

    deleted: dict[str, int] = {}

    # 带 user_id 的表统一清
    for model, name in (
        (QuizRecord, "quizRecords"),
        (Submission, "submissions"),
        (Checkin, "checkins"),
        (StoryState, "storyStates"),
        (StoryProgress, "storyProgress"),
        (EventLog, "eventLogs"),
        (Bond, "bonds"),
        (Score, "scores"),
        (MoodLog, "moods"),
        (Diary, "diaries"),
        (Letter, "letters"),
        (TermClaim, "termClaims"),
        (TermCard, "termCards"),
    ):
        res = db.execute(delete(model).where(model.user_id == user.id))
        deleted[name] = res.rowcount or 0

    # 回响墙：先删点赞，再删投稿
    post_ids = [
        p.id
        for p in db.scalars(select(EchoPost).where(EchoPost.user_id == user.id)).all()
    ]
    liked = db.execute(
        delete(EchoLike).where(EchoLike.user_id == user.id)
    ).rowcount or 0
    if post_ids:
        liked += db.execute(
            delete(EchoLike).where(EchoLike.post_id.in_(post_ids))
        ).rowcount or 0
        res = db.execute(delete(EchoPost).where(EchoPost.id.in_(post_ids)))
        deleted["echoPosts"] = res.rowcount or 0
    deleted["echoLikes"] = liked

    db.commit()
    return ok({"userId": user.id, "studentNo": student_no, "deleted": deleted})

@router.post("/roster", summary="往名册里加一个人（仅 dev，演示/联调用）")
def add_roster(
    student_no: str,
    name: str,
    class_id: str = "DEMO-01",
    class_name: str = "演示班",
    db: Session = Depends(get_db),
):
    """把学号+姓名写进班级名册白名单，之后该同学就能实名注册进入。

    正式环境不注册此接口；生产环境请走教师端「名册导入」（/api/teacher/roster/import）。
    """
    _guard()
    row = db.scalar(
        select(ClassRoster).where(
            ClassRoster.class_id == class_id, ClassRoster.student_no == student_no
        )
    )
    if row:
        row.name = name
        row.class_name = class_name
        action = "updated"
    else:
        db.add(
            ClassRoster(
                class_id=class_id, class_name=class_name, student_no=student_no, name=name
            )
        )
        action = "created"
    db.commit()
    return ok({"action": action, "classId": class_id, "studentNo": student_no, "name": name})


@router.post("/fix-seed-openid", summary="修复种子学生账号的 openid（仅 dev）")
def fix_seed_openid(db: Session = Depends(get_db)):
    """把 init_db 灌的 2025001 占位账号 openid 改成与登录派生一致。

    背景：旧版种子 openid 是 "dev_student"，占住学号后真实注册必报 DUP(1002)，
    登录派生 openid 又对不上 → 401，学生被卡在"注册被拒、登录无门"。
    """
    _guard()
    import hashlib

    user = db.scalar(select(User).where(User.student_no == "2025001"))
    if not user:
        raise BizError(1004, "种子账号不存在，无需修复")
    digest = hashlib.sha256("qgz:register:DEMO-01:2025001".encode()).hexdigest()
    fixed = "mock_" + digest[:28]
    changed = user.openid != fixed
    user.openid = fixed
    db.commit()
    return ok({"studentNo": "2025001", "openid": fixed, "changed": changed})
