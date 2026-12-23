# -*- coding: utf-8 -*-
"""题库导入通道 + 胶囊封存日期 + 正念羁绊 的专项验证。

背景（2026-11-25）：
    三项遗留问题，前端已改完，本轮补后端：
      1. 题库只有读取没有写入 —— 老师无法把题放进去
      2. 胶囊封存日期只回显不落库 —— GET 退化成服务器时间
      3. 正念练习不加羁绊 —— BOND_BY_TYPE 定义了 mindful:1 却从未调用 add_bond

用法：python tests/e2e_question_capsule_mindful.py
前置：后端在 127.0.0.1:8000 运行；教师种子账号 openid=dev_teacher 存在
"""
import os
import subprocess
import sys

import httpx

API = "http://127.0.0.1:8000/api"
STU_NO = "2025001"

passed = failed = 0


def chk(name: str, cond: bool, detail: str = "") -> None:
    global passed, failed
    if cond:
        passed += 1
        print(f"  [OK  ] {name}")
    else:
        failed += 1
        print(f"  [FAIL] {name}  {detail}")


def teacher_token() -> str:
    env = dict(os.environ)
    env["PYTHONPATH"] = "C:/Users/sdl/AppData/Local/Temp/qgz_pylibs;."
    code = (
        "import os\n"
        "os.environ.setdefault('PYTHONPATH','.')\n"
        "from app.core.database import SessionLocal\n"
        "from app.models import User\n"
        "from app.core.security import create_token\n"
        "db=SessionLocal()\n"
        "u=db.query(User).filter(User.openid=='dev_teacher').first()\n"
        "print(create_token(u.id,u.role) if u else '')\n"
        "db.close()\n"
    )
    out = subprocess.run([sys.executable, "-c", code], capture_output=True,
                         text=True, env=env, cwd=".")
    return (out.stdout or "").strip().splitlines()[-1] if out.stdout.strip() else ""


