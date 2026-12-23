---
description: 同步主分支并检查本地工作区状态（每次开工前跑一次）
allowed-tools: Bash, Read
---

请按顺序做这几件事，把你看到的结果如实报告给我，不要自动修改任何文件：

1. 执行 `git status --short --branch`，告诉我当前在哪个分支、有没有未提交的改动。
2. 如果当前在 `main` 或 `dev` 之外的分支，执行 `git fetch origin --prune`，
   然后告诉我这个分支相对 `origin/dev` 领先/落后多少个提交。
3. 如果当前在 `main` 或 `dev`，执行 `git pull --ff-only`。
4. 执行 `git log --oneline -8`，把最近 8 条提交列出来。

最后用一段话总结：我现在能不能安全地开始改代码？有没有需要先处理的东西
（未提交改动、落后太多、分支搞错了）？如果有风险，明确告诉我该先做什么。
