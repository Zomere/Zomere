"""数据模型。

依据：
- `docs/后端/栖光镇后端接口说明文档.md` 第三节「数据模型建议」
- 前端实际字段：utils/score.js、utils/quiz-state.js、utils/npc-quiz.js、
  utils/story-state.js、utils/bond.js、mock/assignments.js
- 教师端需求确认单 V2.0（12 类 164 项）中本期需要的字段

隐私实现约定（接口文档第五节，物理隔离）：
- mood_logs / diary 只在 student 侧接口中出现，且 userId 只从 token 取；
- 任何 teacher/admin 路由不得 import 这两张表。
"""
from datetime import datetime, date

from sqlalchemy import (
    BigInteger,
    Boolean,
    Date,
    DateTime,
    Float,
    ForeignKey,
    Index,
    Integer,
    JSON,
    SmallInteger,
    String,
    Text,
    UniqueConstraint,
    func,
)
from sqlalchemy.orm import Mapped, mapped_column

from app.core.database import Base


class TimestampMixin:
    created_at: Mapped[datetime] = mapped_column(
        DateTime, server_default=func.now(), nullable=False
    )
    updated_at: Mapped[datetime] = mapped_column(
        DateTime, server_default=func.now(), onupdate=func.now(), nullable=False
    )


# ───────────────────────── 账号与名册 ─────────────────────────


class User(Base, TimestampMixin):
    """用户表。学生/教师/管理员共用一套账号，用 role 区分可见范围。"""

    __tablename__ = "users"

    id: Mapped[int] = mapped_column(BigInteger, primary_key=True, autoincrement=True)
    openid: Mapped[str | None] = mapped_column(String(64), unique=True, index=True)
    student_no: Mapped[str | None] = mapped_column(String(32), index=True)
    class_id: Mapped[str | None] = mapped_column(String(64), index=True)
    role: Mapped[str] = mapped_column(String(16), default="student", nullable=False)
    real_name: Mapped[str | None] = mapped_column(String(64))
    nick: Mapped[str | None] = mapped_column(String(32))
    hero_id: Mapped[str | None] = mapped_column(String(16))
    avatar: Mapped[str | None] = mapped_column(String(255))
    motto: Mapped[str | None] = mapped_column(String(255))
    # 消息提醒开关 / 深色模式（S-A-03/07）
    notify_on: Mapped[bool] = mapped_column(Boolean, default=True, nullable=False)
    dark_mode: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)
    # 在学状态（A7）：1 在学 / 0 已退出
    active: Mapped[bool] = mapped_column(Boolean, default=True, nullable=False)

    # ── 教师端管理所需（需求单 N2 基本信息 / N5 重置密码 / N10 最近登录）──
    employee_no: Mapped[str | None] = mapped_column(String(32), index=True)
    phone: Mapped[str | None] = mapped_column(String(32))
    email: Mapped[str | None] = mapped_column(String(128))
    # 账号密码登录模式才用；微信登录模式下为空
    password_hash: Mapped[str | None] = mapped_column(String(128))
    last_login_at: Mapped[datetime | None] = mapped_column(DateTime)

    __table_args__ = (
        UniqueConstraint("student_no", "class_id", name="uq_user_student_class"),
    )


class ClassRoster(Base, TimestampMixin):
    """班级名册白名单。注册时比对 studentNo + 姓名，防编造学号入场。"""

    __tablename__ = "class_roster"

    id: Mapped[int] = mapped_column(BigInteger, primary_key=True, autoincrement=True)
    class_id: Mapped[str] = mapped_column(String(64), index=True, nullable=False)
    class_name: Mapped[str | None] = mapped_column(String(128))
    student_no: Mapped[str] = mapped_column(String(32), nullable=False)
    name: Mapped[str] = mapped_column(String(64), nullable=False)
    imported_at: Mapped[datetime] = mapped_column(
        DateTime, server_default=func.now(), nullable=False
    )
    imported_by: Mapped[int | None] = mapped_column(BigInteger)

    __table_args__ = (
        UniqueConstraint("class_id", "student_no", name="uq_roster_class_student"),
    )


class Class(Base, TimestampMixin):
    """班级。教师与班级的授课关系见表 ClassTeacher。"""

    __tablename__ = "classes"

    id: Mapped[int] = mapped_column(BigInteger, primary_key=True, autoincrement=True)
    class_id: Mapped[str] = mapped_column(String(64), unique=True, nullable=False)
    name: Mapped[str] = mapped_column(String(128), nullable=False)
    grade: Mapped[str | None] = mapped_column(String(32))


