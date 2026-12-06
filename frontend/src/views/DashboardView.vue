<template>
  <div class="dashboard" :class="{ 'edit-active': editMode }">
    <p v-if="!metrics.latest" class="metrics-status" role="status">
      {{ t('ui.connecting_to_live_metrics_your_stats_will_appear_when') }}
    </p>
    <p v-else-if="!metrics.connected" class="metrics-status" role="status">
      {{ t('ui.live_metrics_disconnected_reconnecting_displaying_the_last_received_values') }}
    </p>

    <!-- Edit toolbar -->
    <Transition name="toolbar">
      <div v-if="editMode" class="edit-toolbar">
        <span class="edit-hint">
          {{ compactEditor ? t('ui.drag_or_use_arrow_keys_to_reorder_to_remove') : t('ui.drag_to_move_corners_to_resize_arrow_keys_move') }}
        </span>
        <select v-if="hiddenWidgets.length" class="tb-add" @change="onAddWidget($event)">
          <option value="">{{ t('ui.add_widget') }}</option>
          <option v-for="w in hiddenWidgets" :key="w.id" :value="w.id">{{ WIDGET_LABELS[w.id] }}</option>
        </select>
        <button class="tb-btn" @click="resetLayout">{{ t('ui.reset') }}</button>
        <button class="tb-btn tb-done" @click="exitEdit">{{ t('ui.done') }}</button>
      </div>
    </Transition>

    <!-- Edit button (normal mode) -->
    <button
      v-if="!editMode && metrics.latest"
      ref="editButtonEl"
      class="edit-fab"
      :aria-label="t('ui.edit_dashboard_layout')"
      @click="enterEdit"
    >
      ⊞
    </button>

    <div v-if="!metrics.latest && visibleWidgets.length === 0" class="loading">
      <span class="loading-dot" /><span class="loading-dot" /><span class="loading-dot" />
      <span class="loading-text">{{ t('logs.connecting') }}</span>
    </div>


    <div v-else-if="layoutStore.automatic && !editMode" class="auto-layout">
      <section v-for="group in automaticGroups" :key="group.label" class="auto-group" :class="`items-${group.widgets.length}`" :aria-label="group.label">
        <div v-for="w in group.widgets" :key="w.id" class="grid-item" :class="w.id">
          <div class="widget-body"><component :is="w.comp" v-bind="w.props" /></div>
        </div>
      </section>
    </div>

    <!-- ── Unified grid (normal + edit mode) ── -->
    <div
      v-else
      ref="gridEl"
      class="grid"
      dir="ltr"
      :class="{ 'grid-edit': editMode }"
    >
      <div
        v-for="w in sortedWidgets"
        :key="w.id"
        class="grid-item"
        :class="[w.id, { 'edit-widget': editMode, 'is-active': editMode && drag?.id === w.id }]"
        :style="gridItemStyle(w.id)"
        :role="editMode ? 'group' : undefined"
        :tabindex="editMode ? 0 : undefined"
        :aria-label="editMode ? t('ui.edit_value_widget_arrow_keys_move_shift_plus_arrow', { value: WIDGET_LABELS[w.id] }) : undefined"
        @pointerdown="editMode ? startDrag(w.id, $event) : undefined"
        @keydown="editMode ? onWidgetKeydown(w.id, $event) : undefined"
      >
        <div class="widget-body" :dir="isRtl ? 'rtl' : 'ltr'" :class="{ 'no-pe': editMode }">
          <component :is="w.comp" v-bind="w.props" />
        </div>
        <template v-if="editMode">
          <span class="handle tl" aria-hidden="true" @pointerdown.stop.prevent="startResize(w.id, 'tl', $event)" />
          <span class="handle tr" aria-hidden="true" @pointerdown.stop.prevent="startResize(w.id, 'tr', $event)" />
          <span class="handle bl" aria-hidden="true" @pointerdown.stop.prevent="startResize(w.id, 'bl', $event)" />
          <span class="handle br" aria-hidden="true" @pointerdown.stop.prevent="startResize(w.id, 'br', $event)" />
          <button
            class="widget-remove"
            :aria-label="t('ui.remove_value_from_dashboard', { value: WIDGET_LABELS[w.id] })"
            @pointerdown.stop.prevent
            @click.stop="layoutStore.toggleHidden(w.id)"
          >×</button>
        </template>
      </div>
    </div>

  </div>
