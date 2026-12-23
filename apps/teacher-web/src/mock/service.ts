import type { User, Params, Page, Student, ScoreRecord, Homework, Submission, Reflection, ReportType, ReportData, ClassStat, ErrorStat, StudentTrend, TimelineItem, DashboardData, PermissionRow, Correction, PermissionCheck, AnswerRow, TeacherAccount, CheckinStat } from '@/types'
import { createSeed, users, DEMO_NOW, COURSE_WEEKS, CURRENT_WEEK, type Database } from './seed'
export class MockError extends Error { constructor(public status: number, message: string) { super(message) } }
const fail = (status:number,message:string):never => { throw new MockError(status,message) }
const round = (n:number) => Math.round(n*10)/10
const text = (v:unknown) => typeof v==='string'?v.trim():''
const validTime = (v:unknown) => typeof v==='string' && Number.isFinite(new Date(v).getTime())
export function createMockService(initial?: Database) {
  const db = initial || createSeed()
  let serial = 100
  const id = (prefix:string) => `${prefix}-${++serial}`
  // In-memory demo auth only. A production backend must enforce all policies independently.
  function authenticate(token?: string): User { return users.find(u=>token===`mock-${u.id}`) || fail(401,'登录已失效，请重新登录') }
  const canClass = (u:User,c:string) => u.role==='admin'||(u.role==='teacher'&&u.classIds.includes(c))
  const business = (u:User) => { if(u.role==='tech') fail(403,'技术维护账号不开放业务数据') }
  const admin = (u:User) => { if(u.role!=='admin') fail(403,'仅学校管理员可执行此操作') }
  function classScope(u:User, classId:unknown) { if(classId&&!canClass(u,String(classId))) fail(403,'无权访问该班级') }
  function student(u:User,sid:string):Student { const s=db.students.find(s=>s.id===sid)||fail(404,'学生不存在'); classScope(u,s.classId); return s }
  function audit(u:User,action:string,target:string,note='') { db.audits.unshift({id:id('audit'),action,operator:u.name,target,time:DEMO_NOW,note}) }
  function homework(u:User,hid:string):Homework { const h=db.homework.find(h=>h.id===hid)||fail(404,'作业不存在'); if(!h.classIds.some(c=>canClass(u,c))) fail(403,'无权访问该作业'); return h }
  function canEditHomework(u:User,h:Homework) { if(u.role!=='admin'&&h.createdBy!==u.id) fail(403,'只能修改本人发布的作业'); if(u.role!=='admin'&&h.classIds.some(c=>!canClass(u,c))) fail(403,'跨授课范围作业仅管理员可修改') }
  function submission(u:User,sid:string):Submission { const s=db.submissions.find(s=>s.id===sid)||fail(404,'提交记录不存在'); classScope(u,s.classId); return s }
  function score(sid:string):ScoreRecord {
    const s=db.students.find(s=>s.id===sid)!
    // B12：累计能力星含 NPC 答题获得，仅供展示；C9 补充口径「npc答题不计入平时分」：
    // 平时分星数部分的计分基数只取十四星塔，NPC 答题不直接折算平时分。
    const stars=db.answers.filter(a=>a.studentId===sid).reduce((n,a)=>n+a.earnedStars,0)
    const maxStars=db.questions.length
    const towerStars=db.answers.filter(a=>a.studentId===sid&&a.question.source==='tower').reduce((n,a)=>n+a.earnedStars,0)
    const towerMaxStars=db.questions.filter(q=>q.source==='tower').length
    const completedWeeks=db.stories.filter(w=>w.studentId===sid&&w.completed).length
    // 补充说明第 24 条：签到统计按签到次数计，每次剧情完成计一次签到。
    const checkinCount=completedWeeks
    const published=db.homework.filter(h=>h.classIds.includes(s.classId)&&h.status!=='草稿'&&(h.scopeMode!=='students'||h.studentIds.includes(sid)))
    const submittedCount=published.filter(h=>db.submissions.some(a=>a.homeworkId===h.id&&a.studentId===sid&&a.status!=='未提交')).length
    const starScore=round(towerStars/(towerMaxStars||1)*100), storyScore=round(completedWeeks/COURSE_WEEKS*100), homeworkScore=published.length?round(submittedCount/published.length*100):0
    return {studentId:sid,stars,maxStars,starScore,storyScore,homeworkScore,total:round(starScore*.3+storyScore*.4+homeworkScore*.3),completedWeeks,totalWeeks:COURSE_WEEKS,submittedCount,homeworkCount:published.length,weights:{star:.3,story:.4,homework:.3},towerStars,towerMaxStars,checkinCount,note:'按本次确认口径 334（星 30% / 剧情 40% / 作业 30%，剧情为 4、其他 3）。NPC 答题不计入平时分，星数分仅按十四星塔获得的能力星折算；剧情完成每次计一次签到，签到次数按补充说明第 24 条统计。批改评分是否改变作业部分折算口径待学校确认。'}
  }
  function enriched(s:Student):Student { const sc=score(s.id); return {...s,progress:Math.round(sc.completedWeeks/16*100),stars:sc.stars,totalScore:sc.total} }
  function list<T extends object>(rows:T[],p:Params={}, timeKey?: keyof T):Page<T> {
    let result=[...rows]
    const key=(r:T,k:string)=>Reflect.get(r,k) as unknown
    if(p.classId) result=result.filter(r=>key(r,'classId')===p.classId)
    if(p.studentId) result=result.filter(r=>key(r,'studentId')===p.studentId||key(r,'id')===p.studentId)
    if(p.keyword) { const k=String(p.keyword).toLocaleLowerCase(); result=result.filter(r=>['name','studentName','studentNo','title','homeworkTitle','operator','target','note'].some(f=>String(key(r,f)||'').toLocaleLowerCase().includes(k))) }
    if(p.status) result=result.filter(r=>key(r,'progress')!==undefined&&['已完成','未完成'].includes(String(p.status)) ? (p.status==='已完成'?Number(key(r,'progress'))===100:Number(key(r,'progress'))<100) : key(r,'status')===p.status)
    if(p.weekNo) result=result.filter(r=>(key(r,'weekNo')??key(r,'currentWeek'))===Number(p.weekNo))
    if(p.levelNo) result=result.filter(r=>key(r,'currentLevel')===undefined||key(r,'currentLevel')===Number(p.levelNo))
    if(p.from&&timeKey) result=result.filter(r=>r[timeKey]&&new Date(String(r[timeKey])).getTime()>=new Date(String(p.from)).getTime())
    if(p.to&&timeKey) result=result.filter(r=>r[timeKey]&&new Date(String(r[timeKey])).getTime()<=new Date(String(p.to)).getTime()+ (String(p.to).length===10?86400000-1:0))
    if(p.sort==='name') result.sort((a,b)=>String(key(a,'name')||key(a,'studentName')).localeCompare(String(key(b,'name')||key(b,'studentName')),'zh-CN'))
    if(p.sort==='progress') result.sort((a,b)=>Number(key(b,'progress')||0)-Number(key(a,'progress')||0))
    if(p.sort==='likes') result.sort((a,b)=>Number(key(b,'likes')||0)-Number(key(a,'likes')||0))
    if((p.sort==='time'||!p.sort)&&timeKey) result.sort((a,b)=>String(b[timeKey]||'').localeCompare(String(a[timeKey]||'')))
    const page=Math.max(1,Number(p.page)||1),pageSize=Math.min(5000,Math.max(1,Number(p.pageSize)||10))
    return {list:result.slice((page-1)*pageSize,page*pageSize),total:result.length,page,pageSize,updatedAt:DEMO_NOW}
  }
  function safeReflection(r:Reflection):Reflection { const copy=structuredClone(r); if(r.status==='未通过'||r.status==='已下架') { delete copy.content; copy.title='内容已隐藏' } return copy }
  function hwView(u:User,h:Homework):Homework { const subs=db.submissions.filter(s=>s.homeworkId===h.id&&canClass(u,s.classId)); const targets=db.students.filter(s=>h.classIds.includes(s.classId)&&canClass(u,s.classId)&&(h.scopeMode!=='students'||h.studentIds.includes(s.id))); return {...h,canManage:u.role==='admin'||h.createdBy===u.id&&h.classIds.every(c=>canClass(u,c)),classIds:h.classIds.filter(c=>canClass(u,c)),submittedCount:subs.filter(s=>s.status!=='未提交').length,totalCount:targets.length} }
  function classStat(cid:string):ClassStat {
    const group=db.students.filter(s=>s.classId===cid&&s.status==='在学').map(enriched)
    const scoreDist=[{name:'0—59',value:0},{name:'60—69',value:0},{name:'70—79',value:0},{name:'80—89',value:0},{name:'90—100',value:0}]
    group.forEach(s=>{const band=s.totalScore<60?0:s.totalScore<70?1:s.totalScore<80?2:s.totalScore<90?3:4;scoreDist[band].value++})
    return {classId:cid,className:db.classes.find(c=>c.id===cid)!.name,studentCount:group.length,avgScore:round(group.reduce((n,s)=>n+s.totalScore,0)/(group.length||1)),completionRate:Math.round(group.reduce((n,s)=>n+s.progress,0)/(group.length||1)),rank:0,scoreDist,weekTrend:Array.from({length:12},(_,i)=>({name:`第${i+1}周`,value:Math.round(group.filter(s=>db.stories.some(w=>w.studentId===s.id&&w.weekNo===i+1&&w.completed)).length/(group.length||1)*100)}))}
  }
  function errors(u:User,p:Params):ErrorStat[] { return db.questions.map(q=>{const a=db.answers.filter(a=>a.question.id===q.id&&a.correct!==null&&canClass(u,a.classId)&&(!p.classId||a.classId===p.classId));const wrong=a.filter(a=>!a.correct).length;return {questionId:q.id,stem:q.stem,knowledgePoint:q.knowledgePoint,errorRate:a.length?round(wrong/a.length*100):0,answerCount:a.length,wrongCount:wrong}}).filter(e=>e.answerCount>0).sort((a,b)=>b.errorRate-a.errorRate) }
  // 补充说明第 24 条：签到统计按签到次数计；完成当周剧情即计一次签到（D2/D3/D13/L12）。
  function checkinRows(u:User,p:Params):CheckinStat[] {
    return db.students.filter(s=>canClass(u,s.classId)&&(!p.classId||s.classId===p.classId)&&(!p.studentId||s.id===p.studentId)).map(s=>{
      const weeks=db.stories.filter(w=>w.studentId===s.id&&w.completed)
      const times=weeks.map(w=>w.completedAt!).filter(Boolean).sort()
      return {studentId:s.id,studentName:s.name,studentNo:s.studentNo,classId:s.classId,className:s.className,checkinCount:weeks.length,completedWeeks:weeks.map(w=>w.weekNo).sort((a,b)=>a-b),lastCheckinAt:times.length?times[times.length-1]:null}
    })
  }
  function timeline(sid:string):TimelineItem[] { return [
    ...db.stories.filter(w=>w.studentId===sid&&w.completed).map(w=>({id:w.id,time:w.completedAt!,title:`完成第 ${w.weekNo} 周剧情`,description:w.suddenFlag?'同日多周完成，待人工复核':w.title,type:'story' as const})),
    ...db.submissions.filter(s=>s.studentId===sid&&s.submittedAt).map(s=>({id:s.id,time:s.submittedAt!,title:`提交作业 · ${s.homeworkTitle}`,description:s.status,type:'homework' as const})),
    ...db.answers.filter(a=>a.studentId===sid&&a.answeredAt).map(a=>({id:a.id,time:a.answeredAt!,title:`${a.question.source==='tower'?'十四星塔':'NPC'} · ${a.question.node}`,description:a.correct?'答题正确，获得能力星':'已记录作答',type:'answer' as const}))
  ].sort((a,b)=>b.time.localeCompare(a.time)) }
  function report(u:User,p:Params):ReportData {
    const type=String(p.type||'learning') as ReportType
    const people=db.students.filter(s=>canClass(u,s.classId)&&(!p.classId||s.classId===p.classId)&&(!p.studentId||s.id===p.studentId)).map(enriched)
    const sids=new Set(people.map(s=>s.id)),week=Number(p.weekNo)||0
    let title='',columns:string[]=[],rows:(string|number)[][]=[]
    if(type==='learning') {title='学生个人学习明细表';columns=['姓名','学号','班级','当前周次','已完成周数','整体完成率','能力星'];rows=people.map(s=>[s.name,s.studentNo,s.className,s.currentWeek,db.stories.filter(w=>w.studentId===s.id&&w.completed&&(!week||w.weekNo===week)).length,`${s.progress}%`,s.stars])}
    else if(type==='answers') {title='本班答题完成情况表';columns=['姓名','学号','类型','教学周','题目数','已完成','答对数'];for(const s of people) for(const source of ['tower','npc']) {const a=db.answers.filter(a=>a.studentId===s.id&&a.question.source===source&&(!week||a.question.weekNo===week));rows.push([s.name,s.studentNo,source==='tower'?'十四星塔':'NPC',week||'全部',a.length,a.filter(a=>a.selectedIndex!==null).length,a.filter(a=>a.correct).length])}}
    else if(type==='homework') {title='作业提交清单';columns=['姓名','学号','班级','作业','提交状态','提交时间','批阅状态','评分／等级'];rows=db.submissions.filter(s=>sids.has(s.studentId)&&(!week||db.homework.find(h=>h.id===s.homeworkId)?.weekNo===week)).map(s=>[s.studentName,s.studentNo,s.className,s.homeworkTitle,s.status,s.submittedAt||'—',s.reviewStatus,s.grade||(s.score===null?'—':String(s.score))])}
    else if(type==='scores') {title='平时分明细表';columns=['姓名','学号','班级','星数分(30%)','剧情分(40%)','作业分(30%)','加权总分'];rows=people.map(s=>{const a=score(s.id);return [s.name,s.studentNo,s.className,a.starScore,a.storyScore,a.homeworkScore,a.total]})}
    else if(type==='reflections') {title='感悟审核记录表';columns=['学生','班级','状态','范围','审核人','操作','时间','审核意见'];for(const r of db.reflections.filter(r=>sids.has(r.studentId))) for(const a of r.audits) rows.push([r.studentName,r.className,r.status,r.scope,a.operator,a.action,a.time,a.opinion])}
    else if(type==='summary') {title='班级统计汇总表';columns=['班级','在学人数','平均分','整体完成率','统计口径'];rows=db.classes.filter(c=>canClass(u,c.id)&&(!p.classId||p.classId===c.id)).map(c=>{const s=classStat(c.id);return[c.name,s.studentCount,s.avgScore,`${s.completionRate}%`,'待复核：在学学生、全课程16周']})}
    else if(type==='checkins') {title='签到次数统计表';columns=['姓名','学号','班级','签到次数','已完成周次','最近签到时间'];rows=checkinRows(u,p).filter(r=>!week||r.completedWeeks.includes(week)).map(r=>[r.studentName,r.studentNo,r.className,week?1:r.checkinCount,week?`第 ${week} 周`:r.completedWeeks.join('、')||'—',r.lastCheckinAt||'—'])}
    else fail(400,'不支持的报表类型')
    return {title,columns,rows,scope:`${p.classId?db.classes.find(c=>c.id===p.classId)?.name:'当前授权班级'} / ${week?`第${week}周`:'全部周次'}`,generatedAt:DEMO_NOW,note:'Mock 演示数据；不包含私人内容。分数采用暂定334口径。统计汇总、格式和导出人员范围待学校复核。'}
  }
  // 名册管理页签的内存名册（演示模式）：默认按已注册学生生成白名单，导入/增改删只改内存
  const rosterDb: Record<string, { studentNo: string; name: string; importedAt: string }[]> = {}
  async function handle(method:string,path:string,p:Params={},body:Record<string,unknown>={},token?:string):Promise<unknown> {
    path=path.replace(/^\/api\/v1/,'').split('?')[0];method=method.toUpperCase()
    if(method==='POST'&&path==='/teacher-auth/login') {
      const u=users.find(u=>u.username===body.username)
      if(!u||body.password!=='demo123') fail(401,'账号或密码不正确；演示密码为 demo123')
      return {user:u,token:`mock-${u!.id}`}
    }
    const u=authenticate(token)
    if(path==='/me'&&method==='GET') return u
    if(path==='/system/health'&&method==='GET') return {environment:'本地开发',version:'1.0.0',api:'Mock 适配器正常（未连接真实后端）',dataMode:'内存演示，刷新重置业务操作',time:DEMO_NOW}
    business(u); classScope(u,p.classId)
    if(p.studentId) student(u,String(p.studentId))
    // ===== N 类：管理员端教师管理（N1/N2/N3/N5/N6/N7/N9/N11）=====
    if(path==='/teachers'||path==='/teacher-logs'||path.startsWith('/teachers/')) {
      admin(u)
      const tlog=(action:string,t:TeacherAccount,detail:string)=>{db.teacherLogs.unshift({id:id('tlog'),teacherId:t.id,teacherName:t.name,action,detail,operator:u.name,time:DEMO_NOW});audit(u,action,t.id,detail)}
      if(path==='/teacher-logs'&&method==='GET')return list(db.teacherLogs,p,'time')
      if(path==='/teachers'&&method==='GET') {
        let rows=[...db.teachers]
        if(p.status)rows=rows.filter(t=>t.status===p.status)
        if(p.classId)rows=rows.filter(t=>t.classIds.includes(String(p.classId)))
        return list(rows,p,'updatedAt')
      }
      if(path==='/teachers'&&method==='POST') {
        if(!text(body.name)||!text(body.staffNo))fail(400,'请填写教师姓名与工号')
        if(db.teachers.some(t=>t.staffNo===text(body.staffNo)))fail(409,'该工号已存在')
        const classIds=Array.isArray(body.classIds)?body.classIds.map(String):[]
        classIds.forEach(c=>{if(!db.classes.some(x=>x.id===c))fail(400,'班级不存在')})
        const t:TeacherAccount={id:id('teacher'),name:text(body.name),staffNo:text(body.staffNo),username:text(body.username)||text(body.staffNo).toLowerCase(),phone:text(body.phone),email:text(body.email),status:'启用',classIds,course:text(body.course)||'心理健康教育',weekRange:text(body.weekRange)||'第 1—16 周',createdAt:DEMO_NOW,updatedAt:DEMO_NOW,createdBy:u.name,lastResetAt:null}
        db.teachers.push(t);tlog('创建账号',t,`绑定班级：${classIds.join('、')||'未绑定'}；授课范围 ${t.weekRange}`);return t
      }
      const tm=path.match(/^\/teachers\/([^/]+)\/(status|password|classes|scope)$/)
      if(tm&&method==='PUT') {
        const t=db.teachers.find(t=>t.id===tm[1])||fail(404,'教师账号不存在');const op=tm[2]
        if(op==='status'){if(!['启用','停用'].includes(String(body.status)))fail(400,'状态格式错误');t.status=body.status as TeacherAccount['status'];tlog(t.status==='启用'?'启用账号':'停用账号',t,`账号状态调整为${t.status}`)}
        else if(op==='password'){t.lastResetAt=DEMO_NOW;tlog('重置密码',t,'按流程重置登录密码（演示不返回明文密码，生产由账号系统下发）')}
        else if(op==='classes'){const ids=Array.isArray(body.classIds)?body.classIds.map(String):[];ids.forEach(c=>{if(!db.classes.some(x=>x.id===c))fail(400,'班级不存在')});t.classIds=ids;tlog('班级绑定调整',t,`绑定班级：${ids.join('、')||'已全部解绑'}`)}
        else if(op==='scope'){const ids=Array.isArray(body.classIds)?body.classIds.map(String):t.classIds;ids.forEach(c=>{if(!db.classes.some(x=>x.id===c))fail(400,'班级不存在')});t.classIds=ids;if(text(body.course))t.course=text(body.course);if(text(body.weekRange))t.weekRange=text(body.weekRange);tlog('授课范围调整',t,`${t.course} / ${t.weekRange} / 班级 ${ids.join('、')||'无'}`)}
        t.updatedAt=DEMO_NOW;return t
      }
      const tid=path.match(/^\/teachers\/([^/]+)$/)
      if(tid&&method==='PUT') {
        const t=db.teachers.find(t=>t.id===tid[1])||fail(404,'教师账号不存在')
        if(text(body.staffNo)&&text(body.staffNo)!==t.staffNo&&db.teachers.some(x=>x.staffNo===text(body.staffNo)))fail(409,'该工号已存在')
        if(text(body.name))t.name=text(body.name);if(text(body.staffNo))t.staffNo=text(body.staffNo)
        if(text(body.phone))t.phone=text(body.phone);if(text(body.email))t.email=text(body.email)
        t.updatedAt=DEMO_NOW;tlog('信息维护',t,`姓名 ${t.name} / 工号 ${t.staffNo} / 联系方式 ${t.phone}`);return t
      }
    }
    // ===== 补充说明第 24 条：签到统计按签到次数计 =====
    if(path==='/stats/checkins'&&method==='GET') {
      const rows=checkinRows(u,p)
      const byWeek=Array.from({length:COURSE_WEEKS},(_,i)=>({name:`第 ${i+1} 周`,value:rows.filter(r=>r.completedWeeks.includes(i+1)).length}))
      return {summary:{totalCheckins:rows.reduce((n,r)=>n+r.checkinCount,0),students:rows.length,activeWeeks:byWeek.filter(w=>w.value>0).length,byWeek,updatedAt:DEMO_NOW},rows:list(rows,p)}
    }
    const cm=path.match(/^\/students\/([^/]+)\/checkins$/)
    if(cm&&method==='GET') {const s=student(u,cm[1]);return checkinRows(u,{studentId:s.id})[0]}
    if(path==='/classes'&&method==='GET') return list(db.classes.filter(c=>canClass(u,c.id)).map(c=>({...c,completionRate:classStat(c.id).weekTrend[CURRENT_WEEK-1].value})),p)
    // ===== 名册管理页签 + 管理员班级维护（mock 对齐真实接口形状）=====
    if(path.startsWith('/roster/')) {
      const rm=path.match(/^\/roster\/([^/]+)(\/import|\/students(\/([^/]+))?)?$/)
      if(!rm) fail(404,'名册接口不存在')
      const cid=rm![1]; classScope(u,cid)
      const cls=db.classes.find(c=>c.id===cid)||fail(404,'班级不存在')
      if(!rosterDb[cid]) rosterDb[cid]=db.students.filter(s=>s.classId===cid).map(s=>({studentNo:s.studentNo,name:s.name,importedAt:DEMO_NOW}))
      const rows=rosterDb[cid]
      const dto=()=>rows.map(r=>{const s=db.students.find(x=>x.classId===cid&&x.studentNo===r.studentNo);return {studentNo:r.studentNo,name:r.name,classId:cid,className:cls!.name,registered:!!s,userId:s?s.id:'',status:s?s.status:'未注册',importedAt:r.importedAt}})
      if(method==='GET'&&!rm![2]) return {classId:cid,className:cls!.name,list:dto(),total:rows.length,registeredCount:dto().filter(x=>x.registered).length}
      if(method==='POST'&&rm![2]==='/import') {
        const input=Array.isArray(body.rows)?(body.rows as Record<string,unknown>[]):[]
        const parsed=input.map(r=>({studentNo:String(r.studentNo||'').trim(),name:String(r.name||'').trim()})).filter(r=>r.studentNo&&r.name)
        if(!parsed.length) fail(400,'rows 不能为空')
        rosterDb[cid]=parsed.map(r=>({...r,importedAt:DEMO_NOW}))
        return {classId:cid,imported:parsed.length,replaced:true}
      }
      if(method==='POST'&&rm![2]==='/students') {
        const no=text(body.studentNo),name=text(body.name)
        if(!no||!name) fail(400,'学号与姓名必填')
        if(rows.some(r=>r.studentNo===no)) fail(409,'该学号已在名册中')
        rows.push({studentNo:no,name,importedAt:DEMO_NOW}); return dto().find(x=>x.studentNo===no)
      }
      const sno=rm![4]
      if(method==='PUT'&&sno) {
        const row=rows.find(r=>r.studentNo===sno)||fail(404,'名册中没有该学号')
        const no=text(body.studentNo)||row.studentNo,name=text(body.name)||row.name
        if(no!==row.studentNo&&rows.some(r=>r.studentNo===no)) fail(409,'目标学号已在名册中')
        row.studentNo=no;row.name=name;return dto().find(x=>x.studentNo===no)
      }
      if(method==='DELETE'&&sno) {
        const i=rows.findIndex(r=>r.studentNo===sno); if(i<0) fail(404,'名册中没有该学号')
        rows.splice(i,1); return {classId:cid,studentNo:sno,deleted:true}
      }
      fail(404,'名册接口不存在')
    }
    if(path==='/admin/classes'&&method==='GET') {
      admin(u)
      return {list:db.classes.map(c=>{const g=db.students.filter(s=>s.classId===c.id);return {classId:c.id,name:c.name,grade:c.grade,studentCount:g.length,activeCount:g.filter(s=>s.status==='在学').length,teacherCount:db.teachers.filter(t=>t.classIds.includes(c.id)).length}}),total:db.classes.length}
    }
    if(path==='/admin/classes'&&method==='POST') {
      admin(u)
      const cid=text(body.classId),name=text(body.name)
      if(!cid||!name) fail(400,'classId 与 name 必填')
      if(db.classes.some(c=>c.id===cid)) fail(409,'该班级代码已存在')
      db.classes.push({id:cid,name,grade:text(body.grade),teacherName:'',studentCount:0,activeCount:0,completionRate:0,updatedAt:DEMO_NOW})
      return {classId:cid,name,grade:text(body.grade)||null}
    }
    const acm=path.match(/^\/admin\/classes\/([^/]+)$/)
    if(acm&&method==='PUT') {
      admin(u)
      const c=db.classes.find(c=>c.id===acm[1])||fail(404,'班级不存在')
      if(text(body.name))c.name=text(body.name)
      if('grade' in body)c.grade=text(body.grade)
      return {classId:c.id,name:c.name,grade:c.grade}
    }
    const classMatch=path.match(/^\/classes\/([^/]+)\/students$/)
    if(classMatch&&method==='GET') {classScope(u,classMatch[1]);return list(db.students.filter(s=>s.classId===classMatch[1]).map(enriched),p,'updatedAt')}
    if(path==='/students'&&method==='GET') return list(db.students.filter(s=>canClass(u,s.classId)).map(enriched),p,'updatedAt')
    if(path==='/dashboard'&&method==='GET') {
      const people=db.students.filter(s=>canClass(u,s.classId)), sids=new Set(people.map(s=>s.id))
      const active=people.filter(s=>s.status==='在学')
      const trend=Array.from({length:12},(_,i)=>({name:`第${i+1}周`,value:Math.round(active.filter(s=>db.stories.some(w=>w.studentId===s.id&&w.weekNo===i+1&&w.completed)).length/(active.length||1)*100)}))
      return {studentCount:people.length,activeCount:active.length,pendingReflections:db.reflections.filter(r=>canClass(u,r.classId)&&(r.status==='待审核'||u.role==='admin'&&r.status==='已推荐待超管审')).length,pendingSubmissions:db.submissions.filter(s=>sids.has(s.studentId)&&s.status!=='未提交'&&s.reviewStatus==='待批阅').length,pendingReminders:db.reminders.filter(r=>sids.has(r.studentId)&&!r.handled).length,weeklyCompletion:trend[11].value,weeklyTrend:trend,recentActivity:people.flatMap(s=>timeline(s.id).slice(0,2).map(t=>({...t,description:`${s.name} · ${t.description}`}))).sort((a,b)=>b.time.localeCompare(a.time)).slice(0,5)} satisfies DashboardData
    }
    const sm=path.match(/^\/students\/([^/]+)\/(profile|score|answers|story-weeks|timeline|homework|trends)$/)
    if(sm&&method==='GET') {
      const s=student(u,sm[1]);const action=sm[2]
      if(action==='profile') {audit(u,'查看',s.id,'学生个人档案');return enriched(s)}
      if(action==='score') return score(s.id)
      if(action==='answers') return answerList(u,{...p,studentId:s.id})
      if(action==='story-weeks') return list(db.stories.filter(w=>w.studentId===s.id),p,'completedAt')
      if(action==='timeline') return list(timeline(s.id),p,'time')
      if(action==='homework') {audit(u,'查看',s.id,'作业提交记录');return list(db.submissions.filter(a=>a.studentId===s.id),p,'submittedAt')}
      if(action==='trends') return studentTrend(s.id)
    }
    if(path==='/answers'&&method==='GET') return answerList(u,p)
    if(path==='/tower/levels'&&method==='GET') return list(Array.from({length:14},(_,i)=>({id:i+1,name:`第 ${i+1} 层`})),p)
    if(path==='/tower/unanswered'&&method==='GET') return answerList(u,{...p,source:'tower',status:'未作答'})
    if(path==='/npc/unanswered'&&method==='GET') return answerList(u,{...p,source:'npc',status:'过期未答'})
    if(path==='/npc/pushes'&&method==='GET') return list(db.pushes,{...p,weekNo:p.weekNo||p.week},'pushedAt')
    if(path==='/story'&&method==='GET') return list(db.stories.filter(w=>canClass(u,w.classId)),p,'completedAt')
    if(path==='/homework'&&method==='GET') return list(db.homework.filter(h=>h.classIds.some(c=>canClass(u,c))&&(!p.classId||h.classIds.includes(String(p.classId)))).map(h=>hwView(u,h)),{...p,classId:undefined},'openAt')
    if(path==='/homework'&&method==='POST') {
      const classIds=Array.isArray(body.classIds)?body.classIds.map(String):[]
      if(!text(body.title)||!text(body.requirement)||!classIds.length) fail(400,'请填写标题、作业要求并选择班级')
      classIds.forEach(c=>{classScope(u,c);if(!db.classes.some(x=>x.id===c)) fail(400,'班级不存在')})
      if(!validTime(body.openAt)||!validTime(body.dueAt)||new Date(String(body.dueAt))<=new Date(String(body.openAt))) fail(400,'截止时间必须晚于开放时间')
      const weekNo=Number(body.weekNo);if(!Number.isInteger(weekNo)||weekNo<1||weekNo>16)fail(400,'教学周须为1—16')
      // M2 提交类型（文本／拍照图片）、M5 发布范围（所授班级／指定学生）
      const submitTypes=Array.isArray(body.submitTypes)?body.submitTypes.filter(x=>x==='text'||x==='photo').map(String):['text']
      if(!submitTypes.length)fail(400,'请至少选择一种作业提交类型')
      const scopeMode=body.scopeMode==='students'?'students':'class'
      const studentIds=Array.isArray(body.studentIds)?body.studentIds.map(String):[]
      if(scopeMode==='students'&&!studentIds.length)fail(400,'指定学生范围时请至少选择一名学生')
      studentIds.forEach(sid=>{const s=db.students.find(s=>s.id===sid);if(!s||!classIds.includes(s.classId))fail(400,'指定学生不在所选班级范围内')})
      const h:Homework={id:id('hw'),title:text(body.title),requirement:text(body.requirement),classIds,weekNo,openAt:String(body.openAt),dueAt:String(body.dueAt),status:'草稿',createdBy:u.id,submittedCount:0,totalCount:0,submitTypes:submitTypes as Homework['submitTypes'],scopeMode,studentIds};db.homework.push(h);audit(u,'创建作业',h.id,`提交类型 ${submitTypes.join('/')} · 范围 ${scopeMode==='students'?'指定学生':'所授班级'}`);return hwView(u,h)
    }
    const hm=path.match(/^\/homework\/([^/]+)\/(publish|unpublish|due|submissions)$/)
    if(hm) {
      const h=homework(u,hm[1])
      if(hm[2]==='submissions'&&method==='GET') {audit(u,'查看',h.id,'作业提交内容');let subs=db.submissions.filter(s=>s.homeworkId===h.id&&canClass(u,s.classId));if(p.reviewStatus)subs=subs.filter(s=>s.reviewStatus===p.reviewStatus);return list(subs,p,'submittedAt')}
      if(method==='PUT') {
        canEditHomework(u,h)
        if(hm[2]==='publish') {
          if(h.status!=='草稿') fail(409,'该作业已发布，请勿重复发布')
          if(new Date(h.dueAt)<=new Date(DEMO_NOW)) fail(400,'不能发布已过截止时间的作业')
          h.status='已发布'
          // M5：指定学生范围时只为该名单生成提交记录；否则发布到所选班级全体学生
          const targets=db.students.filter(s=>h.classIds.includes(s.classId)&&(h.scopeMode!=='students'||h.studentIds.includes(s.id)))
          for(const s of targets) db.submissions.push({id:id('sub'),homeworkId:h.id,homeworkTitle:h.title,studentId:s.id,studentName:s.name,studentNo:s.studentNo,classId:s.classId,className:s.className,type:'text',content:'',imageUrls:[],submittedAt:null,status:'未提交',feedback:'',reviewStatus:'待批阅',excellent:false,grade:'',score:null,gradedBy:'',gradedAt:null,history:[]})
          audit(u,'发布作业',h.id,`范围 ${h.scopeMode==='students'?`指定 ${targets.length} 名学生`:'所授班级全体'}`)
        } else if(hm[2]==='unpublish') {
          // M7 撤回发布：仅允许撤回到草稿，且必须没有任何学生已提交，避免抹除教学记录
          if(h.status==='草稿')fail(409,'该作业尚未发布，无需撤回')
          if(db.submissions.some(s=>s.homeworkId===h.id&&s.submittedAt))fail(409,'已有学生提交，不能撤回发布；如需停止提交请调整截止时间')
          const remain=db.submissions.filter(s=>s.homeworkId!==h.id)
          db.submissions.splice(0,db.submissions.length,...remain)
          h.status='草稿';audit(u,'撤回发布',h.id,'无提交记录，作业已退回草稿')
        } else if(hm[2]==='due') {if(!validTime(body.dueAt)||new Date(String(body.dueAt))<=new Date(h.openAt)) fail(400,'截止时间须晚于开放时间');h.dueAt=String(body.dueAt);if(h.status!=='草稿')h.status=new Date(h.dueAt)>new Date(DEMO_NOW)?'已发布':'已截止';for(const s of db.submissions.filter(s=>s.homeworkId===h.id&&s.submittedAt))s.status=new Date(s.submittedAt!)>new Date(h.dueAt)?'逾期':'已提交';audit(u,'调整截止时间',h.id,h.dueAt)}
        return hwView(u,h)
      }
    }
    const subm=path.match(/^\/submissions\/([^/]+)\/(feedback|return|excellent|grade)$/)
    if(subm&&method==='PUT') {
      const s=submission(u,subm[1]);if(s.status==='未提交')fail(409,'未提交作业不能批阅、退回、评分或推荐')
      const op=subm[2],label=op==='return'?'退回重交':op==='excellent'?'更新优秀展示':op==='grade'?'评分／等级':'教师批阅'
      if(op==='excellent') {if(typeof body.excellent!=='boolean') fail(400,'优秀标记格式错误');s.excellent=body.excellent as boolean}
      else if(op==='grade') {
        // M14 给出评分／等级；M15 批改结果写入提交记录，是否改变平时分折算待学校确认
        const sc=body.score===undefined||body.score===null||body.score===''?null:Number(body.score)
        if(!text(body.grade)&&sc===null)fail(400,'请填写等级或分数')
        if(sc!==null&&(!Number.isFinite(sc)||sc<0||sc>100))fail(400,'分数须为 0—100')
        s.grade=text(body.grade)||'已评分';s.score=sc;s.gradedBy=u.name;s.gradedAt=DEMO_NOW;s.reviewStatus='已批阅'
        s.history.push({time:DEMO_NOW,action:label,note:`${s.grade}${sc!==null?' · '+sc+' 分':''}`});audit(u,'作业评分',s.id,`${s.grade}${sc!==null?' / '+sc:''}`);return s
      }
      else {if(!text(body.feedback))fail(400,'请填写反馈或退回原因');s.feedback=text(body.feedback);s.reviewStatus=op==='return'?'已退回':'已批阅';if(op==='return')s.excellent=false}
      s.history.push({time:DEMO_NOW,action:label,note:s.feedback});audit(u,'作业批阅',s.id,s.feedback);return s
    }
    if(path==='/reflections'&&method==='GET') {
      let rows=db.reflections.filter(r=>canClass(u,r.classId));if(p.scope) rows=rows.filter(r=>r.scope===p.scope)
      audit(u,'查看','感悟审核列表','仅主动申请公开内容；拒绝/下架原文不返回')
      return list(rows.map(safeReflection),p,'applyPublicAt')
    }
    const rm=path.match(/^\/reflections\/([^/]+)\/(approve|reject|recommend|recall|publish-school)$/)
    if(rm&&method==='PUT') {
      const r=db.reflections.find(r=>r.id===rm[1])||fail(404,'感悟申请不存在');classScope(u,r.classId)
      if(!text(body.opinion))fail(400,'请填写审核意见或操作原因')
      const op=rm[2], prev=r.status
      if(op==='approve') {if(prev!=='待审核')fail(409,'仅待审核申请可通过');r.status='已通过(班级)';r.scope='班级'}
      if(op==='reject') {if(prev!=='待审核'&&!(prev==='已推荐待超管审'&&u.role==='admin'))fail(409,'当前状态不能拒绝');r.status=prev==='已推荐待超管审'?'已通过(班级)':'未通过'}
      if(op==='recommend') {if(prev!=='已通过(班级)')fail(409,'请先完成班级审核');r.status='已推荐待超管审'}
      if(op==='publish-school') {admin(u);if(prev!=='已推荐待超管审')fail(409,'仅推荐队列可全校发布');r.status='已公开(全校)';r.scope='全校'}
      if(op==='recall') {if(!['已通过(班级)','已推荐待超管审','已公开(全校)'].includes(prev))fail(409,'当前内容尚未公开');if(prev==='已公开(全校)')admin(u);r.status='已下架'}
      const action:Record<string,string>={approve:'班级审核通过',reject:'审核未通过',recommend:'推荐全校',recall:'下架', 'publish-school':'全校审核通过'}
      r.audits.push({operator:u.name,role:u.role,time:DEMO_NOW,action:action[op],opinion:text(body.opinion)})
      if(r.status==='未通过'||r.status==='已下架')delete r.content
      audit(u,'感悟审核',r.id,`${action[op]}：${text(body.opinion)}`);return safeReflection(r)
    }
    if(path==='/reminders'&&method==='GET') {let rows=db.reminders.filter(r=>canClass(u,r.classId));if(p.type)rows=rows.filter(r=>r.type===p.type);if(p.handled!==undefined&&p.handled!=='')rows=rows.filter(r=>r.handled===(String(p.handled)==='true'));if(String(p.focus)==='true')rows=rows.filter(r=>r.focus);return list(rows,p,'createdAt')}
    const rem=path.match(/^\/reminders\/([^/]+)\/handled$/)
    if(rem&&method==='PUT') {const r=db.reminders.find(r=>r.id===rem[1])||fail(404,'提醒不存在');classScope(u,r.classId);if(!text(body.note))fail(400,'请填写人工复核记录');r.handled=true;r.handleNote=text(body.note);r.handledBy=u.name;r.handledAt=DEMO_NOW;if(typeof body.focus==='boolean')r.focus=body.focus;audit(u,'教学复核',r.id,r.handleNote);return r}
    const stat=path.match(/^\/stats\/student\/([^/]+)$/)
    if(stat&&method==='GET') {student(u,stat[1]);return studentTrend(stat[1])}
    const cs=path.match(/^\/stats\/class\/([^/]+)\/(completion|score-dist)$/)
    if(cs&&method==='GET') {classScope(u,cs[1]);if(!db.classes.some(c=>c.id===cs[1]))fail(404,'班级不存在');return classStat(cs[1])}
    if(path==='/stats/cross-class'&&method==='GET') {admin(u);return list(db.classes.map(c=>classStat(c.id)).sort((a,b)=>b.avgScore-a.avgScore).map((s,i)=>({...s,rank:i+1})),p)}
    if(path==='/stats/question-error-rate'&&method==='GET')return list(errors(u,p),p)
    if(path==='/reports/preview'&&method==='GET') {audit(u,'查看','报表预览',String(p.type));return report(u,p)}
    if(path==='/exports'&&method==='POST') {
      classScope(u,body.classId);if(body.studentId)student(u,String(body.studentId));if(!['xlsx','print'].includes(String(body.format)))fail(400,'不支持的导出格式')
      const params={...p,...body} as Params;const result=report(u,params)
      db.exports.unshift({id:id('export'),reportType:result.title,scope:result.scope,operator:u.name,time:DEMO_NOW,format:String(body.format)});audit(u,'导出',result.title,`${result.scope} / ${body.format}`);return result
    }
    if(path==='/export-logs'&&method==='GET') return list(db.exports.filter(r=>u.role==='admin'||r.operator===u.name),p,'time')
    if(['/audit-trails','/permission-matrix','/permission-check','/permission-checks','/data-corrections'].includes(path)) {
      admin(u)
      if(path==='/audit-trails'&&method==='GET')return list(db.audits.filter(r=>!p.action||r.action===p.action),p,'time')
      if(path==='/permission-matrix'&&method==='GET') return list<PermissionRow>([{role:'任课教师',scope:'本人所授班级',homework:'发布 / 批阅本班作业',reflection:'班级审核 / 推荐全校',export:'本班（待复核）',security:'无'},{role:'学校管理员',scope:'全部班级',homework:'查看与管理全部作业',reflection:'班级 / 全校双层审核',export:'全部班级（待复核）',security:'审计 / 核对 / 处理申请'},{role:'技术维护',scope:'不开放业务数据',homework:'无',reflection:'无',export:'无',security:'仅系统状态'}],p)
      if(path==='/permission-checks'&&method==='GET')return list(db.checks,p,'time')
      if(path==='/permission-check'&&method==='POST') {if(!text(body.note))fail(400,'请填写核对结论');const c:PermissionCheck={id:id('check'),operator:u.name,time:DEMO_NOW,note:text(body.note),status:'已核对'};db.checks.unshift(c);audit(u,'权限核对','角色权限矩阵',c.note);return c}
      if(path==='/data-corrections'&&method==='GET')return list(db.corrections,p,'time')
      if(path==='/data-corrections'&&method==='POST') {if(!['更正','删除'].includes(String(body.type))||!text(body.target)||!text(body.reason))fail(400,'请完整填写处理申请');const c:Correction={id:id('correction'),type:body.type as Correction['type'],target:text(body.target),reason:text(body.reason),operator:u.name,time:DEMO_NOW,status:'待学校核实（演示申请，未执行删除）'};db.corrections.unshift(c);audit(u,'处理申请',c.target,`${c.type}：${c.reason}`);return c}
    }
    return fail(404,`接口未实现：${method} ${path}`)
  }
  function answerList(u:User,p:Params):Page<AnswerRow> {
    let rows=db.answers.filter(a=>canClass(u,a.classId))
    if(p.source)rows=rows.filter(a=>a.question.source===p.source)
    if(p.levelNo)rows=rows.filter(a=>a.question.levelNo===Number(p.levelNo))
    if(p.weekNo)rows=rows.filter(a=>a.question.weekNo===Number(p.weekNo))
    audit(u,'查看','答题记录',p.studentId?`学生 ${p.studentId}`:'当前授权范围')
    return list(rows,{...p,weekNo:undefined},'answeredAt')
  }
  function studentTrend(sid:string):StudentTrend {
    return {studentId:sid,completionRate:enriched(db.students.find(s=>s.id===sid)!).progress,accuracy:Array.from({length:14},(_,i)=>{const rows=db.answers.filter(a=>a.studentId===sid&&a.question.source==='tower'&&a.question.levelNo===i+1&&a.correct!==null);return {name:`第${i+1}层`,value:rows.length?Math.round(rows.filter(a=>a.correct).length/rows.length*100):0}}),participation:Array.from({length:12},(_,i)=>({name:`第${i+1}周`,value:db.stories.some(w=>w.studentId===sid&&w.weekNo===i+1&&w.completed)?100:0}))}
  }
  return {handle,db,score}
}
export const mockService = createMockService()
