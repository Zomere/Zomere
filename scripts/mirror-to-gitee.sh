#!/usr/bin/env bash
# ============================================================
# 添加 Gitee（或任意第二个）镜像仓库，并把所有分支和 tag 推过去
# 用法： bash scripts/mirror-to-gitee.sh "git@gitee.com:账号/仓库名.git"
# 
# 镜像仓库只用于：国内加速拉取 + 异地备份
# 不要在镜像仓库上开发、不要在镜像上合并 PR，否则两边历史会分叉
# ============================================================
set -euo pipefail

REPO_ROOT="$(cd "$(dirname "$0")/.." && pwd)"
cd "$REPO_ROOT"

URL="${1:-}"
if [ -z "$URL" ]; then
  echo "用法： bash scripts/mirror-to-gitee.sh \"git@gitee.com:你的账号/qiguangzhen.git\""
  exit 1
fi

if git remote get-url mirror >/dev/null 2>&1; then
  git remote set-url mirror "$URL"
  echo "mirror 已存在，改为： $URL"
else
  git remote add mirror "$URL"
  echo "已添加 mirror： $URL"
fi

echo ""
echo "即将把全部已推送分支与 tag 推送到镜像仓库……"
printf "继续？(y/N) "
read -r ans
case "$ans" in
  y|Y) ;;
  *) echo "已取消。"; exit 1 ;;
esac

git push mirror --all
git push mirror --tags

echo ""
echo "----------------------------------------------------"
echo "  镜像同步完成。以后推送主仓库后，想同步镜像："
echo "    git push mirror --all && git push mirror --tags"
echo ""
echo "  想更省事，可以配一个一键同步的别名："
echo "    git config alias.sync '!git push origin --all && git push origin --tags && git push mirror --all && git push mirror --tags'"
echo "  之后只要敲： git sync"
echo "----------------------------------------------------"