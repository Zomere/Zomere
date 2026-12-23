import { describe, it, expect, beforeEach } from 'vitest'
import { createMockService, MockError } from '../src/mock/service'
import { DEMO_NOW } from '../src/mock/seed'
import type { Page, Student, Homework, Submission, Reflection, ReportData, ClassStat, AnswerRow, NpcPush, ScoreRecord, ClassRoom, AuditTrail, TeacherAccount, TeacherChangeLog, CheckinStat, CheckinSummary } from '../src/types'
let service: ReturnType<typeof createMockService>
const teacher='mock-u-teacher',admin='mock-u-admin',tech='mock-u-tech'
beforeEach(()=>{service=createMockService()})
const get=<T>(path:string,params:Record<string,string|number>={},token=teacher)=>service.handle('GET',path,params,{},token) as Promise<T>
const put=<T>(path:string,body:Record<string,unknown>={},token=teacher)=>service.handle('PUT',path,{},body,token) as Promise<T>
const post=<T>(path:string,body:Record<string,unknown>={},token=teacher)=>service.handle('POST',path,{},body,token) as Promise<T>
describe('身份与范围防护',()=>{
  it('登录必须校验密码，三角色明确',async()=>{await expect(post('/teacher-auth/login',{username:'teacher',password:'bad'})).rejects.toMatchObject({status:401});const login=await post<{token:string;user:{role:string}}>('/teacher-auth/login',{username:'teacher',password:'demo123'});expect(login.user.role).toBe('teacher');expect(login.token).toBe(teacher)})
  it('无会话拒绝访问',async()=>{await expect(service.handle('GET','/classes')).rejects.toBeInstanceOf(MockError)})
  it('教师只得到两个授课班级及20名学生',async()=>{const c=await get<Page<ClassRoom>>('/classes');const s=await get<Page<Student>>('/students',{pageSize:100});expect(c.total).toBe(2);expect(s.total).toBe(20);expect(s.list.every(x=>x.classId!=='c3')).toBe(true)})
  it('直接更换班级/学生ID也不能越权',async()=>{await expect(get('/classes/c3/students')).rejects.toMatchObject({status:403});await expect(get('/students/s21/profile')).rejects.toMatchObject({status:403});await expect(get('/answers',{studentId:'s21'})).rejects.toMatchObject({status:403})})
  it('教师不能跨班排名和访问审计安全接口',async()=>{await expect(get('/stats/cross-class')).rejects.toMatchObject({status:403});await expect(get('/audit-trails')).rejects.toMatchObject({status:403})})
  it('管理员有全部班级及跨班统计',async()=>{expect((await get<Page<ClassRoom>>('/classes',{},admin)).total).toBe(3);expect((await get<Page<ClassStat>>('/stats/cross-class',{},admin)).list.map(c=>c.rank)).toEqual([1,2,3])})
  it.each(['/classes','/students','/homework','/reflections','/stats/cross-class','/export-logs','/reports/preview','/audit-trails'])('技术维护不能访问 %s',async(path)=>{await expect(get(path,{},tech)).rejects.toMatchObject({status:403})})
  it('维护只显示非业务状态',async()=>{const h=await get<Record<string,string>>('/system/health',{},tech);expect(h.api).toContain('未连接真实后端');expect(Object.keys(h)).not.toContain('students')})
})
describe('数据一致性与过滤',()=>{
  it('三项先归一化再按30/40/30计分',async()=>{const s=await get<ScoreRecord>('/students/s1/score');expect(s.total).toBe(Math.round((s.starScore*.3+s.storyScore*.4+s.homeworkScore*.3)*10)/10);expect(s.stars).toBe(service.db.answers.filter(a=>a.studentId==='s1').reduce((n,a)=>n+a.earnedStars,0));expect(s.maxStars).toBe(58)})
  it('组合查询、页码与总数有效',async()=>{const s=await get<Page<Student>>('/students',{classId:'c1',keyword:'许',page:1,pageSize:2});expect(s.total).toBe(1);expect(s.list[0].name).toBe('许一诺');const other=await get<Page<Student>>('/students',{page:2,pageSize:10});expect(other.list[0].classId).toBe('c2')})
  it('周次/关卡/完成状态能真实筛选学生',async()=>{const result=await get<Page<Student>>('/students',{weekNo:8,levelNo:6,status:'未完成',pageSize:100});expect(result.list.length).toBeGreaterThan(0);expect(result.list.every(s=>s.currentWeek===8&&s.currentLevel===6&&s.progress<100)).toBe(true)})
  it('答题准确对应题目、学生、范围',async()=>{const p=await get<Page<AnswerRow>>('/answers',{source:'tower',levelNo:1,studentId:'s1',pageSize:100});expect(p.total).toBe(3);expect(p.list.every(a=>a.studentId==='s1'&&a.question.levelNo===1)).toBe(true)})
  it('NPC具备有效/过期状态，不重复推送和重答',async()=>{const pushes=await get<Page<NpcPush>>('/npc/pushes',{pageSize:50});expect(pushes.total).toBe(16);expect(new Set(pushes.list.map(p=>p.question.id)).size).toBe(16);expect(new Set(pushes.list.map(p=>p.status)).size).toBe(2);const missed=await get<Page<AnswerRow>>('/npc/unanswered',{pageSize:5000});expect(missed.list.length).toBeGreaterThan(3);expect(missed.list.every(a=>a.selectedIndex===null)).toBe(true);await expect(put('/answers/a-s1-t1-1/retry')).rejects.toMatchObject({status:404})})
  it('按日期筛选不将未作答算入时间范围',async()=>{const p=await get<Page<AnswerRow>>('/answers',{from:'2026-11-01',to:'2026-11-15',pageSize:5000});expect(p.list.every(a=>a.answeredAt&&new Date(a.answeredAt)>=new Date('2026-11-01')&&new Date(a.answeredAt)<new Date('2026-11-16'))).toBe(true)})
  it('集中答题提示覆盖多个周次且不产生过期补答或未来作答',async()=>{
    const page=await get<Page<AnswerRow>>('/answers',{source:'npc',studentId:'s6',pageSize:100})
    const flagged=page.list.filter(a=>a.suddenFlag)
    expect(new Set(flagged.map(a=>a.question.weekNo)).size).toBe(3)
    expect(new Set(flagged.map(a=>a.answeredAt)).size).toBe(1)
    for(const a of service.db.answers.filter(a=>a.question.source==='npc'&&a.answeredAt)){
      expect(new Date(a.answeredAt!).getTime()).toBeGreaterThanOrEqual(new Date(a.pushedAt!).getTime())
      expect(new Date(a.answeredAt!).getTime()).toBeLessThan(new Date(a.expireAt!).getTime())
      expect(new Date(a.answeredAt!).getTime()).toBeLessThanOrEqual(new Date(DEMO_NOW).getTime())
    }
  })
})
describe('作业闭环',()=>{
  it('新建、发布、防重复发布和延期',async()=>{const h=await post<Homework>('/homework',{title:'测试作业',requirement:'写出学习步骤',classIds:['c1'],weekNo:12,openAt:'2026-11-23T09:00:00+08:00',dueAt:'2026-12-05T18:00:00+08:00'});expect(h.status).toBe('草稿');const published=await put<Homework>(`/homework/${h.id}/publish`);expect(published.status).toBe('已发布');expect((await get<Page<Submission>>(`/homework/${h.id}/submissions`,{pageSize:100})).total).toBe(10);await expect(put(`/homework/${h.id}/publish`)).rejects.toMatchObject({status:409});await put(`/homework/${h.id}/due`,{dueAt:'2026-12-10T18:00:00+08:00'})})
  it('拒绝错误时间和跨班创建',async()=>{await expect(post('/homework',{title:'测试',requirement:'要求',classIds:['c3']})).rejects.toMatchObject({status:403});await expect(post('/homework',{title:'测试',requirement:'要求',classIds:['c1'],openAt:'2026-12-01',dueAt:'2026-11-01',weekNo:1})).rejects.toMatchObject({status:400})})
  it('批阅、退回留痕，未提交不能推荐',async()=>{const subs=await get<Page<Submission>>('/homework/hw2/submissions',{pageSize:100});const submitted=subs.list.find(s=>s.status!=='未提交')!,missing=subs.list.find(s=>s.status==='未提交')!;const result=await put<Submission>(`/submissions/${submitted.id}/feedback`,{feedback:'已认真完成'});expect(result.reviewStatus).toBe('已批阅');const returned=await put<Submission>(`/submissions/${submitted.id}/return`,{feedback:'补充步骤'});expect(returned.reviewStatus).toBe('已退回');expect(returned.history.at(-1)?.action).toBe('退回重交');await expect(put(`/submissions/${missing.id}/excellent`,{excellent:true})).rejects.toMatchObject({status:409})})
  it('即使知道其它班提交ID也不可批阅',async()=>{await expect(put('/submissions/sub-hw1-s21/feedback',{feedback:'越权'})).rejects.toMatchObject({status:403})})
})
describe('感悟审核与隐私',()=>{
  it('双层发布必须顺序执行，全校审核只有管理员',async()=>{await expect(put('/reflections/r1/publish-school',{opinion:'提前发布'},admin)).rejects.toMatchObject({status:409});expect((await put<Reflection>('/reflections/r1/approve',{opinion:'同意班级展示'})).status).toBe('已通过(班级)');await put('/reflections/r1/recommend',{opinion:'推荐全校'});await expect(put('/reflections/r1/publish-school',{opinion:'越权'})).rejects.toMatchObject({status:403});const r=await put<Reflection>('/reflections/r1/publish-school',{opinion:'同意全校展示'},admin);expect(r.scope).toBe('全校');expect(r.audits).toHaveLength(3)})
  it('拒绝和下架后原文从返回值去除，原因必填',async()=>{await expect(put('/reflections/r1/reject',{opinion:''})).rejects.toMatchObject({status:400});const rejected=await put<Reflection>('/reflections/r1/reject',{opinion:'内容待调整'});expect(rejected.content).toBeUndefined();await put('/reflections/r2/recall',{opinion:'申请下架'});const page=await get<Page<Reflection>>('/reflections',{pageSize:100});expect(page.list.filter(r=>['未通过','已下架'].includes(r.status)).every(r=>r.content===undefined&&r.title==='内容已隐藏')).toBe(true)})
  it('提交API不能创建评论/点赞/好友',async()=>{await expect(post('/reflections/r2/comments',{text:'评论'})).rejects.toMatchObject({status:404})})
})
describe('报表和留痕',()=>{
  it.each(['learning','answers','homework','scores','reflections','summary'])('报表 %s 列数一致、无第三班越权',async(type)=>{const r=await get<ReportData>('/reports/preview',{type});expect(r.rows.every(row=>row.length===r.columns.length)).toBe(true);expect(JSON.stringify(r.rows)).not.toContain('青禾一班');expect(JSON.stringify(r.rows)).not.toContain('林星澜')})
  it('导出拒绝越权且成功后生成审计',async()=>{await expect(post('/exports',{type:'scores',classId:'c3',format:'xlsx'})).rejects.toMatchObject({status:403});await post('/exports',{type:'scores',classId:'c1',format:'xlsx'});expect(service.db.exports).toHaveLength(1);const audits=await get<Page<AuditTrail>>('/audit-trails',{pageSize:5000},admin);expect(audits.list.some(a=>a.action==='导出')).toBe(true)})
  it('所有可用周筛选报表真实变化',async()=>{const all=await get<ReportData>('/reports/preview',{type:'homework'}),one=await get<ReportData>('/reports/preview',{type:'homework',weekNo:6});expect(one.rows.length).toBeLessThan(all.rows.length);expect(one.rows.every(r=>r[3]==='记录一次认真倾听')).toBe(true)})
  it('数据处理只登记申请，不直接删除数据',async()=>{const count=service.db.students.length;await post('/data-corrections',{type:'删除',target:'s1',reason:'示例申请'},admin);expect(service.db.students.length).toBe(count);expect(service.db.corrections).toHaveLength(1)})
  it('教学提醒人工复核持久于本次会话且可筛选',async()=>{await put('/reminders/rem2/handled',{note:'已和学生核对',focus:true});const rows=await get<Page<{id:string;handled:boolean;focus:boolean}>>('/reminders',{handled:'true',focus:'true',pageSize:100});expect(rows.list.some(r=>r.id==='rem2'&&r.handled&&r.focus)).toBe(true)})
})

