"""个人数据与平时分（S-K / S-H）路由。"""
from fastapi import APIRouter, Depends
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.database import get_db
from app.core.errors import BizError, ok
from app.core.npcs import NPC_NAMES
from app.core.security import require_student
from app.models import Baseline, Bond, Capsule, QuizRecord, StoryState, User
from app.services import score_service

router = APIRouter(tags=["个人数据"])


@router.get("/scores/mine", summary="我的平时分（三大维度 + 总分）")
def my_score(user: User = Depends(require_student), db: Session = Depends(get_db)):
    data = score_service.compute(db, user.id, user.class_id)
    data.pop("_extra", None)
    return ok(data)


@router.get("/progress/mine", summary="我的学习进度")
def my_progress(user: User = Depends(require_student), db: Session = Depends(get_db)):
    """学习进度。

    字段兼容：前端读 `story_percent / task_percent / assignment_percent`（蛇形百分比），
    规范输出为 `storyRatio / starRatio / hwRatio`（驼峰比率）。两套同时下发，
    前端按任一种取用均可，避免因字段名差异导致整块功能读不到数。
    """
    data = score_service.compute(db, user.id, user.class_id)
    ex = data["_extra"]

    weeks_done = ex["done_weeks"]
    weeks_open = ex["opened_weeks"]
    story_ratio = (weeks_done / weeks_open) if weeks_open else 0.0

    # 校方 A3：待批改不计正式分（PENDING_RATIO=0），但要在返回里带出 pending 计数，
    # 让前端显示「待批改」而不是把这份作业算成 0 分。
    hw_ratio = (
        ex["hw_approved"] + ex["hw_pending"] * score_service.PENDING_RATIO
    ) / ex["hw_total"] if ex["hw_total"] else 0.0
    hw_ratio = min(1.0, hw_ratio)

    star_ratio = ex["stars"] / score_service.STAR_TOTAL if score_service.STAR_TOTAL else 0.0

    # 当前所处关卡：取最近的剧情记录里最大周次
    terms = db.scalars(
        select(StoryState.term).where(StoryState.user_id == user.id).order_by(StoryState.week.desc())
    ).all()
    current_term = next((t for t in terms if t), None)

    return ok(
        {
            # 规范字段（驼峰比率）
            "stars": ex["stars"],
            "starTotal": score_service.STAR_TOTAL,
            "starRatio": round(star_ratio, 4),
            "weeksDone": weeks_done,
            "weeksOpen": weeks_open,
            "storyRatio": round(story_ratio, 4),
            "hwApproved": ex["hw_approved"],
            "hwTotal": ex["hw_total"],
            "hwPending": ex["hw_pending"],
            "hwRatio": round(hw_ratio, 4),
            "hwStatus": "有待批改" if ex["hw_pending"] else "无待批改",
            "currentTerm": current_term,
            "progressPercent": round(star_ratio * 100, 1),
            # 前端读取的字段（蛇形百分比，与上面同源，不另算）
            "story_percent": round(story_ratio * 100, 1),
            "task_percent": round(star_ratio * 100, 1),
            "assignment_percent": round(hw_ratio * 100, 1),
            # 前端也接受分组对象形式，一并给出
            "story": {"percent": round(story_ratio * 100, 1)},
            "weekly": {"percent": round(star_ratio * 100, 1)},
            "homework": {"percent": round(hw_ratio * 100, 1)},
        }
    )


@router.get("/baselines/mine", summary="我的基板值（仅本人）")
def my_baseline(user: User = Depends(require_student), db: Session = Depends(get_db)):
    row = db.scalar(select(Baseline).where(Baseline.user_id == user.id))
    if not row:
        return ok({"total": 0, "detail": {}, "termId": None})
    return ok({"total": row.total, "detail": row.detail or {}, "termId": row.term_id})


