<script setup lang="ts">
defineProps<{index:number;name?:string;size?:number}>()
</script>
<template><span class="avatar-badge" :class="`avatar-${(index-1)%6}`" :style="{width:`${size||36}px`,height:`${size||36}px`}" :title="'六款头像演示占位，待替换原素材'"><svg viewBox="0 0 40 40" aria-hidden="true"><path d="M10 33c0-13 20-13 20 0" fill="currentColor" opacity=".5"/><circle cx="20" cy="15" r="8" fill="currentColor"/><path :d="index%2?'M12 9L11 3l7 5M22 8l7-5-1 8':'M11 11l3-8 5 4 7-2 3 8'" fill="currentColor"/><circle cx="17" cy="15" r="1" fill="white"/><circle cx="23" cy="15" r="1" fill="white"/><path d="M18 19q2 2 4 0" stroke="white" fill="none"/></svg></span></template>
