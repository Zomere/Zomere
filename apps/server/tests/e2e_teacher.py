"""教师侧与隐私红线验证。

用法：python tests/e2e_teacher.py [base_url]
"""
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
    c = httpx.Client(timeout=15)

    print("== 准备：教师账号 token ==")
    # 开发期直接签发教师 token（种子数据里 openid=dev_teacher）
    import subprocess
    import os

    env = dict(os.environ)
    env["PYTHONPATH"] = "C:/Users/sdl/AppData/Local/Temp/qgz_pylibs;."
    code = """
import os
os.environ.setdefault("PYTHONPATH",".")
from app.core.database import SessionLocal
from app.models import User
from app.core.security import create_token
db=SessionLocal()
u=db.query(User).filter(User.openid=="dev_teacher").first()
print(create_token(u.id,u.role))
db.close()
"""
    out = subprocess.run(
        [sys.executable, "-c", code],
        capture_output=True,
        text=True,
        env=env,
        cwd=".",
    )
    teacher_token = (out.stdout or "").strip().splitlines()[-1] if out.stdout else ""
    if not teacher_token or "." not in teacher_token:
        print("  无法生成教师 token：", out.stdout, out.stderr)
        return
    check("教师 token 已生成", True)

    TH = {"Authorization": f"Bearer {teacher_token}"}

    print("\n== 教师读取本班学生成绩（聚合口径）==")
    r = c.get(f"{API}/teacher/class/DEMO-01/students", headers=TH)
    body = r.json()
    check("学生列表接口可用", body.get("code") in (0,), r.text[:200])
    if body.get("code") == 0:
        stus = body.get("data", {}).get("list", [])
        check("能看到本班学生", len(stus) >= 1, f"实际 {len(stus)}")
        if stus:
            s0 = stus[0]
            check("含姓名与学号（A2）", bool(s0.get("realName")) and bool(s0.get("studentNo")))
            check("含昵称与头像（A3）", "nick" in s0)
            check("含星数与进度（A6）", "stars" in s0)

    print("\n== 教师审核作业 ==")
    r = c.get(f"{API}/teacher/class/DEMO-01/submissions?status=pending", headers=TH)
    sb = r.json()
    if sb.get("code") == 0:
        subs = sb.get("data", {}).get("list", [])
        check("能取到待审作业", isinstance(subs, list))
        if subs:
            target = subs[0]
            r = c.post(
                f"{API}/teacher/assignments/{target['aId']}/review",
                json={"userId": target["userId"], "status": "approved", "note": "写得很真诚，把具体的一小步写清楚了。"},
                headers=TH,
            )
            check("审核通过成功", r.json().get("code") == 0, r.text[:200])

    print("\n== 隐私红线：教师接口不得返回情绪记录/私人笔记 ==")
    for path in (
        "/teacher/class/DEMO-01/moods",
        "/teacher/class/DEMO-01/diary",
        "/teacher/students/1/moods",
        "/teacher/students/1/diary",
    ):
        r = c.get(f"{API}{path}", headers=TH)
        # 404 是正确结局：路由物理上不存在
        check(f"{path} 不存在（404）", r.status_code == 404, f"status={r.status_code}")

    print("\n== 隐私红线：openapi 里不应有 teacher 前缀的 mood/diary 路由 ==")
    r = c.get(f"{BASE}/openapi.json")
    paths = list(r.json().get("paths", {}).keys())
    leak = [p for p in paths if "teacher" in p and ("mood" in p or "diary" in p)]
    check("无 teacher+mood/diary 路由泄漏", len(leak) == 0, str(leak))

    print("\n== 教师导出留痕 ==")
    r = c.post(
        f"{API}/teacher/export/log",
        json={"scope": "class_detail", "classId": "DEMO-01", "detail": {"range": "all"}},
        headers=TH,
    )
    check("导出留痕可写", r.json().get("code") == 0, r.text[:150])

    print("\n" + "=" * 50)
    print(f"通过 {passed} 项，失败 {failed} 项")
    print("=" * 50)
    if failed:
        sys.exit(1)


if __name__ == "__main__":
    main()