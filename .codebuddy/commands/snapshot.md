---
description: 打周快照存档（每周五收工前跑一次，出事可一键回到这一版）
allowed-tools: Bash
---

请执行周快照存档流程：

1. 跑 `git status --short --branch`，报告当前分支和未提交的改动。
   **如果有未提交的改动，先告诉我有哪些文件，问我要不要先提交**——快照不会包含未提交内容。
2. 确认后执行 `bash scripts/weekly-snapshot.sh "$ARGUMENTS"`。
3. 执行完报告：
   - 新建的 tag 名
   - 这个 tag 包含的提交数
   - 相对上周快照（`git tag -l 'snapshot-*'` 里前一个）多了哪些提交：
     `git log --oneline <上周tag>..<本周tag>`
4. 最后提醒我一句：想回到这个版本用 `git checkout <tag>`。

如果推送失败，把失败原因原样贴出来，不要重试第二次。
