---
description: 出事了——代码被弄乱需要诊断和找回（先诊断，别急着动手）
allowed-tools: Bash, Read
---

我现在遇到问题了：$ARGUMENTS

**最重要的一条：先诊断，不要执行任何写操作。** 禁止执行 `git reset --hard`、
`git checkout --`、`git restore .`、`git clean`、`git push --force`、`git stash drop`。

请按这个顺序做：

1. 先读 `docs/规范/Git回溯与救火速查卡.md`，判断我这属于哪个场景。
2. 采集现场信息并报告：
   - `git status --short --branch`
   - `git log --oneline -15`
   - `git log --oneline --graph --all -20`（看分支图）
   - `git reflog -25`（这是找回内容的关键，一定要看）
   - 如果涉及具体文件，`git log --oneline -10 -- <文件路径>`
3. 用大白话告诉我：
   - 现在到底是什么状态、东西还在不在
   - 属于速查卡里的哪个场景
   - **恢复需要哪几条命令，每条命令会造成什么后果**
4. 把命令给我看，**等我明确说"执行"再动手**。如果这条命令有可能丢内容，
   先告诉我"先建备份分支 `git branch backup-<日期>`"这一步。

不要用"应该没事""大概是"这种模糊说法。查清楚再讲。
