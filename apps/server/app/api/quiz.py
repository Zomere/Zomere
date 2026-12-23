"""答题与考核（S-D）路由。"""
from fastapi import APIRouter, Depends, Query
from sqlalchemy import text
from sqlalchemy.orm import Session

from app.core.database import get_db
from app.core.errors import BizCode, BizError, ok
from app.core.security import require_student
from app.models import User
from app.services import quiz_service

router = APIRouter(tags=["答题与考核"])


@router.get("/quiz/bank", summary="题库下发（tower / npc / midterm）")
def bank(
    type: str = Query("tower", description="tower / npc / midterm"),
    week: int | None = Query(None),
    user: User = Depends(require_student),
    db: Session = Depends(get_db),
):
    return ok(quiz_service.fetch_bank(db, type, user, week))


@router.post("/quiz/answer", summary="提交作答（服务端判分）")
def answer(
    body: dict,
    user: User = Depends(require_student),
    db: Session = Depends(get_db),
):
    """提交作答。

    字段兼容：前端当前传 `questionId`，规范字段为 `qId`，两者都接受。
    前端还会传 `correct` 与 `term`——`correct` **一律忽略**，判分只认服务端，
    防止客户端篡改成绩；`term` 仅作兜底（题目表里已有则以内库为准）。
    """
    q_id = body.get("qId") or body.get("questionId") or ""
    q_id = str(q_id).strip()
    if not q_id:
        raise BizError(BizCode.BAD_PARAM, "缺少题目编号 qId / questionId")

    if "picked" not in body:
        raise BizError(BizCode.BAD_PARAM, "缺少所选选项 picked")
    try:
        picked = int(body["picked"])
    except (TypeError, ValueError):
        raise BizError(BizCode.BAD_PARAM, "picked 必须是数字下标")

    duration = body.get("durationMs")
    try:
        duration = int(duration) if duration is not None else None
    except (TypeError, ValueError):
        duration = None

    return ok(quiz_service.submit_answer(db, user, q_id, picked, duration))


@router.get("/quiz/records/mine", summary="我的答题记录与得分明细")
def my_records(
    user: User = Depends(require_student),
    db: Session = Depends(get_db),
):
    rows = db.execute(
        text(
            """
            SELECT q_id, source, term, week, correct, tries, duration_ms, answered_at
            FROM quiz_records WHERE user_id = :uid
            ORDER BY answered_at DESC
            """
        ),
        {"uid": user.id},
    ).mappings().all()

    list_ = [
        {
            "qId": r["q_id"],
            "source": r["source"],
            "term": r["term"],
            "week": r["week"],
            "correct": bool(r["correct"]),
            "tries": r["tries"],
            "durationMs": r["duration_ms"],
            "answeredAt": r["answered_at"].isoformat(sep=" ") if r["answered_at"] else None,
        }
        for r in rows
    ]

    tower = [x for x in list_ if x["source"] == "tower"]
    npc = [x for x in list_ if x["source"] == "npc"]
    solved_terms = {x["term"] for x in tower if x["correct"] and x["term"]}

    def rate(items: list) -> float:
        if not items:
            return 0.0
        return round(sum(1 for x in items if x["correct"]) / len(items), 4)

    return ok(
        {
            "list": list_,
            "total": len(list_),
            "summary": {
                "towerAnswered": len(tower),
                "towerCorrectRate": rate(tower),
                "npcAnswered": len(npc),
                "npcCorrectRate": rate(npc),
                "starsSolved": len(solved_terms),
            },
        }
    )


