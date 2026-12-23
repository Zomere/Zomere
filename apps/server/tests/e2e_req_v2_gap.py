"""需求单 V2.0 补齐项验证：教师管理 N 类 / 批改评分 M 类 / 筛选导出 H·J 类。

用法：python tests/e2e_req_v2_gap.py [base_url]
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

    print("== 准备 ==")
    t = _tok("dev_teacher")
    a = _tok("dev_admin")
    check("教师 token", bool(t))
    check("管理员 token", bool(a))
    if not t or not a:
        return
    TH = {"Authorization": f"Bearer {t}"}
    AH = {"Authorization": f"Bearer {a}"}

    r = c.post(f"{API}/auth/register", json={
        "studentNo": "2025001", "realName": "样例学生",
        "classId": "DEMO-01", "nick": "小林", "heroId": "m01"})
    res = r.json()
    if res.get("code") == 1002:
        res = c.post(f"{API}/auth/login", json={"code": "register:DEMO-01:2025001"}).json()
    st = res.get("data", {}).get("token")
    SH = {"Authorization": f"Bearer {st}"} if st else {}

    print("\n== 一、N 类：教师管理 ==")
    r = c.get(f"{API}/admin/teachers", headers=AH)
    d = r.json()
    check("教师列表可读（N9）", d.get("code") == 0, r.text[:150])
    rows = d.get("data", {}).get("list", [])
    check("列表非空", len(rows) > 0)
    if rows:
        r0 = rows[0]
        check("含基本信息（N2）", "realName" in r0 and "employeeNo" in r0)
        check("含状态与最近登录（N10）", "active" in r0 and "lastLoginAt" in r0)
        check("含授课班级（N6）", "classIds" in r0)

    # N1 新增
    emp = "T" + str(abs(hash("test")) % 100000)
    r = c.post(f"{API}/admin/teachers", json={
        "realName": "新教师张三", "employeeNo": emp,
        "phone": "13800000001", "role": "teacher",
        "classIds": ["DEMO-01"]}, headers=AH)
    cr = r.json()
    check("可新增教师（N1）", cr.get("code") == 0, r.text[:180])
    new_id = cr.get("data", {}).get("userId")
    check("工号已写入（N2）", cr.get("data", {}).get("employeeNo") == emp)
    check("同时绑定班级（N6）", cr.get("data", {}).get("boundClasses", 0) >= 1)

    # 工号重复
    r = c.post(f"{API}/admin/teachers", json={"realName": "重复", "employeeNo": emp}, headers=AH)
    check("工号重复被拒", r.json().get("code") == 1002, r.text[:120])

    if new_id:
        # N2 维护
        r = c.patch(f"{API}/admin/teachers/{new_id}", json={"phone": "13900000002"}, headers=AH)
        check("可维护信息（N2）", r.json().get("code") == 0, r.text[:150])

        # N3 停用
        r = c.patch(f"{API}/admin/teachers/{new_id}/status", json={"active": False}, headers=AH)
        check("可停用账号（N3）", r.json().get("code") == 0 and r.json().get("data", {}).get("active") is False, r.text[:150])

        # N5 重置密码
        r = c.post(f"{API}/admin/teachers/{new_id}/reset-password", json={}, headers=AH)
        rp = r.json()
        check("可重置密码（N5）", rp.get("code") == 0, r.text[:150])
        print(f"       模式: {rp.get('data', {}).get('mode')}  说明: {str(rp.get('data', {}).get('message'))[:40]}")

        # N6 解绑
        r = c.delete(f"{API}/admin/teachers/{new_id}/classes/DEMO-01", headers=AH)
        check("可解绑班级（N6）", r.json().get("code") == 0, r.text[:150])

        # N11 留痕
        r = c.get(f"{API}/admin/teachers/{new_id}/history", headers=AH)
        hs = r.json().get("data", {})
        check("有变更留痕（N11）", r.json().get("code") == 0 and hs.get("total", 0) >= 1,
              f"total={hs.get('total')}")

    # 越权
    r = c.get(f"{API}/admin/teachers", headers=TH)
    check("教师访问教师管理被拒", r.json().get("code") == 403, r.text[:120])

    print("\n== 二、M 类：批改评分 ==")
    r = c.post(f"{API}/teacher/assignments", json={
        "classId": "DEMO-01", "title": "批改评测试作业", "type": "text",
        "status": "published"}, headers=TH)
    aid = r.json().get("data", {}).get("aId")
    check("建作业成功", bool(aid), r.text[:150])

    if aid and st:
        r = c.get(f"{API}/teacher/class/DEMO-01/students", headers=TH)
        rows = r.json().get("data", {}).get("list", [])
        uid = rows[0]["userId"] if rows else None

        c.post(f"{API}/assignments/{aid}/submit",
               json={"text": "我的作业内容"}, headers=SH)

        # M14 评分 + M13 意见 + M19 留痕
        r = c.post(f"{API}/teacher/assignments/{aid}/review", json={
            "userId": uid, "status": "approved",
            "score": 88, "grade": "good", "note": "写得具体，继续保持"}, headers=TH)
        rv = r.json()
        check("可打百分制分数（M14）", rv.get("code") == 0 and rv.get("data", {}).get("score") == 88, r.text[:180])
        check("可给等级（M14）", rv.get("data", {}).get("grade") == "good")
        check("有批改意见（M13）", rv.get("data", {}).get("status") == "approved")
        check("有批改留痕（M19）", len(rv.get("data", {}).get("reviewHistory") or []) >= 1)

        # 分数范围校验
        r = c.post(f"{API}/teacher/assignments/{aid}/review", json={
            "userId": uid, "status": "approved", "score": 150}, headers=TH)
        check("分数超范围被拒", r.json().get("code") == 1004, r.text[:120])

        # M16 退回重交
        r = c.post(f"{API}/teacher/assignments/{aid}/review", json={
            "userId": uid, "status": "returned", "note": "请补充细节"}, headers=TH)
        rv2 = r.json().get("data", {})
        check("可退回重交（M16）", rv2.get("status") == "returned", r.text[:150])
        check("退回计数 +1（M16）", rv2.get("reviseCount") == 1, str(rv2.get("reviseCount")))
        check("标记可重新提交", rv2.get("canResubmit") is True)
        check("留痕累积到 2 条（M19）", len(rv2.get("reviewHistory") or []) == 2,
              str(len(rv2.get("reviewHistory") or [])))

    print("\n== 三、H 类：筛选排序 ==")
    r = c.get(f"{API}/teacher/class/DEMO-01/students?sort=stars&order=desc", headers=TH)
    check("可按星数排序（H10）", r.json().get("code") == 0, r.text[:150])
    d = r.json().get("data", {})
    check("返回筛选参数回显（H12）", "filters" in d, str(list(d.keys()))[:120])

    r = c.get(f"{API}/teacher/class/DEMO-01/students?keyword=2025&activeOnly=true", headers=TH)
    check("组合条件查询（H11）", r.json().get("code") == 0)

    r = c.get(f"{API}/teacher/class/DEMO-01/students?minStars=0&weekFrom=1&weekTo=52", headers=TH)
    check("按周次范围筛选（H5）", r.json().get("code") == 0)

    print("\n== 四、C 类：过期与推送清单 ==")
    r = c.get(f"{API}/teacher/class/DEMO-01/quiz/expired", headers=TH)
    check("过期未作答名单（C6）", r.json().get("code") == 0, r.text[:150])
    r = c.get(f"{API}/teacher/class/DEMO-01/quiz/pushed", headers=TH)
    check("每周推送清单（C7）", r.json().get("code") == 0, r.text[:150])

    print("\n== 五、D 类：时间线 ==")
    r = c.get(f"{API}/teacher/class/DEMO-01/students", headers=TH)
    rows = r.json().get("data", {}).get("list", [])
    if rows:
        uid = rows[0]["userId"]
        r = c.get(f"{API}/teacher/class/DEMO-01/students/{uid}/timeline", headers=TH)
        tl = r.json().get("data", {})
        check("个人时间线（D12）", r.json().get("code") == 0, r.text[:150])
        check("含中断间隔（D9）", "maxGapDays" in tl, str(list(tl.keys()))[:120])
        check("含集中完成识别（D10）", "burstCompletion" in tl)

    print("\n== 六、J 类：导出 ==")
    r = c.get(f"{API}/teacher/export/submissions?class_id=DEMO-01", headers=TH)
    check("作业提交清单导出（J3）", r.json().get("code") == 0, r.text[:150])

    r = c.get(f"{API}/teacher/export/echo-review?class_id=DEMO-01", headers=TH)
    check("感悟审核记录导出（J5）", r.json().get("code") == 0, r.text[:150])

    r = c.get(f"{API}/teacher/export/class-summary?class_id=DEMO-01&week_from=1&week_to=52", headers=TH)
    cs = r.json()
    check("班级汇总导出（J10）", cs.get("code") == 0, r.text[:150])
    if cs.get("code") == 0:
        check("支持周次范围（J7）", cs.get("data", {}).get("scope", {}).get("weekFrom") == 1)
        check("不含分数排名（守 M2/M5）",
              "排名" not in str(cs.get("data", {})).replace("不含分数排名", ""),
              "汇总里出现了排名相关内容")

    print("\n== 七、G 类：展示范围 ==")
    if st:
        r = c.post(f"{API}/echo", json={"text": "测试展示范围的感悟"}, headers=SH)
        pid = r.json().get("data", {}).get("id")
        if pid:
            c.post(f"{API}/echo/{pid}/apply", headers=SH)
            r = c.post(f"{API}/teacher/echo/{pid}/review",
                       json={"approve": True, "note": "推荐", "scope": "school"}, headers=TH)
            check("教师可指定全校范围（G9）", r.json().get("code") == 0, r.text[:150])
            check("返回 scope=school", r.json().get("data", {}).get("scope") == "school",
                  str(r.json().get("data", {}).get("scope")))

            r = c.post(f"{API}/admin/echo/{pid}/review", json={"approve": True}, headers=AH)
            check("管理员终审通过", r.json().get("code") == 0)
            r = c.get(f"{API}/echo/public", headers=SH)
            pub = [x for x in r.json().get("data", {}).get("list", []) if x["id"] == pid]
            check("全校内容出现在公开列表", bool(pub), "未出现")
            if pub:
                check("公开列表带 scopeLabel", bool(pub[0].get("scopeLabel")),
                      str(pub[0].get("scopeLabel")))

    print("\n== 八、A8 最后更新时间修正 ==")
    r = c.get(f"{API}/teacher/class/DEMO-01/students", headers=TH)
    rows = r.json().get("data", {}).get("list", [])
    if rows:
        # 该生刚提交过作业，lastActiveAt 应非空且不为账号创建时间
        withact = [x for x in rows if x.get("lastActiveAt")]
        check("有学生返回 lastActiveAt（A8）", len(withact) > 0,
              f"{len(withact)}/{len(rows)}")

    print("\n" + "=" * 54)
    print(f"通过 {passed} 项，失败 {failed} 项")
    print("=" * 54)
    if failed:
        sys.exit(1)


if __name__ == "__main__":
    main()