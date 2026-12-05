<template>
  <div class="disks-page">
    <div class="page-header">
      <div>
        <h1 class="page-title">{{ t('ui.disk_management') }}</h1>
        <p class="page-subtitle">
          {{ t('ui.count_partition', { count: filteredDisks.length }) }}
          <span v-if="activeTab === 'all'" class="virtual-hint">{{ t('ui.includes_virtual_loop') }}</span>
        </p>
      </div>
      <div class="header-actions">
        <button class="refresh-btn" :disabled="smartBusy" @click="runSmartScan">
          {{ smartBusy ? t('ui.scanning') : t('ui.scan_smart') }}
        </button>
        <button class="refresh-btn" :disabled="loading" @click="load">
          {{ loading ? t('common.refreshing') : t('common.refresh') }}
        </button>
      </div>
    </div>

    <NasMonitor />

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

    <div v-if="loading" class="state-msg">{{ t('common.loading') }}</div>
    <div v-else-if="error" class="state-msg error">{{ error }}</div>
    <div v-else-if="filteredDisks.length === 0" class="state-msg muted">{{ t('ui.no_disks_in_this_filter') }}</div>

    <div v-else class="disk-list">
      <div
        v-for="disk in filteredDisks"
        :key="disk.device + disk.mountpoint"
        class="disk-card"
        :class="{ expanded: expandedKey === diskKey(disk) }"
      >
        <div
          class="disk-main"
          role="button"
          tabindex="0"
          :aria-expanded="expandedKey === diskKey(disk)"
          @click="toggleExpand(disk)"
          @keydown.enter.prevent="toggleExpand(disk)"
          @keydown.space.prevent="toggleExpand(disk)"
        >
          <div class="disk-left">
            <div class="disk-device-row">
              <BrandIcon v-if="disk.smart?.model" :name="disk.smart.model" :size="22" />
              <div class="disk-device">{{ disk.device }}</div>
            </div>
            <div class="disk-meta">
              <span class="meta-badge">{{ disk.fstype }}</span>
              <span :class="['meta-badge', `badge-bus-${disk.bus_type}`]">{{ disk.bus_type }}</span>
              <span v-if="disk.is_removable" class="meta-badge badge-removable">{{ t('ui.removable') }}</span>
              <span
                v-if="disk.smart"
                :class="['meta-badge', smartHealthClass(disk.smart.health)]"
                :title="disk.smart.error || undefined"
              >
                {{ disk.smart.health }}
              </span>
              <span
                v-if="disk.smart?.health_percentage != null"
                :class="['meta-badge', smartScoreClass(disk.smart.health_percentage, disk.smart.health_assessment)]"
                :title="t('ui.estimated_health_expand_for_calculation_details')"
              >
                {{ fmtHealth(disk.smart.health_percentage) }}{{ t('ui.health') }}
              </span>
              <span v-if="disk.smart?.temperature_c != null" class="meta-badge badge-temp">
                {{ disk.smart.temperature_c }}°C
              </span>
            </div>
            <div class="disk-mount-row">
              <span class="disk-mount">→ {{ disk.mountpoint }}</span>
              <span v-if="disk.extra_mounts.length" class="extra-mounts">
                +{{ t('ui.count_more', { count: disk.extra_mounts.length }) }}
              </span>
            </div>
          </div>

          <div class="disk-right">
            <div class="disk-usage-row">
              <span class="usage-numbers">
                <span class="used-val">{{ display.fmtStorage(disk.used_gb) }}</span>
                <span class="sep"> / {{ display.fmtStorage(disk.total_gb) }}</span>
              </span>
              <span :class="['pct-badge', pctClass(disk.usage_percent)]">
                {{ disk.usage_percent.toFixed(1) }}%
              </span>
            </div>
            <div class="bar-track">
              <div
                class="bar-fill"
                :style="{ width: disk.usage_percent + '%', background: barColor(disk.usage_percent) }"
              />
            </div>
            <div class="io-row">
              <span class="io-item io-read">
                <span class="io-arrow">↑</span>
                <span>{{ metricsRead(disk.device).toFixed(2) }} {{ t('ui.mb_s') }}</span>
              </span>
              <span class="io-item io-write">
                <span class="io-arrow">↓</span>
                <span>{{ metricsWrite(disk.device).toFixed(2) }} {{ t('ui.mb_s') }}</span>
              </span>
            </div>
          </div>

          <div class="expand-arrow" :class="{ rotated: expandedKey === diskKey(disk) }">›</div>
        </div>

        <Transition name="expand">
          <div v-if="expandedKey === diskKey(disk)" class="disk-expanded">

            <!-- SMART info -->
            <div v-if="disk.smart" class="smart-panel">
              <div class="panel-label">{{ t('ui.smart_health_details') }}</div>
              <div v-if="disk.smart.error" class="smart-error">
                {{ disk.smart.error }}
              </div>
              <template v-else>
                <div class="health-summary">
                  <div :class="['health-score', smartScoreClass(disk.smart.health_percentage, disk.smart.health_assessment)]">
                    <strong>{{ fmtHealth(disk.smart.health_percentage) }}<small v-if="disk.smart.health_percentage != null">%</small></strong>
                    <span>{{ t('ui.health_2') }}</span>
                  </div>
                  <div class="health-copy">
                    <div class="health-heading">{{ disk.smart.health_assessment }}</div>
                    <p>{{ disk.smart.health_basis }}</p>
                    <p class="health-disclaimer">{{ t('ui.smart_percentages_are_estimates_not_a_guarantee_against_failure') }}</p>
                  </div>
                </div>

                <div class="smart-section-title">{{ t('ui.drive_identity_lifetime') }}</div>
                <div class="smart-grid">
                  <div class="smart-item">
                    <span class="si-label">{{ t('ui.type') }}</span>
                    <span class="si-val">{{ disk.smart.drive_type.toUpperCase() }}</span>
                  </div>
                  <div class="smart-item">
                    <span class="si-label">{{ t('ui.model') }}</span>
                    <span class="si-val">{{ disk.smart.model || '—' }}</span>
                  </div>
                  <div v-if="disk.smart.capacity_bytes != null" class="smart-item">
                    <span class="si-label">{{ t('ui.capacity') }}</span>
                    <span class="si-val">{{ fmtBytes(disk.smart.capacity_bytes) }}</span>
                  </div>
                  <div class="smart-item">
                    <span class="si-label">{{ t('ui.serial') }}</span>
                    <span class="si-val mono">{{ disk.smart.serial || '—' }}</span>
                  </div>
                  <div class="smart-item">
                    <span class="si-label">{{ t('ui.firmware') }}</span>
                    <span class="si-val mono">{{ disk.smart.firmware || '—' }}</span>
                  </div>
                  <div class="smart-item">
                    <span class="si-label">{{ t('ui.smart_overall_status') }}</span>
                    <span :class="['si-val', 'si-health', smartHealthClass(disk.smart.health)]">
                      {{ disk.smart.health }}
                    </span>
                  </div>
                  <div v-if="disk.smart.drive_type !== 'nvme' && disk.smart.temperature_c != null" class="smart-item">
                    <span class="si-label">{{ t('ui.temperature') }}</span>
                    <span class="si-val">{{ disk.smart.temperature_c }}°C</span>
                  </div>
                  <div v-if="disk.smart.power_on_hours != null" class="smart-item">
                    <span class="si-label">{{ t('ui.power_on_time') }}</span>
                    <span class="si-val">{{ fmtHours(disk.smart.power_on_hours) }}</span>
                  </div>
                  <div v-if="disk.smart.power_cycle_count != null" class="smart-item">
                    <span class="si-label">{{ t('ui.power_cycles') }}</span>
                    <span class="si-val">{{ disk.smart.power_cycle_count.toLocaleString() }}</span>
                  </div>
                  <div v-if="disk.smart.start_stop_count != null" class="smart-item">
                    <span class="si-label">{{ t('ui.start_stop_count') }}</span>
                    <span class="si-val">{{ disk.smart.start_stop_count.toLocaleString() }}</span>
                  </div>
                  <div v-if="disk.smart.load_cycle_count != null" class="smart-item">
                    <span class="si-label">{{ t('ui.head_load_cycles') }}</span>
                    <span class="si-val">{{ disk.smart.load_cycle_count.toLocaleString() }}</span>
                  </div>
                </div>

                <template v-if="disk.smart.drive_type === 'hdd' || (disk.smart.drive_type !== 'nvme' && hasSectorData(disk.smart))">
                  <div class="smart-section-title">{{ t('ui.bad_sector_indicators') }}</div>
                  <div class="smart-grid">
                    <div class="smart-item">
                      <span class="si-label">{{ t('ui.reallocated_bad_sectors') }}</span>
                      <span :class="['si-val', smartCounterClass(disk.smart, disk.smart.reallocated_sectors)]">
                        {{ fmtCount(disk.smart.reallocated_sectors) }}
                      </span>
                    </div>
                    <div class="smart-item">
                      <span class="si-label">{{ t('ui.pending_bad_sectors') }}</span>
                      <span :class="['si-val', smartCounterClass(disk.smart, disk.smart.pending_sectors)]">
                        {{ fmtCount(disk.smart.pending_sectors) }}
                      </span>
                    </div>
                    <div class="smart-item">
                      <span class="si-label">{{ t('ui.offline_uncorrectable') }}</span>
                      <span :class="['si-val', smartCounterClass(disk.smart, disk.smart.uncorrectable_errors)]">
                        {{ fmtCount(disk.smart.uncorrectable_errors) }}
                      </span>
                    </div>
                    <div v-if="disk.smart.reported_uncorrectable_errors != null" class="smart-item">
                      <span class="si-label">{{ t('ui.reported_uncorrectable') }}</span>
                      <span :class="['si-val', smartCounterClass(disk.smart, disk.smart.reported_uncorrectable_errors)]">
                        {{ disk.smart.reported_uncorrectable_errors.toLocaleString() }}
                      </span>
                    </div>
                  </div>
                </template>

                <template v-if="disk.smart.drive_type === 'nvme'">
                  <div class="smart-section-title">{{ t('ui.nvme_endurance_reliability') }}</div>
                  <div class="smart-grid">
                    <div class="smart-item">
                      <span class="si-label">{{ t('ui.critical_warning') }}</span>
                      <span :class="['si-val', (disk.smart.critical_warning ?? 0) > 0 ? 'text-danger' : '']">
                        {{ fmtCriticalWarning(disk.smart.critical_warning) }}
                      </span>
                    </div>
                    <div v-if="disk.smart.health_percentage != null" class="smart-item">
                      <span class="si-label">{{ t('ui.estimated_health') }}</span>
                      <span class="si-val">{{ fmtHealth(disk.smart.health_percentage) }}%</span>
                    </div>
                    <div v-if="disk.smart.rated_endurance_tbw != null" class="smart-item">
                      <span class="si-label">{{ t('ui.rated_endurance') }}</span>
                      <span class="si-val">{{ fmtTbw(disk.smart.rated_endurance_tbw) }} TBW</span>
                    </div>
                    <div v-if="disk.smart.data_written_bytes != null" class="smart-item">
                      <span class="si-label">{{ t('ui.lifetime_written') }}</span>
                      <span class="si-val">{{ fmtBytes(disk.smart.data_written_bytes) }}</span>
                    </div>
                    <div v-if="disk.smart.tbw_used_percent != null" class="smart-item">
                      <span class="si-label">{{ t('ui.calculated_endurance_used') }}</span>
                      <span class="si-val">{{ fmtPercent(disk.smart.tbw_used_percent, 2) }}%</span>
                    </div>
                    <div v-if="disk.smart.wear_percentage_used != null" class="smart-item">
                      <span class="si-label">{{ t('ui.nvme_reported_used') }}</span>
                      <span class="si-val">{{ disk.smart.wear_percentage_used }}%</span>
                    </div>
                    <div v-if="disk.smart.available_spare_percent != null" class="smart-item">
                      <span class="si-label">{{ t('ui.available_spare') }}</span>
                      <span class="si-val">{{ disk.smart.available_spare_percent }}%</span>
                    </div>
                    <div v-if="disk.smart.available_spare_threshold != null" class="smart-item">
                      <span class="si-label">{{ t('ui.spare_threshold') }}</span>
                      <span class="si-val">{{ disk.smart.available_spare_threshold }}%</span>
                    </div>
                    <div v-if="disk.smart.media_errors != null" class="smart-item">
                      <span class="si-label">{{ t('ui.media_data_integrity_errors') }}</span>
                      <span :class="['si-val', smartCounterClass(disk.smart, disk.smart.media_errors)]">
                        {{ disk.smart.media_errors.toLocaleString() }}
                      </span>
                    </div>
                    <div v-if="disk.smart.error_log_entries != null" class="smart-item">
                      <span class="si-label">{{ t('ui.error_information_log_entries') }}</span>
                      <span :class="['si-val', disk.smart.error_log_entries > 0 ? 'text-warning' : '']">
                        {{ disk.smart.error_log_entries.toLocaleString() }}
                      </span>
                    </div>
                    <div v-if="disk.smart.unsafe_shutdowns != null" class="smart-item">
                      <span class="si-label">{{ t('ui.unsafe_shutdowns') }}</span>
                      <span class="si-val">{{ disk.smart.unsafe_shutdowns.toLocaleString() }}</span>
                    </div>
                    <div v-if="disk.smart.data_read_bytes != null" class="smart-item">
                      <span class="si-label">{{ t('ui.lifetime_reads') }}</span>
                      <span class="si-val">{{ fmtBytes(disk.smart.data_read_bytes) }}</span>
                    </div>
                    <div v-if="disk.smart.temperature_c != null" class="smart-item">
                      <span class="si-label">{{ t('ui.composite_temperature') }}</span>
                      <span class="si-val">{{ disk.smart.temperature_c }}°C</span>
                    </div>
                    <div
                      v-if="disk.smart.temperature_sensors_c?.length && disk.smart.highest_temperature_c != null"
                      class="smart-item"
                    >
                      <span class="si-label">{{ t('ui.highest_sensor') }}</span>
                      <span class="si-val">{{ disk.smart.highest_temperature_c }}°C</span>
                    </div>
                    <template
                      v-for="(temperature, index) in disk.smart.temperature_sensors_c || []"
                      :key="'nvme-temperature-' + index"
                    >
                      <div v-if="temperature != null" class="smart-item">
                        <span class="si-label">{{ t('ui.temperature_sensor') }} {{ index + 1 }}</span>
                        <span class="si-val">{{ temperature }}°C</span>
                      </div>
                    </template>
                  </div>
                  <p v-if="disk.smart.error_log_context" class="smart-context">
                    {{ disk.smart.error_log_context }}
                  </p>
                </template>

                <template v-else-if="disk.smart.drive_type === 'ssd'">
                  <div class="smart-section-title">{{ t('ui.ssd_endurance') }}</div>
                  <div class="smart-grid">
                    <div v-if="disk.smart.health_percentage != null" class="smart-item">
                      <span class="si-label">{{ t('ui.estimated_health') }}</span>
                      <span class="si-val">{{ fmtHealth(disk.smart.health_percentage) }}%</span>
                    </div>
                    <div v-if="disk.smart.wear_percentage_used != null" class="smart-item">
                      <span class="si-label">{{ t('ui.device_reported_endurance_used') }}</span>
                      <span class="si-val">{{ disk.smart.wear_percentage_used }}%</span>
                    </div>
                    <div v-if="disk.smart.data_read_bytes != null" class="smart-item">
                      <span class="si-label">{{ t('ui.lifetime_reads') }}</span>
                      <span class="si-val">{{ fmtBytes(disk.smart.data_read_bytes) }}</span>
                    </div>
                    <div v-if="disk.smart.data_written_bytes != null" class="smart-item">
                      <span class="si-label">{{ t('ui.lifetime_writes') }}</span>
                      <span class="si-val">{{ fmtBytes(disk.smart.data_written_bytes) }}</span>
                    </div>
                  </div>
                </template>

                <div
                  v-if="disk.smart.command_timeouts != null || disk.smart.crc_errors != null"
                  class="smart-section-title"
                >{{ t('ui.interface_reliability') }}</div>
                <div
                  v-if="disk.smart.command_timeouts != null || disk.smart.crc_errors != null"
                  class="smart-grid"
                >
                  <div v-if="disk.smart.command_timeouts != null" class="smart-item">
                    <span class="si-label">{{ t('ui.command_timeouts') }}</span>
                    <span :class="['si-val', disk.smart.command_timeouts > 0 ? 'text-warning' : '']">
                      {{ disk.smart.command_timeouts.toLocaleString() }}
                    </span>
                  </div>
                  <div v-if="disk.smart.crc_errors != null" class="smart-item">
                    <span class="si-label">{{ t('ui.interface_crc_errors') }}</span>
                    <span :class="['si-val', disk.smart.crc_errors > 0 ? 'text-warning' : '']">
                      {{ disk.smart.crc_errors.toLocaleString() }}
                    </span>
                  </div>
                </div>

                <ul v-if="disk.smart.health_notes?.length" class="health-notes">
                  <li v-for="note in disk.smart.health_notes" :key="note">{{ note }}</li>
                </ul>
                <div class="last-scan">{{ t('ui.last_smart_scan') }} {{ fmtChecked(disk.smart.last_checked) }}</div>
              </template>
            </div>
            <div v-else class="smart-panel smart-unavailable">
              <div class="panel-label">SMART</div>
              <span class="smart-na">{{ t('ui.not_yet_scanned_click_scan_smart_above') }}</span>
            </div>

            <!-- Extra mounts -->
            <div v-if="disk.extra_mounts.length" class="mounts-panel">
              <div class="panel-label">{{ t('ui.also_mounted_at') }}</div>
              <div class="mount-list">
                <span v-for="m in disk.extra_mounts" :key="m" class="mount-entry">{{ m }}</span>
              </div>
            </div>

            <!-- Actions -->
            <div class="actions-panel">
              <div class="panel-label">{{ t('ui.actions') }}</div>
              <div class="action-row">
                <button
                  v-if="disk.can_unmount"
                  class="action-btn"
                  :disabled="actionBusy === diskKey(disk)"
                  @click="confirmUnmount(disk)"
                >{{ t('ui.unmount') }}</button>
                <span v-else class="action-locked" :title="t('ui.value_drives_cannot_be_unmounted', { value: disk.bus_type.toUpperCase() })">
                  {{ t('ui.unmount_unavailable') }}
                </span>
                <button
                  class="action-btn"
                  :disabled="actionBusy === diskKey(disk)"
                  @click="runCheck(disk)"
                >{{ t('ui.check_filesystem') }}</button>
              </div>
              <div v-if="actionOutput[diskKey(disk)]" class="action-output" :class="{ 'output-error': actionError[diskKey(disk)] }">
                <pre>{{ actionOutput[diskKey(disk)] }}</pre>
              </div>
            </div>

          </div>
        </Transition>
      </div>
    </div>

  </div>
