"""年度收尾（S-H-07 / S-J-01~03）与正念练习。

《HERO 年度成长手札》：学年结束按用户真实数据生成，不编造。
终章：十四关全通后触发，收尾寄语留档。

叙事原则（与项目定位一致）：
- 只陈述事实（完成了什么、坚持了多久），不下心理判断、不做评估；
- 不排名、不比较、不出现"你应该"；
- 情绪与私人笔记内容**绝不进入手札**——它们是私人记录，不属于成长报告。
"""
from datetime import datetime

from sqlalchemy import distinct, func, select
from sqlalchemy.orm import Session

from app.core.errors import BizCode, BizError
from app.models import (
    Bond,
    Checkin,
    EchoPost,
    Question,
    QuizRecord,
    StoryProgress,
    StoryState,
    Submission,
    User,
)
from app.services import score_service
from app.services.story_service import get_or_create_progress

STAR_TOTAL = 14
FINAL_EVENT = "EVT_W52_S05"   # 全通终章的占位标识，实际按"主线全完成"判定


def _has_finished_all(db: Session, user: User) -> bool:
    """十四条主线是否全通：以 story_progress.flags 或完成段数判定。

    这里用"该用户是否完成了最后一段主线"作为判定，避免依赖具体 event_id 命名。
    """
    from app.models import StoryEvent

    total = db.scalar(
        select(func.count(StoryEvent.id)).where(StoryEvent.is_year.is_(True))
    ) or 0
    done = db.scalar(
        select(func.count(StoryState.id)).where(
            StoryState.user_id == user.id,
            StoryState.done_at.is_not(None),
            StoryState.event_id.like("W%"),
        )
    ) or 0
    return total > 0 and done >= total


def yearbook(db: Session, user: User) -> dict:
    """《HERO 年度成长手札》。仅本人可见。"""
    data = score_service.compute(db, user.id, user.class_id)
    ex = data["_extra"]

    # 剧情：完成了多少段、跨了多少周
    seg_done = db.scalar(
        select(func.count(StoryState.id)).where(
            StoryState.user_id == user.id, StoryState.done_at.is_not(None)
        )
    ) or 0
    weeks = db.scalar(
        select(func.count(distinct(StoryState.week))).where(
            StoryState.user_id == user.id,
            StoryState.done_at.is_not(None),
            StoryState.week.is_not(None),
        )
    ) or 0

    # 答题：答对的不同星数、总作答次数
    quizzes = db.scalar(
        select(func.count(QuizRecord.id)).where(QuizRecord.user_id == user.id)
    ) or 0
    correct = db.scalar(
        select(func.count(QuizRecord.id)).where(
            QuizRecord.user_id == user.id, QuizRecord.correct.is_(True)
        )
    ) or 0

    # 作业
    hw_submitted = db.scalar(
        select(func.count(Submission.id)).where(Submission.user_id == user.id)
    ) or 0
    hw_approved = db.scalar(
        select(func.count(Submission.id)).where(
            Submission.user_id == user.id, Submission.status == "approved"
        )
    ) or 0

    # 打卡与感悟
    checkins = db.scalar(
        select(func.count(Checkin.id)).where(Checkin.user_id == user.id)
    ) or 0
    echo_pub = db.scalar(
        select(func.count(EchoPost.id)).where(
            EchoPost.user_id == user.id, EchoPost.status == "published"
        )
    ) or 0

    # 羁绊最深的三位居民
    bonds = db.scalars(
        select(Bond)
        .where(Bond.user_id == user.id)
        .order_by(Bond.points.desc())
        .limit(3)
    ).all()
    npc_name = {
        "ada": "阿达", "xiaolin": "小林", "azhe": "阿哲", "xiaoman": "小满",
        "nanqiao": "南乔", "wenshan": "闻山", "xingye": "星野", "zhiyuan": "知远",
    }

    progress = get_or_create_progress(db, user)

    # 手札正文：只说事实，不评价。措辞按"陪自己回顾"的语气。
    lines = [
        f"这一年，你走过了 {weeks} 周的剧情，完成了 {seg_done} 段故事。",
        f"十四颗能力星里，你的知识试炼已答对 {ex['stars']} 星。",
    ]
    if quizzes:
        lines.append(f"你在星塔与对话里作答 {quizzes} 次，其中 {correct} 次答对。")
    if hw_submitted:
        lines.append(f"你提交了 {hw_submitted} 次作业，{hw_approved} 次通过审核。")
    if checkins:
        lines.append(f"你记录了 {checkins} 次微行动打卡。")
    if echo_pub:
        lines.append(f"你有 {echo_pub} 篇感悟经审核后留在了回响墙上。")
    if bonds:
        top = "、".join(npc_name.get(b.npc_id, b.npc_id) for b in bonds)
        lines.append(f"和你走得最近的居民是 {top}。")

    return {
        "title": "HERO 年度成长手札",
        "userNick": user.nick,
        "termId": score_service.DEFAULT_TERM,
        "generatedAt": datetime.now().isoformat(sep=" "),
        "stats": {
            "stars": ex["stars"],
            "starTotal": STAR_TOTAL,
            "segmentsDone": int(seg_done),
            "weeksDone": int(weeks),
            "quizAnswered": int(quizzes),
            "quizCorrect": int(correct),
            "hwSubmitted": int(hw_submitted),
            "hwApproved": int(hw_approved),
            "checkins": int(checkins),
            "echoPublished": int(echo_pub),
            "totalScore": data["total"],
        },
        "bonds": [
            {
                "npcId": b.npc_id,
                "name": npc_name.get(b.npc_id, b.npc_id),
                "points": b.points,
                "level": Bond.level_of(b.points),
            }
            for b in bonds
        ],
        "summary": lines,
        "latestNote": (progress.notes or [""])[0] if progress.notes else "",
        "isFinalYear": _has_finished_all(db, user),
        # 明确边界：手札不含情绪与私人笔记，也不做心理评价
        "boundary": "这份手札只回顾你做了什么，不评价你是什么样的人。情绪记录与私人笔记不会出现在这里，也不会给任何人看。",
        "visibility": "self_only",
    }


