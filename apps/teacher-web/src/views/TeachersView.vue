<script setup lang="ts">
import { computed, reactive, ref, watch } from 'vue'
import { ElMessage, ElMessageBox } from 'element-plus'
import { Plus, Search, Refresh } from '@element-plus/icons-vue'
import { api } from '@/api/client'
import { useDirectoryStore } from '@/stores/directory'
import { useResource } from '@/composables/useResource'
import type { Page, TeacherAccount, TeacherChangeLog } from '@/types'
import PageHeader from '@/components/PageHeader.vue'
import StatusTag from '@/components/StatusTag.vue'
import PendingReviewBadge from '@/components/PendingReviewBadge.vue'
import { formatTime } from '@/utils/format'

// 【N1-N11】管理员端教师管理：账号、班级绑定、授课范围与变更留痕全部经接口完成。
const dir = useDirectoryStore()
const tab = ref('accounts')
const filters = reactive({ keyword: '', status: '', classId: '' })
const page = ref(1)
const busy = ref(false)
const dialog = ref<'create' | 'edit' | 'classes' | 'scope' | null>(null)
const current = ref<TeacherAccount | null>(null)
const form = reactive({ name: '', staffNo: '', phone: '', email: '', classIds: [] as string[], course: '心理健康教育', weekRange: '第 1—16 周' })

const teachers = useResource(() => api.get<Page<TeacherAccount>>('/teachers', { ...filters, page: page.value, pageSize: 10 }))
const logs = useResource(() => api.get<Page<TeacherChangeLog>>('/teacher-logs', { pageSize: 100 }))

watch(() => [tab.value, ...Object.values(filters)], () => { page.value = 1; void refresh() }, { immediate: true })
watch(page, () => void teachers.load())
watch(() => tab.value, () => { if (tab.value === 'logs') void logs.load() })

async function refresh() { await Promise.all([teachers.load(), dir.load()]); if (tab.value === 'logs') await logs.load() }
const enabled = computed(() => teachers.data.value?.list.filter(t => t.status === '启用').length || 0)
const disabled = computed(() => teachers.data.value?.list.filter(t => t.status === '停用').length || 0)
const classNames = (ids: string[]) => ids.map(id => dir.classes.find(c => c.id === id)?.name || id).join('、') || '未绑定'

function resetForm() { Object.assign(form, { name: '', staffNo: '', phone: '', email: '', classIds: [], course: '心理健康教育', weekRange: '第 1—16 周' }) }
function openCreate() { resetForm(); current.value = null; dialog.value = 'create' }
function openEdit(t: TeacherAccount) { Object.assign(form, { name: t.name, staffNo: t.staffNo, phone: t.phone, email: t.email, classIds: [...t.classIds], course: t.course, weekRange: t.weekRange }); current.value = t; dialog.value = 'edit' }
function openClasses(t: TeacherAccount) { Object.assign(form, { classIds: [...t.classIds] }); current.value = t; dialog.value = 'classes' }
function openScope(t: TeacherAccount) { Object.assign(form, { classIds: [...t.classIds], course: t.course, weekRange: t.weekRange }); current.value = t; dialog.value = 'scope' }

async function saveAccount() {
  if (!form.name.trim() || !form.staffNo.trim()) { ElMessage.warning('请填写教师姓名与工号'); return }
  busy.value = true
  try {
    if (dialog.value === 'create') await api.post<TeacherAccount>('/teachers', { name: form.name, staffNo: form.staffNo, phone: form.phone, email: form.email, classIds: form.classIds, course: form.course, weekRange: form.weekRange })
    else if (current.value) await api.put<TeacherAccount>(`/teachers/${current.value.id}`, { name: form.name, staffNo: form.staffNo, phone: form.phone, email: form.email })
    dialog.value = null; await refresh(); ElMessage.success('教师账号已保存并留痕')
  } catch { /* 拦截器已提示 */ } finally { busy.value = false }
}
async function saveClasses() {
  if (!current.value) return
  busy.value = true
  try { await api.put<TeacherAccount>(`/teachers/${current.value.id}/classes`, { classIds: form.classIds }); dialog.value = null; await refresh(); ElMessage.success('班级绑定已调整并留痕') }
  catch { /* 拦截器已提示 */ } finally { busy.value = false }
}
async function saveScope() {
  if (!current.value) return
  if (!form.course.trim() || !form.weekRange.trim()) { ElMessage.warning('请填写课程与教学周范围'); return }
  busy.value = true
  try { await api.put<TeacherAccount>(`/teachers/${current.value.id}/scope`, { classIds: form.classIds, course: form.course, weekRange: form.weekRange }); dialog.value = null; await refresh(); ElMessage.success('授课范围已调整并留痕') }
  catch { /* 拦截器已提示 */ } finally { busy.value = false }
}
async function toggleStatus(t: TeacherAccount) {
  const next = t.status === '启用' ? '停用' : '启用'
  try { await ElMessageBox.confirm(`确认将「${t.name}」的账号调整为${next}？停用后该账号不再具有业务数据访问权限。`, '账号状态调整', { type: 'warning' }) } catch { return }
  busy.value = true
  try { await api.put<TeacherAccount>(`/teachers/${t.id}/status`, { status: next }); await refresh(); ElMessage.success(`账号已${next}，变更已留痕`) }
  catch { /* 拦截器已提示 */ } finally { busy.value = false }
}
async function resetPassword(t: TeacherAccount) {
  try { await ElMessageBox.confirm(`确认为「${t.name}」重置登录密码？演示环境不返回明文密码，生产环境应由学校账号系统下发。`, '重置密码', { type: 'warning' }) } catch { return }
  busy.value = true
  try { await api.put<TeacherAccount>(`/teachers/${t.id}/password`); await refresh(); ElMessage.success('密码已重置，操作已留痕') }
  catch { /* 拦截器已提示 */ } finally { busy.value = false }
}
</script>