</template>

<script setup lang="ts">
import { computed, nextTick, onMounted, onUnmounted, ref, watch, watchEffect } from 'vue'
import CpuWidget from '@/components/widgets/CpuWidget.vue'
import RamWidget from '@/components/widgets/RamWidget.vue'
import GpuWidget from '@/components/widgets/GpuWidget.vue'
import DiskWidget from '@/components/widgets/DiskWidget.vue'
import NetworkWidget from '@/components/widgets/NetworkWidget.vue'
import ProcessListWidget from '@/components/widgets/ProcessListWidget.vue'
import SystemWidget from '@/components/widgets/SystemWidget.vue'
import CpuTempWidget from '@/components/widgets/CpuTempWidget.vue'
import HistoryWidget from '@/components/widgets/HistoryWidget.vue'
import BandwidthWidget from '@/components/widgets/BandwidthWidget.vue'
import BookmarksWidget from '@/components/widgets/BookmarksWidget.vue'
import SiteTrafficWidget from '@/components/widgets/SiteTrafficWidget.vue'
import { useMetricsStore } from '@/stores/metrics'
import { useWebSocket } from '@/composables/useWebSocket'
import { useLayoutStore, type WidgetId } from '@/stores/layout'
import { metricsApi, type HistoryPoint } from '@/api/index'

// ── Metrics ────────────────────────────────────────────────────────────────────

const metrics = useMetricsStore()
const { sendPrefs } = useWebSocket()
const historyPoints = ref<HistoryPoint[]>([])

onMounted(async () => {
  layoutStore.loadRemote()
  try {
    const { data } = await metricsApi.history()
    const points = new Map([...data, ...historyPoints.value].map(point => [point.ts, point]))
    historyPoints.value = [...points.values()].sort((a, b) => a.ts - b.ts).slice(-300)
  } catch { /* ignore */ }
})

watch(() => metrics.latest, snapshot => {
  if (!snapshot) return
  const history = historyPoints.value
  if (history.length && history[history.length - 1].ts >= snapshot.ts) return
  history.push({
    ts: snapshot.ts,
    cpu: snapshot.cpu.aggregate,
    mem: snapshot.memory.percent,
    gpu: snapshot.gpu.available && snapshot.gpu.devices.length
      ? snapshot.gpu.devices[0].utilization_percent
      : null,
  })
  if (history.length > 300) history.shift()
}, { immediate: true })

function onSortChange(sort: 'cpu' | 'memory') {
  sendPrefs(sort, metrics.processLimit)
}

// ── Layout store ───────────────────────────────────────────────────────────────

const layoutStore = useLayoutStore()

// ── Edit mode ─────────────────────────────────────────────────────────────────

const editMode = ref(false)
const gridEl = ref<HTMLElement | null>(null)
const editButtonEl = ref<HTMLButtonElement | null>(null)
const gridW = ref(0)

// Grid constants — must match CSS (.grid { grid-auto-rows: 30px; gap: 6px })
const COLS = 12
const ROW_H = 30
const GAP = 6
const MIN_W = 3
const MIN_H = 3

// cellW is only used for drag-delta snapping; CSS grid handles actual sizing
const compactEditor = computed(() => gridW.value <= 900)

const cellW = computed(() => {
  const w = gridW.value || 1200
  return (w - GAP * (COLS - 1)) / COLS
})

// Single placement function used by both normal and edit mode
function gridItemStyle(id: WidgetId) {
  const p = layoutStore.layout[id]
  return {
    gridColumn: `${p.col + 1} / span ${p.w}`,
    gridRow: `${p.row + 1} / span ${p.h}`,
  }
}

// ── Drag / resize ─────────────────────────────────────────────────────────────

interface DragState {
  type: 'drag' | 'resize'
  id: WidgetId
  corner?: 'tl' | 'tr' | 'bl' | 'br'
  mx0: number; my0: number
  col0: number; row0: number; w0: number; h0: number
}

