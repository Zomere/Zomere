<script setup lang="ts">
import { computed, ref, watch } from 'vue'
import { useRoute } from 'vue-router'
import { Download, Printer, Document } from '@element-plus/icons-vue'
import { ElMessage } from 'element-plus'
import { api } from '@/api/client'
import { useDirectoryStore } from '@/stores/directory'
import { useResource } from '@/composables/useResource'
import type { ReportType, ReportData, Page, ExportLog } from '@/types'
import PageHeader from '@/components/PageHeader.vue'
import PendingReviewBadge from '@/components/PendingReviewBadge.vue'
import { downloadWorkbook, printReport } from '@/utils/export'
import { formatTime } from '@/utils/format'
const route=useRoute(),dir=useDirectoryStore(),reports=[{id:'learning',name:'个人学习明细',description:'课程进度与能力星'},{id:'answers',name:'答题完成情况',description:'两类答题完成记录'},{id:'homework',name:'作业提交清单',description:'提交与批阅状态'},{id:'scores',name:'平时分明细',description:'三项构成与总分'},{id:'reflections',name:'感悟审核记录',description:'审核流程留档'},{id:'summary',name:'班级统计汇总',description:'在学学生汇总数据'},{id:'checkins',name:'签到次数统计',description:'按签到次数统计'}] as const
const type=ref<ReportType>(reports.some(r=>r.id===route.query.type)?route.query.type as ReportType:'learning'),classId=ref(String(route.query.classId||'')),studentId=ref(''),weekNo=ref(String(route.query.weekNo||'')),page=ref(1),previewPage=ref(1),busy=ref(false)
const params=computed(()=>({
  type:type.value,
  ...(classId.value?{classId:classId.value}:{}),
  ...(type.value!=='summary'&&studentId.value?{studentId:studentId.value}:{}),
  ...(['learning','answers','homework','checkins'].includes(type.value)&&weekNo.value?{weekNo:weekNo.value}:{})
}))
// 【J1-J10】预览与导出使用同一服务端范围；文件不包含私人原文。
const report=useResource(()=>api.get<ReportData>('/reports/preview',params.value)),logs=useResource(()=>api.get<Page<ExportLog>>('/export-logs',{page:page.value,pageSize:8}))
watch(params,()=>{previewPage.value=1;void report.load()},{immediate:true});watch(page,logs.load,{immediate:true})
watch(classId,()=>{studentId.value=''})
const previewRows=computed(()=>(report.data.value?.rows||[]).slice((previewPage.value-1)*10,previewPage.value*10).map(row=>Object.fromEntries(row.map((value,i)=>[`c${i}`,value]))))
async function exportFile(format:'xlsx'|'print') {
  // Open synchronously to avoid popup blockers; close the blank window on API failure.
  const win=format==='print'?window.open('','_blank'):null
  if(format==='print'&&!win){ElMessage.warning('请允许此站点弹出打印窗口');return}
  busy.value=true
  try{const data=await api.post<ReportData>('/exports',{...params.value,format});if(format==='xlsx')await downloadWorkbook(data);else if(win)printReport(data,win);await logs.load();ElMessage.success('已生成报表并记录导出操作')}catch(e){win?.close();ElMessage.error(e instanceof Error?e.message:'导出失败')}finally{busy.value=false}
}
</script>
<template><div class="stack"><PageHeader title="报表与导出" eyebrow="教学支持 / 记录有据可循" description="按需选择授权范围，让教学记录清晰、可追溯。"/><div class="notice">文件形式：Excel / 报表打印版 <PendingReviewBadge/> · 人员范围：教师限所授班级、管理员全部班级 <PendingReviewBadge/>。不提供单题明细打印或个人成绩单打印，不自动生成定期报表。</div><div class="report-types"><button v-for="r in reports" :key="r.id" :class="['report-type',{active:type===r.id}]" @click="type=r.id"><el-icon :size="22"><Document/></el-icon><b>{{r.name}}</b><small>{{r.description}}</small><PendingReviewBadge v-if="r.id==='summary'"/></button></div><section class="panel"><div class="filter-bar"><el-select v-model="classId" clearable placeholder="全部授权班级"><el-option v-for="c in dir.classes" :key="c.id" :label="c.name" :value="c.id"/></el-select><el-select v-if="type!=='summary'" v-model="studentId" clearable filterable placeholder="全部学生"><el-option v-for="s in dir.students.filter(s=>!classId||s.classId===classId)" :key="s.id" :label="s.name+' · '+s.studentNo" :value="s.id"/></el-select><el-select v-if="['learning','answers','homework','checkins'].includes(type)" v-model="weekNo" clearable placeholder="全部周次"><el-option v-for="n in 16" :key="n" :label="`第 ${n} 周`" :value="String(n)"/></el-select><el-button type="primary" :icon="Download" :disabled="!report.data.value||report.loading.value" :loading="busy" @click="exportFile('xlsx')">导出 Excel</el-button><el-button :icon="Printer" :disabled="busy||!report.data.value||report.loading.value" @click="exportFile('print')">打印报表</el-button></div><el-alert v-if="report.error.value" :title="report.error.value" type="error"><el-button @click="report.load">重新加载</el-button></el-alert><el-skeleton v-else-if="report.loading.value" :rows="5" animated/><template v-else-if="report.data.value"><div class="panel-body section-heading"><h2>{{report.data.value.title}} · 预览</h2><span class="updated-at">{{formatTime(report.data.value.generatedAt)}}</span></div><el-table :data="previewRows"><el-table-column v-for="(col,i) in report.data.value.columns" :key="col" :prop="`c${i}`" :label="col" min-width="135" show-overflow-tooltip/></el-table><div class="table-footer"><span class="muted">{{report.data.value.scope}} · 共 {{report.data.value.rows.length}} 行</span><el-pagination v-model:current-page="previewPage" :total="report.data.value.rows.length" :page-size="10" layout="prev,pager,next"/></div></template></section><section class="panel"><div class="panel-body section-heading"><h2>导出操作记录</h2><span class="muted">记录生成行为，不代表文件已被接收或归档</span></div><el-alert v-if="logs.error.value" :title="logs.error.value" type="error"><el-button @click="logs.load">重试</el-button></el-alert><el-table v-else :data="logs.data.value?.list||[]"><el-table-column prop="reportType" label="报表"/><el-table-column prop="scope" label="范围" min-width="220"/><el-table-column prop="operator" label="操作人"/><el-table-column prop="format" label="文件形式"/><el-table-column label="导出时间" min-width="160"><template #default="{row}">{{formatTime(row.time)}}</template></el-table-column><template #empty><el-empty description="尚未导出报表" :image-size="65"/></template></el-table><div class="table-footer"><span class="muted">共 {{logs.data.value?.total||0}} 条</span><el-pagination v-model:current-page="page" :total="logs.data.value?.total||0" :page-size="8" layout="prev,pager,next"/></div></section></div></template>
<style scoped>.report-types{display:grid;grid-template-columns:repeat(auto-fit,minmax(140px,1fr));gap:13px}.report-type{padding:22px 14px;text-align:left;background:white;border:1px solid #e4ebf5;border-radius:10px;display:flex;flex-direction:column;align-items:flex-start;color:#98accb;gap:11px}.report-type.active{border-color:#96b8f3;background:#f4f8ff}.report-type b{font-size:12px;color:#597498;font-weight:500}.report-type small{font-size:9px;color:#a4b3c8}.report-type .pending-badge{font-size:8px}</style>
