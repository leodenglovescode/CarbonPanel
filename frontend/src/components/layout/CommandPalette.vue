<template>
  <button
    type="button"
    class="cp-trigger"
    :aria-label="t('common.search')"
    aria-haspopup="dialog"
    :aria-expanded="open"
    aria-keyshortcuts="Control+K Meta+K"
    @click="openPalette"
  >
    <FileIcon name="search" />
    <span>{{ t('common.search') }}</span>
  </button>
  <Teleport to="body">
    <div v-if="open" class="cp-overlay" @click.self="close">
      <div
        ref="panelEl"
        class="cp-panel"
        role="dialog"
        aria-modal="true"
        :aria-label="t('ui.command_palette')"
        @keydown="onPanelKeydown"
      >
        <div class="cp-search">
          <input
            ref="inputEl"
            v-model="query"
            class="cp-input"
            enterkeyhint="search"
            :aria-label="t('common.search')"
            :placeholder="t('ui.search_pages_settings_sites_containers')"
            role="combobox"
            aria-autocomplete="list"
            aria-controls="command-palette-results"
            :aria-expanded="open"
            :aria-activedescendant="activeDescendant"
            @keydown="onKeydown"
          />
          <button ref="closeEl" type="button" class="cp-close" :aria-label="t('ui.close_dialog')" @click="close">
            <FileIcon name="close" />
          </button>
        </div>
        <div id="command-palette-results" class="cp-results" role="listbox">
          <template v-for="group in groupedResults" :key="group.label">
            <div class="cp-group-label">{{ group.label }}</div>
            <button
              v-for="item in group.items"
              :key="item.key"
              type="button"
              :id="`command-option-${item.key}`"
              class="cp-item"
              role="option"
              tabindex="-1"
              :aria-selected="isActive(item)"
              :class="{ active: isActive(item) }"
              @mouseenter="hoverIndex = flatIndex(item)"
              @click="select(item)"
            >
              <span class="cp-item-label">{{ item.label }}</span>
              <span v-if="item.sub" class="cp-item-sub">{{ item.sub }}</span>
            </button>
          </template>
          <div v-if="!flatResults.length" class="cp-empty" role="status">{{ t(dynamicLoading ? 'common.loading' : 'ui.no_matches') }}</div>
        </div>
        <div class="cp-footer">
          <span>{{ t('ui.navigate') }}</span><span>{{ t('ui.select') }}</span><span>{{ t('ui.esc_close') }}</span>
        </div>
      </div>
    </div>
  </Teleport>
</template>

<script setup lang="ts">
import { computed, nextTick, onMounted, onUnmounted, ref, watch } from 'vue'
import { useRouter } from 'vue-router'
import { useLocaleStore } from '@/stores/locale'
import { useMetricsStore } from '@/stores/metrics'
import { sitesApi, dockerApi } from '@/api'
import FileIcon from '@/components/ui/FileIcon.vue'

interface PaletteItem {
  key: string
  label: string
  sub?: string
  category: string
  go: () => void
}

const router = useRouter()
const metrics = useMetricsStore()
const { t } = useLocaleStore()

const open = ref(false)
const query = ref('')
const hoverIndex = ref(0)
const inputEl = ref<HTMLInputElement | null>(null)
const closeEl = ref<HTMLButtonElement | null>(null)
const panelEl = ref<HTMLElement | null>(null)
let previousFocus: HTMLElement | null = null
let previousOverflow = ''

const pages = computed<PaletteItem[]>(() => [
  { key: 'page-/', label: t('nav.stats'), category: t('ui.pages'), go: () => router.push('/') },
  { key: 'page-/sites', label: t('nav.sites'), category: t('ui.pages'), go: () => router.push('/sites') },
  { key: 'page-/system-services', label: t('nav.systemServices'), category: t('ui.pages'), go: () => router.push('/system-services') },
  { key: 'page-nas', label: t('ui.raid_lvm_fans'), category: t('ui.pages'), go: () => router.push('/disks#nas-monitor') },
  { key: 'page-/files', label: t('ui.files'), category: t('ui.pages'), go: () => router.push('/files') },
  { key: 'page-/disks', label: t('nav.disks'), category: t('ui.pages'), go: () => router.push('/disks') },
  { key: 'page-/apps', label: t('nav.apps'), category: t('ui.pages'), go: () => router.push('/apps') },
  { key: 'page-/docker', label: t('nav.docker'), category: t('ui.pages'), go: () => router.push('/docker') },
  { key: 'page-/logs', label: t('nav.logs'), category: t('ui.pages'), go: () => router.push('/logs') },
  { key: 'page-/cron', label: t('nav.cron'), category: t('ui.pages'), go: () => router.push('/cron') },
  { key: 'page-/sessions', label: t('nav.sessions'), category: t('ui.pages'), go: () => router.push('/sessions') },
  { key: 'page-/settings', label: t('nav.settings'), category: t('ui.pages'), go: () => router.push('/settings') },
].filter(item => item.key !== 'page-/docker' || metrics.dockerAvailable))

