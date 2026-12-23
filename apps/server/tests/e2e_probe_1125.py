"""按前端真实调用方式，验证 11-25 新接入链路的字段能否被读到。

只读验证，不改前端、不改后端。判定标准：前端那行代码能不能拿到值。
用法：python tests/e2e_probe_1125.py
"""
import sys

import httpx

BASE = "http://127.0.0.1:8000"
API = BASE + "/api"

ok = 0
bad = 0
issues = []


def chk(name, cond, detail=""):
    global ok, bad
    if cond:
        ok += 1
        print(f"  [OK]   {name}")
    else:
        bad += 1
        issues.append((name, detail))
        print(f"  [MISS] {name}  {detail}")


c = httpx.Client(timeout=25)

body = {
    "studentNo": "2025999",
    "realName": "探针学生",
    "classId": "DEMO-01",
    "nick": "探针",
    "heroId": "f01",
}
tok = None
r = c.post(API + "/auth/register", json=body)
d = r.json()
data = d.get("data") or {}
tok = data.get("token")
if not tok:
    # 已注册（1002）或名册外 → 走前端同款 code 登录
    r2 = c.post(API + "/auth/login", json={"code": "register:DEMO-01:2025999"})
    d2 = r2.json()
    tok = (d2.get("data") or {}).get("token")
    if not tok:
        print(f"登录失败: {d2.get('code')} {d2.get('msg')}")
h = {"Authorization": f"Bearer {tok}"}
print(f"登录 {'成功' if tok else '失败'}\n")


def G(p, **kw):
    return c.get(API + p, headers=h, **kw)


def P(p, js=None):
    return c.post(API + p, json=js, headers=h)


def U(p, js=None):
    return c.put(API + p, json=js, headers=h)


print("== 1. F-3 心绪湖情绪上报 POST /xuhu/moods {moodKey} ==")
r = P("/xuhu/moods", {"moodKey": "sunny"})
chk("moods 接受 moodKey（前端传参名）", r.status_code < 400, f"status={r.status_code} {r.text[:120]}")
if r.status_code < 400:
    dd = r.json().get("data") or r.json()
    chk("moods 返回今日情绪可读", bool(dd.get("moodKey") or dd.get("mood_key") or dd.get("mood")), f"keys={list(dd)[:8]}")

print("\n== 2. F-2 微行动打卡 POST /checkins {text} ==")
r = P("/checkins", {"text": "探针打卡"})
chk("checkins 提交成功", r.status_code < 400, f"status={r.status_code} {r.text[:120]}")
r = G("/checkins/mine")
chk("checkins/mine 可读", r.status_code < 400, f"status={r.status_code}")

print("\n== 3. F-3 正念 POST /mindful {seconds, note} ==")
r = P("/mindful", {"seconds": 60, "note": "探针呼吸"})
chk("mindful 提交成功", r.status_code < 400, f"status={r.status_code} {r.text[:120]}")

print("\n== 4. F-4 回响墙投稿 POST /echo {text} → 前端读 d2.id / d2.echo.id ==")
r = P("/echo", {"text": "探针投稿内容"})
chk("echo 投稿成功", r.status_code < 400, f"status={r.status_code} {r.text[:120]}")
echo_id = None
if r.status_code < 400:
    dd = r.json().get("data") or r.json()
    echo_id = dd.get("id") or (dd.get("echo") or {}).get("id")
    chk("★ 前端 d2.id || d2.echo.id 能拿到 id", bool(echo_id), f"顶层 keys={list(dd)[:10]}")
    chk("★ 前端读 d2.status", "status" in dd, f"keys={list(dd)[:10]}")
    chk("★ 前端读 d2.statusLabel", "statusLabel" in dd or "status_label" in dd, f"keys={list(dd)[:10]}")

print("\n== 5. F-4 GET /echo/mine → 前端读数组 或 d.items / d.echoes ==")
r = G("/echo/mine")
chk("echo/mine 可读", r.status_code < 400, f"status={r.status_code} {r.text[:120]}")
if r.status_code < 400:
    dd = r.json().get("data") or r.json()
    is_list = isinstance(dd, list)
    has_items = isinstance(dd, dict) and (dd.get("items") or dd.get("echoes"))
    chk("★ 前端能取到第一条（数组或 items/echoes）", is_list or bool(has_items),
        f"type={type(dd).__name__} keys={list(dd)[:10] if isinstance(dd, dict) else 'list'}")