class ClassTeacher(Base, TimestampMixin):
    """教师-班级授课关系。决定任课教师能看到哪些班（A9 / K1）。"""

    __tablename__ = "class_teacher"

    id: Mapped[int] = mapped_column(BigInteger, primary_key=True, autoincrement=True)
    class_id: Mapped[str] = mapped_column(String(64), index=True, nullable=False)
    user_id: Mapped[int] = mapped_column(BigInteger, index=True, nullable=False)

    __table_args__ = (
        UniqueConstraint("class_id", "user_id", name="uq_classteacher"),
    )


# ───────────────────────── 个人档案 ─────────────────────────


class Profile(Base, TimestampMixin):
    """个人档案（非隐私部分）。

    ★ 2026-11-25 拆分：原来本表同时承载「一年之约目标」与「多节点自评」，
    而 profile 是管理员可读的通用档案表 —— 自评分属私人内容，写在里面等于
    留了一条管理端可透出的后门。现把隐私部分迁到 SelfEval（见下），
    本表只保留可公开的档案字段。
    """

    __tablename__ = "profile"

    user_id: Mapped[int] = mapped_column(BigInteger, primary_key=True)
    goal_text: Mapped[str | None] = mapped_column(Text)


class SelfEval(Base, TimestampMixin):
    """一年之约的多节点自评（★ 隐私：仅学生本人可见）。

    ★ 隐私红线（学校确认稿 E3 + 本轮明确要求）：
        自评分、情绪记录、私人日记三位一体，**教师与管理员均无查看权限**。
        本表与 mood_logs / diary 同级对待：
          · 唯一访问入口必须收敛在 app/api/xuhu.py（或本表的专用只读封装）
          · teacher_service.py / admin.py 不得 import 本表，不得 JOIN 本表
          · 守门断言散在 e2e_student_full.py / e2e_stats_badges_pending.py
        学校原稿提过「管理员可看全局、可提取词云」，但本轮口径已改为
        「仅学生本人可见，教师和管理员均无查看权限」，以本轮为准。

    结构：self_eval_nodes = [{node:'attitude', score:7, at:1699999999000}]
    """

    __tablename__ = "self_eval"

    user_id: Mapped[int] = mapped_column(BigInteger, primary_key=True)
    self_eval_nodes: Mapped[list | None] = mapped_column(JSON)


class Capsule(Base, TimestampMixin):
    """时间胶囊（S-H-05）。"""

    __tablename__ = "capsules"

    id: Mapped[int] = mapped_column(BigInteger, primary_key=True, autoincrement=True)
    user_id: Mapped[int] = mapped_column(BigInteger, index=True, nullable=False)
    text: Mapped[str] = mapped_column(Text, nullable=False)
    open_at: Mapped[datetime | None] = mapped_column(DateTime)
    # 封存日期（学生自己看到的那个日期，如 2026.11.25）。
    # 2026-11-25 补：此前只有 created_at（服务器入库时间），前端回显会退化成
    # 服务器时间格式，同一个胶囊本地显示 2026.11.25、服务端显示 2026-11-25 16:10:27。
    # 用 String 而非 Date 是刻意保留学生端原始写法（含分隔符），避免二次格式化失真。
    saved_at: Mapped[str | None] = mapped_column(String(32))
    opened: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)


class Bond(Base, TimestampMixin):
    """羁绊值。前端四级：0-19 初识 / 20-44 熟识 / 45-69 挚友 / 70-100 同行者。"""

    __tablename__ = "bonds"

    user_id: Mapped[int] = mapped_column(BigInteger, primary_key=True)
    npc_id: Mapped[str] = mapped_column(String(32), primary_key=True)
    points: Mapped[int] = mapped_column(Integer, default=0, nullable=False)

    @staticmethod
    def level_of(points: int) -> int:
        if points >= 70:
            return 4
        if points >= 45:
            return 3
        if points >= 20:
            return 2
        return 1


# ───────────────────────── 剧情与答题 ─────────────────────────


