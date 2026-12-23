<script setup lang="ts">
import { onMounted } from 'vue'
import { api } from '@/api/client'
import { useResource } from '@/composables/useResource'
import type { SystemHealth } from '@/types'
import PageHeader from '@/components/PageHeader.vue'
import PendingReviewBadge from '@/components/PendingReviewBadge.vue'
import { formatTime } from '@/utils/format'
const {data,loading,error,load}=useResource(()=>api.get<SystemHealth>('/system/health'));onMounted(load)
</script>
<template><div class="stack"><PageHeader title="系统状态" eyebrow="技术维护 / 最小权限" description="技术维护账号不开放任何学生业务数据。"><el-button @click="load">刷新状态</el-button></PageHeader><div class="notice">【A12 / K3】默认关闭业务数据浏览权限 <PendingReviewBadge/>。本地状态不代表真实后端服务健康，未连接的后端不会显示“运行正常”。</div><section class="panel panel-body"><el-alert v-if="error" :title="error" type="error"/><el-skeleton v-else-if="loading" :rows="5" animated/><el-descriptions v-else-if="data" title="前端运行信息" :column="1" border><el-descriptions-item label="环境">{{data.environment}}</el-descriptions-item><el-descriptions-item label="版本">{{data.version}}</el-descriptions-item><el-descriptions-item label="接口">{{data.api}}</el-descriptions-item><el-descriptions-item label="数据模式">{{data.dataMode}}</el-descriptions-item><el-descriptions-item label="演示时钟">{{formatTime(data.time)}}</el-descriptions-item></el-descriptions></section></div></template>
