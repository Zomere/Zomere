# -*- coding: utf-8 -*-
"""节气卡字体自检 + 渲染自检（在 apps/server 目录下跑）。

    D:\\python\\python.exe 检查字体.py

做三件事：
1. 扫 C:\\Windows\\Fonts，逐个报告节气卡需要的 5 种字体在不在；
2. 在 D:\\qiguangzhen\\apps\\server\\fonts\\ 里找开源替代字体（有就用，优先于系统）；
3. 用查到的字体链真渲一张「立春」到 static\\cards\\_fontcheck.jpg，
   并打印每一档最终命中的字体文件名——一眼就能看出哪一档是"退而求其次"。

Windows 自带字体缺失时的补装办法见《字体说明.txt》。
"""
import os
import sys
from pathlib import Path

WIN_FONTS = Path(os.environ.get("FONT_DIR", r"C:\Windows\Fonts"))

# 节气卡 5 类字体的候选链（顺序 = 优先级，与 render_card.py 保持一致）
NEED = {
    "标题（毛笔楷）": ["STXINWEI.TTF", "FZSTK.TTF", "simkai.ttf", "STKAITI.TTF",
                       "MaShanZheng-Regular.ttf"],
    "正文（宋体）": ["NotoSerifSC-VF.ttf", "NotoSerifSC-Regular.otf",
                     "NotoSerifCJKsc-Regular.otf", "STZHONGS.TTF", "simsun.ttc",
                     "msyh.ttc"],
    "引文/称呼（楷体）": ["simkai.ttf", "STKAITI.TTF", "LXGWWenKai-Regular.ttf"],
    "落款（行楷）": ["STXINGKA.TTF", "STXINGKA.TTF".replace(".TTF", ".ttf"),
                     "MaShanZheng-Regular.ttf"],
    "印章（中宋）": ["STZHONGS.TTF", "simsun.ttc", "NotoSerifSC-Regular.otf"],
}


def find(name_list):
    """按候选链找字体：先 apps/server/fonts/，再 C:\\Windows\\Fonts，大小写不敏感。"""
    local = Path(__file__).resolve().parent / "fonts"
    for name in name_list:
        for base in (local, WIN_FONTS):
            p = base / name
            if p.exists():
                return p
        # 大小写不敏感兜底（有的系统存成 stkaiti.ttf）
        for base in (local, WIN_FONTS):
            if not base.exists():
                continue
            low = name.lower()
            for f in base.iterdir():
                if f.is_file() and f.name.lower() == low:
                    return f
    return None


def main() -> None:
    print("=" * 66)
    print(f"字体目录：{WIN_FONTS}（存在：{WIN_FONTS.exists()}）")
    local = Path(__file__).resolve().parent / "fonts"
    print(f"本地补充：{local}（存在：{local.exists()}）")
    print("=" * 66)

    ok, fallback, missing = [], [], []
    for label, names in NEED.items():
        hit = find(names)
        if hit is None:
            missing.append(label)
            print(f"[缺失] {label:<18} 候选：{', '.join(names[:3])} …")
            continue
        # 命中第一档 = 原版字体；否则是替代字体
        first = find([names[0]])
        if first is not None and hit.name.lower() == first.name.lower():
            ok.append(label)
            print(f"[原版] {label:<18} {hit.name}")
        else:
            fallback.append(label)
            print(f"[替代] {label:<18} {hit.name}  （理想应为 {names[0]}）")

    print("-" * 66)
    print(f"原版命中 {len(ok)} / 替代 {len(fallback)} / 缺失 {len(missing)}")
    if missing:
        print("\n缺失的字体请按《字体说明.txt》里的办法补装。")
    if fallback:
        print("替代字体会让卡面与母版有字形差异，但不影响出卡。")

    # ── 真渲一张验证 ──
    print("-" * 66)
    try:
        from app.services import render_card_v4 as v4
        from app.services import render_card as rc
        print("渲染器实际加载的字体：")
        print(f"  标题 : {v4.F_TITLE}")
        print(f"  正文 : {rc.F_SERIF}")
        print(f"  楷体 : {rc.F_KAI}")
        print(f"  行楷 : {rc.F_XINGKA}")
        print(f"  印章 : {rc.F_ZSONG}")

        term = {
            "term_name": "立春",
            "cultural_context": "东风试着松开薄冰，柳梢还未成荫，迎春的心意已先到人家。",
            "classical_quote": "律回岁晚冰霜少，春到人间草木知。",
            "quote_credit_short": "宋·张栻《立春偶成》",
            "psychology_text": "重新开始，可以从一件愿意亲手去做的小事算起，不必等到对未来有了完整的把握。",
            "personalized_line": "致 守夜人：",
            "signature": "栖光镇 · 岁时来信",
        }
        cfg = dict(season="spring", en="BEGINNING OF SPRING",
                   meta2="二十四节气 · 春 · 01 / 24", player="守夜人")
        bg = Path(__file__).resolve().parent / "assets" / "backgrounds_v4" / "01_lichun.jpg"
        out = Path(__file__).resolve().parent / "static" / "cards" / "_fontcheck.jpg"
        out.parent.mkdir(parents=True, exist_ok=True)
        if bg.exists():
            v4.render_v4(term, cfg, str(bg), str(out), "compact")
            print(f"\n试渲染完成：{out}")
            print("打开这张图，对照 new-chat《成品_jpg/01_立春.jpg》看字形是否一致。")
        else:
            print(f"\n[跳过试渲染] 缺底图 {bg}")
    except Exception as e:  # noqa: BLE001
        print(f"\n[试渲染失败] {type(e).__name__}: {e}")


if __name__ == "__main__":
    main()
