<template>
  <div class="apps-page">
    <div class="page-header">
      <div>
        <h1 class="page-title">{{ t('ui.app_management') }}</h1>
        <p class="page-subtitle">{{ t('ui.count_listening_port', { count: filteredApps.length }) }}</p>
      </div>
      <button class="refresh-btn" :disabled="loading" @click="load">
        {{ loading ? t('ui.scanning') : t('common.refresh') }}
      </button>
    </div>

    <div class="scope-filters" :aria-label="t('ui.bind_scope')">
      <button
        v-for="scope in scopes"
        :key="scope.key"
        type="button"
        class="scope-filter"
        :aria-pressed="scopeFilter === scope.key"
        @click="scopeFilter = scope.key"
      >
        <span>{{ scope.label }}</span>
        <strong>{{ scopeCount(scope.key) }}</strong>
      </button>
    </div>

    <div class="filter-row">
      <div class="tabs-row">
        <button
          v-for="tab in tabs"
          :key="tab.key"
          class="tab-btn"
          :class="{ active: activeTab === tab.key }"
          @click="activeTab = tab.key"
        >
          {{ tab.label }}
          <span class="tab-count">{{ tabCount(tab.key) }}</span>
        </button>
      </div>
      <div class="search-wrap">
        <input
          v-model="search"
          class="search-input"
          :placeholder="t('ui.filter_apps_by_address')"
        />
      </div>
    </div>

    <div v-if="loading" class="state-msg">{{ t('ui.scanning_ports') }}</div>
    <div v-else-if="error" class="state-msg error">{{ error }}</div>
    <div v-else-if="filteredApps.length === 0" class="state-msg muted">{{ t('ui.no_apps_match_this_filter') }}</div>

    <div v-else class="app-table">
      <div class="table-head">
        <span class="col-port">{{ t('ui.port') }}</span>
        <span class="col-proto">{{ t('ui.proto') }}</span>
        <span class="col-label">{{ t('ui.label') }}</span>
        <span class="col-process">{{ t('ui.process') }}</span>
        <span class="col-binding">{{ t('ui.bind_scope') }}</span>
        <span class="col-actions"></span>
      </div>

      <div
        v-for="app in filteredApps"
        :key="`${app.port}-${app.protocol}`"
        class="app-row"
        :class="{ expanded: expandedKey === appKey(app) }"
      >
        <div class="row-main">
          <span class="col-port">
            <span class="port-num">{{ app.port }}</span>
          </span>
          <span class="col-proto">
            <span :class="['proto-badge', app.protocol === 'tcp' ? 'proto-tcp' : 'proto-udp']">
              {{ app.protocol }}
            </span>
          </span>
          <span class="col-label">
            <span v-if="editingPort === app.port" class="label-edit" @click.stop>
              <input
                v-model="editLabel"
                class="label-input"
                @keyup.enter="saveLabel(app)"
                @keyup.escape="cancelEdit"
                :ref="el => { if (el) (el as HTMLInputElement).focus() }"
              />
              <button class="label-save-btn" @click.stop="saveLabel(app)">{{ t('ui.save') }}</button>
              <button class="label-cancel-btn" @click.stop="cancelEdit">✕</button>
            </span>
            <button
              v-else
              type="button"
              class="label-display"
              :aria-label="t('ui.edit_label_for_port_port', { port: app.port })"
              @click.stop="startEdit(app)"
            >
              <span v-if="app.custom_label" class="custom-label">{{ app.custom_label }}</span>
              <span v-else-if="app.auto_label" class="auto-label">{{ app.auto_label }}</span>
              <span v-else class="no-label">{{ t('ui.label_2') }}</span>
            </button>
          </span>
          <span class="col-process">
            <span class="process-name" :title="app.cmdline">{{ app.process_name || '—' }}</span>
          </span>
          <span class="col-binding" :data-scope="app.binding_scope">{{ scopeLabel(app.binding_scope) }}</span>
          <span class="col-actions">
            <button
              type="button"
              class="expand-btn"
              :aria-label="expandedKey === appKey(app) ? t('ui.hide_details_for_port_port', { port: app.port }) : t('ui.show_details_for_port_port', { port: app.port })"
              :aria-expanded="expandedKey === appKey(app)"
              @click="toggleExpand(app)"
            >›</button>
            <button
              v-if="app.pid"
              class="kill-btn"
              :disabled="killBusy === app.port"
              :title="t('ui.kill_process_name_pid_pid', { process_name: app.process_name, pid: app.pid })"
              @click.stop="confirmKill(app)"
            >
              {{ t('ui.kill') }}
            </button>
          </span>
        </div>

        <Transition name="expand">
          <div v-if="expandedKey === appKey(app)" class="row-detail">
            <div class="detail-grid">
              <div class="detail-item">
                <span class="detail-label">{{ t('ui.bound_addresses') }}</span>
                <span class="detail-val" dir="ltr">{{ app.bound_addresses?.join(', ') || t('ui.not_reported') }}</span>
              </div>
              <div v-if="app.process_name" class="detail-item">
                <span class="detail-label">{{ t('ui.process') }}</span>
                <span class="detail-val">{{ app.process_name }}</span>
              </div>
              <div v-if="app.pid" class="detail-item">
                <span class="detail-label">PID</span>
                <span class="detail-val">{{ app.pid }}<template v-if="app.user"> · {{ app.user }}</template></span>
              </div>
              <div class="detail-item">
                <span class="detail-label">{{ t('ui.cmdline') }}</span>
                <span class="detail-val">{{ app.cmdline || '—' }}</span>
              </div>
              <div v-if="app.auto_label && app.custom_label" class="detail-item">
                <span class="detail-label">{{ t('ui.common_port_use') }}</span>
                <span class="detail-val">{{ app.auto_label }}</span>
              </div>
            </div>
            <div class="detail-actions">
              <button
                v-if="app.custom_label"
                class="action-sm danger-sm"
                @click="removeLabel(app)"
              >
                {{ t('ui.remove_label') }}
              </button>
            </div>
          </div>
        </Transition>
      </div>
    </div>

  </div>
