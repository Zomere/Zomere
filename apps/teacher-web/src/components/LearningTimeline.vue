<script setup lang="ts">
import { ref, watch } from 'vue'
import { api } from '@/api/client'
import { useResource } from '@/composables/useResource'
import type { Page, TimelineItem } from '@/types'
import { formatTime } from '@/utils/format'

const props = defineProps<{ studentId: string; weekNo?: number }>()
const page = ref(1)
const pageSize = ref(8)
// 【D12】【A8】时间线独立分页；切换学生/周次时丢弃过期请求结果。
const { data, loading, error, load } = useResource(() => api.get<Page<TimelineItem>>(`/students/${encodeURIComponent(props.studentId)}/timeline`, {
  weekNo: props.weekNo || undefined, page: page.value, pageSize: pageSize.value, sort: 'time',
}))
watch(() => [props.studentId, props.weekNo, pageSize.value], () => { page.value = 1 })
watch(() => [props.studentId, props.weekNo, page.value, pageSize.value], () => { void load() }, { immediate: true })
const labels: Record<TimelineItem['type'], string> = { story: '剧情', answer: '答题', homework: '作业' }
function time(value: string) { return formatTime(value) }
</script>

<template>
  <section class="panel timeline-panel">
    <div class="section-heading"><div><div class="eyebrow">学习足迹</div><h3>个人进度时间线</h3></div><span class="updated-at">数据最后更新时间：{{ time(data?.updatedAt || '') }}</span></div>
    <el-alert v-if="error" title="学习时间线加载失败" :description="error" type="error" :closable="false" show-icon><el-button link type="primary" @click="load">重新加载</el-button></el-alert>
    <el-skeleton v-else-if="loading" :rows="5" animated />
    <el-empty v-else-if="!data?.list.length" description="当前范围暂无学习记录" :image-size="72" />
    <el-timeline v-else class="learning-timeline">
      <el-timeline-item v-for="item in data.list" :key="item.id" :timestamp="time(item.time)" placement="top" color="#557fbb" hollow>
        <div class="timeline-title"><span>{{ labels[item.type] }}</span><strong>{{ item.title }}</strong></div>
        <p>{{ item.description }}</p>
      </el-timeline-item>
    </el-timeline>
    <div v-if="data && !error" class="table-footer"><span class="muted">共 {{ data.total }} 条记录</span><el-pagination v-model:current-page="page" :page-size="pageSize" :total="data.total" layout="prev, pager, next" small /></div>
  </section>
</template>

<style scoped>
.timeline-panel{padding:24px}.section-heading h3{margin:7px 0 0;font-size:17px}.learning-timeline{padding:18px 0 0 8px}.timeline-title{display:flex;gap:10px;align-items:center;color:#31445f;font-size:14px}.timeline-title span{font-size:11px;font-weight:500;color:#5275a8;border:1px solid #dce6f4;border-radius:4px;padding:2px 6px}.learning-timeline p{font-size:13px;color:#7c8798;line-height:1.7;margin:10px 0 4px}.updated-at{font-size:11px}.table-footer{margin-top:12px}
</style>