class StoryState(Base, TimestampMixin):
    """剧情节点完成状态。签到不单设，绑定当周剧情完成（M1 / D2 / L12）。"""

    __tablename__ = "story_state"

    id: Mapped[int] = mapped_column(BigInteger, primary_key=True, autoincrement=True)
    user_id: Mapped[int] = mapped_column(BigInteger, index=True, nullable=False)
    event_id: Mapped[str] = mapped_column(String(64), nullable=False)
    week: Mapped[int | None] = mapped_column(SmallInteger, index=True)
    term: Mapped[str | None] = mapped_column(String(8))
    node_state: Mapped[str | None] = mapped_column(String(32))
    choices: Mapped[dict | None] = mapped_column(JSON)
    done_at: Mapped[datetime | None] = mapped_column(DateTime)

    __table_args__ = (
        UniqueConstraint("user_id", "event_id", name="uq_story_user_event"),
    )


class StoryProgress(Base, TimestampMixin):
    """剧情进度主表：存"共享事实表 + 姿态 + 余波小字"。

    对应前端 `utils/story-state.js` 的本地状态对象。之所以单独建一张表而不是
    塞进 story_state：story_state 是按事件一行（event_id 维度），而这里的 flags
    是整份玩家状态（键值对维度），两者粒度不同。

    flags    ≈ DEFAULTS 里的字段（ayou_arrived / xm_confessed / bond_xiaoman_pose …）
    notes    = 余波体感小字，最新在前，最多 6 条
    last_event = 最后完成的剧情段，用于"继续故事"
    """

    __tablename__ = "story_progress"

    user_id: Mapped[int] = mapped_column(BigInteger, primary_key=True)
    flags: Mapped[dict | None] = mapped_column(JSON)
    notes: Mapped[list | None] = mapped_column(JSON)
    last_event: Mapped[str | None] = mapped_column(String(64))
    current_week: Mapped[int | None] = mapped_column(SmallInteger)


class StoryEvent(Base, TimestampMixin):
    """剧情段注册表（52 周主线 + 番外）。

    由前端 `mock/story/events_year.js`（237 段）与 `events.js`（含 XM1 番外）
    导入。服务端据此算"下一段该播哪一段"，前端不再自己推顺序。
    """

    __tablename__ = "story_events"

    id: Mapped[int] = mapped_column(BigInteger, primary_key=True, autoincrement=True)
    event_id: Mapped[str] = mapped_column(String(64), unique=True, nullable=False)
    title: Mapped[str] = mapped_column(String(255), nullable=False)
    week: Mapped[int | None] = mapped_column(SmallInteger, index=True)
    week_code: Mapped[str | None] = mapped_column(String(8))
    location: Mapped[str | None] = mapped_column(String(32), index=True)
    entry: Mapped[str | None] = mapped_column(String(64))
    is_year: Mapped[bool] = mapped_column(Boolean, default=True, nullable=False)
    # 全局播放顺序，由导入脚本按"周顺序 + 周内段顺序（W52 特序）"算好写入
    order_idx: Mapped[int] = mapped_column(Integer, index=True, default=0, nullable=False)


class Question(Base, TimestampMixin):
    """题库主表。source: tower（十四星塔）/ npc（对话内嵌）/ midterm（期中考核）。

    教师端 B3/B5/B6/B7/B8：题面、选项、正确答案与解析、所属关卡与知识点、版本。
    """

    __tablename__ = "questions"

    id: Mapped[int] = mapped_column(BigInteger, primary_key=True, autoincrement=True)
    q_id: Mapped[str] = mapped_column(String(64), unique=True, nullable=False)
    source: Mapped[str] = mapped_column(String(16), index=True, nullable=False)
    term: Mapped[str | None] = mapped_column(String(8), index=True)      # '01'~'14'
    week: Mapped[int | None] = mapped_column(SmallInteger, index=True)
    event_id: Mapped[str | None] = mapped_column(String(64))             # NPC 题关联剧情节点
    npc_id: Mapped[str | None] = mapped_column(String(32))
    topic: Mapped[str | None] = mapped_column(String(64))                # 知识点
    question: Mapped[str] = mapped_column(Text, nullable=False)
    options: Mapped[list] = mapped_column(JSON, nullable=False)
    answer: Mapped[int] = mapped_column(SmallInteger, nullable=False)
    explain: Mapped[str | None] = mapped_column(Text)
    version: Mapped[int] = mapped_column(Integer, default=1, nullable=False)
    enabled: Mapped[bool] = mapped_column(Boolean, default=True, nullable=False)


