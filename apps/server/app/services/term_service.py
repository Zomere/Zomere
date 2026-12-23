"""二十四节气卡（S-B-02）服务。

接口文档 4.7 的要求：
- 节气文案直接取主表，**不自行另编**；
- 领取时查唯一约束防重复，合成卡图后返回 URL；
- 前端不打包 24 张高清背景，只展示服务端返回的 cardImageUrl。

渲染策略（分两级，按环境自动选）：
1. **服务端 Pillow 合成**（正式方案）：有背景图目录 + 字体时合成 1086×1448 成品卡；
2. **降级**：没有素材/字体时，返回节气主表数据 + 背景图相对路径，
   由前端用现有 Canvas 方案绘制（`utils/term-card.js` 的离线兜底）。

这样"渲染器上线前功能可用、上线后自动升级"，不会因为缺素材就整块功能瘫痪。
"""
import logging
import os
import subprocess
from datetime import date, datetime
from pathlib import Path

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.config import get_settings
from app.core.errors import BizCode, BizError
from app.models import SolarTerm, TermCard, TermClaim, User

settings = get_settings()

logger = logging.getLogger(__name__)

# 素材目录（小程序 assets/terms/）。只读，不写回仓库。
ASSET_TERMS_DIR = (
    Path(__file__).resolve().parents[3] / "miniprogram" / "assets" / "terms"
)
# ★ 服务端高清背景目录（new-chat《岁时来信》24 张 1086×1448 原画）。
#   优先级：环境变量 TERM_CARD_BG_DIR > 本目录 > 旧版小程序小图（480×640，兜底不崩）。
HD_TERMS_DIR = Path(
    os.getenv(
        "TERM_CARD_BG_DIR",
        str(Path(__file__).resolve().parents[2] / "assets" / "terms_hd"),
    )
)
# 渲染产出目录（本地缓存，正式部署换 COS）
RENDER_OUT_DIR = Path(__file__).resolve().parents[2] / "static" / "cards"


def _today() -> date:
    return date.today()


def current_term(db: Session, today: date | None = None) -> SolarTerm | None:
    """取当前节气：找日期最靠前且 <= 今天；年初未到立春时环绕到岁末。"""
    d = today or _today()
    v_today = (d.month) * 100 + d.day
    rows = db.scalars(select(SolarTerm)).all()
    if not rows:
        return None

    cur, best = None, -1
    wrap, wrap_best = None, -1
    for t in rows:
        v = t.month * 100 + t.day
        if v <= v_today and v > best:
            best, cur = v, t
        if v > wrap_best:
            wrap_best, wrap = v, t
    return cur or wrap


def _term_out(t: SolarTerm, player_nick: str | None = None) -> dict:
    bless = t.bless or ""
    # 玩家名替换：文案里若有占位符则替换（主表不写回玩家名）
    if player_nick:
        bless = bless.replace("{{player_id}}", player_nick)
        bless = bless.replace("{{昵称}}", player_nick)
    return {
        "termId": t.term_id,
        "name": t.name,
        "month": t.month,
        "day": t.day,
        "img": t.img,
        "cultural": t.cultural,
        "quote": t.quote,
        "credit": t.credit,
        "psych": t.psych,
        "bless": bless,
    }


def today_status(db: Session, user: User) -> dict:
    """今日节气卡状态：granted / claimed / none。"""
    t = current_term(db)
    if not t:
        return {"state": "none", "term": None}

    now = datetime.now()
    claim = db.scalar(
        select(TermClaim).where(
            TermClaim.user_id == user.id,
            TermClaim.year == now.year,
            TermClaim.term_id == t.term_id,
        )
    )
    card = db.scalar(
        select(TermCard).where(
            TermCard.user_id == user.id,
            TermCard.year == now.year,
            TermCard.term_id == t.term_id,
        )
    )

    state = "claimed" if claim else "granted"

    # 昵称改过 → 成品卡自动重渲染：存档卡文件名以「渲染时的昵称」开头，
    # 对不上当前昵称（或上次渲染失败是 fallback）就重画一张覆盖，实现改昵称自动换卡
    nick_now = (user.nick or "旅人")[:8]
    if card and not _card_matches_nick(card.card_image_url, nick_now):
        url = _render_card(t, nick_now)
        if url:
            card.card_image_url = url
            db.commit()

    return {
        "state": state,
        "term": _term_out(t, user.nick),
        "cardImageUrl": card.card_image_url if card else None,
        "claimedAt": (
            card.claimed_at.isoformat(sep=" ") if card and card.claimed_at else None
        ),
    }


