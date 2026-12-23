# 栖光镇教师端 · 前后端接口契约清单

- **依据**：《栖光镇-需求确认单-V2.0-补充版》（2026-11-17 编制，2026-11-24 填写人答复补充）
- **范围**：本期勾选「☑需要」的 14 类共 147 项；并落实「五、需一并确认的边界事项」与第 22／23／24 条补充口径
- **架构**：前后端分离。前端 Vue 3 + Vite 5 + TypeScript + Element Plus + Pinia + Vue Router（hash）+ axios；后端为独立 HTTP 服务，前端不做业务判定
- **版本**：V2.3 / 2026-11-28（按《教师端问题导致后端阻塞说明-20261128》落实第 2/4/9 项；并按该说明修订版第五节「方案 B」把教师端登录改为独立 `/teacher-auth/login`，同步后端统一 `/api` 前缀与 `/teacher/story` 口径，登记第 1/3/5/6/7/8 项待确认事项）

---

## 一、通用约定

| 项 | 约定 |
|---|---|
| Base URL | `VITE_API_BASE_URL`，默认 `/api`（阻塞说明第 9 项 + 修订版第五节方案 B：后端 `teacher_web.router` 已并入 `/api`，与学生端统一）；开发态由 `VITE_API_TARGET` 注入 `/api` 代理 |
| 鉴权 | 除 `POST /teacher-auth/login`（教师端独立登录，方案 B）外均带 `Authorization: Bearer <token>`；`401` 前端清除会话并跳登录 |
| 响应包裹 | 统一 `{ code: 0, data: <T>, message: string }`；`code !== 0` 为业务失败（`msg` / `message` 兜底） |
| 列表包裹 | 统一 `Page<T> = { list, total, page, pageSize, updatedAt }` |
| 错误码 | `400` 参数错误、`401` 未登录／失效、`403` 越权、`404` 不存在／接口未实现、`409` 状态互斥、`1003` 名册校验不通过 |
| 数据范围 | 任课教师仅本人所授班级（A9／K1「仅授权班级」）；总管理员跨班（A11／K2）；技术维护不开放业务数据（A12／K3） |
| 隐私边界 | 情绪天气、私人笔记、自评原文不进入教师端；未申请公开／审核未通过／已下架的感悟原文不从接口返回（K4-K6） |
| 计分口径 | 按确认口径 334：能力星 30% / 剧情 40% / 作业 30%（剧情 4、其他 3）；**NPC 答题不计入平时分**（C9）；签到按签到次数计（第 24 条） |
| 切换方式 | `.env.development.local` 设 `VITE_USE_MOCK=false`、`VITE_API_TARGET=<网关地址>`（`.env.local` 会被 `.env.development` 覆盖，勿用）；业务 view / store 无需改动 |

---

## 二、接口清单

> 「权限」列：`T`=任课教师、`A`=学校管理员、`M`=技术维护。所有接口均由服务端独立执行鉴权与数据范围过滤，前端校验仅用于演示交互。
> 「新增」标记本期 V2.0 补充版新增或扩展的接口。

### 2.1 认证与系统

| 方法 | 路径 | 入参 | 响应 | 权限 | 需求 |
|---|---|---|---|---|---|
| POST | `/teacher-auth/login` | `{username,password}` | `{user,token}` | 公开 | A1 |
| GET | `/me` | — | `User` | T/A/M | A1 |
| GET | `/system/health` | — | `SystemHealth` | T/A/M | A12 |

> 方案 B：统一 `/api` 后，教师端登录不可再用 `/auth/login`（与学生端同名路由冲突、会被学生端抢先注册），改走独立 `/teacher-auth/login`；详见 §2.14。

### 2.2 班级与学生（A / H）

