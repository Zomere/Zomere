"""建库与初始化数据。

用法：
  python -m app.init_db          # 建库 + 建表
  python -m app.init_db --seed   # 建库 + 建表 + 灌开发种子数据
"""
import hashlib
import sys

from sqlalchemy import create_engine, text

from app.core.config import get_settings
from app.core.database import Base, SessionLocal, engine
from app import models  # noqa: F401  —— 注册所有表


def ensure_database() -> None:
    """库不存在时自动建库（utf8mb4）。"""
    settings = get_settings()
    srv = create_engine(settings.server_url, isolation_level="AUTOCOMMIT")
    with srv.connect() as conn:
        conn.execute(
            text(
                f"CREATE DATABASE IF NOT EXISTS `{settings.db_name}` "
                f"DEFAULT CHARACTER SET {settings.db_charset} "
                f"COLLATE {settings.db_charset}_unicode_ci"
            )
        )
    srv.dispose()
    print(f"[OK] 数据库 {settings.db_name} 就绪")


def create_tables() -> None:
    Base.metadata.create_all(bind=engine)
    print(f"[OK] 已建表：{len(Base.metadata.tables)} 张")
    ensure_columns()


# ───────────────────── 轻量列迁移 ─────────────────────
#
# 为什么需要这个：Base.metadata.create_all() 只建**新表**，不会给已存在的表加列。
# 团队里其他人拉到新代码后，模型里有 saved_at 但库里没有这一列，
# 一查 capsules 就报 Unknown column —— 表现为「代码没坏、但接口 500」。
# 引入 Alembic 对当前阶段过重，这里用「检查缺列则 ALTER」的幂等做法兜住。
#
# 约定：新增列时在 ADDED_COLUMNS 里登记一行，并在模型里同步加字段。
# 只做「加列」，不做改类型/删列（那些有数据丢失风险，需人工决定）。
ADDED_COLUMNS: list[tuple[str, str, str]] = [
    # (表名, 列名, ALTER 语句里的列定义)
    (
        "capsules",
        "saved_at",
        "VARCHAR(32) NULL AFTER open_at",
    ),
    # 2026-12-11 联调发现：教师端字段与批改/感悟字段未登记，
    # 旧库升级会报 Unknown column；全新库由 create_all 建全，不受影响。
    ("users", "employee_no", "VARCHAR(32) NULL AFTER active"),
    ("users", "phone", "VARCHAR(32) NULL AFTER employee_no"),
    ("users", "email", "VARCHAR(128) NULL AFTER phone"),
    ("users", "password_hash", "VARCHAR(128) NULL AFTER email"),
    ("users", "last_login_at", "DATETIME NULL AFTER password_hash"),
    ("submissions", "score", "INT NULL AFTER submitted_at"),
    ("submissions", "grade", "VARCHAR(16) NULL AFTER score"),
    ("submissions", "revise_count", "INT NOT NULL DEFAULT 0 AFTER grade"),
    ("submissions", "review_history", "JSON NULL AFTER revise_count"),
    ("echo_posts", "scope", "VARCHAR(16) NOT NULL DEFAULT 'class' AFTER reviewed_at"),
]


def ensure_columns() -> None:
    """补齐模型新增、但旧库缺失的列（幂等，可反复执行）。"""
    from sqlalchemy import inspect

    insp = inspect(engine)
    existing_tables = set(insp.get_table_names())
    added: list[str] = []

    with engine.begin() as conn:
        for table, column, ddl in ADDED_COLUMNS:
            if table not in existing_tables:
                continue  # 表还没建，create_all 已按最新模型建好
            cols = {c["name"] for c in insp.get_columns(table)}
            if column in cols:
                continue
            conn.execute(text(f"ALTER TABLE `{table}` ADD COLUMN `{column}` {ddl}"))
            added.append(f"{table}.{column}")

    if added:
        print(f"[OK] 已补齐缺失列：{', '.join(added)}")
    else:
        print("[OK] 表结构已是最新，无需补列")


