<template>
  <BaseCard>
    <template #header>
      <span class="card-title">{{ t('widgets.network') }}</span>
      <span class="badge badge-gray">{{ t('ui.count_interface', { count: network.length }) }}</span>
      <span v-if="network.length > 2" class="badge badge-gray">{{ t('ui.showing_top_2') }}</span>
    </template>

    <div class="net-list">
      <div v-for="iface in visibleNetwork" :key="iface.interface" class="net-row">
        <span class="iface-name">{{ iface.interface }}</span>

        <div class="rate-group">
          <span class="rate rx">
            <span class="arrow">↓</span>
            <span class="rate-val">{{ fmtRate(iface.rx_mb_s) }}</span>
            <span class="rate-unit">{{ rateUnit }}</span>
          </span>
          <span class="rate tx">
            <span class="arrow">↑</span>
            <span class="rate-val">{{ fmtRate(iface.tx_mb_s) }}</span>
            <span class="rate-unit">{{ rateUnit }}</span>
          </span>
        </div>

        <div class="sparklines">
          <Sparkline :data="rxHistory[iface.interface] || []" :height="22" color="var(--accent)" :maxY="sparkMax(iface.interface, 'rx')" />
          <Sparkline :data="txHistory[iface.interface] || []" :height="22" color="var(--info)" :maxY="sparkMax(iface.interface, 'tx')" />
        </div>

        <div class="totals">
          <span class="total rx-total">{{ t('ui.count_rx', { count: fmtTotal(iface.rx_total_mb) }) }}</span>
          <span class="total tx-total">{{ t('ui.count_tx', { count: fmtTotal(iface.tx_total_mb) }) }}</span>
        </div>
      </div>
    </div>
  </BaseCard>
</template>

<script setup lang="ts">
import { computed } from 'vue'
import BaseCard from '@/components/ui/BaseCard.vue'
import Sparkline from '@/components/charts/Sparkline.vue'
import type { NetworkMetrics } from '@/types/metrics'
import { useDisplayPrefsStore } from '@/stores/displayPrefs'
import { useLocaleStore } from '@/stores/locale'

const { t } = useLocaleStore()


const props = defineProps<{
  network: NetworkMetrics[]
  rxHistory: Record<string, number[]>
  txHistory: Record<string, number[]>
}>()

const display = useDisplayPrefsStore()
const visibleNetwork = computed(() => props.network.slice(0, 2))
const rateUnit = computed(() => display.networkUnit === 'mbps' ? 'Mbps' : 'MB/s')

function fmtRate(mb: number) {
  const val = display.networkUnit === 'mbps' ? mb * 8 : mb
  return val.toFixed(2)
}
function fmtTotal(mb: number) {
  if (mb >= 1024) return (mb / 1024).toFixed(1) + ' GB'
  return mb.toFixed(0) + ' MB'
}
function sparkMax(iface: string, dir: 'rx' | 'tx') {
  const hist = dir === 'rx' ? props.rxHistory[iface] : props.txHistory[iface]
  if (!hist?.length) return 1
  return Math.max(...hist, 1) * 1.2
}
</script>

<style scoped>
.card-title { font-size: 10px; font-weight: 600; letter-spacing: 0.08em; text-transform: uppercase; color: var(--fg-muted); }

.net-list { display: flex; flex-direction: column; gap: 10px; flex: 1; overflow: auto; min-height: 0; }
.net-row {
  display: grid;
  /* iface-name can shrink; totals/sparklines hidden via @container below */
  grid-template-columns: minmax(0, 100px) auto minmax(0, 1fr) minmax(0, 130px);
  align-items: center;
  gap: 12px;
  padding: 5px 0;
  overflow: hidden;
}
.net-row + .net-row { border-top: 1px solid var(--border-subtle); }

.iface-name {
  font-size: 11px; font-weight: 600; color: var(--fg);
  overflow: hidden; text-overflow: ellipsis; white-space: nowrap;
}

.rate-group { display: flex; gap: 10px; flex-shrink: 0; }
.rate { display: flex; align-items: center; gap: 3px; }
.arrow { font-size: 10px; }
.rate-val { font-size: 13px; font-weight: 600; }
.rate-unit { font-size: 9px; color: var(--fg-dim); }
.rx .arrow, .rx .rate-val { color: var(--accent); }
.tx .arrow, .tx .rate-val { color: var(--info); }

.sparklines { display: flex; flex-direction: column; gap: 2px; min-width: 0; overflow: hidden; }

.totals { display: flex; flex-direction: column; gap: 2px; text-align: right; min-width: 0; overflow: hidden; }
.total { font-size: 10px; white-space: nowrap; }
.rx-total { color: var(--fg-muted); }
.tx-total { color: var(--fg-dim); }

/* Hide progressively as the card body narrows */
@container (max-width: 440px) {
  .sparklines { display: none; }
  .net-row { grid-template-columns: minmax(0, 100px) auto minmax(0, 130px); }
}
@container (max-width: 340px) {
  .totals { display: none; }
  .net-row { grid-template-columns: minmax(0, 100px) auto; }
}
</style>
