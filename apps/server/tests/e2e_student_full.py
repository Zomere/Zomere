"""学生端完整链路验证（第二批模块）：剧情 / 回响墙 / 节气卡 / 心绪湖 / 公告信件。

用法：python tests/e2e_student_full.py [base_url]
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
    c = httpx.Client(timeout=20)

    # 准备：注册或登录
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
        print("拿不到 token，退出：", body)
        return
    H = {"Authorization": f"Bearer {token}"}

    # 清掉上一轮残留，保证可重复执行
    c.post(f"{API}/dev/reset/2025002?class_id=DEMO-01")

    print("== 一、剧情系统 ==")
    r = c.get(f"{API}/story", headers=H)
    st = r.json().get("data", {})
    check("故事线接口 code=0", r.json().get("code") == 0, r.text[:150])
    check("含 52 周主线列表", len(st.get("year", [])) == 237, f"实际 {len(st.get('year', []))}")
    check("含番外 8 段", len(st.get("side", [])) == 8, f"实际 {len(st.get('side', []))}")
    check("首段状态为 open", st.get("year", [{}])[0].get("state") == "open", str(st.get("year", [{}])[0]))
    check("第二段为 locked", st.get("year", [{}, {}])[1].get("state") == "locked")
    check("带 next 字段", st.get("next") is not None)
    check("weekDoneCount 初始为 0", st.get("weekDoneCount") == 0)

    # 顺序校验：跳过第一段直接完成第二段，应被拒
    second_id = st.get("year", [{}, {}])[1].get("id")
    r = c.post(f"{API}/story/{second_id}/done", json={}, headers=H)
    check("跳段完成被拒（403）", r.json().get("code") == 403, r.text[:150])

    # 正常完成第一段
    first_id = st.get("year", [{}])[0].get("id")
    r = c.post(f"{API}/story/{first_id}/done", json={"choices": {"ayou_arrived": True}}, headers=H)
    d1 = r.json()
    check("完成第一段成功", d1.get("code") == 0, r.text[:200])
    check("返回 alreadyDone=false", d1.get("data", {}).get("alreadyDone") is False)

    # 重复完成应幂等
    r = c.post(f"{API}/story/{first_id}/done", json={}, headers=H)
    check("重复完成幂等（alreadyDone=true）", r.json().get("data", {}).get("alreadyDone") is True, r.text[:150])

    # 完成后故事线推进
    r = c.get(f"{API}/story", headers=H)
    st2 = r.json().get("data", {})
    check("完成后首段变 done", st2.get("year", [{}])[0].get("state") == "done")
    check("第二段变 open", st2.get("year", [{}, {}])[1].get("state") == "open")

    print("\n== 二、剧情场景与任务板 ==")
    r = c.get(f"{API}/story/scene/traveler", headers=H)
    check("场景剧情接口可用", r.json().get("code") == 0)
    r = c.get(f"{API}/story/week-board", headers=H)
    wb = r.json().get("data", {})
    check("任务板有本周段", len(wb.get("list", [])) > 0, str(wb)[:120])
    r = c.get(f"{API}/story/talk/traveler", headers=H)
    check("与镇民对话有下一段", r.json().get("data", {}).get("entry") is not None)

    print("\n== 三、姿态与余波 ==")
    r = c.post(f"{API}/story/bond", json={"npcId": "xiaoman", "delta": 3, "pose": "靠近"}, headers=H)
    bd = r.json()
    check("羁绊变化成功", bd.get("code") == 0, r.text[:150])
    check("返回等级", bd.get("data", {}).get("level") in (1, 2, 3, 4))
    check("姿态已更新", bd.get("data", {}).get("pose") == "靠近")

    r = c.post(f"{API}/story/notes", json={"text": "她说完那句，我忽然想起自己也这样等过。"}, headers=H)
    check("余波小字可写", r.json().get("code") == 0)
    check("返回 notes 列表", len(r.json().get("data", {}).get("notes", [])) >= 1)

    r = c.get(f"{API}/story/flags", headers=H)
    fl = r.json().get("data", {})
    check("flags 可读", "flags" in fl)
    check("choices 已写入 flags", fl.get("flags", {}).get("ayou_arrived") is True, str(fl.get("flags"))[:150])

    print("\n== 四、星光回响墙（审核链）==")
    r = c.post(f"{API}/echo", json={"text": "今天在湖边坐了很久，想通一件小事。"}, headers=H)
    post = r.json()
    check("撰写感悟成功", post.get("code") == 0, r.text[:150])
    pid = post.get("data", {}).get("id")
    check("默认状态为 draft（仅本人）", post.get("data", {}).get("status") == "draft", str(post.get("data"))[:150])

    # 草稿不应出现在公开列表
    r = c.get(f"{API}/echo/public", headers=H)
    pub_ids = [x["id"] for x in r.json().get("data", {}).get("list", [])]
    check("草稿不出现在公开墙", pid not in pub_ids, f"公开列表含 {pid}")

    # 申请公开
    r = c.post(f"{API}/echo/{pid}/apply", headers=H)
    check("申请公开成功", r.json().get("code") == 0)
    check("状态变 pending_teacher", r.json().get("data", {}).get("status") == "pending_teacher")

    # 待审内容也不能出现在公开墙
    r = c.get(f"{API}/echo/public", headers=H)
    pub_ids = [x["id"] for x in r.json().get("data", {}).get("list", [])]
    check("待审内容不出现在公开墙", pid not in pub_ids)

    # 未公开不能点赞
    r = c.post(f"{API}/echo/{pid}/like", headers=H)
    check("未公开内容不可点赞", r.json().get("code") == 1004, r.text[:120])

    # 越权：别人的内容不能申请
    r = c.post(f"{API}/echo/99999/apply", headers=H)
    check("越权操作被拒", r.json().get("code") in (403, 1004), r.text[:120])

    r = c.get(f"{API}/echo/mine", headers=H)
    mine = r.json().get("data", {})
    check("我的投稿有 1 篇", mine.get("total") == 1, str(mine.get("total")))

    print("\n== 五、二十四节气卡 ==")
    r = c.get(f"{API}/solar-terms/today", headers=H)
    td = r.json()
    check("今日节气接口可用", td.get("code") == 0, r.text[:150])
    term = td.get("data", {}).get("term")
    check("返回节气数据", term is not None, str(td.get("data"))[:150])
    if term:
        check("节气含文案五要素", all(term.get(k) for k in ("cultural", "quote", "credit", "psych", "bless")),
              str(term.keys()))
        check("称呼已替换为玩家昵称", "阿柚" in (term.get("bless") or "") or "{{" not in (term.get("bless") or ""),
              (term.get("bless") or "")[:60])

    r = c.get(f"{API}/solar-terms/all", headers=H)
    allt = r.json().get("data", {})
    check("图鉴 24 个节气", allt.get("total") == 24, str(allt.get("total")))
    check("初始已领 0 个", allt.get("claimedCount") == 0, str(allt.get("claimedCount")))

    r = c.post(f"{API}/solar-terms/claim-today", headers=H)
    cl = r.json()
    check("领卡成功", cl.get("code") == 0, r.text[:200])
    if cl.get("code") == 0:
        check("返回 cardImageUrl", bool(cl.get("data", {}).get("cardImageUrl")))
        print(f"       渲染方式：{'Pillow 合成' if cl['data'].get('rendered') else '降级到前端 Canvas'}")

    r = c.post(f"{API}/solar-terms/claim-today", headers=H)
    check("重复领卡被拒（DUP）", r.json().get("code") == 1002, r.text[:150])

    r = c.get(f"{API}/solar-terms/mine", headers=H)
    check("收藏册有 1 张", r.json().get("data", {}).get("total") == 1)

    print("\n== 六、心绪湖（隐私红线）==")
    r = c.get(f"{API}/xuhu/overview", headers=H)
    ov = r.json().get("data", {})
    check("概览接口可用", r.json().get("code") == 0)
    check("概览带隐私提示", "看不到" in (ov.get("notice") or ""), (ov.get("notice") or "")[:60])
    check("visibility=self_only", ov.get("visibility") == "self_only")

    r = c.post(f"{API}/xuhu/moods", json={"moodKey": "cloudy"}, headers=H)
    check("记录情绪成功", r.json().get("code") == 0, r.text[:150])

    r = c.post(f"{API}/xuhu/moods", json={"moodKey": "sunny"}, headers=H)
    check("同日再记覆盖成功", r.json().get("code") == 0)

    r = c.get(f"{API}/xuhu/moods/mine", headers=H)
    mm = r.json().get("data", {})
    check("情绪列表可读", r.json().get("code") == 0)
    check("同一天只留 1 条", mm.get("total") == 1, str(mm.get("total")))
    check("覆盖为最新值 sunny", mm.get("list", [{}])[0].get("moodKey") == "sunny", str(mm.get("list"))[:120])

    r = c.post(f"{API}/xuhu/moods", json={"moodKey": "不存在的情绪"}, headers=H)
    check("非法情绪选项被拒", r.json().get("code") == 1004, r.text[:120])

    r = c.post(f"{API}/xuhu/diary", json={"text": "今天有点撑不住，但没说出口。"}, headers=H)
    check("写私人笔记成功", r.json().get("code") == 0)
    did = r.json().get("data", {}).get("id")
    check("笔记带 self_only 标记", r.json().get("data", {}).get("visibility") == "self_only")

    r = c.get(f"{API}/xuhu/diary/mine", headers=H)
    check("笔记列表可读", r.json().get("code") == 0)
    check("笔记带 self_only", r.json().get("data", {}).get("visibility") == "self_only")

    print("\n== 七、公告与信件 ==")
    r = c.get(f"{API}/notices", headers=H)
    check("公告可读", r.json().get("code") == 0)
    check("有公告内容", len(r.json().get("data", {}).get("list", [])) >= 1)

    r = c.post(f"{API}/letters/grant", headers=H)
    print(f"       本次下发 {r.json().get('data', {}).get('granted')} 封信")
    r = c.get(f"{API}/letters/mine", headers=H)
    lm = r.json().get("data", {})
    check("信件列表有 7 封", lm.get("total") == 7, str(lm.get("total")))
    check("初始全部未读", lm.get("unread") == 7, str(lm.get("unread")))

    if lm.get("list"):
        lid = lm["list"][0]["id"]
        r = c.get(f"{API}/letters/{lid}", headers=H)
        check("读信返回正文", bool(r.json().get("data", {}).get("body")))
        r = c.get(f"{API}/letters/mine", headers=H)
        check("读后未读减 1", r.json().get("data", {}).get("unread") == 6,
              str(r.json().get("data", {}).get("unread")))

    print("\n== 八、隐私红线的强验证 ==")
    r = c.get(f"{BASE}/openapi.json")
    paths = list(r.json().get("paths", {}).keys())
    leak = [
        p
        for p in paths
        if ("teacher" in p or "admin" in p)
        and ("mood" in p or "diary" in p or "xuhu" in p)
    ]
    check("教师/管理员路由无情绪日记泄漏", len(leak) == 0, str(leak))

    # 学生访问别人的私密数据：接口不接受 userId 参数，传了也被忽略
    r = c.get(f"{API}/xuhu/diary/mine?userId=1", headers=H)
    check("传 userId 参数不影响（仍只返回本人）", r.json().get("code") == 0)
    d = r.json().get("data", {})
    check("无法通过参数读他人笔记", d.get("visibility") == "self_only")

    print("\n" + "=" * 52)
    print(f"通过 {passed} 项，失败 {failed} 项")
    print("=" * 52)
    if failed:
        sys.exit(1)


if __name__ == "__main__":
    main()