def seed() -> None:
    """开发期种子数据：一个班级、一个教师、一个学生、几道题。"""
    from datetime import datetime, timedelta

    from sqlalchemy import select

    from app.models import (
        Assignment,
        Class,
        ClassRoster,
        ClassTeacher,
        Notice,
        Question,
        User,
    )

    db = SessionLocal()
    try:
        if not db.scalar(select(Class).where(Class.class_id == "DEMO-01")):
            db.add(Class(class_id="DEMO-01", name="演示班", grade="大一"))

        teacher = db.scalar(select(User).where(User.openid == "dev_teacher"))
        if not teacher:
            teacher = User(
                openid="dev_teacher",
                role="teacher",
                real_name="演示教师",
                nick="演示教师",
                class_id="DEMO-01",
            )
            db.add(teacher)
            db.flush()
            db.add(ClassTeacher(class_id="DEMO-01", user_id=teacher.id))

        # 演示管理员/技术维护账号：teacher-auth/login 的 demo123 回退按角色找现成用户，
        # 库里没有 admin/tech 行时这两个演示账号会报"账号或密码不正确"。
        for _role, _openid, _name in (
            ("admin", "dev_admin", "演示管理员"),
            ("tech", "dev_tech", "演示技术维护"),
        ):
            if not db.scalar(select(User).where(User.openid == _openid)):
                db.add(
                    User(openid=_openid, role=_role, real_name=_name, nick=_name)
                )

        student = db.scalar(
            select(User).where(User.student_no == "2025001", User.class_id == "DEMO-01")
        )
        if not student:
            # openid 用与前端登录完全相同的派生规则（mock_sha256("qgz:register:班级:学号")），
            # 否则种子账号会占住学号（注册报 DUP），而真实登录又对不上 openid（401），
            # 形成"注册被拒、登录无门"的死锁。teacher 种子不受影响（走 dev 专用登录）。
            _digest = hashlib.sha256("qgz:register:DEMO-01:2025001".encode()).hexdigest()
            student = User(
                openid="mock_" + _digest[:28],
                student_no="2025001",
                class_id="DEMO-01",
                real_name="样例学生",
                role="student",
                nick="小林",
                hero_id="m01",
            )
            db.add(student)

        if not db.scalar(
            select(ClassRoster).where(
                ClassRoster.class_id == "DEMO-01", ClassRoster.student_no == "2025001"
            )
        ):
            db.add(
                ClassRoster(
                    class_id="DEMO-01",
                    class_name="演示班",
                    student_no="2025001",
                    name="样例学生",
                )
            )
            db.add(
                ClassRoster(
                    class_id="DEMO-01",
                    class_name="演示班",
                    student_no="2025002",
                    name="样例学生二",
                )
            )

        # 十四星塔示例题（每颗星一道，与前端 QUIZ_BANK 格式一致）
        towers = [
            ("01", "自我认知", "看清「一次表现」和「全部的我」，下面哪种说法更接近自我认知？",
             ["一次考砸说明我什么都不行", "一次考砸只是一次没考好", "我永远不可能进步"], 1,
             "一次表现只是枝叶上的一片叶，树还是那棵树。"),
            ("02", "情绪识别", "心里堵得慌但说不清是什么，最合适的第一步是？",
             ["先压下去，继续做事", "给这份感受起个名字", "告诉自己不该有情绪"], 1,
             "能命名，才有机会理解。说不清时，先试着给它一个名字。"),
            ("03", "压力应对", "面对一件迟迟不敢开始的任务，更有效的做法是？",
             ["等状态好了再开始", "把它拆成五分钟能做完的一小步", "先做别的转移注意"], 1,
             "先照顾好土和水，苗才长得起来。拆小，是让行动重新开始的方式。"),
            ("04", "人际边界", "朋友反复找你倾诉同一件事，你也累了。更合适的是？",
             ["一直听着，怕他觉得我不够朋友", "说出自己的状态，同时保留关心", "干脆躲开不回复"], 1,
             "关心别人和照顾自己不必二选一，说出来反而是关系能长久的方式。"),
        ]
        for term, topic, q, opts, ans, exp in towers:
            qid = f"tower_{term}_01"
            if not db.scalar(select(Question).where(Question.q_id == qid)):
                db.add(
                    Question(
                        q_id=qid,
                        source="tower",
                        term=term,
                        topic=topic,
                        question=q,
                        options=opts,
                        answer=ans,
                        explain=exp,
                        version=1,
                    )
                )

        # NPC 对话内嵌题（挂在剧情节点上）
        npc_qs = [
            (
                "npcq_xm_a5",
                "XM1_A_05",
                "xiaoman",
                "人际沟通",
                "小满说「阿柚好像不太想理我」。你手上还拿着自己没做完的事，你会怎么接？",
                [
                    "先问一句「你俩之间发生什么了？」，听她讲完",
                    "说「别想太多，她不至于」，先把事情带过去",
                    "说「我自己的事也忙不完」，转身去做自己的",
                    "什么也不说，等她自己缓过来",
                ],
                0,
                "先听她把事情讲完，等于告诉她「你的感受我接住了」。急着安慰或急着走开，都会让她觉得这件事不值得被认真对待。",
                1,
            ),
            (
                "npcq_xingye_c2",
                "XM1_E_02",
                "xingye",
                "情绪管理",
                "星野说「我今天其实特别累，可还是先给客人做了咖啡」。你听出了什么？",
                [
                    "她在抱怨客人太多",
                    "她在用照顾别人的方式，绕开自己的累",
                    "她只是随口说说，不必在意",
                    "她希望你替她做完剩下的活",
                ],
                1,
                "用照顾别人来绕开自己的累，是一种很常见也很容易被忽略的方式。",
                1,
            ),
        ]
        for qid, event, npc_id, topic, q, opts, ans, exp, week in npc_qs:
            if not db.scalar(select(Question).where(Question.q_id == qid)):
                db.add(
                    Question(
                        q_id=qid,
                        source="npc",
                        week=week,
                        event_id=event,
                        npc_id=npc_id,
                        topic=topic,
                        question=q,
                        options=opts,
                        answer=ans,
                        explain=exp,
                        version=1,
                    )
                )

        if not db.scalar(select(Assignment).where(Assignment.a_id == "hw_w07")):
            db.add(
                Assignment(
                    a_id="hw_w07",
                    class_id="DEMO-01",
                    title="写给一周后的自己",
                    desc="这一周你在栖光镇经历了什么？写 3~5 句话给一周后的自己，说说你想守住的一件小事。",
                    term="01",
                    type="text",
                    status="published",
                    released_at=datetime.now() - timedelta(days=2),
                    deadline=datetime.now() + timedelta(days=5),
                    created_by=teacher.id if teacher else None,
                )
            )

        if not db.scalar(select(Notice).where(Notice.title == "关于本周限时任务的提醒")):
            db.add(
                Notice(
                    class_id="DEMO-01",
                    title="关于本周限时任务的提醒",
                    body="本周剧情答题周日 24:00 失效，失效后不可补做，请及时完成。",
                    from_role="任课教师",
                )
            )

        db.commit()
        print("[OK] 种子数据已写入")
        seed_content()
    finally:
        db.close()


