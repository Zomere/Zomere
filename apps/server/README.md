# 后端服务

## 这是什么

为学生端小程序与教师端网页提供接口的后端服务。

- **技术栈**：FastAPI + SQLAlchemy + MySQL 8.0 + Pydantic v2
- **依据**：`docs/后端/栖光镇后端接口说明文档.md`（V1.2）+ 教师端需求确认单 V2.0（12 类 164 项）
- **当前状态**：**三端后端已齐全**，107 个接口、31 张表（学生端 61 / 教师端 26 / 管理员端 20）

## 快速开始

```bash
cd apps/server

# 1. 装依赖（建议装到独立目录，避免污染系统 Python）
pip install -r requirements.txt

# 2. 配置数据库
cp .env.example .env
# 编辑 .env，填 DB_PASSWORD

# 3. 建库建表（--seed 灌开发种子数据）
python -m app.init_db --seed

# 4. 启动
python -m uvicorn app.main:app --reload --port 8000
```

打开 <http://127.0.0.1:8000/docs> 看交互式接口文档。

## 目录结构

```
apps/server/
├── app/
│   ├── main.py              应用入口、全局异常处理、路由注册
│   ├── init_db.py           建库建表 + 种子数据
│   ├── core/
│   │   ├── config.py        配置（全部从 .env 读，不写死凭据）
│   │   ├── database.py      连接池与会话
│   │   ├── errors.py        统一响应包裹 + 业务错误码
│   │   └── security.py      JWT 鉴权、角色守卫、班级范围
│   ├── models/              27 张表（见下）
│   ├── schemas/             请求/响应模型（对外驼峰，对内下划线）
│   ├── services/            业务逻辑（成绩口径、答题判分、账号）
│   └── api/                 路由层
├── tests/
│   ├── e2e_check.py         学生端 47 项链路验证
│   └── e2e_teacher.py       教师端 + 隐私红线 14 项验证
├── requirements.txt
└── .env.example
```

## 已实现接口（107 个）

### 账号与入场
| 方法 | 路径 | 说明 |
|---|---|---|
| POST | `/api/auth/register` | 学号+班级实名校验注册（名册白名单） |
| POST | `/api/auth/login` | code 换 token（无密码体系） |
| POST | `/api/auth/logout` | 退出 |
| GET/PUT | `/api/profile` | 档案读写（昵称/头像/宣言/提醒开关） |
| GET/PUT | `/api/profile/goal` | 一年之约目标与多节点自评 |
| GET | `/api/profile/privacy` | 首次入场隐私说明 |

### 剧情（52 周主线 + 番外）
| 方法 | 路径 | 说明 |
|---|---|---|
| GET | `/api/story` | 故事线总表，含 done/open/locked 三态与 next |
| GET | `/api/story/scene/{id}` | 某场景当前可玩的剧情入口 |
| POST | `/api/story/{eventId}/done` | 标记剧情完成（**幂等**，跳段会被拒） |
| GET | `/api/story/talk/{id}` | 与镇民对话：本场景下一段 |
| GET | `/api/story/week-board` | 行动工坊任务板：本周各段完成情况 |
| GET | `/api/story/flags` | 共享事实表 + 余波小字 |
| POST | `/api/story/notes` | 追加余波体感小字（最多 6 条，去重） |
| POST | `/api/story/bond` | 姿态变化（改数值与标签，UI 不弹数值） |

### 答题与考核
| 方法 | 路径 | 说明 |
|---|---|---|
| GET | `/api/quiz/bank?type=tower\|npc\|midterm` | 题库下发（作答前不下发答案） |
| POST | `/api/quiz/answer` | 服务端判分，过期返 EXPIRED，重复返 DUP |
| GET | `/api/quiz/records/mine` | 答题记录与正确率 |
| GET | `/api/weekly-tasks` | 当周限时任务与剩余倒计时 |
| GET | `/api/bonds/mine` | 羁绊值（8 位居民，四级） |
| POST | `/api/events` | 通用行为上报，累计羁绊 |