</template>

<script setup lang="ts">
import { ref, computed, onMounted } from 'vue'
import { disksApi } from '@/api/index'
import { useMetricsStore } from '@/stores/metrics'
import { useDisplayPrefsStore } from '@/stores/displayPrefs'
import { useDialogStore } from '@/stores/dialog'
import type { DiskInfo } from '@/api/index'
import NasMonitor from '@/components/NasMonitor.vue'
import BrandIcon from '@/components/ui/BrandIcon.vue'
import { useLocaleStore } from '@/stores/locale'

const { t } = useLocaleStore()


const metricsStore = useMetricsStore()
const display = useDisplayPrefsStore()
const dialog = useDialogStore()

const disks = ref<DiskInfo[]>([])
const loading = ref(false)
const error = ref('')
const activeTab = ref<'physical' | 'all' | 'removable'>('physical')
const expandedKey = ref<string | null>(null)
const actionBusy = ref<string | null>(null)
const actionOutput = ref<Record<string, string>>({})
const actionError = ref<Record<string, boolean>>({})
const smartBusy = ref(false)

const tabs = [
  { key: 'physical' as const, label: t('ui.physical') },
  { key: 'all' as const, label: t('ui.all_2') },
  { key: 'removable' as const, label: t('ui.removable_2') },
]

