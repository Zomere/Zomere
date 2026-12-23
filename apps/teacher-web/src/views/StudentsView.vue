<script setup lang="ts">
import { computed, reactive, ref, watch } from 'vue'
import { useRoute, useRouter } from 'vue-router'
import { ElMessage, ElMessageBox } from 'element-plus'
import { api } from '@/api/client'
import { useDirectoryStore } from '@/stores/directory'
import { useResource } from '@/composables/useResource'
import type { Page, RosterPage, RosterStudent, Student } from '@/types'
import PageHeader from '@/components/PageHeader.vue'
import AvatarBadge from '@/components/AvatarBadge.vue'
import StatusTag from '@/components/StatusTag.vue'
import { formatTime } from '@/utils/format'

const route = useRoute()
const router = useRouter()
const directory = useDirectoryStore()
const classId = computed(() => String(route.params.id || ''))
const classroom = computed(() => directory.classes.find(item => item.id === classId.value))
const filters = reactive({ keyword: '', status: '', weekNo: '', levelNo: '', sort: 'name' })
const page = ref(1)
const pageSize = ref(10)
const tab = ref('students')
const directoryResource = useResource(async () => { await directory.load(); return true })
void directoryResource.load()
// P3【A2-A8】【H1-H3】【H6】【H10-H12】组合筛选与服务端分页，不在当前页上做伪筛选。
const { data, loading, error, load } = useResource(() => api.get<Page<Student>>(`/classes/${encodeURIComponent(classId.value)}/students`, {
  classId: classId.value, keyword: filters.keyword.trim() || undefined, status: filters.status || undefined,
  weekNo: filters.weekNo || undefined, levelNo: filters.levelNo || undefined, sort: filters.sort, page: page.value, pageSize: pageSize.value,
}))
watch(() => [classId.value, ...Object.values(filters), pageSize.value], () => { page.value = 1 })
watch(() => [classId.value, ...Object.values(filters), page.value, pageSize.value], () => { void load() }, { immediate: true })
function reset() { Object.assign(filters, { keyword: '', status: '', weekNo: '', levelNo: '', sort: 'name' }); page.value = 1 }
function changeClass(value: string) { void router.push(`/classes/${encodeURIComponent(value)}/students`) }
function time(value: string) { return formatTime(value) }

// ── 名册管理页签：导入（覆盖式，二次确认）＋单人增改删＋注册状态 ──
const roster = ref<RosterPage | null>(null)
const rosterLoading = ref(false)
const rosterError = ref('')
async function loadRoster() {
  rosterLoading.value = true; rosterError.value = ''
  try { roster.value = await api.get<RosterPage>(`/roster/${encodeURIComponent(classId.value)}`) }
  catch (e) { rosterError.value = (e as Error).message }
  finally { rosterLoading.value = false }
}
watch(() => [classId.value, tab.value], () => { if (tab.value === 'roster') void loadRoster() }, { immediate: true })

const importOpen = ref(false)
const importText = ref('')
const importRows = ref<{ studentNo: string; name: string }[]>([])
const importBusy = ref(false)
function parseRows(text: string): { studentNo: string; name: string }[] {
  const out: { studentNo: string; name: string }[] = []
  const seen = new Set<string>()
  for (const line of text.split(/\r?\n/)) {
    const parts = line.trim().split(/[,，;\t ]+/).filter(Boolean)
    if (parts.length < 2) continue
    const no = parts[0].trim(); const name = parts.slice(1).join('').trim()
    if (!no || !name || seen.has(no)) continue
    seen.add(no); out.push({ studentNo: no, name })
  }
  return out
}
watch(importText, v => { importRows.value = parseRows(v) })
async function onImportFile(file: File) {
  const lower = file.name.toLowerCase()
  if (lower.endsWith('.xlsx') || lower.endsWith('.xls')) {
    const ExcelJS = await import('exceljs')
    const wb = new ExcelJS.Workbook()
    await wb.xlsx.load(await file.arrayBuffer())
    const lines: string[] = []
    wb.eachSheet(ws => {
      ws.eachRow(row => {
        const cells = (row.values as unknown[]).slice(1).map(v => String(v ?? '').trim())
        if (cells.length >= 2 && cells[0] && cells[1]) lines.push(`${cells[0]},${cells[1]}`)
      })
    })
    importText.value = lines.join('\n')
  } else {
    importText.value = await file.text()
  }
  ElMessage.success(`已解析文件：${file.name}`)
  return false
}
async function doImport() {
  if (!importRows.value.length) { ElMessage.warning('没有解析出有效的学号+姓名行'); return }
  try {
    await ElMessageBox.confirm(
      `这是覆盖式导入：会把「${classroom.value?.name || classId.value}」全班名册替换为本次 ${importRows.value.length} 人，旧名册不保留。确认导入？`,
      '覆盖式导入确认', { confirmButtonText: '确认替换', cancelButtonText: '取消', type: 'warning' }
    )
  } catch { return }
  importBusy.value = true
  try {
    const r = await api.post<{ imported: number }>(`/roster/${encodeURIComponent(classId.value)}/import`, {
      rows: importRows.value, className: classroom.value?.name,
    })
    ElMessage.success(`已导入 ${r.imported} 人（覆盖式）`)
    importOpen.value = false; importText.value = ''
    await loadRoster(); await load()
  } catch (e) { ElMessage.error((e as Error).message) }
  finally { importBusy.value = false }
}