### 星光回响墙（人工审核链）
| 方法 | 路径 | 说明 |
|---|---|---|
| POST | `/api/echo` | 撰写感悟，**默认 draft 仅本人可见** |
| GET | `/api/echo/mine` | 我的投稿与四状态 |
| POST | `/api/echo/{id}/apply` | 申请公开 → 待教师推荐 |
| POST | `/api/echo/{id}/withdraw` | 撤回已公开作品 |
| GET | `/api/echo/public?sort=time\|likes` | 浏览公开沉淀（草稿与待审**绝不出现**） |
| POST | `/api/echo/{id}/like` | 点赞 / 取消（每人每篇一次） |
| GET | `/api/echo/stats` | 我的投稿状态统计 |

### 二十四节气卡
| 方法 | 路径 | 说明 |
|---|---|---|
| GET | `/api/solar-terms/today` | 今日节气卡状态（granted/claimed/none） |
| POST | `/api/solar-terms/claim-today` | 领取今日卡（服务端 Pillow 合成） |
| POST | `/api/solar-terms/{termId}/claim` | 领取指定节气 |
| GET | `/api/solar-terms/mine` | 我的收藏册 |
| GET | `/api/solar-terms/all` | 24 节气图鉴（含已领状态） |

### 心绪湖（隐私红线）
| 方法 | 路径 | 说明 |
|---|---|---|
| GET | `/api/xuhu/overview` | 概览（今日情绪 + 本周记录 + 笔记数） |
| POST | `/api/xuhu/moods` | 记录情绪天气（一天一条，重复覆盖） |
| GET | `/api/xuhu/moods/mine` | 我的情绪天气（**仅本人可见**） |
| POST | `/api/xuhu/diary` | 写私人笔记（**仅本人可见**） |
| GET | `/api/xuhu/diary/mine` | 笔记列表 |
| DELETE | `/api/xuhu/diary/{id}` | 删除笔记 |

### 公告与来信
| 方法 | 路径 | 说明 |
|---|---|---|
| GET | `/api/notices` | 本班 + 全站公告 |
| GET | `/api/letters/mine` | 信件列表与未读数 |
| GET | `/api/letters/{id}` | 读信（自动标已读） |
| PUT | `/api/letters/{id}` | 标记已读 / 收藏 |
| POST | `/api/letters/grant` | 按需补发信件 |

### 个人数据
| 方法 | 路径 | 说明 |
|---|---|---|
| GET | `/api/scores/mine` | 平时分（30/40/30 三段明细 + 口径说明） |
| GET | `/api/progress/mine` | 学习进度 |
| GET | `/api/baselines/mine` | 基板值 |
| GET | `/api/badges/mine` | 徽章墙（六类三级） |
| POST/GET | `/api/capsule` | 时间胶囊封存/回看 |

### 行动工坊
| 方法 | 路径 | 说明 |
|---|---|---|
| GET | `/api/assignments` | 本班已发布作业 |
| POST | `/api/assignments/{aId}/submit` | 提交（文本/图片，截止前可改） |
| GET | `/api/assignments/mine` | 我的作业与审核状态 |
| POST/GET | `/api/checkins` | 微行动打卡 |

### 教师端（26 个接口）