</template>

<script setup lang="ts">
import { ref, computed, onMounted } from 'vue'
import { appsApi } from '@/api/index'
import type { AppInfo } from '@/api/index'
import { useDialogStore } from '@/stores/dialog'
import { useLocaleStore } from '@/stores/locale'

const { t } = useLocaleStore()


const dialog = useDialogStore()
const apps = ref<AppInfo[]>([])
const loading = ref(false)
const error = ref('')
const activeTab = ref<'all' | 'tcp' | 'udp' | 'labeled'>('all')
type Scope = 'all' | 'network' | 'local'
const scopeFilter = ref<Scope>('all')
const search = ref('')
const expandedKey = ref<string | null>(null)
const editingPort = ref<number | null>(null)
const editLabel = ref('')
const killBusy = ref<number | null>(null)

const tabs = computed(() => [
  { key: 'all' as const, label: t('ui.all_2') },
  { key: 'tcp' as const, label: 'TCP' },
  { key: 'udp' as const, label: 'UDP' },
  { key: 'labeled' as const, label: t('ui.labeled') },
])
const scopes = computed(() => [
  { key: 'all' as const, label: t('ui.all_2') },
  { key: 'network' as const, label: t('ui.network_bound') },
  { key: 'local' as const, label: t('ui.local_only') },
])

function scopeLabel(scope: AppInfo['binding_scope']) {
  return scope === 'network' ? t('ui.network_bound') : scope === 'local' ? t('ui.local_only') : t('common.unknown')
}

function scopeCount(scope: Scope) {
  return scope === 'all' ? apps.value.length : apps.value.filter(app => app.binding_scope === scope).length
}

function appKey(a: AppInfo) {
  return `${a.port}-${a.protocol}`
}

function tabCount(key: string) {
  if (key === 'all') return apps.value.length
  if (key === 'tcp') return apps.value.filter(a => a.protocol === 'tcp').length
  if (key === 'udp') return apps.value.filter(a => a.protocol === 'udp').length
  if (key === 'labeled') return apps.value.filter(a => a.custom_label).length
  return 0
}

