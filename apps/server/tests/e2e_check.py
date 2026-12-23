"""端到端链路验证：注册 → 登录 → 题库 → 答题 → 成绩 → 作业 → 教师审核。

用法：python tests/e2e_check.py [base_url]
"""
import json
import sys
import time

import httpx

BASE = sys.argv[1] if len(sys.argv) > 1 else "http://127.0.0.1:8000"
API = BASE + "/api"

passed = 0
failed = 0


def check(name: str, cond: bool, detail: str = "") -> None:
    global passed, failed
    if cond:
        passed += 1
        print(f"  [PASS] {name}")
    else:
        failed += 1
        print(f"  [FAIL] {name}  {detail}")


def main() -> None:
    c = httpx.Client(timeout=15)
    print(f"== 目标服务 {BASE} ==")

    # 0. 健康检查
    r = c.get(f"{BASE}/health")
    check("健康检查返回 code=0", r.json().get("code") == 0)

    print("\n== 1. 名册校验（防编造学号）==")
    r = c.post(
        f"{API}/auth/register",
        json={
            "studentNo": "9999999",
            "classId": "DEMO-01",
            "realName": "不存在的人",
            "code": "mockcode_x",
        },
    )
    check("名册外学号被拒绝（1003）", r.json().get("code") == 1003, r.text[:120])

    print("\n== 2. 注册名册内学生 ==")
    r = c.post(
        f"{API}/auth/register",
        json={
            "studentNo": "2025002",
            "classId": "DEMO-01",
            "realName": "样例学生二",
            "nick": "阿柚",
            "heroId": "f02",
        },
    )
    body = r.json()
    # 测试可重复执行：已注册则改为登录
    if body.get("code") == 1002:
        r = c.post(f"{API}/auth/login", json={"code": "register:DEMO-01:2025002"})
        body = r.json()
        print("  （该学号已注册，改用登录）")
    check("注册成功 code=0", body.get("code") == 0, r.text[:200])
    token = None
    if body.get("code") == 0:
        token = body["data"]["token"]
        check("返回 token", bool(token))
        check("昵称写入正确", body["data"]["user"]["nick"] == "阿柚")
        check("角色为 student", body["data"]["user"]["role"] == "student")

    if not token:
        print("注册未拿到 token，后续链路中断")
        return

    # 清掉上一轮残留数据，保证测试可反复执行
    r = c.post(f"{API}/dev/reset/2025002?class_id=DEMO-01")
    if r.json().get("code") == 0:
        print(f"  （已重置测试数据：{r.json()['data']['deleted']}）")

    H = {"Authorization": f"Bearer {token}"}

    print("\n== 3. 重复注册应返回 DUP ==")
    r = c.post(
        f"{API}/auth/register",
        json={
            "studentNo": "2025002",
            "classId": "DEMO-01",
            "realName": "样例学生二",
        },
    )
    check("重复注册返回 1002", r.json().get("code") == 1002, r.text[:120])

    print("\n== 4. 无 token 访问受保护接口 ==")
    r = c.get(f"{API}/scores/mine")
    check("未登录返回 401", r.status_code == 401 or r.json().get("code") == 401, r.text[:120])

    print("\n== 5. 题库下发（作答前不下发答案）==")
    r = c.get(f"{API}/quiz/bank?type=tower", headers=H)
    bank = r.json()
    check("题库 code=0", bank.get("code") == 0)
    qs = bank.get("data", {}).get("questions", [])
    check("星塔题库有题", len(qs) > 0, f"实际 {len(qs)}")
    if qs:
        check("未作答的题不下发 answer", qs[0].get("answer") is None, str(qs[0].get("answer")))
        check("题目带 options", isinstance(qs[0].get("options"), list))

    print("\n== 6. NPC 题库（按周过滤）==")
    r = c.get(f"{API}/quiz/bank?type=npc&week=1", headers=H)
    npc = r.json().get("data", {})
    check("NPC 题库可下发", npc.get("code", 0) == 0 if isinstance(npc, dict) else False)
    check("NPC 题带 npcName", all(q.get("npcName") for q in npc.get("questions", [])) if npc.get("questions") else True)

    print("\n== 7. 答错一题（可重试，不锁）==")
    if qs:
        q0 = qs[0]
        wrong = 0 if q0["options"] and 0 != 0 else 0
        # 先取正确答案用于后面答对：题库未下发答案，这里从数据库口径推断用错误下标先试
        r = c.post(
            f"{API}/quiz/answer",
            json={"qId": q0["qId"], "picked": 2 if len(q0["options"]) > 2 else 0, "durationMs": 4200},
            headers=H,
        )
        ans1 = r.json()
        check("作答返回 code=0", ans1.get("code") == 0, r.text[:200])
        d1 = ans1.get("data", {})
        check("返回 correct 字段", "correct" in d1)
        check("返回 answer 与 explain", d1.get("answer") is not None and d1.get("explain") is not None)

        print("\n== 8. 答对同一题（应 firstSolved=true）==")
        right = d1.get("answer")
        r = c.post(
            f"{API}/quiz/answer",
            json={"qId": q0["qId"], "picked": right, "durationMs": 3100},
            headers=H,
        )
        d2 = r.json().get("data", {})
        check("答对后 correct=true", d2.get("correct") is True, str(d2))
        check("tries 累加为 2", d2.get("tries") == 2, f"tries={d2.get('tries')}")

        print("\n== 9. 答对后再提交应 DUP（防刷）==")
        r = c.post(
            f"{API}/quiz/answer",
            json={"qId": q0["qId"], "picked": right},
            headers=H,
        )
        check("重复作答返回 1002", r.json().get("code") == 1002, r.text[:150])

    print("\n== 10. 答题记录汇总 ==")
    r = c.get(f"{API}/quiz/records/mine", headers=H)
    rec = r.json().get("data", {})
    check("记录接口 code=0", r.json().get("code") == 0)
    check("summary 带 starsSolved", "starsSolved" in rec.get("summary", {}), str(rec.get("summary")))
    check("starsSolved >= 1", rec.get("summary", {}).get("starsSolved", 0) >= 1)

    print("\n== 11. 平时分（权重口径 30/40/30）==")
    r = c.get(f"{API}/scores/mine", headers=H)
    sc = r.json().get("data", {})
    check("成绩接口 code=0", r.json().get("code") == 0)
    check("weights 为 30/40/30",
          [sc.get("weights", {}).get(k) for k in ("star", "sign", "hw")] == [30.0, 40.0, 30.0],
          str(sc.get("weights")))
    check("star_score 已按 1/14 折算", abs(sc.get("star_score", 0) - 30 / 14) < 0.2, f"star={sc.get('star_score')}")
    check("parts 三段齐全", len(sc.get("parts", [])) == 3)
    check("总分 = 三段之和",
          abs(sc.get("total", 0) - sum(p["got"] for p in sc.get("parts", []))) < 0.05,
          f"total={sc.get('total')}")
    check("带计分口径说明（E7）", bool(sc.get("rule_text")))

    print("\n== 12. 学习进度 ==")
    r = c.get(f"{API}/progress/mine", headers=H)
    pg = r.json().get("data", {})
    check("进度接口 code=0", r.json().get("code") == 0)
    check("starTotal=14", pg.get("starTotal") == 14)
    check("progressPercent 合理", 0 <= pg.get("progressPercent", -1) <= 100)

    print("\n== 13. 作业列表（仅已发布）==")
    r = c.get(f"{API}/assignments", headers=H)
    al = r.json().get("data", {}).get("list", [])
    check("作业接口 code=0", r.json().get("code") == 0)
    check("有已发布作业", len(al) >= 1, f"实际 {len(al)}")

    print("\n== 14. 提交作业 ==")
    if al:
        a_id = al[0]["aId"]
        r = c.post(
            f"{API}/assignments/{a_id}/submit",
            json={"text": "这一周我学会了先照顾好自己的一小步。"},
            headers=H,
        )
        sub = r.json()
        check("提交成功 code=0", sub.get("code") == 0, r.text[:200])
        check("状态为 pending", sub.get("data", {}).get("status") == "pending")

        print("\n== 15. 空内容提交应被拒 ==")
        r = c.post(f"{API}/assignments/{a_id}/submit", json={"text": ""}, headers=H)
        check("空内容返回 1004", r.json().get("code") == 1004, r.text[:120])

        print("\n== 16. 我的作业状态 ==")
        r = c.get(f"{API}/assignments/mine", headers=H)
        mine = r.json().get("data", {}).get("list", [])
        hit = [m for m in mine if m["aId"] == a_id]
        check("我的作业能看到 pending 记录", bool(hit) and hit[0].get("status") == "pending", str(hit[:1]))

    print("\n== 17. 打卡 ==")
    r = c.post(f"{API}/checkins", json={"text": "今天提前十分钟出门，路上看了会儿天。"}, headers=H)
    check("打卡 code=0", r.json().get("code") == 0)
    r = c.get(f"{API}/checkins/mine", headers=H)
    check("打卡足迹可读", len(r.json().get("data", {}).get("list", [])) >= 1)

    print("\n== 18. 行为上报累计羁绊 ==")
    r = c.post(
        f"{API}/events",
        json={"type": "story", "refId": "EVT_XM1_A", "term": "01", "week": 1, "extra": {"npcId": "xiaoman"}},
        headers=H,
    )
    ev = r.json()
    check("上报 code=0", ev.get("code") == 0, r.text[:150])
    check("返回 bondDelta", "bondDelta" in ev.get("data", {}))

    print("\n== 19. 羁绊面板 ==")
    r = c.get(f"{API}/bonds/mine", headers=H)
    bd = r.json().get("data", {}).get("list", [])
    check("羁绊 8 位居民", len(bd) == 8, f"实际 {len(bd)}")
    check("带等级名", all(b.get("levelName") for b in bd))

    print("\n== 20. 越权：学生访问教师接口应 403 ==")
    r = c.post(
        f"{API}/teacher/assignments",
        json={"classId": "DEMO-01", "title": "越权测试"},
        headers=H,
    )
    check("学生发布作业被拒（403）", r.json().get("code") == 403 or r.status_code == 403, r.text[:150])

    print("\n== 21. 隐私说明内容 ==")
    r = c.get(f"{API}/profile/privacy", headers=H)
    pv = r.json().get("data", {})
    check("隐私说明带条目", len(pv.get("items", [])) >= 3)
    check("明确不做心理诊断", any("诊断" in i for i in pv.get("items", [])))

    print("\n" + "=" * 50)
    print(f"通过 {passed} 项，失败 {failed} 项")
    print("=" * 50)
    if failed:
        sys.exit(1)


if __name__ == "__main__":
    main()