function goSettings(id: string) {
  const hash = `#${id}`
  const current = router.currentRoute.value
  const sameSection = current.path === '/settings' && current.hash === hash
  router.push({ path: '/settings', hash, force: sameSection, replace: sameSection })
}

// ponytail: mirrors SettingsView.vue's navSections — keep in sync if sections change there
const settingsSections = computed<PaletteItem[]>(() => [
  { key: 'set-dashboard', label: t('ui.dashboard_layout_automatic_placement'), category: t('nav.settings'), go: () => goSettings('section-dashboard') },
  { key: 'set-appearance', label: t('settings.appearance'), category: t('nav.settings'), go: () => goSettings('section-appearance') },
  { key: 'set-style', label: t('ui.colors_typography_motion'), category: t('nav.settings'), go: () => goSettings('section-style') },
  { key: 'set-backgrounds', label: t('settings.backgrounds'), category: t('nav.settings'), go: () => goSettings('section-backgrounds') },
  { key: 'set-display', label: t('ui.display'), category: t('nav.settings'), go: () => goSettings('section-display') },
  { key: 'set-frequency', label: t('ui.refresh_rate'), category: t('nav.settings'), go: () => goSettings('section-frequency') },
  { key: 'set-alerts', label: t('ui.alerts'), category: t('nav.settings'), go: () => goSettings('section-alerts') },
  { key: 'set-version', label: t('ui.updates_service_logs'), category: t('nav.settings'), go: () => goSettings('section-version') },
  { key: 'set-2fa', label: '2FA', category: t('nav.settings'), go: () => goSettings('section-2fa') },
  { key: 'set-passkeys', label: t('ui.passkeys'), category: t('nav.settings'), go: () => goSettings('section-passkeys') },
  { key: 'set-account', label: t('settings.account'), category: t('nav.settings'), go: () => goSettings('section-account') },
  { key: 'set-language', label: t('settings.language'), category: t('nav.settings'), go: () => goSettings('section-language') },
  { key: 'set-webhooks', label: t('settings.webhooks'), category: t('nav.settings'), go: () => goSettings('section-webhooks') },
  { key: 'set-devices', label: t('nav.sessions'), category: t('nav.settings'), go: () => goSettings('section-devices') },
  { key: 'set-pairing', label: t('ui.paired_devices'), category: t('nav.settings'), go: () => goSettings('section-pairing') },
  { key: 'set-proxy', label: t('ui.proxy'), category: t('nav.settings'), go: () => goSettings('section-proxy') },
])

const sites = ref<{ id: string; name: string }[]>([])
const containers = ref<{ id: string; name: string }[]>([])
const services = ref<{ service_name: string }[]>([])
const dynamicLoading = ref(false)
let dynamicRequest = 0

async function loadDynamic() {
  const request = ++dynamicRequest
  dynamicLoading.value = true
  sites.value = []
  containers.value = []
  services.value = []
  const [sitesRes, containersRes, servicesRes] = await Promise.allSettled([
    sitesApi.list(),
    metrics.dockerAvailable ? dockerApi.list() : Promise.resolve({ data: [] }),
    sitesApi.listSystemServices(),
  ])
  if (request !== dynamicRequest) return
  if (sitesRes.status === 'fulfilled') sites.value = sitesRes.value.data
  if (containersRes.status === 'fulfilled') containers.value = containersRes.value.data
  if (servicesRes.status === 'fulfilled') services.value = servicesRes.value.data
  dynamicLoading.value = false
}

