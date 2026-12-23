"""十四星塔题库导入脚本（教师交付包 Qiguang_Tower_Release_V1 → questions 表）。

用法（在 apps/server 目录下）：
    python -m scripts.import_tower_questions
或指定题库文件：
    python -m scripts.import_tower_questions --file data/tower_v1/questions_tower_182.json

规则（依据交付包 README 与 release_config.json）：
- 只导入 TOWER 题目（182 道 = 14 星 × 13 题），NPC 题未交付不导入；
- 幂等：按 q_id（如 QG.S01.T01.V1）upsert，重复执行不产生重复行；
- 题面 / 选项 / 答案 / 解析保持交付包原文，不改动内容；
- 正确答案在服务端，/quiz/bank 下发时对学生隐藏（服务端已有此逻辑）；
- 导入后 enabled=True，学生即可在星塔「本星试炼」作答；
- 旧母版中的待审核状态不覆盖本次 PUBLISHED（enabled 只升不降）。
"""
from __future__ import annotations

import argparse
import json
import sys
from collections import Counter
from pathlib import Path

SERVER_DIR = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(SERVER_DIR))

from sqlalchemy import select  # noqa: E402

from app.core.database import SessionLocal  # noqa: E402
from app.models import Question  # noqa: E402

DEFAULT_FILE = SERVER_DIR / "data" / "tower_v1" / "questions_tower_182.json"


def star_to_term(star_id: str) -> str:
    """S01 → '01'（前端按 '01'~'14' 过滤本星题目）。"""
    return star_id.lstrip("S").zfill(2)


def convert(raw: dict) -> dict:
    opts = sorted(raw["options"], key=lambda o: o["key"])
    if [o["key"] for o in opts] != list("ABCD")[: len(opts)]:
        raise ValueError(f"{raw['question_id']} 选项 key 非连续 ABCD")
    answer_idx = next(i for i, o in enumerate(opts) if o["key"] == raw["correct_option"])
    return {
        "q_id": raw["question_id"],
        "source": "tower",
        "term": star_to_term(raw["star_id"]),
        "week": raw.get("release_week"),
        "topic": raw.get("knowledge_point"),
        "question": raw["stem"],
        "options": [o["text"] for o in opts],
        "answer": answer_idx,
        "explain": raw.get("explanation"),
        "version": int(str(raw.get("content_version", "V1")).lstrip("V") or 1),
        "enabled": True,
    }


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--file", default=str(DEFAULT_FILE))
    args = ap.parse_args()

    payload = json.loads(Path(args.file).read_text(encoding="utf-8"))
    rows = payload.get("questions") or []
    if not rows:
        print("[X] 题库文件为空或格式不对（缺少 questions 数组）")
        return 1

    converted = [convert(r) for r in rows]
    db = SessionLocal()
    try:
        existing = {
            q.q_id: q
            for q in db.scalars(
                select(Question).where(
                    Question.q_id.in_([c["q_id"] for c in converted])
                )
            ).all()
        }
        created, updated = 0, 0
        for c in converted:
            row = existing.get(c["q_id"])
            if row is None:
                db.add(Question(**c))
                created += 1
                continue
            # 幂等更新：内容以交付包为准；enabled 只升不降（不覆盖待审核下线状态）
            for k in ("source", "term", "week", "topic", "question", "options", "answer", "explain", "version"):
                setattr(row, k, c[k])
            if c["enabled"]:
                row.enabled = True
            updated += 1
        db.commit()

        by_star = Counter(c["term"] for c in converted)
        print(f"[OK] 导入完成：新增 {created} 道，更新 {updated} 道，合计 {len(converted)} 道")
        for term in sorted(by_star):
            print(f"     星 {term}：{by_star[term]} 题")
        return 0
    except Exception as e:  # noqa: BLE001
        db.rollback()
        print(f"[X] 导入失败：{e}")
        return 1
    finally:
        db.close()


if __name__ == "__main__":
    raise SystemExit(main())
