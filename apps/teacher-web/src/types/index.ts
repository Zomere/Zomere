// Shared transport contracts. 【A1-L14】 No private diary, emotion or self-rating fields.
export type Role = 'teacher' | 'admin' | 'tech'
export interface User { id: string; name: string; role: Role; classIds: string[]; username: string }
export interface ClassRoom { id: string; name: string; grade: string; teacherName: string; studentCount: number; activeCount: number; completionRate: number; updatedAt: string }
export interface Student { id: string; name: string; studentNo: string; classId: string; className: string; heroName: string; avatarIndex: number; status: '在学' | '已退出' | '未注册'; currentWeek: number; currentLevel: number; chapter: string; progress: number; totalScore: number; stars: number; updatedAt: string; registered?: boolean; inRoster?: boolean }
/** 名册管理页签：class_roster 行 + 注册状态（左 join users） */
export interface RosterStudent { studentNo: string; name: string; classId: string; className: string; registered: boolean; userId: string; status: '在学' | '已退出' | '未注册'; importedAt: string }
export interface RosterPage { classId: string; className: string; list: RosterStudent[]; total: number; registeredCount: number }
/** 管理员班级维护：/admin/classes 行 */
export interface ClassAdminRow { classId: string; name: string; grade: string | null; studentCount: number; activeCount: number; teacherCount: number }
export interface ScoreRecord { studentId: string; stars: number; maxStars: number; starScore: number; storyScore: number; homeworkScore: number; total: number; completedWeeks: number; totalWeeks: number; submittedCount: number; homeworkCount: number; weights: { star: number; story: number; homework: number }; note: string; /** 计分基数仅十四星塔：C9 补充口径「npc答题不计入平时分」 */ towerStars: number; towerMaxStars: number; /** 补充说明第 24 条：签到统计按签到次数计 */ checkinCount: number }
export interface Page<T> { list: T[]; total: number; page: number; pageSize: number; updatedAt: string }
export type Params = Record<string, string | number | boolean | undefined>
export type AnswerSource = 'tower' | 'npc'
export interface Question { id: string; source: AnswerSource; levelNo: number; weekNo: number; knowledgePoint: string; stem: string; options: string[]; answerIndex: number; analysis: string; version: string; updatedAt: string; node: string }
export interface AnswerRow { id: string; studentId: string; studentName: string; studentNo: string; classId: string; className: string; question: Question; selectedIndex: number | null; correct: boolean | null; answeredAt: string | null; durationSec: number | null; status: '已完成' | '未作答' | '过期未答'; pushedAt?: string; expireAt?: string; windowWeeks?: number; suddenFlag: boolean; earnedStars: number }
export interface NpcPush { id: string; question: Question; weekNo: number; pushedAt: string; expireAt: string; windowWeeks: 2 | 3; status: '有效' | '已过期' }
export interface StoryProgress { id: string; studentId: string; studentName: string; classId: string; weekNo: number; title: string; openAt: string; unlockAt: string; completed: boolean; completedAt: string | null; status: '已完成' | '进行中' | '未开始' | '未开放'; chapter: string; stoppedAt: string | null; suddenFlag: boolean }
export interface TimelineItem { id: string; time: string; title: string; description: string; type: 'story' | 'answer' | 'homework' }
export type SubmitType = 'text' | 'photo'
/** M2 提交类型、M5 发布范围（所授班级／指定学生）、M7 撤回发布 */
export interface Homework { id: string; title: string; requirement: string; classIds: string[]; weekNo: number; openAt: string; dueAt: string; status: '草稿' | '已发布' | '已截止'; createdBy: string; submittedCount: number; totalCount: number; canManage?: boolean; submitTypes: SubmitType[]; scopeMode: 'class' | 'students'; studentIds: string[] }
/** M14 评分／等级；M15 批改结果计入平时分所需字段（是否改变折算口径待学校确认） */
export interface Submission { id: string; homeworkId: string; homeworkTitle: string; studentId: string; studentName: string; studentNo: string; classId: string; className: string; type: 'text' | 'photo'; content: string; imageUrls: string[]; submittedAt: string | null; status: '已提交' | '逾期' | '未提交'; feedback: string; reviewStatus: '待批阅' | '已批阅' | '已退回'; excellent: boolean; grade: string; score: number | null; gradedBy: string; gradedAt: string | null; history: { time: string; action: string; note: string }[] }
export type ReflectionStatus = '待审核' | '已通过(班级)' | '未通过' | '已推荐待超管审' | '已公开(全校)' | '已下架'
/** F-4 学生端回响墙投稿五态（后端 /api/echo 返回的原始状态码）；draft 仅本人可见，不进入教师端。 */
export type EchoStatusCode = 'draft' | 'pending_teacher' | 'pending_admin' | 'published' | 'rejected'
export interface ReflectionAudit { operator: string; role: Role; time: string; action: string; opinion: string }
/** statusLabel / scopeLabel 为后端给定的中文标签，教师端优先直接展示，不自行翻译。 */
export interface Reflection { id: string; studentId: string; studentName: string; classId: string; className: string; title: string; content?: string; applyPublicAt: string; likes: number; status: ReflectionStatus; audits: ReflectionAudit[]; scope: '班级' | '全校'; notice: string; statusCode?: EchoStatusCode; statusLabel?: string; scopeLabel?: string }
export type ReminderType = '连续未完成' | '长期未参与' | '知识点反复错' | '作业逾期' | '突击预警'
export interface Reminder { id: string; type: ReminderType; studentId: string; studentName: string; classId: string; className: string; reason: string; createdAt: string; handled: boolean; handleNote: string; handledBy: string; handledAt: string | null; focus: boolean }
export interface StudentTrend { studentId: string; completionRate: number; accuracy: { name: string; value: number }[]; participation: { name: string; value: number }[] }
export interface ClassStat { classId: string; className: string; completionRate: number; avgScore: number; studentCount: number; rank: number; scoreDist: { name: string; value: number }[]; weekTrend: { name: string; value: number }[] }
export interface ErrorStat { questionId: string; stem: string; knowledgePoint: string; errorRate: number; answerCount: number; wrongCount: number }
export type ReportType = 'learning' | 'answers' | 'homework' | 'scores' | 'reflections' | 'summary' | 'checkins'
export interface ReportData { title: string; columns: string[]; rows: (string | number)[][]; scope: string; generatedAt: string; note: string }
export interface ExportLog { id: string; reportType: string; scope: string; operator: string; time: string; format: string }
export interface AuditTrail { id: string; action: string; operator: string; target: string; time: string; note: string }
export interface Correction { id: string; type: '更正' | '删除'; target: string; reason: string; operator: string; time: string; status: string }
export interface PermissionCheck { id: string; operator: string; time: string; note: string; status: string }
export interface PermissionRow { role: string; scope: string; homework: string; reflection: string; export: string; security: string }
export interface DashboardData { studentCount: number; activeCount: number; pendingReflections: number; pendingSubmissions: number; pendingReminders: number; weeklyCompletion: number; weeklyTrend: { name: string; value: number }[]; recentActivity: TimelineItem[] }
export interface SystemHealth { environment: string; version: string; api: string; dataMode: string; time: string }