@router.get("/weekly-tasks", summary="当周限时任务与剩余倒计时（服务端判失效）")
def weekly_tasks(
    week: int | None = Query(None),
    user: User = Depends(require_student),
    db: Session = Depends(get_db),
):
    from datetime import datetime

    from sqlalchemy import select

    from app.models import QuizRecord, WeeklyTask

    q = select(WeeklyTask)
    if week is not None:
        q = q.where(WeeklyTask.week == week)
    tasks = db.scalars(q.order_by(WeeklyTask.week.desc()).limit(6)).all()

    # 前端 scene.js 任务板读 title/desc/done/percent/lastText：
    # 服务端按本人在该任务题单下的答题记录算完成度，避免页面永远显示「本周任务 / 0%」。
    solved_qids = {
        r.q_id
        for r in db.scalars(
            select(QuizRecord).where(QuizRecord.user_id == user.id, QuizRecord.week == week)
        ).all()
    } if week is not None else set()
    all_solved_qids = {
        r.q_id
        for r in db.scalars(
            select(QuizRecord).where(QuizRecord.user_id == user.id)
        ).all()
    }

    now = datetime.now()
    items = []
    for t in tasks:
        expired = bool(t.deadline and now > t.deadline)
        remain = int((t.deadline - now).total_seconds()) if (t.deadline and not expired) else 0
        qids = list(t.question_ids or [])
        answered = solved_qids if week is not None else all_solved_qids
        solved = sum(1 for qid in qids if qid in answered)
        total = len(qids)
        percent = round(solved * 100 / total, 1) if total else 0.0
        items.append(
            {
                "week": t.week,
                "termId": t.term_id,
                "questionIds": qids,
                "deadline": t.deadline.isoformat(sep=" ") if t.deadline else None,
                "status": "expired" if expired else t.status,
                "expired": expired,
                "remainSeconds": remain,
                "serverNow": now.isoformat(sep=" "),
                # 前端展示字段（服务端口径，前端零改动）
                "title": f"第 {t.week} 周限时任务",
                "desc": f"完成 {total} 道限时题",
                "done": total > 0 and solved == total,
                "percent": percent,
                "endsAt": t.deadline.isoformat(sep=" ") if t.deadline else None,
            }
        )
    return ok({"list": items, "serverNow": now.isoformat(sep=" ")})


@router.get("/bonds/mine", summary="我的羁绊值（8 位居民）")
def my_bonds(
    user: User = Depends(require_student),
    db: Session = Depends(get_db),
):
    from sqlalchemy import select

    from app.core.npcs import NPC_NAMES
    from app.models import Bond

    rows = {b.npc_id: b.points for b in db.scalars(select(Bond).where(Bond.user_id == user.id)).all()}
    # 名单统一取自 app/core/npcs.py，不再各处重复硬编码
    names = NPC_NAMES
    levels = [(70, 4, "同行者"), (45, 3, "挚友"), (20, 2, "熟识"), (0, 1, "初识")]
    out = []
    for npc_id, name in names.items():
        pts = rows.get(npc_id, 0)
        lv, lv_name, nxt = 1, "初识", 20
        for min_p, l, n in levels:
            if pts >= min_p:
                lv, lv_name = l, n
                break
        for min_p, l, _n in reversed(levels):
            if min_p > pts:
                nxt = min_p
        out.append(
            {
                "id": npc_id,
                "npcId": npc_id,
                "name": name,
                "points": pts,
                # 前端 bond.js 读 r.value 或 r.bond
                "value": pts,
                "bond": pts,
                "level": lv,
                "levelName": lv_name,
                "nextAt": nxt if pts < 100 else None,
            }
        )
    return ok({"list": out, "bonds": out})


@router.post("/events", summary="通用行为上报（累计羁绊/积分/进度）")
def post_event(
    body: dict,
    user: User = Depends(require_student),
    db: Session = Depends(get_db),
):
    from app.core.npcs import normalize_npc_ids
    from app.models import EventLog
    from app.services.score_service import BOND_BY_TYPE, add_bond

    etype = str(body.get("type") or "")
    if etype not in BOND_BY_TYPE:
        from app.core.errors import BizError

        raise BizError(1004, "type 只能是 story / quiz / checkin / dialogue / mindful")

    extra = body.get("extra") or {}

    db.add(
        EventLog(
            user_id=user.id,
            type=etype,
            ref_id=body.get("refId"),
            term=body.get("term"),
            week=body.get("week"),
            extra=extra,
        )
    )

    # ★ 支持一次事件涉及多位 NPC：前端传 extra.npcIds 数组（也兼容单值 extra.npcId）。
    #   此前只读 npcId 单值，一处剧情涉及 3 位角色时只有第 1 位加到羁绊，另两位白传。
    #   未知 id 与空串一律过滤，避免 add_bond 在 bonds 表建出读不出来的孤儿行。
    npc_ids = normalize_npc_ids(extra.get("npcIds"))
    if not npc_ids:
        npc_ids = normalize_npc_ids(extra.get("npcId"))

    bond_delta = 0
    for nid in npc_ids:
        bond_delta += add_bond(db, user.id, nid, BOND_BY_TYPE[etype])

    db.commit()
    return ok({"bondDelta": bond_delta, "scoreDelta": 0, "npcIds": npc_ids})