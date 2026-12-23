"""年度收尾与正念练习路由。"""
from fastapi import APIRouter, Depends
from sqlalchemy.orm import Session

from app.core.database import get_db
from app.core.errors import ok
from app.core.security import require_student
from app.models import User
from app.services import year_service

router = APIRouter(tags=["年度与正念"])


@router.get("/yearbook", summary="《HERO 年度成长手札》（仅本人可见）")
def yearbook(user: User = Depends(require_student), db: Session = Depends(get_db)):
    return ok(year_service.yearbook(db, user))


@router.post("/year/final", summary="十四关全通后触发终章")
def year_final(
    body: dict | None = None,
    user: User = Depends(require_student),
    db: Session = Depends(get_db),
):
    body = body or {}
    return ok(year_service.year_final(db, user, body.get("message")))


@router.post("/mindful", summary="记录一次正念练习")
def mindful(
    body: dict,
    user: User = Depends(require_student),
    db: Session = Depends(get_db),
):
    return ok(
        year_service.mindful_checkin(
            db,
            user,
            int(body.get("seconds") or 0),
            body.get("note"),
            # 前端可不传，服务端默认记给场景对应角色（见 mindful_checkin）
            body.get("npcId") or body.get("npc_id"),
        )
    )