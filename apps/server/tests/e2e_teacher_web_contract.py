"""教师端网页（/api，2026-11-28 路由统一）接口契约回归 + 学生端字段对齐检查。

用法（无需先起服务）：
  PYTHONPATH=<pylibs> py -3.12 tests/e2e_teacher_web_contract.py
"""
import asyncio
import json
import os
import sys

import httpx

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
os.environ.setdefault("APP_ENV", "dev")

from app.main import app  # noqa: E402

transport = httpx.ASGITransport(app=app)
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


async def call(client: httpx.AsyncClient, method: str, path: str, token: str, body: dict | None = None):
    headers = {"Authorization": f"Bearer {token}"} if token else {}
    r = await client.request(method, path, headers=headers, json=body)
    try:
        return r.status_code, r.json()
    except Exception:
        return r.status_code, {"raw": r.text[:200]}


async def main() -> None:
    async with httpx.AsyncClient(transport=transport, base_url="http://test", timeout=30) as c:
        print("== 登录 ==")
        status, data = await call(c, "POST", "/api/teacher-auth/login", "", {"username": "teacher", "password": "demo123"})
        check("教师演示账号登录", status == 200 and data.get("code") == 0, json.dumps(data, ensure_ascii=False)[:200])
        token = (data.get("data") or {}).get("token") or ""
        check("登录返回 token", bool(token))
        if not token:
            return

        _, me = await call(c, "GET", "/api/me", token)
        check("GET /me 返回角色", (me.get("data") or {}).get("role") == "teacher", str(me)[:200])
        _, health = await call(c, "GET", "/api/system/health", token)
        check("GET /system/health", (health.get("data") or {}).get("api") == "/api")

        status, adm = await call(c, "POST", "/api/teacher-auth/login", "", {"username": "admin", "password": "demo123"})
        admin_token = (adm.get("data") or {}).get("token") or ""
        check("管理员演示账号登录", bool(admin_token), str(adm)[:200])

        print("== 教师端 49 项接口 ==")
        _, students = await call(c, "GET", "/api/students", token)
        student_rows = (students.get("data") or {}).get("list") or []
        sid = student_rows[0]["id"] if student_rows else "1"
        _, classes = await call(c, "GET", "/api/classes", token)
        class_rows = (classes.get("data") or {}).get("list") or []
        cid = class_rows[0]["id"] if class_rows else ""
        _, homework = await call(c, "GET", "/api/homework", token)
        hw_rows = (homework.get("data") or {}).get("list") or []
        hwid = hw_rows[0]["id"] if hw_rows else ""
        from app.core.database import SessionLocal as _Session
        from app.models import Submission as _Submission

        _db = _Session()
        _sub = _db.query(_Submission).order_by(_Submission.id.desc()).first()
        subid = _sub.id if _sub else ""
        _db.close()
        _, reflections = await call(c, "GET", "/api/reflections", token)
        ref_rows = (reflections.get("data") or {}).get("list") or []
        refid = ref_rows[0]["id"] if ref_rows else ""

        cases = [
            ("GET", "/api/classes", token, None),
            ("GET", "/api/students", token, None),
            ("GET", f"/api/classes/{cid}/students" if cid else "/api/classes/x/students", token, None),
            ("GET", f"/api/students/{sid}/profile", token, None),
            ("GET", f"/api/students/{sid}/score", token, None),
            ("GET", f"/api/students/{sid}/answers", token, None),
            ("GET", f"/api/students/{sid}/story-weeks", token, None),
            ("GET", f"/api/students/{sid}/timeline", token, None),
            ("GET", f"/api/students/{sid}/homework", token, None),
            ("GET", f"/api/students/{sid}/trends", token, None),
            ("GET", f"/api/students/{sid}/checkins", token, None),
            ("GET", "/api/dashboard", token, None),
            ("GET", "/api/answers", token, None),
            ("GET", "/api/tower/levels", token, None),
            ("GET", "/api/tower/unanswered", token, None),
            ("GET", "/api/npc/unanswered", token, None),
            ("GET", "/api/npc/pushes", token, None),
            ("GET", "/api/teacher/story", token, None),
            ("GET", "/api/stats/checkins", token, None),
            ("GET", "/api/homework", token, None),
            ("GET", "/api/homework/1/submissions", token, None),
            ("GET", "/api/reflections", token, None),
            ("GET", "/api/reminders", token, None),
            ("GET", "/api/reports/preview?type=summary", token, None),
            ("POST", "/api/exports", token, {"type": "summary", "format": "xlsx"}),
            ("GET", "/api/export-logs", token, None),
            ("GET", f"/api/stats/student/{sid}", token, None),
            ("GET", f"/api/stats/class/{cid}/completion" if cid else "/api/stats/class/x/completion", token, None),
            ("GET", "/api/stats/cross-class", token, None),
            ("GET", "/api/stats/question-error-rate", token, None),
            ("GET", "/api/audit-trails", token, None),
            ("GET", "/api/permission-matrix", token, None),
            ("GET", "/api/permission-checks", token, None),
            ("POST", "/api/permission-check", token, {"note": "契约回归"}),
            ("GET", "/api/data-corrections", token, None),
            ("POST", "/api/data-corrections", token, {"type": "更正", "target": "回归测试", "reason": "契约回归"}),
            ("GET", "/api/teachers", admin_token, None),
            ("GET", "/api/teacher-logs", admin_token, None),
        ]
        for method, path, tk, body in cases:
            if not tk:
                continue
            status, payload = await call(c, method, path, tk, body)
            ok_resp = status == 200 and payload.get("code") == 0
            check(f"{method} {path.split('?')[0]}", ok_resp, f"status={status} {str(payload)[:150]}")

        print("== 写操作 ==")
        _, created = await call(c, "POST", "/api/homework", token, {"title": "契约回归作业", "classIds": [cid] if cid else [], "requirement": "回归"})
        hw_id = (created.get("data") or {}).get("id")
        check("POST /homework 新建草稿", bool(hw_id), str(created)[:200])
        if hw_id:
            for action in ("publish", "unpublish", "due"):
                body = {"dueAt": "2026-12-31T23:59:59"} if action == "due" else {}
                s, d = await call(c, "PUT", f"/api/homework/{hw_id}/{action}", token, body)
                check(f"PUT /homework/{hw_id}/{action}", d.get("code") == 0, str(d)[:150])
        if subid:
            for action, body in (("feedback", {"feedback": "回归"}), ("return", {"feedback": "回归"}), ("excellent", {"excellent": True}), ("grade", {"grade": "优秀", "score": 95})):
                s, d = await call(c, "PUT", f"/api/submissions/{subid}/{action}", token, body)
                check(f"PUT /submissions/{subid}/{action}", d.get("code") == 0, str(d)[:150])
        if ref_rows:
            s, d = await call(c, "PUT", f"/api/reflections/{refid}/approve", token, {"opinion": "回归"})
            check("PUT /reflections/{id}/approve", d.get("code") == 0, str(d)[:150])

        _, reminder_rows = await call(c, "GET", "/api/reminders", token)
        rids = (reminder_rows.get("data") or {}).get("list") or []
        if rids:
            s, d = await call(c, "PUT", f"/api/reminders/{rids[0]['id']}/handled", token, {"note": "回归", "focus": True})
            check("PUT /reminders/{id}/handled", d.get("code") == 0, str(d)[:150])

        import time
        staff = f"T{int(time.time()) % 100000}"
        _, teacher_created = await call(c, "POST", "/api/teachers", admin_token, {"name": "回归教师", "staffNo": staff, "classIds": [cid] if cid else []})
        tid = (teacher_created.get("data") or {}).get("id")
        check("POST /teachers 新建教师", bool(tid), str(teacher_created)[:200])
        if tid:
            for path, body in (
                (f"/api/teachers/{tid}", {"name": "回归教师改名"}),
                (f"/api/teachers/{tid}/status", {"status": "停用"}),
                (f"/api/teachers/{tid}/password", {"password": "demo123"}),
                (f"/api/teachers/{tid}/classes", {"classIds": [cid] if cid else []}),
                (f"/api/teachers/{tid}/scope", {"classIds": [cid] if cid else [], "course": "心理", "weekRange": "1-16"}),
            ):
                s, d = await call(c, "PUT", path, admin_token, body)
                check(f"PUT {path.split('/')[-1]}", d.get("code") == 0, str(d)[:150])

        print("== 隐私红线 ==")
        s, d = await call(c, "GET", "/api/students", token)
        raw = json.dumps(d, ensure_ascii=False)
        check("教师端响应不含情绪与私人笔记字段", "moodKey" not in raw and "diaryText" not in raw)

        print("== 学生端字段对齐 ==")
        from app.core.database import SessionLocal
        from app.core.security import create_token as make_token
        from app.models import User as UserModel

        db = SessionLocal()
        stu = db.query(UserModel).filter(UserModel.role == "student").first()
        stu_token = make_token(stu.id, "student") if stu else ""
        db.close()
        if stu_token:
            _, bank = await call(c, "GET", "/api/quiz/bank?type=tower", stu_token)
            questions = (bank.get("data") or {}).get("questions") or []
            check("题库带 id 别名（前端 questionId 可读）", bool(questions) and "id" in questions[0], str(bank)[:200])
            _, notices = await call(c, "GET", "/api/notices", stu_token)
            rows = (notices.get("data") or {}).get("list") or []
            check("公告带 at / created_at 别名", not rows or ("at" in rows[0] and "created_at" in rows[0]))
            _, tasks = await call(c, "GET", "/api/weekly-tasks", stu_token)
            trows = (tasks.get("data") or {}).get("list") or []
            check("每周任务带 title/done/percent", not trows or all(k in trows[0] for k in ("title", "done", "percent")))
        else:
            check("学生账号可用于字段对齐", False, "库中无学生账号")

    print(f"\nTOTAL {passed + failed}  PASS {passed}  FAIL {failed}")
    if failed:
        sys.exit(1)


if __name__ == "__main__":
    asyncio.run(main())
