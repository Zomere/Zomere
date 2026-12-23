#!/usr/bin/env bash
# ============================================================
# 一次性配置：Git 身份 + 提交模板 + 提交校验钩子
# 用法： bash scripts/setup-identity.sh "你的姓名" "你的邮箱"
# ============================================================
set -euo pipefail

REPO_ROOT="$(cd "$(dirname "$0")/.." && pwd)"
cd "$REPO_ROOT"

NAME="${1:-}"
EMAIL="${2:-}"

if [ -z "$NAME" ] || [ -z "$EMAIL" ]; then
  echo "用法： bash scripts/setup-identity.sh \"你的姓名\" \"你的邮箱\""
  echo "示例： bash scripts/setup-identity.sh \"张三\" \"zhangsan@example.com\""
  exit 1
fi

git config user.name "$NAME"
git config user.email "$EMAIL"
git config commit.template .gitmessage.txt
git config core.hooksPath .githooks

chmod +x .githooks/* 2>/dev/null || true
chmod +x scripts/*.sh 2>/dev/null || true

echo ""
echo "----------------------------------------------------"
echo "  配置完成（仅对本仓库生效，不影响你其他项目）"
echo "  姓名： $NAME"
echo "  邮箱： $EMAIL"
echo "  提交模板： .gitmessage.txt"
echo "  提交校验： .githooks/commit-msg"
echo "----------------------------------------------------"
echo ""
echo "  自检一下："
echo "    git config user.name"
echo "    git log --oneline -5"
echo ""
echo "  想让全局所有仓库都用同一身份，可再执行："
echo "    git config --global user.name \"$NAME\""
echo "    git config --global user.email \"$EMAIL\""
echo ""
