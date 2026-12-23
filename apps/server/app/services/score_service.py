"""平时分计算。

口径严格复刻前端 `utils/score.js`，保证学生端与教师端显示一致（E9）：

① 星数部分：知识试炼已答对星数 / 14，权重 30（D3 过渡措辞 2026-12-11：原"点亮"保留给双证据目标态）
② 剧情签到：已完成周数 / 已开放周数，权重 40
③ 作业部分：已通过 1.0 / 待批改 0（校方 A3：不计正式分，显示「待批改」）/ 未交 0，除以已发布作业数，权重 30

只做个人展示，群体统计与排名按学校确认稿 D1/D2/D3 另行在 stats_service 提供。

★ 2026-11-25 校方确认稿 A3：待教师批改的作业「暂不计正式分，批改后计入，
   不显示为零分」。据此把 PENDING_RATIO 从 0.6 改为 0，并在返回里带出
   pending 计数，让前端显示「待批改」状态而不是把这份作业算成 0 分。
"""
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.models import Assignment, Bond, QuizRecord, Score, StoryState, Submission

STAR_TOTAL = 14
WEIGHTS = {"star": 30.0, "sign": 40.0, "hw": 30.0}
PENDING_RATIO = 0.0  # 校方 A3：待批改不计正式分（原 0.6）
DEFAULT_TERM = "2025-2026-1"


def weight_text() -> str:
    return f"星数 {WEIGHTS['star']:.0f}% · 剧情签到 {WEIGHTS['sign']:.0f}% · 作业 {WEIGHTS['hw']:.0f}%"


def rule_text() -> str:
    return (
        "平时分 = 星数（30%）+ 剧情签到（40%）+ 作业（30%），合计 100 分。"
        "星数按知识试炼已答对星数 / 14 折算；剧情签到按已完成周数 / 已开放周数折算；"
        "作业按已通过计满分、未提交或未批改不计分折算；"
        "已提交待教师批改的作业显示「待批改」状态，暂不计正式分，批改后计入。"
        "分数仅作个人学习展示，不用于心理评估或诊断。"
    )


def _solved_stars(db: Session, user_id: int) -> int:
    """已答对星数：对该用户每个 term 只要有过一次答对即计入（D3 过渡口径，非"点亮"）。"""
    rows = db.execute(
        select(QuizRecord.term)
        .where(
            QuizRecord.user_id == user_id,
            QuizRecord.source == "tower",
            QuizRecord.correct.is_(True),
            QuizRecord.term.is_not(None),
        )
        .group_by(QuizRecord.term)
    ).all()
    return min(len(rows), STAR_TOTAL)


def _story_ratio(db: Session, user_id: int, term_id: str) -> tuple[int, int]:
    """返回（已完成周数, 已开放周数）。

    已开放周数取该用户剧情记录里出现过的最大周次；
    若从未有记录，则按当前学期已开放周数回退为 0，避免除零。
    """
    done_weeks = db.scalar(
        select(func.count(func.distinct(StoryState.week))).where(
            StoryState.user_id == user_id,
            StoryState.done_at.is_not(None),
            StoryState.week.is_not(None),
        )
    ) or 0
    opened = db.scalar(
        select(func.count(func.distinct(StoryState.week))).where(
            StoryState.user_id == user_id,
            StoryState.week.is_not(None),
        )
    ) or 0
    return int(done_weeks), int(opened)


def _hw_ratio(db: Session, user_id: int, class_id: str | None) -> tuple[float, int, int, int]:
    """返回（作业比率, 已通过数, 总数, 待审数）。"""
    q = select(Assignment).where(Assignment.status.in_(("published", "closed")))
    if class_id:
        q = q.where(Assignment.class_id == class_id)
    assigns = db.scalars(q).all()
    total = len(assigns)
    if total == 0:
        return 0.0, 0, 0, 0

    ids = [a.id for a in assigns]
    subs = db.scalars(
        select(Submission).where(
            Submission.user_id == user_id, Submission.assignment_id.in_(ids)
        )
    ).all()
    approved = sum(1 for s in subs if s.status == "approved")
    pending = sum(1 for s in subs if s.status == "pending")
    got = approved * 1.0 + pending * PENDING_RATIO
    return min(1.0, got / total), approved, total, pending