function diskKey(d: DiskInfo) {
  return `${d.device}:${d.mountpoint}`
}

function tabCount(key: string) {
  if (key === 'all') return disks.value.length
  if (key === 'physical') return disks.value.filter(d => !d.is_virtual).length
  if (key === 'removable') return disks.value.filter(d => d.is_removable).length
  return disks.value.length
}

const filteredDisks = computed(() => {
  if (activeTab.value === 'physical') return disks.value.filter(d => !d.is_virtual)
  if (activeTab.value === 'removable') return disks.value.filter(d => d.is_removable)
  return disks.value
})

async function load() {
  loading.value = true
  error.value = ''
  try {
    const { data } = await disksApi.list()
    disks.value = data
  } catch (e: any) {
    error.value = e.response?.data?.detail || t('ui.failed_to_load_disks')
  } finally {
    loading.value = false
  }
}

async function runSmartScan() {
  smartBusy.value = true
  try {
    await disksApi.refreshSmart()
    await load()
  } catch { /* ignore */ } finally {
    smartBusy.value = false
  }
}

function toggleExpand(disk: DiskInfo) {
  const k = diskKey(disk)
  expandedKey.value = expandedKey.value === k ? null : k
}

function barColor(pct: number) {
  if (pct < 70) return 'var(--accent)'
  if (pct < 85) return 'var(--warning)'
  return 'var(--danger)'
}

