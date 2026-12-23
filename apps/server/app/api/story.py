"""剧情（S-B / S-G）路由。"""
from fastapi import APIRouter, Depends, Path
from sqlalchemy.orm import Session

from app.core.database import get_db
from app.core.errors import ok
from app.core.security import require_student
from app.models import User
from app.services import story_service

router = APIRouter(tags=["剧情"])


@router.get("/story", summary="故事线总表（52 周主线 + 番外）")
def get_story(user: User = Depends(require_student), db: Session = Depends(get_db)):
    return ok(story_service.story_line(db, user))


@router.get("/story/scene/{scene_id}", summary="某场景当前可玩的剧情入口")
def scene_events(
    scene_id: str = Path(description="traveler/square/cafe/workshop/lake/bookhouse/home"),
    user: User = Depends(require_student),
    db: Session = Depends(get_db),
):
    return ok({"list": story_service.scene_events(db, user, scene_id)})


@router.post("/story/{event_id}/done", summary="标记一段剧情完成（幂等）")
def done(
    event_id: str,
    body: dict | None = None,
    user: User = Depends(require_student),
    db: Session = Depends(get_db),
):
    body = body or {}
    return ok(
        story_service.mark_done(
            db,
            user,
            event_id,
            choices=body.get("choices"),
            elapsed_ms=body.get("elapsedMs"),
        )
    )


@router.get("/story/talk/{scene_id}", summary="与镇民对话：本场景下一段剧情")
def talk(
    scene_id: str,
    user: User = Depends(require_student),
    db: Session = Depends(get_db),
):
    return ok({"entry": story_service.talk_entry(db, user, scene_id)})


@router.get("/story/week-board", summary="行动工坊任务板：本周各段完成情况")
def week_board(user: User = Depends(require_student), db: Session = Depends(get_db)):
    return ok(story_service.week_board(db, user))


@router.get("/story/flags", summary="读取剧情共享事实表与余波小字")
def flags(user: User = Depends(require_student), db: Session = Depends(get_db)):
    return ok(story_service.get_flags(db, user))


@router.post("/story/notes", summary="追加余波体感小字")
def add_note(
    body: dict,
    user: User = Depends(require_student),
    db: Session = Depends(get_db),
):
    notes = story_service.add_note(db, user, str(body.get("text") or ""))
    return ok({"notes": notes})


@router.post("/story/bond", summary="姿态变化（改数值与标签，UI 不弹数值）")
def shift_bond(
    body: dict,
    user: User = Depends(require_student),
    db: Session = Depends(get_db),
):
    return ok(
        story_service.shift_bond(
            db,
            user,
            str(body.get("npcId") or ""),
            int(body.get("delta") or 0),
            body.get("pose"),
        )
    )