| 方法 | 路径 | 入参 | 响应 | 权限 | 需求 |
|---|---|---|---|---|---|
| GET | `/classes` | 通用筛选 | `Page<ClassRoom>` | T/A | A1、A9 |
| GET | `/classes/:id/students` | `keyword,status,weekNo,levelNo,sort,page,pageSize` | `Page<Student>` | T/A | A2-A8、H1-H3、H6、H10-H12 |
| GET | `/students` | 同上 | `Page<Student>` | T/A | A2-A8 |
| GET | `/students/:id/profile` | — | `Student`（写入查看留痕） | T/A | A4、K10 |
| GET | `/students/:id/score` | — | `ScoreRecord` | T/A | E1-E9 |
| GET | `/students/:id/answers` | `source,page,pageSize` | `Page<AnswerRow>` | T/A | B1-B13、C12 |
| GET | `/students/:id/story-weeks` | `page,pageSize` | `Page<StoryProgress>` | T/A | D1-D12 |
| GET | `/students/:id/timeline` | — | `Page<TimelineItem>` | T/A | D12 |
| GET | `/students/:id/homework` | — | `Page<Submission>` | T/A | F1、F16 |
| GET | `/students/:id/trends` | — | `StudentTrend` | T/A | I1-I3 |
| GET | `/students/:id/checkins` | — | `CheckinStat` | T/A | **新增**／第 24 条 |
| GET | `/dashboard` | — | `DashboardData` | T/A | A1-A8 |

### 2.3 答题情况（B / C / H）

| 方法 | 路径 | 入参 | 响应 | 权限 | 需求 |
|---|---|---|---|---|---|
| GET | `/answers` | `classId,studentId,keyword,weekNo,levelNo,source,status,from,to,sort,page,pageSize` | `Page<AnswerRow>` | T/A | B1-B13、C1-C12、H4-H5、H10-H12 |
| GET | `/tower/levels` | — | `Page<{id,name}>` | T/A | B7 |
| GET | `/tower/unanswered` | 同 `/answers` | `Page<AnswerRow>` | T/A | B13 |
| GET | `/npc/unanswered` | 同 `/answers` | `Page<AnswerRow>` | T/A | C2、C6 |
| GET | `/npc/pushes` | `weekNo,page,pageSize` | `Page<NpcPush>` | T/A | C1、C2、C7 |

### 2.4 剧情与签到（D / L）

| 方法 | 路径 | 入参 | 响应 | 权限 | 需求 |
|---|---|---|---|---|---|
| GET | `/story` | `classId,studentId,weekNo,status` | `Page<StoryProgress>` | T/A | D1-D11、D13、L12、L13 |
| GET | `/stats/checkins` | `classId,studentId` | `{ summary: CheckinSummary, rows: Page<CheckinStat> }` | T/A | **新增**／第 23、24 条、D2／D3／D13／L12 |

> 签到口径：不单独设置签到入口，绑定「当周剧情完成」（每次剧情之后）；每次完成计一次签到，统计按签到次数计，不再作为待确认项。

### 2.5 作业｜行动工坊（F / M / L）

| 方法 | 路径 | 入参 | 响应 | 权限 | 需求 |
|---|---|---|---|---|---|
| GET | `/homework` | `classId,status,page,pageSize` | `Page<Homework>` | T/A | F1、M11 |
| POST | `/homework` | `{title,requirement,classIds,weekNo,openAt,dueAt,submitTypes,scopeMode,studentIds}` | `Homework`（草稿） | T/A | M1-M5、F16 |
| PUT | `/homework/:id/publish` | — | `Homework`（按范围生成提交记录，409 防重复） | T/A（限本人／本班） | M7、L11 |
| PUT | `/homework/:id/unpublish` | — | `Homework`（退回草稿；已有提交则 409） | T/A | **新增**／M7 |
| PUT | `/homework/:id/due` | `{dueAt}` | `Homework`（重算逾期并留痕） | T/A | M4 |
| GET | `/homework/:id/submissions` | `keyword,status,reviewStatus,page,pageSize` | `Page<Submission>` | T/A | M11、M12、M17、M18、H7 |
| PUT | `/submissions/:id/feedback` | `{feedback}` | `Submission` | T/A | M13、M19 |
| PUT | `/submissions/:id/return` | `{feedback}` | `Submission` | T/A | M13、M19 |
| PUT | `/submissions/:id/excellent` | `{excellent}` | `Submission` | T/A | F15 |
| PUT | `/submissions/:id/grade` | `{grade,score}` | `Submission`（写入评分人／时间／留痕） | T/A | **新增**／M14、M15 |

