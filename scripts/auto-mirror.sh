#!/usr/bin/env bash
# 把 Gitee 主仓库的代码自动同步到 GitHub 镜像（供 Windows 定时任务调用，也可手动执行）
#
# 用法：  bash scripts/auto-mirror.sh
# 日志：  .git/mirror-sync.log（在 .git 内部，不会被提交进仓库）
#
# 设计要点：
#   1) 只做「Gitee → GitHub」单向搬运，不动你的工作区，不影响正在写的代码
#   2) 不加 --force：万一推送失败，GitHub 上保留的是旧版本，比覆盖掉更安全
#   3) 连通性预检用 git ls-remote（走真实传输通道），不用 `ssh | grep -q`
#      —— grep 提前退出会让 ssh 收到 SIGPIPE，在 pipefail 下会误判为连不上

set -u

REPO_ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
cd "$REPO_ROOT" || exit 1

LOG_FILE=".git/mirror-sync.log"
log() { printf '%s  %s\n' "$(date '+%Y-%m-%d %H:%M:%S')" "$*" | tee -a "$LOG_FILE"; }

export GIT_SSH_COMMAND="ssh -o StrictHostKeyChecking=accept-new -o ConnectTimeout=15"

log "----- 开始同步镜像 -----"

if ! git remote get-url origin >/dev/null 2>&1 || ! git remote get-url mirror >/dev/null 2>&1; then
  log "跳过：未配置 origin 或 mirror 远程"
  exit 1
fi

if ! git ls-remote --heads origin >/dev/null 2>&1; then
  log "跳过：Gitee 主仓库当前连不上，稍后会自动重试"
  exit 1
fi

MIRROR_TEST_OUT="$(git ls-remote --heads mirror 2>&1 >/dev/null || true)"
if [ -n "$MIRROR_TEST_OUT" ]; then
  log "跳过：GitHub 镜像当前连不上，稍后会自动重试。返回：$(printf '%s' "$MIRROR_TEST_OUT" | head -1)"
  exit 1
fi
log "两个远程连接均正常"

if ! git fetch origin --prune --tags --quiet; then
  log "跳过：从 Gitee 拉取失败"
  exit 1
fi
log "已获取 Gitee 最新提交"

BRANCHES="$(git for-each-ref --format='%(refname)' refs/remotes/origin | sed -n 's|^refs/remotes/origin/||p' | grep -v '^HEAD$' | grep -v '^$' | tr '\n' ' ')"
REFS=""
for b in $BRANCHES; do
  REFS="$REFS refs/remotes/origin/$b:refs/heads/$b"
done

if [ -z "$REFS" ]; then
  log "跳过：Gitee 上没有任何分支"
  exit 1
fi

if git push mirror $REFS >>"$LOG_FILE" 2>&1; then
  log "分支已同步：$BRANCHES"
else
  log "失败：分支同步未完成，详见本日志上文"
  exit 1
fi

if git push mirror --tags >>"$LOG_FILE" 2>&1; then
  log "标签已同步（每周快照 tag 会一起备份）"
else
  log "警告：标签同步失败，分支不受影响"
fi

log "----- 同步结束 -----"
