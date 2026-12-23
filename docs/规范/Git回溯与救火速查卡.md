# Git 回溯与救火速查卡

> **出事时先深呼吸，别乱敲命令。** 按"我现在的处境"找到对应场景，照着抄。
> 只要**还没 `git push --force`**，几乎 100% 能救回来。
> 拿不准就在 WorkBuddy 里喊一声，把 `git status` 和 `git log --oneline -10` 的输出发出来。

---

## 先记住三句话

1. **本地没提交的东西，Git 管不了**——只有 `git add` 过的才是安全的。
2. **提交过的内容，哪怕"删了"，历史上都还在**，`reflog` 能找到。
3. **已经推送的提交，不要用 `reset` 硬改**，用 `revert` 反向补一条新提交。

---

## 场景一：我改乱了文件，但还没提交

**症状**：改了一堆，越改越乱，想回到刚才没动过的样子。

```bash
# 查看哪些文件被改了
git status

# ① 只想还原某几个文件
git restore apps/miniprogram/pages/xuhu/index.js

# ② 全部还原到上次提交的样子（会丢掉所有未提交改动！确认后再敲）
git restore .

# ③ 误删了文件想找回来
git restore apps/miniprogram/pages/xuhu/index.js

# ④ 改到一半，想先临时收起来去干别的（推荐用这个代替 ②）
git stash push -m "心绪湖改到一半"
git stash list          # 看存了什么
git stash pop           # 干完别的，恢复回来
```

> ⚠️ `git restore .` 会永久丢掉未提交的改动，敲之前先 `git status` 数一遍是不是真不要了。

---

## 场景二：已经提交了，但提交错了（**还没推送**）

**症状**：提交了一条不该提交的，或者提交信息写错了。

```bash
# ① 只是提交信息写错
git commit --amend -m "feat(xuhu): 心绪湖情绪记录页支持按周回顾"

# ② 少提交了一个文件，想补进刚才那条提交
git add 漏掉的文件
git commit --amend --no-edit

# ③ 想撤销最近 1 条提交，但保留改动（最常用！）
git reset --soft HEAD~1

# ④ 想撤销最近 3 条提交，保留改动
git reset --soft HEAD~3

# ⑤ 最近这条提交完全是垃圾，连改动一起不要了
git reset --hard HEAD~1
```

`--soft` / `--mixed` / `--hard` 的区别（一句话记住）：

| 参数 | 提交记录 | 暂存区 | 工作区代码 | 什么时候用 |
|---|---|---|---|---|
| `--soft` | 撤销 | 保留 | 保留 | 想重新拆分提交，**最安全** |
| `--mixed`（默认） | 撤销 | 清空 | 保留 | 想重新挑选文件提交 |
| `--hard` | 撤销 | 清空 | **清空** | 确认改动彻底不要了 |

---

## 场景三：已经推送了，代码有问题要撤回（**最常用、最该学会**）

**症状**：合进 `main` 了，结果发现把别人功能搞崩了，要撤回来。

### 首选：`git revert`（安全，不破坏历史）

```bash
# ① 先找到出问题那条提交的哈希
git log --oneline -10

# ② 生成一条"反向提交"，把那次的改动抵消掉（不会删历史）
git revert <提交哈希>
#    冲突就解决冲突，解决完 git add . && git revert --continue
#    想放弃这次 revert：git revert --abort

# ③ 推送
git push
```

> 例：`git revert 3f2a91c` —— 撤销 3f2a91c 那次改动。
> 好处：不需要任何人重新拉代码，`git pull` 一下就同步了；坏处：历史里会留下"加了又撤"两条记录，这是**正常的**。

### 一次撤销多条（撤销最近 3 条）

```bash
git revert --no-commit HEAD~2..HEAD   # 生成 3 条反向提交但不自动提交
git commit -m "revert: 撤销心绪湖三次有问题的提交"
git push
```

### 极端情况：整条分支搞废了，要强行把远程拉回某个正常状态

> ⚠️ **这一招会改写历史，必须技术顾问同意后由一个人执行**，执行后所有人要重新克隆或重置。

```bash
# 1) 先备份现场，万一救错还能回来
git branch backup-20261010

# 2) 把本地 main 拉回正常的那条提交
git reset --hard <正常的提交哈希>

# 3) 强推（只有保护分支临时关掉才推得上去）
git push --force-with-lease origin main

# 4) 通知所有人：git fetch --all && git reset --hard origin/main
```

`--force-with-lease` 比 `--force` 安全：如果别人在你之前推了新提交，它会拒绝，避免覆盖别人的工作。

---

## 场景四：救命大招 —— `git reflog`

**症状**：`reset --hard` 之后发现撤销错了、分支被删了、找不到那几条提交了。