> `submitTypes` 取 `text`（文本）／`photo`（拍照图片），对应 M2；`scopeMode='students'` + `studentIds` 对应 M5，仅指定学生生成提交记录；作业内容限定为老师发布的教学作业，不含私人记录（F16）。**批改评分是否改变作业部分平时分折算口径待学校确认**，本期评分已入库、进报表、可留痕，但不擅自改计分公式。

### 2.6 感悟墙（G / L）

| 方法 | 路径 | 入参 | 响应 | 权限 | 需求 |
|---|---|---|---|---|---|
| GET | `/reflections` | `classId,keyword,status,scope,sort,from,to,page,pageSize` | `Page<Reflection>` | T/A | G1-G3、G5-G9、G11-G12、H9 |
| PUT | `/reflections/:id/approve` | `{opinion}` | `Reflection` | T/A | G1、G2、G4 |
| PUT | `/reflections/:id/reject` | `{opinion}` | `Reflection` | T/A / A（推荐队列） | G2、G4 |
| PUT | `/reflections/:id/recommend` | `{opinion}` | `Reflection` | T/A | 边界第 4 条 |
| PUT | `/reflections/:id/recall` | `{opinion}` | `Reflection` | T/A / A（全校） | G10 |
| PUT | `/reflections/:id/publish-school` | `{opinion}` | `Reflection` | **仅 A** | 边界第 4 条 |

> 公开范围：教师审核后发布在本班；教师可推荐给超级管理员，审核后发布在全校（边界第 4 条）。学生主动申请、教师人工审核、不开放评论与社交（L14、M3）。

### 2.7 统计、趋势与教学提醒（E / I）

| 方法 | 路径 | 入参 | 响应 | 权限 | 需求 |
|---|---|---|---|---|---|
| GET | `/stats/student/:id` | — | `StudentTrend` | T/A | I1-I3、I14 |
| GET | `/stats/class/:id/completion` | — | `ClassStat` | T/A | I10、E13 |
| GET | `/stats/class/:id/score-dist` | — | `ClassStat` | T/A | I11、E13 |
| GET | `/stats/cross-class` | — | `Page<ClassStat>` | **仅 A** | I13、E14、A11 |
| GET | `/stats/question-error-rate` | `classId,page,pageSize` | `Page<ErrorStat>` | T/A | I12 |
| GET | `/reminders` | `classId,keyword,type,handled,focus,page,pageSize` | `Page<Reminder>` | T/A | I4-I9、I15、K13 |
| PUT | `/reminders/:id/handled` | `{note,focus?}` | `Reminder` | T/A | I9、I15 |

### 2.8 报表与导出（J）

| 方法 | 路径 | 入参 | 响应 | 权限 | 需求 |
|---|---|---|---|---|---|
| GET | `/reports/preview` | `{type,classId?,studentId?,weekNo?}` | `ReportData` | T/A | J1-J7、J10 |
| POST | `/exports` | `{type,classId?,studentId?,weekNo?,format:'xlsx'\|'print'}` | `ReportData`（同时写导出日志与审计） | T/A | J6-J9、K10 |
| GET | `/export-logs` | `page,pageSize` | `Page<ExportLog>` | T/A | J9 |

