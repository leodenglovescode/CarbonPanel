<template>
  <BaseCard>
    <template #header>
      <span class="card-title">{{ t('widgets.history') }}</span>
      <div class="header-tabs">
        <button
          v-for="tab in tabs"
          :key="tab"
          type="button"
          class="tab-btn"
          :class="{ active: activeTab === tab }"
          :aria-pressed="activeTab === tab"
          @click="selectedTab = tab"
        >{{ tab }}</button>
      </div>
    </template>

    <div v-if="!chart" class="no-data">{{ t('ui.collecting_data') }}</div>
    <div v-else dir="ltr">
      <div class="chart-area">
        <svg :viewBox="`0 0 ${W} ${H}`" class="chart-svg" preserveAspectRatio="none" aria-hidden="true">
          <path
            :d="gridPath"
            class="chart-grid"
            vector-effect="non-scaling-stroke"
            fill="none"
          />
          <g ref="series">
            <path
              :d="chart.path"
              :stroke="lineColor"
              stroke-width="1.75"
              stroke-linecap="round"
              stroke-linejoin="round"
              vector-effect="non-scaling-stroke"
              fill="none"
            />
          </g>
        </svg>
        <div class="y-labels">
          <span>100%</span>
          <span>50%</span>
          <span>0%</span>
        </div>
      </div>
      <div class="time-labels">
        <time :datetime="new Date(chart.start * 1000).toISOString()">{{ timeLabel(chart.start) }}</time>
        <time :datetime="new Date(chart.end * 1000).toISOString()">{{ timeLabel(chart.end) }}</time>
      </div>
    </div>
  </BaseCard>
</template>

<script setup lang="ts">
import { computed, onBeforeUnmount, ref, watch } from 'vue'
import { usePreferredReducedMotion } from '@vueuse/core'
import BaseCard from '@/components/ui/BaseCard.vue'
import type { HistoryPoint } from '@/types/metrics'
import { useLocaleStore } from '@/stores/locale'

const locale = useLocaleStore()
const { t } = locale
const props = defineProps<{ points: HistoryPoint[] }>()

const W = 400
const H = 80
const Y_PAD = 2
const gridPath = `M0,${Y_PAD}H${W}M0,${H / 2}H${W}M0,${H - Y_PAD}H${W}`
const colors = { CPU: 'var(--accent)', MEM: 'var(--info)', GPU: 'var(--purple)' }
type Tab = keyof typeof colors
const selectedTab = ref<Tab>('CPU')
const tabs = computed<Tab[]>(() => props.points.some(p => p.gpu != null)
  ? ['CPU', 'MEM', 'GPU']
  : ['CPU', 'MEM'])
const activeTab = computed(() => tabs.value.includes(selectedTab.value) ? selectedTab.value : 'CPU')
const lineColor = computed(() => colors[activeTab.value])
const formatter = computed(() => new Intl.DateTimeFormat(locale.locale, { timeStyle: 'medium' }))

function timeLabel(seconds: number) {
  return formatter.value.format(seconds * 1000)
}

const chart = computed(() => {
  const points = props.points
  if (points.length < 2) return null
  // Use one extra point to keep the line connected at the clipping edge
  // while the oldest visible sample scrolls out of the chart.
  const start = points[Math.max(0, points.length - 300)].ts
  const end = points[points.length - 1].ts
  if (end <= start) return null

  let path = ''
  let previous = false
  let hasLine = false
  for (const point of points) {
    const value = activeTab.value === 'CPU' ? point.cpu : activeTab.value === 'MEM' ? point.mem : point.gpu
    if (value == null || !Number.isFinite(value)) {
      previous = false
      continue
    }

    const x = ((point.ts - start) / (end - start)) * W
    const y = H - Y_PAD - (Math.max(0, Math.min(100, value)) / 100) * (H - 2 * Y_PAD)
    path += `${previous ? 'L' : 'M'}${x.toFixed(3)},${y.toFixed(2)}`
    if (previous) hasLine = true
    previous = true
  }

  return hasLine ? { start, end, path } : null
})

const series = ref<SVGGElement | null>(null)
const reducedMotion = usePreferredReducedMotion()
let frame = 0
let visibleRange: { start: number; end: number } | null = null

watch([chart, activeTab, reducedMotion], ([next, tab, motion], [previous, previousTab]) => {
  cancelAnimationFrame(frame)
  const group = series.value
  const from = visibleRange
  visibleRange = next
  group?.removeAttribute('transform')
  if (
    !group || !from || !next || !previous || tab !== previousTab || motion === 'reduce'
    || next.end <= previous.end || next.start < previous.start || next.start > previous.end
  ) return

  // Build the path only when data changes. Each frame moves the viewport
  // across existing samples, so peaks retain their measured heights.
  const duration = Math.min(900, (next.end - previous.end) * 750)
  const started = performance.now()
  const nextSpan = next.end - next.start
  const draw = (now: number) => {
    const progress = Math.max(0, Math.min(1, (now - started) / duration))
    if (progress === 1) {
      group.removeAttribute('transform')
      visibleRange = next
      return
    }
    const start = from.start + (next.start - from.start) * progress
    const end = from.end + (next.end - from.end) * progress
    const span = end - start
    visibleRange = { start, end }
    const offset = (next.start - start) * W / span
    group.setAttribute('transform', `matrix(${nextSpan / span} 0 0 1 ${offset} 0)`)
    frame = requestAnimationFrame(draw)
  }
  draw(started)
}, { flush: 'post', immediate: true })

onBeforeUnmount(() => cancelAnimationFrame(frame))
</script>

<style scoped>
.card-title { font-size: 10px; font-weight: 600; letter-spacing: 0.08em; text-transform: uppercase; color: var(--fg-muted); }
.header-tabs { display: flex; gap: 4px; }
.tab-btn { background: none; border: 1px solid var(--border); color: var(--fg-muted); font-family: var(--font); font-size: 9px; padding: 2px 7px; border-radius: 3px; cursor: pointer; transition: color var(--transition), border-color var(--transition); }
.tab-btn.active { border-color: var(--accent-border); color: var(--accent); background: var(--accent-dim); }
.tab-btn:hover:not(.active) { color: var(--fg); }
.no-data { font-size: 11px; color: var(--fg-muted); padding: 8px 0; }
.chart-area { display: flex; gap: 6px; align-items: stretch; }
.chart-svg { flex: 1; height: 80px; display: block; min-width: 0; overflow: hidden; }
.chart-grid { stroke: var(--fg-muted); stroke-opacity: 0.2; stroke-width: 1; }
.y-labels { display: flex; flex-direction: column; justify-content: space-between; font-size: 9px; color: var(--fg-muted); text-align: right; width: 28px; }
.time-labels { display: flex; flex-wrap: wrap; justify-content: space-between; gap: 4px; margin: 4px 34px 0 0; font-size: 9px; color: var(--fg-muted); }
</style>