const filteredApps = computed(() => {
  let list = apps.value
  if (activeTab.value === 'tcp') list = list.filter(a => a.protocol === 'tcp')
  else if (activeTab.value === 'udp') list = list.filter(a => a.protocol === 'udp')
  else if (activeTab.value === 'labeled') list = list.filter(a => a.custom_label)
  if (scopeFilter.value !== 'all') list = list.filter(a => a.binding_scope === scopeFilter.value)

  if (search.value.trim()) {
    const q = search.value.trim().toLowerCase()
    list = list.filter(a =>
      String(a.port).includes(q) ||
      a.process_name.toLowerCase().includes(q) ||
      (a.custom_label || '').toLowerCase().includes(q) ||
      (a.auto_label || '').toLowerCase().includes(q) ||
      a.user.toLowerCase().includes(q) ||
      a.cmdline.toLowerCase().includes(q) ||
      String(a.pid ?? '').includes(q) ||
      a.bound_addresses?.some(address => address.toLowerCase().includes(q)),
    )
  }
  return list
})

async function load() {
  loading.value = true
  error.value = ''
  try {
    const { data } = await appsApi.list()
    apps.value = data
  } catch (e: any) {
    error.value = e.response?.data?.detail || t('ui.failed_to_scan_ports')
  } finally {
    loading.value = false
  }
}

function toggleExpand(app: AppInfo) {
  const k = appKey(app)
  expandedKey.value = expandedKey.value === k ? null : k
}

function startEdit(app: AppInfo) {
  editingPort.value = app.port
  editLabel.value = app.custom_label || ''
}

function cancelEdit() {
  editingPort.value = null
  editLabel.value = ''
}

async function saveLabel(app: AppInfo) {
  const label = editLabel.value.trim()
  if (!label) {
    await removeLabel(app)
    cancelEdit()
    return
  }
  try {
    await appsApi.setLabel(app.port, label)
    apps.value.filter(item => item.port === app.port).forEach(item => { item.custom_label = label })
    cancelEdit()
  } catch (e: any) {
    error.value = e.response?.data?.detail || t('ui.failed_to_save_label')
  }
}

async function removeLabel(app: AppInfo) {
  try {
    await appsApi.deleteLabel(app.port)
    apps.value.filter(item => item.port === app.port).forEach(item => { item.custom_label = null })
  } catch (e: any) {
    error.value = e.response?.data?.detail || t('ui.failed_to_remove_label')
  }
}

async function confirmKill(app: AppInfo) {
  const confirmed = await dialog.confirm({
    title: t('ui.kill_process'),
    message: t('ui.send_sigterm_to_process_name_pid_pid_on_port', { process_name: app.process_name, pid: app.pid ?? '—', port: app.port }),
    confirmLabel: t('ui.kill_process_2'),
    variant: 'danger',
  })
  if (confirmed) await doKill(app)
}

async function doKill(app: AppInfo) {
  if (app.pid == null) return
  killBusy.value = app.port
  try {
    const { data } = await appsApi.kill(app.port, app.pid, app.protocol)
    if (!data.success) {
      await dialog.alert({ title: t('ui.kill_failed'), message: data.output || t('ui.the_process_could_not_be_stopped'), variant: 'danger' })
    }
    await load()
  } catch (e: any) {
    await dialog.alert({ title: t('ui.kill_failed'), message: e.response?.data?.detail || t('ui.kill_failed'), variant: 'danger' })
  } finally {
    killBusy.value = null
  }
}

onMounted(load)
</script>

<style scoped>
.apps-page { padding: 20px; display: flex; flex-direction: column; gap: 16px; }

.page-header { display: flex; align-items: flex-start; justify-content: space-between; }
.page-title { font-size: 16px; font-weight: 700; color: var(--fg); }
.page-subtitle { font-size: 11px; color: var(--fg-dim); margin-top: 3px; }

.refresh-btn {
  background: none; border: 1px solid var(--border); color: var(--fg-muted);
  font-family: var(--font); font-size: 11px; padding: 5px 12px; border-radius: 3px;
  cursor: pointer; transition: all var(--transition);
}
.refresh-btn:hover:not(:disabled) { border-color: var(--fg-dim); color: var(--fg); }
.refresh-btn:disabled { opacity: 0.4; cursor: not-allowed; }

