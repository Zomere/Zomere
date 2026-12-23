# -*- coding: utf-8 -*-
"""岁时来信 v4 渲染器：蓝调国风定稿样式（老师评审版）的参数化合成服务本体。
输入：背景图 + 节气展示数据 + 玩家名；输出：1086x1448 成品卡 PNG。
文字全部动态绘制，背景像素不改。两套密度预设：
  airy    —— 干净留白到 56% 的新底图（如蓝调立春底图）
  compact —— 留白仅到 43% 的组件包原底图
设计参数同步导出 design_tokens_v4.json，供小程序 Canvas 移植对齐。
"""
import json, os
from PIL import Image, ImageDraw
from app.services.render_card import (font, wrap, draw_spaced, make_seal, scrim, pick,
                                          PKG, ROOT, F_SERIF, F_KAI, F_XINGKA, FONTS)

def _pick_title():
    for n in ("STXINWEI.TTF", "MaShanZheng-Regular.ttf"):
        p = os.path.join(FONTS, n)
        if os.path.exists(p):
            return p
    return pick("STXINWEI.TTF", "MaShanZheng-Regular.ttf", "STKAITI.TTF", "simkai.ttf")

F_TITLE = _pick_title()   # 华文新魏（本机）/ 马善政毛笔楷（容器）

PRESETS = {
    "airy": dict(
        start=78, clean=0.56,
        title=116, title_block=150, g_title=48,
        pill_h=54, pill_fs=30, g_pill=46,
        cult_fs=32, cult_lh=46, g_cult=24,
        div_h=24, g_div=22,
        quote_fs=40, quote_lh=56, g_quote=14,
        cred_fs=24, cred_h=30, g_cred=40,
        psy_fs=32, psy_lh=50, g_psy=26,
        sig_fs=32, sig_h=40, indent=64,
    ),
    "compact": dict(
        start=90, clean=0.43,
        title=88, title_block=112, g_title=16,
        pill_h=48, pill_fs=28, g_pill=14,
        cult_fs=31, cult_lh=44, g_cult=12,
        div_h=20, g_div=10,
        quote_fs=36, quote_lh=50, g_quote=8,
        cred_fs=23, cred_h=28, g_cred=16,
        psy_fs=30, psy_lh=42, g_psy=12,
        sig_fs=31, sig_h=36, indent=60,
    ),
}

SEASONS = {
    "spring": dict(ink=(43,75,104), meta=(96,120,148), accent=(126,164,120), pill=(205,218,235)),
    "summer": dict(ink=(38,84,80),  meta=(92,128,124), accent=(110,160,130), pill=(200,224,218)),
    "autumn": dict(ink=(112,74,40), meta=(150,120,92), accent=(176,130,70),  pill=(232,218,198)),
    "winter": dict(ink=(74,56,44),  meta=(150,138,126), accent=(194,101,60), pill=(232,214,196)),
}

def leaf_tile(L, W, ang, color):
    t = Image.new("RGBA", (L*4, W*4), (0,0,0,0))
    td = ImageDraw.Draw(t)
    td.ellipse([0, 0, L*4-1, W*4-1], fill=color+(255,))
    return t.rotate(ang, expand=True, resample=Image.BICUBIC).resize((L, W), Image.LANCZOS)

def paste_leaf(img, cx, cy, L, W, ang, color):
    t = leaf_tile(L, W, ang, color)
    img.paste(t, (int(cx-t.width/2), int(cy-t.height/2)), t)

def swash(d, x0, x1, ybase, h, color, width=3):
    """两端齐、中间下沉的草叶弧线（按采样折线绘制，不会像 arc 端点抬升穿字）"""
    pts = []
    for i in range(49):
        t = i/48
        pts.append((x0 + (x1-x0)*t, ybase + h*(4*t*(1-t))))
    d.line(pts, fill=color, width=width)