def seed_content() -> None:
    """导入内容数据：52 周剧情段、24 节气文案、七封信件模板。

    数据来源是前端已定稿的 JSON（由 `utils/story-state.js`、`utils/solar-terms.js`、
    `mock/story/letters.js` 导出），**不在这里另编文案**——接口文档 4.7 明确要求
    节气文案直接导入主表。
    """
    import json
    from pathlib import Path

    from sqlalchemy import select

    from app.models import SolarTerm, StoryEvent

    data_dir = Path(__file__).resolve().parent / "data"
    db = SessionLocal()
    try:
        # ── 24 节气文案 ──
        p = data_dir / "solar_terms.json"
        if p.exists():
            terms = json.loads(p.read_text(encoding="utf-8"))
            added = 0
            for t in terms:
                tid = str(t.get("id"))
                if db.scalar(select(SolarTerm).where(SolarTerm.term_id == tid)):
                    continue
                db.add(
                    SolarTerm(
                        term_id=tid,
                        name=t.get("name") or "",
                        month=int(t.get("month") or 1),
                        day=int(t.get("day") or 1),
                        img=t.get("img"),
                        cultural=t.get("cultural"),
                        quote=t.get("quote"),
                        credit=t.get("credit"),
                        psych=t.get("psych"),
                        bless=t.get("bless"),
                    )
                )
                added += 1
            db.commit()
            print(f"[OK] 节气文案 {added} 条（主表共 {len(terms)} 条）")

        # ── 52 周剧情段 ──
        # W52 特序：先选路线，再公共对话 → 七封信 → 尾声
        seg_override = {"W52": ["S03", "S01", "S02", "S04", "S05"]}

        p = data_dir / "events_year.json"
        if p.exists():
            rows = json.loads(p.read_text(encoding="utf-8"))
            if not db.scalar(select(StoryEvent).limit(1)):
                # 排序：周顺序 → 周内段顺序（W52 用特序）
                def sort_key(r):
                    wk_code = (r.get("week") or "W00").split(".")[0] if "." in (r.get("week") or "") else r.get("week") or "W00"
                    seg = (r.get("id") or "").split(".")[-1]
                    try:
                        wn = int(str(wk_code).lstrip("W") or 0)
                    except ValueError:
                        wn = 0
                    ov = seg_override.get(wk_code)
                    if ov and seg in ov:
                        si = ov.index(seg)
                    else:
                        try:
                            si = int(seg.lstrip("S") or 0)
                        except ValueError:
                            si = 99
                    return (wn, si)

                rows_sorted = sorted(rows, key=sort_key)
                for idx, r in enumerate(rows_sorted):
                    wk = r.get("week") or ""
                    wk_num = None
                    try:
                        wk_num = int(str(wk).lstrip("W") or 0) or None
                    except ValueError:
                        wk_num = None
                    db.add(
                        StoryEvent(
                            event_id=r.get("id"),
                            title=(r.get("title") or "")[:255],
                            week=wk_num,
                            week_code=str(wk).split(".")[0] if wk else None,
                            location=r.get("location"),
                            entry=r.get("entry"),
                            is_year=True,
                            order_idx=idx,
                        )
                    )
                db.commit()
                print(f"[OK] 剧情段 {len(rows_sorted)} 条已导入并排好顺序")
            else:
                print("[SKIP] 剧情段已存在，跳过")

        # ── 番外 XM1 线（8 段，非 52 周主线） ──
        xm1 = [
            ("EVT_XM1_P", "花圃边的小满", 5, "square"),
            ("EVT_XM1_P2", "星野随口的一句话", 5, "cafe"),
            ("EVT_XM1_A", "柜台后的陌生女孩", 7, "cafe"),
            ("EVT_XM1_A3", "工坊门口的水果袋", 7, "workshop"),
            ("EVT_XM1_B", "试灯夜之前", 8, "workshop"),
            ("EVT_XM1_E", "两周后，星野擦着杯子", 12, "cafe"),
            ("EVT_XM1_F", "镇口送别阿柚", 15, "square"),
            ("EVT_XM1_SAFE", "和阿达坐一会儿", None, "traveler"),
        ]
        added = 0
        for i, (eid, title, wk, loc) in enumerate(xm1):
            if db.scalar(select(StoryEvent).where(StoryEvent.event_id == eid)):
                continue
            db.add(
                StoryEvent(
                    event_id=eid,
                    title=title,
                    week=wk,
                    week_code=f"W{wk:02d}" if wk else None,
                    location=loc,
                    entry=f"{eid}#1",
                    is_year=False,
                    order_idx=10000 + i,
                )
            )
            added += 1
        db.commit()
        if added:
            print(f"[OK] 番外剧情 {added} 段")

        # ── 信件模板数量提示 ──
        p = data_dir / "letters.json"
        if p.exists():
            letters = json.loads(p.read_text(encoding="utf-8"))
            print(f"[OK] 信件模板 {len(letters)} 封就绪（用户侧按需补发）")
    finally:
        db.close()


def main() -> None:
    ensure_database()
    create_tables()
    if "--seed" in sys.argv:
        seed()


if __name__ == "__main__":
    main()