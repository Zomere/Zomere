"""剧情服务：52 周主线 + 番外线的推进、姿态与余波。

规则严格复刻前端 `utils/story-state.js`，避免服务端化后播放顺序变了：
- 按周顺序推进，周内按段顺序（W52 特序 S03→S01→S02→S04→S05）；
- 当前段 = 全局顺序里第一个未完成段，之前的全部完成后才开放；
- 姿态只改数值与标签，**不在 UI 弹数值**，也不评判对错；
- 签到不单设，剧情完成即签到（M1 / D2 / L12）。
"""
from datetime import datetime

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.errors import BizCode, BizError
from app.models import StoryEvent, StoryProgress, StoryState, User

# 场景中文名（前端 SCENE_PLACE）
SCENE_PLACE = {
    "traveler": "旅人中心",
    "square": "主角广场",
    "cafe": "星光咖啡",
    "workshop": "行动工坊",
    "lake": "心绪湖",
    "bookhouse": "传灯书屋",
    "home": "主角之家",
    "echo_wall": "回响墙",
}

# 初始 flag 默认值（前端 DEFAULTS，去掉纯 UI 字段）
DEFAULT_FLAGS = {
    "you_skipped_xiaoman_W05": True,
    "ayou_arrived": False,
    "xm_pre_invite_intervene": "none",
    "xm_skipped_ayou": True,
    "xm_confront_choice": "",
    "ayou_knows_truth": False,
    "xm_confessed": False,
    "xm_healed_stage": 0,
    "xm_a4_talked": False,
    "xm_a4_choice": "",
}

MAX_NOTES = 6


def get_or_create_progress(db: Session, user: User) -> StoryProgress:
    row = db.get(StoryProgress, user.id)
    if not row:
        row = StoryProgress(
            user_id=user.id,
            flags=dict(DEFAULT_FLAGS),
            notes=[],
            last_event=None,
            current_week=None,
        )
        db.add(row)
        db.commit()
        db.refresh(row)
    if row.flags is None:
        row.flags = dict(DEFAULT_FLAGS)
    if row.notes is None:
        row.notes = []
    return row


def _done_ids(db: Session, user_id: int) -> set[str]:
    rows = db.scalars(
        select(StoryState.event_id).where(
            StoryState.user_id == user_id, StoryState.done_at.is_not(None)
        )
    ).all()
    return set(rows)


def _year_events(db: Session) -> list[StoryEvent]:
    return list(
        db.scalars(
            select(StoryEvent)
            .where(StoryEvent.is_year.is_(True))
            .order_by(StoryEvent.order_idx)
        ).all()
    )


def _open_index(year: list[StoryEvent], done: set[str]) -> int:
    """全局顺序里第一个未完成段的下标；全部完成返回 -1。"""
    for i, e in enumerate(year):
        if e.event_id not in done:
            return i
    return -1


def year_line(db: Session, user: User) -> list[dict]:
    """52 周主线总表，state: done / open / locked。"""
    progress = get_or_create_progress(db, user)
    done = _done_ids(db, user.id)
    year = _year_events(db)
    open_idx = _open_index(year, done)

    out = []
    for i, e in enumerate(year):
        if e.event_id in done:
            st, label = "done", "已完成 · 可重温"
        elif i == open_idx:
            st, label = "open", "现在可以进入"
        else:
            st, label = "locked", "按顺序推进解锁"
        out.append(
            {
                "id": e.event_id,
                "title": e.title,
                "week": e.week,
                "place": SCENE_PLACE.get(e.location or "", ""),
                "sceneId": e.location,
                "state": st,
                "stateLabel": label,
            }
        )
    return out