# ───────────────────── 渲染 ─────────────────────


def _card_matches_nick(card_url: str | None, nick: str) -> bool:
    """判断已存的成品卡是否还是当前昵称渲染的。

    成品卡文件名格式为 `{safe_nick}_{term_id}_{时间戳}.jpg`，以渲染时的昵称开头。
    昵称后来改过 → 文件名开头对不上 → 视为过期卡，需要重渲染；
    fallback: 开头说明上次渲染失败，同样视为过期。
    """
    if not card_url or card_url.startswith("fallback:"):
        return False
    safe = "".join(c for c in (nick or "") if c.isalnum() or c in "-_") or "player"
    name = str(card_url).rsplit("/", 1)[-1]
    return name.startswith(safe + "_")


def _pick_font() -> str | None:
    """挑选可用的中文字体路径（三层兜底）。

    1. 环境变量 `TERM_CARD_FONT` 显式指定（部署时最可控）；
    2. 常见系统字体路径候选（Windows / macOS / 各 Linux 发行版）；
    3. fc-list 自动发现任意中文字体（容器镜像常把字体装在非常规目录）。
    """
    # ① 环境变量优先
    env_font = os.getenv("TERM_CARD_FONT", "").strip()
    if env_font and Path(env_font).exists():
        return env_font

    # ② 显式候选（衬线宋体优先，对齐 new-chat 成品卡；再退楷体/无衬线）
    candidates = [
        # Windows（开发机）
        "C:/Windows/Fonts/STZHONGS.TTF",
        "C:/Windows/Fonts/simsun.ttc",
        "C:/Windows/Fonts/STKAITI.TTF",
        "C:/Windows/Fonts/simkai.ttf",
        "C:/Windows/Fonts/msyh.ttc",
        # macOS（开发机）
        "/System/Library/Fonts/STHeiti Medium.ttc",
        "/System/Library/Fonts/Supplemental/Songti.ttc",
        # Linux 常见位置（衬线优先：Noto Serif CJK ≈ 思源宋体）
        "/usr/share/fonts/opentype/noto/NotoSerifCJK-Regular.ttc",
        "/usr/share/fonts/truetype/noto/NotoSerifCJK-Regular.ttc",
        "/usr/share/fonts/truetype/noto/NotoSansCJK-Regular.ttc",
        "/usr/share/fonts/opentype/noto/NotoSansCJK-Regular.ttc",
        "/usr/share/fonts/opentype/noto/NotoSerifCJK-Regular.ttc",
        "/usr/share/fonts/opentype/noto/NotoSerifCJK-Bold.ttc",
        "/usr/share/fonts/truetype/wqy/wqy-zenhei.ttc",
        "/usr/share/fonts/truetype/wqy/wqy-microhei.ttc",
        "/usr/share/fonts/truetype/arphic/uming.ttc",
        # Alpine / 精简镜像
        "/usr/share/fonts/noto-cjk/NotoSansCJK-Regular.ttc",
        "/usr/local/share/fonts/NotoSansCJK-Regular.ttc",
    ]
    for p in candidates:
        if Path(p).exists():
            return p

    # ③ 自动发现：问系统要一个支持中文的字体
    try:
        out = subprocess.run(
            ["fc-list", ":lang=zh", "--format=%{file}\n"],
            capture_output=True, text=True, timeout=5,
        ).stdout
        for line in out.splitlines():
            p = line.strip()
            if p and Path(p).exists():
                return p
    except Exception:
        pass
    return None


