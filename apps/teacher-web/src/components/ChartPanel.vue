<script setup lang="ts">
import { nextTick, onBeforeUnmount, onMounted, ref, watch } from 'vue'
import { init, type ECharts, type EChartsOption } from 'echarts'

// 【I14】Shared chart host; observers, animation frames and chart instances share its lifecycle.
const props = withDefaults(defineProps<{ option: EChartsOption; height?: number }>(), { height: 300 })
const host = ref<HTMLDivElement | null>(null)
let chart: ECharts | undefined
let observer: ResizeObserver | undefined
let frame = 0
let disposed = false

function render() {
  if (disposed || !host.value || !host.value.clientWidth || !host.value.clientHeight) return
  if (!chart) chart = init(host.value, undefined, { renderer: 'canvas' })
  chart.setOption({ ...props.option, aria: { enabled: true, ...props.option.aria } }, { notMerge: true })
  chart.resize()
}
function schedule() {
  cancelAnimationFrame(frame)
  frame = requestAnimationFrame(render)
}
watch(() => props.option, schedule, { deep: true })
watch(() => props.height, async () => { await nextTick(); schedule() })
onMounted(() => {
  if (typeof ResizeObserver !== 'undefined' && host.value) {
    observer = new ResizeObserver(schedule)
    observer.observe(host.value)
  }
  window.addEventListener('resize', schedule)
  schedule()
})
onBeforeUnmount(() => {
  disposed = true
  cancelAnimationFrame(frame)
  observer?.disconnect()
  window.removeEventListener('resize', schedule)
  chart?.dispose()
  chart = undefined
})
</script>

<template>
  <div ref="host" class="chart-panel" :style="{ height: `${height}px` }" role="img" aria-label="教学数据趋势图表" />
</template>

<style scoped>
.chart-panel { width: 100%; min-width: 0; overflow: hidden; }
</style>