const drag = ref<DragState | null>(null)

function startDrag(id: WidgetId, event: PointerEvent) {
  if (!event.isPrimary || event.button !== 0) return
  const target = event.target as HTMLElement
  if (target.closest('button, input, select, textarea, a')) return
  event.preventDefault()
  const p = layoutStore.layout[id]
  drag.value = {
    type: 'drag', id,
    mx0: event.clientX, my0: event.clientY,
    col0: p.col, row0: p.row, w0: p.w, h0: p.h,
  }
}

function startResize(id: WidgetId, corner: 'tl' | 'tr' | 'bl' | 'br', event: PointerEvent) {
  if (!event.isPrimary || event.button !== 0) return
  const p = layoutStore.layout[id]
  drag.value = {
    type: 'resize', id, corner,
    mx0: event.clientX, my0: event.clientY,
    col0: p.col, row0: p.row, w0: p.w, h0: p.h,
  }
}

// Returns true if `pos` for widget `id` would overlap any OTHER visible widget.
function hasOverlap(id: WidgetId, pos: { col: number; row: number; w: number; h: number }): boolean {
  const visibleIds = new Set(visibleWidgets.value.map(w => w.id))
  for (const [otherId, other] of Object.entries(layoutStore.layout) as [WidgetId, { col: number; row: number; w: number; h: number }][]) {
    if (otherId === id || !visibleIds.has(otherId)) continue
    const noOverlap =
      pos.col + pos.w <= other.col ||
      other.col + other.w <= pos.col ||
      pos.row + pos.h <= other.row ||
      other.row + other.h <= pos.row
    if (!noOverlap) return true
  }
  return false
}

function swapCompactWidget(id: WidgetId, direction: number): boolean {
  const items = sortedWidgets.value
  const index = items.findIndex((item) => item.id === id)
  const target = Math.max(0, Math.min(items.length - 1, index + direction))
  if (index < 0 || target === index) return false
  const otherId = items[target].id
  const current = { ...layoutStore.layout[id] }
  const other = { ...layoutStore.layout[otherId] }
  layoutStore.update(id, other)
  layoutStore.update(otherId, current)
  return true
}

function onPointerMove(e: PointerEvent) {
  const d = drag.value
  if (!d) return

  if (compactEditor.value) {
    if (d.type !== 'drag') return
    const steps = Math.round((e.clientY - d.my0) / 72)
    if (steps && swapCompactWidget(d.id, steps)) {
      d.my0 = e.clientY
    }
    return
  }

  const cw = cellW.value
  const dcol = Math.round((e.clientX - d.mx0) / (cw + GAP))
  const drow = Math.round((e.clientY - d.my0) / (ROW_H + GAP))

  if (d.type === 'drag') {
    const proposed = {
      col: Math.max(0, Math.min(COLS - d.w0, d.col0 + dcol)),
      row: Math.max(0, d.row0 + drow),
      w: d.w0, h: d.h0,
    }
    if (!hasOverlap(d.id, proposed))
      layoutStore.update(d.id, { col: proposed.col, row: proposed.row })
    return
  }

  // Resize — build the full proposed rect then check overlap before committing
  let proposed: { col: number; row: number; w: number; h: number }

  switch (d.corner) {
    case 'br':
      proposed = {
        col: d.col0, row: d.row0,
        w: Math.max(MIN_W, Math.min(COLS - d.col0, d.w0 + dcol)),
        h: Math.max(MIN_H, d.h0 + drow),
      }
      break
    case 'bl': {
      const nc = Math.max(0, Math.min(d.col0 + d.w0 - MIN_W, d.col0 + dcol))
      proposed = { col: nc, row: d.row0, w: d.w0 + d.col0 - nc, h: Math.max(MIN_H, d.h0 + drow) }
      break
    }
    case 'tr': {
      const nr = Math.max(0, Math.min(d.row0 + d.h0 - MIN_H, d.row0 + drow))
      proposed = {
        col: d.col0, row: nr,
        w: Math.max(MIN_W, Math.min(COLS - d.col0, d.w0 + dcol)),
        h: d.h0 + d.row0 - nr,
      }
      break
    }
    case 'tl': {
      const nc = Math.max(0, Math.min(d.col0 + d.w0 - MIN_W, d.col0 + dcol))
      const nr = Math.max(0, Math.min(d.row0 + d.h0 - MIN_H, d.row0 + drow))
      proposed = { col: nc, row: nr, w: d.w0 + d.col0 - nc, h: d.h0 + d.row0 - nr }
      break
    }
    default: return
  }

  if (!hasOverlap(d.id, proposed)) layoutStore.update(d.id, proposed)
  // If overlap: keep current position — widget stays at last valid spot
}