def _find_background(t: SolarTerm) -> Path | None:
    """按优先级找背景图：高清目录（png/jpg）→ 旧版小程序小图。找不到返回 None。"""
    stem = (t.img or "").rsplit("/", 1)[-1]
    stem = stem.rsplit(".", 1)[0] if "." in stem else stem
    for d in (HD_TERMS_DIR, ASSET_TERMS_DIR):
        if not d.is_dir():
            continue
        for ext in (".png", ".jpg", ".jpeg"):
            cand = d / f"{stem}{ext}"
            if cand.exists():
                return cand
        # 兜底：按 term_id 前缀匹配（如 01_lichun.png）
        try:
            hits = sorted(d.glob(f"{t.term_id}_*"))
            if hits:
                return hits[0]
        except Exception:
            pass
    return None


# ── 24 节气英文注音与季节（对齐成品卡左上角小字；素材包 JSON 未提供，内置标准译名）──
TERM_META = {
    "01": ("BEGINNING OF SPRING", "春"), "02": ("RAIN WATER", "春"),
    "03": ("AWAKENING OF INSECTS", "春"), "04": ("SPRING EQUINOX", "春"),
    "05": ("PURE BRIGHTNESS", "春"), "06": ("GRAIN RAIN", "春"),
    "07": ("BEGINNING OF SUMMER", "夏"), "08": ("GRAIN BUDS", "夏"),
    "09": ("GRAIN IN EAR", "夏"), "10": ("SUMMER SOLSTICE", "夏"),
    "11": ("MINOR HEAT", "夏"), "12": ("MAJOR HEAT", "夏"),
    "13": ("BEGINNING OF AUTUMN", "秋"), "14": ("END OF HEAT", "秋"),
    "15": ("WHITE DEW", "秋"), "16": ("AUTUMN EQUINOX", "秋"),
    "17": ("COLD DEW", "秋"), "18": ("FROST'S DESCENT", "秋"),
    "19": ("BEGINNING OF WINTER", "冬"), "20": ("MINOR SNOW", "冬"),
    "21": ("MAJOR SNOW", "冬"), "22": ("WINTER SOLSTICE", "冬"),
    "23": ("MINOR COLD", "冬"), "24": ("MAJOR COLD", "冬"),
}


# 调色后的底图目录（render_all_24.py 的季节调色档离线跑一次生成）
V4_BG_DIR = Path(
    os.getenv(
        "TERM_CARD_BG_V4",
        str(Path(__file__).resolve().parents[2] / "assets" / "backgrounds_v4"),
    )
)

# 英文注音（与原作者 render_all_24.py / fastapi_app.py 的 EN 字典一致）
_V4_EN = {
    "01": "BEGINNING OF SPRING", "02": "RAIN WATER", "03": "AWAKENING OF INSECTS",
    "04": "SPRING EQUINOX", "05": "PURE BRIGHTNESS", "06": "GRAIN RAIN",
    "07": "BEGINNING OF SUMMER", "08": "GRAIN BUDS", "09": "GRAIN IN EAR",
    "10": "SUMMER SOLSTICE", "11": "MINOR HEAT", "12": "MAJOR HEAT",
    "13": "BEGINNING OF AUTUMN", "14": "END OF HEAT", "15": "WHITE DEW",
    "16": "AUTUMN EQUINOX", "17": "COLD DEW", "18": "FROST'S DESCENT",
    "19": "BEGINNING OF WINTER", "20": "MINOR SNOW", "21": "MAJOR SNOW",
    "22": "WINTER SOLSTICE", "23": "MINOR COLD", "24": "MAJOR COLD",
}
_V4_SEASON = {"春": "spring", "夏": "summer", "秋": "autumn", "冬": "winter"}
_V4_SEASON_CN = {"spring": "春", "summer": "夏", "autumn": "秋", "winter": "冬"}


def _v4_season_of(tid: int) -> str:
    """季节判定与原版一致：1–6 春、7–12 夏、13–18 秋、19–24 冬。"""
    return "spring" if tid <= 6 else "summer" if tid <= 12 else "autumn" if tid <= 18 else "winter"