```bash
# ① 看所有 HEAD 的移动记录（含 reset / 删除分支前的位置）
git reflog

# 输出形如：
# 8f3d21a HEAD@{0}: reset: moving to HEAD~3
# 3f2a91c HEAD@{1}: commit: feat(xuhu): 心绪湖情绪记录页支持按周回顾   ← 就是这条！
# ...

# ② 回到那条提交（新建一个分支接住它，比直接 reset 安全）
git branch rescue/xuhu-找回 3f2a91c

# ③ 看内容对不对，对就合回主线
git log --oneline rescue/xuhu-找回 -5
git checkout main && git merge rescue/xuhu-找回

# ④ 彻底回到某个时间点
git reset --hard HEAD@{1}
```

> **reflog 默认保留 90 天**，且只在本地。所以：**发现出事的第一时间别关电脑、别重新克隆**。

---

## 场景五：想回到"上周/上个版本"的样子

**症状**：现在这条线越改越乱，想退回到某个已知能跑的版本。

```bash
# ① 看有哪些里程碑存档
git tag -l
git show v0.1.0 --stat

# ② 只想看看那时候的代码（不改动任何东西）
git checkout v0.1.0          # 看完用 git checkout main 回来

# ③ 想基于那个版本重新开一条线（推荐）
git checkout -b recover/from-v0.1.0 v0.1.0

# ④ 想把某几个文件回到那个版本
git restore --source=v0.1.0 apps/miniprogram/pages/xuhu/index.js

# ⑤ 想整体回到那个版本（危险，团队要统一）
git reset --hard v0.1.0
```

**每周五打周快照**（`bash scripts/weekly-snapshot.sh`）就是为了这一条——出问题时总能说"回到上周五那版"。

---

## 场景六：别人改了同一个文件，我的分支合不上去（冲突）

```bash
# ① 先拉最新的 main
git checkout main && git pull

# ② 回到自己分支，把最新 main 合进来
git checkout feature/xuhu-emotion-record
git merge main           # 或者 git rebase main（新手建议用 merge）

# ③ 冲突文件会列出来，打开看到：
#      <<<<<<< HEAD
#      我的代码
#      =======
#      别人的代码
#      >>>>>>> main
#    想清楚要留谁，把标记行全删掉，留下正确内容

# ④ 解决完继续
git add 冲突文件
git commit                # merge 会自带提交信息

# ⑤ 实在乱了，放弃这次合并重来
git merge --abort
```

**减少冲突的三个习惯**：开工前 `git pull`、一个文件尽量一个人改、功能分支别放超过三天。

---

## 场景七：不小心提交了密钥 / 大文件

```bash
# ① 如果只是刚 add 还没 commit
git restore --staged .env      # 从暂存区拿出来
# 确认 .gitignore 里有它，然后重新提交

# ② 如果已经 commit 但还没 push
git reset --soft HEAD~1
git restore --staged .env
# 把 .env 加进 .gitignore，再重新提交

# ③ 如果已经 push 了 —— 密钥直接作废重发！历史清理交给技术顾问（git filter-repo）
```

> 已经推上去的密钥，即使后来删了文件，**历史里依然能翻出来**。第一动作永远是：**去平台把那把密钥停用/重置**。

---

## 场景八：我不确定自己做了什么，只想看看

```bash
git status                       # 当前工作区状态（最常用）
git log --oneline -10            # 最近 10 条提交
git log --oneline --graph --all  # 分支图
git diff                         # 未提交的改动
git diff --staged                # 已 add 但未提交的改动
git diff main..feature/xx        # 两条分支的差异
git log -p -- 某个文件            # 某文件的完整改动历史
git blame 某个文件                # 每行代码谁写的、哪次提交写的
git show <提交哈希>               # 某次提交到底改了啥
```

---

## 一页速查表（打印贴墙上）

| 我想…… | 命令 |
|---|---|
| 撤销某个文件未提交的改动 | `git restore <文件>` |
| 撤销全部未提交改动 | `git restore .` |
| 临时收起改动 | `git stash push -m "说明"` / `git stash pop` |
| 改提交信息 | `git commit --amend -m "新信息"` |
| 撤销最近 1 条提交（保留改动） | `git reset --soft HEAD~1` |
| 撤销已推送的提交（安全） | `git revert <哈希>` |
| 找回"消失"的提交 | `git reflog` → `git branch rescue/xx <哈希>` |
| 查看/回到里程碑 | `git tag -l` / `git reset --hard v0.1.0` |
| 看谁改坏了哪一行 | `git blame <文件>` |
| 看某次提交改了啥 | `git show <哈希>` |
| 看两条分支差异 | `git diff main..feature/xx` |

---

## 最后一条纪律

> **禁止在没备份的情况下对 `main` 执行 `reset --hard` 和 `push --force`。**
> 真要做，先 `git branch backup-<日期>`，再执行，并且提前在群里通知全组。
