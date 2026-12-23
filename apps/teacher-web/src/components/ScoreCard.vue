<script setup lang="ts">
import { computed } from 'vue'
import type { ScoreRecord } from '@/types'
import PendingReviewBadge from '@/components/PendingReviewBadge.vue'

const props = defineProps<{ score: ScoreRecord }>()
// 【E1-E7】【R1-R2】三项已经归一化至 0–100；仅展示加权贡献，总分以接口为准。
const parts = computed(() => [
  { label: '能力之星', value: props.score.starScore, weight: props.score.weights.star, detail: `计分基数 ${props.score.towerStars} / ${props.score.towerMaxStars} 颗 · 累计 ${props.score.stars} 颗` },
  { label: '当周剧情完成', value: props.score.storyScore, weight: props.score.weights.story, detail: `${props.score.completedWeeks} / ${props.score.totalWeeks} 周已完成` },
  { label: '作业提交', value: props.score.homeworkScore, weight: props.score.weights.homework, detail: `${props.score.submittedCount} / ${props.score.homeworkCount} 次已提交` },
])
</script>

<template>
  <section class="panel score-card" aria-label="平时分构成">
    <div class="score-heading">
      <div><div class="eyebrow">学习过程 · 平时分</div><h2>每一份参与，都有所记录</h2></div>
      <PendingReviewBadge />
    </div>
    <div class="score-layout">
      <div class="total"><span class="muted">平时分总分</span><div><strong>{{ score.total.toFixed(1) }}</strong><span> / 100</span></div><small>与学生端统一计分口径</small></div>
      <div class="parts">
        <div v-for="part in parts" :key="part.label" class="part">
          <div class="part-title"><strong>{{ part.label }}</strong><span>权重 {{ Math.round(part.weight * 100) }}%</span></div>
          <div class="part-value">{{ part.value.toFixed(1) }}<small> / 100</small></div>
          <el-progress :percentage="Math.round(part.value)" :show-text="false" :stroke-width="5" color="#4777c9" />
          <div class="part-caption"><span>{{ part.detail }}</span><strong>贡献 {{ (part.value * part.weight).toFixed(1) }} 分</strong></div>
        </div>
      </div>
    </div>
    <div class="score-note"><p>按本次确认口径 334：剧情 4、其他 3，即能力星 30% / 剧情 40% / 作业 30%；各项先折算为百分制再加权。</p><p>NPC 答题不计入平时分，星数分仅按十四星塔能力星折算（{{ score.towerStars }} / {{ score.towerMaxStars }} 颗）。剧情完成每次计一次签到，当前累计 {{ score.checkinCount }} 次。{{ score.note }}</p></div>
  </section>
</template>

<style scoped>
.score-card{padding:28px}.score-heading,.part-title,.part-caption{display:flex;justify-content:space-between;gap:16px;align-items:center}.score-heading h2{font-size:19px;margin:8px 0 0;color:#203249}.score-layout{display:flex;gap:32px;margin:32px 0}.total{flex:0 0 170px;border-right:1px solid #e6ebf2;display:flex;flex-direction:column;justify-content:center;gap:12px}.total strong{font-size:46px;letter-spacing:-2px;color:#255aa5;font-weight:650}.total span,.total small{color:#78879b}.total small{font-size:12px}.parts{display:grid;grid-template-columns:repeat(3,minmax(0,1fr));flex:1;gap:28px}.part-title{font-size:13px}.part-title span,.part-caption{font-size:12px;color:#7d8a9d}.part-value{font-size:26px;font-weight:600;margin:18px 0 12px;color:#243650}.part-value small{font-size:12px;color:#8792a3;font-weight:400}.part-caption{margin-top:12px;align-items:start;flex-direction:column;gap:6px}.part-caption strong{color:#4771aa;font-weight:500}.score-note{padding:14px 16px;background:#f5f8fc;border-radius:8px;color:#687b94;font-size:12px;line-height:1.8}.score-note p{margin:0}@media(max-width:1100px){.score-layout{gap:20px}.total{flex-basis:135px}.parts{gap:16px}}
</style>