> `type` 取值：`learning` 个人学习明细、`answers` 本班答题完成情况、`homework` 作业提交清单、`scores` 平时分明细、`reflections` 感悟审核记录、`summary` 班级统计汇总、`checkins` **签到次数统计表（新增）**。文件形式为表格（J6「表格」）；导出人员范围教师限所授班级、管理员全部班级（J8）。

### 2.9 权限、隐私与数据安全（K）

| 方法 | 路径 | 入参 | 响应 | 权限 | 需求 |
|---|---|---|---|---|---|
| GET | `/audit-trails` | `keyword,action,from,to,page,pageSize` | `Page<AuditTrail>` | **仅 A** | K10 |
| GET | `/permission-matrix` | — | `Page<PermissionRow>` | **仅 A** | K1-K3 |
| GET | `/permission-checks` | — | `Page<PermissionCheck>` | **仅 A** | K14 |
| POST | `/permission-check` | `{note}` | `PermissionCheck` | **仅 A** | K14 |
| GET | `/data-corrections` | — | `Page<Correction>` | **仅 A** | K12 |
| POST | `/data-corrections` | `{type:'更正'\|'删除',target,reason}` | `Correction`（仅登记申请，不执行删除） | **仅 A** | K12 |

### 2.10 管理员端教师管理（N）— 本期新增

| 方法 | 路径 | 入参 | 响应 | 权限 | 需求 |
|---|---|---|---|---|---|
| GET | `/teachers` | `keyword,status,classId,page,pageSize` | `Page<TeacherAccount>` | **仅 A** | N9 |
| POST | `/teachers` | `{name,staffNo,phone?,email?,classIds?,course?,weekRange?}` | `TeacherAccount` | **仅 A** | N1 |
| PUT | `/teachers/:id` | `{name?,staffNo?,phone?,email?}` | `TeacherAccount` | **仅 A** | N2 |
| PUT | `/teachers/:id/status` | `{status:'启用'\|'停用'}` | `TeacherAccount` | **仅 A** | N3 |
| PUT | `/teachers/:id/password` | — | `TeacherAccount`（不返回明文密码） | **仅 A** | N5 |
| PUT | `/teachers/:id/classes` | `{classIds}` | `TeacherAccount` | **仅 A** | N6 |
| PUT | `/teachers/:id/scope` | `{classIds,course,weekRange}` | `TeacherAccount` | **仅 A** | N7 |
| GET | `/teacher-logs` | `page,pageSize` | `Page<TeacherChangeLog>` | **仅 A** | N11 |

> 所有教师管理写操作同时写入 `/teacher-logs` 与 `/audit-trails`；停用账号不删除历史教学数据（N3／N15 口径）。

### 2.11 学生端接口登记（教师端不调用）— 2026-11-25 新增

> 来源：《后端联调阻塞问题清单与前端整改要求》F-1 ~ F-7、第六节接口速查、附（一）隐私边界。
> 这些接口由**学生端微信小程序**调用，用于把情绪、打卡、正念、投稿、读信、答题、周任务等记录上报服务端，
> 解决「只写本地存储、换设备即丢、教师端拿不到数据」的问题。
> **教师端一律不调用**：客户已书面确认情绪记录、私人笔记、自评原文仅学生本人可见（边界事项第 3 条 / K4 / K5 / K6），
> 服务端也不会向教师端返回。前端在 `src/api/privacy.ts` 做了请求前硬门禁，误调用直接以 `403` 拒绝（mock 模式同样生效）。
> 教师端只看聚合统计（如 `/stats/checkins`）和审核链（`/reflections`）。

