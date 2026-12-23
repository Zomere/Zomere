"""教师端与管理员端完整验证。

用法：python tests/e2e_teacher_admin.py [base_url]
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


def _token(openid: str) -> str:
    code = f"""
import os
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

    print("== 准备：教师 / 管理员 / 学生 token ==")
    t_tok = _token("dev_teacher")
    check("教师 token", bool(t_tok))
    if not t_tok:
        return
    TH = {"Authorization": f"Bearer {t_tok}"}

    # 学生 token
    r = c.post(
        f"{API}/auth/register",
        json={"studentNo": "2025001", "realName": "样例学生", "classId": "DEMO-01",
              "nick": "小林", "heroId": "m01"},
    )
    res = r.json()
    if res.get("code") == 1002:
        res = c.post(f"{API}/auth/login", json={"code": "register:DEMO-01:2025001"}).json()
    s_tok = res.get("data", {}).get("token")
    if not s_tok:
        print("学生 token 失败:", res)
        return
    SH = {"Authorization": f"Bearer {s_tok}"}

    print("\n== 一、教师端：班级与学生（A 类）==")
    r = c.get(f"{API}/teacher/classes", headers=TH)
    cls = r.json().get("data", {}).get("list", [])
    check("授课班级列表可读", r.json().get("code") == 0 and len(cls) > 0, str(cls))

    r = c.get(f"{API}/teacher/class/DEMO-01/students", headers=TH)
    st = r.json().get("data", {})
    check("学生列表可读", r.json().get("code") == 0)
    check("含 lastUpdatedAt（A8）", "lastUpdatedAt" in st)
    rows = st.get("list", [])
    check("学生非空", len(rows) > 0)
    if rows:
        s0 = rows[0]
        check("含姓名学号（A2）", bool(s0.get("realName")) and bool(s0.get("studentNo")))
        check("含昵称头像（A3）", "nick" in s0 and "heroId" in s0)
        check("含周次（A5）", "currentWeek" in s0)
        check("含星数进度（A6）", "stars" in s0)
        check("含在学状态（A7）", "active" in s0)

    # 搜索筛选（H2）
    r = c.get(f"{API}/teacher/class/DEMO-01/students?keyword=2025001", headers=TH)
    check("按学号搜索（H2）", len(r.json().get("data", {}).get("list", [])) >= 1)

    # 单个学生详情（A4）
    if rows:
        uid = rows[0]["userId"]
        r = c.get(f"{API}/teacher/class/DEMO-01/students/{uid}", headers=TH)
        d = r.json().get("data", {})
        check("学生详情可读（A4）", r.json().get("code") == 0)
        check("含三段成绩明细（E2~E4）", "score" in d and "parts" in d.get("score", {}))
        check("含计分口径说明（E7）", bool(d.get("score", {}).get("ruleText")))
        check("明确告知隐私不可见（K4/K5）", d.get("privateFieldsVisible") is False)

    print("\n== 二、答题情况（B / C 类）==")
    r = c.get(f"{API}/teacher/class/DEMO-01/quiz", headers=TH)
    qz = r.json().get("data", {})
    check("答题明细可读", r.json().get("code") == 0)
    check("含分类汇总（C12）", "towerAnswered" in qz.get("summary", {}), str(qz.get("summary")))
    if qz.get("list"):
        q0 = qz["list"][0]
        check("含题面（B5）", q0.get("question") is not None)
        check("含正确答案（B6）", q0.get("correctAnswer") is not None)
        check("含对错（B4）", "correct" in q0)

    r = c.get(f"{API}/teacher/class/DEMO-01/quiz?source=npc", headers=TH)
    check("按类型筛选（C12/H4）", r.json().get("code") == 0)

    r = c.get(f"{API}/teacher/class/DEMO-01/quiz/unanswered", headers=TH)
    check("未作答清单可读（B13）", r.json().get("code") == 0)

    print("\n== 三、剧情与签到（D 类）==")
    r = c.get(f"{API}/teacher/class/DEMO-01/story", headers=TH)
    sd = r.json().get("data", {})
    check("剧情进度可读", r.json().get("code") == 0)
    if sd.get("list"):
        st0 = sd["list"][0]
        check("含完成段数（D1）", "segmentsDone" in st0)
        check("含签到状态（D2 绑定剧情）", "signedThisWeek" in st0)
        check("含未完成周次（D7）", "missingWeeks" in st0)

    print("\n== 四、作业管理（F 类）==")
    r = c.get(f"{API}/teacher/class/DEMO-01/assignments", headers=TH)
    check("作业清单可读（F1）", r.json().get("code") == 0)

    r = c.post(
        f"{API}/teacher/assignments",
        json={"classId": "DEMO-01", "title": "教师端发布测试作业", "desc": "验证发布",
              "type": "text", "status": "published"},
        headers=TH,
    )
    aa = r.json()
    check("教师可发布作业（F2 / L11）", aa.get("code") == 0, r.text[:160])
    new_aid = aa.get("data", {}).get("aId")

    if new_aid:
        r = c.patch(
            f"{API}/teacher/assignments/{new_aid}",
            json={"deadline": "2026-12-31T23:59:59"},
            headers=TH,
        )
        check("可调整截止时间（F6）", r.json().get("code") == 0, r.text[:160])

        # 学生提交
        r = c.post(
            f"{API}/assignments/{new_aid}/submit",
            json={"text": "学生提交的内容"}, headers=SH,
        )
        check("学生可提交", r.json().get("code") == 0)

        r = c.get(f"{API}/teacher/class/DEMO-01/submissions?status=pending", headers=TH)
        check("待审列表可读（F11）", r.json().get("code") == 0)

        # 审核
        r = c.post(
            f"{API}/teacher/assignments/{new_aid}/review",
            json={"userId": rows[0]["userId"] if rows else 1, "status": "approved",
                  "note": "写得具体"},
            headers=TH,
        )
        check("可审核作业（F11）", r.json().get("code") == 0, r.text[:160])

    r = c.get(f"{API}/teacher/class/DEMO-01/unsubmitted", headers=TH)
    check("未提交名单可读（F13）", r.json().get("code") == 0)

    print("\n== 五、教学提醒（I 类）==")
    r = c.get(f"{API}/teacher/class/DEMO-01/alerts", headers=TH)
    al = r.json().get("data", {})
    check("提醒清单可读（I4~I9）", r.json().get("code") == 0)
    check("带免责声明（K13 不作心理评估）",
          "不构成" in (al.get("disclaimer") or ""), (al.get("disclaimer") or "")[:60])

    print("\n== 六、回响墙审核链（G 类）==")
    # 学生写感悟并申请公开
    r = c.post(f"{API}/echo", json={"text": "今天在湖边想通一件事。"}, headers=SH)
    pid = r.json().get("data", {}).get("id")
    check("学生可写感悟（G1）", bool(pid))
    if pid:
        c.post(f"{API}/echo/{pid}/apply", headers=SH)
        r = c.get(f"{API}/teacher/echo/pending", headers=TH)
        check("教师可见待推荐（G1~G3）", r.json().get("code") == 0)
        pend = [x for x in r.json().get("data", {}).get("list", []) if x["id"] == pid]
        check("待审列表含该篇", bool(pend), str([x["id"] for x in r.json().get("data", {}).get("list", [])][:5]))

        r = c.post(
            f"{API}/teacher/echo/{pid}/review",
            json={"approve": True, "note": "写得真诚"},
            headers=TH,
        )
        check("教师可推荐（G4）", r.json().get("code") == 0, r.text[:150])
        check("状态变 pending_admin", r.json().get("data", {}).get("status") == "pending_admin")

    print("\n== 七、导出（J 类）==")
    r = c.get(f"{API}/teacher/export/score-detail?class_id=DEMO-01", headers=TH)
    sc = r.json().get("data", {})
    check("平时分明细可导出（J4）", r.json().get("code") == 0, r.text[:150])
    check("导出含权重口径（E5/E7）", bool(sc.get("weightText")) and bool(sc.get("ruleText")))

    r = c.get(f"{API}/teacher/export/class-quiz?class_id=DEMO-01", headers=TH)
    check("班级答题表可导出（J2）", r.json().get("code") == 0)

    if rows:
        r = c.get(f"{API}/teacher/export/student/{rows[0]['userId']}?class_id=DEMO-01", headers=TH)
        check("个人明细可导出（J1）", r.json().get("code") == 0)

    print("\n== 八、越权防护 ==")
    r = c.get(f"{API}/teacher/class/OTHER-CLASS/students", headers=TH)
    check("班外访问被拒（A9/K1）", r.json().get("code") == 403, r.text[:120])

    r = c.get(f"{API}/teacher/classes", headers=SH)
    check("学生访问教师接口被拒", r.json().get("code") == 403 or r.status_code == 403)

    # ── 管理员 ──
    print("\n== 九、管理员端 ==")
    # 造一个管理员账号
    code = """
import os
from app.core.database import SessionLocal
from app.models import User
from app.core.security import create_token
db=SessionLocal()
u=db.query(User).filter(User.openid=='dev_admin').first()
if not u:
    u=User(openid='dev_admin', role='admin', real_name='演示管理员', nick='管理员')
    db.add(u); db.commit(); db.refresh(u)
print(create_token(u.id,u.role)); db.close()
"""
    env = dict(os.environ)
    env["PYTHONPATH"] = "C:/Users/sdl/AppData/Local/Temp/qgz_pylibs;."
    rr = subprocess.run([sys.executable, "-c", code], capture_output=True, text=True, env=env)
    a_tok = (rr.stdout or "").strip().splitlines()[-1] if rr.stdout.strip() else ""
    check("管理员账号就绪", bool(a_tok))
    if a_tok:
        AH = {"Authorization": f"Bearer {a_tok}"}

        r = c.get(f"{API}/admin/classes", headers=AH)
        check("全部班级可读（A11）", r.json().get("code") == 0)
        check("班级含学生数", "studentCount" in (r.json().get("data", {}).get("list", [{}])[0] if r.json().get("data", {}).get("list") else {}))

        r = c.get(f"{API}/admin/overview", headers=AH)
        ov = r.json().get("data", {})
        check("全局概览可读", r.json().get("code") == 0)
        check("概览不含心理数据字段",
              not any("mood" in k.lower() or "diary" in k.lower() for k in ov.keys()),
              str(list(ov.keys()))[:140])

        r = c.get(f"{API}/admin/search/students?keyword=2025", headers=AH)
        check("全站学生搜索（K2）", r.json().get("code") == 0)

        r = c.post(
            f"{API}/admin/roster/import",
            json={"classId": "DEMO-02", "className": "演示二班",
                  "rows": [{"studentNo": "2025901", "name": "二班学生"}]},
            headers=AH,
        )
        check("名册导入可用", r.json().get("code") == 0, r.text[:160])

        r = c.get(f"{API}/admin/roster/DEMO-02", headers=AH)
        check("名册可查看", r.json().get("code") == 0)

        # 管理员终审
        if pid:
            r = c.get(f"{API}/admin/echo/pending", headers=AH)
            check("管理员可见终审列表（G2）", r.json().get("code") == 0)
            r = c.post(
                f"{API}/admin/echo/{pid}/review",
                json={"approve": True, "note": "同意上墙"},
                headers=AH,
            )
            check("管理员可终审（G5）", r.json().get("code") == 0, r.text[:150])
            check("终审后状态 published", r.json().get("data", {}).get("status") == "published")

            # 下架（G10）
            r = c.post(f"{API}/admin/echo/{pid}/unpublish", json={"note": "暂时下架"}, headers=AH)
            check("可下架已公开内容（G10）", r.json().get("code") == 0, r.text[:150])

        r = c.get(f"{API}/admin/export/logs", headers=AH)
        logs = r.json().get("data", {})
        check("导出留痕可审计（J9/K10）", r.json().get("code") == 0)
        check("留痕有记录", logs.get("total", 0) >= 1, str(logs.get("total")))

        # 权限隔离：教师不能访问管理员接口
        r = c.get(f"{API}/admin/classes", headers=TH)
        check("教师访问管理员接口被拒", r.json().get("code") == 403, r.text[:120])

    print("\n== 十、隐私红线强验证 ==")
    r = c.get(f"{BASE}/openapi.json")
    paths = list(r.json().get("paths", {}).keys())
    leak = [p for p in paths if ("teacher" in p or "admin" in p) and ("mood" in p or "diary" in p or "xuhu" in p)]
    check("教师/管理员路由无情绪日记入口", len(leak) == 0, str(leak))

    print("\n" + "=" * 54)
    print(f"通过 {passed} 项，失败 {failed} 项")
    print("=" * 54)
    if failed:
        sys.exit(1)


if __name__ == "__main__":
    main()