| 方法 | 路径 | 说明 | 需求单 |
|---|---|---|---|
| GET | `/api/teacher/classes` | 我的授课班级 | A1/A9 |
| GET | `/api/teacher/class/{id}/students` | 本班学生与学习概况（可搜索） | A2/A3/A5/A6/A7/A8 |
| GET | `/api/teacher/class/{id}/students/{uid}` | 单个学生详情 | A4 |
| GET | `/api/teacher/class/{id}/quiz` | 答题明细（可按类型/周/学生/错题筛） | B1~B14/C1~C12 |
| GET | `/api/teacher/class/{id}/quiz/unanswered` | 未作答清单 | B13 |
| GET | `/api/teacher/class/{id}/story` | 剧情进度与签到 | D1/D2/D5/D6/D7 |
| GET | `/api/teacher/class/{id}/assignments` | 作业清单与提交统计 | F1/F7 |
| GET | `/api/teacher/class/{id}/submissions` | 作业提交明细 | F7~F12 |
| GET | `/api/teacher/class/{id}/unsubmitted` | 未提交名单 | F13 |
| POST | `/api/teacher/assignments` | 发布/激活作业 | F2/L11 |
| PATCH | `/api/teacher/assignments/{aId}` | 调整作业（含截止时间） | F6 |
| POST | `/api/teacher/assignments/{aId}/review` | 审核作业 | F11/F12 |
| GET | `/api/teacher/class/{id}/alerts` | 教学提醒（不作心理评估） | I4~I9 |
| GET | `/api/teacher/echo/pending` | 待推荐感悟 | G1~G3 |
| POST | `/api/teacher/echo/{id}/review` | 推荐/驳回感悟 | G4 |
| GET | `/api/teacher/export/student/{uid}` | 导出个人明细 | J1 |
| GET | `/api/teacher/export/class-quiz` | 导出班级答题表 | J2 |
| GET | `/api/teacher/export/score-detail` | 导出平时分明细 | J4 |
| POST | `/api/teacher/export/log` | 导出留痕 | J9/K10 |
| POST | `/api/teacher/roster/import` | 导入班级名册 | — |

### 管理员端（20 个接口）

| 方法 | 路径 | 说明 | 需求单 |
|---|---|---|---|
| GET | `/api/admin/classes` | 全部班级与基本情况 | A11 |
| GET | `/api/admin/overview` | 全局概览（**不含心理数据**） | K2/K3 |
| GET | `/api/admin/classes/{id}/students` | 跨班查看学生 | K2 |
| GET | `/api/admin/search/students` | 全站学生搜索 | K2 |
| POST | `/api/admin/roster/import` | 导入名册（覆盖式） | — |
| GET | `/api/admin/roster/{classId}` | 查看名册 | — |
| PATCH | `/api/admin/students/{uid}/status` | 设置在学/退出 | A7 |
| PATCH | `/api/admin/users/{uid}/role` | 调整角色 | K1 |
| POST | `/api/admin/teachers/{uid}/classes` | 绑定教师授课班级 | A9/K1 |
| GET | `/api/admin/echo/pending` | 待终审感悟 | G2/G3 |
| POST | `/api/admin/echo/{id}/review` | 终审通过/驳回 | G5~G9 |
| POST | `/api/admin/echo/{id}/unpublish` | 下架已公开内容 | G10 |
| GET | `/api/admin/export/logs` | 导出留痕审计 | J9/K10 |
| POST | `/api/admin/notices` | 发布公告 | — |


### 管理员端 · 教师管理（N 类，7 个新增接口）

| 方法 | 路径 | 说明 | 需求单 |
|---|---|---|---|
| GET | `/api/admin/teachers` | 教师列表与检索（含授课班级、最近登录） | N9/N2/N10 |
| POST | `/api/admin/teachers` | 新增教师账号（可同时绑班级） | N1/N2/N6 |
| PATCH | `/api/admin/teachers/{id}` | 维护基本信息（姓名/工号/联系方式） | N2 |
| PATCH | `/api/admin/teachers/{id}/status` | 启用/停用账号 | N3 |
| POST | `/api/admin/teachers/{id}/reset-password` | 重置密码（微信登录模式自动判定不适用） | N5 |
| DELETE | `/api/admin/teachers/{id}/classes/{classId}` | 解绑授课班级 | N6 |
| GET | `/api/admin/teachers/{id}/history` | 变更留痕 | N11 |

### 批改评分相关字段（M 类）

`submissions` 表新增：`score`（百分制）、`grade`（excellent/good/pass/fail）、
`revise_count`（退回次数）、`review_history`（批改留痕，每次追加）。

