"""二十四节气卡（S-B-02）路由。"""
from fastapi import APIRouter, Depends
from sqlalchemy.orm import Session

from app.core.database import get_db
from app.core.errors import ok
from app.core.security import require_student
from app.models import User
from app.services import term_service

router = APIRouter(tags=["节气卡"])


@router.get("/solar-terms/today", summary="今日节气卡状态（granted / claimed / none）")
def today(user: User = Depends(require_student), db: Session = Depends(get_db)):
    return ok(term_service.today_status(db, user))


@router.post("/solar-terms/{term_id}/claim", summary="领取节气卡（合成卡图）")
def claim(
    term_id: str,
    user: User = Depends(require_student),
    db: Session = Depends(get_db),
):
    return ok(term_service.claim(db, user, term_id))


@router.post("/solar-terms/claim-today", summary="领取今日节气卡")
def claim_today(
    user: User = Depends(require_student), db: Session = Depends(get_db)
):
    return ok(term_service.claim(db, user, None))


@router.get("/solar-terms/mine", summary="我的节气收藏册")
def mine(user: User = Depends(require_student), db: Session = Depends(get_db)):
    return ok(term_service.my_cards(db, user))


@router.get("/solar-terms/all", summary="二十四节气图鉴（含已领状态）")
def all_terms(user: User = Depends(require_student), db: Session = Depends(get_db)):
    return ok(term_service.all_terms(db, user))