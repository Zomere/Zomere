# -*- coding: utf-8 -*-
"""题库导入服务（教师端）。

★ 设计取舍：只做「能放进去」，不做「题目内容」
    2026-11-25 与用户确认：题目内容由内容方后续提供，本期只保证
    老师**有通道把题放进去**，且放进去之后学生端能正常下发、能判分。
    所以这里不内置任何题目，只做校验 + 落库 + 幂等更新。

★ 为什么用「按 qId upsert」而不是整表覆盖
    名册导入是覆盖式的（roster/import），但题库不能这么做：
    题目一旦被学生作答过，quiz_records 会以 q_id 关联，整表删了重建
    会让历史答题记录变成孤儿。因此改为按 qId 更新或插入，
    老师重复导入同一份文件不会产生重复题，也不会破坏历史记录。
"""
from __future__ import annotations

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.errors import BizError, BizCode
from app.core.npcs import NPC_IDS
from app.models import Question

VALID_SOURCES = ("tower", "npc", "midterm")
# 十四星塔关卡编号 01~14
VALID_TERMS = {f"{i:02d}" for i in range(1, 15)}


def _norm_source(v) -> str:
    s = str(v or "tower").strip().lower()
    if s not in VALID_SOURCES:
        raise BizError(BizCode.BAD_PARAM, f"source 只能是 {' / '.join(VALID_SOURCES)}，收到：{s}")
    return s


def _norm_term(v, source: str):
    """tower 题必须有 term（01~14）；npc/midterm 可空。"""
    if v is None or str(v).strip() == "":
        if source == "tower":
            raise BizError(BizCode.BAD_PARAM, "tower 题必须指定 term（01~14）")
        return None
    t = str(v).strip()
    # 允许传 1 / "1" / "01"，统一成两位
    if t.isdigit() and len(t) == 1:
        t = t.zfill(2)
    if source == "tower" and t not in VALID_TERMS:
        raise BizError(BizCode.BAD_PARAM, f"term 应为 01~14，收到：{v}")
    return t


def _norm_options(v) -> list:
    if not isinstance(v, list) or len(v) < 2:
        raise BizError(BizCode.BAD_PARAM, "options 至少要有 2 个选项")
    out = []
    for o in v:
        s = str(o).strip()
        if not s:
            raise BizError(BizCode.BAD_PARAM, "options 里不能有空选项")
        out.append(s)
    return out


def _norm_answer(v, option_count: int) -> int:
    """answer 是正确选项的下标，从 0 开始。前端也接受 1-based 传入时会自动纠偏。"""
    try:
        a = int(v)
    except (TypeError, ValueError):
        raise BizError(BizCode.BAD_PARAM, f"answer 必须是整数下标，收到：{v}")
    if 0 <= a < option_count:
        return a
    # 容忍 1-based：若传了 option_count 且 a-1 在范围内，按 1-based 处理
    if 1 <= a <= option_count and (a - 1) < option_count:
        return a - 1
    raise BizError(BizCode.BAD_PARAM, f"answer 超出范围（选项共 {option_count} 个，下标 0~{option_count - 1}），收到：{v}")


def _norm_npc(v, source: str):
    if v is None or str(v).strip() == "":
        if source == "npc":
            raise BizError(BizCode.BAD_PARAM, "npc 题必须指定 npcId")
        return None
    nid = str(v).strip()
    if nid not in NPC_IDS:
        raise BizError(
            BizCode.BAD_PARAM,
            f"未知的 npcId：{nid}（可选：{' / '.join(sorted(NPC_IDS))}）",
        )
    return nid


