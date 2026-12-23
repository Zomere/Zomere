# -*- coding: utf-8 -*-
"""栖光镇 NPC 名单（唯一来源）

★ 为什么单独放一个文件：
    在此之前这份 8 人名单在 4 处各自硬编码（api/quiz.py、services/quiz_service.py、
    services/letter_service.py、services/teacher_service.py、services/year_service.py），
    改一处漏一处就会造成「写进去读不出来」的孤儿数据。
    新增或调整 NPC 时**只改这里**。

    前端对应文件：apps/miniprogram/utils/npc.js 的 NPCS 键集合同样必须是这 8 位，
    两边要一起改。

★ 关于 ayou（阿柚）——2026-11-25 核查结论：**暂不纳入**
    依据（三条都成立才纳入，只成立前两条）：
      ① 剧情有戏份：XM-1 主线 16 条台词，是该线核心人物          —— 成立
      ② 剧情状态机有专属字段：ayou_arrived / ayou_knows_truth 等 —— 成立
      ③ 前端有专属界面与素材：**不成立**
         - utils/npc.js 的 NPCS 只有 8 位，无 ayou
         - pages/bond/ 的 STAR_OF 只有 8 位，无 ayou
         - assets/npc-face/ 只有 8 张头像，无 ayou.png
         - packages/role/assets/npc/ 只有 8 个角色 × 8 表情，无 ayou 立绘
         - 所有 .wxml 模板零引用
    因此她目前只以剧情台词形式出现，前端既画不出她的名片，也算不了她的羁绊，
    纳入名单反而会写进读不出来的数据。等素材与界面补齐后再加。
"""

# NPC id → 中文名。顺序即 UI 展示顺序，前端 npc.js 需与之保持一致。
NPC_NAMES: dict[str, str] = {
    "ada": "阿达",
    "xiaolin": "小林",
    "azhe": "阿哲",
    "xiaoman": "小满",
    "nanqiao": "南乔",
    "wenshan": "闻山",
    "xingye": "星野",
    "zhiyuan": "知远",
}

# 合法 NPC id 集合，用于过滤上报里出现的未知角色，避免 add_bond 建出孤儿行。
NPC_IDS: frozenset[str] = frozenset(NPC_NAMES)


def normalize_npc_ids(raw) -> list[str]:
    """把前端上报的 npcId / npcIds 归一成合法 id 列表。

    前端目前两种都传（`extra.npcId` 单值 + `extra.npcIds` 数组），这里都接：
      - 兼容单值 npcId
      - 支持数组 npcIds（一次剧情涉及多位角色）
      - 忽略空串、None、未知 id（防止建出 bonds 表里的孤儿行）
      - 去重并保持顺序
    """
    if raw is None:
        return []
    if isinstance(raw, str):
        items = [raw]
    elif isinstance(raw, (list, tuple, set)):
        items = list(raw)
    else:
        return []

    out: list[str] = []
    for x in items:
        if not isinstance(x, str):
            continue
        s = x.strip()
        if s and s in NPC_IDS and s not in out:
            out.append(s)
    return out