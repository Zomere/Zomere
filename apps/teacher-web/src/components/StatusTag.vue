<script setup lang="ts">
import { computed } from 'vue'
const props = defineProps<{ status: string }>()
const type = computed(() => /未通过|已退回|逾期|预警/.test(props.status) ? 'danger' : /已完成|已通过|已公开|已批阅|已提交|已处理|有效|在学/.test(props.status) ? 'success' : /待|进行中|已发布/.test(props.status) ? 'warning' : 'info')
</script>
<template><el-tag :type="type" effect="light" round size="small">{{ status }}</el-tag></template>