function finishPointerEdit() {
  if (drag.value) {
    layoutStore.save()
    drag.value = null
  }
}

async function enterEdit() {
  if (layoutStore.automatic) layoutStore.setAutomatic(false)
  editMode.value = true
  window.addEventListener('pointermove', onPointerMove)
  window.addEventListener('pointerup', finishPointerEdit)
  window.addEventListener('pointercancel', finishPointerEdit)
  await nextTick()
  if (gridEl.value) {
    gridW.value = gridEl.value.clientWidth
    gridEl.value.querySelector<HTMLElement>('.grid-item')?.focus()
  }
}

async function exitEdit() {
  editMode.value = false
  drag.value = null
  window.removeEventListener('pointermove', onPointerMove)
  window.removeEventListener('pointerup', finishPointerEdit)
  window.removeEventListener('pointercancel', finishPointerEdit)
  await nextTick()
  editButtonEl.value?.focus()
}

function onWidgetKeydown(id: WidgetId, event: KeyboardEvent) {
  const deltas: Record<string, [number, number]> = {
    ArrowLeft: [-1, 0], ArrowRight: [1, 0], ArrowUp: [0, -1], ArrowDown: [0, 1],
  }
  const delta = deltas[event.key]
  if (!delta) return
  event.preventDefault()
  const [dx, dy] = delta
  if (compactEditor.value) {
    if (!event.shiftKey && swapCompactWidget(id, dy || dx)) layoutStore.save()
    return
  }
  const current = layoutStore.layout[id]
  const proposed = event.shiftKey
    ? {
        col: current.col,
        row: current.row,
        w: Math.max(MIN_W, Math.min(COLS - current.col, current.w + dx)),
        h: Math.max(MIN_H, current.h + dy),
      }
    : {
        col: Math.max(0, Math.min(COLS - current.w, current.col + dx)),
        row: Math.max(0, current.row + dy),
        w: current.w,
        h: current.h,
      }
  if (!hasOverlap(id, proposed)) {
    layoutStore.update(id, proposed)
    layoutStore.save()
  }
}

function resetLayout() {
  layoutStore.reset()
}

// ResizeObserver keeps cellW accurate as the window resizes in edit mode
let ro: ResizeObserver | null = null
onMounted(() => {
  ro = new ResizeObserver(entries => {
    if (editMode.value) gridW.value = entries[0].contentRect.width
  })
})
onUnmounted(() => {
  ro?.disconnect()
  window.removeEventListener('pointermove', onPointerMove)
  window.removeEventListener('pointerup', finishPointerEdit)
  window.removeEventListener('pointercancel', finishPointerEdit)
})

// Attach/detach ResizeObserver when edit-grid mounts
import { useLocaleStore } from '@/stores/locale'

const locale = useLocaleStore()
const { t } = locale
const isRtl = computed(() => locale.locale === 'ar' || locale.locale === 'ur')

watchEffect(() => {
  if (editMode.value && gridEl.value && ro) {
    ro.observe(gridEl.value)
    gridW.value = gridEl.value.clientWidth
  } else if (!editMode.value && ro) {
    ro.disconnect()
  }
})

// ── Widget configs for edit mode ───────────────────────────────────────────────

const WIDGET_LABELS = computed<Record<WidgetId, string>>(() => ({
  bookmarks: t('ui.bookmarks'), siteTraffic: t('ui.site_traffic'), cpu: 'CPU', ram: 'RAM', gpu: 'GPU',
  system: t('ui.system'), disk: t('widgets.disk'), network: t('widgets.network'),
  cpuTemp: t('widgets.cpuTemp'), bandwidth: t('widgets.bandwidth'),
  history: t('widgets.history'), processes: t('widgets.processes'),
}))

