# -*- coding: utf-8 -*-
"""岁时来信·二十四节气 卡面动态合成样卡渲染器
模拟客户端合成层：背景 PNG 不改，文字与装饰全部代码叠加。
"""
import json, math, os, random
from PIL import Image, ImageDraw, ImageFont, ImageFilter

ROOT = os.environ.get("QG_ROOT", os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__)))))
PKG = os.environ.get("QG_PKG", os.path.join(ROOT, "assets", "terms_hd"))
FONTS = os.environ.get("FONT_DIR", r"C:\Windows\Fonts")

# 本地补充字体目录（容器/服务器上放开源替代字体，或从 Windows 拷过来的版权字体）
LOCAL_FONT_DIR = os.environ.get(
    "QG_FONT_DIR", os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "..", "fonts")
)
LOCAL_FONT_DIR = os.path.abspath(LOCAL_FONT_DIR)


def pick(*names):
    """取第一个存在的字体文件：本机 Windows 字体 → 本地 fonts/ → 开源替代 → 智能兜底。

    ★ 2026-11-23 修正两处原版缺陷：
      1. 原版最后一档返回不存在的路径，truetype 直接抛异常（整张卡降级）；
      2. 原版 fc-list 兜底按系统返回顺序取第一个中文字体，Linux 上会命中
         NotoSansCJK-Bold，导致「楷体/行楷」全都渲染成粗黑体，卡面字形错乱。
         现改为按"衬线 / 黑白体 / 非粗体"打分，挑最接近的替代，绝不退到加粗黑体。
    """
    search_dirs = [LOCAL_FONT_DIR, FONTS,
                   "/usr/share/fonts/truetype/qiguang",
                   "/usr/share/fonts/opentype/noto",
                   "/usr/share/fonts/truetype/noto"]
    for n in names:
        for d in search_dirs:
            p = os.path.join(d, n)
            if os.path.exists(p):
                return p
        # 大小写不敏感（有的系统存成 stkaiti.ttf / simsun.TTC）
        low = n.lower()
        for d in search_dirs:
            try:
                for f in os.listdir(d):
                    if f.lower() == low and os.path.isfile(os.path.join(d, f)):
                        return os.path.join(d, f)
            except OSError:
                continue

    # 智能兜底：优先衬线（宋/明），排最后的是加粗黑体
    try:
        import subprocess
        out = subprocess.run(["fc-list", ":lang=zh", "--format=%{file}\\n"],
                             capture_output=True, text=True, timeout=5).stdout
        cands = [ln.strip() for ln in out.splitlines()
                 if ln.strip() and os.path.exists(ln.strip())]
        if cands:
            def score(path):
                n = os.path.basename(path).lower()
                s = 0
                if "serif" in n or "song" in n or "ming" in n:
                    s -= 20          # 衬线最接近正文/楷体的气质
                if "kai" in n:
                    s -= 15
                if "bold" in n:
                    s += 40          # 加粗黑体最不想要
                if "sans" in n:
                    s += 10
                return s
            cands.sort(key=score)
            return cands[0]
    except Exception:
        pass
    return os.path.join(FONTS, names[0])

F_SERIF = pick("NotoSerifSC-VF.ttf", "NotoSerifCJKsc-Regular.otf", "NotoSerifCJK-Regular.ttc", "STZHONGS.TTF", "simsun.ttc", "msyh.ttc")  # 思源宋体
F_SANS  = pick("NotoSansSC-VF.ttf", "NotoSansCJKsc-Regular.otf", "NotoSansCJK-Regular.ttc", "msyh.ttc", "simsun.ttc")       # 思源黑体
F_KAI   = pick("simkai.ttf", "STKAITI.TTF", "simkai.TTF", "LXGWWenKai-Regular.ttf", "NotoSerifCJK-Regular.ttc")                 # 楷体 / 霞鹜文楷
F_XINGKA= pick("STXINGKA.TTF", "STXINGKA.TTF".lower(), "MaShanZheng-Regular.ttf", "LXGWWenKai-Regular.ttf")              # 行楷 / 马善政毛笔
F_ZSONG = pick("STZHONGS.TTF", "NotoSerifSC-VF.ttf", "NotoSerifCJK-Regular.ttc", "simsun.ttc")                   # 印章字

def font(path, size, weight=None):
    f = ImageFont.truetype(path, size)
    if weight is not None:
        try: f.set_variation_by_axes([weight])
        except Exception: pass
    return f

NO_LINE_START = set("。，、；：？！》」』）〉…—·”’%,.!?)")

def wrap(text, f, maxw):
    """贪心断行 + 标点禁则（悬挂标点）"""
    lines, cur = [], ""
    for ch in text:
        trial = cur + ch
        if f.getlength(trial) <= maxw:
            cur = trial
        else:
            if ch in NO_LINE_START:
                cur = trial          # 标点悬挂行尾
            else:
                lines.append(cur); cur = ch
    if cur: lines.append(cur)
    return lines