def _render_card_v4(t: SolarTerm, player_nick: str) -> str | None:
    """调用 new-chat 原作者 v4 渲染器（render_card_v4.render_v4，compact 预设）。

    ★ 2026-11-23：原作者交接了 v4 源码（render_card.py / render_card_v4.py /
      design_tokens_v4.json），本函数把数据库主表字段映射成 v4 需要的 term dict：
        name→term_name、cultural→cultural_context、quote→classical_quote、
        credit→quote_credit_short、psych→psychology_text；
        personalized_line 就地拼成「致 昵称：」，signature 固定「栖光镇 · 岁时来信」。
      **bless 祝福段按老师要求不上卡面**（v4 渲染器本身不画）。
    失败返回 None，由上层降级到简化版/Canvas。
    """
    try:
        from app.services.render_card_v4 import render_v4
    except Exception as e:  # noqa: BLE001  缺字体/缺依赖都走降级
        logger.warning("v4 渲染器不可用（%s），降级简化版", e)
        return None

    stem = (t.img or "").rsplit("/", 1)[-1]
    stem = stem.rsplit(".", 1)[0] if "." in stem else stem
    bg_path = None
    for cand in (V4_BG_DIR / f"{stem}.jpg", V4_BG_DIR / f"{stem}.png"):
        if cand.exists():
            bg_path = cand
            break
    if bg_path is None:
        bg_path = _find_background(t)   # 没跑过调色就退回原画，保证能出卡
    if bg_path is None:
        return None

    try:
        tid = int(t.term_id)
    except (TypeError, ValueError):
        tid = 0
    season = _v4_season_of(tid) if tid else "winter"
    nick = (player_nick or "旅人").strip()[:12] or "旅人"

    term = {
        "term_name": t.name,
        "cultural_context": t.cultural or "",
        "classical_quote": t.quote or "",
        "quote_credit_short": t.credit or "",
        "psychology_text": t.psych or "",
        "personalized_line": f"致 {nick}：",
        "signature": "栖光镇 · 岁时来信",
    }
    cfg = dict(
        season=season,
        en=_V4_EN.get(t.term_id, "SOLAR TERM"),
        meta2=f"二十四节气 · {_V4_SEASON_CN[season]} · {int(t.term_id):02d} / 24",
        player=nick,
    )

    RENDER_OUT_DIR.mkdir(parents=True, exist_ok=True)
    safe_nick = "".join(c for c in nick if c.isalnum() or c in "-_") or "player"
    out_name = f"{safe_nick}_{t.term_id}_{datetime.now().strftime('%Y%m%d%H%M%S')}.jpg"
    out_path = RENDER_OUT_DIR / out_name
    try:
        render_v4(term, cfg, str(bg_path), str(out_path), "compact")
    except Exception as e:  # noqa: BLE001
        logger.warning("v4 渲染异常（term=%s）：%s，降级简化版", t.term_id, e)
        return None
    if not out_path.exists():
        return None
    logger.info("v4 节气卡完成 term=%s bg=%s", t.term_id, Path(bg_path).name)
    return f"/static/cards/{out_name}"


def _render_card(t: SolarTerm, player_nick: str) -> str | None:
    """节气卡渲染总入口：v4 原版渲染器 → 简化版 → None（前端 Canvas 兜底）。"""
    url = _render_card_v4(t, player_nick)
    if url:
        return url
    return _render_card_simple(t, player_nick)


