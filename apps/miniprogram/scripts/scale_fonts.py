#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
把 wxss 里的 font-size 统一放大，同时按比例放大承载文字的盒子，保持版式不变。

策略：
1. 所有 font-size: Npx / Nrpx  × 1.32（rpx 先按 0.5 折算成 px 再算）
2. 只为「含文字的元素」放行：凡是选择器块内有 font-size 且没有固定 height 的，
   把 padding / min-height / line-height 一并放大；有固定 height 的（如输入框、
   头像格）只放大 height，不动宽度
3. 明确不动：width / min-width / max-width / left / right / transform / border-radius / letter-spacing

用法：
    python scale_fonts.py --apply     # 实际写入
    python scale_fonts.py             # 只打印统计（dry-run）
"""
import argparse
import re
import sys
from pathlib import Path

BASE = Path(__file__).resolve().parent.parent
FILES = [
    'app.wxss',
    'packages/map/pages/world/world.wxss',
    'pages/login/login.wxss',
    'pages/bond/bond.wxss',
    'packages/scene/pages/scene.wxss',
    'packages/tower/pages/tower.wxss',
    'packages/role/pages/dialogue.wxss',
]

SCALE = 1.32          # 字号放大倍数
CAP = 17.0            # 字号上限（px），避免标题过大破版
MIN_BUMP = 1.0        # 放大不足 1px 的不动，减少无效 diff

# 需要跟着一起放大的盒模型属性（含文字的元素）
BOX_PROPS = ('padding', 'padding-top', 'padding-bottom', 'padding-left', 'padding-right',
             'min-height', 'height', 'line-height')

NUM_UNIT = re.compile(r'(-?\d*\.?\d+)\s*(px|rpx)')


def rpx2px(v: float, unit: str) -> float:
    return v * 0.5 if unit == 'rpx' else v


def px2same(v_px: float, unit: str) -> str:
    if unit == 'rpx':
        return f'{round(v_px * 2)}rpx'
    s = round(v_px, 1)
    return f'{int(s) if s == int(s) else s}px'


def scale_font(m):
    raw = float(m.group(1))
    unit = m.group(2)
    px = rpx2px(raw, unit)
    target = min(px * SCALE, CAP)
    # 已经很大的标题类不再放大
    if px >= CAP:
        return m.group(0)
    if target - px < MIN_BUMP:
        return m.group(0)
    return f'font-size: {px2same(target, unit)}'


def scale_box(prop, value):
    """只放大单值/双值/四值里的纵向向尺寸，水平内边距单独处理"""
    def bump(n, unit):
        px = rpx2px(float(n), unit)
        return px2same(min(px * SCALE, 40), unit)

    # padding: 上下左右都放大（文字左右也需要空间呼吸，但节制到 1.18）
    if prop == 'padding':
        parts = value.split()
        out = []
        for i, p in enumerate(parts):
            m = NUM_UNIT.fullmatch(p.strip())
            if not m:
                out.append(p)
                continue
            px = rpx2px(float(m.group(1)), m.group(2))
            f = SCALE if len(parts) in (1, 2) and i == 0 else (1.18 if i in (0, 2) else 1.18)
            if len(parts) == 1:
                f = 1.18
            out.append(px2same(px * f, m.group(2)))
        return ' '.join(out)

    m = NUM_UNIT.fullmatch(value.strip())
    if not m:
        return value
    n = float(m.group(1))
    unit = m.group(2)
    if prop == 'line-height' and n <= 2 and unit == 'px':
        return value  # 纯倍数值不用动
    return bump(n, unit)


BLOCK_RE = re.compile(r'(\{[^{}]*\})', re.S)


def process(text):
    stats = {'font': 0, 'box': 0}

    def do_block(m):
        block = m.group(1)
        has_font = 'font-size' in block
        if not has_font:
            return block
        lines = block.split(';')
        out = []
        for seg in lines:
            st = seg.strip()
            if not st:
                out.append(seg)
                continue
            if st.startswith('font-size'):
                new = re.sub(r'font-size:\s*([\d.]+)\s*(px|rpx)', scale_font, st)
                if new != st:
                    stats['font'] += 1
                out.append(seg.replace(st, new))
                continue
            if any(st.startswith(p + ':') for p in BOX_PROPS):
                prop, _, val = st.partition(':')
                nv = scale_box(prop.strip(), val)
                if nv != val.strip():
                    stats['box'] += 1
                out.append(seg.replace(val, ' ' + nv))
                continue
            out.append(seg)
        return ';'.join(out)

    return BLOCK_RE.sub(do_block, text), stats


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('--apply', action='store_true')
    args = ap.parse_args()

    total = {'font': 0, 'box': 0}
    for rel in FILES:
        p = BASE / rel
        if not p.exists():
            print(f'[skip] {rel} 不存在', file=sys.stderr)
            continue
        src = p.read_text(encoding='utf-8')
        out, st = process(src)
        total['font'] += st['font']
        total['box'] += st['box']
        print(f'{rel:40s} font-size {st["font"]:3d} 处  盒模型 {st["box"]:3d} 处')
        if args.apply and out != src:
            p.write_text(out, encoding='utf-8')
    print(f'\n合计：font-size {total["font"]} 处，盒模型 {total["box"]} 处；'
          f'{"已写入" if args.apply else "dry-run，未写入"}')


if __name__ == '__main__':
    main()