def compute(db: Session, user_id: int, class_id: str | None, term_id: str = DEFAULT_TERM) -> dict:
    stars = _solved_stars(db, user_id)
    star_ratio = stars / STAR_TOTAL if STAR_TOTAL else 0.0

    done_w, opened_w = _story_ratio(db, user_id, term_id)
    sign_ratio = (done_w / opened_w) if opened_w else 0.0

    hw_ratio, hw_approved, hw_total, hw_pending = _hw_ratio(db, user_id, class_id)

    def part(key: str, label: str, ratio: float, detail: str) -> dict:
        w = WEIGHTS[key]
        return {
            "key": key,
            "label": label,
            "weight": w,
            "ratio": round(ratio, 4),
            "got": round(ratio * w * 10) / 10,
            "detail": detail,
        }

    # 校方 A3：待批改不显示为零分，要在明细里说清「几份待批改」。
    hw_detail = f"已通过 {hw_approved}/{hw_total} 次"
    if hw_pending:
        hw_detail += f"，{hw_pending} 份待批改（暂不计分）"
    parts = [
        part("star", "能力星", star_ratio, f"知识试炼已答对 {stars}/{STAR_TOTAL} 星"),
        part("sign", "剧情签到", sign_ratio, f"完成 {done_w}/{opened_w} 周"),
        part("hw", "作业", hw_ratio, hw_detail),
    ]
    total = round(sum(p["got"] for p in parts), 1)
    # ★ 待批改状态随分值一起下发（前端显示「待批改」，不是 0 分）。
    #   hw_pending 同时给蛇形与驼峰，避免前端字段名差异读不到。
    hw_status = "有待批改" if hw_pending else "无待批改"
    return {
        "total": total,
        "star_score": parts[0]["got"],
        "story_score": parts[1]["got"],
        "hw_score": parts[2]["got"],
        "weights": WEIGHTS,
        "weight_text": weight_text(),
        "parts": parts,
        "rule_text": rule_text(),
        # 待批改状态（校方 A3）
        "hw_pending": hw_pending,
        "hwPending": hw_pending,
        "hw_status": hw_status,
        "hwStatus": hw_status,
        "_extra": {
            "stars": stars,
            "done_weeks": done_w,
            "opened_weeks": opened_w,
            "hw_approved": hw_approved,
            "hw_total": hw_total,
            "hw_pending": hw_pending,
        },
    }


def sync_score(db: Session, user_id: int, class_id: str | None, term_id: str = DEFAULT_TERM) -> Score:
    """把计算结果落到 scores 表，供教师端读取（同一套口径）。"""
    data = compute(db, user_id, class_id, term_id)
    row = db.scalar(
        select(Score).where(Score.user_id == user_id, Score.term_id == term_id)
    )
    if not row:
        row = Score(user_id=user_id, term_id=term_id)
        db.add(row)
    row.star_score = data["star_score"]
    row.story_score = data["story_score"]
    row.hw_score = data["hw_score"]
    row.total = data["total"]
    db.commit()
    db.refresh(row)
    return row


# ─────────────────── 四级成长徽章（校方 4.2 确认稿） ───────────────────
# 校方 2026-11-25 确认稿 4.2 原文：
#   「四级成长徽章与十四颗能力之星分开。取消旧版六类主题勋章及其升级机制，
#     分类成果由十四颗能力之星承载；整体成长阶段使用四级成长徽章。
#     NPC人物羁绊、善意值独立保留，不混用。」
# 因此成长徽章只看「整体完成度」（星 / 剧情 / 作业三项完成的平均比率），
# 与羁绊点数、六类旧勋章彻底脱钩。第 1 级默认解锁，其余按完成度阈值解锁。
GROWTH_STAGES = [
    {"level": 1, "name": "初入小镇", "minRatio": 0.0},
    {"level": 2, "name": "稳步前行", "minRatio": 0.25},
    {"level": 3, "name": "逐光而上", "minRatio": 0.5},
    {"level": 4, "name": "光的旅人", "minRatio": 0.75},
]

# 14 颗能力星：term 01~14，与前端 world.js TOWER_SLUGS 顺序一致。
# 分类成果由星承载，故给出每颗星的中文主题名，供徽章墙/成长页展示。
STAR_NAMES = [
    "自我觉察", "情绪管理", "压力应对", "人际沟通",
    "价值与意义", "学习与成长", "生涯发展", "积极心理",
    "身心健康", "批判性思维", "社会责任", "创造与美育",
    "逆境与复原", "整合与行动",
]


def growth_level(star_ratio: float, sign_ratio: float, hw_ratio: float) -> int:
    """按整体完成度返回成长徽章等级（1~4）。

    三项比率的平均值即整体完成度；取能达到的最高档。
    没有作业发布时 hw_ratio=0 会拉低平均，但这是「本期整体推进度」的
    真实反映——课程未推进就不会提前解锁高阶徽章。
    """
    overall = (star_ratio + sign_ratio + hw_ratio) / 3.0
    level = 1
    for st in GROWTH_STAGES:
        if overall >= st["minRatio"]:
            level = st["level"]
    return level


BOND_BY_TYPE = {
    "story": 2,
    "quiz": 1,
    "checkin": 1,
    "dialogue": 1,
    "mindful": 1,
}


def add_bond(db: Session, user_id: int, npc_id: str, delta: int) -> int:
    """累加羁绊，上限 100。返回实际增量。"""
    row = db.scalar(
        select(Bond).where(Bond.user_id == user_id, Bond.npc_id == npc_id)
    )
    if not row:
        row = Bond(user_id=user_id, npc_id=npc_id, points=0)
        db.add(row)
        db.flush()
    before = row.points
    row.points = max(0, min(100, row.points + delta))
    return row.points - before