def main() -> None:
    c = httpx.Client(timeout=25)

    r = c.post(f"{API}/auth/login", json={"code": f"register:DEMO-01:{STU_NO}"})
    tok = (r.json().get("data") or {}).get("token")
    if not tok:
        print("学生登录失败：", r.text[:150])
        sys.exit(1)
    SH = {"Authorization": f"Bearer {tok}"}
    c.post(f"{API}/dev/reset/{STU_NO}")

    tt = teacher_token()
    if not tt:
        print("无法生成教师 token，跳过题库部分")
        sys.exit(1)
    TH = {"Authorization": f"Bearer {tt}"}

    # ══ 1. 题库导入 ══
    print("== 1. 老师导入题库（此前无写入通道）==")
    body = {
        "source": "tower",
        "items": [
            {"qId": "AUD_T99_01", "term": "14",
             "question": "审计用题目一：哪种更接近自我认知？",
             "options": ["一次失误代表全部", "一次表现只是一次表现"], "answer": 1,
             "explain": "单次表现不等于整体", "topic": "自我认知"},
            {"qId": "AUD_T99_02", "term": "14",
             "question": "审计用题目二：遇到困难时？",
             "options": ["立刻放弃", "先看看能做什么"], "answer": 1},
        ],
    }
    r = c.post(f"{API}/teacher/questions/import", json=body, headers=TH)
    d = r.json().get("data") or {}
    chk("导入接口 code=0", r.json().get("code") == 0, r.text[:150])
    # 可重复执行：首次 created=2，之后再跑变成 updated=2
    chk("2 条题入库（新建或更新）",
        d.get("created", 0) + d.get("updated", 0) == 2, str(d))
    chk("无错误", d.get("skipped") == 0, str(d.get("errors")))

    print("\n== 2. 重复导入幂等（按 qId 更新，不产生重复题）==")
    r = c.post(f"{API}/teacher/questions/import", json=body, headers=TH)
    d = r.json().get("data") or {}
    chk("第二次变为 updated=2 且 created=0",
        d.get("updated") == 2 and d.get("created") == 0, str(d))

    r = c.get(f"{API}/teacher/questions?source=tower", headers=TH)
    rows = (r.json().get("data") or {}).get("list", [])
    same = [x for x in rows if x["qId"] == "AUD_T99_01"]
    chk("同 qId 在库中只 1 条（未产生重复）", len(same) == 1, f"实际 {len(same)} 条")

    print("\n== 3. 导入校验：坏数据被逐条拦下，不废整批 ==")
    bad = {
        "source": "tower",
        "items": [
            {"qId": "AUD_BAD_01", "term": "14", "question": "无选项", "options": ["只有一个"], "answer": 0},
            {"qId": "AUD_BAD_02", "term": "99", "question": "term 越界", "options": ["a", "b"], "answer": 0},
            {"qId": "AUD_BAD_03", "term": "14", "question": "答案越界", "options": ["a", "b"], "answer": 9},
            {"qId": "AUD_BAD_04", "term": "14", "question": "未知npc", "options": ["a", "b"], "answer": 0, "npcId": "nobody"},
            {"qId": "AUD_GOOD_01", "term": "14", "question": "合法题", "options": ["a", "b"], "answer": 0},
        ],
    }
    r = c.post(f"{API}/teacher/questions/import", json=bad, headers=TH)
    d = r.json().get("data") or {}
    chk("4 条坏数据被拦", d.get("skipped") == 4, str(d.get("errors"))[:200])
    chk("合法那条仍入库成功（新建或更新）",
        d.get("created", 0) + d.get("updated", 0) == 1, str(d))

    print("\n== 4. 学生端能拿到新导入的题，且未作答时不泄答案 ==")
    r = c.get(f"{API}/quiz/bank?type=tower", headers=SH)
    dd = r.json().get("data") or {}
    qs = dd.get("questions") or []
    mine = [q for q in qs if q["qId"] == "AUD_T99_01"]
    chk("学生端可见新题", len(mine) == 1, f"共 {len(qs)} 题")
    chk("未作答时不返回 answer", mine and mine[0].get("answer") is None)
    chk("未作答时不返回 explain", mine and mine[0].get("explain") is None)

    print("\n== 5. 学生答题 → 服务端判分（闭环）==")
    r = c.post(f"{API}/quiz/answer",
               json={"questionId": "AUD_T99_01", "picked": 1, "term": "14", "correct": True},
               headers=SH)
    d = r.json().get("data") or {}
    chk("判分正确", d.get("correct") is True, str(d))
    chk("返回解析", bool(d.get("explain")), str(d))
    r = c.get(f"{API}/scores/mine", headers=SH)
    star = [p for p in (r.json().get("data") or {}).get("parts", []) if p["key"] == "star"]
    chk("能力星计入（>0）", star and star[0]["got"] > 0, str(star))

    print("\n== 6. 停用题目后学生不再收到 ==")
    r = c.patch(f"{API}/teacher/questions/AUD_T99_02", json={"enabled": False}, headers=TH)
    chk("停用接口 code=0", r.json().get("code") == 0, r.text[:120])
    r = c.get(f"{API}/quiz/bank?type=tower", headers=SH)
    qs = (r.json().get("data") or {}).get("questions") or []
    chk("停用题不再下发", not any(q["qId"] == "AUD_T99_02" for q in qs))

    # ══ 7. 胶囊封存日期 ══
    print("\n== 7. 胶囊封存日期落库（此前只回显不存）==")
    r = c.post(f"{API}/capsule",
               json={"text": "给一年后的自己", "savedAt": "2026.11.25"}, headers=SH)
    d = r.json().get("data") or {}
    chk("POST 回显 savedAt", d.get("savedAt") == "2026.11.25", str(d))
    chk("openAt 自动推算一年后", bool(d.get("openAt")), str(d))

    r = c.get(f"{API}/capsule", headers=SH)
    rows = (r.json().get("data") or {}).get("list", [])
    row = next((x for x in rows if x.get("savedAt") == "2026.11.25"), None)
    chk("GET 能读回封存日期（不再退化成 createdAt）", row is not None,
        str(rows[:1])[:200])
    chk("未到开启时间不返回正文", row is not None and row.get("text") is None, str(row))
    chk("sealed 为 true（此前误判为 false 导致立刻可读）", row is not None and row.get("sealed") is True)

    # ══ 8. 正念羁绊 ══
    print("\n== 8. 正念练习加羁绊（此前 never 调用 add_bond）==")
    def bonds() -> dict:
        r = c.get(f"{API}/bonds/mine", headers=SH)
        return {x["npcId"]: x["points"] for x in (r.json().get("data") or {}).get("list", [])}

    before = bonds().get("xiaoman", 0)
    r = c.post(f"{API}/mindful", json={"seconds": 60, "note": "湖边呼吸"}, headers=SH)
    d = r.json().get("data") or {}
    chk("返回 bondDelta=1", d.get("bondDelta") == 1, str(d))
    chk("默认记给 xiaoman 且 +1", bonds().get("xiaoman", 0) - before == 1,
        f"{before} → {bonds().get('xiaoman')}")

    before = bonds().get("azhe", 0)
    r = c.post(f"{API}/mindful", json={"seconds": 120, "npcId": "azhe"}, headers=SH)
    chk("指定 npcId 时按指定归属 +1", bonds().get("azhe", 0) - before == 1)

    before = bonds()
    c.post(f"{API}/mindful", json={"seconds": 60, "npcId": "nobody"}, headers=SH)
    chk("未知 npcId 被过滤，羁绊值不变", bonds() == before)

    # 收尾
    c.post(f"{API}/dev/reset/{STU_NO}")

    print("\n" + "=" * 50)
    print(f"通过 {passed} 项，失败 {failed} 项")
    print("=" * 50)
    if failed:
        sys.exit(1)


if __name__ == "__main__":
    main()