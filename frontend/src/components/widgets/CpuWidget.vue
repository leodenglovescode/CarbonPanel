<template>
  <BaseCard>
    <template #header>
      <span class="card-title">CPU</span>
      <span v-if="cpu.per_core.length" class="badge badge-gray">{{ t('ui.logical_cpus', { count: cpu.per_core.length }) }}</span>
    </template>

    <div v-if="cpu.cpu_name" class="cpu-model">
      <BrandIcon :name="cpu.cpu_name" :size="18" />
      <span>{{ cpu.cpu_name }}</span>
    </div>
    <div class="cpu-layout">
      <RingChart :value="cpu.aggregate" :size="88" :label="t('ui.cpu_usage')" />
      <div class="cpu-stats">
        <p v-if="Number.isFinite(cpu.frequency_mhz) && cpu.frequency_mhz > 0"
          class="frequency" :title="cpu.frequency_source || undefined">
          {{ cpu.frequency_mhz.toFixed(0) }} MHz{{ cpu.frequency_kind === 'nominal' ? t('ui.nominal') : '' }}
        </p>
        <div v-if="loads.length">
          <div class="load-heading">{{ t('ui.load_average') }}</div>
          <dl class="load-row">
            <div v-for="load in loads" :key="load.period">
              <dt>{{ load.period }}</dt>
              <dd :class="{ 'text-warning': cpu.per_core.length > 0 && load.value > cpu.per_core.length }">
                {{ load.value.toFixed(2) }}
              </dd>
            </div>
          </dl>
        </div>
      </div>
    </div>
    <div v-if="history.length > 1" class="sparkline-row">
      <Sparkline :data="history" :height="28" />
    </div>
  </BaseCard>
</template>

<script setup lang="ts">
import { computed } from 'vue'
import BaseCard from '@/components/ui/BaseCard.vue'
import BrandIcon from '@/components/ui/BrandIcon.vue'
import RingChart from '@/components/charts/RingChart.vue'
import Sparkline from '@/components/charts/Sparkline.vue'
import type { CpuMetrics } from '@/types/metrics'
import { useLocaleStore } from '@/stores/locale'

const { t } = useLocaleStore()
const props = defineProps<{ cpu: CpuMetrics; history: number[] }>()
const loads = computed(() =>
  ['1m', '5m', '15m'].flatMap((period, index) => {
    const value = props.cpu.load_avg[index]
    return Number.isFinite(value) && value >= 0 ? [{ period, value }] : []
  }),
)
</script>

<style scoped>
.card-title { font-size: 10px; font-weight: 600; letter-spacing: 0.08em; text-transform: uppercase; color: var(--fg-muted); }
.cpu-model { display: flex; align-items: center; gap: 7px; margin-bottom: 8px; font-size: 11px; color: var(--fg-muted); }
.cpu-model span { overflow: hidden; white-space: nowrap; text-overflow: ellipsis; }
.cpu-layout { display: flex; flex-wrap: wrap; align-items: center; gap: 10px 16px; }
.cpu-stats { flex: 1 1 120px; min-width: 0; }
.frequency { font-size: 10px; color: var(--fg-muted); margin: 0 0 6px; }
.load-heading, dt { font-size: 10px; color: var(--fg-muted); }
.load-row { display: flex; flex-wrap: wrap; gap: 4px 14px; margin: 4px 0 0; }
dd { margin: 2px 0 0; font-size: 13px; color: var(--fg); }
.sparkline-row { margin-top: 10px; }
</style>
