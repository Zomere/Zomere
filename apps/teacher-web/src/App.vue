<script setup lang="ts">
import { onErrorCaptured } from 'vue'
import { ElMessage } from 'element-plus'
onErrorCaptured((error)=>{console.error(error);ElMessage.error('页面操作未完成，请重试或刷新。')})
</script>
<template><router-view /></template>