<template>
  <div class="stack">
    <PageHeader title="教师管理" eyebrow="学校管理 / 账号与授权" description="统一维护任课教师账号、授课班级与教学周范围，每一次调整都有迹可循。">
      <el-button type="primary" :icon="Plus" @click="openCreate">新增教师</el-button>
    </PageHeader>
    <div class="notice">仅学校管理员可进入。账号启用／停用、密码重置、班级绑定与授课范围调整均写入变更记录；历史教学数据不随账号停用而删除。<PendingReviewBadge /></div>
    <div class="stat-grid">
      <div class="metric-card"><div class="label">教师账号总数</div><div class="value">{{ teachers.data.value?.total || 0 }}<small>人</small></div></div>
      <div class="metric-card"><div class="label">当前启用</div><div class="value">{{ enabled }}<small>人</small></div></div>
      <div class="metric-card"><div class="label">当前停用</div><div class="value">{{ disabled }}<small>人</small></div></div>
    </div>
    <el-tabs v-model="tab">
      <el-tab-pane label="教师账号" name="accounts" />
      <el-tab-pane label="变更记录与操作留痕" name="logs" />
    </el-tabs>

    <template v-if="tab === 'accounts'">
      <section class="panel">
        <div class="filter-bar">
          <el-input v-model="filters.keyword" :prefix-icon="Search" clearable placeholder="姓名 / 工号 / 账号" />
          <el-select v-model="filters.status" clearable placeholder="全部状态"><el-option v-for="s in ['启用', '停用']" :key="s" :label="s" :value="s" /></el-select>
          <el-select v-model="filters.classId" clearable placeholder="全部授课班级"><el-option v-for="c in dir.classes" :key="c.id" :label="c.name" :value="c.id" /></el-select>
          <el-button :icon="Refresh" @click="refresh">刷新</el-button>
          <span class="updated-at">数据最后更新时间：{{ formatTime(teachers.data.value?.updatedAt || '') }}</span>
        </div>
        <el-alert v-if="teachers.error.value" :title="teachers.error.value" type="error" :closable="false"><el-button @click="teachers.load">重试</el-button></el-alert>
        <el-table v-else :data="teachers.data.value?.list || []" v-loading="teachers.loading.value">
          <el-table-column label="教师 / 工号" min-width="150"><template #default="{ row }"><b>{{ row.name }}</b><div class="muted">{{ row.staffNo }} · {{ row.username }}</div></template></el-table-column>
          <el-table-column label="联系方式" min-width="170"><template #default="{ row }">{{ row.phone || '—' }}<div class="muted">{{ row.email || '未填写邮箱' }}</div></template></el-table-column>
          <el-table-column label="所授班级" min-width="150"><template #default="{ row }">{{ classNames(row.classIds) }}</template></el-table-column>
          <el-table-column label="授课范围" min-width="160"><template #default="{ row }">{{ row.course }}<div class="muted">{{ row.weekRange }}</div></template></el-table-column>
          <el-table-column label="账号状态" width="100"><template #default="{ row }"><StatusTag :status="row.status" /></template></el-table-column>
          <el-table-column label="更新时间" width="160"><template #default="{ row }">{{ formatTime(row.updatedAt) }}</template></el-table-column>
          <el-table-column label="操作" width="300" fixed="right"><template #default="{ row }">
            <el-button link type="primary" @click="openEdit(row)">信息维护</el-button>
            <el-button link type="primary" @click="openClasses(row)">班级绑定</el-button>
            <el-button link type="primary" @click="openScope(row)">授课范围</el-button>
            <el-button link type="primary" @click="resetPassword(row)">重置密码</el-button>
            <el-button link :type="row.status === '启用' ? 'danger' : 'success'" @click="toggleStatus(row)">{{ row.status === '启用' ? '停用' : '启用' }}</el-button>
          </template></el-table-column>
          <template #empty><el-empty description="没有符合条件的教师账号" :image-size="80" /></template>
        </el-table>
        <div class="table-footer"><span class="muted">共 {{ teachers.data.value?.total || 0 }} 个教师账号</span><el-pagination v-model:current-page="page" :total="teachers.data.value?.total || 0" :page-size="10" layout="prev,pager,next" /></div>
      </section>
    </template>

    <template v-else>
      <section class="panel">
        <div class="panel-body section-heading"><h2>教师账号变更记录</h2><el-button :icon="Refresh" @click="logs.load">刷新留痕</el-button></div>
        <el-alert v-if="logs.error.value" :title="logs.error.value" type="error" :closable="false"><el-button @click="logs.load">重试</el-button></el-alert>
        <el-table v-else :data="logs.data.value?.list || []" v-loading="logs.loading.value">
          <el-table-column prop="teacherName" label="教师" width="120" />
          <el-table-column prop="action" label="变更操作" width="140" />
          <el-table-column prop="detail" label="变更内容" min-width="300" />
          <el-table-column prop="operator" label="操作人" width="120" />
          <el-table-column label="时间" width="170"><template #default="{ row }">{{ formatTime(row.time) }}</template></el-table-column>
          <template #empty><el-empty description="暂无变更记录" :image-size="80" /></template>
        </el-table>
        <div class="table-footer"><span class="updated-at">{{ formatTime(logs.data.value?.updatedAt || '') }} · 共 {{ logs.data.value?.total || 0 }} 条</span></div>
      </section>
    </template>

    <el-dialog :model-value="dialog === 'create' || dialog === 'edit'" :title="dialog === 'create' ? '新增教师账号' : '教师基本信息维护'" width="600px" @close="dialog = null">
      <el-form label-position="top">
        <el-form-item label="教师姓名" required><el-input v-model="form.name" maxlength="30" /></el-form-item>
        <el-form-item label="工号" required><el-input v-model="form.staffNo" maxlength="30" :disabled="dialog === 'edit'" /></el-form-item>
        <el-form-item label="联系电话"><el-input v-model="form.phone" maxlength="30" /></el-form-item>
        <el-form-item label="邮箱"><el-input v-model="form.email" maxlength="80" /></el-form-item>
        <el-form-item v-if="dialog === 'create'" label="初始绑定班级"><el-select v-model="form.classIds" multiple style="width:100%"><el-option v-for="c in dir.classes" :key="c.id" :label="c.name" :value="c.id" /></el-select></el-form-item>
        <el-form-item v-if="dialog === 'create'" label="课程"><el-input v-model="form.course" /></el-form-item>
        <el-form-item v-if="dialog === 'create'" label="教学周范围"><el-input v-model="form.weekRange" placeholder="如：第 1—16 周" /></el-form-item>
      </el-form>
      <p class="muted">演示环境暂不设置初始密码，生产环境应由学校统一身份认证或账号系统下发。</p>
      <template #footer><el-button @click="dialog = null">取消</el-button><el-button type="primary" :loading="busy" @click="saveAccount">保存</el-button></template>
    </el-dialog>

    <el-dialog :model-value="dialog === 'classes'" title="教师与所授班级绑定／解绑" width="560px" @close="dialog = null">
      <p class="muted">解绑班级后，该教师将不再看到对应班级的学生数据；历史教学记录保留。</p>
      <el-select v-model="form.classIds" multiple style="width:100%;margin-top:16px"><el-option v-for="c in dir.classes" :key="c.id" :label="c.name" :value="c.id" /></el-select>
      <template #footer><el-button @click="dialog = null">取消</el-button><el-button type="primary" :loading="busy" @click="saveClasses">保存绑定</el-button></template>
    </el-dialog>

    <el-dialog :model-value="dialog === 'scope'" title="授课范围调整（班级／课程／周次）" width="560px" @close="dialog = null">
      <el-form label-position="top">
        <el-form-item label="授课班级"><el-select v-model="form.classIds" multiple style="width:100%"><el-option v-for="c in dir.classes" :key="c.id" :label="c.name" :value="c.id" /></el-select></el-form-item>
        <el-form-item label="课程" required><el-input v-model="form.course" /></el-form-item>
        <el-form-item label="教学周范围" required><el-input v-model="form.weekRange" placeholder="如：第 1—16 周 / 第 9—16 周" /></el-form-item>
      </el-form>
      <template #footer><el-button @click="dialog = null">取消</el-button><el-button type="primary" :loading="busy" @click="saveScope">保存范围</el-button></template>
    </el-dialog>
  </div>
</template>

<style scoped>
.stat-grid { grid-template-columns: repeat(3, 1fr); }
.filter-bar :deep(.el-input) { width: 210px; }
.filter-bar :deep(.el-select) { width: 170px; }
.muted { color: #94a3b8; font-size: 11px; }
</style>
