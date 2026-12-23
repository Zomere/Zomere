<script setup lang="ts">
import { useRoute, useRouter } from 'vue-router'
import { useAuthStore } from '@/stores/auth'
const route=useRoute(),router=useRouter(),auth=useAuthStore()
</script>
<template><section class="panel panel-body"><el-result :icon="route.path==='/403'?'warning':'info'" :title="route.path==='/403'?'403 · 无权访问':'404 · 页面不存在'" :sub-title="route.path==='/403'?'当前角色无权查看此页面，未返回任何该范围的业务数据。':'请检查地址或从侧栏重新选择页面。'"><template #extra><el-button type="primary" @click="router.push(auth.home)">返回工作台</el-button></template></el-result></section></template>