class QuizRecord(Base, TimestampMixin):
    """答题记录。唯一约束 (user_id, q_id) 天然实现"重复提交返回 DUP"。

    教师端 B2/B3/B4/B9/B10：完成时间、所选答案、对错、重答次数、单题用时。
    """

    __tablename__ = "quiz_records"

    id: Mapped[int] = mapped_column(BigInteger, primary_key=True, autoincrement=True)
    user_id: Mapped[int] = mapped_column(BigInteger, index=True, nullable=False)
    q_id: Mapped[str] = mapped_column(String(64), index=True, nullable=False)
    source: Mapped[str] = mapped_column(String(16), index=True, nullable=False)
    term: Mapped[str | None] = mapped_column(String(8))
    week: Mapped[int | None] = mapped_column(SmallInteger)
    answer: Mapped[int | None] = mapped_column(SmallInteger)
    correct: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)
    tries: Mapped[int] = mapped_column(Integer, default=1, nullable=False)
    duration_ms: Mapped[int | None] = mapped_column(Integer)   # 单题用时 B10
    pushed_at: Mapped[datetime | None] = mapped_column(DateTime)
    answered_at: Mapped[datetime] = mapped_column(
        DateTime, server_default=func.now(), nullable=False
    )
    expired: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)

    __table_args__ = (
        UniqueConstraint("user_id", "q_id", name="uq_quiz_user_qid"),
        Index("ix_quiz_user_source", "user_id", "source"),
    )


class WeeklyTask(Base, TimestampMixin):
    """周度限时任务。deadline 存服务端，判定一律以服务端时间为准。"""

    __tablename__ = "weekly_tasks"

    id: Mapped[int] = mapped_column(BigInteger, primary_key=True, autoincrement=True)
    term_id: Mapped[str] = mapped_column(String(16), default="2025-2026-1", nullable=False)
    week: Mapped[int] = mapped_column(SmallInteger, nullable=False)
    question_ids: Mapped[list] = mapped_column(JSON, nullable=False)
    deadline: Mapped[datetime] = mapped_column(DateTime, nullable=False)
    status: Mapped[str] = mapped_column(String(16), default="open", nullable=False)

    __table_args__ = (
        UniqueConstraint("term_id", "week", name="uq_weekly_task"),
    )


# ───────────────────────── 作业（行动工坊） ─────────────────────────


class Assignment(Base, TimestampMixin):
    """作业。由任课教师激活发布（F2 / L11），截止时间可灵活调整（F6）。"""

    __tablename__ = "assignments"

    id: Mapped[int] = mapped_column(BigInteger, primary_key=True, autoincrement=True)
    a_id: Mapped[str] = mapped_column(String(64), unique=True, nullable=False)
    class_id: Mapped[str] = mapped_column(String(64), index=True, nullable=False)
    title: Mapped[str] = mapped_column(String(255), nullable=False)
    desc: Mapped[str | None] = mapped_column(Text)
    term: Mapped[str | None] = mapped_column(String(8))
    # text / image / both（F9 / F10）
    type: Mapped[str] = mapped_column(String(16), default="text", nullable=False)
    word_limit: Mapped[int | None] = mapped_column(Integer)
    # draft（未激活）/ published（已发布）/ closed（已截止）
    status: Mapped[str] = mapped_column(String(16), default="draft", nullable=False)
    released_at: Mapped[datetime | None] = mapped_column(DateTime)
    deadline: Mapped[datetime | None] = mapped_column(DateTime)
    created_by: Mapped[int | None] = mapped_column(BigInteger)