.filter-row { display: flex; align-items: center; justify-content: space-between; gap: 12px; flex-wrap: wrap; }
.tabs-row { display: flex; flex-wrap: wrap; gap: 4px; }
.tab-btn {
  background: none; border: 1px solid var(--border); color: var(--fg-muted);
  font-family: var(--font); font-size: 11px; padding: 5px 10px; border-radius: 3px;
  cursor: pointer; transition: all var(--transition); display: flex; align-items: center; gap: 6px;
}
.tab-btn:hover { background: var(--bg-hover); color: var(--fg); }
.tab-btn.active { background: var(--accent-dim); color: var(--accent); border-color: var(--accent-border); }
.tab-count {
  font-size: 9px; background: var(--bg-badge); border-radius: 8px;
  padding: 1px 5px; color: var(--fg-dim);
}
.tab-btn.active .tab-count { color: var(--accent); background: rgba(0,255,136,0.12); }

.search-wrap { flex: 1; max-width: 240px; }
.search-input {
  width: 100%; background: var(--bg-input); border: 1px solid var(--border);
  color: var(--fg); font-family: var(--font); font-size: 11px; padding: 5px 8px;
  border-radius: var(--radius-sm); outline: none; transition: border-color var(--transition);
}
.search-input:focus { border-color: var(--accent-border); }
.search-input::placeholder { color: var(--fg-dim); }

.state-msg { font-size: 12px; color: var(--fg-muted); padding: 40px 0; text-align: center; }
.state-msg.error { color: var(--danger); }
.state-msg.muted { color: var(--fg-dim); }

/* Table */
.app-table { display: flex; flex-direction: column; gap: 2px; }

.table-head {
  display: grid;
  grid-template-columns: 55px 52px minmax(0, 1fr) minmax(0, 1fr) minmax(88px, 1fr) auto;
  padding: 6px 12px;
  font-size: 9px; text-transform: uppercase; letter-spacing: 0.07em; color: var(--fg-dim);
}

.app-row {
  background: var(--surface-glass);
  backdrop-filter: blur(14px); -webkit-backdrop-filter: blur(14px);
  border: 1px solid var(--border);
  border-radius: var(--radius-sm); overflow: hidden;
  transition: border-color var(--transition);
}
.app-row:hover { border-color: var(--accent-border); }
.app-row.expanded { border-color: var(--accent-border); }

.row-main {
  display: grid;
  grid-template-columns: 55px 52px minmax(0, 1fr) minmax(0, 1fr) minmax(88px, 1fr) auto;
  align-items: center; padding: 6px 12px;
  transition: background var(--transition);
}
.row-main:hover { background: var(--bg-hover); }

.col-label { min-width: 0; overflow: hidden; white-space: nowrap; text-overflow: ellipsis; }

.col-port .port-num { font-size: 13px; font-weight: 700; color: var(--accent); }

.proto-badge {
  font-size: 9px; font-weight: 700; text-transform: uppercase; letter-spacing: 0.06em;
  padding: 2px 6px; border-radius: 3px;
}
.proto-tcp { background: var(--accent-dim); color: var(--accent); border: 1px solid var(--accent-border); }
.proto-udp { background: rgba(68,136,255,0.1); color: var(--info); border: 1px solid rgba(68,136,255,0.25); }

.label-display {
  max-width: 100%; padding: 0; border: 0; background: none; color: inherit;
  font: inherit; text-align: left; cursor: pointer;
}
.label-display:focus-visible { outline: 1px solid var(--accent); outline-offset: 2px; }
.custom-label { font-size: 11px; font-weight: 600; color: var(--fg); }
.auto-label { font-size: 11px; color: var(--fg-muted); font-style: italic; }
.no-label { font-size: 10px; color: var(--fg-dim); }
.no-label:hover { color: var(--accent); }

