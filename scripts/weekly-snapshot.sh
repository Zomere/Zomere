#!/usr/bin/env bash
# ============================================================
# 每周五收工前打一个「周快照」存档
# 用法： bash scripts/weekly-snapshot.sh
#
# 作用：把当前 main 的状态存成一个 tag。以后任何时候出问题，
#       都能一条命令回到"某一周那一版"，这是最省事的回溯手段。
# ============================================================
set -euo pipefail

REPO_ROOT="$(cd "$(dirname "$0")/.." && pwd)"
cd "$REPO_ROOT"

TODAY="$(date +%Y%m%d)"
TAG="snapshot-$TODAY"

CURRENT="$(git rev-parse --abbrev-ref HEAD)"
echo "当前分支： $CURRENT"

# 先切到 main 并拉最新，保证快照打的是主线状态
git checkout main
git pull --ff-only origin main 2>/dev/null || echo "（远程暂不可达，使用本地 main 继续）"

# 未提交的改动提醒
if [ -n "$(git status --porcelain)" ]; then
  echo ""
  echo "⚠️  还有未提交的改动，快照不会包含它们："
  git status --short
  echo ""
  printf "仍要继续打快照吗？(y/N) "
  read -r ans
  case "$ans" in
    y|Y) ;;
    *) echo "已取消。"; git checkout "$CURRENT" 2>/dev/null || true; exit 1 ;;
  esac
fi

MSG="${1:-第 $(git rev-list --count HEAD) 次提交 · 周快照}"
git tag -a "$TAG" -m "周快照 $TAG
$MSG
包含提交数： $(git rev-list --count HEAD)"

echo "已创建存档： $TAG"
git push origin "$TAG" 2>/dev/null && echo "已推送到远程。" || echo "（推送失败，稍后手动执行： git push origin $TAG）"

git checkout "$CURRENT" 2>/dev/null || true

echo ""
echo "----------------------------------------------------"
echo "  存档完成： $TAG"
echo "  以后想回到这一版： git checkout $TAG"
echo "  所有存档列表：     git tag -l"
echo "----------------------------------------------------"