| 方法 | 路径 | 入参 / 响应要点 | 对应项 | 隐私级别 |
|---|---|---|---|---|
| POST | `/api/xuhu/moods` | `{moodKey:'sunny\|cloudy\|rainy\|storm\|rainbow'}` | F-1 | **仅本人可见** |
| GET | `/api/xuhu/overview` | 今日情绪 + 本周记录天数 | F-1 | **仅本人可见** |
| POST | `/api/checkins` | `{text}` 微行动打卡 | F-2 | **仅本人可见** |
| GET | `/api/checkins/mine` | 历史打卡 | F-2 | **仅本人可见** |
| POST | `/api/mindful` | `{seconds,note?}`；同时计入打卡足迹 | F-3 | **仅本人可见** |
| POST | `/api/echo` | `{text}` → `{id,status:'draft'}` | F-4 | draft 仅本人可见 |
| POST | `/api/echo/{id}/apply` | 申请公开 → `pending_teacher` | F-4 | 进入教师审核链 |
| GET | `/api/echo/mine` | 我的投稿与状态 | F-4 | **仅本人可见** |
| POST | `/api/echo/{id}/withdraw` | 撤回已公开 | F-4 | 学生端操作 |
| POST | `/api/echo/{id}/like` | 点赞／取消 | F-4 | 学生端操作 |
| GET | `/api/echo/public` | `sort=time\|likes` 已公开列表（学生端已有调用，保留） | F-4 | 公开 |
| GET | `/api/letters/{id}` | 取正文并自动标已读 | F-5 | **仅本人可见** |
| PUT | `/api/letters/{id}` | `{read:true}` / `{favorited:true}` | F-5 | **仅本人可见** |
| GET | `/api/quiz/records/mine` | 服务端答题记录 | F-6 | **仅本人可见** |
| GET | `/api/progress/mine` | `stars` 字段用于星数回显 | F-6 | **仅本人可见** |
| GET | `/api/weekly-tasks` | 当周任务与剩余倒计时 | F-7 | **仅本人可见** |

> 说明：上表是**接口登记**，不是教师端待办。教师端 F-8/F-9 对应页面在本工程已实现（见 §2.1—§2.10），
> 学生端源码不在本工作区，故 F-1 ~ F-7、F-10、F-11 的代码整改无法在本工程落地。

### 2.12 回响墙五态 → 教师端审核状态映射（F-4）

后端 `/api/echo` 的五态与 `statusLabel` / `scopeLabel` 中文标签由 `src/api/normalize.ts` 在 API 边界归一化，
教师端页面仍使用《需求确认单 V2.0》G 类的中文状态，既有页面与验收脚本不改。

| 后端 `status` | 含义 | 教师端状态 | 教师端可见 |
|---|---|---|---|
| `draft` | 仅自己可见的草稿 | 过滤，不进入教师端列表 | 否 |
| `pending_teacher` | 待教师推荐 | `待审核` | 是（教师待审队列） |
| `pending_admin` | 待管理员终审 | `已推荐待超管审` | 是（管理员终审队列） |
| `published` | 已公开 | `已公开(全校)` | 是 |
| `rejected` | 未通过 | `未通过` | 是（原文不返回） |

> 真实后端模式下，`GET /reflections` 的中文 `status` 筛选会自动翻译为后端状态码
> （`待审核→pending_teacher`、`已推荐待超管审→pending_admin`、`已公开(全校)→published`、`未通过/已下架→rejected`）。
> **待确认**：教师端现有「已通过(班级)」中间态在后端五态中没有对应值，暂保留中文原值不翻译；是否取消该中间态需与后端/产品对齐。
> 教师端优先直接展示后端返回的 `statusLabel` / `scopeLabel`，不自行翻译中文标签。

### 2.13 环境区分与防静默失效（F-10）

| 项 | 约定 |
|---|---|
| 开发联调 | `.env.development.local`：`VITE_USE_MOCK=false` + `VITE_API_TARGET=<后端网关>`，由 Vite dev 代理转发 `/api`（勿用 `.env.local`，会被 `.env.development` 覆盖） |
| 生产 | `.env.production` 为 `VITE_USE_MOCK=false` + `VITE_API_BASE_URL=/api`；模板见 `.env.production.example`；公网演示另用 `npm run build:demo`（`.env.demo`） |
| 禁止项 | 真实后端模式下接口基址若为 `127.0.0.1` / `localhost`，请求拦截直接 fail-fast 报错（浏览器会解析成访问者自己的设备） |
| 关键保证 | `VITE_USE_MOCK=false` 时**请求失败绝不回退本地 mock**，网络异常明确提示，不出现「页面照常可用、数据一条没进服务端」 |
| 隐私门禁 | `src/api/privacy.ts` 在请求发出前拦截「仅本人可见」的学生端接口，两种模式都生效 |