.label-edit { display: flex; align-items: center; gap: 4px; }
.label-input {
  background: var(--bg-input); border: 1px solid var(--accent-border); color: var(--fg);
  font-family: var(--font); font-size: 11px; padding: 3px 6px;
  border-radius: var(--radius-sm); outline: none; width: 120px;
}
.label-save-btn, .label-cancel-btn {
  background: none; border: none; font-family: var(--font); font-size: 10px;
  cursor: pointer; padding: 2px 4px;
}
.label-save-btn { color: var(--accent); }
.label-cancel-btn { color: var(--fg-dim); }

.process-name { font-size: 12px; color: var(--fg); white-space: nowrap; overflow: hidden; text-overflow: ellipsis; max-width: 130px; display: block; }
.col-binding { font-size: 11px; color: var(--fg-muted); overflow-wrap: anywhere; }
.col-binding[data-scope="network"] { color: var(--info); }

.col-actions { display: flex; align-items: center; justify-content: flex-end; gap: 4px; }
.expand-btn {
  width: 26px; height: 26px; padding: 0; border: 0; border-radius: 3px;
  background: none; color: var(--fg-dim); font: 18px/1 var(--font); cursor: pointer;
}
.expand-btn:hover, .expand-btn:focus-visible { color: var(--accent); background: var(--accent-dim); }

.kill-btn {
  background: none; border: 1px solid rgba(255,68,68,0.3); color: var(--danger);
  font-family: var(--font); font-size: 10px; padding: 3px 8px; border-radius: 3px;
  cursor: pointer; transition: all var(--transition);
}
.kill-btn:hover:not(:disabled) { background: var(--danger-dim); }
.kill-btn:disabled { opacity: 0.4; cursor: not-allowed; }

/* Detail panel */
.row-detail {
  border-top: 1px solid var(--border-subtle); padding: 10px 12px;
  background: var(--surface-panel); display: flex; flex-direction: column; gap: 8px;
}
.detail-grid { display: flex; flex-direction: column; gap: 6px; }
.detail-item { display: flex; gap: 12px; align-items: baseline; }
.detail-label { font-size: 9px; text-transform: uppercase; letter-spacing: 0.06em; color: var(--fg-dim); min-width: 80px; flex-shrink: 0; }
.detail-val { font-size: 11px; color: var(--fg-muted); word-break: break-all; }
.detail-actions { display: flex; gap: 8px; }

.action-sm {
  background: none; border: 1px solid var(--border); color: var(--fg-muted);
  font-family: var(--font); font-size: 10px; padding: 3px 8px; border-radius: 3px;
  cursor: pointer; transition: all var(--transition);
}
.action-sm:hover { border-color: var(--fg-dim); color: var(--fg); }
.danger-sm:hover { border-color: rgba(255,68,68,0.3); color: var(--danger); background: var(--danger-dim); }

/* Transition */
.expand-enter-active, .expand-leave-active { transition: all var(--transition); overflow: hidden; }
.expand-enter-from, .expand-leave-to { opacity: 0; max-height: 0; }
.expand-enter-to, .expand-leave-from { opacity: 1; max-height: 200px; }

.scope-filters { display: grid; grid-template-columns: repeat(3, minmax(0, 1fr)); gap: 8px; }
.scope-filter {
  display: flex; flex-direction: column; gap: 6px; align-items: flex-start;
  padding: 10px; color: var(--fg-muted); background: var(--surface-glass);
  border: 1px solid var(--border); border-radius: var(--radius); cursor: pointer;
  font: 11px var(--font); text-align: start;
}
.scope-filter strong { color: var(--fg); font-size: 16px; }
.scope-filter:hover, .scope-filter[aria-pressed="true"] { border-color: var(--accent-border); }
.scope-filter[aria-pressed="true"] strong { color: var(--accent); }
.table-head, .row-main { gap: 6px; }

@media (max-width: 640px) {
  .apps-page { padding: 12px; gap: 12px; }
  .filter-row { flex-direction: column; align-items: stretch; }
  .search-wrap { max-width: 100%; }
  .table-head, .row-main { grid-template-columns: 39px 38px minmax(0, 1fr) minmax(55px, 1fr) auto; padding-inline: 8px; }
  .col-process { display: none; }
  .kill-btn { padding-inline: 4px; }
}
</style>
