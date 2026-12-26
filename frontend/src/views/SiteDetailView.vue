<template>
  <div class="detail-page">
    <div v-if="loading" class="state-msg">{{ t('ui.loading') }}</div>
    <div v-else-if="!site">
      <router-link to="/sites" class="back-link">{{ t('ui.sites') }}</router-link>
      <p class="state-msg error" role="alert">{{ loadError }}</p>
    </div>

    <template v-else>
      <!-- Header -->
      <div class="detail-header">
        <div class="breadcrumb">
          <router-link to="/sites" class="back-link">{{ t('ui.sites') }}</router-link>
          <span class="sep">/</span>
          <span class="site-name-crumb">{{ site.name }}</span>
        </div>

        <div class="header-right">
          <button class="delete-btn" :disabled="deleting" @click="confirmDelete">{{ t('ui.remove_site') }}</button>
        </div>
      </div>

      <!-- Status bar -->
      <div class="status-bar">
        <span :class="['type-badge', `type-${site.type}`]">{{ site.type }}</span>
        <span :class="['status-dot', statusClass(site.status?.status)]" />
        <span class="status-text">{{ site.status?.status ?? 'unknown' }}</span>
        <span v-if="site.status?.uptime" class="meta">· {{ site.status.uptime }}</span>
        <span v-if="site.status?.pid" class="meta">{{ t('ui.pid') }} {{ site.status.pid }}</span>
        <span class="meta-sep">·</span>
        <span class="svc-badge">{{ site.service_manager }}</span>
        <span class="svc-name">{{ site.service_name }}</span>
      </div>

      <!-- Actions -->
      <div class="actions-row">
        <button
          v-for="act in (['start', 'stop', 'restart'] as const)"
          :key="act"
          :class="['action-btn', `action-${act}`]"
          :disabled="actionLoading === act"
          @click="confirmAction(act)"
        >{{ actionLoading === act ? '…' : t(`docker.${act}`) }}</button>

        <span v-if="actionOutput" class="action-output">{{ actionOutput }}</span>
      </div>

      <!-- Tabs -->
      <div class="tabs">
        <button
          v-for="tab in tabs"
          :key="tab"
          :class="['tab-btn', { active: activeTab === tab }]"
          @click="activeTab = tab"
        >{{ tab === 'logs' ? t('nav.logs') : t('ui.config_file') }}</button>
      </div>

      <!-- Tab content -->
      <div class="tab-content">
        <LogViewer
          v-if="activeTab === 'logs'"
          :site-id="site.id"
          :log-path="site.log_paths[0] ?? null"
        />
        <ConfigEditor
          v-else-if="activeTab === 'config'"
          :site-id="site.id"
          :config-path="site.config_file_path"
        />
      </div>
    </template>

  </div>
</template>

<script setup lang="ts">
import { ref, onMounted } from 'vue'
import { useRoute, useRouter } from 'vue-router'
import { isAxiosError } from 'axios'
import { sitesApi } from '@/api'
import { useSitesStore } from '@/stores/sites'
import { useDialogStore } from '@/stores/dialog'
import LogViewer from '@/components/sites/LogViewer.vue'
import ConfigEditor from '@/components/sites/ConfigEditor.vue'
import type { SiteResponse, SiteAction } from '@/types/sites'
import { useLocaleStore } from '@/stores/locale'

const { t } = useLocaleStore()


const route = useRoute()
const router = useRouter()
const store = useSitesStore()
const dialog = useDialogStore()

const site = ref<SiteResponse | null>(null)
const loading = ref(true)
const loadError = ref('')
const actionLoading = ref<string | null>(null)
const actionOutput = ref('')
const activeTab = ref<'logs' | 'config'>('logs')
const tabs = ['logs', 'config'] as const
const deleting = ref(false)

async function loadSite() {
  loading.value = true
  try {
    const res = await sitesApi.get(route.params.id as string)
    site.value = res.data
  } catch (error) {
    site.value = null
    loadError.value = t(isAxiosError(error) && error.response?.status === 404 ? 'ui.site_not_found' : 'ui.failed_to_load_site')
  } finally {
    loading.value = false
  }
}

const ACTION_CONFIRM: Record<'start' | 'stop' | 'restart', { title: string; message: (name: string) => string; confirmLabel: string; variant: 'primary' | 'danger' }> = {
  start: { title: t('ui.start_site'), message: (name) => `Start "${name}"?`, confirmLabel: t('docker.start'), variant: 'primary' },
  stop: { title: t('ui.stop_site'), message: (name) => `Stop "${name}"? This will take the site offline.`, confirmLabel: t('docker.stop'), variant: 'danger' },
  restart: { title: t('ui.restart_site'), message: (name) => `Restart "${name}"? This will briefly take it offline.`, confirmLabel: t('docker.restart'), variant: 'primary' },
}

async function confirmAction(act: SiteAction) {
  if (!site.value) return
  const cfg = ACTION_CONFIRM[act]
  const confirmed = await dialog.confirm({
    title: cfg.title,
    message: cfg.message(site.value.name),
    confirmLabel: cfg.confirmLabel,
    variant: cfg.variant,
  })
  if (!confirmed) return
  await runAction(act)
}

async function runAction(act: SiteAction) {
  if (!site.value) return
  actionLoading.value = act
  actionOutput.value = ''
  try {
    const res = await sitesApi.action(site.value.id, act)
    actionOutput.value = res.data.success ? '✓' : res.data.output.slice(0, 80)
    // Refresh status
    const updated = await sitesApi.get(site.value.id)
    site.value = updated.data
  } finally {
    actionLoading.value = null
    setTimeout(() => { actionOutput.value = '' }, 3000)
  }
}