function pctClass(pct: number) {
  if (pct < 70) return 'badge-green'
  if (pct < 85) return 'badge-yellow'
  return 'badge-red'
}

function smartHealthClass(health: string) {
  if (health === 'PASSED') return 'badge-health-ok'
  if (health === 'FAILED') return 'badge-health-fail'
  return 'badge-health-unknown'
}

function smartScoreClass(score: number | null, assessment?: string) {
  if (score == null) return 'score-unknown'
  if (assessment === 'Critical' || (!assessment && score < 30)) return 'score-danger'
  if (
    assessment === 'Warning'
    || assessment === 'Attention'
    || (!assessment && score < 80)
  ) return 'score-warning'
  return 'score-ok'
}

function smartCounterClass(smart: NonNullable<DiskInfo['smart']>, value: number | null) {
  if (!value || value <= 0) return ''
  return smart.health_assessment === 'Critical' ? 'text-danger' : 'text-warning'
}

function hasSectorData(smart: DiskInfo['smart']) {
  return !!smart && (
    smart.reallocated_sectors != null
    || smart.pending_sectors != null
    || smart.uncorrectable_errors != null
    || smart.reported_uncorrectable_errors != null
  )
}

function fmtHealth(value: number | null) {
  return value == null ? '—' : value.toFixed(1)
}

