"""NPC 来信服务：七封锁定信件的模板与补发。

信件原文存在 `app/data/letters.json`（由前端 mock/story/letters.js 导出），
不下发前不进用户表；用户领取后 copy 到 letters 表。
"""
import json
from pathlib import Path

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.models import Letter, User

DATA_DIR = Path(__file__).resolve().parents[1] / "data"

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


def load_templates() -> list[dict]:
    p = DATA_DIR / "letters.json"
    if not p.exists():
        return []
    try:
        return json.loads(p.read_text(encoding="utf-8"))
    except Exception:
        return []


def grant_missing(db: Session, user: User) -> int:
    """把用户还没收到的信补发一遍。返回本次新增数量。"""
    templates = load_templates()
    if not templates:
        return 0

    have = {
        r.npc_id
        for r in db.scalars(select(Letter).where(Letter.user_id == user.id)).all()
    }
    granted = 0
    for t in templates:
        npc_id = t.get("id")
        if not npc_id or npc_id in have:
            continue
        db.add(
            Letter(
                user_id=user.id,
                npc_id=npc_id,
                title=f"{NPC_NAME.get(npc_id, npc_id)}的来信",
                body=t.get("text") or "",
                read=False,
                favorited=False,
            )
        )
        granted += 1

    if granted:
        db.commit()
    return granted