class Submission(Base, TimestampMixin):
    """作业提交。status: pending / approved / rejected（F7 / F11 / F12）。"""

    __tablename__ = "submissions"

    id: Mapped[int] = mapped_column(BigInteger, primary_key=True, autoincrement=True)
    assignment_id: Mapped[int] = mapped_column(BigInteger, index=True, nullable=False)
    user_id: Mapped[int] = mapped_column(BigInteger, index=True, nullable=False)
    text: Mapped[str | None] = mapped_column(Text)
    image_urls: Mapped[list | None] = mapped_column(JSON)
    status: Mapped[str] = mapped_column(String(16), default="pending", nullable=False)
    review_note: Mapped[str | None] = mapped_column(Text)
    reviewed_at: Mapped[datetime | None] = mapped_column(DateTime)
    reviewed_by: Mapped[int | None] = mapped_column(BigInteger)
    submitted_at: Mapped[datetime] = mapped_column(
        DateTime, server_default=func.now(), nullable=False
    )

    # ── 批改评分（需求单 M14 评分/等级、M15 计入平时分、M19 批改留痕）──
    # 百分制分数；与 grade 二选一，取决于学校配置的评分形式
    score: Mapped[int | None] = mapped_column(Integer)
    # 等级：excellent / good / pass / fail（优/良/中/差）
    grade: Mapped[str | None] = mapped_column(String(16))
    # 退回重交次数（M16）；每次退回 +1，历史留在 review_history
    revise_count: Mapped[int] = mapped_column(Integer, default=0, nullable=False)
    # 批改留痕：每次批改追加一条 {at, by, status, score, grade, note}
    review_history: Mapped[list | None] = mapped_column(JSON)

    __table_args__ = (
        UniqueConstraint("assignment_id", "user_id", name="uq_sub_assignment_user"),
    )


# ───────────────────────── 星光回响墙 ─────────────────────────


class EchoPost(Base, TimestampMixin):
    """感悟。默认仅本人可见（draft）；申请公开后走教师推荐 → 管理员终审（G1~G4）。"""

    __tablename__ = "echo_posts"

    id: Mapped[int] = mapped_column(BigInteger, primary_key=True, autoincrement=True)
    user_id: Mapped[int] = mapped_column(BigInteger, index=True, nullable=False)
    text: Mapped[str] = mapped_column(Text, nullable=False)
    # draft / pending_teacher / pending_admin / published / rejected
    status: Mapped[str] = mapped_column(String(24), default="draft", nullable=False)
    published_at: Mapped[datetime | None] = mapped_column(DateTime)
    like_count: Mapped[int] = mapped_column(Integer, default=0, nullable=False)
    # 审核留痕（G4）
    reviewer_id: Mapped[int | None] = mapped_column(BigInteger)
    review_note: Mapped[str | None] = mapped_column(Text)
    reviewed_at: Mapped[datetime | None] = mapped_column(DateTime)
    # 公开展示范围（G9）：class 仅本班 / school 全校
    # 需求单第 4 条口径：教师审核后发布在本班，可推荐给管理员审核后发布全校
    scope: Mapped[str] = mapped_column(String(16), default="class", nullable=False)


class EchoLike(Base, TimestampMixin):
    """点赞。每人每篇一次，可取消（G8 / S-I-06）。"""

    __tablename__ = "echo_likes"

    post_id: Mapped[int] = mapped_column(BigInteger, primary_key=True)
    user_id: Mapped[int] = mapped_column(BigInteger, primary_key=True)


# ───────────────────────── 平时分 ─────────────────────────


class Score(Base, TimestampMixin):
    """平时分。三部分：星数 30 / 剧情签到 40 / 作业 30，合计 100。

    口径来自 utils/score.js（E5 校方确认 334，剧情 4）。仅个人展示，
    不做班级排行与全局统计（E13 / E14 暂不做）。
    """

    __tablename__ = "scores"

    id: Mapped[int] = mapped_column(BigInteger, primary_key=True, autoincrement=True)
    user_id: Mapped[int] = mapped_column(BigInteger, index=True, nullable=False)
    term_id: Mapped[str] = mapped_column(String(16), nullable=False)
    star_score: Mapped[float] = mapped_column(Float, default=0, nullable=False)
    story_score: Mapped[float] = mapped_column(Float, default=0, nullable=False)
    hw_score: Mapped[float] = mapped_column(Float, default=0, nullable=False)
    total: Mapped[float] = mapped_column(Float, default=0, nullable=False)

    __table_args__ = (
        UniqueConstraint("user_id", "term_id", name="uq_score_user_term"),
    )


class Baseline(Base, TimestampMixin):
    """基板值。学生仅可见本人；教师端全班汇总另走 teacher 接口。"""

    __tablename__ = "baselines"

    id: Mapped[int] = mapped_column(BigInteger, primary_key=True, autoincrement=True)
    user_id: Mapped[int] = mapped_column(BigInteger, index=True, nullable=False)
    term_id: Mapped[str] = mapped_column(String(16), nullable=False)
    total: Mapped[float] = mapped_column(Float, default=0, nullable=False)
    detail: Mapped[dict | None] = mapped_column(JSON)

    __table_args__ = (
        UniqueConstraint("user_id", "term_id", name="uq_baseline_user_term"),
    )


