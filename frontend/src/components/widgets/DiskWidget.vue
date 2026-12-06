<template>
  <BaseCard>
    <template #header>
      <span class="card-title">{{ t('widgets.disk') }}</span>
      <RouterLink class="details-link" to="/disks">{{ t('nav.disks') }} ›</RouterLink>
    </template>

    <div v-if="systemDisk" class="disk-summary">
      <div class="caption">{{ t('ui.system_filesystem') }}</div>
      <div class="summary-top">
        <strong class="mount" dir="ltr">{{ systemDisk.mountpoint }}</strong>
        <span :class="['badge', pctBadge(systemDisk.usage_percent)]">{{ systemDisk.usage_percent.toFixed(1) }}%</span>
      </div>
      <div class="bar-track" aria-hidden="true">
        <div class="bar-fill" :style="{ width: systemDisk.usage_percent + '%' }" />
      </div>
      <div class="caption">{{ t('ui.storage_used_of_total', {
        used: display.fmtStorage(systemDisk.used_gb), total: display.fmtStorage(systemDisk.total_gb),
      }) }}</div>
    </div>
    <p v-else class="caption">{{ t('common.noData') }}</p>
  </BaseCard>
</template>

<script setup lang="ts">
import { computed } from 'vue'
import BaseCard from '@/components/ui/BaseCard.vue'
import type { DiskMetrics } from '@/types/metrics'
import { useDisplayPrefsStore } from '@/stores/displayPrefs'
import { useLocaleStore } from '@/stores/locale'

const { t } = useLocaleStore()
const display = useDisplayPrefsStore()
const props = defineProps<{ disks: DiskMetrics[] }>()

const systemDisk = computed(() => props.disks.find(
  disk => disk.mountpoint === '/' && disk.total_gb > 0 && Number.isFinite(disk.usage_percent),
))

function pctBadge(pct: number) {
  if (pct < 70) return 'badge-gray'
  if (pct < 85) return 'badge-yellow'
  return 'badge-red'
}
</script>

<style scoped>
.card-title { font-size: 10px; font-weight: 600; letter-spacing: 0.08em; text-transform: uppercase; color: var(--fg-muted); }
.details-link { font-size: 10px; color: var(--accent); text-decoration: none; }
.details-link:hover { text-decoration: underline; }
.disk-summary { display: flex; flex-direction: column; gap: 6px; }
.summary-top { display: flex; justify-content: space-between; align-items: baseline; gap: 8px; }
.mount { min-width: 0; overflow-wrap: anywhere; font-size: 14px; }
.caption { font-size: 10px; color: var(--fg-muted); }
.bar-track { height: 6px; background: var(--bg-subtle); border-radius: 4px; overflow: hidden; }
.bar-fill { height: 100%; background: var(--accent); border-radius: 4px; transition: width var(--bar-transition); }
</style>