function fmtPercent(value: number, decimals: number) {
  return value.toFixed(decimals)
}

function fmtTbw(value: number) {
  return Number.isInteger(value) ? value.toFixed(0) : value.toFixed(1)
}

function fmtCriticalWarning(value: number | null) {
  if (!value) return 'None'
  return '0x' + value.toString(16).padStart(2, '0').toUpperCase()
}

function fmtCount(value: number | null) {
  return value == null ? 'Not reported' : value.toLocaleString()
}

function fmtBytes(bytes: number) {
  const units = ['B', 'KB', 'MB', 'GB', 'TB', 'PB']
  let value = bytes
  let unit = 0
  while (value >= 1000 && unit < units.length - 1) {
    value /= 1000
    unit++
  }
  const decimals = unit === 0 ? 0 : value >= 100 ? 0 : value >= 10 ? 1 : 2
  return value.toFixed(decimals) + ' ' + units[unit]
}

function fmtHours(h: number) {
  if (h < 24) return `${h}h`
  const days = Math.floor(h / 24)
  if (days < 365) return `${days}d`
  return `${(days / 365).toFixed(1)}y`
}

function fmtChecked(iso: string) {
  if (!iso) return '—'
  try {
    return new Date(iso).toLocaleString()
  } catch { return iso }
}