// Widgets whose data is currently available, regardless of user show/hide choice
const eligibleWidgets = computed(() => {
  const m = metrics.latest
  const always = [
    { id: 'bookmarks' as WidgetId, comp: BookmarksWidget, props: {}, show: true },
    { id: 'siteTraffic' as WidgetId, comp: SiteTrafficWidget, props: {}, show: true },
  ]
  if (!m) return always.filter(w => w.show)
  return [
    ...always,
    { id: 'cpu'       as WidgetId, comp: CpuWidget,         props: { cpu: m.cpu, history: metrics.cpuHistory },                                              show: true },
    { id: 'ram'       as WidgetId, comp: RamWidget,         props: { mem: m.memory, history: metrics.memHistory },                                           show: true },
    { id: 'gpu'       as WidgetId, comp: GpuWidget,         props: { gpu: m.gpu, history: metrics.gpuHistory },                                              show: m.gpu.available },
    { id: 'system'    as WidgetId, comp: SystemWidget,      props: { system: m.system, sampleTs: m.ts },                                                         show: true },
    { id: 'disk'      as WidgetId, comp: DiskWidget,        props: { disks: m.disks },                                                                       show: true },
    { id: 'network'   as WidgetId, comp: NetworkWidget,     props: { network: m.network, rxHistory: metrics.netRxHistory, txHistory: metrics.netTxHistory },  show: true },
    { id: 'cpuTemp'   as WidgetId, comp: CpuTempWidget,     props: { temps: m.cpu.temps },                                                                   show: m.cpu.temps.length > 0 },
    { id: 'bandwidth' as WidgetId, comp: BandwidthWidget,   props: { network: m.network },                                                                   show: true },
    { id: 'history'   as WidgetId, comp: HistoryWidget,     props: { points: historyPoints.value },                                                          show: true },
    { id: 'processes' as WidgetId, comp: ProcessListWidget, props: { processes: m.processes, onSortChange },                                                  show: true },
  ].filter(w => w.show)
})

const visibleWidgets = computed(() =>
  eligibleWidgets.value.filter(w => !layoutStore.hidden.has(w.id)),
)

const hiddenWidgets = computed(() =>
  eligibleWidgets.value.filter(w => layoutStore.hidden.has(w.id)),
)

function onAddWidget(e: Event) {
  const select = e.target as HTMLSelectElement
  const id = select.value as WidgetId
  if (id) layoutStore.toggleHidden(id)
  select.value = ''
}

// Groups preserve reading order, while CSS chooses one, two, or three columns.
// Automatic placement never writes coordinates into the saved manual layout.
const autoGroups = computed(() => [
  { label: t('ui.compute'), ids: ['cpu', 'ram', 'gpu'] },
  { label: t('ui.system_and_cooling'), ids: ['system', 'cpuTemp', 'bandwidth'] },
  { label: t('ui.storage_and_traffic'), ids: ['disk', 'network', 'siteTraffic'] },
  { label: t('widgets.history'), ids: ['history'] },
  { label: t('widgets.processes'), ids: ['processes'] },
  { label: t('ui.bookmarks'), ids: ['bookmarks'] },
] as const)
const automaticGroups = computed(() => autoGroups.value.map(group => ({
  label: group.label,
  widgets: group.ids.flatMap(id => visibleWidgets.value.filter(w => w.id === id)),
})).filter(group => group.widgets.length))

// Sort by row then col so tab order matches visual order
const sortedWidgets = computed(() =>
  visibleWidgets.value.slice().sort((a, b) => {
    const la = layoutStore.layout[a.id]
    const lb = layoutStore.layout[b.id]
    return la.row !== lb.row ? la.row - lb.row : la.col - lb.col
  })
)
</script>

<style scoped>
.metrics-status {
  color: var(--fg-muted);
  margin: 0 0 12px;
}
.dashboard { padding: 12px; position: relative; }
.edit-active { padding-top: 0; }

