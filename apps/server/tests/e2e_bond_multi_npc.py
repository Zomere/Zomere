# -*- coding: utf-8 -*-
"""多 NPC 剧情事件 → 羁绊累加 的专项验证。

背景（2026-11-25）：
    前端改 F-2 后，剧情完成会上报 extra.npcId（单值）+ extra.npcIds（数组双写）。
    后端最初只读 npcId，导致一处剧情涉及 3 位角色时只有第 1 位加到羁绊，
    另两位白传（实测 ada=2 / xiaolin=0 / azhe=0）。

本脚本锁住四件事：
    1. npcIds 数组里每一位都加羁绊
    2. 未知 NPC（如 ayou）被过滤，不在 bonds 表建孤儿行
    3. 旧写法（只传 npcId 单值）仍兼容
    4. 空串 / None / 非字符串不报错、不加分

用法： python tests/e2e_bond_multi_npc.py
前置： 后端已在 127.0.0.1:8000 运行
"""
import sys

import httpx

API = "http://127.0.0.1:8000/api"
STU_NO = sys.argv[1] if len(sys.argv) > 1 else "2025001"
LEGAL = {"ada", "xiaolin", "azhe", "xiaoman", "nanqiao", "wenshan", "xingye", "zhiyuan"}

passed = failed = 0


def chk(name: str, cond: bool, detail: str = "") -> None:
    global passed, failed
    if cond:
        passed += 1
        print(f"  [OK  ] {name}")
    else:
        failed += 1
        print(f"  [FAIL] {name}  {detail}")


def main() -> None:
    c = httpx.Client(timeout=25)

    r = c.post(f"{API}/auth/login", json={"code": f"register:DEMO-01:{STU_NO}"})
    tok = (r.json().get("data") or {}).get("token")
    if not tok:
        print(f"登录失败，无法继续：{r.text[:150]}")
        sys.exit(1)
    H = {"Authorization": f"Bearer {tok}"}

    # 干净起点：清掉该账号历史数据
    c.post(f"{API}/dev/reset/{STU_NO}")

    def bonds() -> dict:
        r = c.get(f"{API}/bonds/mine", headers=H)
        return {x["npcId"]: x["points"] for x in (r.json().get("data") or {}).get("list", [])}

    print("== 1. 多 NPC 剧情：npcIds 数组每一位都要加 ==")
    before = bonds()
    body = {
        "type": "story",
        "refId": "EVT_MULTI_01",
        "extra": {"npcId": "ada", "npcIds": ["ada", "xiaolin", "azhe"]},
    }
    r = c.post(f"{API}/events", json=body, headers=H)
    d = r.json().get("data") or {}
    chk("接口返回 code=0", r.json().get("code") == 0, r.text[:150])
    chk("回显 npcIds 为三位", d.get("npcIds") == ["ada", "xiaolin", "azhe"], str(d))
    chk("bondDelta = 2×3 = 6", d.get("bondDelta") == 6, str(d))
    after = bonds()
    for nid in ("ada", "xiaolin", "azhe"):
        chk(f"{nid} 羁绊 +2", after.get(nid, 0) - before.get(nid, 0) == 2,
            f"{before.get(nid)} → {after.get(nid)}")

    print("\n== 2. 未知 NPC 应被过滤，不建孤儿行 ==")
    r = c.post(f"{API}/events",
               json={"type": "story", "refId": "EVT_UNKNOWN", "extra": {"npcIds": ["ayou"]}},
               headers=H)
    d = r.json().get("data") or {}
    chk("ayou 被过滤，npcIds 为空", d.get("npcIds") == [], str(d))
    chk("bondDelta = 0", d.get("bondDelta") == 0, str(d))
    chk("ayou 未出现在羁绊表", "ayou" not in bonds())

    print("\n== 3. 旧写法兼容：只传 npcId 单值 ==")
    before = bonds()
    r = c.post(f"{API}/events",
               json={"type": "dialogue", "refId": "npc_x", "extra": {"npcId": "xiaoman"}},
               headers=H)
    d = r.json().get("data") or {}
    chk("npcIds 为 [xiaoman]", d.get("npcIds") == ["xiaoman"], str(d))
    chk("xiaoman 羁绊 +1", bonds().get("xiaoman", 0) - before.get("xiaoman", 0) == 1)

    print("\n== 4. 脏输入不报错、不加分 ==")
    before = bonds()
    cases = [
        ("空串", {"npcId": ""}),
        ("None", {"npcId": None}),
        ("未知混合", {"npcIds": ["ayou", "xyz", "", None, 123]}),
        ("非数组非法类型", {"npcIds": 12345}),
        ("extra 为空", {}),
    ]
    for label, extra in cases:
        r = c.post(f"{API}/events",
                   json={"type": "quiz", "refId": "EVT_DIRTY", "extra": extra},
                   headers=H)
        d = r.json().get("data") or {}
        chk(f"{label}：code=0 且 bondDelta=0",
            r.json().get("code") == 0 and d.get("bondDelta") == 0, r.text[:130])
    chk("脏输入后羁绊值未变", bonds() == before)

    print("\n== 5. 去重：同一 NPC 重复出现只加一次 ==")
    before = bonds()
    r = c.post(f"{API}/events",
               json={"type": "story", "refId": "EVT_DUP",
                     "extra": {"npcIds": ["ada", "ada", "ada"]}},
               headers=H)
    d = r.json().get("data") or {}
    chk("去重后 npcIds=[ada]", d.get("npcIds") == ["ada"], str(d))
    chk("ada 只加 2（非 6）", bonds().get("ada", 0) - before.get("ada", 0) == 2)

    print("\n== 6. 全表无孤儿行 ==")
    all_ids = set(bonds().keys())
    orphan = all_ids - LEGAL
    chk("羁绊表只含 8 位合法 NPC", not orphan, f"多出：{orphan}")

    # 收尾清理
    c.post(f"{API}/dev/reset/{STU_NO}")

    print("\n" + "=" * 50)
    print(f"通过 {passed} 项，失败 {failed} 项")
    print("=" * 50)
    if failed:
        sys.exit(1)


if __name__ == "__main__":
    main()