def import_questions(db: Session, body: dict) -> dict:
    """批量导入题目。请求体：
        { "source": "tower", "items": [ {...}, {...} ] }
    每项必需：qId, question, options, answer
    可选：term, week, topic, explain, npcId, eventId, version, enabled

    返回：{ created, updated, skipped, errors: [...] }
    """
    source = _norm_source(body.get("source"))
    items = body.get("items")
    if not isinstance(items, list) or not items:
        raise BizError(BizCode.BAD_PARAM, "items 必须是非空数组")

    if len(items) > 1000:
        raise BizError(BizCode.BAD_PARAM, "单次最多导入 1000 题，请分批")

    created = updated = 0
    errors: list[dict] = []
    seen_qids: set[str] = set()

    for idx, raw in enumerate(items):
        pos = idx + 1
        try:
            if not isinstance(raw, dict):
                raise BizError(BizCode.BAD_PARAM, "每一项必须是对象")

            q_id = str(raw.get("qId") or raw.get("questionId") or "").strip()
            if not q_id:
                raise BizError(BizCode.BAD_PARAM, "缺少题目编号 qId")
            if len(q_id) > 64:
                raise BizError(BizCode.BAD_PARAM, "qId 超长（最多 64 字符）")
            if q_id in seen_qids:
                raise BizError(BizCode.BAD_PARAM, f"qId 在本次导入中重复：{q_id}")
            seen_qids.add(q_id)

            question = str(raw.get("question") or "").strip()
            if not question:
                raise BizError(BizCode.BAD_PARAM, "缺少题干 question")

            options = _norm_options(raw.get("options"))
            answer = _norm_answer(raw.get("answer"), len(options))
            term = _norm_term(raw.get("term"), source)
            npc_id = _norm_npc(raw.get("npcId") or raw.get("npc_id"), source)

            week = raw.get("week")
            if week is not None and str(week).strip() != "":
                try:
                    week = int(week)
                except (TypeError, ValueError):
                    raise BizError(BizCode.BAD_PARAM, f"week 必须是整数，收到：{raw.get('week')}")
                if not (1 <= week <= 60):
                    raise BizError(BizCode.BAD_PARAM, f"week 超出范围（1~60），收到：{week}")
            else:
                week = None

            exist = db.scalar(select(Question).where(Question.q_id == q_id))
            if exist:
                # 已存在则更新（老师改题 / 修错别字 / 换答案都走这条）
                exist.source = source
                exist.term = term
                exist.week = week
                exist.topic = (str(raw.get("topic")).strip() or None) if raw.get("topic") else None
                exist.question = question
                exist.options = options
                exist.answer = answer
                exist.explain = (str(raw.get("explain")).strip() or None) if raw.get("explain") else None
                exist.npc_id = npc_id
                exist.event_id = (str(raw.get("eventId")).strip() or None) if raw.get("eventId") else None
                exist.version = int(raw.get("version") or (exist.version + 1))
                exist.enabled = bool(raw.get("enabled", True))
                updated += 1
            else:
                db.add(
                    Question(
                        q_id=q_id,
                        source=source,
                        term=term,
                        week=week,
                        topic=(str(raw.get("topic")).strip() or None) if raw.get("topic") else None,
                        question=question,
                        options=options,
                        answer=answer,
                        explain=(str(raw.get("explain")).strip() or None) if raw.get("explain") else None,
                        npc_id=npc_id,
                        event_id=(str(raw.get("eventId")).strip() or None) if raw.get("eventId") else None,
                        version=int(raw.get("version") or 1),
                        enabled=bool(raw.get("enabled", True)),
                    )
                )
                created += 1
        except BizError as e:
            errors.append({"index": pos, "qId": (raw or {}).get("qId") if isinstance(raw, dict) else None,
                           "reason": e.msg})
        except Exception as e:  # noqa: BLE001 逐条容错，不让一条坏数据废掉整批
            errors.append({"index": pos, "qId": (raw or {}).get("qId") if isinstance(raw, dict) else None,
                           "reason": f"处理失败：{e}"})

    db.commit()
    return {
        "source": source,
        "created": created,
        "updated": updated,
        "skipped": len(errors),
        "errors": errors[:50],  # 最多回显 50 条，避免响应过大
    }


def list_questions(db: Session, source: str | None = None, enabled: bool | None = None) -> dict:
    """教师端查看题库（含答案与解析，学生端不可见）。"""
    q = select(Question)
    if source:
        q = q.where(Question.source == _norm_source(source))
    if enabled is not None:
        q = q.where(Question.enabled.is_(enabled))
    rows = db.scalars(q.order_by(Question.source, Question.term, Question.q_id)).all()
    return {
        "list": [
            {
                "qId": r.q_id,
                "source": r.source,
                "term": r.term,
                "week": r.week,
                "topic": r.topic,
                "question": r.question,
                "options": r.options,
                "answer": r.answer,
                "explain": r.explain,
                "npcId": r.npc_id,
                "eventId": r.event_id,
                "version": r.version,
                "enabled": r.enabled,
            }
            for r in rows
        ],
        "total": len(rows),
    }