/* Loading */
.loading { display: flex; align-items: center; justify-content: center; height: 200px; gap: 6px; color: var(--fg-dim); font-size: 12px; }
.loading-dot { width: 6px; height: 6px; background: var(--accent); border-radius: 50%; animation: pulse 1s ease infinite; }
.loading-dot:nth-child(2) { animation-delay: 0.2s; }
.loading-dot:nth-child(3) { animation-delay: 0.4s; }
@keyframes pulse { 0%, 100% { opacity: 1; } 50% { opacity: 0.1; } }
.loading-text { margin-left: 8px; }

/* Shared grid — used in both normal and edit mode */
.grid {
  display: grid;
  grid-template-columns: repeat(12, 1fr);
  grid-auto-rows: 30px;
  gap: 6px;
}
.grid-item { min-width: 0; overflow: hidden; }

/* Automatic groups use natural card heights and the actual content width. */
.auto-layout { display: flex; flex-direction: column; gap: 12px; }
.auto-group { display: grid; grid-template-columns: repeat(3, minmax(0, 1fr)); gap: 12px; }
.auto-group.items-2 { grid-template-columns: repeat(2, minmax(0, 1fr)); }
.auto-group.items-1 { grid-template-columns: minmax(0, 1fr); }
.auto-layout .grid-item { overflow: visible; }
.auto-layout .widget-body { height: 100%; overflow: visible; }
.auto-layout .widget-body :deep(.card-body) { flex: 1 0 auto; overflow: visible; }
.auto-layout .history :deep(.chart-area) { flex: none; height: 150px; }
@container (max-width: 1100px) {
  .auto-group.items-3 { grid-template-columns: repeat(2, minmax(0, 1fr)); }
  .auto-group.items-3 > :last-child { grid-column: 1 / -1; }
}
@container (max-width: 700px) {
  .auto-group.items-3, .auto-group.items-2 { grid-template-columns: minmax(0, 1fr); }
}

/* Below 900px of actual content width the drag/resize grid gives way to a
   natural single-column stack. Each widget sizes to its own content (via its
   own flex/min-height + container queries) instead of a fixed pixel grid cell
   — no per-widget overrides needed here.
   This is a @container query (see above) rather than @media so it reacts to
   the space actually left after the sidebar, not the window width — a plain
   viewport media query here under-triggers by ~180px and lets widgets get
   squeezed instead of stacking. */
@container (max-width: 900px) {
  .grid { grid-auto-rows: auto; }
  .grid-item { grid-column: 1 / -1 !important; grid-row: auto !important; overflow: visible; }
  .widget-body { height: auto !important; overflow: visible; }
  .widget-body :deep(.card) { height: auto !important; }
  .widget-body :deep(.card-body) {
    flex: none !important;
    overflow: auto !important;
  }
  .grid-edit .handle { display: none; }
}

@media (max-width: 640px) {
  .dashboard { padding: 8px; padding-bottom: 80px; }
  .edit-fab { bottom: 16px; right: 16px; }
  .edit-toolbar { padding: 8px 10px; gap: 8px; }
  .edit-hint { font-size: 10px; }
}

/* Edit mode overlay on the same grid */
.grid-edit { user-select: none; touch-action: none; }
.grid-edit .grid-item {
  overflow: visible;   /* allow resize handles to extend outside the cell */
  position: relative;
  border: 1.5px dashed var(--accent-border);
  border-radius: var(--radius);
  box-sizing: border-box;
  cursor: move;
  transition: box-shadow 80ms, border-color 80ms;
}
.grid-edit .grid-item:hover { border-color: var(--accent); }
.grid-edit .grid-item:focus-visible {
  outline: 2px solid var(--accent);
  outline-offset: 2px;
  border-color: var(--accent);
}
.grid-edit .grid-item.is-active {
  border-color: var(--accent);
  box-shadow: 0 0 0 2px var(--accent-border), var(--shadow-card-hover);
  z-index: 20;
}

/* Edit FAB */
.edit-fab {
  position: fixed;
  bottom: 20px;
  right: 20px;
  z-index: 50;
  background: var(--bg-card);
  border: 1px solid var(--border);
  color: var(--fg-muted);
  font-family: var(--font);
  font-size: 18px;
  width: 40px;
  height: 40px;
  border-radius: 50%;
  cursor: pointer;
  display: flex;
  align-items: center;
  justify-content: center;
  box-shadow: var(--shadow-card);
  transition: all var(--transition);
}
.edit-fab:hover { border-color: var(--accent-border); color: var(--accent); background: var(--accent-dim); }