function metricsRead(device: string): number {
  const d = metricsStore.latest?.disks?.find(
    m => m.device === device || device.startsWith(m.device)
  )
  return d?.read_mb_s ?? 0
}

function metricsWrite(device: string): number {
  const d = metricsStore.latest?.disks?.find(
    m => m.device === device || device.startsWith(m.device)
  )
  return d?.write_mb_s ?? 0
}

async function confirmUnmount(disk: DiskInfo) {
  const confirmed = await dialog.confirm({
    title: t('ui.unmount_disk'),
    message: t('ui.unmount_mountpoint_any_running_processes_using_this_disk_will', { mountpoint: disk.mountpoint }),
    confirmLabel: t('ui.unmount'),
    variant: 'danger',
  })
  if (confirmed) await doUnmount(disk)
}

async function doUnmount(disk: DiskInfo) {
  const k = diskKey(disk)
  actionBusy.value = k
  actionOutput.value[k] = ''
  actionError.value[k] = false
  try {
    const { data } = await disksApi.unmount(disk.mountpoint)
    actionOutput.value[k] = data.output
    actionError.value[k] = !data.success
    await load()
  } catch (e: any) {
    actionOutput.value[k] = e.response?.data?.detail || t('ui.unmount_failed')
    actionError.value[k] = true
  } finally {
    actionBusy.value = null
  }
}

async function runCheck(disk: DiskInfo) {
  const k = diskKey(disk)
  actionBusy.value = k
  actionOutput.value[k] = t('ui.running_fsck')
  actionError.value[k] = false
  try {
    const { data } = await disksApi.check(disk.mountpoint)
    actionOutput.value[k] = data.output
    actionError.value[k] = !data.success
  } catch (e: any) {
    actionOutput.value[k] = e.response?.data?.detail || t('ui.check_failed')
    actionError.value[k] = true
  } finally {
    actionBusy.value = null
  }
}

onMounted(load)
</script>

<style scoped>
.disks-page { padding: 20px; display: flex; flex-direction: column; gap: 16px; }

.page-header { display: flex; align-items: flex-start; justify-content: space-between; }
.page-title { font-size: 16px; font-weight: 700; color: var(--fg); }
.page-subtitle { font-size: 11px; color: var(--fg-dim); margin-top: 3px; }
.virtual-hint { color: var(--fg-dim); font-style: italic; }

.header-actions { display: flex; gap: 8px; }

.refresh-btn {
  background: none; border: 1px solid var(--border); color: var(--fg-muted);
  font-family: var(--font); font-size: 11px; padding: 5px 12px; border-radius: 3px;
  cursor: pointer; transition: all var(--transition);
}
.refresh-btn:hover:not(:disabled) { border-color: var(--fg-dim); color: var(--fg); }
.refresh-btn:disabled { opacity: 0.4; cursor: not-allowed; }

.tabs-row { display: flex; gap: 4px; }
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

.state-msg { font-size: 12px; color: var(--fg-muted); padding: 40px 0; text-align: center; }
.state-msg.error { color: var(--danger); }
.state-msg.muted { color: var(--fg-dim); }

.disk-list { display: flex; flex-direction: column; gap: 8px; }

.disk-card {
  background: var(--surface-glass);
  backdrop-filter: blur(14px);
  -webkit-backdrop-filter: blur(14px);
  border: 1px solid var(--border);
  border-radius: var(--radius);
  overflow: hidden;
  transition: border-color var(--transition), box-shadow var(--transition);
}
.disk-card:hover { border-color: var(--accent-border); box-shadow: var(--shadow-card-hover); }
.disk-card.expanded { border-color: var(--accent-border); }

.disk-main {
  display: flex; align-items: center; gap: 16px;
  padding: 14px 16px; cursor: pointer;
}
.disk-main:focus-visible { outline: 2px solid var(--accent); outline-offset: -2px; }