# ───────────────────────── 其他 ─────────────────────────


class Notice(Base, TimestampMixin):
    """公告栏（S-B-05）。"""

    __tablename__ = "notices"

    id: Mapped[int] = mapped_column(BigInteger, primary_key=True, autoincrement=True)
    class_id: Mapped[str | None] = mapped_column(String(64), index=True)
    title: Mapped[str] = mapped_column(String(255), nullable=False)
    body: Mapped[str] = mapped_column(Text, nullable=False)
    from_role: Mapped[str | None] = mapped_column(String(32))
    published_at: Mapped[datetime] = mapped_column(
        DateTime, server_default=func.now(), nullable=False
    )


class Letter(Base, TimestampMixin):
    """NPC 来信（S-B-04）。"""

    __tablename__ = "letters"

    id: Mapped[int] = mapped_column(BigInteger, primary_key=True, autoincrement=True)
    user_id: Mapped[int] = mapped_column(BigInteger, index=True, nullable=False)
    npc_id: Mapped[str | None] = mapped_column(String(32))
    title: Mapped[str] = mapped_column(String(255), nullable=False)
    body: Mapped[str] = mapped_column(Text, nullable=False)
    read: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)
    favorited: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)


class Checkin(Base, TimestampMixin):
    """微行动打卡（S-E-05）。"""

    __tablename__ = "checkins"

    id: Mapped[int] = mapped_column(BigInteger, primary_key=True, autoincrement=True)
    user_id: Mapped[int] = mapped_column(BigInteger, index=True, nullable=False)
    text: Mapped[str | None] = mapped_column(Text)
    at: Mapped[datetime] = mapped_column(DateTime, server_default=func.now(), nullable=False)


class EventLog(Base, TimestampMixin):
    """通用行为上报（/api/events），服务端据此累计羁绊/积分/进度。"""

    __tablename__ = "event_logs"

    id: Mapped[int] = mapped_column(BigInteger, primary_key=True, autoincrement=True)
    user_id: Mapped[int] = mapped_column(BigInteger, index=True, nullable=False)
    type: Mapped[str] = mapped_column(String(24), index=True, nullable=False)
    ref_id: Mapped[str | None] = mapped_column(String(64))
    term: Mapped[str | None] = mapped_column(String(8))
    week: Mapped[int | None] = mapped_column(SmallInteger)
    extra: Mapped[dict | None] = mapped_column(JSON)


# ── 隐私红线：以下两表仅学生侧接口可访问，teacher/admin 路由禁止引用 ──


class MoodLog(Base, TimestampMixin):
    """情绪天气记录。仅本人可见（K4），教师任何模式均不可见。"""

    __tablename__ = "mood_logs"

    id: Mapped[int] = mapped_column(BigInteger, primary_key=True, autoincrement=True)
    user_id: Mapped[int] = mapped_column(BigInteger, index=True, nullable=False)
    mood_key: Mapped[str] = mapped_column(String(32), nullable=False)
    at: Mapped[datetime] = mapped_column(DateTime, server_default=func.now(), nullable=False)


class Diary(Base, TimestampMixin):
    """私人笔记。仅本人可见（K5）。"""

    __tablename__ = "diary"

    id: Mapped[int] = mapped_column(BigInteger, primary_key=True, autoincrement=True)
    user_id: Mapped[int] = mapped_column(BigInteger, index=True, nullable=False)
    text: Mapped[str] = mapped_column(Text, nullable=False)
    at: Mapped[datetime] = mapped_column(DateTime, server_default=func.now(), nullable=False)


class Consent(Base, TimestampMixin):
    """隐私说明同意留痕（K8）。

    前端登录页的隐私勾选目前只控制按钮样式，没有留痕。学校若要求可追溯
    「何时同意了哪一版说明」，用这张表落库。
    """

    __tablename__ = "consents"

    id: Mapped[int] = mapped_column(BigInteger, primary_key=True, autoincrement=True)
    user_id: Mapped[int] = mapped_column(BigInteger, index=True, nullable=False)
    version: Mapped[str] = mapped_column(String(16), default="v1", nullable=False)
    agreed_at: Mapped[datetime] = mapped_column(
        DateTime, server_default=func.now(), nullable=False
    )


