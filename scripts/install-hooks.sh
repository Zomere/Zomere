#!/usr/bin/env bash
# ============================================================
# 安装提交信息校验钩子（每次 clone 后跑一次）
# 用法： bash scripts/install-hooks.sh
# ============================================================
set -euo pipefail

REPO_ROOT="$(cd "$(dirname "$0")/.." && pwd)"
cd "$REPO_ROOT"

git config core.hooksPath .githooks
chmod +x .githooks/* 2>/dev/null || true

echo "提交校验钩子已启用： core.hooksPath = $(git config core.hooksPath)"
echo ""
echo "测试一下（故意写一个不合规的提交信息，应当被拦下）："
echo "  如果你想验证，执行： git commit --allow-empty -m \"随手改了点东西\""
echo ""
echo "被拦下 = 生效。救急可加 --no-verify 跳过，但请事后补规范。"
echo ""
echo "提交模板： $(git config commit.template || echo '未设置，请运行 bash scripts/setup-identity.sh \"姓名\" \"邮箱\"')"