### 2.14 接口前缀统一与登录路径（阻塞说明第 2/4/9 项 + 修订版第五节方案 B，2026-11-28）

**后端已确认采用方案 B**（见《栖光镇-教师端问题导致后端阻塞说明-20261128》修订版第五节；后端改动已完成，尚未 commit / push）：

| 项 | 后端落地（方案 B） |
|---|---|
| 教师端路由前缀 | `app/main.py` 中 `teacher_web.router` 由 `/api/v1` 改为统一 `/api` |
| 教师端登录 | 独立 `POST /teacher-auth/login`，避开学生端 `POST /api/auth/login`（收 `code`）同名且被抢先注册的冲突 |
| 剧情进度 | `GET /teacher/story`（原 `/story` 会被学生端路由抢先注册） |
| `/system/health` | 返回值 `api` 字段改为 `/api` |
| 验证结果 | 契约测试 63 项 + 原有六套 279 项全通过，学生端 `/profile`、`/scores/mine`、`/story`、`/badges/mine` 零回归 |

**前端配套改动**：

| 文件 | 改动前 | 改动后 | 落实提交 |
|---|---|---|---|
| `src/api/client.ts` 默认 baseURL、`.env.*` 的 `VITE_API_BASE_URL` | `/api/v1` | `/api` | `adf0b04` |
| `.env.production` 的 `VITE_USE_MOCK` | `true` | `false`（第 2 项） | `adf0b04` |
| `LoginView.vue` 演示账号预填 | 生产态仍预填 | 仅 mock 模式预填（第 4 项） | `adf0b04` |
| `src/stores/auth.ts` L18 | `api.post('/auth/login', …)` | `api.post('/teacher-auth/login', …)`（第 9 项） | 本轮 |
| `src/mock/service.ts` 登录分支 | `POST /auth/login` | `POST /teacher-auth/login`（保证本地演示仍可登录） | 本轮 |
| `tests/mock.test.ts` | 旧路径断言 | 同步为新路径 | 本轮 |
| `src/types/index.ts` 接口速查注释 | `GET /story` | `GET /teacher/story` | 本轮 |

**生效前提**：后端本轮改动上传并部署后，`VITE_USE_MOCK=false` 的正式产物即可进行真实接口联调；任一方单方面改动都会导致 404。旧「方案 A（前端单方面统一 `/api`、后端删 `/api/v1`）」口径已由后端书面改为方案 B，`.env.production.example` 中「过渡期回退 `/api/v1`」的说明同步废止。

**学生端零改动**：学生端 `POST /api/auth/login{code}` 保持原路径与登录逻辑，不受影响。

**不影响当前公网演示**：演示走 `.env.demo` + `npm run build:demo`（`VITE_USE_MOCK=true`），mock 适配器拦截请求，baseURL 不真正发出；`.env.production` 仅供正式部署。

| 关联项 | 前端处理 |
|---|---|
| 第 4 项 演示账号 | `LoginView.vue` 仅在 mock 模式显示并预填 `teacher/admin/tech`；真实后端模式表单为空，改显「学校统一身份认证」提示。真实账号清单或 SSO 契约由校方提供 |
| 第 7 项 导出实体文件 | 前端已用 `exceljs` 生成 xlsx、`window.print` 生成打印版（`src/utils/export.ts`）；后端文件落盘与下载链路属后端排期 |
| 第 9 项 登录路径 | 已完成 `auth.ts` 一行改动；后端 `/teacher-auth/login` 与 `/teacher/story` 待其上传后联调验证 |