// ===== V2.0 补充版：本期新增接口 =====
describe('N 类：管理员端教师管理（N1-N11）',()=>{
  it('任课教师与技术维护不可访问教师管理接口',async()=>{
    await expect(get('/teachers')).rejects.toMatchObject({status:403})
    await expect(get('/teacher-logs',{},admin)).resolves.toBeTruthy()
    await expect(get('/teachers',{},tech)).rejects.toMatchObject({status:403})
  })
  it('新增、检索、信息维护、启停、密码重置、班级与范围调整均留痕',async()=>{
    const created=await post<TeacherAccount>('/teachers',{name:'测试教师',staffNo:'T9999',phone:'138****9999',classIds:['c1'],course:'心理健康教育',weekRange:'第 1—8 周'},admin)
    expect(created.status).toBe('启用')
    expect(created.classIds).toEqual(['c1'])
    await expect(post('/teachers',{name:'重复工号',staffNo:'T9999'},admin)).rejects.toMatchObject({status:409})
    expect((await get<Page<TeacherAccount>>('/teachers',{keyword:'测试教师'},admin)).total).toBe(1)
    expect((await put<TeacherAccount>(`/teachers/${created.id}`,{name:'测试教师甲',phone:'139****0000'},admin)).name).toBe('测试教师甲')
    expect((await put<TeacherAccount>(`/teachers/${created.id}/status`,{status:'停用'},admin)).status).toBe('停用')
    expect((await put<TeacherAccount>(`/teachers/${created.id}/password`,{},admin)).lastResetAt).not.toBeNull()
    expect((await put<TeacherAccount>(`/teachers/${created.id}/classes`,{classIds:['c1','c2']},admin)).classIds).toEqual(['c1','c2'])
    const scoped=await put<TeacherAccount>(`/teachers/${created.id}/scope`,{classIds:['c2'],course:'心理课',weekRange:'第 9—16 周'},admin)
    expect(scoped.course).toBe('心理课');expect(scoped.weekRange).toBe('第 9—16 周')
    const logs=await get<Page<TeacherChangeLog>>('/teacher-logs',{pageSize:100},admin)
    expect(logs.list.filter(l=>l.teacherId===created.id).length).toBeGreaterThanOrEqual(6)
  })
})