function statusClass(s?: string) {
  if (s === 'active') return 'dot-green'
  if (s === 'failed') return 'dot-red'
  if (s === 'inactive') return 'dot-gray'
  return 'dot-yellow'
}

async function confirmDelete() {
  if (!site.value) return
  deleting.value = true
  try {
    if (await store.confirmRemoveSite(site.value)) await router.push('/sites')
  } finally {
    deleting.value = false
  }
}

onMounted(() => loadSite())
</script>

<style scoped>
.detail-page {
  padding: 20px;
  display: flex;
  flex-direction: column;
  gap: 14px;
  height: 100%;
  box-sizing: border-box;
}

.state-msg { font-size: 12px; color: var(--fg-muted); padding: 40px 0; text-align: center; }
.state-msg.error { color: var(--danger); }

/* Header */
.detail-header { display: flex; align-items: center; justify-content: space-between; }
.breadcrumb { display: flex; align-items: center; gap: 6px; font-size: 12px; min-width: 0; }
.back-link { color: var(--fg-muted); text-decoration: none; transition: color var(--transition); flex-shrink: 0; }
.back-link:hover { color: var(--accent); }
.sep { color: var(--fg-dim); flex-shrink: 0; }
.site-name-crumb {
  color: var(--fg); font-weight: 600;
  min-width: 0; overflow: hidden; white-space: nowrap; text-overflow: ellipsis;
}
.delete-btn {
  background: none; border: 1px solid var(--border); color: var(--fg-dim);
  font-family: var(--font); font-size: 10px; padding: 3px 10px; border-radius: 3px;
  cursor: pointer; transition: all var(--transition);
}
.delete-btn:hover { border-color: var(--danger); color: var(--danger); }

/* Status bar */
.status-bar { display: flex; align-items: center; gap: 6px; flex-wrap: wrap; }
.type-badge {
  font-size: 9px; font-weight: 700; letter-spacing: 0.08em; text-transform: uppercase;
  padding: 2px 7px; border-radius: 3px; flex-shrink: 0;
}
.type-nginx     { background: color-mix(in srgb, var(--info) 12%, transparent); color: var(--info); border: 1px solid color-mix(in srgb, var(--info) 35%, transparent); }
.type-python    { background: var(--warning-dim); color: var(--warning); border: 1px solid color-mix(in srgb, var(--warning) 35%, transparent); }
.type-wordpress { background: color-mix(in srgb, var(--teal) 12%, transparent); color: var(--teal); border: 1px solid color-mix(in srgb, var(--teal) 35%, transparent); }
.type-nodejs    { background: var(--accent-dim); color: var(--accent); border: 1px solid var(--accent-border); }

.status-dot { width: 6px; height: 6px; border-radius: 50%; flex-shrink: 0; }
.dot-green  { background: var(--accent); box-shadow: 0 0 4px var(--accent); }
.dot-red    { background: var(--danger); }
.dot-gray   { background: var(--fg-dim); }
.dot-yellow { background: var(--warning); }
.status-text { font-size: 11px; color: var(--fg-muted); }
.meta { font-size: 10px; color: var(--fg-dim); }
.meta-sep { color: var(--fg-dim); }
.svc-badge {
  font-size: 9px; text-transform: uppercase; letter-spacing: 0.06em;
  padding: 1px 5px; border-radius: 2px;
  background: var(--bg-badge); color: var(--fg-dim); border: 1px solid var(--border);
}
.svc-name { font-size: 11px; color: var(--fg-muted); overflow-wrap: anywhere; }

/* Actions */
.actions-row { display: flex; align-items: center; gap: 6px; }
.action-btn {
  background: none; border: 1px solid var(--border); color: var(--fg-dim);
  font-family: var(--font); font-size: 10px; padding: 4px 16px;
  border-radius: 3px; cursor: pointer; transition: all var(--transition);
  text-transform: capitalize;
}
.action-btn:disabled { opacity: 0.4; cursor: not-allowed; }
.action-start:hover:not(:disabled)   { border-color: var(--accent); color: var(--accent); }
.action-stop:hover:not(:disabled)    { border-color: var(--danger); color: var(--danger); }
.action-restart:hover:not(:disabled) { border-color: var(--warning); color: var(--warning); }
.action-output { font-size: 11px; color: var(--fg-muted); }

/* Tabs */
.tabs { display: flex; gap: 2px; border-bottom: 1px solid var(--border); }
.tab-btn {
  background: none; border: none; border-bottom: 2px solid transparent;
  color: var(--fg-dim); font-family: var(--font); font-size: 11px;
  padding: 6px 14px; cursor: pointer; transition: all var(--transition);
  margin-bottom: -1px;
}
.tab-btn:hover { color: var(--fg-muted); }
.tab-btn.active { color: var(--accent); border-bottom-color: var(--accent); }

/* Tab content */
.tab-content { flex: 1; min-height: 0; display: flex; flex-direction: column; }
.tab-content > * { flex: 1; min-height: 0; }


@media (max-width: 640px) {
  .detail-page { padding: 12px; gap: 10px; }
  .status-bar { gap: 5px; }
  .actions-row { flex-wrap: wrap; }
  .action-btn { flex: 1; text-align: center; padding: 7px 8px; }
}
</style>