def xm1_line(db: Session, user: User) -> list[dict]:
    """番外线（名单上被划掉的名字），按固定顺序解锁。"""
    done = _done_ids(db, user.id)
    order = [
        "EVT_XM1_P",
        "EVT_XM1_P2",
        "EVT_XM1_A",
        "EVT_XM1_A3",
        "EVT_XM1_B",
        "EVT_XM1_E",
        "EVT_XM1_F",
        "EVT_XM1_SAFE",
    ]
    rows = {
        e.event_id: e
        for e in db.scalars(
            select(StoryEvent).where(StoryEvent.event_id.in_(order))
        ).all()
    }
    out = []
    for idx, eid in enumerate(order):
        e = rows.get(eid)
        if not e:
            continue
        if eid in done:
            st, label = "done", "已完成 · 可重温"
        elif idx == 0 or order[idx - 1] in done:
            st, label = "open", "现在可以进入"
        else:
            st, label = "locked", "前置未完成"
        out.append(
            {
                "id": eid,
                "title": e.title,
                "week": e.week or "",
                "place": SCENE_PLACE.get(e.location or "", ""),
                "sceneId": e.location,
                "state": st,
                "stateLabel": label,
                "side": True,
            }
        )
    return out


def story_line(db: Session, user: User) -> dict:
    year = year_line(db, user)
    side = xm1_line(db, user)
    all_items = year + side

    done_cnt = sum(1 for x in all_items if x["state"] == "done")
    open_item = next((x for x in all_items if x["state"] == "open"), None)

    # 下一段该播的（用于首页"继续故事"）
    nxt = open_item
    progress = get_or_create_progress(db, user)

    return {
        "list": all_items,
        "year": year,
        "side": side,
        "total": len(all_items),
        "doneCount": done_cnt,
        # 已完成的周数（同一周有多段，按周去重）
        "weekDoneCount": len(
            {
                x["week"]
                for x in year
                if x["state"] == "done" and x["week"]
            }
        ),
        "next": (
            {
                "id": nxt["id"],
                "title": nxt["title"],
                "sceneId": nxt["sceneId"],
                "week": nxt["week"],
                "stateLabel": nxt["stateLabel"],
            }
            if nxt
            else None
        ),
        "lastEvent": progress.last_event,
        "currentWeek": progress.current_week,
    }


def scene_events(db: Session, user: User, scene_id: str) -> list[dict]:
    """某场景当前可玩的剧情入口（场景内页按此渲染"正在发生的事"）。"""
    done = _done_ids(db, user.id)
    year = _year_events(db)
    open_idx = _open_index(year, done)

    out = []
    if open_idx >= 0:
        e = year[open_idx]
        if e.location == scene_id:
            out.append(
                {
                    "eventId": e.event_id,
                    "label": e.title,
                    "week": e.week,
                    "type": "navigateTo",
                }
            )
    # 番外线：该场景未完成且已解锁的段
    for item in xm1_line(db, user):
        if item["sceneId"] == scene_id and item["state"] == "open":
            out.append(
                {
                    "eventId": item["id"],
                    "label": item["title"],
                    "week": item["week"],
                    "type": "navigateTo",
                    "side": True,
                }
            )
    return out


def week_board(db: Session, user: User) -> dict:
    """行动工坊任务板：当前周各段完成情况。"""
    done = _done_ids(db, user.id)
    year = _year_events(db)
    open_idx = _open_index(year, done)
    if open_idx < 0:
        return {"week": None, "list": [], "done": 0, "total": 0}

    cur_week_code = year[open_idx].week_code
    segs = [e for e in year if e.week_code == cur_week_code]
    return {
        "week": year[open_idx].week,
        "weekCode": cur_week_code,
        "list": [
            {"eventId": e.event_id, "label": e.title, "done": e.event_id in done}
            for e in segs
        ],
        "done": sum(1 for e in segs if e.event_id in done),
        "total": len(segs),
    }