def draw_spaced(d, xy, text, f, fill, spacing):
    x, y = xy
    for ch in text:
        d.text((x, y), ch, font=f, fill=fill)
        x += f.getlength(ch) + spacing
    return x

def spaced_width(text, f, spacing):
    return sum(f.getlength(c) for c in text) + spacing * (len(text) - 1)

# ---------- 装饰部件 ----------
def make_seal(size=66):
    """朱红印章：栖光镇印（右起竖读）"""
    s = 4
    im = Image.new("RGBA", (size*s, size*s), (0,0,0,0))
    d = ImageDraw.Draw(im)
    red = (166, 59, 42, 235)
    r = int(size*s*0.14)
    d.rounded_rectangle([2*s,2*s,size*s-2*s,size*s-2*s], radius=r, fill=red)
    # 内框
    m = int(size*s*0.10)
    d.rounded_rectangle([m,m,size*s-m,size*s-m], radius=r//2, outline=(255,246,238,210), width=s)
    f = font(F_ZSONG, int(size*s*0.34))
    chars = [("栖",0.72,0.28),("光",0.72,0.72),("镇",0.28,0.28),("印",0.28,0.72)]
    for ch,cx,cy in chars:
        bb = d.textbbox((0,0), ch, font=f)
        w,h = bb[2]-bb[0], bb[3]-bb[1]
        d.text((size*s*cx-w/2-bb[0], size*s*cy-h/2-bb[1]), ch, font=f, fill=(255,246,238,240))
    # 印泥斑驳：随机擦除小点
    rnd = random.Random(7)
    px = im.load()
    for _ in range(int(size*s*3)):
        x = rnd.randrange(size*s); y = rnd.randrange(size*s)
        if px[x,y][3] > 0 and rnd.random() < 0.5:
            px[x,y] = (px[x,y][0], px[x,y][1], px[x,y][2], rnd.randrange(60,160))
    im = im.resize((size,size), Image.LANCZOS).rotate(-3, expand=True, resample=Image.BICUBIC)
    return im

def make_icon(kind, color, size=34):
    """物候小图标：bud 柳芽 / plum 梅花"""
    s = 4
    im = Image.new("RGBA",(size*s,size*s),(0,0,0,0))
    d = ImageDraw.Draw(im)
    c = color + (255,)
    cx = size*s/2
    if kind == "bud":
        d.arc([cx-14*s, 6*s, cx+10*s, 30*s], 200, 340, fill=c, width=int(1.6*s))
        leaf = Image.new("RGBA",(16*s,8*s),(0,0,0,0))
        ld = ImageDraw.Draw(leaf)
        ld.ellipse([0,0,16*s-1,8*s-1], outline=c, width=int(1.4*s))
        im.paste(leaf.rotate(35, expand=True, resample=Image.BICUBIC), (int(cx-2*s), int(4*s)), leaf.rotate(35, expand=True, resample=Image.BICUBIC))
        im.paste(leaf.rotate(-30, expand=True, resample=Image.BICUBIC), (int(cx-15*s), int(12*s)), leaf.rotate(-30, expand=True, resample=Image.BICUBIC))
    elif kind == "plum":
        R = 6.2*s
        for i in range(5):
            a = math.radians(90 + i*72)
            x, y = cx + R*math.cos(a), cx - R*math.sin(a)
            d.ellipse([x-4.4*s,y-4.4*s,x+4.4*s,y+4.4*s], outline=c, width=int(1.4*s))
        d.ellipse([cx-1.8*s,cx-1.8*s,cx+1.8*s,cx+1.8*s], fill=c)
    return im.resize((size,size), Image.LANCZOS)

def scrim(img, top_alpha=0.12, end_y=0.50):
    """文字区极淡白色渐变，保证任意底图上的对比度"""
    W,H = img.size
    ov = Image.new("L",(1,H),0)
    for y in range(H):
        t = y/(H*end_y)
        a = int(255*top_alpha*max(0.0,1.0-t)) if t<1 else 0
        ov.putpixel((0,y),a)
    ov = ov.resize((W,H))
    white = Image.new("RGBA",(W,H),(255,253,248,255))
    white.putalpha(ov)
    return Image.alpha_composite(img, white)

# ---------- 主渲染 ----------
def render(term, cfg, out):
    bg = Image.open(PKG + "\\images\\" + term["image_id"]).convert("RGBA")
    W,H = bg.size
    sa = term["text_safe_area"]
    X0 = int(W*sa["x"]); X1 = int(W*(sa["x"]+sa["width"]))
    Y0 = int(H*sa["y"]); Y1 = int(H*(sa["y"]+sa["height"]))
    CW = X1-X0; AH = Y1-Y0
    ink, body_c, accent, meta_c = cfg["ink"], cfg["body"], cfg["accent"], cfg["meta"]

    img = scrim(bg)
    d = ImageDraw.Draw(img)

    player = cfg["player"]
    salut = term["personalized_line"].replace("{{player_id}}", player)
    credit = "—— " + term["quote_credit_short"]
    quote = term["classical_quote"]

    seal = make_seal(60)
    icon = make_icon(cfg["icon"], accent, 28)

    title_f = font(F_SERIF, 74, 900)
    meta1_f = font(F_SANS, 21, 500)
    meta2_f = font(F_SANS, 21, 400)
    salut_f = font(F_KAI, 31)
    credit_f = font(F_SANS, 24, 400)
    sig_f = font(F_XINGKA, 33)
    quote_f = font(F_KAI, 34)

    # 自适应正文字号：从 31 递减直到全部内容放进安全区
    for bs in range(31, 24, -1):
        bf = font(F_SANS, bs, 400)
        lh = bs + 10
        cult = wrap(term["cultural_context"], bf, CW)
        psy  = wrap(term["psychology_text"], bf, CW)
        bless= wrap(term["blessing_text"], bf, CW)
        ql   = wrap(quote, quote_f, CW-24)
        g = dict(title=24, salut=10, cult=8, div=4, quote=4, credit=8, psy=6, bless=10)
        total = (84 + g["title"] + 34 + g["salut"] + len(cult)*lh + g["cult"]
                 + 22 + g["div"] + len(ql)*40 + g["quote"] + 26 + g["credit"]
                 + len(psy)*lh + g["psy"] + len(bless)*lh + g["bless"] + 34)
        if total <= AH: break
    scale = min(1.0, AH/total)
    g = {k: int(v*scale) for k,v in g.items()}

    y = Y0
    # 标题行：大字节气名 + 英文/编号小注 + 印章
    d.text((X0, y), term["term_name"], font=title_f, fill=ink)
    tw = title_f.getlength(term["term_name"])
    mx = X0 + tw + 26
    draw_spaced(d, (mx, y+14), cfg["en"], meta1_f, meta_c, 3)
    d.text((mx, y+46), cfg["meta2"], font=meta2_f, fill=meta_c)
    img.paste(seal, (X1-seal.width, y+6), seal)
    y += 84 + g["title"]

    # 称呼
    d.text((X0, y), salut, font=salut_f, fill=ink)
    y += 34 + g["salut"]

    # 文化线索
    for ln in cult:
        d.text((X0, y), ln, font=bf, fill=body_c); y += lh
    y += g["cult"]

    # 物候分隔线
    cyc = y + 11
    iw = icon.width
    d.line([X0+CW*0.18, cyc, X0+CW/2-iw/2-14, cyc], fill=accent+(120,), width=2)
    d.line([X0+CW/2+iw/2+14, cyc, X1-CW*0.18, cyc], fill=accent+(120,), width=2)
    img.paste(icon, (int(X0+CW/2-iw/2), int(cyc-iw/2)), icon)
    y += 22 + g["div"]

    # 引文（楷体 + 左侧强调色竖线）
    qy0 = y
    for ln in ql:
        d.text((X0+24, y), ln, font=quote_f, fill=ink); y += 40
    d.rounded_rectangle([X0, qy0+6, X0+5, y-10], radius=2, fill=accent+(255,))
    y += g["quote"]
    # 出处右对齐
    cw_ = credit_f.getlength(credit)
    d.text((X1-cw_, y), credit, font=credit_f, fill=meta_c)
    y += 26 + g["credit"]

    # 心理延伸
    for ln in psy:
        d.text((X0, y), ln, font=bf, fill=body_c); y += lh
    y += g["psy"]

    # 祝福
    for ln in bless:
        d.text((X0, y), ln, font=bf, fill=body_c); y += lh
    y += g["bless"]

    # 落款（行楷，右对齐，缀小红点）
    sig = term["signature"]
    sw = sig_f.getlength(sig)
    sx = X1 - sw
    d.text((sx, y), sig, font=sig_f, fill=ink)
    d.ellipse([sx-22, y+14, sx-12, y+24], fill=(166,59,42,230))

    print(term["term_name"], "body", bs, "total", total, "limit", AH, "end_y", y+34, "Y1", Y1)
    img.convert("RGB").save(out, quality=95)

if __name__ == "__main__":
    data = json.load(open(PKG + r"\solar_terms_display.json", encoding="utf-8"))
    terms = {t["term_id"]: t for t in data}
    import os
    os.makedirs(ROOT + r"\样卡", exist_ok=True)
    render(terms["01"], dict(
        ink=(51,64,47), body=(61,61,58), accent=(124,143,90), meta=(138,138,130),
        en="BEGINNING OF SPRING", meta2="二十四节气 · 春 · 01 / 24",
        icon="bud", player="建鹏",
    ), ROOT + r"\样卡\01_立春_样卡.png")
    render(terms["22"], dict(
        ink=(74,56,44), body=(69,59,51), accent=(194,101,60), meta=(150,138,126),
        en="WINTER SOLSTICE", meta2="二十四节气 · 冬 · 22 / 24",
        icon="plum", player="建鹏",
    ), ROOT + r"\样卡\22_冬至_样卡.png")