/* ===== N 类：管理员端教师管理（本期新增）===== */
export interface TeacherAccount {
  id: string; name: string; staffNo: string; username: string; phone: string; email: string
  status: '启用' | '停用'; classIds: string[]; course: string; weekRange: string
  createdAt: string; updatedAt: string; createdBy: string; lastResetAt: string | null
}
export interface TeacherChangeLog { id: string; teacherId: string; teacherName: string; action: string; detail: string; operator: string; time: string }
/** 补充说明第 24 条：签到统计按签到次数计；完成当周剧情即计一次签到 */
export interface CheckinStat {
  studentId: string; studentName: string; studentNo: string; classId: string; className: string
  checkinCount: number; completedWeeks: number[]; lastCheckinAt: string | null
}
export interface CheckinSummary { totalCheckins: number; students: number; activeWeeks: number; byWeek: { name: string; value: number }[]; updatedAt: string }

/* API return contracts (all lists paginated):
 GET /classes -> Page<ClassRoom>, GET /students -> Page<Student>
 GET /classes/:id/students -> Page<Student>; GET /students/:id/profile -> Student
 GET /dashboard -> DashboardData; GET /students/:id/score -> ScoreRecord
 GET /answers OR /students/:id/answers -> Page<AnswerRow>
 GET /npc/pushes -> Page<NpcPush>; GET /tower/levels -> Page<{id:number;name:string}>
 GET /tower/unanswered OR /npc/unanswered -> Page<AnswerRow>
 GET /teacher/story OR /students/:id/story-weeks -> Page<StoryProgress>
 GET /students/:id/timeline -> Page<TimelineItem>
 GET /homework -> Page<Homework>; POST /homework { title,requirement,classIds,weekNo,openAt,dueAt } -> Homework
 PUT /homework/:id/publish {}; PUT /homework/:id/due {dueAt} -> Homework
 GET /homework/:id/submissions OR /students/:id/homework -> Page<Submission>
 PUT /submissions/:id/feedback {feedback}; /return {feedback}; /excellent {excellent:boolean} -> Submission
 GET /reflections -> Page<Reflection>; PUT /reflections/:id/{approve,reject,recommend,recall,publish-school} {opinion:string} -> Reflection
 GET /reminders -> Page<Reminder>; PUT /reminders/:id/handled {note:string,focus?:boolean} -> Reminder
 GET /stats/student/:id OR /students/:id/trends -> StudentTrend
 GET /stats/class/:id/completion OR /stats/class/:id/score-dist -> ClassStat
 GET /stats/cross-class -> Page<ClassStat> (admin only); GET /stats/question-error-rate -> Page<ErrorStat>
 GET /reports/preview {type:ReportType,classId?,studentId?,weekNo?} -> ReportData
 POST /exports {type:ReportType,classId?,studentId?,weekNo?,format:'xlsx'|'print'} -> ReportData (logs audit)
 GET /export-logs -> Page<ExportLog>; GET /audit-trails -> Page<AuditTrail>
 GET /permission-matrix -> Page<PermissionRow>; GET /permission-checks -> Page<PermissionCheck>
 POST /permission-check {note:string} -> PermissionCheck
 GET /data-corrections -> Page<Correction>; POST /data-corrections {type:'更正'|'删除',target,reason} -> Correction (request, not immediate destruction)
 GET /system/health -> SystemHealth
 Common filters: classId,studentId,keyword,status,weekNo,levelNo,source,from,to,sort(name|time|progress|likes),page,pageSize.
 Additional: reminders {type,handled:'true'|'false',focus:'true'}; reflections {scope}; submissions {reviewStatus}.
 All operations enforce server-style scope in the Mock handler; routes never import Mock data.

--- 本期新增接口（V2.0 补充版：M2/M5/M7/M14、N1-N11、补充说明第 22-24 条）---
 GET  /teachers                      -> Page<TeacherAccount>  [admin]  N9 列表与检索（keyword/status/classId）
 POST /teachers                      -> TeacherAccount         [admin]  N1 新增（name,staffNo,phone,email,classIds,course,weekRange）
 PUT  /teachers/:id                  -> TeacherAccount         [admin]  N2 基本信息维护
 PUT  /teachers/:id/status           -> TeacherAccount         [admin]  N3 启用／停用 {status}
 PUT  /teachers/:id/password         -> TeacherAccount         [admin]  N5 重置密码（演示不返回明文密码）
 PUT  /teachers/:id/classes          -> TeacherAccount         [admin]  N6 班级绑定／解绑 {classIds}
 PUT  /teachers/:id/scope            -> TeacherAccount         [admin]  N7 授课范围 {classIds,course,weekRange}
 GET  /teacher-logs                  -> Page<TeacherChangeLog> [admin]  N11 变更记录与操作留痕
 GET  /stats/checkins                -> CheckinSummary + Page<CheckinStat> 签到统计（按签到次数，classId/weekNo）
 GET  /students/:id/checkins         -> CheckinStat           学生个人签到次数明细
 GET  /reports/preview {type:'checkins'} -> ReportData         签到统计表（J 类补充，表格形式 J6）
 PUT  /homework/:id/unpublish        -> Homework              M7 撤回发布（仅草稿外、无提交时可撤回）
 PUT  /submissions/:id/grade         -> Submission            M14 评分／等级 {grade,score}
 POST /homework 新增入参：submitTypes:('text'|'photo')[]（M2）、scopeMode:'class'|'students'、studentIds:string[]（M5）
 PUT  /homework/:id/publish 按 scopeMode 生成指定学生的提交记录（M5）
 GET  /students/:id/score 新增字段：towerStars/towerMaxStars（C9 NPC 不计入平时分）、checkinCount（第 24 条）
 鉴权：所有 /teachers*、/teacher-logs 仅 admin；其余沿用 Bearer + 班级范围过滤；401 触发登出。
 响应统一 {code:0,data,message}；列表统一 Page<T>。
*/
