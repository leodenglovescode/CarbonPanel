<template>
  <BaseCard>
    <template #header>
      <span class="card-title">{{ t('widgets.processes') }}</span>
      <div class="header-right">
        <span class="badge badge-gray">{{ displayCount }}/{{ processes.length }}</span>
        <button
          v-for="s in ['cpu', 'memory']"
          :key="s"
          :class="['sort-btn', { active: currentSort === s }]"
          @click="setSort(s as 'cpu' | 'memory')"
        >{{ s }}</button>
      </div>
    </template>

    <div class="search-row">
      <input
        v-model="searchQuery"
        class="search-input"
        :placeholder="t('ui.filter_by_name')"
        spellcheck="false"
      />
      <button
        :class="['expand-btn', { active: expanded }]"
        @click="expanded = !expanded"
        :title="expanded ? t('ui.show_less_2') : t('ui.show_all')"
      >{{ expanded ? t('ui.less') : t('ui.all') }}</button>
    </div>

    <div class="table-wrap">
      <table>
        <thead>
          <tr>
            <th>PID</th>
            <th>{{ t('docker.name') }}</th>
            <th>{{ t('cron.user') }}</th>
            <th class="num" @click="setSort('cpu')">
              {{ t('ui.cpu') }} <span v-if="currentSort === 'cpu'" class="sort-arrow">▼</span>
            </th>
            <th class="num" @click="setSort('memory')">
              {{ t('ui.ram_mb') }} <span v-if="currentSort === 'memory'" class="sort-arrow">▼</span>
            </th>
            <th>{{ t('docker.status') }}</th>
          </tr>
        </thead>
        <tbody>
          <tr v-for="p in visibleProcesses" :key="p.pid">
            <td class="pid">{{ p.pid }}</td>
            <td class="name">{{ p.name }}</td>
            <td class="user text-muted">{{ p.user }}</td>
            <td class="num" :class="cpuColor(p.cpu_percent)">{{ p.cpu_percent.toFixed(1) }}</td>
            <td class="num text-muted">{{ p.memory_mb.toFixed(0) }}</td>
            <td>
              <span :class="['status-dot', statusClass(p.status)]" />
              <span class="status-txt">{{ p.status }}</span>
            </td>
            <td class="kill-cell">
              <button class="kill-btn" :title="t('ui.terminate_sigterm')" @click="promptKill(p, false)">✕</button>
              <button class="kill-btn kill-force" :title="t('ui.force_kill_sigkill')" @click="promptKill(p, true)">✕✕</button>
            </td>
          </tr>
          <tr v-if="visibleProcesses.length === 0">
            <td colspan="7" class="no-results">{{ t('ui.no_matching_processes') }}</td>
          </tr>
        </tbody>
      </table>
    </div>
  </BaseCard>
</template>

<script setup lang="ts">
import { computed, ref } from 'vue'
import BaseCard from '@/components/ui/BaseCard.vue'
import type { ProcessMetrics } from '@/types/metrics'
import { useMetricsStore } from '@/stores/metrics'
import { useDialogStore } from '@/stores/dialog'
import { processesApi } from '@/api/index'
import { useLocaleStore } from '@/stores/locale'

const { t } = useLocaleStore()


const props = defineProps<{ processes: ProcessMetrics[] }>()
const emit = defineEmits<{ sortChange: [sort: 'cpu' | 'memory'] }>()

const store = useMetricsStore()
const dialog = useDialogStore()
const currentSort = store.processSort
const searchQuery = ref('')
const expanded = ref(false)

const filtered = computed(() => {
  const q = searchQuery.value.trim().toLowerCase()
  if (!q) return props.processes
  return props.processes.filter(p => p.name.toLowerCase().includes(q))
})

const visibleProcesses = computed(() =>
  expanded.value || searchQuery.value ? filtered.value : filtered.value.slice(0, 2)
)

const displayCount = computed(() => visibleProcesses.value.length)

function setSort(s: 'cpu' | 'memory') {
  store.processSort = s
  emit('sortChange', s)
}

async function promptKill(p: ProcessMetrics, force: boolean) {
  const confirmed = await dialog.confirm({
    title: force ? t('ui.force_kill_process') : t('ui.terminate_process'),
    message: force
      ? t('ui.force_kill_sigkill_name_pid_pid_data_loss_possible', { name: p.name, pid: p.pid })
      : t('ui.terminate_name_pid_pid', { name: p.name, pid: p.pid }),
    confirmLabel: force ? t('processes.killForce') : t('ui.terminate'),
    variant: 'danger',
  })
  if (!confirmed) return
  try {
    await processesApi.kill(p.pid, force)
  } catch (e: any) {
    await dialog.alert({
      title: t('common.error'),
      message: e.response?.data?.detail || t('ui.failed_to_kill_process'),
      variant: 'danger',
    })
  }
}

