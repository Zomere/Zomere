"""前端契约兼容性验证。

逐条模拟 `apps/miniprogram` 里的真实调用方式（参数名、读取字段），
确认后端返回的字段前端能真正读到。不修改前端任何代码。

用法：python tests/e2e_frontend_contract.py [base_url]
"""
import io
import sys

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
    c = httpx.Client(timeout=25)

    # ── 按前端登录页的存档结构注册/登录 ──
    body = {
        "studentNo": "2025001",
        "realName": "样例学生二",
        "classId": "DEMO-01",
        "nick": "阿柚",
        "heroId": "f02",
    }
    r = c.post(f"{API}/auth/register", json=body)
    res = r.json()
    if res.get("code") == 1002:
        # 前端就是这样回退登录的：code = 'register:班级:学号'
        stable = f"register:{body['classId']}:{body['studentNo']}"
        res = c.post(f"{API}/auth/login", json={"code": stable}).json()
    token = res.get("data", {}).get("token")
    if not token:
        print("拿不到 token：", res)
        return
    H = {"Authorization": f"Bearer {token}"}
    c.post(f"{API}/dev/reset/2025001?class_id=DEMO-01")

    print("== 1. 题库下发（quiz-bank.js 读 d.questions / d.open）==")
    r = c.get(f"{API}/quiz/bank?type=tower", headers=H)
    d = r.json().get("data", {})
    check("d.questions 是数组", isinstance(d.get("questions"), list), str(type(d.get("questions"))))
    check("d.open 存在", "open" in d)
    qs = d.get("questions", [])
    check("题目有 id 字段（前端读 quizItem.id）",
          bool(qs) and ("qId" in qs[0] or "id" in qs[0]), str(qs[0].keys()) if qs else "无题")

    print("\n== 2. 答题上报（tower.js 传 questionId + term + correct）==")
    if qs:
        q = qs[0]
        qid = q.get("qId") or q.get("id")
        # 前端就是这样传的：questionId（不是 qId），还带了 correct
        r = c.post(
            f"{API}/quiz/answer",
            json={"questionId": qid, "picked": 0, "term": q.get("term"), "correct": True},
            headers=H,
        )
        ans = r.json()
        check("用 questionId 能提交（不再报缺 qId）", ans.get("code") in (0, 1002), r.text[:160])
        if ans.get("code") == 0:
            ad = ans.get("data", {})
            check("返回 correct（服务端判分）", "correct" in ad)
            check("服务端忽略前端传的 correct",
                  # 前端传了 True，若下标 0 不是答案，服务端应返回 False
                  ad.get("correct") == (ad.get("answer") == 0), str(ad))

    print("\n== 3. 学习进度（world.js 读 story_percent / task_percent / assignment_percent）==")
    r = c.get(f"{API}/progress/mine", headers=H)
    pd = r.json().get("data", {})
    check("story_percent 存在", pd.get("story_percent") is not None, str(list(pd.keys()))[:120])
    check("task_percent 存在", pd.get("task_percent") is not None)
    check("assignment_percent 存在", pd.get("assignment_percent") is not None)
    check("story_percent 是数字", isinstance(pd.get("story_percent"), (int, float)))
    check("同时保留规范字段 storyRatio", pd.get("storyRatio") is not None)

    print("\n== 4. 作业列表（assignments.js 读 a.id / a.due）==")
    r = c.get(f"{API}/assignments", headers=H)
    al = r.json().get("data", {}).get("list", [])
    check("作业列表非空", len(al) > 0, f"实际 {len(al)}")
    if al:
        a0 = al[0]
        check("a.id 存在", a0.get("id") is not None, str(a0.keys())[:140])
        check("a.due 存在", "due" in a0)
        check("保留规范字段 aId", a0.get("aId") is not None)

    print("\n== 5. 我的作业（读 m.assignment_id / m.image_urls）==")
    r = c.get(f"{API}/assignments/mine", headers=H)
    mine = r.json().get("data", {}).get("list", [])
    check("我的作业非空", len(mine) > 0)
    if mine:
        m0 = mine[0]
        check("m.assignment_id 存在", m0.get("assignment_id") is not None, str(m0.keys())[:140])
        check("m.image_urls 存在", "image_urls" in m0)
        check("m.status 存在", m0.get("status") is not None)

    print("\n== 6. 作业提交（传 text + imageUrls）==")
    if al:
        aid = al[0].get("id") or al[0].get("aId")
        r = c.post(
            f"{API}/assignments/{aid}/submit",
            json={"text": "契约验证提交", "imageUrls": []},
            headers=H,
        )
        check("提交成功", r.json().get("code") in (0, 1002), r.text[:150])

    print("\n== 7. 图片上传（assignments.js 传 filename + scene，不传 contentType）==")
    r = c.post(
        f"{API}/upload/presign",
        json={"filename": "hw_test_123.jpg", "scene": "assignment"},
        headers=H,
    )
    up = r.json()
    check("不传 contentType 也能取到地址", up.get("code") == 0, r.text[:180])
    if up.get("code") == 0:
        ud = up.get("data", {})
        check("返回 uploadUrl", bool(ud.get("uploadUrl")))
        check("回显 scene", ud.get("scene") == "assignment")
        # ★ 前端 assignments.js 读的是蛇形三个字段，且直接把 upload_url 交给 wx.uploadFile
        check("含 upload_url（前端读取）", bool(ud.get("upload_url")), str(list(ud.keys()))[:160])
        check("含 file_url（前端读取）", bool(ud.get("file_url")))
        check("含 file_key（前端读取）", bool(ud.get("file_key")))
        check("upload_url 是绝对地址（wx.uploadFile 要求）",
              str(ud.get("upload_url", "")).startswith("http"), str(ud.get("upload_url"))[:80])
        check("file_url 是绝对地址（<image> 要求）",
              str(ud.get("file_url", "")).startswith("http"), str(ud.get("file_url"))[:80])

        # 真的按前端流程走一遍：POST 到 upload_url → 拿到 file_url → 能访问
        upload_url = ud.get("upload_url")
        key = ud.get("key")
        if upload_url and key:
            png = (
                b"\x89PNG\r\n\x1a\n\x00\x00\x00\rIHDR\x00\x00\x00\x01\x00\x00\x00\x01"
                b"\x08\x06\x00\x00\x00\x1f\x15\xc4\x89\x00\x00\x00\nIDATx\x9cc\x00"
                b"\x01\x00\x00\x05\x00\x01\r\n-\xb4\x00\x00\x00\x00IEND\xaeB`\x82"
            )
            rr = c.post(
                upload_url,
                files={"file": ("hw.png", io.BytesIO(png), "image/png")},
                headers=H,
            )
            okup = rr.json()
            check("按前端流程上传成功", okup.get("code") == 0, rr.text[:160])
            if okup.get("code") == 0:
                # 前端拿的是 presign 返回的 file_url 去提交业务接口
                g = c.get(str(ud.get("file_url")))
                check("file_url 可直接访问（200）", g.status_code == 200, f"status={g.status_code}")

    print("\n== 8. 徽章墙（scene.js 读 d.badges[]，元素读 name/desc/got）==")
    r = c.get(f"{API}/badges/mine", headers=H)
    bd = r.json().get("data", {})
    check("d.badges 是数组", isinstance(bd.get("badges"), list), str(type(bd.get("badges"))))
    rows = bd.get("badges") or []
    check("徽章非空", len(rows) > 0)
    if rows:
        b0 = rows[0]
        check("元素含 name", b0.get("name") is not None, str(b0.keys()))
        check("元素含 desc", "desc" in b0)
        check("元素含 got", "got" in b0)

    print("\n== 9. 羁绊（bond.js 读 r.value 或 r.bond，匹配 r.npcId）==")
    r = c.get(f"{API}/bonds/mine", headers=H)
    bo = r.json().get("data", {})
    rows = bo.get("bonds") or bo.get("list") or []
    check("羁绊非空", len(rows) > 0)
    if rows:
        b0 = rows[0]
        check("r.npcId 存在", b0.get("npcId") is not None, str(b0.keys()))
        check("r.value 或 r.bond 存在",
              b0.get("value") is not None or b0.get("bond") is not None, str(b0))

    print("\n== 10. 一年之约（传 text + selfScore + savedAt）==")
    r = c.put(
        f"{API}/profile/goal",
        json={"text": "今年想学会拒绝。", "selfScore": 6, "savedAt": "2026-11-24"},
        headers=H,
    )
    g = r.json()
    check("前端字段形态可写入", g.get("code") == 0, r.text[:180])
    r = c.get(f"{API}/profile/goal", headers=H)
    gd = r.json().get("data", {})
    check("回读 text", gd.get("text") == "今年想学会拒绝。", str(gd.get("text")))
    check("回读 selfScore", gd.get("selfScore") == 6, str(gd.get("selfScore")))
    check("自评已追加为节点", len(gd.get("selfEvalNodes") or []) >= 1)

    print("\n== 11. 时间胶囊（传 text + savedAt）==")
    r = c.post(f"{API}/capsule", json={"text": "封存给一年后的自己", "savedAt": "2026-11-24"}, headers=H)
    cap = r.json()
    check("savedAt 形态可写入", cap.get("code") == 0, r.text[:150])
    if cap.get("code") == 0:
        check("返回 savedAt", cap.get("data", {}).get("savedAt") is not None)
    r = c.get(f"{API}/capsule", headers=H)
    lst = r.json().get("data", {}).get("list", [])
    check("胶囊列表可读", len(lst) >= 1)

    print("\n== 12. 公告（world.js 读 id/title/body/at）==")
    r = c.get(f"{API}/notices", headers=H)
    nd = r.json().get("data", {})
    rows = nd.get("list") if isinstance(nd, dict) else nd
    check("公告列表可读", isinstance(rows, list) and len(rows) > 0, str(nd)[:120])
    if rows:
        n0 = rows[0]
        check("含 title", bool(n0.get("title")))
        check("含 body 或 content", bool(n0.get("body") or n0.get("content")), str(n0))
        check("含 at 或 created_at 或 date",
              any(k in n0 for k in ("at", "created_at", "date")), str(n0.keys()))

    print("\n== 13. 来信（world.js:176 严格读 d.items，不回退 list）==")
    c.post(f"{API}/letters/grant", headers=H)
    r = c.get(f"{API}/letters/mine", headers=H)
    ld = r.json().get("data", {})
    # ★ 这里必须与前端源码一字不差：world.js 写的是 `d.items`，
    # 不能写成 `items or list`——那样测试比前端宽容一格，字段断了也全绿。
    rows = ld.get("items") if isinstance(ld, dict) else None
    check("★ d.items 可直接取到数组（前端表达式原样）", isinstance(rows, list), str(list(ld))[:120])
    check("来信可读", bool(rows), str(ld)[:120])
    if rows:
        check("元素含 npcId 或 npc_id",
              rows[0].get("npcId") is not None or rows[0].get("npc_id") is not None,
              str(rows[0].keys()))

    print("\n== 14. 成绩（score.js 读 d.total 与 d.parts）==")
    r = c.get(f"{API}/scores/mine", headers=H)
    sd = r.json().get("data", {})
    check("d.total 存在", sd.get("total") is not None)
    check("d.parts 是数组", isinstance(sd.get("parts"), list))
    if sd.get("parts"):
        p0 = sd["parts"][0]
        check("part 含 got 与 ratio", "got" in p0 and "ratio" in p0, str(p0.keys()))

    print("\n== 15. 年度手札（读 d.stats / d.summary）==")
    r = c.get(f"{API}/yearbook", headers=H)
    yd = r.json().get("data", {})
    check("d.stats 存在", isinstance(yd.get("stats"), dict))
    check("d.summary 是数组", isinstance(yd.get("summary"), list))

    print("\n== 16. 节气卡（读 data.cardImageUrl 与 data.term）==")
    r = c.get(f"{API}/solar-terms/today", headers=H)
    td = r.json().get("data", {})
    check("返回 cardImageUrl 字段", "cardImageUrl" in td, str(td.keys())[:110])
    check("返回 term 对象", isinstance(td.get("term"), dict))

    print("\n" + "=" * 54)
    print(f"通过 {passed} 项，失败 {failed} 项")
    print("=" * 54)
    if failed:
        sys.exit(1)


if __name__ == "__main__":
    main()