批改接口 `POST /api/teacher/assignments/{aId}/review` 支持
`status=approved|rejected|returned` + 可选 `score`/`grade`。

> ⚠️ **数据库变更必须执行迁移脚本**：`init_db` 只建新表，不会给已有表加列。
> 本次新增 `users` 5 列、`submissions` 4 列、`echo_posts` 1 列，请执行：
>
> ```bash
> mysql --default-character-set=utf8mb4 -u root -p qiguangzhen < apps/server/migrations/001_v2_teacher_review.sql
> ```
>
> 脚本可重复执行（幂等），执行完会输出核对表。详见 `migrations/README.md`。

### 年度收尾与正念
| 方法 | 路径 | 说明 |
|---|---|---|
| GET | `/api/yearbook` | 《HERO 年度成长手札》（按真实数据生成，**不含情绪日记**） |
| POST | `/api/year/final` | 十四关全通后触发终章 + 纪念卡 |
| POST | `/api/mindful` | 记录一次正念练习（计入打卡） |

### 图片上传
| 方法 | 路径 | 说明 |
|---|---|---|
| POST | `/api/upload/presign` | 取上传地址（配 COS 走预签名，未配走本地直存） |
| POST | `/api/upload/local` | 本地直存（仅开发环境） |

## 数据表（30 张）

按接口文档第三节 + 前端实际字段落地：

```
账号       users, class_roster, classes, class_teacher
档案       profile, capsules, bonds
剧情       story_events, story_state, story_progress   ← 52 周主线 + 番外 + 共享事实表
答题       questions, quiz_records, weekly_tasks
作业       assignments, submissions
回响墙     echo_posts, echo_likes
成绩       scores, baselines
其他       notices, letters, checkins, event_logs, export_logs
节气       solar_terms, annual_term_schedule, term_claims, term_cards
隐私       mood_logs, diary   ← 仅学生侧可访问，教师端物理隔离
```

## 内容数据（不放代码里）

`app/data/` 下三个 JSON 由前端已定稿数据导出，**不在后端另编文案**（接口文档 4.7 明确要求）：

| 文件 | 来源 | 内容 |
|---|---|---|
| `solar_terms.json` | `utils/solar-terms.js` 的 TERMS | 24 条节气文案（物候/引文/出处/心理小语/祝福） |
| `events_year.json` | `mock/story/events_year.js` | 237 段 52 周主线剧情 |
| `letters.json` | `mock/story/letters.js` | 7 封 NPC 锁定信件原文 |

`python -m app.init_db --seed` 会自动导入这三份数据并排好剧情播放顺序（含 W52 特序）。

## 关键约定

### 统一响应

```json
{ "code": 0, "msg": "ok", "data": { ... } }
```

| code | 含义 |
|---|---|
| 0 | 成功 |
| 401 | 未登录 / token 失效 |
| 403 | 无权限（越权访问他人数据） |
| 1001 | EXPIRED 已过期 |
| 1002 | DUP 重复提交 |
| 1003 | 名册校验不通过 |
| 1004 | 参数校验失败 |
| 5000 | 服务端错误 |

### 平时分口径

**严格复刻 `apps/miniprogram/utils/score.js`**，保证学生端与教师端显示一致（E9）：

| 部分 | 权重 | 算法 |
|---|---|---|
| 能力星 | 30% | 知识试炼已答对星数 / 14 |
| 剧情签到 | 40% | 已完成周数 / 已开放周数 |
| 作业 | 30% | 已通过 1.0 / 待审 0（A3） / 未交 0，除以已发布作业数 |

只做个人展示，不做班级排行与全局统计（E13 / E14 暂不做）。

### 隐私红线（物理隔离，不靠接口自觉）

1. `mood_logs`、`diary` 的所有查询，`userId` 一律从 token 解出，**接口永不接受外部传入的 userId**
2. `app/api/teacher.py` **不得 import 这两张表**——这是 code review 红线
3. 教师端接口统一走 `/api/teacher/*` 前缀，班外学生一律 403
4. 日志不打印心理数据正文，只打 ID 与耗时

