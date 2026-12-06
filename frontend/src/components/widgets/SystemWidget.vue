<template>
  <BaseCard :title="t('ui.system')">
    <dl class="readings">
      <div v-if="system.boot_time_ts > 0">
        <dt>{{ t('ui.uptime') }}</dt>
        <dd>{{ uptime }}</dd>
      </div>
      <div v-if="sampleTime">
        <dt>{{ t('ui.last_sample') }}</dt>
        <dd><time :datetime="sampleTime.toISOString()">{{ sampleLabel }}</time></dd>
      </div>
    </dl>
  </BaseCard>
</template>

<script setup lang="ts">
import { computed } from 'vue'
import BaseCard from '@/components/ui/BaseCard.vue'
import { useLocaleStore } from '@/stores/locale'
import type { SystemMetrics } from '@/types/metrics'

const props = defineProps<{ system: SystemMetrics; sampleTs: number }>()
const locale = useLocaleStore()
const { t } = locale

const uptime = computed(() => {
  const seconds = props.system.uptime_seconds
  const days = Math.floor(seconds / 86400)
  const hours = Math.floor((seconds % 86400) / 3600)
  const minutes = Math.floor((seconds % 3600) / 60)
  return [days ? `${days}d` : '', hours ? `${hours}h` : '', `${minutes}m`].filter(Boolean).join(' ')
})
const sampleTime = computed(() =>
  props.sampleTs > 0 && Number.isFinite(props.sampleTs) ? new Date(props.sampleTs * 1000) : null,
)
const sampleLabel = computed(() => sampleTime.value?.toLocaleString(locale.locale, {
  dateStyle: 'medium',
  timeStyle: 'medium',
}))
</script>

<style scoped>
.readings { display: flex; flex-wrap: wrap; gap: 12px 20px; margin: 0; }
dt { color: var(--fg-muted); font-size: 10px; }
dd { color: var(--fg); font-size: 13px; margin: 4px 0 0; }
</style>
