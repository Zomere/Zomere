---
description: 按团队规范开一条新分支并进入开发状态
argument-hint: "<类型 feature|fix|hotfix> <模块名> <一句话描述>"
allowed-tools: Bash
---

用户要开始一个新任务：$ARGUMENTS

请严格按下面步骤执行：

1. 先跑 `git status --short --branch`。**如果工作区有未提交的改动，立刻停下来**，
   告诉我有哪些文件，并让我选：先 stash、先提交、还是先处理掉。不要擅自 stash 或丢弃。
2. 确认干净后，执行 `bash scripts/new-branch.sh <类型> <模块> <描述>`。
3. 基于我给的描述，给出**建议的提交信息**（符合 `<类型>(<模块>): <说明>` 格式）和
   **本次改动的边界说明**（这个任务应该碰哪些目录、不该碰哪些），供我确认。
4. 不要开始写代码，等我确认方案。

如果类型或模块名不在 `.codebuddy/CODEBUDDY.md` 的对照表里，指出来并问我要用哪个。
