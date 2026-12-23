#!/usr/bin/env python3
"""微信小程序包体积检查（提交前必跑）

微信硬约束：主包 ≤ 2MB，单个分包 ≤ 2MB，所有包合计 ≤ 20MB。
超限会导致开发者工具预览白屏 / 无法上传。

用法：
    python scripts/check-miniprogram-size.py [apps/miniprogram]

退出码：0 合格；1 超限。
"""
import sys
import pathlib

MAIN_LIMIT = 2.0
SUB_LIMIT = 2.0
TOTAL_LIMIT = 20.0
MB = 1048576

# 不参与打包的目录/文件（与 project.config.json 的 packOptions 保持一致）
IGNORE_DIRS = {".git", "node_modules", ".idea", ".vscode"}


def size_of(path: pathlib.Path) -> int:
    total = 0
    for p in path.rglob("*"):
        if not p.is_file():
            continue
        if any(part in IGNORE_DIRS for part in p.parts):
            continue
        total += p.stat().st_size
    return total


def main() -> int:
    root = pathlib.Path(sys.argv[1] if len(sys.argv) > 1 else "apps/miniprogram").resolve()
    if not (root / "app.json").exists():
        print(f"× 找不到 app.json：{root}")
        return 1

    pkg_dir = root / "packages"
    main_size = 0
    for p in root.rglob("*"):
        if not p.is_file():
            continue
        if any(part in IGNORE_DIRS for part in p.parts):
            continue
        if pkg_dir in p.parents:
            continue
        main_size += p.stat().st_size

    subs = []
    if pkg_dir.exists():
        for d in sorted(pkg_dir.iterdir()):
            if d.is_dir():
                subs.append((d.name, size_of(d)))

    total = main_size + sum(s for _, s in subs)
    ok = True

    def line(label: str, size: int, limit: float):
        nonlocal ok
        mb = size / MB
        flag = "OK " if mb <= limit else "超限"
        if mb > limit:
            ok = False
        print(f"  [{flag}] {label:<24} {mb:6.2f} MB / 上限 {limit:.0f} MB")

    print(f"包体积检查：{root}")
    line("主包", main_size, MAIN_LIMIT)
    for name, s in subs:
        line(f"分包 packages/{name}", s, SUB_LIMIT)
    line("合计", total, TOTAL_LIMIT)

    if not ok:
        print("\n× 有包超限，先瘦身再提交：图片转 WebP 并限宽、大素材移出/远程化、必要时拆分包。")
        return 1
    print("\n√ 全部在限制内")
    return 0


if __name__ == "__main__":
    sys.exit(main())