def _render_card_simple(t: SolarTerm, player_nick: str) -> str | None:
    """简化版兜底渲染（v4 不可用时）：1:1 复刻《成品_jpg》的近似版式。

    复刻要点（对照 20_小雪.jpg / 24_大寒.jpg 逐元素测量）：
    - 左上：节气名大字（衬线、加粗、深墨）+ 标题下橙色弧线；
      右侧竖线分隔 + 英文注音（字距拉开）+ 「二十四节气 · 季 · n/24」灰字；
    - 右上：橙红方形印章「栖光印记」（2×2 竖排，圆角描边）；
    - 称呼行：米色圆角胶囊「致 昵称：」，右侧一条细线延伸到右边距；
    - 文化线索：左对齐、首行缩进两字；
    - 分割饰：居中橙色小拱桥 + 两侧细线；
    - 引文：居中（衬线、略大）；出处：右对齐灰字「—— 唐·刘长卿《…》」；
    - 心理延伸：左对齐、首行缩进；落款：右对齐「—— 栖光镇 · 岁时来信」+ 下方橙色细线；
    - 全部文字落在画面上半部（约 7%~48%），下半部完整保留水彩原画，无遮罩无压暗。
    渲染失败一律返回 None，调用方降级 fallback:<termId>。
    """
    try:
        from PIL import Image, ImageDraw, ImageFont
    except ImportError:
        return None

    bg_path = _find_background(t)
    if not bg_path:
        logger.warning("节气卡渲染缺少背景图（term_id=%s），已降级。", t.term_id)
        return None

    W, H = 1086, 1448
    try:
        bg = Image.open(bg_path).convert("RGB")
        if bg.size != (W, H):
            bg = bg.resize((W, H), Image.LANCZOS)
    except Exception:
        return None

    font_path = _pick_font()
    if not font_path:
        logger.warning(
            "节气卡渲染缺少中文字体，已降级为 fallback。"
            "请安装 fonts-noto-cjk，或通过环境变量 TERM_CARD_FONT 指定 .ttf/.ttc 路径。"
        )
        return None

    try:
        f_title = ImageFont.truetype(font_path, 66)
        f_meta = ImageFont.truetype(font_path, 20)
        f_pill = ImageFont.truetype(font_path, 28)
        f_body = ImageFont.truetype(font_path, 28)
        f_quote = ImageFont.truetype(font_path, 34)
        f_credit = ImageFont.truetype(font_path, 21)
        f_sign = ImageFont.truetype(font_path, 28)
        f_seal = ImageFont.truetype(font_path, 26)
    except Exception:
        return None

    INK = (63, 59, 54)
    GRAY = (136, 130, 120)
    GRAY_LIGHT = (168, 162, 148)
    ORANGE = (196, 79, 56)
    CREAM = (240, 231, 211)
    LINE = (203, 194, 176)

    draw = ImageDraw.Draw(bg)
    ML = 104                 # 左右边距（与成品一致 ≈9.6%）
    MR = W - 104

    def wrap(text: str, font, max_w: int) -> list[str]:
        """中文换行：避头尾。"""
        NO_HEAD = set("，。、；：？！）」』】〉》”’%…,.;:?!)]}>")
        NO_TAIL = set("（「『【〈《“‘([{<")
        lines, cur = [], ""
        for ch in text:
            if draw.textlength(cur + ch, font=font) <= max_w:
                cur += ch
            else:
                if ch in NO_HEAD:
                    cur += ch
                    lines.append(cur)
                    cur = ""
                elif cur and cur[-1] in NO_TAIL:
                    lines.append(cur[:-1])
                    cur = cur[-1] + ch
                else:
                    lines.append(cur)
                    cur = ch
        if cur:
            lines.append(cur)
        return lines

    def para(text: str, y: int, font, indent: int, max_lines: int = 4) -> int:
        """左对齐正文段，首行缩进 indent 像素；返回下一行的 y。"""
        lines = wrap(text, font, MR - ML - indent)
        for i, line in enumerate(lines[:max_lines]):
            draw.text((ML + (indent if i == 0 else 0), y), line, font=font, fill=INK)
            y += int(font.size * 1.5)
        return y

    # ── ① 左上标题块 ──
    ty = 92
    tw = draw.textlength(t.name, font=f_title)
    draw.text((ML, ty), t.name, font=f_title, fill=INK, stroke_width=1)  # stroke 模拟字重
    draw.arc((ML, ty + 94, ML + tw, ty + 124), start=15, end=165, fill=ORANGE, width=4)

    # 竖线分隔 + 英文注音 + 「二十四节气 · 季 · n/24」
    bar_x = ML + int(tw) + 46
    draw.line((bar_x, ty + 6, bar_x, ty + 84), fill=INK, width=3)
    en, season = TERM_META.get(t.term_id, ("SOLAR TERM", "春"))
    ex = bar_x + 30
    x = ex
    for ch in en:  # 手工字距（PIL 无 tracking）
        draw.text((x, ty + 16), ch, font=f_meta, fill=GRAY)
        x += int(draw.textlength(ch, font=f_meta)) + 7
    draw.text(
        (ex, ty + 52),
        f"二十四节气 · {season} · {int(t.term_id)}/24",
        font=f_meta, fill=GRAY_LIGHT,
    )

    # ── ② 右上印章「栖光印记」（2×2 竖排，右列在前）──
    sw_ = 76
    sx, sy = MR - sw_, 76
    draw.rounded_rectangle((sx, sy, sx + sw_, sy + sw_), radius=10, outline=ORANGE, width=3)
    for i, ch in enumerate("栖光"):      # 右列，自上而下
        draw.text((sx + sw_ - 34, sy + 8 + i * 30), ch, font=f_seal, fill=ORANGE)
    for i, ch in enumerate("印记"):      # 左列
        draw.text((sx + 8, sy + 8 + i * 30), ch, font=f_seal, fill=ORANGE)

    # ── ③ 称呼胶囊 + 右延伸细线 ──
    py = 224
    nick = player_nick or "旅人"
    pill_text = f"致 {nick}："
    pw = int(draw.textlength(pill_text, font=f_pill)) + 44
    draw.rounded_rectangle((ML, py, ML + pw, py + 48), radius=24, fill=CREAM)
    draw.text((ML + 22, py + 10), pill_text, font=f_pill, fill=INK)
    draw.line((ML + pw + 28, py + 24, MR, py + 24), fill=LINE, width=2)

    # ── ④ 文化线索（首行缩进两字）──
    y = 300
    if t.cultural:
        y = para(t.cultural, y, f_body, 56) + 26

    # ── ⑤ 分割饰：居中橙拱桥 + 两侧细线 ──
    cx = W // 2
    draw.line((ML, y + 8, cx - 52, y + 8), fill=LINE, width=2)
    draw.line((cx + 52, y + 8, MR, y + 8), fill=LINE, width=2)
    draw.arc((cx - 22, y - 4, cx + 22, y + 18), start=180, end=360, fill=ORANGE, width=3)
    y += 40

    # ── ⑥ 引文（居中）+ 出处（右对齐灰字）──
    if t.quote:
        for line in wrap(t.quote, f_quote, MR - ML)[:2]:
            qw = draw.textlength(line, font=f_quote)
            draw.text(((W - qw) / 2, y), line, font=f_quote, fill=INK)
            y += 50
        y += 16
    if t.credit:
        cw = draw.textlength("—— " + t.credit, font=f_credit)
        draw.text((MR - cw, y), "—— " + t.credit, font=f_credit, fill=GRAY)
        y += int(21 * 1.5) + 30

    # ── ⑦ 心理延伸（首行缩进两字）──
    if t.psych:
        y = para(t.psych, y, f_body, 56) + 34

    # ── ⑧ 落款：右对齐 + 橙色细线 ──
    sign = "—— 栖光镇 · 岁时来信"
    sgw = draw.textlength(sign, font=f_sign)
    draw.text((MR - sgw, y), sign, font=f_sign, fill=INK)
    draw.line((MR - 310, y + 52, MR, y + 52), fill=ORANGE, width=3)

    RENDER_OUT_DIR.mkdir(parents=True, exist_ok=True)
    safe_nick = "".join(c for c in player_nick if c.isalnum() or c in "-_") or "player"
    out_name = f"{safe_nick}_{t.term_id}_{datetime.now().strftime('%Y%m%d%H%M%S')}.jpg"
    out_path = RENDER_OUT_DIR / out_name
    bg.save(out_path, "JPEG", quality=92)
    logger.info(
        "节气卡渲染完成 term_id=%s bg=%s -> %s", t.term_id, bg_path.name, out_path.name
    )
    return f"/static/cards/{out_name}"


