"""答题服务：题库下发、服务端判分、过期与重复提交拦截。

规则（对齐前端 quiz-state.js / npc-quiz.js 与接口文档 4.3）：
- 星塔题：答对的星锁定，可重复作答累计次数，但羁绊只在本星首次答对时发放一次；
- NPC 题：推送后 21 天内有效（C8 取 3 周），过期拒绝并返回 EXPIRED；
- 同题答对后再提交返回 DUP；
- 失效判定一律以服务端时间为准，客户端时间不可信。
"""
from datetime import datetime, timedelta

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.errors import BizCode, BizError
from app.models import Question, QuizRecord, User, WeeklyTask
from app.services.score_service import add_bond

# NPC 题有效期（C8：2~3 周，前端取 3 周）
NPC_VALID_DAYS = 21

NPC_NAMES = {
    "ada": "阿达",
    "xiaolin": "小林",
    "azhe": "阿哲",
    "xiaoman": "小满",
    "nanqiao": "南乔",
    "wenshan": "闻山",
    "xingye": "星野",
    "zhiyuan": "知远",
}


def _solved_star_count(db: Session, user_id: int) -> int:
    """已答对的星数：十四星塔里答对过的不同 term 数（D3 过渡口径，非"点亮"）。"""
    rows = db.execute(
        select(QuizRecord.term)
        .where(
            QuizRecord.user_id == user_id,
            QuizRecord.source == "tower",
            QuizRecord.correct.is_(True),
            QuizRecord.term.is_not(None),
        )
        .group_by(QuizRecord.term)
    ).all()
    return len(rows)


def fetch_bank(db: Session, source: str, user: User, week: int | None = None) -> dict:
    """下发给学生的题库。

    学生作答前不下发 answer / explain，避免前端直接看答案；
    已作答的题带答案与解析，供前端显示结果。
    """
    if source not in ("tower", "npc", "midterm"):
        raise BizError(BizCode.BAD_PARAM, "type 只能是 tower / npc / midterm")

    q = select(Question).where(Question.source == source, Question.enabled.is_(True))
    if source == "npc" and week is not None:
        q = q.where(Question.week == week)
    if source == "tower":
        q = q.order_by(Question.term)
    questions = db.scalars(q).all()

    answered = {
        r.q_id: r
        for r in db.scalars(
            select(QuizRecord).where(
                QuizRecord.user_id == user.id, QuizRecord.source == source
            )
        ).all()
    }

    items = []
    for it in questions:
        rec = answered.get(it.q_id)
        items.append(
            {
                # 前端 tower.js 提交时读 quizItem.id → POST /quiz/answer 的 questionId。
                # 规范字段 qId 继续保留，两个名字同时输出，前端零改动。
                "id": it.q_id,
                "qId": it.q_id,
                "term": it.term,
                "week": it.week,
                "eventId": it.event_id,
                "npcId": it.npc_id,
                "npcName": NPC_NAMES.get(it.npc_id or ""),
                "topic": it.topic,
                "question": it.question,
                "options": it.options,
                "version": it.version,
                "answer": it.answer if rec else None,
                "explain": it.explain if rec else None,
            }
        )

    return {
        "open": bool(items),
        "source": source,
        "version": max([it.version for it in questions], default=1),
        "questions": items,
    }


def _assert_npc_not_expired(db: Session, q: Question, now: datetime) -> None:
    """NPC 题过期判定（C2 / C8）。

    优先取该周 weekly_tasks 的 deadline；没有配置任务时按题上 created_at
    + 21 天兜底。
    """
    if q.source != "npc" or q.week is None:
        return
    task = db.scalar(
        select(WeeklyTask).where(WeeklyTask.week == q.week).order_by(WeeklyTask.id.desc())
    )
    if task and task.deadline:
        if now > task.deadline:
            raise BizError(BizCode.EXPIRED, "该题已过期，不可补答")
        return
    if q.created_at and now > q.created_at + timedelta(days=NPC_VALID_DAYS):
        raise BizError(BizCode.EXPIRED, "该题已过期，不可补答")


def submit_answer(
    db: Session,
    user: User,
    q_id: str,
    picked: int,
    duration_ms: int | None = None,
) -> dict:
    q = db.scalar(
        select(Question).where(Question.q_id == q_id, Question.enabled.is_(True))
    )
    if not q:
        raise BizError(BizCode.BAD_PARAM, "题目不存在或已下架")
    if picked < 0 or picked >= len(q.options):
        raise BizError(BizCode.BAD_PARAM, "所选选项超出范围")

    now = datetime.now()
    _assert_npc_not_expired(db, q, now)

    rec = db.scalar(
        select(QuizRecord).where(
            QuizRecord.user_id == user.id, QuizRecord.q_id == q_id
        )
    )
    correct = picked == q.answer

    # 关键：先记录"这次作答之前是否已经答对过"，用于判断羁绊是否首次发放
    was_correct_before = bool(rec.correct) if rec else False

    if rec:
        # 已答对且是星塔题 → 锁定，不可刷羁绊（前端规则 2）
        if was_correct_before and q.source == "tower":
            raise BizError(BizCode.DUP, "这道题已答对锁定，不可重复作答")
        rec.tries = (rec.tries or 1) + 1
        rec.answer = picked
        rec.correct = correct
        rec.answered_at = now
        if duration_ms is not None:
            rec.duration_ms = duration_ms
    else:
        rec = QuizRecord(
            user_id=user.id,
            q_id=q_id,
            source=q.source,
            term=q.term,
            week=q.week,
            answer=picked,
            correct=correct,
            tries=1,
            duration_ms=duration_ms,
            answered_at=now,
        )
        db.add(rec)
    db.flush()

    # 羁绊只在本星首次答对时发放一次
    first_solved = correct and not was_correct_before
    bond_delta = add_bond(db, user.id, q.npc_id, 1) if (first_solved and q.npc_id) else 0

    total_solved = _solved_star_count(db, user.id)
    db.commit()

    return {
        "correct": correct,
        "answer": q.answer,
        "explain": q.explain,
        "tries": rec.tries,
        "firstSolved": first_solved,
        "totalSolved": total_solved,
        "bondDelta": bond_delta,
        "scoreDelta": 0.0,
    }