### 时间约定

一律服务端时间下发；任何到期判定以后端为准，前端时钟不可信。

## 测试

```bash
# 学生端完整链路（64 项）：剧情/回响墙/节气卡/心绪湖/公告信件 + 隐私红线
python tests/e2e_student_full.py

# 学生端核心链路（47 项）：账号/答题/成绩/作业
python tests/e2e_check.py

# 教师端 + 隐私红线（14 项）
python tests/e2e_teacher.py

# 学生端收尾模块（33 项）：年度手札/终章/正念/图片上传
python tests/e2e_student_year.py

# 前端契约兼容（51 项）：按前端真实调用方式验证字段能否读到
python tests/e2e_frontend_contract.py

# 教师端 + 管理员端（62 项）：A~L 类 + 审核链 + 越权 + 隐私红线
python tests/e2e_teacher_admin.py

# 需求单 V2.0 补齐项（47 项）：N 类教师管理 / M 类批改评分 / H·J·C·D·G 类
python tests/e2e_req_v2_gap.py
```

七套共 **325 项**，全部可重复执行（内置种子数据 + `/api/dev/reset` 清库）。

## 节气卡渲染说明

服务端用 Pillow 合成 1086×1448 成品卡，版式**严格对齐前端 `utils/term-card.js`**（楷体、居中、暖金字幕式描边），
不是另设计一套。关键细节：

- 底部寄语行数预算留出日期行，**绝不压到落款**（前端注释专门警告过）；
- 中文换行做避头尾处理，标点不落行首；
- 底部补一层 0.22 透明度的渐变压暗，保证寄语落在水面/雪地等亮部仍可读；
- 缺背景图或字体时**降级返回 `fallback:{termId}`**，由前端 Canvas 兜底，不会整块功能瘫痪。

合成图存 `static/cards/`，通过 `/static/cards/xxx.jpg` 访问；该目录已加入 `.gitignore`（每次渲染生成，不进仓库）。
正式部署应换成 COS 上传 + CDN。

## 图片上传的双模式

`/api/upload/presign` 按配置自动分流，前端调用形状不变：

| 场景 | 返回 | 前端动作 |
|---|---|---|
| 配了 COS（`COS_BUCKET` + `COS_SECRET_ID`） | COS 预签名 `PUT` 地址 | `wx.uploadFile` 直传，业务接口只带 fileUrl |
| 未配（本地开发） | `/api/upload/local?key=...` | `POST` multipart 传后端，落 `static/uploads/` |

只允许 jpg/png/webp/gif，上限 10MB；只能写到自己 `uploads/{userId}/` 目录下。
正式部署切 COS 时，前端零改动。

## 尚未实现（后续批次）

三端核心业务已齐全。以下为已知未做项，均不阻塞联调：

**需求单明确「暂不做」的**
- E13 / E14：班级排名与群体统计（需另行评审隐私与伦理边界）

**依赖外部配置才能做的**
- 图片预签名上传走 COS（本地直存已可用，配 `COS_BUCKET` 后自动切换）
- 节气卡图上传 COS + CDN（当前存本地 `static/cards/`）
- 微信真实登录 `jscode2session`（需正式 appid + secret，当前用开发期 mock）
- 微信 `msgSecCheck` 内容安全（需真实 appid，回响墙目前纯人工审核）

**工程质量项**
- APScheduler 定时任务（周任务失效、节气自动发放、胶囊到期开启）
- 导出改为真实 Excel/CSV 文件下载（当前返回结构化 JSON，前端或后续再做落盘）
- 教师端批量操作（批量审核、批量提醒）

## 注意

- 学生心理数据属敏感信息，涉及合规要求，接口设计前先与技术顾问确认存储与外发范围
- 数据库变更要有迁移脚本（`migrations/`），禁止直接改生产库结构
- `.env` 已在 `.gitignore` 中排除，**绝不提交密码**