---

## 三、数据模型要点

| 模型 | 关键字段 | 对应需求 |
|---|---|---|
| `Student` | 姓名／学号／班级、勇者昵称与头像、当前周次与关卡、进度、平时分、在学状态、更新时间 | A2-A8 |
| `Question` / `AnswerRow` | 题面、选项、正确答案与解析、知识点、版本与更新时间、所选答案、对错、完成时间、单题用时、能力星、推送/过期时间、集中完成标记 | B1-B13、C1-C12 |
| `StoryProgress` | 周次、开放/解锁时间、完成状态、停留、集中完成标记（完成即签到） | D1-D14 |
| `ScoreRecord` | 三部分得分、权重、总分、计分说明、`towerStars/towerMaxStars`（C9）、`checkinCount`（第 24 条） | E1-E9、C9 |
| `Homework` / `Submission` | 提交类型、发布范围与指定学生、发布/截止时间、状态；提交内容（文本/图片）、批阅意见、退回、优秀、`grade/score/gradedBy/gradedAt`、批改留痕 | F、M1-M19 |
| `Reflection` | 申请、审核状态、范围（班级/全校）、点赞量、审核留痕、学生告知说明、原文可见性由接口控制 | G1-G12 |
| `Reminder` | 类型、原因、处理状态、复核记录、重点关注名单 | I4-I9、I15 |
| `TeacherAccount` / `TeacherChangeLog` | 姓名、工号、账号、联系方式、启停、绑定班级、课程与周次、创建/更新人；变更操作、内容、操作人、时间 | N1-N11 |
| `CheckinStat` / `CheckinSummary` | 签到次数、已完成周次、最近签到时间、按周汇总 | 第 24 条 |

---

## 四、联调与验收

1. 前端保持 `VITE_USE_MOCK=true` 时为纯前端演示（内存数据、刷新重置）；设为 `false` 并配置 `VITE_API_TARGET` 后全部页面自动改走真实 HTTP。生产环境用 `.env.production`（模板见 `.env.production.example`），不要手改源码里的硬编码地址。
2. 后端须独立实现身份鉴权、班级范围过滤、状态互斥（409）、审计留痕与私人内容隔离；不得依赖前端传参判定权限。
3. 建议后端提供交互式接口文档（`/docs`）并与本清单逐条对齐路径与字段；尤其核对 §2.11 的 16 个学生端接口与 §2.12 的五态映射。
4. 联调前必须确认：真实后端模式下失败不回退 mock、接口基址不是 127.0.0.1、小程序后台已配置 `request` / `uploadFile` 合法域名白名单（F-10，此项无法由前端代配）。
5. 前端验证基线：`npm run typecheck`、`npm test`（单测）、`npm run test:ui`（浏览器端到端）、`npm run build`。
6. 2026-11-28 起，正式生产构建 `npm run build` 走 `.env.production`（`VITE_USE_MOCK=false` + `/api`）；公网演示必须用 `npm run build:demo`（`.env.demo`），否则静态托管下会因连不上后端而白屏。真实联调前须与后端确认 `/api` 前缀已并入（§2.14）。

---

## 五、待澄清／待确认事项（未自动填补）

