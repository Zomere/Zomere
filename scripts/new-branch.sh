#!/usr/bin/env bash
# ============================================================
# 按规范开分支（不要再用 git checkout -b 随手起名了）
# 用法： bash scripts/new-branch.sh <类型> <模块> <简述>
#
# 类型： feature | fix | hotfix
# 模块： home xuhu gongfang zhujiao huixiang role assess
#        common teacher server docs build
#
# 示例： bash scripts/new-branch.sh feature xuhu 心绪湖情绪记录页
#        → 基于最新 main 创建 feature/xuhu-心绪湖情绪记录页
#
# ★ 2026-11-23 修订：基点改为 main。
#   原因：远端 dev 停在 2026-10-12，落后 main 31 个提交且无任何独有提交，
#         从它开分支会开出 10 月的旧代码（小程序整套文件会看起来"消失"）。
#   何时改回 dev：见 docs/规范/分支与提交规范.md「dev 分支的现状」一节。
# ============================================================
set -euo pipefail

REPO_ROOT="$(cd "$(dirname "$0")/.." && pwd)"
cd "$REPO_ROOT"

TYPE="${1:-}"
MODULE="${2:-}"
DESC="${3:-}"

if [ -z "$TYPE" ] || [ -z "$MODULE" ] || [ -z "$DESC" ]; then
  echo "用法： bash scripts/new-branch.sh <类型> <模块> <简述>"
  echo "示例： bash scripts/new-branch.sh feature xuhu 心绪湖情绪记录页"
  exit 1
fi

case "$TYPE" in
  feature|fix|hotfix) ;;
  *) echo "类型只能是 feature / fix / hotfix，收到：$TYPE"; exit 1 ;;
esac

# hotfix 从 main 拉；其余默认也从 main 拉（dev 分层暂未启用）
BASE="main"

# 若团队日后真的启用 dev 分层，设置 QIGUANG_USE_DEV=1 即可切回 dev 基点。
# 但脚本会先验证 dev 没有落后 main，落后就拒绝，避免开出过期分支。
if [ "${QIGUANG_USE_DEV:-0}" = "1" ] && [ "$TYPE" != "hotfix" ]; then
  BASE="dev"
fi

git fetch origin --prune 2>/dev/null || echo "（远程暂不可达，使用本地分支继续）"

if ! git rev-parse --verify "$BASE" >/dev/null 2>&1; then
  echo "本地没有 $BASE 分支，尝试从远程同步："
  if git rev-parse --verify "origin/$BASE" >/dev/null 2>&1; then
    git checkout -b "$BASE" "origin/$BASE"
  else
    echo "远程也没有 $BASE，请确认仓库是否已初始化（技术顾问处理）"
    exit 1
  fi
fi

git checkout "$BASE" >/dev/null 2>&1
git pull --ff-only origin "$BASE" 2>/dev/null || echo "（远程暂不可达，使用本地 $BASE 继续）"

# 安全闸：基点若落后 main，直接拒绝。这是防止"从过期分支开分支"的硬性拦截。
if [ "$BASE" != "main" ] && git rev-parse --verify origin/main >/dev/null 2>&1; then
  BEHIND="$(git rev-list --count "$BASE"..origin/main 2>/dev/null || echo 0)"
  if [ "$BEHIND" != "0" ]; then
    echo ""
    echo "拒绝开分支：当前基点 $BASE 落后 main $BEHIND 个提交。"
    echo "从过期基点开分支会带入旧代码，合回 main 时冲突极难解。"
    echo "请改用 main 作基点（去掉 QIGUANG_USE_DEV=1），或先让技术顾问把 $BASE 对齐 main。"
    exit 1
  fi
fi

BRANCH="$TYPE/$MODULE-$DESC"
if git rev-parse --verify "$BRANCH" >/dev/null 2>&1; then
  echo "分支 $BRANCH 已存在，直接切过去。"
  git checkout "$BRANCH"
else
  git checkout -b "$BRANCH"
fi

echo ""
echo "----------------------------------------------------"
echo "  已在分支： $BRANCH"
echo "  基点：     $BASE"
echo ""
echo "  写完后按这个节奏提交："
echo "    git status && git diff"
echo "    git add ."
echo "    git commit"
echo "    git push -u origin HEAD"
echo "  然后到平台上发起 Pull Request 合到 $BASE"
echo "----------------------------------------------------"