def claim(db: Session, user: User, term_id: str | None = None) -> dict:
    """领取节气卡。查唯一约束防重复 → 渲染 → 存档。"""
    now = datetime.now()
    t = (
        db.scalar(select(SolarTerm).where(SolarTerm.term_id == term_id))
        if term_id
        else current_term(db)
    )
    if not t:
        raise BizError(BizCode.BAD_PARAM, "节气不存在")

    nick = (user.nick or "旅人")[:8]

    exists = db.scalar(
        select(TermClaim).where(
            TermClaim.user_id == user.id,
            TermClaim.year == now.year,
            TermClaim.term_id == t.term_id,
        )
    )
    if exists:
        # 本节气已领过：若存档卡还是当前昵称渲染的 → 正常拒绝重复领；
        # 若昵称后来改过（文件名对不上）或上次渲染失败 → 就地重渲染覆盖旧卡
        card_row = db.scalar(
            select(TermCard).where(
                TermCard.user_id == user.id,
                TermCard.year == now.year,
                TermCard.term_id == t.term_id,
            )
        )
        if card_row and _card_matches_nick(card_row.card_image_url, nick):
            raise BizError(BizCode.DUP, "这个节气的卡已经领过了")
        url = _render_card(t, nick)
        if not url or not card_row:
            raise BizError(BizCode.DUP, "这个节气的卡已经领过了")
        card_row.card_image_url = url
        db.commit()
        return {
            "termId": t.term_id,
            "name": t.name,
            "cardImageUrl": url,
            "rendered": True,
            "term": _term_out(t, nick),
            "claimedAt": (
                card_row.claimed_at.isoformat(sep=" ") if card_row.claimed_at else None
            ),
        }

    url = _render_card(t, nick)
    rendered = url is not None

    # 渲染失败时给一个明确的降级标记，前端用 Canvas 兜底
    card_url = url or f"fallback:{t.term_id}"

    db.add(
        TermClaim(user_id=user.id, year=now.year, term_id=t.term_id)
    )
    db.add(
        TermCard(
            user_id=user.id,
            year=now.year,
            term_id=t.term_id,
            card_image_url=card_url,
            claimed_at=now,
        )
    )
    db.commit()

    return {
        "termId": t.term_id,
        "name": t.name,
        "cardImageUrl": card_url,
        "rendered": rendered,
        "term": _term_out(t, nick),
        "claimedAt": now.isoformat(sep=" "),
    }


