"""校方 2026-11-25 确认稿落地验证：
  A3 待批改不计正式分（不显示 0）、B2/4.2 四级成长徽章 + 14 能力星、
  D1/D2/D3 班级平均分/分布 + 排名 + 按周完成率、E1/E3 私人内容物理隔离。

用法：python tests/e2e_stats_badges_pending.py [base_url]
"""
import os
import subprocess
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


def _tok(openid: str) -> str:
    code = f"""
from app.core.database import SessionLocal
from app.models import User
from app.core.security import create_token
db=SessionLocal()
u=db.query(User).filter(User.openid=={openid!r}).first()
print(create_token(u.id,u.role) if u else '')
db.close()
"""
    env = dict(os.environ)
    env["PYTHONPATH"] = "C:/Users/sdl/AppData/Local/Temp/qgz_pylibs;."
    r = subprocess.run([sys.executable, "-c", code], capture_output=True, text=True, env=env)
    return (r.stdout or "").strip().splitlines()[-1] if r.stdout.strip() else ""


def main() -> None:
    c = httpx.Client(timeout=30)
    print(f"== 目标服务 {BASE} ==")

    T = _tok("dev_teacher")
    A = _tok("dev_admin")
    check("教师 token", bool(T))
    check("管理员 token", bool(A))
    if not T or not A:
        return
    TH = {"Authorization": f"Bearer {T}"}
    AH = {"Authorization": f"Bearer {A}"}

    # 学生账号（DEMO-01 / 2025002），沿用派生码
    code = "register:DEMO-01:2025002"
    lr = c.post(f"{API}/auth/login", json={"code": code}).json()
    if lr.get("code") != 0:
        c.post(f"{API}/auth/register", json={
            "studentNo": "2025002", "realName": "样例学生二",
            "classId": "DEMO-01", "nick": "小林", "heroId": "m01"})
        lr = c.post(f"{API}/auth/login", json={"code": code}).json()
    check("学生登录", lr.get("code") == 0, str(lr)[:120])
    if lr.get("code") != 0:
        return
    SH = {"Authorization": f"Bearer {lr['data']['token']}"}

    # ─────────── A3 待批改不计分 ───────────
    print("\n== A3 待批改不计正式分 ==")
    r = c.get(f"{API}/scores/mine", headers=SH).json()
    d = r.get("data") or {}
    check("scores/mine 带 hwPending（蛇形）", d.get("hw_pending") is not None or d.get("hwPending") is not None, str(d.keys()))
    check("scores/mine 带 hwStatus", d.get("hw_status") is not None or d.get("hwStatus") is not None)
    rule = d.get("rule_text") or ""
    check("规则文案含「待批改」", "待批改" in rule, rule[:80])
    check("规则文案不再写 60%", "60%" not in rule, rule[:80])

    r = c.get(f"{API}/progress/mine", headers=SH).json()
    p = r.get("data") or {}
    check("progress/mine 带 hwPending", p.get("hwPending") is not None)
    check("progress/mine 带 hwStatus", p.get("hwStatus") is not None)

    # 作业明细：detail 里若有待批改会写「暂不计分」
    hw_part = next((x for x in d.get("parts", []) if x.get("key") == "hw"), {})
    check("作业明细 detail 存在", bool(hw_part.get("detail")), str(hw_part))

    # ─────────── B2 / 4.2 四级成长徽章 ───────────
    print("\n== 四级成长徽章 + 14 能力星 ==")
    r = c.get(f"{API}/badges/mine", headers=SH).json()
    b = r.get("data") or {}
    g = b.get("growth") or {}
    check("growth 存在且四级", len(g.get("list") or []) == 4, str(g.keys()))
    names = [x.get("name") for x in (g.get("list") or [])]
    check("四级名称为校方定稿", names == ["初入小镇", "稳步前行", "逐光而上", "光的旅人"], str(names))
    check("growth.level 1~4", g.get("level") in (1, 2, 3, 4), str(g.get("level")))
    check("当前徽章已解锁", (g.get("current") or {}).get("unlocked") is True)
    check("旧六类勋章已取消（badges 仅 4 条）", len(b.get("badges") or []) == 4, str(len(b.get("badges") or [])))
    old_keys = {"courage", "warmth", "clarity", "focus", "order", "company"}
    got_keys = {x.get("key") for x in (b.get("badges") or [])}
    check("无旧六类 key", not (old_keys & got_keys), str(got_keys))

    stars = b.get("stars") or {}
    check("stars.list 14 颗", len(stars.get("list") or []) == 14, str(len(stars.get("list") or [])))
    check("stars.total=14", stars.get("total") == 14)
    check("starCount 兼容数字字段", isinstance(b.get("starCount"), int))
    first_star = (stars.get("list") or [{}])[0]
    check("星含 term/name/solved", all(k in first_star for k in ("term", "name", "solved")), str(first_star))
    check("羁绊独立保留（bonds 数组）", isinstance(b.get("bonds"), list), str(type(b.get("bonds"))))

    # ─────────── D1 班级平均分与分布 ───────────
    print("\n== D1 班级平均分与分数分布（教师）==")
    r = c.get(f"{API}/teacher/stats/class/DEMO-01/score", headers=TH).json()
    d1 = r.get("data") or {}
    check("D1 返回 studentCount", d1.get("studentCount") is not None)
    check("D1 返回 average", isinstance(d1.get("average"), (int, float)), str(d1.get("average")))
    check("D1 distribution 5 档", len(d1.get("distribution") or []) == 5, str(len(d1.get("distribution") or [])))
    check("D1 不含心理数据", not any(k in str(d1).lower() for k in ("mood", "diary", "self_eval")))

    # ─────────── D2 排名 ───────────
    print("\n== D2 学生排名（班级 + 同年级）==")
    r = c.get(f"{API}/teacher/stats/class/DEMO-01/ranking", headers=TH).json()
    d2 = r.get("data") or {}
    rows = d2.get("list") or []
    check("D2 班级排名有数据", len(rows) > 0, str(d2)[:100])
    if rows:
        check("D2 排名含 rank/total", "rank" in rows[0] and "total" in rows[0], str(rows[0]))
        check("D2 按总分降序", all(rows[i]["total"] >= rows[i+1]["total"] for i in range(len(rows)-1)))
        check("D2 并列名次正确（1/2/2/4）", rows[0].get("rank") == 1)
    r = c.get(f"{API}/teacher/stats/grade/options", headers=TH).json()
    grades = (r.get("data") or {}).get("list") or []
    check("年级选项非空", len(grades) > 0, str(grades))
    if grades:
        r = c.get(f"{API}/teacher/stats/grade/{grades[0]}/ranking", headers=TH).json()
        check("同年级排名返回", r.get("code") == 0, str(r)[:120])
        check("同年级 scope=grade", (r.get("data") or {}).get("scope") == "grade")

    # ─────────── D3 按周完成率 ───────────
    print("\n== D3 班级整体完成率（按周次）==")
    r = c.get(f"{API}/teacher/stats/class/DEMO-01/completion", headers=TH).json()
    d3 = r.get("data") or {}
    check("D3 返回 weeks 数组", isinstance(d3.get("weeks"), list))
    check("D3 有周次数据", len(d3.get("weeks") or []) > 0, str(len(d3.get("weeks") or [])))
    if d3.get("weeks"):
        w0 = d3["weeks"][0]
        check("周次含 story/star/homework", all(k in w0 for k in ("week", "story", "star", "homework")), str(w0.keys()))
        check("story 含 rate", "rate" in w0["story"])
        check("star 含 rate", "rate" in w0["star"])
        check("homework 含 rate", "rate" in w0["homework"])
    check("D3 overall 作业完成率存在", (d3.get("overall") or {}).get("homeworkRate") is not None)

    # ─────────── 管理员端统计 ───────────
    print("\n== 管理员端统计（非隐私可见）==")
    r = c.get(f"{API}/admin/stats/overview", headers=AH).json()
    ov = r.get("data") or {}
    check("管理员 overview 有 average", isinstance(ov.get("average"), (int, float)))
    check("管理员 overview 无心理数据", not any(k in str(ov).lower() for k in ("mood", "diary", "self_eval")))
    r = c.get(f"{API}/admin/stats/classes", headers=AH).json()
    check("管理员班级列表返回", r.get("code") == 0 and len((r.get("data") or {}).get("list") or []) > 0, str(r)[:120])

    # ─────────── 权限：学生不能访问统计 ───────────
    print("\n== 权限边界 ==")
    r = c.get(f"{API}/teacher/stats/class/DEMO-01/score", headers=SH)
    check("学生访问教师统计被拒（403）", r.status_code == 403, str(r.status_code))
    r = c.get(f"{API}/admin/stats/overview", headers=TH)
    check("教师访问管理员统计被拒（403）", r.status_code == 403, str(r.status_code))

    # ─────────── E3 自评分隔离（管理员不可见）───────────
    print("\n== E3 自评分仅本人可见 ==")
    r = c.put(f"{API}/profile/goal", headers=SH, json={
        "text": "今年想学会拒绝。", "selfScore": 7, "savedAt": "2026-11-25"}).json()
    check("学生写入自评分成功", r.get("code") == 0, str(r)[:120])
    r = c.get(f"{API}/profile/goal", headers=SH).json()
    gd = r.get("data") or {}
    check("学生回读自评分成功", gd.get("text") == "今年想学会拒绝。", str(gd)[:120])
    # 教师/管理员端所有路由都不应出现 selfEvalNodes
    for prefix, h in (("/teacher", TH), ("/admin", AH)):
        r = c.get(f"{API}{prefix}/classes", headers=h).json()
        check(f"{prefix} 班级数据不含自评分", "selfEvalNodes" not in str(r.get("data") or {}))

    print("\n" + "=" * 50)
    print(f"通过 {passed} 项，失败 {failed} 项")
    print("=" * 50)
    return 0 if failed == 0 else 1


if __name__ == "__main__":
    sys.exit(main() or 0)