describe('补充说明：签到统计与 NPC 计分口径',()=>{
  it('C9：NPC 答题不计入平时分，计分基数仅十四星塔',async()=>{
    const s=await get<ScoreRecord>('/students/s1/score')
    expect(s.towerMaxStars).toBe(42)
    expect(s.towerStars).toBe(service.db.answers.filter(a=>a.studentId==='s1'&&a.question.source==='tower').reduce((n,a)=>n+a.earnedStars,0))
    expect(s.stars).toBe(service.db.answers.filter(a=>a.studentId==='s1').reduce((n,a)=>n+a.earnedStars,0))
    expect(s.starScore).toBe(Math.round(s.towerStars/s.towerMaxStars*1000)/10)
    expect(s.checkinCount).toBe(service.db.stories.filter(w=>w.studentId==='s1'&&w.completed).length)
  })
  it('第 24 条：签到统计按签到次数计，个人明细与报表可用',async()=>{
    const res=await get<{summary:CheckinSummary;rows:Page<CheckinStat>}>('/stats/checkins',{classId:'c1',pageSize:100})
    expect(res.rows.list.length).toBe(10)
    expect(res.summary.totalCheckins).toBe(res.rows.list.reduce((n,r)=>n+r.checkinCount,0))
    const one=await get<CheckinStat>('/students/s1/checkins')
    expect(one.checkinCount).toBe(one.completedWeeks.length)
    const report=await get<ReportData>('/reports/preview',{type:'checkins',classId:'c1'})
    expect(report.rows.every(r=>r.length===report.columns.length)).toBe(true)
    const weekly=await get<ReportData>('/reports/preview',{type:'checkins',classId:'c1',weekNo:6})
    expect(weekly.rows.length).toBeLessThanOrEqual(report.rows.length)
  })
})