@router.get("/badges/mine", summary="我的徽章墙（四级成长徽章 + 十四能力星）")
def my_badges(user: User = Depends(require_student), db: Session = Depends(get_db)):
    """校方 2026-11-25 确认稿 4.2：

    · 取消旧版六类主题勋章（勇气/温度/澄明/专注/秩序/同行）及其升级机制；
    · 分类成果改由十四颗能力之星承载；
    · 整体成长阶段用四级成长徽章（初入小镇/稳步前行/逐光而上/光的旅人）；
    · NPC 羁绊、善意值独立保留，不混进成长徽章。

    返回字段保持向后兼容：`badges` 仍是数组、元素仍读 name/desc/got，
    只是内容由六类换成四级成长徽章，`stars` 由数字改成数组前先保留
    `starCount` 数字字段给旧前端读数。
    """
    data = score_service.compute(db, user.id, user.class_id)
    ex = data["_extra"]

    # ── 四级成长徽章（整体完成度，与羁绊无关）──
    level = score_service.growth_level(
        data["parts"][0]["ratio"], data["parts"][1]["ratio"], data["parts"][2]["ratio"]
    )
    growth_stages = [
        {
            "level": st["level"],
            "name": st["name"],
            "minRatio": st["minRatio"],
            "unlocked": st["level"] <= level,
        }
        for st in score_service.GROWTH_STAGES
    ]
    current = next(st for st in growth_stages if st["level"] == level)
    nxt = next((st for st in growth_stages if st["level"] == level + 1), None)
    growth = {
        "level": level,
        "maxLevel": 4,
        "name": current["name"],
        "current": current,
        "next": nxt,
        "list": growth_stages,
    }

    # ── 十四颗能力星（分类成果，按 term 01~14）──
    solved_terms = {
        term.strip()
        for term in db.scalars(
            select(QuizRecord.term).where(
                QuizRecord.user_id == user.id,
                QuizRecord.source == "tower",
                QuizRecord.correct.is_(True),
                QuizRecord.term.is_not(None),
            )
        ).all()
        if term
    }

    def tidy_term(i: int) -> str:
        return f"{i:02d}"

    star_rows = [
        {
            "term": tidy_term(i),
            "name": score_service.STAR_NAMES[i - 1],
            "solved": tidy_term(i) in solved_terms,
            "got": tidy_term(i) in solved_terms,
        }
        for i in range(1, score_service.STAR_TOTAL + 1)
    ]
    stars = {
        "total": score_service.STAR_TOTAL,
        "solved": ex["stars"],
        "list": star_rows,
    }

    # ── 羁绊独立保留（不进成长徽章，也不进能力星）──
    bond_rows = [
        {
            "npcId": b.npc_id,
            "name": NPC_NAMES.get(b.npc_id, b.npc_id),
            "points": b.points,
            "level": Bond.level_of(b.points),
        }
        for b in db.scalars(select(Bond).where(Bond.user_id == user.id)).all()
    ]

    # 前端 scene.js 读 d.badges[]，元素读 name / desc / got。
    # 旧字段名保留一版过渡，内容换成四级成长徽章（不再有六类主题勋章）。
    badge_rows = [
        {
            "key": f"growth_{st['level']}",
            "label": st["name"],
            "level": st["level"],
            "maxLevel": 4,
            "name": st["name"],
            "desc": f"{st['name']} · {'已解锁' if st['unlocked'] else '未解锁'}",
            "got": st["unlocked"],
            "earned": st["unlocked"],
        }
        for st in growth_stages
    ]

    return ok(
        {
            "growth": growth,
            "stars": stars,
            "starCount": ex["stars"],
            "bonds": bond_rows,
            # 过渡字段（前端仍读 d.badges[]）
            "list": badge_rows,
            "badges": badge_rows,
        }
    )


@router.post("/capsule", summary="封存时间胶囊")
def create_capsule(
    body: dict,
    user: User = Depends(require_student),
    db: Session = Depends(get_db),
):
    from datetime import datetime, timedelta

    text = str(body.get("text") or "").strip()
    if not text:
        raise BizError(1004, "内容不能为空")
    if len(text) > 2000:
        raise BizError(1004, "内容过长，最多 2000 字")

    # 字段兼容：前端传 `savedAt`（封存日期语义），规范为 `openAt`（开启日期）。
    # 前端只封存不定开启时间时，按「一年后开启」的默认语义自动推算 open_at。
    # ★ 2026-11-25 改：此前留空 open_at，而 sealed 判定是 `open_at and now < open_at`，
    #   空值得到 False —— 等于「刚封存的胶囊立刻能读」，与「存给一年后的自己」相反。
    #   前端界面也确实写着「一年后再打开」，所以这里直接按一年推算，不再留空。
    open_at = body.get("openAt")
    open_dt = None
    if open_at:
        try:
            open_dt = datetime.fromisoformat(str(open_at))
        except ValueError:
            open_dt = None
    if open_dt is None:
        open_dt = datetime.now() + timedelta(days=365)

    # ★ 2026-11-25 补：把学生端看到的封存日期原样存下来。
    #   此前只在返回体里回显 body.savedAt、没有落库，GET 时拿不到，
    #   前端 `row.saved_at || row.savedAt || row.created_at` 只能退化成服务器时间。
    saved_at_raw = body.get("savedAt") or body.get("saved_at")
    saved_at = str(saved_at_raw).strip()[:32] if saved_at_raw else None

    row = Capsule(user_id=user.id, text=text, open_at=open_dt, saved_at=saved_at)
    db.add(row)
    db.commit()
    db.refresh(row)
    return ok(
        {
            "id": row.id,
            "text": row.text,
            "openAt": row.open_at.isoformat(sep=" ") if row.open_at else None,
            "savedAt": row.saved_at
            or (row.created_at.isoformat(sep=" ") if row.created_at else None),
            "sealed": True,
        }
    )


@router.get("/capsule", summary="回看时间胶囊")
def list_capsule(user: User = Depends(require_student), db: Session = Depends(get_db)):
    from datetime import datetime, timedelta

    now = datetime.now()
    rows = db.scalars(
        select(Capsule).where(Capsule.user_id == user.id).order_by(Capsule.id.desc())
    ).all()
    out = []
    for r in rows:
        # ★ 2026-11-25 修：原逻辑 `sealed = open_at and now < open_at` 在 open_at 为空时
        #   得到 False —— 而前端封存时恰好不传 openAt，等于「刚封存的胶囊立刻能读」，
        #   与产品语义（存给一年后的自己）相反。改为：只要没到开启时间就算封存，
        #   未指定开启时间的按「封存后不可读」处理。
        sealed = True if r.open_at is None else bool(now < r.open_at)
        out.append(
            {
                "id": r.id,
                # 未到开启时间不返回正文
                "text": None if sealed else r.text,
                "openAt": r.open_at.isoformat(sep=" ") if r.open_at else None,
                # 封存日期：优先用学生端原始写法，其次退回入库时间
                "savedAt": r.saved_at
                or (r.created_at.isoformat(sep=" ") if r.created_at else None),
                "sealed": sealed,
                "createdAt": r.created_at.isoformat(sep=" ") if r.created_at else None,
            }
        )
    return ok({"list": out})