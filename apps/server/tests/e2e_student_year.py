"""学生端收尾模块验证：年度手札 / 终章 / 正念 / 图片上传。

用法：python tests/e2e_student_year.py [base_url]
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
    c = httpx.Client(timeout=20)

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
    if body.get("code") == 1002:
        body = c.post(f"{API}/auth/login", json={"code": "register:DEMO-01:2025002"}).json()
    token = body.get("data", {}).get("token")
    if not token:
        print("拿不到 token：", body)
        return
    H = {"Authorization": f"Bearer {token}"}
    c.post(f"{API}/dev/reset/2025002?class_id=DEMO-01")

    print("== 一、年度成长手札 ==")
    r = c.get(f"{API}/yearbook", headers=H)
    yb = r.json()
    check("手札接口 code=0", yb.get("code") == 0, r.text[:150])
    d = yb.get("data", {})
    check("标题正确", d.get("title") == "HERO 年度成长手札")
    check("含统计数据", "stats" in d and "stars" in d.get("stats", {}))
    check("starTotal=14", d.get("stats", {}).get("starTotal") == 14)
    check("含总结文字", len(d.get("summary", [])) >= 2, str(d.get("summary"))[:120])
    check("明确不含情绪日记（边界声明）",
          "情绪记录与私人笔记不会出现在这里" in (d.get("boundary") or ""),
          (d.get("boundary") or "")[:80])
    check("visibility=self_only", d.get("visibility") == "self_only")
    check("未全通时 isFinalYear=false", d.get("isFinalYear") is False)

    # 手札里绝不能出现私人日记正文
    r2 = c.post(f"{API}/xuhu/diary", json={"text": "今天真的很难受，不想被任何人看到。"}, headers=H)
    secret = "今天真的很难受，不想被任何人看到。"
    r3 = c.get(f"{API}/yearbook", headers=H)
    check("手札不含私人日记正文", secret not in r3.text, "手札泄漏了日记内容！")

    print("\n== 二、终章（未全通应拒绝）==")
    r = c.post(f"{API}/year/final", json={"message": "我想记住今年。"}, headers=H)
    check("未全通触发终章被拒（403）", r.json().get("code") == 403, r.text[:150])

    print("\n== 二·补 全通后终章可开 ==")
    # 用 dev 辅助接口直接把主线标完（237 段逐条调 API 太慢）
    r = c.post(f"{API}/dev/complete-story/2025002?class_id=DEMO-01")
    if r.json().get("code") == 0:
        print(f"       已标记 {r.json()['data']['marked']} 段主线完成")
        r = c.get(f"{API}/yearbook", headers=H)
        check("全通后 isFinalYear=true", r.json().get("data", {}).get("isFinalYear") is True)
        r = c.post(
            f"{API}/year/final",
            json={"message": "这一年，我想记住自己在湖边坐过的那几个下午。"},
            headers=H,
        )
        fin = r.json()
        check("终章可开启", fin.get("code") == 0, r.text[:200])
        fd = fin.get("data", {})
        check("终章 opened=true", fd.get("opened") is True, str(fd)[:120])
        check("返回纪念卡", (fd.get("memorialCard") or {}).get("title") == "栖光镇 · 一年之约",
              str(fd.get("memorialCard"))[:120])
        check("终章寄语已留档", "湖边" in ((fd.get("yearbook") or {}).get("latestNote") or ""),
              str((fd.get("yearbook") or {}).get("latestNote"))[:80])
    else:
        print("       （dev 接口不可用，跳过全通场景）")

    print("\n== 三、正念练习 ==")
    r = c.post(f"{API}/mindful", json={"seconds": 300, "note": "呼吸了五轮"}, headers=H)
    mn = r.json()
    check("正念记录成功", mn.get("code") == 0, r.text[:150])
    check("返回时长", mn.get("data", {}).get("seconds") == 300)
    check("文案含分钟", "5 分" in (mn.get("data", {}).get("text") or ""), str(mn.get("data"))[:100])

    r = c.post(f"{API}/mindful", json={"seconds": 0}, headers=H)
    check("0 秒被拒", r.json().get("code") == 1004, r.text[:120])
    r = c.post(f"{API}/mindful", json={"seconds": 99999}, headers=H)
    check("超长时长被拒", r.json().get("code") == 1004, r.text[:120])

    r = c.get(f"{API}/checkins/mine", headers=H)
    texts = [x.get("text") or "" for x in r.json().get("data", {}).get("list", [])]
    check("正念计入打卡足迹", any("正念练习" in t for t in texts), str(texts[:2]))

    print("\n== 四、图片上传（本地直存模式）==")
    r = c.post(
        f"{API}/upload/presign",
        json={"filename": "hw.jpg", "contentType": "image/jpeg"},
        headers=H,
    )
    pr = r.json()
    check("取上传地址成功", pr.get("code") == 0, r.text[:200])
    pd = pr.get("data", {})
    check("返回 uploadUrl", bool(pd.get("uploadUrl")))
    check("返回 fileUrl", bool(pd.get("fileUrl")))
    check("本地模式标记", pd.get("mode") == "local", str(pd.get("mode")))
    print(f"       模式：{pd.get('mode')}  地址：{pd.get('fileUrl')}")

    # 非图片类型应被拒
    r = c.post(
        f"{API}/upload/presign",
        json={"filename": "evil.exe", "contentType": "application/x-msdownload"},
        headers=H,
    )
    check("非图片类型被拒", r.json().get("code") == 1004, r.text[:150])

    # 真的传一张小图上去
    key = pd.get("key")
    if key:
        # 1x1 像素 PNG
        png = (
            b"\x89PNG\r\n\x1a\n\x00\x00\x00\rIHDR\x00\x00\x00\x01\x00\x00\x00\x01"
            b"\x08\x06\x00\x00\x00\x1f\x15\xc4\x89\x00\x00\x00\nIDATx\x9cc\x00"
            b"\x01\x00\x00\x05\x00\x01\r\n-\xb4\x00\x00\x00\x00IEND\xaeB`\x82"
        )
        r = c.post(
            f"{API}/upload/local",
            params={"key": key},
            files={"file": ("hw.png", io.BytesIO(png), "image/png")},
            headers=H,
        )
        up = r.json()
        check("上传成功", up.get("code") == 0, r.text[:200])
        if up.get("code") == 0:
            url = up.get("data", {}).get("fileUrl")
            check("返回可访问地址", bool(url))
            rr = c.get(f"{BASE}{url}")
            check("文件可访问（200）", rr.status_code == 200, f"status={rr.status_code}")
            check("返回 sha256 摘要", bool(up.get("data", {}).get("sha256")))

        # 越权：传到别人目录应被拒
        r = c.post(
            f"{API}/upload/local",
            params={"key": "uploads/99999/x.png"},
            files={"file": ("x.png", io.BytesIO(png), "image/png")},
            headers=H,
        )
        check("越权写入他人目录被拒", r.json().get("code") == 403, r.text[:150])

    print("\n== 五、作业带图片提交 ==")
    r = c.get(f"{API}/assignments", headers=H)
    al = r.json().get("data", {}).get("list", [])
    if al:
        a_id = al[0]["aId"]
        r = c.post(
            f"{API}/assignments/{a_id}/submit",
            json={"text": "配图提交", "imageUrls": [pd.get("fileUrl")]},
            headers=H,
        )
        check("带图片地址提交成功", r.json().get("code") == 0, r.text[:150])
        r = c.get(f"{API}/assignments/mine", headers=H)
        mine = [x for x in r.json().get("data", {}).get("list", []) if x["aId"] == a_id]
        check("提交记录带回图片地址",
              bool(mine) and len(mine[0].get("imageUrls") or []) == 1,
              str(mine[:1])[:150])

    print("\n" + "=" * 52)
    print(f"通过 {passed} 项，失败 {failed} 项")
    print("=" * 52)
    if failed:
        sys.exit(1)


if __name__ == "__main__":
    main()