def mark_done(
    db: Session,
    user: User,
    event_id: str,
    choices: dict | None = None,
    elapsed_ms: int | None = None,
) -> dict:
    """标记一段剧情完成。

    幂等：重复提交同一段返回已存在状态，不重复加羁绊（防止刷羁绊）。
    """
    e = db.scalar(select(StoryEvent).where(StoryEvent.event_id == event_id))
    if not e:
        raise BizError(BizCode.BAD_PARAM, "剧情段不存在")

    done = _done_ids(db, user.id)
    already = event_id in done

    progress = get_or_create_progress(db, user)

    if not already:
        # 顺序校验：主线必须按 order_idx 依次完成（前端同样规则）
        if e.is_year:
            year = _year_events(db)
            open_idx = _open_index(year, done)
            if open_idx >= 0 and year[open_idx].event_id != event_id:
                raise BizError(
                    BizCode.FORBIDDEN,
                    "请按顺序推进剧情，前一段还没完成",
                )

        db.add(
            StoryState(
                user_id=user.id,
                event_id=event_id,
                week=e.week,
                node_state="done",
                choices=choices or {},
                done_at=datetime.now(),
            )
        )

        # flags 合并（前端 set() 的语义：有则覆盖）
        if choices:
            flags = dict(progress.flags or {})
            for k, v in choices.items():
                if isinstance(k, str) and not k.startswith("_"):
                    flags[k] = v
            progress.flags = flags

        progress.last_event = event_id
        if e.week:
            progress.current_week = e.week
        db.flush()

    db.commit()

    return {
        "eventId": event_id,
        "alreadyDone": already,
        "week": e.week,
        "currentWeek": progress.current_week,
        "elapsedMs": elapsed_ms,
    }


def add_note(db: Session, user: User, text: str) -> list[str]:
    """追加余波体感小字（最新在前，最多 6 条，去重）。"""
    text = (text or "").strip()
    if not text:
        raise BizError(BizCode.BAD_PARAM, "内容不能为空")
    if len(text) > 200:
        raise BizError(BizCode.BAD_PARAM, "单条小字不超过 200 字")

    progress = get_or_create_progress(db, user)
    notes = list(progress.notes or [])
    if text in notes:
        return notes
    notes.insert(0, text)
    progress.notes = notes[:MAX_NOTES]
    db.commit()
    return progress.notes


def shift_bond(
    db: Session, user: User, npc_id: str, delta: int, new_pose: str | None = None
) -> dict:
    """姿态变化统一入口：改数值与姿态标签，UI 不弹数值。"""
    from app.services.score_service import add_bond

    if not npc_id:
        raise BizError(BizCode.BAD_PARAM, "npcId 必填")
    if abs(delta) > 20:
        raise BizError(BizCode.BAD_PARAM, "单次羁绊变化幅度过大")

    progress = get_or_create_progress(db, user)
    real_delta = add_bond(db, user.id, npc_id, delta)

    if new_pose:
        flags = dict(progress.flags or {})
        flags[f"bond_{npc_id}_pose"] = new_pose
        progress.flags = flags

    db.commit()

    from app.models import Bond

    row = db.scalar(
        select(Bond).where(Bond.user_id == user.id, Bond.npc_id == npc_id)
    )
    points = row.points if row else 0
    return {
        "npcId": npc_id,
        "points": points,
        "level": Bond.level_of(points),
        "pose": (progress.flags or {}).get(f"bond_{npc_id}_pose"),
        "delta": real_delta,
    }


def get_flags(db: Session, user: User) -> dict:
    progress = get_or_create_progress(db, user)
    return {
        "flags": progress.flags or {},
        "notes": progress.notes or [],
        "lastEvent": progress.last_event,
        "currentWeek": progress.current_week,
    }


def talk_entry(db: Session, user: User, scene_id: str) -> dict | None:
    """与镇民对话：本场景第一个未完成的周剧情段。"""
    done = _done_ids(db, user.id)
    for e in _year_events(db):
        if e.location == scene_id and e.event_id not in done:
            return {"eventId": e.event_id, "title": e.title, "week": e.week}
    return None