print("\n== 6. F-4 apply / withdraw ==")
if echo_id:
    r = P(f"/echo/{echo_id}/apply")
    chk("echo apply 成功", r.status_code < 400, f"status={r.status_code} {r.text[:120]}")
    r = P(f"/echo/{echo_id}/withdraw")
    chk("echo withdraw 成功", r.status_code < 400, f"status={r.status_code} {r.text[:120]}")

print("\n== 7. 回响墙公开列表 GET /echo/public?sort=time ==")
r = G("/echo/public?sort=time")
chk("echo/public 可读", r.status_code < 400, f"status={r.status_code}")

print("\n== 8. F-7 周任务 GET /weekly-tasks → 前端读 d.items || d.tasks ==")
r = G("/weekly-tasks")
chk("weekly-tasks 可读", r.status_code < 400, f"status={r.status_code} {r.text[:120]}")
if r.status_code < 400:
    dd = r.json().get("data") or r.json()
    # 前端表达式能解析出数组即算通（空数组属无数据，不是字段问题）
    is_list = isinstance(dd, list)
    items = dd if is_list else (dd.get("items") if isinstance(dd, dict) else None)
    chk("★ 前端能解析出任务数组（d.items 可迭代）", isinstance(items, list),
        f"type={type(dd).__name__} keys={list(dd)[:10] if isinstance(dd, dict) else 'list'}")
    if isinstance(items, list):
        print(f"         （当前服务端 {len(items)} 条，weekly_tasks 表未填数据属正常）")

print("\n== 9. F-5 读信 GET /letters/mine 与 PUT /letters/{id} {read:true} ==")
r = G("/letters/mine")
chk("letters/mine 可读", r.status_code < 400, f"status={r.status_code}")
if r.status_code < 400:
    dd = r.json().get("data") or r.json()
    lst = dd if isinstance(dd, list) else (dd.get("items") or [])
    chk("★ 前端 d.items 能解析出数组", isinstance(lst, list), f"type={type(dd).__name__}")
    print(f"         （当前 {len(lst)} 封）")
    if lst:
        lid = lst[0].get("id") or lst[0].get("letterId") or lst[0].get("letter_id")
        r2 = G(f"/letters/{lid}")
        chk("letters 详情可读", r2.status_code < 400, f"status={r2.status_code}")
        r3 = U(f"/letters/{lid}", {"read": True})
        chk("★ letters PUT {read:true} 被接受", r3.status_code < 400, f"status={r3.status_code} {r3.text[:120]}")

print("\n== 10. F-6 答题记录 GET /quiz/records/mine ==")
r = G("/quiz/records/mine")
chk("quiz/records/mine 可读", r.status_code < 400, f"status={r.status_code} {r.text[:120]}")

print("\n== 11. 自评目标 PUT /profile/goal {text, selfScore, savedAt} ==")
r = U("/profile/goal", {"text": "探针目标", "selfScore": 7, "savedAt": "2026-11-25"})
chk("profile/goal 接受 selfScore/savedAt", r.status_code < 400, f"status={r.status_code} {r.text[:150]}")

print("\n== 12. 时间胶囊 POST /capsule {text, savedAt} ==")
r = P("/capsule", {"text": "探针胶囊", "savedAt": "2026-11-25"})
chk("capsule 接受 savedAt", r.status_code < 400, f"status={r.status_code} {r.text[:150]}")

print("\n== 13. 节气卡（今天后端新改的重渲染逻辑）==")
r = G("/solar-terms/today")
chk("solar-terms/today 可读", r.status_code < 400, f"status={r.status_code}")
if r.status_code < 400:
    dd = r.json().get("data") or r.json()
    chk("返回 cardImageUrl", "cardImageUrl" in dd or "card_image_url" in dd, f"keys={list(dd)[:10]}")

print("\n" + "=" * 50)
print(f"通过 {ok} 项，缺失 {bad} 项")
if issues:
    print("\n需要处理：")
    for n, dt in issues:
        print(f"  - {n}  {dt}")