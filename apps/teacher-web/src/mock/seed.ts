import type { User, ClassRoom, Student, Question, AnswerRow, StoryProgress, Homework, Submission, Reflection, Reminder, AuditTrail, ExportLog, Correction, PermissionCheck, NpcPush, TeacherAccount, TeacherChangeLog } from '@/types'

// Deterministic teaching-only fixtures. This clock makes expired windows reproducible.
export const DEMO_NOW = '2026-11-23T10:30:00+08:00'
export const COURSE_WEEKS = 16
export const CURRENT_WEEK = 12
export const weekDate = (week: number, days = 0, hour = 9) => new Date(Date.UTC(2026, 8, 7 + (week - 1) * 7 + days, hour - 8)).toISOString()
export const users: User[] = [
  { id: 'u-teacher', name: '林知夏', username: 'teacher', role: 'teacher', classIds: ['c1', 'c2'] },
  { id: 'u-admin', name: '陈予安', username: 'admin', role: 'admin', classIds: ['c1', 'c2', 'c3'] },
  { id: 'u-tech', name: '技术维护', username: 'tech', role: 'tech', classIds: [] }
]
export interface Database { classes: ClassRoom[]; students: Student[]; questions: Question[]; answers: AnswerRow[]; pushes: NpcPush[]; stories: StoryProgress[]; homework: Homework[]; submissions: Submission[]; reflections: Reflection[]; reminders: Reminder[]; audits: AuditTrail[]; exports: ExportLog[]; corrections: Correction[]; checks: PermissionCheck[]; teachers: TeacherAccount[]; teacherLogs: TeacherChangeLog[] }
export function createSeed(): Database {
  const classes: ClassRoom[] = ['星河一班', '星河二班', '青禾一班'].map((name, i) => ({id: `c${i+1}`, name, grade: i < 2 ? '2026 级' : '2025 级', teacherName: i < 2 ? '林知夏' : '陈予安', studentCount: 10, activeCount: 9, completionRate: 0, updatedAt: DEMO_NOW}))
  const names = ['许一诺','周予辰','林沐晴','陈星野','沈知行','陆清禾','宋以宁','顾子衿','江望舒','苏景初','方念安','叶书言','夏晚棠','温可欣','许嘉树','周时雨','杜云舒','唐映秋','孟远航','江亦辰','林星澜','赵文熙','陈念之','李清越','王思齐','张以恒','刘安然','何乐知','徐南乔','丁语桐']
  const heroes = ['寻光者','云间信使','拾星人','风的旅人','森林守望','晨曦骑士']
  const students: Student[] = names.map((name, i) => ({id:`s${i+1}`,name,studentNo:`2026${String(Math.floor(i/10)+1)}${String(i%10+1).padStart(3,'0')}`,classId:classes[Math.floor(i/10)].id,className:classes[Math.floor(i/10)].name,heroName:`${heroes[i%6]}·${i+1}`,avatarIndex:i%6+1,status:i%10===9?'已退出':'在学',currentWeek:Math.min(12,7+i%6),currentLevel:Math.min(14,5+i%9),chapter:'第三章 · 学会与自己相处',progress:0,totalScore:0,stars:0,updatedAt:DEMO_NOW}))
  const topics = ['认识自我','情绪识别','倾听与表达','压力应对','边界与尊重','合作与支持','挫折与成长']
  const questions: Question[] = []
  const prompts = [
    {stem:'面对一项暂时没有完成的任务，哪一种做法更有助于继续前进？',options:['把任务拆成更小的一步','完全放弃任务','用他人的进度否定自己','不再尝试沟通'],answerIndex:0,analysis:'把目标拆解成可以行动的小步骤，有助于保持方向并逐步积累经验。'},
    {stem:'同伴正在讲述自己的困扰，你可以如何回应？',options:['立即打断并给出结论','先耐心倾听，再询问对方需要什么帮助','把对方的话转发给其他人','要求对方马上忘掉这件事'],answerIndex:1,analysis:'倾听和尊重是支持的起点。先确认对方想被倾听还是希望获得建议。'},
    {stem:'当学习节奏让你感到紧张，以下哪一种方式更合适？',options:['拒绝所有休息','忽略自己的需要','安排短暂休息并寻求合适的支持','与同伴比较谁更疲惫'],answerIndex:2,analysis:'适当休息、合理安排任务和求助，可以帮助恢复学习节奏。'}
  ]
  for(let level=1;level<=14;level++) for(let j=0;j<3;j++) questions.push({id:`t${level}-${j+1}`,source:'tower',levelNo:level,weekNo:level,knowledgePoint:topics[(level-1)%topics.length],...prompts[j],version:'v1.2',updatedAt:weekDate(1),node:`第 ${level} 层 · 能力探索`})
  const pushes: NpcPush[] = []
  for(let week=5;week<=12;week++) for(let j=0;j<2;j++) {
    const q: Question = {id:`n${week}-${j+1}`,source:'npc',levelNo:week,weekNo:week,knowledgePoint:topics[(week-1)%7],...prompts[j],stem:`小镇向导的提问：${prompts[j].stem}`,version:'v1.0',updatedAt:weekDate(week),node:`第 ${week} 周 · ${j?'向导的来信':'小镇的相遇'}`}
    questions.push(q)
    const windowWeeks = week===10?3:2
    const expireAt=weekDate(week+windowWeeks)
    pushes.push({id:`push-${q.id}`,question:q,weekNo:week,pushedAt:weekDate(week),expireAt,windowWeeks,status:new Date(expireAt)<=new Date(DEMO_NOW)?'已过期':'有效'})
  }
  const answers: AnswerRow[] = []
  for(const [i,s] of students.entries()) for(const [j,q] of questions.entries()) {
    const push = pushes.find(p=>p.question.id===q.id)
    const answered = q.source==='tower' ? q.levelNo<=s.currentLevel && (i+j)%9!==0 : q.weekNo<=s.currentWeek && (i+j)%4!==0
    const correct=answered?(i+j)%4!==0:null
    // Weeks 10–12 overlap here: concentrated completion is a review cue, not an expired retry.
    const concentrated=q.source==='npc' && i%6===5 && q.weekNo>=10 && q.weekNo<=12
    const answeredAt=answered ? (concentrated?weekDate(12,0,10):weekDate(q.weekNo,(i+j)%3+1,10)) : null
    // Exclude answers after the demonstration clock or outside the push window.
    const valid=answered && new Date(answeredAt!)<=new Date(DEMO_NOW) && (!push || (new Date(answeredAt!)>=new Date(push.pushedAt) && new Date(answeredAt!)<new Date(push.expireAt)))
    answers.push({id:`a-${s.id}-${q.id}`,studentId:s.id,studentName:s.name,studentNo:s.studentNo,classId:s.classId,className:s.className,question:q,selectedIndex:valid?(correct?q.answerIndex:(q.answerIndex+1)%4):null,correct:valid?correct:null,answeredAt:valid?answeredAt:null,durationSec:valid?18+(i+j)%70:null,status:valid?'已完成':push?.status==='已过期'?'过期未答':'未作答',pushedAt:push?.pushedAt,expireAt:push?.expireAt,windowWeeks:push?.windowWeeks,suddenFlag:valid&&concentrated,earnedStars:valid&&correct?1:0})
  }
  const stories: StoryProgress[] = []
  const titles=['启程 · 初见栖光','我的勇者名片','认识情绪的天气','倾听森林的声音','给压力一个出口','边界的形状','与同伴一起前行','不完美也能发光','做自己的支持者','寻找适合的节奏','用心说一句话','把成长装进行囊','一次新的尝试','照见自己的变化','和过去的自己对话','带着光继续前行']
  for(const [i,s] of students.entries()) for(let w=1;w<=16;w++) {
    const completed=w<Math.min(s.currentWeek,12) && !((i+w)%11===0)
    const suddenFlag=completed&&i%7===0&&w>=6&&w<=8
    stories.push({id:`wp-${s.id}-${w}`,studentId:s.id,studentName:s.name,classId:s.classId,weekNo:w,title:titles[w-1],openAt:weekDate(w),unlockAt:weekDate(w),completed,completedAt:completed?(suddenFlag?weekDate(11,4,10):weekDate(w,2,11)):null,status:completed?'已完成':w>12?'未开放':w===s.currentWeek?'进行中':'未开始',chapter:`第 ${Math.ceil(w/4)} 章 · ${titles[w-1]}`,stoppedAt:!completed&&w===s.currentWeek?weekDate(w,0,10):null,suddenFlag})
  }
  const homework: Homework[] = [
    {id:'hw1',title:'记录一次认真倾听',requirement:'回顾一次与同伴的合作。用文字描述你采用的倾听方式与学习收获，请勿提交私人日记或他人隐私。',classIds:['c1','c2','c3'],weekNo:6,openAt:weekDate(6),dueAt:weekDate(8),status:'已截止',createdBy:'u-teacher',submittedCount:0,totalCount:30,submitTypes:['text'],scopeMode:'class',studentIds:[]},
    {id:'hw2',title:'绘制我的支持地图',requirement:'用文字或照片展示一张学习支持地图，标记可以获取学习帮助的渠道。使用虚构名称，不含私人联系方式。',classIds:['c1','c2'],weekNo:10,openAt:weekDate(10),dueAt:weekDate(13),status:'已发布',createdBy:'u-teacher',submittedCount:0,totalCount:20,submitTypes:['text','photo'],scopeMode:'class',studentIds:[]},
    {id:'hw3',title:'一次小小的勇敢行动',requirement:'分享一次尝试新学习方法的行动及收获，支持文本或图片。',classIds:['c1','c2','c3'],weekNo:11,openAt:weekDate(11),dueAt:weekDate(14),status:'已发布',createdBy:'u-admin',submittedCount:0,totalCount:30,submitTypes:['text','photo'],scopeMode:'class',studentIds:[]},
    {id:'hw4',title:'写给未来自己的学习计划',requirement:'制定一份可以一步步执行的学习计划，并列出需要的帮助。',classIds:['c1','c2'],weekNo:13,openAt:weekDate(13),dueAt:weekDate(15),status:'草稿',createdBy:'u-teacher',submittedCount:0,totalCount:20,submitTypes:['text','photo'],scopeMode:'students',studentIds:['s1','s2','s3','s11','s12']}
  ]
  const submissions: Submission[] = []
  for(const [hIndex,h] of homework.entries()) for(const [i,s] of students.entries()) {
    if(!h.classIds.includes(s.classId)||h.status==='草稿') continue
    const missing=(i+hIndex)%4===0
    const submittedAt=missing?null:weekDate(h.weekNo,(i%6)+1,14)
    const isLate=h.id==='hw1'&&i%7===0&&!missing
    const time=isLate?weekDate(9):submittedAt
    const returned=!missing&&i%8===0
    submissions.push({id:`sub-${h.id}-${s.id}`,homeworkId:h.id,homeworkTitle:h.title,studentId:s.id,studentName:s.name,studentNo:s.studentNo,classId:s.classId,className:s.className,type:i%3===0?'photo':'text',content:missing?'':'在这次合作任务中，我先请同伴说完自己的想法，再用自己的话确认理解。我们一起把任务分成三个步骤，最后按计划完成。这让我学到了耐心倾听的重要性。',imageUrls:!missing&&i%3===0?['/homework-sample.svg']:[],submittedAt:time,status:missing?'未提交':isLate?'逾期':'已提交',feedback:missing?'':returned?'请补充一个具体的学习步骤后再提交。':i%3===1?'过程描述很清晰，建议继续记录实践后的收获。':'',reviewStatus:returned?'已退回':!missing&&i%3===1?'已批阅':'待批阅',excellent:!missing&&i%5===0,grade:returned?'待重交':!missing&&i%3===1?'良好':'',score:!missing&&i%3===1?85:null,gradedBy:!missing&&i%3===1?'林知夏':'',gradedAt:!missing&&i%3===1?weekDate(h.weekNo,6,16):null,history:missing?[]:[{time:time!,action:'学生提交',note:'通过行动工坊提交教学作业'},...(returned?[{time:weekDate(h.weekNo+1),action:'退回重交',note:'请补充具体步骤'}]:[]),...(!returned&&i%6===1?[{time:weekDate(h.weekNo,6,16),action:'再次提交',note:'补充了学习步骤，保留历史版本记录'}]:[])]})
  }
  const reflectionStatuses: Reflection['status'][]=['待审核','已通过(班级)','未通过','已推荐待超管审','已公开(全校)']
  const texts=['原来，认真听完一句话，也是一种对同伴的支持。今天小组合作时我试着多等了一会儿，听见了不一样的想法。','我把很大的学习目标拆成了三个小步骤。每完成一步，都感觉又向前走了一点。慢一点也没有关系。','向别人寻求帮助并不代表不够努力。我们一起讨论，往往比一个人纠结更容易找到新的方法。','每个人都有自己的节奏。我想把注意力放回今天能够做到的一件小事上，积累属于自己的进步。']
  const reflections: Reflection[] = Array.from({length:20},(_,i)=>{
    const s=students[i%30], status=reflectionStatuses[i%5]
    return {id:`r${i+1}`,studentId:s.id,studentName:s.name,classId:s.classId,className:s.className,title:['倾听，让距离更近','小小一步，也在成长','让支持发生','找到自己的节奏'][i%4],content:status==='未通过'?undefined:texts[i%4],applyPublicAt:weekDate(11,i%6,9+i%6),likes:status==='已公开(全校)'||status==='已通过(班级)'?8+i*3:0,status,scope:status==='已公开(全校)'?'全校':'班级',notice:'我了解：经教师审核后内容可展示于本班；经推荐并由学校管理员审核后可展示于全校。公开内容可被点赞，不开放评论。',audits:status==='待审核'?[]:[{operator:'林知夏',role:'teacher',time:weekDate(11,i%6,15),action:status==='未通过'?'未通过':'班级审核通过',opinion:status==='未通过'?'请移除非教学相关信息后重新申请。':'内容适合课堂分享。'},...(status==='已推荐待超管审'||status==='已公开(全校)'?[{operator:'林知夏',role:'teacher' as const,time:weekDate(12,0,9),action:'推荐全校',opinion:'有积极的学习参考价值。'}]:[]),...(status==='已公开(全校)'?[{operator:'陈予安',role:'admin' as const,time:weekDate(12,0,10),action:'全校审核通过',opinion:'同意全校展示。'}]:[])]}
  })
  const reminderTypes: Reminder['type'][]=['连续未完成','长期未参与','知识点反复错','作业逾期','突击预警']
  const reminders: Reminder[] = Array.from({length:15},(_,i)=>{
    const s=students[i%5===4?0:i],type=reminderTypes[i%5]
    const reasons: Record<Reminder['type'],string> = {'连续未完成':'最近连续两个教学周尚未完成剧情，建议核对学习安排。','长期未参与':'演示规则：最近 14 天未记录课程参与，请人工确认实际情况。','知识点反复错':'同一知识点下不同题目出现错误，请结合题目讲评；不是同一道题重答。','作业逾期':'「记录一次认真倾听」截止后仍未提交，请核对提交记录。','突击预警':'第 6—8 周剧情在同一天完成，请人工复核学习节奏；不据此自动扣分。'}
    return {id:`rem${i+1}`,type,studentId:s.id,studentName:s.name,classId:s.classId,className:s.className,reason:reasons[type],createdAt:weekDate(12,0,9),handled:i%6===0,handleNote:i%6===0?'已核对课程安排，下周继续跟进。':'',handledBy:i%6===0?'林知夏':'',handledAt:i%6===0?DEMO_NOW:null,focus:i%4===0}
  })
  // N 类：管理员端教师管理种子（仅演示，生产由学校账号体系维护）
  const teachers: TeacherAccount[] = [
    {id:'t-001',name:'林知夏',staffNo:'T2026001',username:'teacher',phone:'138****0001',email:'linzhixia@qiguang.edu',status:'启用',classIds:['c1','c2'],course:'心理健康教育',weekRange:'第 1—16 周',createdAt:weekDate(1),updatedAt:DEMO_NOW,createdBy:'陈予安',lastResetAt:null},
    {id:'t-002',name:'沈砚秋',staffNo:'T2026002',username:'shenyq',phone:'138****0002',email:'shenyq@qiguang.edu',status:'启用',classIds:['c3'],course:'心理健康教育',weekRange:'第 1—16 周',createdAt:weekDate(1),updatedAt:weekDate(10),createdBy:'陈予安',lastResetAt:null},
    {id:'t-003',name:'周明远',staffNo:'T2026003',username:'zhoumy',phone:'138****0003',email:'zhoumy@qiguang.edu',status:'停用',classIds:[],course:'心理健康教育',weekRange:'第 1—8 周',createdAt:weekDate(2),updatedAt:weekDate(9),createdBy:'陈予安',lastResetAt:null},
    {id:'t-004',name:'苏晚宁',staffNo:'T2026004',username:'suwn',phone:'138****0004',email:'suwn@qiguang.edu',status:'启用',classIds:['c2'],course:'心理健康教育',weekRange:'第 9—16 周',createdAt:weekDate(8),updatedAt:DEMO_NOW,createdBy:'陈予安',lastResetAt:weekDate(9)}
  ]
  const teacherLogs: TeacherChangeLog[] = [
    {id:'tlog-1',teacherId:'t-001',teacherName:'林知夏',action:'创建账号',detail:'绑定班级：星河一班、星河二班；授课范围第 1—16 周',operator:'陈予安',time:weekDate(1)},
    {id:'tlog-2',teacherId:'t-003',teacherName:'周明远',action:'停用账号',detail:'调课后收回授课权限，历史数据保留',operator:'陈予安',time:weekDate(9)},
    {id:'tlog-3',teacherId:'t-004',teacherName:'苏晚宁',action:'重置密码',detail:'教师遗忘密码，按流程重置',operator:'陈予安',time:weekDate(9)}
  ]
  return {classes,students,questions,answers,pushes,stories,homework,submissions,reflections,reminders,teachers,teacherLogs,audits:[{id:'audit-seed',action:'查看',operator:'林知夏',target:'s1',time:weekDate(12),note:'学生个人档案（演示记录）'}],exports:[],corrections:[],checks:[{id:'check-seed',operator:'陈予安',time:weekDate(11),note:'演示账号范围已核对：教师限所授班级、技术维护不开放业务数据。',status:'已核对'}]}
}