.disk-left { min-width: 200px; }
.disk-device-row { display: flex; align-items: center; gap: 7px; margin-bottom: 4px; min-width: 0; }
.disk-device {
  font-size: 13px; font-weight: 600; color: var(--fg);
  min-width: 0; overflow: hidden; white-space: nowrap; text-overflow: ellipsis;
}
.disk-meta { display: flex; align-items: center; gap: 6px; flex-wrap: wrap; margin-bottom: 4px; }
.meta-badge {
  font-size: 9px; font-weight: 600; text-transform: uppercase; letter-spacing: 0.06em;
  background: var(--bg-badge); border: 1px solid var(--border); color: var(--fg-muted);
  padding: 1px 6px; border-radius: 3px;
}
.badge-removable { color: var(--warning); border-color: rgba(255,170,0,0.3); background: var(--warning-dim); }
.badge-bus-usb   { color: var(--accent);  border-color: var(--accent-border); background: var(--accent-dim); }
.badge-bus-mmc   { color: var(--accent);  border-color: var(--accent-border); background: var(--accent-dim); }
.badge-bus-nvme  { color: var(--info);    border-color: rgba(68,136,255,0.25); background: rgba(68,136,255,0.08); }
.badge-bus-sata  { color: var(--fg-muted); border-color: var(--border); background: var(--bg-badge); }
.badge-bus-virtual { color: var(--fg-dim); border-color: var(--border); background: var(--bg-badge); }
.badge-bus-unknown { color: var(--fg-dim); border-color: var(--border); background: var(--bg-badge); }
.badge-health-ok   { color: var(--accent); border-color: var(--accent-border); background: var(--accent-dim); }
.badge-health-fail { color: var(--danger); border-color: rgba(255,68,68,0.3); background: var(--danger-dim); }
.badge-health-unknown { color: var(--fg-dim); border-color: var(--border); background: var(--bg-badge); }
.badge-temp { color: var(--fg-muted); }

.disk-mount-row { display: flex; align-items: center; gap: 8px; min-width: 0; }
.disk-mount {
  font-size: 10px; color: var(--fg-dim);
  min-width: 0; overflow: hidden; white-space: nowrap; text-overflow: ellipsis;
}
.extra-mounts {
  font-size: 9px; color: var(--fg-dim); background: var(--bg-badge);
  border: 1px solid var(--border); padding: 1px 5px; border-radius: 3px;
  flex-shrink: 0;
}

.disk-right { flex: 1; display: flex; flex-direction: column; gap: 6px; min-width: 0; }
.disk-usage-row { display: flex; align-items: baseline; justify-content: space-between; }
.usage-numbers { font-size: 12px; }
.used-val { font-weight: 700; color: var(--accent); font-size: 14px; }
.sep { color: var(--fg-dim); }
.pct-badge { font-size: 10px; font-weight: 600; padding: 1px 6px; border-radius: 3px; }
.badge-green { background: var(--accent-dim); color: var(--accent); }
.badge-yellow { background: var(--warning-dim); color: var(--warning); }
.badge-red { background: var(--danger-dim); color: var(--danger); }

.bar-track { height: 6px; background: var(--bg-subtle); border-radius: 3px; overflow: hidden; }
.bar-fill { height: 100%; border-radius: 3px; transition: width var(--bar-transition), background var(--transition); }

.io-row { display: flex; gap: 16px; }
.io-item { display: flex; align-items: center; gap: 4px; font-size: 10px; color: var(--fg-muted); }
.io-read .io-arrow, .io-read { color: var(--accent); }
.io-write .io-arrow { color: var(--info); }
.io-write { color: var(--info); }

.expand-arrow {
  font-size: 18px; color: var(--fg-dim); transition: transform var(--transition);
  flex-shrink: 0; user-select: none;
}
.expand-arrow.rotated { transform: rotate(90deg); color: var(--accent); }

/* Expanded panel sections */
.disk-expanded {
  border-top: 1px solid var(--border-subtle);
  background: var(--surface-panel);
  display: flex; flex-direction: column; gap: 0;
}

.panel-label {
  font-size: 9px; text-transform: uppercase; letter-spacing: 0.08em;
  color: var(--fg-dim); margin-bottom: 8px;
}

/* SMART panel */
.smart-panel {
  padding: 12px 16px;
  border-bottom: 1px solid var(--border-subtle);
}
.smart-unavailable .smart-na { font-size: 11px; color: var(--fg-dim); }
.smart-error { font-size: 11px; color: var(--danger); }
.smart-context {
  margin-top: 10px;
  padding: 8px 10px;
  border-left: 2px solid var(--warning);
  background: var(--warning-dim);
  color: var(--fg-muted);
  font-size: 10px;
  line-height: 1.5;
}

