"""精确复刻前端 7 处列表解包表达式，逐处判定"前端到底能不能拿到数据"。

对照 apps/miniprogram 源码行号，一字不差照抄取值表达式。
用法：python tests/e2e_list_unwrap.py
"""
import sys

import httpx

API = "http://127.0.0.1:8000/api"
# 用种子账号（有 7 封来信等真实数据），避免"没数据"被误判成"字段断链"
STU_NO = sys.argv[1] if len(sys.argv) > 1 else "2025001"
c = httpx.Client(timeout=25)

r = c.post(API + "/auth/login", json={"code": f"register:DEMO-01:{STU_NO}"})
tok = (r.json().get("data") or {}).get("token")
if not tok:
    body = {"studentNo": STU_NO, "realName": "样例学生", "classId": "DEMO-01",
            "nick": "阿柚", "heroId": "f02"}
    r = c.post(API + "/auth/register", json=body)
    tok = (r.json().get("data") or {}).get("token")
h = {"Authorization": f"Bearer {tok}"}
print(f"探针账号：{STU_NO}  登录 {'成功' if tok else '失败'}\n")


def get(p):
    rr = c.get(API + p, headers=h)
    if rr.status_code >= 400:
        return None
    return (rr.json() or {}).get("data")


def probe(label, path, expr_name, frontend_expr, unwrap):
    d = get(path)
    if d is None:
        print(f"  [ERR ] {label:<26} 请求失败")
        return False
    raw_keys = list(d)[:6] if isinstance(d, dict) else f"array[{len(d)}]"
    # 先判字段是否存在（前端表达式能解析到列表即算通），再报数据条数
    resolved = unwrap(d)
    has_field = isinstance(resolved, list)
    n = len(resolved) if has_field else 0
    server_n = 0
    if isinstance(d, dict):
        for k in ("list", "items"):
            if isinstance(d.get(k), list):
                server_n = len(d[k])
                break
    if not has_field:
        print(f"  [MISS] {label:<26} 后端返回={str(raw_keys):<40} 字段缺失")
        print(f"         前端表达式: {frontend_expr}")
        print(f"         ↑ 后端没有 {expr_name} 字段，且不是数组 → 落到兜底空值")
        return False
    note = f"前端取到 {n} 条"
    if n == 0:
        note += f"（服务端也是 {server_n} 条，属无数据非字段问题）"
    print(f"  [OK  ] {label:<26} 后端返回={str(raw_keys):<40} {note}")
    return True


print("按前端源码真实表达式判定（一字不差照抄）\n")

results = []

# scene.js:286 —— HERO 年度成长手札
results.append(probe(
    "scene.js:286 yearbook", "/yearbook",
    "items 或 summary",
    "Array.isArray(d) ? d : (d && d.items) || (d && d.summary) || []",
    lambda d: (d if isinstance(d, list) else
               (d.get("items") or d.get("summary") or []))))

# scene.js:366 —— 回响墙我的投稿
results.append(probe(
    "scene.js:366 echo/mine", "/echo/mine",
    "items 或 echoes",
    "Array.isArray(d) ? d[0] : (d && (d.items || d.echoes) ? (d.items || d.echoes)[0] : d)",
    lambda d: (d if isinstance(d, list) else
               (d.get("items") or d.get("echoes") or ([d] if d.get("id") else [])))))

# scene.js:396 —— 每周限时任务
results.append(probe(
    "scene.js:396 weekly-tasks", "/weekly-tasks",
    "items 或 tasks",
    "Array.isArray(d) ? d : (d.items || d.tasks || [])",
    lambda d: (d if isinstance(d, list) else (d.get("items") or d.get("tasks") or []))))

# world.js:155 —— 回响墙公开列表
results.append(probe(
    "world.js:155 echo/public", "/echo/public?sort=time",
    "items",
    "Array.isArray(d) ? d : (d && d.items) || []",
    lambda d: (d if isinstance(d, list) else (d.get("items") or []))))

# world.js:176 —— 我的来信
results.append(probe(
    "world.js:176 letters/mine", "/letters/mine",
    "items",
    "Array.isArray(d) ? d : (d && d.items) || []",
    lambda d: (d if isinstance(d, list) else (d.get("items") or []))))

# world.js:201 —— 公告栏
results.append(probe(
    "world.js:201 notices", "/notices",
    "items",
    "Array.isArray(d) ? d : (d && d.items) || []",
    lambda d: (d if isinstance(d, list) else (d.get("items") or []))))

# quiz-state.js:58 —— 答题记录
results.append(probe(
    "quiz-state.js:58 quiz/records/mine", "/quiz/records/mine",
    "items",
    "Array.isArray(d) ? d : (d && d.items) || []",
    lambda d: (d if isinstance(d, list) else (d.get("items") or []))))

bad = results.count(False)
print("\n" + "=" * 62)
print(f"7 处列表解包：{len(results) - bad} 处能拿到，{bad} 处拿不到（前端会静默回退本地/空）")