def year_final(db: Session, user: User, message: str | None = None) -> dict:
    """十四关全通后的终章。收尾寄语留档。"""
    if not _has_finished_all(db, user):
        raise BizError(BizCode.FORBIDDEN, "还没走完主线，终章尚未开启")

    progress = get_or_create_progress(db, user)
    text = (message or "").strip()
    if len(text) > 1000:
        raise BizError(BizCode.BAD_PARAM, "收尾寄语不超过 1000 字")

    if text:
        note = f"终章寄语：{text}"
        notes = list(progress.notes or [])
        if note not in notes:
            notes.insert(0, note)
            progress.notes = notes[:6]
        db.commit()

    hand = yearbook(db, user)
    return {
        "opened": True,
        "message": text or None,
        "yearbook": hand,
        "memorialCard": {
            "title": "栖光镇 · 一年之约",
            "nick": user.nick,
            "heroId": user.hero_id,
            "stars": hand["stats"]["stars"],
            "totalScore": hand["stats"]["totalScore"],
            "issuedAt": datetime.now().isoformat(sep=" "),
        },
    }


def mindful_checkin(
    db: Session, user: User, seconds: int, note: str | None = None, npc_id: str | None = None
) -> dict:
    """正念练习记录。计入打卡与行为上报，不计分、不评价。

    ★ 2026-11-25 补羁绊：BOND_BY_TYPE 里早定义了 `mindful: 1`，但本方法一直没调
      add_bond，导致正念练完羁绊不涨（实测正念后 azhe 仍为 0）。打卡那边前端用
      「双写 /events」绕过了，正念没有绕过，所以这一处必须在服务端补。
      npc_id 允许前端指定；不传则默认记给服务端约定的 mindful 归属角色。
    """
    if seconds <= 0 or seconds > 3600:
        raise BizError(BizCode.BAD_PARAM, "练习时长录入异常（应在 1 秒到 1 小时之间）")

    text = f"正念练习 {seconds // 60} 分 {seconds % 60} 秒" if seconds >= 60 else f"正念练习 {seconds} 秒"
    if note and note.strip():
        text += f"：{note.strip()[:200]}"

    from app.core.npcs import NPC_IDS, normalize_npc_ids
    from app.models import Checkin as CheckinModel
    from app.models import EventLog
    from app.services.score_service import BOND_BY_TYPE, add_bond

    # 正念默认归属「心绪湖」场景的小满（场景语境一致）。
    DEFAULT_NPC = "xiaoman"
    # ★ 注意区分「没传」与「传了但无效」：
    #   没传(npc_id 为 None/空) → 用默认值，这是正常业务路径；
    #   传了但无效(如 'nobody') → 过滤后为空，**不能回落默认值**，
    #   否则等于给错归属还照样加分。这种情况本条正念就不加羁绊。
    if npc_id is None or str(npc_id).strip() == "":
        ids = [DEFAULT_NPC]
    else:
        ids = normalize_npc_ids(npc_id)
    assert DEFAULT_NPC in NPC_IDS  # 名单常量与默认值不一致时尽早炸出来

    db.add(CheckinModel(user_id=user.id, text=text))
    db.add(
        EventLog(
            user_id=user.id,
            type="mindful",
            ref_id="mindful",
            extra={"seconds": seconds, "npcIds": ids},
        )
    )
    bond_delta = 0
    for nid in ids:
        bond_delta += add_bond(db, user.id, nid, BOND_BY_TYPE["mindful"])
    db.commit()
    return {"recorded": True, "seconds": seconds, "text": text,
            "bondDelta": bond_delta, "npcIds": ids}