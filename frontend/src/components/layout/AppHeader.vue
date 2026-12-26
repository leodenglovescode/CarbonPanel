<template>
  <header class="header">
    <div class="header-left">
      <button
        class="menu-btn"
        :aria-label="t('ui.open_menu')"
        aria-controls="app-sidebar"
        :aria-expanded="menuOpen"
        @click="$emit('menu')"
      >☰</button>
      <span v-if="system" class="host">{{ system.hostname }}</span>
    </div>

    <div class="header-right">
      <CommandPalette />
      <div class="metrics-status" role="status">
        <span class="ws-dot" :class="connected ? 'ws-on' : 'ws-off'" aria-hidden="true" />
        <span class="metrics-status-label">{{ connected ? t('common.live') : t('common.metricsReconnecting') }}</span>
      </div>
    </div>
  </header>
</template>

<script setup lang="ts">
import type { SystemMetrics } from '@/types/metrics'
import { useLocaleStore } from '@/stores/locale'
import CommandPalette from './CommandPalette.vue'

const { t } = useLocaleStore()


defineProps<{
  system?: SystemMetrics
  connected?: boolean
  menuOpen?: boolean
}>()

defineEmits<{ menu: [] }>()

</script>

<style scoped>
.header {
  display: flex;
  align-items: center;
  justify-content: space-between;
  padding: 0 16px;
  height: 42px;
  border-bottom: 1px solid var(--border);
  background: var(--surface-glass);
  backdrop-filter: blur(14px);
  -webkit-backdrop-filter: blur(14px);
  position: sticky;
  top: 0;
  z-index: 100;
  flex-shrink: 0;
}

.header-left { display: flex; align-items: center; gap: 14px; min-width: 0; }
.header-right { display: flex; align-items: center; gap: 12px; min-width: 0; }
.metrics-status { display: flex; align-items: center; gap: 6px; min-width: 0; color: var(--fg-muted); font-size: 10px; }
.metrics-status-label { overflow: hidden; text-overflow: ellipsis; white-space: nowrap; }

.menu-btn {
  display: none;
  background: none;
  border: none;
  color: var(--fg-muted);
  font-size: 16px;
  cursor: pointer;
  padding: 4px 6px;
  line-height: 1;
  border-radius: var(--radius-sm);
  transition: color var(--transition), background var(--transition);
}
.menu-btn:hover, .menu-btn:focus-visible { color: var(--fg); background: var(--bg-hover); }

.host {
  font-size: 11px; color: var(--fg-muted);
  min-width: 0; overflow: hidden; white-space: nowrap; text-overflow: ellipsis;
}


.ws-dot {
  width: 7px; height: 7px;
  border-radius: 50%;
  flex-shrink: 0;
}
.ws-on { background: var(--accent); box-shadow: 0 0 6px var(--accent); }
.ws-off { background: var(--fg-dim); animation: blink 1.2s ease infinite; }

@keyframes blink {
  0%, 100% { opacity: 1; }
  50% { opacity: 0.2; }
}

@media (max-width: 640px) {
  .menu-btn { display: flex; align-items: center; justify-content: center; }
}
</style>