const editOpen = ref(false)
const editBusy = ref(false)
const editForm = reactive({ mode: 'add' as 'add' | 'edit', originalNo: '', studentNo: '', name: '' })
function openAdd() { Object.assign(editForm, { mode: 'add', originalNo: '', studentNo: '', name: '' }); editOpen.value = true }
function openEdit(row: RosterStudent) { Object.assign(editForm, { mode: 'edit', originalNo: row.studentNo, studentNo: row.studentNo, name: row.name }); editOpen.value = true }
async function doEdit() {
  if (!editForm.studentNo.trim() || !editForm.name.trim()) { ElMessage.warning('学号与姓名必填'); return }
  editBusy.value = true
  try {
    if (editForm.mode === 'add') {
      await api.post(`/roster/${encodeURIComponent(classId.value)}/students`, { studentNo: editForm.studentNo.trim(), name: editForm.name.trim() })
      ElMessage.success('已加入名册')
    } else {
      await api.put(`/roster/${encodeURIComponent(classId.value)}/students/${encodeURIComponent(editForm.originalNo)}`, { studentNo: editForm.studentNo.trim(), name: editForm.name.trim() })
      ElMessage.success('名册已更新')
    }
    editOpen.value = false
    await loadRoster(); await load()
  } catch (e) { ElMessage.error((e as Error).message) }
  finally { editBusy.value = false }
}
async function doDelete(row: RosterStudent) {
  try {
    await ElMessageBox.confirm(`从名册删除 ${row.name}（${row.studentNo}）？已注册账号不受影响，但该生将无法再凭名册注册。`, '删除名册行', { confirmButtonText: '删除', cancelButtonText: '取消', type: 'warning' })
  } catch { return }
  try {
    await api.del(`/roster/${encodeURIComponent(classId.value)}/students/${encodeURIComponent(row.studentNo)}`)
    ElMessage.success('已删除')
    await loadRoster(); await load()
  } catch (e) { ElMessage.error((e as Error).message) }
}
</script>

