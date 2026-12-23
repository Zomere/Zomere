#!/usr/bin/env bash
# ============================================================
# 首次关联远程仓库并推送（技术顾问执行一次即可）
# 用法： bash scripts/first-push.sh "git@github.com:账号/仓库名.git"
# ============================================================
set -euo pipefail

REPO_ROOT="$(cd "$(dirname "$0")/.." && pwd)"
cd "$REPO_ROOT"

URL="${1:-}"
if [ -z "$URL" ]; then
  echo "用法： bash scripts/first-push.sh \"git@github.com:你的账号/qiguangzhen.git\""
  echo ""
  echo "先在 GitHub 上建一个【空仓库】（不要勾选 Add README / .gitignore）"
  echo "再把它给的 SSH 地址填进来。"
  exit 1
fi

if git remote get-url origin >/dev/null 2>&1; then
  echo "origin 已存在，改为： $URL"
  git remote set-url origin "$URL"
else
  git remote add origin "$URL"
  echo "已添加 origin： $URL"
fi

git branch -M main
git branch --show-current

echo ""
echo "即将推送到： $URL"
echo "（首次连接会问 yes/no，输入 yes 确认主机指纹）"
printf "继续？(y/N) "
read -r ans
case "$ans" in
  y|Y) ;;
  *) echo "已取消。"; exit 1 ;;
esac

git push -u origin main

# 2026-11-23 修订：不再自动创建 dev 集成分支。
# 原因：dev 建立后从未被使用，长期落后 main（最多落后 31 个提交），
#       从它开分支会开出旧代码。当前只用 main 一条线。
# 需要恢复 dev 分层时，按 docs/规范/分支与提交规范.md「dev 分支的现状」操作。

echo ""
echo "----------------------------------------------------"
echo "  推送完成。接下来请到平台上开启分支保护（必须做）："
echo "  GitHub: Settings → Branches → Add branch protection rule"
echo "          Branch name pattern 填 main"
echo "            ✅ Require a pull request before merging (Approvals = 1)"
echo "            ✅ Require conversation resolution before merging"
echo "            ✅ Do not allow bypassing the above settings"
echo "          Settings → General → 取消 Allow force pushes"
echo "  Gitee:  管理 → 保护分支设置 → 添加 main（禁直推 + 需 1 人审核）"
echo ""
echo "  再做一次镜像推送（可选）："
echo "    bash scripts/mirror-to-gitee.sh \"git@gitee.com:账号/仓库名.git\""
echo "----------------------------------------------------"
