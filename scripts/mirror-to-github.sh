#!/usr/bin/env bash
# ============================================================
# 添加 GitHub 镜像仓库，并把所有分支和 tag 推过去
# 用法： bash scripts/mirror-to-github.sh "git@github.com:账号/仓库名.git"
#
# 背景：主仓库在 Gitee（国内直连快）。GitHub 作为异地备份镜像，
#       但国内访问 github.com 网页/SSH 经常超时，网络好的时候再补推即可。
#
# 镜像仓库只用于：异地备份 + 将来可能的外部展示
# 不要在镜像仓库上开发、不要在镜像上合并 PR，否则两边历史会分叉
# ============================================================
set -euo pipefail

REPO_ROOT="$(cd "$(dirname "$0")/.." && pwd)"
cd "$REPO_ROOT"

URL="${1:-}"
if [ -z "$URL" ]; then
  echo "用法： bash scripts/mirror-to-github.sh \"git@github.com:你的账号/qiguangzhen.git\""
  echo ""
  echo "先在 GitHub 上建一个【空仓库】（不要勾选 Add README / .gitignore）"
  echo "再把它的 SSH 地址填进来。"
  exit 1
fi

echo "先测一下 GitHub 能不能连通（国内经常超时，连不上不用慌，晚点再试）……"
# 注意：这里不能用 `ssh ... | grep -q`，因为 grep -q 命中即退出会让 ssh 收到 SIGPIPE，
# 在 set -o pipefail 下整条管道会被判为失败（误报"连不上"）。改为先收输出再匹配。
SSH_TEST_OUT="$(ssh -o StrictHostKeyChecking=accept-new -o ConnectTimeout=10 -T git@github.com 2>&1 || true)"
case "$SSH_TEST_OUT" in
  *"successfully authenticated"*)
    echo "  GitHub SSH 连通 ✓"
    ;;
  *)
    echo ""
    echo "⚠️  GitHub SSH 连不上，先不推了。可能的原因："
    echo "    - github.com 的网络当前不通（换时段、换网络或挂代理后再试）"
    echo "    - 还没把 SSH 公钥挂到 GitHub（头像 → Settings → SSH and GPG keys）"
    echo "    实际返回： $SSH_TEST_OUT"
    echo ""
    echo "  Gitee 主仓库不受影响，照常开发即可。"
    exit 1
    ;;
esac

if git remote get-url mirror >/dev/null 2>&1; then
  git remote set-url mirror "$URL"
  echo "mirror 已存在，改为： $URL"
else
  git remote add mirror "$URL"
  echo "已添加 mirror： $URL"
fi

echo ""
echo "即将把全部已推送分支与 tag 推送到 GitHub 镜像仓库……"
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
echo "  GitHub 镜像同步完成。以后想再同步一次："
echo "    git push mirror --all && git push mirror --tags"
echo ""
echo "  想更省事，配一个一键同步别名（主仓库 + 镜像一起推）："
echo "    git config alias.sync '!git push origin --all && git push origin --tags && git push mirror --all && git push mirror --tags'"
echo "  之后只要敲： git sync"
echo "----------------------------------------------------"