/* Edit toolbar */
.edit-toolbar {
  position: sticky;
  top: 0;
  z-index: 40;
  display: flex;
  align-items: center;
  gap: 10px;
  padding: 8px 14px;
  margin-bottom: 10px;
  background: var(--bg-card);
  border: 1px solid var(--accent-border);
  border-radius: var(--radius);
  box-shadow: 0 0 0 1px var(--accent-border);
}
.edit-hint { font-size: 11px; color: var(--fg-muted); flex: 1; }
.tb-btn {
  background: none;
  border: 1px solid var(--border);
  color: var(--fg-muted);
  font-family: var(--font);
  font-size: 11px;
  padding: 4px 14px;
  border-radius: var(--radius-sm);
  cursor: pointer;
  transition: all var(--transition);
}
.tb-btn:hover { border-color: var(--fg-dim); color: var(--fg); }
.tb-done { border-color: var(--accent-border); color: var(--accent); background: var(--accent-dim); }
.tb-done:hover { background: var(--accent-dim); filter: brightness(1.1); }
.tb-add {
  background: var(--bg-input); border: 1px solid var(--border); color: var(--fg);
  font-family: var(--font); font-size: 11px; padding: 4px 10px; border-radius: var(--radius-sm);
  cursor: pointer; outline: none;
}
.tb-add:hover { border-color: var(--fg-dim); }

.toolbar-enter-active, .toolbar-leave-active { transition: opacity 150ms, transform 150ms; }
.toolbar-enter-from, .toolbar-leave-to { opacity: 0; transform: translateY(-6px); }

/* Widget body — always present so card height matches the grid cell in both modes */
.widget-body {
  width: 100%;
  height: 100%;
  overflow: hidden;
  border-radius: calc(var(--radius) - 2px);
}
/* Disable interaction only while editing */
.no-pe { pointer-events: none; }

/* Force BaseCard to fill the cell and flex its body */
.widget-body :deep(.card) {
  height: 100%;
  display: flex;
  flex-direction: column;
}
.widget-body :deep(.card-body) {
  flex: 1;
  display: flex;
  flex-direction: column;
  overflow: auto;
  min-height: 0;
}

/* Corner resize handles */
.handle {
  position: absolute;
  width: 20px;
  height: 20px;
  border-radius: 50%;
  background: var(--accent);
  border: 2px solid var(--bg-card);
  z-index: 10;
  opacity: 0;
  transition: opacity var(--transition), transform var(--transition);
}
.grid-edit .grid-item:hover .handle,
.grid-edit .grid-item:focus-within .handle,
.grid-edit .grid-item.is-active .handle { opacity: 1; }
.handle.tl { top: -10px;    left: -10px;    cursor: nwse-resize; }
.handle.tr { top: -10px;    right: -10px;   cursor: nesw-resize; }
.handle.bl { bottom: -10px; left: -10px;    cursor: nesw-resize; }
.handle.br { bottom: -10px; right: -10px;   cursor: nwse-resize; }
.handle:hover { transform: scale(1.3); }

/* Remove-widget button */
.widget-remove {
  position: absolute;
  top: -14px;
  right: -14px;
  width: 28px;
  height: 28px;
  border-radius: 50%;
  background: var(--bg-card);
  border: 1px solid var(--border);
  color: var(--fg-muted);
  font-family: var(--font);
  font-size: 12px;
  line-height: 1;
  display: flex;
  align-items: center;
  justify-content: center;
  cursor: pointer;
  z-index: 11;
  opacity: 0;
  transition: opacity var(--transition), color var(--transition), border-color var(--transition);
}
.grid-edit .grid-item:hover .widget-remove,
.grid-edit .grid-item:focus-within .widget-remove,
.grid-edit .grid-item.is-active .widget-remove { opacity: 1; }
.widget-remove:hover { color: var(--danger); border-color: var(--danger); }
</style>
