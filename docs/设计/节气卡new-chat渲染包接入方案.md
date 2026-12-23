# 节气卡切换 new-chat 渲染包 · 接入方案与评估结论

> 2026-11-20 定稿 ｜ 结论：**采用**项目资产《二十四节气素材包 / new-chat.zip》（岁时来信 v4）作为节气卡唯一正式来源
> 评估对比样张：`节气卡新旧对比-立春.png`（左＝旧 Canvas 版，右＝新包成品卡）

## 一、评估结论（为什么换）

| 维度 | 旧版（小程序 Canvas） | new-chat v4 |
|---|---|---|
| 背景分辨率 | 480×640 JPG（为塞主包压缩至 16KB/张） | 1086×1448 PNG，细节 4.5 倍 |
| 版式 | 仅正文动态合成 | 标题+英文+印章、"致 玩家名"称呼牌、文化线索、居中引文+核验出处、心理延伸、落款+草叶下划线 |
| 文案 | 简版 | 24 条正式文案（106~137 字/条），引文全部带可核验来源与审核记录 |
| 工程化 | 无 | design_tokens_v4.json、排版实测 layout_measurement.json、JSON Schema、SHA-256 图片校验 |

## 二、职责划分（定稿）

```
【后端】渲染器 render_card_v4.py + fastapi_app.py（包内自带 Dockerfile）
   输入：背景图 + solar_terms_display.json + 玩家昵称
   输出：1086×1448 成品卡 PNG → 上传 COS → 库存 URL
   个性化：personalized_line 的 {{player_id}} 占位符替换昵称
          （长昵称省略截断、转义特殊字符、不写回公共主表）

【前端】只做展示，不打包高清素材
   - 24 张高清背景每张 2.5~3MB（共 66MB），小程序包装不下 → 不进前端
   - 节气卡页展示服务端 cardImageUrl
   - Canvas 旧版降级为离线兜底，版式按 design_tokens_v4.json 对齐
```

## 三、给后端的落地清单

1. 解压 new-chat.zip，`pip install -r requirements.txt`，按 Dockerfile 部署渲染服务
2. 导入 `solar_terms_display.json`（展示）/ `solar_terms_24.json`（完整主表）——**文案以包内为准，不另编**
3. 接口与表结构见《栖光镇后端接口说明文档.md》4.7（V1.2）：`/api/solar-terms/today|claim|mine` + `annual_term_schedule` / `term_claims` / `term_cards`
4. 同一玩家同一节气只合成一次（term_claims 唯一约束 + 成品缓存），命中直接秒回 URL
5. 年度节气日历每年开学前从权威历书导入 `annual_term_schedule`

## 四、给前端的落地清单

1. `claim` 返回 `cardImageUrl` 后，节气卡弹层优先展示卡图（`wx.previewImage` 可看大图）
2. `utils/term-card.js` Canvas 版保留作离线兜底：换用 design_tokens_v4 的配色/字号参数，称呼牌写"致 {玩家昵称}："（昵称取自 `qiguang_profile_v1`）
3. 服务端不可用/超时（>3s）时走 Canvas 兜底，不阻塞领取流程