const dynamicItems = computed<PaletteItem[]>(() => [
  ...sites.value.map((s): PaletteItem => ({
    key: `site-${s.id}`, label: s.name, sub: t('ui.site'), category: t('nav.sites'),
    go: () => router.push({ name: 'site-detail', params: { id: s.id } }),
  })),
  ...(metrics.dockerAvailable ? containers.value : []).map((c): PaletteItem => ({
    key: `container-${c.id}`, label: c.name, sub: t('ui.container'), category: 'Docker',
    go: () => router.push({ name: 'docker', query: { container: c.id } }),
  })),
  ...services.value.map((s): PaletteItem => ({
    key: `service-${s.service_name}`, label: s.service_name, sub: t('ui.service'), category: t('nav.systemServices'),
    go: () => router.push({ name: 'system-services', query: { service: s.service_name } }),
  })),
])

watch(() => metrics.dockerAvailable, () => {
  if (open.value) void loadDynamic()
})

const allItems = computed<PaletteItem[]>(() => [...pages.value, ...settingsSections.value, ...dynamicItems.value])

const matchingItems = computed<PaletteItem[]>(() => {
  const q = query.value.trim().toLowerCase()
  if (!q) return [...pages.value, ...settingsSections.value]
  return allItems.value
    .filter((i) => i.label.toLowerCase().includes(q) || i.category.toLowerCase().includes(q))
    .sort((a, b) => {
      const aStarts = a.label.toLowerCase().startsWith(q) ? 0 : 1
      const bStarts = b.label.toLowerCase().startsWith(q) ? 0 : 1
      return aStarts - bStarts
    })
    .slice(0, 30)
})

const groupedResults = computed(() => {
  const groups = new Map<string, PaletteItem[]>()
  for (const item of matchingItems.value) {
    if (!groups.has(item.category)) groups.set(item.category, [])
    groups.get(item.category)!.push(item)
  }
  return Array.from(groups.entries()).map(([label, items]) => ({ label, items }))
})
const flatResults = computed(() => groupedResults.value.flatMap(group => group.items))

function flatIndex(item: PaletteItem): number {
  return flatResults.value.findIndex((i) => i.key === item.key)
}

function isActive(item: PaletteItem): boolean {
  return flatResults.value[hoverIndex.value]?.key === item.key
}

function select(item: PaletteItem) {
  item.go()
  close()
}

async function openPalette(event?: MouseEvent) {
  if (open.value) return
  previousFocus = (event?.currentTarget ?? document.activeElement) as HTMLElement | null
  previousOverflow = document.body.style.overflow
  document.body.style.overflow = 'hidden'
  open.value = true
  void loadDynamic()
  await nextTick()
  inputEl.value?.focus()
}

async function close() {
  open.value = false
  query.value = ''
  hoverIndex.value = 0
  document.body.style.overflow = previousOverflow
  await nextTick()
  previousFocus?.focus()
  previousFocus = null
}

function onKeydown(e: KeyboardEvent) {
  if (e.isComposing) return
  if (e.key === 'ArrowDown') {
    e.preventDefault()
    hoverIndex.value = Math.max(0, Math.min(hoverIndex.value + 1, flatResults.value.length - 1))
  } else if (e.key === 'ArrowUp') {
    e.preventDefault()
    hoverIndex.value = Math.max(hoverIndex.value - 1, 0)
  } else if (e.key === 'Enter') {
    e.preventDefault()
    const item = flatResults.value[hoverIndex.value]
    if (item) select(item)
  }
}

const activeDescendant = computed(() => {
  const item = flatResults.value[hoverIndex.value]
  return item ? `command-option-${item.key}` : undefined
})

function onPanelKeydown(event: KeyboardEvent) {
  if (event.isComposing) return
  if (event.key === 'Escape') {
    event.preventDefault()
    void close()
    return
  }
  if (event.key !== 'Tab') return
  if (event.shiftKey && document.activeElement === inputEl.value) {
    event.preventDefault()
    closeEl.value?.focus()
  } else if (!event.shiftKey && document.activeElement === closeEl.value) {
    event.preventDefault()
    inputEl.value?.focus()
  }
}