.health-summary {
  display: flex; align-items: center; gap: 14px; padding: 10px 12px; margin-bottom: 14px;
  background: var(--bg-card); border: 1px solid var(--border); border-radius: var(--radius-sm);
}
.health-score {
  width: 94px; min-width: 94px; height: 70px; display: flex; flex-direction: column;
  align-items: center; justify-content: center; border: 1px solid currentColor; border-radius: var(--radius);
}
.health-score strong { font-size: 24px; line-height: 1; }
.health-score strong small { font-size: 12px; }
.health-score span { margin-top: 5px; font-size: 8px; text-transform: uppercase; letter-spacing: 0.06em; }
.health-copy { min-width: 0; }
.health-heading { font-size: 13px; font-weight: 700; color: var(--fg); margin-bottom: 3px; }
.health-copy p { font-size: 10px; line-height: 1.45; color: var(--fg-muted); }
.health-copy .health-disclaimer { color: var(--fg-dim); margin-top: 4px; }
.score-ok { color: var(--accent); border-color: var(--accent-border); background: var(--accent-dim); }
.score-warning { color: var(--warning); border-color: rgba(255,170,0,0.35); background: var(--warning-dim); }
.score-danger { color: var(--danger); border-color: rgba(255,68,68,0.35); background: var(--danger-dim); }
.score-unknown { color: var(--fg-dim); border-color: var(--border); background: var(--bg-badge); }
.smart-section-title {
  margin: 14px 0 8px; padding-bottom: 4px; border-bottom: 1px solid var(--border-subtle);
  font-size: 9px; font-weight: 600; text-transform: uppercase; letter-spacing: 0.07em; color: var(--fg-muted);
}
.health-summary + .smart-section-title { margin-top: 0; }
.health-notes {
  margin: 14px 0 0; padding: 8px 10px 8px 26px; border: 1px solid var(--border-subtle);
  border-radius: var(--radius-sm); background: var(--bg-card);
}
.health-notes li { font-size: 10px; line-height: 1.55; color: var(--fg-muted); }
.last-scan { margin-top: 9px; font-size: 9px; color: var(--fg-dim); }

.smart-grid {
  display: grid;
  grid-template-columns: repeat(auto-fill, minmax(160px, 1fr));
  gap: 8px 16px;
}
.smart-item { display: flex; flex-direction: column; gap: 2px; }
.si-label { font-size: 9px; text-transform: uppercase; letter-spacing: 0.06em; color: var(--fg-dim); }
.si-val { font-size: 11px; color: var(--fg-muted); }
.si-val.mono { font-family: var(--font); letter-spacing: 0.04em; }
.si-val.si-dim { color: var(--fg-dim); font-size: 10px; }
.si-health.badge-health-ok   { color: var(--accent); font-weight: 700; }
.si-health.badge-health-fail { color: var(--danger); font-weight: 700; }
.text-danger { color: var(--danger) !important; }
.text-warning { color: var(--warning) !important; }

/* Extra mounts panel */
.mounts-panel {
  padding: 10px 16px;
  border-bottom: 1px solid var(--border-subtle);
}
.mount-list { display: flex; flex-direction: column; gap: 3px; }
.mount-entry { font-size: 11px; color: var(--fg-dim); font-family: var(--font); }

/* Actions panel */
.actions-panel {
  padding: 12px 16px;
  display: flex; flex-direction: column; gap: 10px;
}
.action-row { display: flex; gap: 8px; }

.action-btn {
  background: none; border: 1px solid var(--border); color: var(--fg-muted);
  font-family: var(--font); font-size: 11px; padding: 5px 12px; border-radius: 3px;
  cursor: pointer; transition: all var(--transition);
}
.action-btn:hover:not(:disabled) { border-color: var(--accent-border); color: var(--accent); background: var(--accent-dim); }
.action-btn:disabled { opacity: 0.4; cursor: not-allowed; }
.action-locked {
  font-size: 11px; color: var(--fg-dim); padding: 5px 12px;
  border: 1px dashed var(--border); border-radius: 3px;
  cursor: not-allowed; user-select: none;
}

.action-output {
  background: var(--bg); border: 1px solid var(--border); border-radius: var(--radius-sm);
  padding: 8px 10px; max-height: 160px; overflow-y: auto;
}
.action-output pre {
  font-family: var(--font); font-size: 10px; color: var(--fg-muted);
  white-space: pre-wrap; word-break: break-all;
}
.output-error pre { color: var(--danger); }

/* Transition */
.expand-enter-active, .expand-leave-active { transition: all var(--transition); overflow: hidden; }
.expand-enter-from, .expand-leave-to { opacity: 0; max-height: 0; }
.expand-enter-to, .expand-leave-from { opacity: 1; max-height: 600px; }

@media (max-width: 640px) {
  .disks-page { padding: 12px; gap: 12px; }
  .page-header { flex-wrap: wrap; gap: 8px; }
  .header-actions { flex-wrap: wrap; }
  .disk-main { flex-wrap: wrap; gap: 10px; }
  .disk-left { min-width: unset; width: 100%; }
  .disk-right { width: 100%; }
  .expand-arrow { align-self: flex-start; margin-left: auto; }
  .health-summary { align-items: flex-start; }
  .health-score { width: 82px; min-width: 82px; }
  .smart-grid { grid-template-columns: repeat(2, minmax(0, 1fr)); }
}

</style>
