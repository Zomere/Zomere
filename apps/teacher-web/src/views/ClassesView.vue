<script setup lang="ts">
import { onMounted, reactive, ref } from 'vue'
import { ElMessage } from 'element-plus'
import { api } from '@/api/client'
import type { ClassAdminRow } from '@/types'
import PageHeader from '@/components/PageHeader.vue'

const rows = ref<ClassAdminRow[]>([])
const loading = ref(false)
const error = ref('')
async function load() {
  loading.value = true; error.value = ''
  try {
    const d = await api.get<{ list: ClassAdminRow[]; total: number }>('/admin/classes')
    rows.value = d.list
  } catch (e) { error.value = (e as Error).message }
  finally { loading.value = false }
}
onMounted(load)

const open = ref(false)
const busy = ref(false)
const form = reactive({ mode: 'create' as 'create' | 'edit', classId: '', name: '', grade: '' })
function openCreate() { Object.assign(form, { mode: 'create', classId: '', name: '', grade: '' }); open.value = true }
function openEdit(row: ClassAdminRow) { Object.assign(form, { mode: 'edit', classId: row.classId, name: row.name, grade: row.grade || '' }); open.value = true }
async function save() {
  if (!form.classId.trim() || !form.name.trim()) { ElMessage.warning('班级代码与班级名称必填'); return }
  busy.value = true
  try {
    if (form.mode === 'create') {
      await api.post('/admin/classes', { classId: form.classId.trim(), name: form.name.trim(), grade: form.grade.trim() || undefined })
      ElMessage.success('班级已创建')
    } else {
      await api.put(`/admin/classes/${encodeURIComponent(form.classId)}`, { name: form.name.trim(), grade: form.grade.trim() })
      ElMessage.success('班级已更新')
    }
    open.value = false
    await load()
  } catch (e) { ElMessage.error((e as Error).message) }
  finally { busy.value = false }
}
</script>

<template>
  <div class="stack">
    <PageHeader title="班级维护" eyebrow="管理员 / 班级目录" description="新建与维护课程班级。班级代码是名册与注册的关联键，命名规范请先与教务确认。">
      <el-button type="primary" @click="openCreate">新建班级</el-button>
    </PageHeader>
    <section class="panel class-panel">
      <el-alert v-if="error" title="班级列表加载失败" :description="error" type="error" :closable="false" show-icon><el-button link type="primary" @click="load">重新加载</el-button></el-alert>
      <el-skeleton v-else-if="loading" :rows="6" animated />
      <el-table v-else :data="rows" row-key="classId">
        <el-table-column prop="classId" label="班级代码" min-width="130" />
        <el-table-column prop="name" label="班级名称" min-width="180" />
        <el-table-column prop="grade" label="年级" min-width="100"><template #default="{ row }">{{ row.grade || '—' }}</template></el-table-column>
        <el-table-column prop="studentCount" label="已注册学生" width="110" align="center" />
        <el-table-column prop="activeCount" label="在学" width="80" align="center" />
        <el-table-column prop="teacherCount" label="任课教师" width="100" align="center" />
        <el-table-column label="操作" width="100" fixed="right"><template #default="{ row }"><el-button link type="primary" @click="openEdit(row)">编辑</el-button></template></el-table-column>
        <template #empty><el-empty description="还没有班级，先新建一个" :image-size="84"><el-button type="primary" @click="openCreate">新建班级</el-button></el-empty></template>
      </el-table>
      <p class="muted class-note">名册导入请到「班级与学生 → 名册管理」。教师授课绑定在「教师管理」中维护。</p>
    </section>

    <el-dialog v-model="open" :title="form.mode === 'create' ? '新建班级' : '编辑班级'" width="460px">
      <el-form label-width="90px">
        <el-form-item label="班级代码"><el-input v-model="form.classId" :disabled="form.mode === 'edit'" maxlength="64" placeholder="如 CS2025-01（教务规范）" /></el-form-item>
        <el-form-item label="班级名称"><el-input v-model="form.name" maxlength="128" placeholder="如 计算机2025级1班" /></el-form-item>
        <el-form-item label="年级"><el-input v-model="form.grade" maxlength="32" placeholder="如 2025（可空）" /></el-form-item>
      </el-form>
      <template #footer>
        <el-button @click="open = false">取消</el-button>
        <el-button type="primary" :loading="busy" @click="save">保存</el-button>
      </template>
    </el-dialog>
  </div>
</template>

<style scoped>
.class-panel{padding:24px}.class-note{font-size:12px;margin-top:16px}
</style>