| 编号 | 事项 | 现状 |
|---|---|---|
| 1 | 全局统计：会议结论 M2/M5「暂不做」，但 E13/E14/I10-I13/J10 勾选「☑需要」且边界第 8 条勾选「纳入本期」，补充说明未给具体需求 | 前端已按勾选提供班级/跨班统计入口，标注「待复核」；统计样本与口径待学校书面确认 |
| 2 | 标准化量表（边界第 7 条勾选「是」但须完成授权与专业审核，说明为空） | 仅保留门禁说明，不提供量表题目、结果或自动评估 |
| 3 | D3「单独设置签到入口」勾选暂缓，与第 24 条「单独设置好统计」口径不一致 | 按补充说明落地为「不单独设入口、单独提供签到次数统计」；是否调整 D3 勾选待填写人确认 |
| 4 | M15 批改结果计入平时分 vs 现有「不以批阅意见自动判分」 | 评分已入库/进报表/留痕，计分公式暂不改动，待学校确认折算口径 |
| 5 | 平时分折算细则（能力星总数、剧情 16 周分母、作业分母） | 现按演示折算（十四星塔星数 / 42、完成周数 / 16、已交 / 已发布），待学校最终确认 |
| 6 | 学生端源码、71 个接口契约、后端 `/docs` | 不在本工作区；本清单按教师端现有数据层与本期勾选整理 |
| 7 | 数据保留「长期保留」、备份、删除与上线合规 | 仅展示确认口径，实际制度由学校与后端落实 |
| 8 | 学生端小程序源码、F-1 ~ F-7 / F-10 / F-11 的整改对象 | 不在本工作区（本机只有 `teacher-frontend` Vue3 工程），未臆造文件、未代改学生端代码 |
| 9 | F-8 / F-9 称「教师端、管理员端网页无任何代码」 | 与本机事实不符：本工程已有 14 个页面 + 管理员端教师管理页（`/teachers`），A—M 与 N 类已实现；需确认清单指向的是另一套仓库 |
| 10 | 后端 `/api/echo` 五态与教师端「已通过(班级)」中间态 | 已按 §2.12 做映射并保留中文原值，是否取消中间态待后端/产品确认 |
| 11 | 小程序后台合法域名白名单、正式 appid、F-11 图片上传真机验证 | 属平台配置与真机验收，无法由前端代码完成；需明确责任人与时间 |
| 12 | 后端 `/docs` 中 16 个学生端接口的实际字段与 `statusLabel` / `scopeLabel` 取值 | 未提供，前端按清单给定的字段名做归一化，未自动填补其它字段 |
| 13 | 分支合并到 `main`（阻塞清单第 1 项） | `zhangwenjing` 分支代码已就绪，但 `main` 为受保护分支、只接受 PR；需仓库管理员在 Gitee 操作合并 |
| 14 | 教师端部署地址、网关端口、证书信息（第 3 项） | 客户/前端未提供，后端无法配置 CORS 白名单与 `PUBLIC_BASE_URL`；未自动填补 |
| 15 | 生产真实教师账号清单或 SSO 契约（第 4 项） | 校方未提供；前端已移除生产态演示账号的预填与展示，登录仍走标准 `Bearer` 流程 |
| 16 | 「已通过(班级)」中间态书面口径（第 5 项） | 后端暂以 `published + scope=class` 表达班级公开；前端优先展示后端 `statusLabel`，未固化报表筛选 |
| 17 | M15 批改评分是否计入平时分（第 6 项） | 校方未确认，计分公式未改，评分仅入库 / 进报表 / 留痕 |
| 18 | 导出 xlsx / print 文件落盘方案（第 7 项） | 前端已生成实体文件，后端落盘与下载链路待排期，需产品确认格式与方案 |
| 19 | 小程序正式域名与合法域名白名单（第 8 项） | 客户 / 小程序管理员配置，前端代码无法代配 |
| 20 | 方案 A / B 最终选择（第 9 项） | 后端修订版第五节已书面确认方案 B：统一 `/api` + 教师端独立 `/teacher-auth/login`；前端 `auth.ts` 本轮已改，后端改动待其上传 |
| 21 | `GET /teacher/story` 与前端实调 `GET /students/:id/story-weeks` 的对应关系（第五节） | 前端 `StoryView.vue` 实调 `/students/:id/story-weeks`，未消费 `/teacher/story`；依第五节「其余不动」未擅自改调用路径，需联调时书面确认二者是否等价或需补路由 |