def render_v4(term, cfg, bg_path, out, preset="airy"):
    P = PRESETS[preset]
    C = SEASONS[cfg["season"]]
    ink, meta, accent, pillc = C["ink"], C["meta"], C["accent"], C["pill"]
    bg = Image.open(bg_path).convert("RGBA")
    W, H = bg.size
    X0, X1 = int(W*0.10), int(W*0.90)
    CW = X1-X0
    img = scrim(bg, top_alpha=0.10, end_y=P["clean"])
    d = ImageDraw.Draw(img)

    salut = term["personalized_line"].replace("{{player_id}}", cfg["player"])
    credit = "—— " + term["quote_credit_short"]
    seal = make_seal(60)

    tf = font(F_TITLE, P["title"])
    enf = font(F_SERIF, 22 if preset=="airy" else 20, 500)
    mf = font(F_SERIF, 22 if preset=="airy" else 20, 400)
    pf = font(F_KAI, P["pill_fs"])
    cf = font(F_SERIF, P["cult_fs"], 400)
    qf = font(F_KAI, P["quote_fs"])
    crf = font(F_SERIF, P["cred_fs"], 400)
    yf = font(F_SERIF, P["psy_fs"], 400)
    sf = font(F_XINGKA, P["sig_fs"])

    cult = wrap(term["cultural_context"], cf, CW)
    quote = wrap(term["classical_quote"], qf, CW)
    # 解析段：首行缩进后重新断行
    psy = []
    cur = ""
    for ch in term["psychology_text"]:
        limit = CW - P["indent"] if not psy else CW
        if yf.getlength(cur+ch) <= limit:
            cur += ch
        elif ch in "。，、；：？！》」』）…—·”’":
            cur += ch
        else:
            psy.append(cur); cur = ch
    if cur: psy.append(cur)

    heights = (P["title_block"] + P["pill_h"] + len(cult)*P["cult_lh"] + P["div_h"]
               + len(quote)*P["quote_lh"] + P["cred_h"] + len(psy)*P["psy_lh"] + P["sig_h"])
    gaps = dict(t=P["g_title"], p=P["g_pill"], c=P["g_cult"], dv=P["g_div"],
                q=P["g_quote"], cr=P["g_cred"], y=P["g_psy"])
    limit = int(H*P["clean"]) - P["start"]
    total = heights + sum(gaps.values())
    if total > limit:                      # 留白不足时只压缩段间距，不缩字号
        k = max(0.0, (limit - heights) / sum(gaps.values()))
        gaps = {key: int(v*k) for key, v in gaps.items()}

    y = P["start"]
    # 毛笔标题 + 草叶饰线（依据实际字形 bbox 定位，任何字号都不穿字）
    d.text((X0-6, y), term["term_name"], font=tf, fill=ink)
    tw = tf.getlength(term["term_name"])
    tb = tf.getbbox(term["term_name"])          # 相对绘制原点的字形墨迹框
    g_bottom = y + tb[3]
    swash(d, X0-6+tb[0]-8, X0-6+tb[2]+14, g_bottom + 9, 22, accent+(230,), 3)
    paste_leaf(img, X0+2, g_bottom+12, 26, 10, -32, accent)
    paste_leaf(img, X0+26, g_bottom+17, 22, 9, -12, accent)
    # 竖分隔线 + 英文/编号小注
    mx = X0 + int(tw) + 40
    d.line([mx, y+34, mx, y+P["title_block"]-40], fill=ink+(160,), width=2)
    draw_spaced(d, (mx+24, y+40), cfg["en"], enf, meta, 2)
    d.text((mx+24, y+80), cfg["meta2"], font=mf, fill=meta)
    # 右上印章
    img.paste(seal, (W-109-seal.width, 107), seal)
    y += P["title_block"] + gaps["t"]

    # 胶囊称呼 + 引线
    pw = pf.getlength(salut) + 48
    d.rounded_rectangle([X0-28, y, X0-28+pw, y+P["pill_h"]], radius=P["pill_h"]//2, fill=pillc+(255,))
    d.text((X0-4, y+(P["pill_h"]-P["pill_fs"])//2 - 2), salut, font=pf, fill=ink)
    d.line([X0-28+pw+22, y+P["pill_h"]//2, X1, y+P["pill_h"]//2], fill=ink+(110,), width=2)
    y += P["pill_h"] + gaps["p"]

    # 文化线索
    for ln in cult:
        d.text((X0, y), ln, font=cf, fill=ink); y += P["cult_lh"]
    y += gaps["c"]

    # 草叶分隔线（三叶小枝，避免过小成墨点）
    cyc = y + P["div_h"]//2
    d.line([X0+CW*0.14, cyc, X0+CW/2-34, cyc], fill=ink+(110,), width=2)
    d.line([X0+CW/2+34, cyc, X1-CW*0.14, cyc], fill=ink+(110,), width=2)
    paste_leaf(img, X0+CW/2, cyc-6, 24, 10, 90, accent)
    paste_leaf(img, X0+CW/2-11, cyc+1, 20, 9, 55, accent)
    paste_leaf(img, X0+CW/2+11, cyc+1, 20, 9, 125, accent)
    y += P["div_h"] + gaps["dv"]

    # 引文居中
    for ln in quote:
        lw = qf.getlength(ln)
        d.text((X0+(CW-lw)/2, y), ln, font=qf, fill=ink); y += P["quote_lh"]
    y += gaps["q"]

    # 出处
    cw_ = crf.getlength(credit)
    d.text((X1-cw_, y), credit, font=crf, fill=meta)
    y += P["cred_h"] + gaps["cr"]

    # 解析段：首行缩进两字符
    for i, ln in enumerate(psy):
        d.text((X0 + (P["indent"] if i==0 else 0), y), ln, font=yf, fill=ink); y += P["psy_lh"]
    y += gaps["y"]

    # 落款 + 草叶 underline
    sig = "—— " + term["signature"]
    sw = sf.getlength(sig)
    sx = X1 - sw
    d.text((sx, y), sig, font=sf, fill=ink)
    sb = sf.getbbox(sig)
    swash(d, sx+sb[0]+36, sx+sb[2]+2, y+sb[3]+7, 18, accent+(210,), 2)
    y += P["sig_h"]

    print(term["term_name"], preset, "end", y, "limit", int(H*P["clean"]), "ok" if y <= int(H*P["clean"]) else "OVERFLOW")
    img.convert("RGB").save(out, quality=95)
    return P

if __name__ == "__main__" and False:  # 并入主后端后禁用独立入口
    data = json.load(open(PKG + r"\solar_terms_display.json", encoding="utf-8"))
    terms = {t["term_id"]: t for t in data}
    os.makedirs(ROOT + r"\样卡", exist_ok=True)
    render_v4(terms["01"], dict(season="spring", en="BEGINNING OF SPRING",
              meta2="二十四节气 · 春 · 01 / 24", player="建鹏"),
              ROOT + r"\样卡\bg_lichun_blue.png", ROOT + r"\样卡\01_立春_v4.png", "airy")
    render_v4(terms["22"], dict(season="winter", en="WINTER SOLSTICE",
              meta2="二十四节气 · 冬 · 22 / 24", player="建鹏"),
              PKG + r"\images\22_dongzhi.png", ROOT + r"\样卡\22_冬至_v4.png", "compact")
    json.dump(dict(presets=PRESETS, seasons=SEASONS,
                   fonts=dict(title="STXINWEI(华文新魏)", serif="NotoSerifSC(思源宋体)",
                              kai="simkai(楷体)", xingkai="STXINGKA(华文行楷)"),
                   safe_area=dict(x=0.10, width=0.80, y_airy=0.054, y_compact=0.062),
                   ornaments=["title_leaf_swash", "vertical_rule", "pill_salutation",
                              "leaf_divider", "seal_top_right", "signature_leaf_underline"],
                   rules=["首行缩进两字符", "引文居中", "祝福段不上卡面", "文字不烘焙进背景"]),
              open(ROOT + r"\design_tokens_v4.json", "w", encoding="utf-8"), ensure_ascii=False, indent=2)
    print("tokens exported")