# ───────────────────────── 节气卡 ─────────────────────────


class AnnualTermSchedule(Base, TimestampMixin):
    """节气发放日历。每年开学前由管理员导入。"""

    __tablename__ = "annual_term_schedule"

    id: Mapped[int] = mapped_column(BigInteger, primary_key=True, autoincrement=True)
    year: Mapped[int] = mapped_column(Integer, nullable=False)
    term_id: Mapped[str] = mapped_column(String(16), nullable=False)
    term_name: Mapped[str] = mapped_column(String(32), nullable=False)
    solar_moment: Mapped[datetime | None] = mapped_column(DateTime)
    grant_date: Mapped[date | None] = mapped_column(Date, index=True)

    __table_args__ = (
        UniqueConstraint("year", "term_id", name="uq_term_schedule"),
    )


class SolarTerm(Base, TimestampMixin):
    """二十四节气文案主表（S-B-02）。

    数据源：前端 `utils/solar-terms.js` 的 TERMS（24 条正式文案，引文出处已核验）。
    接口文档 4.7 明确要求「节气数据主表直接导入，不要自行另编文案」。
    月/日为常见公历日期，每年 ±1 天；正式发放日期由 annual_term_schedule 提供。
    """

    __tablename__ = "solar_terms"

    id: Mapped[int] = mapped_column(BigInteger, primary_key=True, autoincrement=True)
    term_id: Mapped[str] = mapped_column(String(8), unique=True, nullable=False)   # '01'~'24'
    name: Mapped[str] = mapped_column(String(16), nullable=False)
    month: Mapped[int] = mapped_column(SmallInteger, nullable=False)
    day: Mapped[int] = mapped_column(SmallInteger, nullable=False)
    img: Mapped[str | None] = mapped_column(String(255))
    cultural: Mapped[str | None] = mapped_column(Text)      # 物候小记
    quote: Mapped[str | None] = mapped_column(Text)         # 引文
    credit: Mapped[str | None] = mapped_column(String(128))  # 出处
    psych: Mapped[str | None] = mapped_column(Text)         # 心理小语
    bless: Mapped[str | None] = mapped_column(Text)         # 祝福落款

    @staticmethod
    def sort_key(t: "SolarTerm") -> int:
        return t.month * 100 + t.day


class TermClaim(Base, TimestampMixin):
    """节气卡领取。唯一约束防重复领取。"""

    __tablename__ = "term_claims"

    id: Mapped[int] = mapped_column(BigInteger, primary_key=True, autoincrement=True)
    user_id: Mapped[int] = mapped_column(BigInteger, index=True, nullable=False)
    year: Mapped[int] = mapped_column(Integer, nullable=False)
    term_id: Mapped[str] = mapped_column(String(16), nullable=False)

    __table_args__ = (
        UniqueConstraint("user_id", "year", "term_id", name="uq_claim"),
    )


class TermCard(Base, TimestampMixin):
    """领取后合成的卡图存档（收藏册）。"""

    __tablename__ = "term_cards"

    id: Mapped[int] = mapped_column(BigInteger, primary_key=True, autoincrement=True)
    user_id: Mapped[int] = mapped_column(BigInteger, index=True, nullable=False)
    year: Mapped[int] = mapped_column(Integer, nullable=False)
    term_id: Mapped[str] = mapped_column(String(16), nullable=False)
    card_image_url: Mapped[str] = mapped_column(String(512), nullable=False)
    claimed_at: Mapped[datetime] = mapped_column(
        DateTime, server_default=func.now(), nullable=False
    )


class ExportLog(Base, TimestampMixin):
    """导出留痕（J9 / K10）。记录谁在何时导出了哪个范围。"""

    __tablename__ = "export_logs"

    id: Mapped[int] = mapped_column(BigInteger, primary_key=True, autoincrement=True)
    user_id: Mapped[int] = mapped_column(BigInteger, index=True, nullable=False)
    scope: Mapped[str] = mapped_column(String(64), nullable=False)
    class_id: Mapped[str | None] = mapped_column(String(64))
    detail: Mapped[dict | None] = mapped_column(JSON)
    at: Mapped[datetime] = mapped_column(DateTime, server_default=func.now(), nullable=False)