describe('M 类补齐：提交类型、指定学生、撤回发布与评分',()=>{
  const base={title:'本期作业',requirement:'写出学习步骤',classIds:['c1'],weekNo:12,openAt:'2026-11-23T09:00:00+08:00',dueAt:'2026-12-05T18:00:00+08:00'}
  it('M2/M5：提交类型与指定学生范围生效',async()=>{
    const h=await post<Homework>('/homework',{...base,submitTypes:['text','photo'],scopeMode:'students',studentIds:['s1','s2']})
    expect(h.submitTypes).toEqual(['text','photo']);expect(h.scopeMode).toBe('students')
    await put(`/homework/${h.id}/publish`)
    expect((await get<Page<Submission>>(`/homework/${h.id}/submissions`,{pageSize:100})).total).toBe(2)
  })
  it('M5 校验：指定学生不在所选班级内时拒绝',async()=>{
    await expect(post('/homework',{...base,scopeMode:'students',studentIds:['s21']})).rejects.toMatchObject({status:400})
    await expect(post('/homework',{...base,scopeMode:'students',studentIds:[]})).rejects.toMatchObject({status:400})
  })
  it('M7：撤回发布退回草稿，已有提交时拒绝',async()=>{
    const h=await post<Homework>('/homework',base)
    await put(`/homework/${h.id}/publish`)
    expect((await put<Homework>(`/homework/${h.id}/unpublish`)).status).toBe('草稿')
    await put(`/homework/${h.id}/publish`)
    await expect(put('/homework/hw2/unpublish')).rejects.toMatchObject({status:409})
  })
  it('M14：评分／等级写入提交记录并留痕',async()=>{
    const subs=await get<Page<Submission>>('/homework/hw2/submissions',{pageSize:100})
    const target=subs.list.find(s=>s.status!=='未提交')!
    const graded=await put<Submission>(`/submissions/${target.id}/grade`,{grade:'优秀',score:92})
    expect(graded.grade).toBe('优秀');expect(graded.score).toBe(92);expect(graded.gradedBy).toBe('林知夏')
    expect(graded.history.at(-1)?.action).toBe('评分／等级')
    await expect(put(`/submissions/${target.id}/grade`,{grade:'',score:120})).rejects.toMatchObject({status:400})
  })
})