<template>
  <div class="stack students-view">
    <PageHeader :title="classroom?.name ? `${classroom.name} · 学生` : '班级学生'" eyebrow="班级管理 / 学生名册" description="从课程参与到学习进度，了解每一位学生的学习历程。">
      <el-button @click="router.push('/dashboard')">返回工作台</el-button>
    </PageHeader>
    <el-alert v-if="directoryResource.error.value" type="error" :closable="false" title="班级目录加载失败" :description="directoryResource.error.value"><el-button link type="primary" @click="directoryResource.load">重试目录</el-button></el-alert>
    <section class="panel roster-panel">
      <div class="roster-heading"><div class="inline"><span class="chapter-label">{{ tab === 'roster' ? '名册管理' : '学生名册' }}</span><span class="muted">{{ classroom?.grade || '课程班级' }} · {{ classroom?.teacherName || '任课教师' }}</span></div><span class="updated-at">数据最后更新时间：{{ time(data?.updatedAt || '') }}</span></div>
      <div class="filter-bar">
        <el-select :model-value="classId" aria-label="班级" placeholder="选择班级" @change="changeClass"><el-option v-for="item in directory.classes" :key="item.id" :label="item.name" :value="item.id" /></el-select>
        <el-tabs v-model="tab" class="view-tabs">
          <el-tab-pane label="学生名单" name="students" />
          <el-tab-pane label="名册管理" name="roster" />
        </el-tabs>
      </div>

      <template v-if="tab === 'students'">
        <div class="filter-bar">
          <el-input v-model="filters.keyword" aria-label="姓名或学号" placeholder="搜索姓名 / 学号" clearable />
          <el-select v-model="filters.status" aria-label="学生状态" placeholder="全部状态" clearable><el-option v-for="status in ['在学', '已退出', '未注册', '已完成', '未完成']" :key="status" :label="status" :value="status" /></el-select>
          <el-select v-model="filters.weekNo" aria-label="当前周次" placeholder="全部周次" clearable><el-option v-for="week in 16" :key="week" :label="`第 ${week} 周`" :value="String(week)" /></el-select>
          <el-select v-model="filters.levelNo" aria-label="当前关卡" placeholder="全部关卡" clearable><el-option v-for="level in 14" :key="level" :label="`第 ${level} 关`" :value="String(level)" /></el-select>
          <el-select v-model="filters.sort" aria-label="排序"><el-option label="按姓名排序" value="name" /><el-option label="按完成度排序" value="progress" /><el-option label="按更新时间排序" value="time" /></el-select>
          <el-button @click="reset">重置</el-button>
        </div>
        <el-alert v-if="error" title="学生列表加载失败" :description="error" type="error" :closable="false" show-icon><el-button link type="primary" @click="load">重新加载</el-button></el-alert>
        <el-skeleton v-else-if="loading" :rows="8" animated class="list-skeleton" />
        <el-table v-else :data="data?.list || []" row-key="studentNo" class="student-table">
          <el-table-column label="学生 / 学号" min-width="170"><template #default="{ row }"><div class="student-name"><AvatarBadge :index="row.avatarIndex" :name="row.name" :size="38" /><div><el-button v-if="row.registered" link type="primary" @click="router.push(`/students/${row.id}`)">{{ row.name }}</el-button><strong v-else>{{ row.name }}</strong><small>{{ row.studentNo }}</small></div></div></template></el-table-column>
          <el-table-column prop="className" label="所属班级" min-width="116" />
          <el-table-column label="注册状态" width="100"><template #default="{ row }"><StatusTag :status="row.registered ? '已注册' : '未注册'" /></template></el-table-column>
          <el-table-column prop="heroName" label="勇者昵称" min-width="120" />
          <el-table-column label="当前进度位置" min-width="175"><template #default="{ row }"><div class="position">第 {{ row.currentWeek }} 周 · 第 {{ row.currentLevel }} 关<small>{{ row.chapter }}</small></div></template></el-table-column>
          <el-table-column label="学习进度" min-width="165"><template #default="{ row }"><el-progress :percentage="Math.round(row.progress)" :stroke-width="5" color="#6089c5" /></template></el-table-column>
          <el-table-column label="平时分" width="92" align="center"><template #default="{ row }"><strong class="score-number">{{ row.totalScore.toFixed(1) }}</strong></template></el-table-column>
          <el-table-column label="在学状态" width="105"><template #default="{ row }"><StatusTag :status="row.status" /></template></el-table-column>
          <el-table-column label="操作" width="112" fixed="right"><template #default="{ row }"><el-button v-if="row.registered" link type="primary" @click="router.push(`/students/${row.id}`)">查看档案 →</el-button><span v-else class="muted">待学生注册</span></template></el-table-column>
          <template #empty><el-empty description="没有符合当前条件的学生" :image-size="84"><el-button @click="reset">清空筛选</el-button></el-empty></template>
        </el-table>
        <div class="table-footer"><span class="muted">共 {{ data?.total || 0 }} 名学生（含名册未注册）</span><el-pagination v-model:current-page="page" v-model:page-size="pageSize" :total="data?.total || 0" :page-sizes="[10, 20, 50]" layout="sizes, prev, pager, next, jumper" /></div>
      </template>

      <template v-else>
        <div class="filter-bar">
          <el-button type="primary" @click="importOpen = true">导入名册（粘贴 / Excel）</el-button>
          <el-button @click="openAdd">单人新增</el-button>
          <el-button @click="loadRoster">刷新</el-button>
          <span class="muted">共 {{ roster?.total || 0 }} 人 · 已注册 {{ roster?.registeredCount || 0 }} 人</span>
        </div>
        <el-alert type="warning" :closable="false" title="导入为覆盖式替换：会清空本班旧名册后写入新名单，导入前请确认条数。" class="roster-warn" />
        <el-alert v-if="rosterError" title="名册加载失败" :description="rosterError" type="error" :closable="false" show-icon><el-button link type="primary" @click="loadRoster">重新加载</el-button></el-alert>
        <el-skeleton v-else-if="rosterLoading" :rows="6" animated class="list-skeleton" />
        <el-table v-else :data="roster?.list || []" row-key="studentNo" class="student-table">
          <el-table-column prop="studentNo" label="学号" min-width="120" />
          <el-table-column prop="name" label="姓名" min-width="120" />
          <el-table-column label="注册状态" width="110"><template #default="{ row }"><StatusTag :status="row.status" /></template></el-table-column>
          <el-table-column label="导入时间" min-width="160"><template #default="{ row }">{{ time(row.importedAt) }}</template></el-table-column>
          <el-table-column label="操作" width="150" fixed="right"><template #default="{ row }"><el-button link type="primary" @click="openEdit(row)">编辑</el-button><el-button link type="danger" @click="doDelete(row)">删除</el-button></template></el-table-column>
          <template #empty><el-empty description="本班还没有名册，先导入或单人新增" :image-size="84"><el-button type="primary" @click="importOpen = true">导入名册</el-button></el-empty></template>
        </el-table>
      </template>
    </section>
    <div class="roster-note">仅展示您有权限查看的班级。学习数据用于课程教学与过程记录。名册是注册白名单：导入后学生仍需自行注册才产生账号。</div>

    <el-dialog v-model="importOpen" title="导入班级名册（覆盖式）" width="620px">
      <el-alert type="warning" :closable="false" title="覆盖式导入：确认后本班旧名册将被整体替换。" class="roster-warn" />
      <p class="muted import-tip">每行一条：学号,姓名（逗号 / 空格 / Tab 分隔均可）；或选择 Excel / CSV 文件自动解析（取前两列）。</p>
      <el-input v-model="importText" type="textarea" :rows="8" placeholder="2025001,样例学生&#10;2025002,样例学生二" />
      <div class="import-file">
        <el-upload :auto-upload="false" :show-file-list="false" accept=".xlsx,.xls,.csv,.txt" :on-change="(f: any) => onImportFile(f.raw)">
          <el-button>选择 Excel / CSV 文件</el-button>
        </el-upload>
        <span class="muted">解析结果：{{ importRows.length }} 人</span>
      </div>
      <el-table v-if="importRows.length" :data="importRows.slice(0, 8)" size="small" max-height="220">
        <el-table-column prop="studentNo" label="学号" /><el-table-column prop="name" label="姓名" />
      </el-table>
      <p v-if="importRows.length > 8" class="muted">仅预览前 8 行，共 {{ importRows.length }} 行。</p>
      <template #footer>
        <el-button @click="importOpen = false">取消</el-button>
        <el-button type="primary" :loading="importBusy" :disabled="!importRows.length" @click="doImport">确认覆盖导入 {{ importRows.length }} 人</el-button>
      </template>
    </el-dialog>

    <el-dialog v-model="editOpen" :title="editForm.mode === 'add' ? '名册单人新增' : '名册单人修改'" width="440px">
      <el-form label-width="70px">
        <el-form-item label="学号"><el-input v-model="editForm.studentNo" maxlength="32" placeholder="如 2025001" /></el-form-item>
        <el-form-item label="姓名"><el-input v-model="editForm.name" maxlength="32" placeholder="真实姓名" /></el-form-item>
      </el-form>
      <template #footer>
        <el-button @click="editOpen = false">取消</el-button>
        <el-button type="primary" :loading="editBusy" @click="doEdit">保存</el-button>
      </template>
    </el-dialog>
  </div>
