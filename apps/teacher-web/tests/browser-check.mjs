import { chromium } from 'playwright'
import assert from 'node:assert/strict'
import fs from 'node:fs/promises'
import path from 'node:path'
import ExcelJS from 'exceljs'
const base=process.env.TEST_BASE_URL||'http://127.0.0.1:5173'
// hash 路由：应用内页面统一走 #/，静态托管下刷新子页面不会 404
const route=p=>p==='/'?base+'/#/':base+'/#'+p
const out=path.resolve('tests/artifacts')
await fs.mkdir(out,{recursive:true})
const browser=await chromium.launch({channel:'chrome',headless:true})
const page=await browser.newPage({viewport:{width:1440,height:1000},deviceScaleFactor:1,acceptDownloads:true})
const errors=[];const checks=[]
page.on('pageerror',e=>errors.push(e.message))
page.on('console',m=>{if(m.type()==='error')errors.push(`${m.text()} (${m.location().url})`)})
const record=(name)=>checks.push({name,result:'passed'})
async function login(username){await page.getByRole('textbox',{name:'登录账号',exact:true}).fill(username);await page.getByRole('textbox',{name:'登录密码',exact:true}).fill('demo123');await page.getByRole('button',{name:'进入工作台'}).click();await page.locator('.sidebar').waitFor();await page.locator('main h1').waitFor()}
async function nav(href){await page.locator(`.sidebar a[href="#${href}"]`).click();await page.locator('main h1').waitFor();await page.locator('.el-skeleton').first().waitFor({state:'hidden'}).catch(()=>{})}
try{
  await page.goto(route("/"));await page.getByRole('heading',{name:'登录教学工作台'}).waitFor();await page.screenshot({path:path.join(out,'01-login.png'),fullPage:true,animations:'disabled'});await login('teacher')
  await page.getByRole('heading',{name:'我的授课班级'}).waitFor();assert.equal(await page.locator('.class-card').count(),2);assert.equal(await page.locator('.sidebar a[href="#/security"]').count(),0);record('教师工作台及授权班级')
  await page.screenshot({path:path.join(out,'02-dashboard.png'),fullPage:true,animations:'disabled'})
  await nav('/classes/c1/students');await page.locator('.el-table__row').first().waitFor();assert.equal(await page.locator('.el-table__row').count(),10)
  await page.getByRole('textbox',{name:'姓名或学号',exact:true}).fill('许一诺');await page.waitForFunction(()=>document.querySelectorAll('.el-table__row').length===1);record('学生组合查询')
  await page.getByRole('button',{name:'查看档案 →'}).click();await page.getByText('每一份参与，都有所记录').waitFor();assert.match(await page.locator('.score-card').innerText(),/30%/);record('学生档案和计分卡')
  await nav('/answers/tower');await page.getByRole('button',{name:'逐题详情'}).first().click();await page.locator('.question-stem').waitFor();assert.equal(await page.locator('.option').count(),4);await page.screenshot({path:path.join(out,'03-answer-detail.png'),fullPage:false,animations:'disabled'});await page.locator('.el-drawer__close-btn').click();record('十四星塔逐题抽屉')
  await nav('/answers/npc');await page.getByRole('tab',{name:'每周推送清单'}).click();await page.getByText('已过期',{exact:true}).first().waitFor();record('NPC推送窗口和过期状态')
  await nav('/story');await page.locator('.week-card').first().waitFor();assert.equal(await page.locator('.week-card').count(),16);record('16周剧情日历与签到绑定')
  await nav('/homework');await page.getByRole('button',{name:'新建作业'}).click();const dialog=page.locator('.el-dialog');await dialog.getByLabel('作业标题').fill('浏览器验收作业');await dialog.getByLabel('内容与要求').fill('记录一次教学合作，不提交私人内容。');await dialog.locator('.el-select').click();await page.getByRole('option',{name:'星河一班',exact:true}).click();await dialog.getByRole('heading',{name:'新建教学作业'}).click();await dialog.getByRole('button',{name:'保存为草稿'}).click();await page.locator('.homework-card').filter({hasText:'浏览器验收作业'}).click();await page.getByRole('button',{name:'激活发布',exact:true}).click();await page.locator('.el-message-box').getByRole('button',{name:'确定',exact:true}).click();await page.getByText('作业已激活发布',{exact:true}).waitFor();record('创建草稿并激活发布')
  await page.locator('.homework-card').filter({hasText:'绘制我的支持地图'}).click();await page.getByRole('button',{name:'查看 / 批阅'}).filter({visible:true}).first().click();await page.locator('.el-drawer textarea').fill('浏览器验收：步骤清楚，请继续实践。');await page.getByRole('button',{name:'保存批阅反馈'}).click();await page.getByText('操作已保存',{exact:true}).waitFor();await page.getByRole('button',{name:'退回重交',exact:true}).click();await page.getByText('已退回并保留提交记录',{exact:true}).waitFor();await page.locator('.el-drawer__close-btn').click();record('作业批阅退回与留痕')
  await nav('/reflections');await page.locator('.reflection-card').first().waitFor();const pending=page.locator('.reflection-card').filter({hasText:'待审核'}).first();await pending.getByRole('button').click();await page.locator('.el-drawer textarea').fill('浏览器验收：适合班级分享');await page.getByRole('button',{name:'通过并发布至班级'}).click();await page.getByRole('button',{name:'推荐给全校管理员'}).waitFor();await page.locator('.el-drawer textarea').fill('浏览器验收：推荐全校分享');await page.getByRole('button',{name:'推荐给全校管理员'}).click();await page.locator('.el-drawer').getByText('已推荐待超管审',{exact:true}).waitFor();await page.locator('.el-drawer__close-btn').click();record('教师班级审核与推荐全校')
  await nav('/stats');await page.locator('canvas').first().waitFor();await page.getByRole('tab',{name:'教学提醒与人工复核'}).click();await page.getByRole('button',{name:'人工复核',exact:true}).first().click();await page.locator('.el-drawer textarea').fill('浏览器验收：已核对学习安排');await page.getByRole('button',{name:'保存复核记录'}).click();await page.getByText('人工复核记录已保存',{exact:true}).waitFor();record('图表渲染和人工复核')
  await nav('/reports');await page.getByRole('heading',{name:'学生个人学习明细表 · 预览'}).waitFor();const downloadPromise=page.waitForEvent('download');await page.getByRole('button',{name:'导出 Excel'}).click();const download=await downloadPromise;const file=path.join(out,'export-checked.xlsx');await download.saveAs(file);const book=new ExcelJS.Workbook();await book.xlsx.readFile(file);assert.equal(book.getWorksheet('教学报表').rowCount,21);assert.equal(book.getWorksheet('教学报表').columnCount,7);record('真实Excel导出及文件内容校验')
  await page.getByRole('button',{name:'退出登录',exact:true}).click();await login('admin');await nav('/reflections');await page.getByRole('tab',{name:'全校待审队列'}).click();await page.locator('.reflection-card').first().getByRole('button').click();await page.locator('.el-drawer textarea').fill('浏览器验收：管理员通过');await page.getByRole('button',{name:'审核通过并发布全校'}).click();await page.locator('.el-drawer').getByText('已公开(全校)',{exact:true}).waitFor();await page.locator('.el-drawer__close-btn').click();record('管理员二级发布')
  await nav('/security');await page.getByRole('tab',{name:'查看与导出留痕'}).click();await page.locator('.el-table__row').first().waitFor();assert.match(await page.locator('main').innerText(),/浏览器验收/);record('跨角色保留审计记录')
  await page.getByRole('button',{name:'退出登录',exact:true}).click();await login('tech');assert.equal(await page.locator('.sidebar nav a').count(),1);await page.getByText('Mock 适配器正常（未连接真实后端）',{exact:true}).waitFor();await page.goto(route('/homework'));await page.getByText('403 · 无权访问').waitFor();record('技术维护界面隔离与路由403')
  await page.goto(route('/system'));await page.getByRole('button',{name:'退出登录',exact:true}).click();await login('teacher');await page.goto(route('/classes/c3/students'));await page.getByText('403 · 无权访问').waitFor();record('教师直接URL跨班访问被拒绝')
  await page.goto(route('/dashboard'));await page.getByRole('heading',{name:'我的授课班级'}).waitFor();await page.setViewportSize({width:1280,height:900});await page.screenshot({path:path.join(out,'04-dashboard-1280.png'),fullPage:true,animations:'disabled'});assert.ok(await page.evaluate(()=>document.documentElement.scrollWidth<=1280));record('1280宽布局无页面横向溢出')
  assert.deepEqual(errors,[])
  record('浏览器无控制台错误')
}catch(error){await page.screenshot({path:path.join(out,'failure.png'),fullPage:true,animations:'disabled'}).catch(()=>{});throw error}
finally{await fs.writeFile(path.join(out,'browser-results.json'),JSON.stringify({checks,errors},null,2));await browser.close()}
console.log(JSON.stringify({passed:checks.length,checks,errors},null,2))