function cpuColor(pct: number) {
  if (pct > 50) return 'text-danger'
  if (pct > 20) return 'text-warning'
  return ''
}
function statusClass(status: string) {
  if (status === 'running') return 'dot-green'
  if (status === 'sleeping') return 'dot-gray'
  return 'dot-yellow'
}
</script>

<style scoped>
.card-title { font-size: 10px; font-weight: 600; letter-spacing: 0.08em; text-transform: uppercase; color: var(--fg-muted); }
.header-right { display: flex; align-items: center; gap: 6px; }

.sort-btn {
  background: none;
  border: 1px solid var(--border);
  color: var(--fg-dim);
  font-family: var(--font);
  font-size: 10px;
  padding: 2px 7px;
  border-radius: 3px;
  cursor: pointer;
  transition: all var(--transition);
}
.sort-btn.active { border-color: var(--accent-border); color: var(--accent); background: var(--accent-dim); }
.sort-btn:hover:not(.active) { color: var(--fg-muted); border-color: var(--fg-dim); }

.search-row {
  display: flex;
  align-items: center;
  gap: 6px;
  margin-bottom: 8px;
}
.search-input {
  flex: 1;
  background: var(--bg-input, var(--bg-subtle));
  border: 1px solid var(--border);
  color: var(--fg);
  font-family: var(--font);
  font-size: 11px;
  padding: 4px 8px;
  border-radius: var(--radius-sm);
  outline: none;
  transition: border-color var(--transition);
}
.search-input::placeholder { color: var(--fg-dim); }
.search-input:focus { border-color: var(--accent-border); }

.expand-btn {
  background: none;
  border: 1px solid var(--border);
  color: var(--fg-dim);
  font-family: var(--font);
  font-size: 10px;
  padding: 3px 8px;
  border-radius: 3px;
  cursor: pointer;
  white-space: nowrap;
  transition: all var(--transition);
}
.expand-btn:hover { color: var(--fg-muted); border-color: var(--fg-dim); }
.expand-btn.active { border-color: var(--accent-border); color: var(--accent); background: var(--accent-dim); }

.table-wrap { flex: 1; overflow: auto; min-height: 0; }
table { width: 100%; border-collapse: collapse; }
thead th {
  font-size: 9px;
  font-weight: 600;
  letter-spacing: 0.06em;
  text-transform: uppercase;
  color: var(--fg-dim);
  padding: 4px 8px;
  text-align: left;
  border-bottom: 1px solid var(--border-subtle);
  cursor: pointer;
  user-select: none;
  white-space: nowrap;
  transition: color var(--transition);
}
thead th:hover { color: var(--fg-muted); }
.sort-arrow { color: var(--accent); }

tbody tr { transition: background var(--transition); }
tbody tr:nth-child(even) { background: var(--bg-stripe); }
tbody tr:hover { background: var(--bg-hover); }
tbody td {
  font-size: 11px;
  padding: 4px 8px;
  color: var(--fg);
  border-bottom: 1px solid var(--border-row);
  white-space: nowrap;
  overflow: hidden;
  text-overflow: ellipsis;
  max-width: 160px;
}

.pid { color: var(--fg-dim); font-size: 10px; }
.name { font-weight: 500; }
.user { max-width: 80px; }
.num { text-align: right; font-variant-numeric: tabular-nums; }
.no-results { text-align: center; color: var(--fg-dim); font-size: 11px; padding: 12px 8px; }

.status-dot {
  display: inline-block;
  width: 6px;
  height: 6px;
  border-radius: 50%;
  margin-right: 5px;
  vertical-align: middle;
}
.dot-green { background: var(--accent); }
.dot-gray { background: var(--fg-dim); }
.dot-yellow { background: var(--warning); }
.status-txt { font-size: 10px; color: var(--fg-muted); vertical-align: middle; }

.kill-cell { text-align: right; white-space: nowrap; }
.kill-btn {
  background: none; border: none; color: var(--fg-dim); font-family: var(--font);
  font-size: 9px; padding: 2px 5px; border-radius: 3px; cursor: pointer;
  transition: all var(--transition);
}
.kill-btn:hover { color: var(--danger); background: var(--danger-dim); }
.kill-force { color: transparent; }
.kill-force:hover { color: var(--danger); }
</style>