</template>

<style scoped>
.roster-panel{padding:24px}.roster-heading{display:flex;align-items:center;justify-content:space-between;gap:18px;margin-bottom:22px}.chapter-label{font-size:14px;font-weight:600;color:#294467;padding-left:10px;border-left:3px solid #537fbe}.roster-heading .muted{font-size:12px}.filter-bar{gap:10px;margin-bottom:18px;flex-wrap:wrap;display:flex;align-items:center}.filter-bar :deep(.el-select){width:148px}.filter-bar :deep(.el-input){width:178px}.filter-bar :deep(.el-select .el-input){width:100%}.view-tabs{margin-left:6px}.view-tabs :deep(.el-tabs__header){margin:0}.view-tabs :deep(.el-tabs__nav-wrap::after){height:1px}.student-name{display:flex;align-items:center;gap:12px}.student-name small,.position small{display:block;color:#8a95a6;font-size:12px;margin-top:3px}.student-name :deep(.el-button){font-weight:600}.score-number{font-size:17px;color:#345782;font-weight:600}.position{font-size:13px;color:#40536d}.list-skeleton{padding:22px 0}.student-table :deep(.el-table__cell){padding:16px 0}.roster-note{font-size:12px;color:#8490a1;padding:0 4px}.table-footer{margin-top:24px}.roster-warn{margin-bottom:14px}.import-tip{font-size:12px;margin:0 0 10px}.import-file{display:flex;align-items:center;gap:14px;margin:12px 0}
</style>