watch(query, () => { hoverIndex.value = 0 })
watch(activeDescendant, () => {
  const active = panelEl.value?.querySelector<HTMLElement>('.cp-item.active')
  active?.scrollIntoView({ block: 'nearest' })
}, { flush: 'post' })

function onGlobalKeydown(e: KeyboardEvent) {
  if (e.key.toLowerCase() === 'k' && (e.metaKey || e.ctrlKey)) {
    e.preventDefault()
    if (open.value) void close()
    else void openPalette()
  }
}

onMounted(() => window.addEventListener('keydown', onGlobalKeydown))
onUnmounted(() => {
  window.removeEventListener('keydown', onGlobalKeydown)
  if (open.value) document.body.style.overflow = previousOverflow
})
</script>

<style scoped>
.cp-trigger, .cp-close {
  display: inline-flex;
  align-items: center;
  justify-content: center;
  flex-shrink: 0;
  gap: 6px;
  color: var(--fg-muted);
  background: none;
  border: 1px solid transparent;
  border-radius: var(--radius-sm);
  cursor: pointer;
  transition: color var(--transition), background var(--transition), border-color var(--transition);
}
.cp-trigger { min-height: 36px; min-width: 36px; padding: 0 8px; font: 11px var(--font); }
.cp-close { width: 40px; height: 40px; margin-inline-end: 4px; }
.cp-trigger:hover, .cp-close:hover { color: var(--fg); background: var(--bg-hover); }
.cp-trigger:focus-visible, .cp-close:focus-visible { border-color: var(--accent-border); }
.cp-trigger svg, .cp-close svg { width: 17px; height: 17px; }

.cp-overlay {
  position: fixed;
  inset: 0;
  z-index: 300;
  background: rgba(0, 0, 0, 0.5);
  display: flex;
  justify-content: center;
  padding: min(12dvh, 96px) 0 12px;
}

.cp-panel {
  width: min(560px, 92vw);
  max-height: 70dvh;
  display: flex;
  flex-direction: column;
  background: color-mix(in srgb, var(--bg-card) 90%, transparent);
  backdrop-filter: blur(14px);
  border: 1px solid var(--border);
  border-radius: var(--radius);
  box-shadow: var(--shadow-card-hover);
  overflow: hidden;
}

.cp-search {
  display: flex;
  align-items: center;
  border-bottom: 1px solid var(--border);
}
.cp-input {
  width: 100%;
  min-width: 0;
  padding: 14px 16px;
  background: none;
  border: none;
  color: var(--fg);
  font-family: var(--font);
  font-size: 14px;
  outline: none;
}
.cp-input::placeholder { color: var(--fg-dim); }

.cp-results { overflow-y: auto; padding: 6px; flex: 1; }

.cp-group-label {
  font-size: 10px; font-weight: 600; text-transform: uppercase; letter-spacing: 0.08em;
  color: var(--fg-dim); padding: 8px 10px 4px;
}

.cp-item {
  width: 100%;
  display: flex;
  align-items: center;
  justify-content: space-between;
  gap: 10px;
  padding: 8px 10px;
  background: none;
  border: none;
  border-radius: var(--radius-sm);
  color: var(--fg);
  font-family: var(--font);
  font-size: 12px;
  text-align: left;
  cursor: pointer;
}
.cp-item.active { background: var(--accent-dim); color: var(--accent); }
.cp-item-label { overflow: hidden; text-overflow: ellipsis; white-space: nowrap; }
.cp-item-sub { font-size: 10px; color: var(--fg-dim); flex-shrink: 0; }
.cp-item.active .cp-item-sub { color: var(--accent); opacity: 0.8; }

.cp-empty { padding: 20px; text-align: center; color: var(--fg-dim); font-size: 12px; }

.cp-footer {
  display: flex; gap: 14px; padding: 8px 14px;
  border-top: 1px solid var(--border);
  font-size: 10px; color: var(--fg-dim);
}

@media (max-width: 640px) {
  .cp-trigger { min-width: 40px; min-height: 40px; }
  .cp-trigger span { display: none; }
  .cp-overlay { padding-top: 12px; }
  .cp-input { font-size: 16px; }
  .cp-item { min-height: 44px; }
}

@media (pointer: coarse) {
  .cp-footer { display: none; }
}
</style>