def my_cards(db: Session, user: User) -> dict:
    rows = db.scalars(
        select(TermCard)
        .where(TermCard.user_id == user.id)
        .order_by(TermCard.claimed_at.desc())
    ).all()
    terms = {t.term_id: t for t in db.scalars(select(SolarTerm)).all()}

    out = []
    for c in rows:
        t = terms.get(c.term_id)
        out.append(
            {
                "termId": c.term_id,
                "name": t.name if t else c.term_id,
                "year": c.year,
                "cardImageUrl": c.card_image_url,
                "claimedAt": c.claimed_at.isoformat(sep=" ") if c.claimed_at else None,
            }
        )
    return {"list": out, "total": len(out)}


def all_terms(db: Session, user: User) -> dict:
    """24 节气图鉴：已领/未领。"""
    now = datetime.now()
    claimed = {
        c.term_id
        for c in db.scalars(
            select(TermClaim).where(
                TermClaim.user_id == user.id, TermClaim.year == now.year
            )
        ).all()
    }
    rows = sorted(
        db.scalars(select(SolarTerm)).all(), key=lambda t: t.month * 100 + t.day
    )
    return {
        "list": [
            {
                **_term_out(t, user.nick),
                "claimed": t.term_id in claimed,
            }
            for t in rows
        ],
        "claimedCount": len(claimed),
        "total": len(rows),
    }