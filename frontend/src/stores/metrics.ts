import { defineStore } from 'pinia'
import { computed, ref } from 'vue'
import type { MetricsSnapshot } from '@/types/metrics'

const HISTORY_LEN = 60

function pushRing(arr: number[], val: number): number[] {
  const next = [...arr, val]
  if (next.length > HISTORY_LEN) next.shift()
  return next
}

export const useMetricsStore = defineStore('metrics', () => {
  const latest = ref<MetricsSnapshot | null>(null)
  const connected = ref(false)
  // Only an explicit server report hides Docker. Older servers and temporary
  // connectivity or daemon failures keep their existing navigation.
  const dockerAvailable = computed(() => latest.value?.system.docker_installed !== false)

  const cpuHistory = ref<number[]>([])
  const memHistory = ref<number[]>([])
  const gpuHistory = ref<Record<number, number[]>>({})
  const netRxHistory = ref<Record<string, number[]>>({})
  const netTxHistory = ref<Record<string, number[]>>({})

  const processSort = ref<'cpu' | 'memory'>('cpu')
  const processLimit = ref(25)

  const updateInterval = ref<number>(
    parseFloat(localStorage.getItem('cp_interval') ?? '2'),
  )

  function setUpdateInterval(seconds: number) {
    const clamped = Math.max(0.4, Math.min(30, seconds))
    updateInterval.value = clamped
    localStorage.setItem('cp_interval', String(clamped))
  }

  function handleSnapshot(snapshot: MetricsSnapshot) {
    const previous = latest.value
    latest.value = snapshot
    if (previous?.ts === snapshot.ts) return

    cpuHistory.value = pushRing(cpuHistory.value, snapshot.cpu.aggregate)
    memHistory.value = pushRing(memHistory.value, snapshot.memory.percent)

    const devices = snapshot.gpu.available ? snapshot.gpu.devices : []
    gpuHistory.value = Object.fromEntries(devices.map(device => {
      const oldDevice = previous?.gpu.devices.find(item => item.index === device.index)
      const history = oldDevice?.name === device.name ? gpuHistory.value[device.index] ?? [] : []
      return [device.index, pushRing(history, device.utilization_percent)]
    }))

    for (const iface of snapshot.network) {
      if (!netRxHistory.value[iface.interface]) netRxHistory.value[iface.interface] = []
      if (!netTxHistory.value[iface.interface]) netTxHistory.value[iface.interface] = []
      netRxHistory.value[iface.interface] = pushRing(netRxHistory.value[iface.interface], iface.rx_mb_s)
      netTxHistory.value[iface.interface] = pushRing(netTxHistory.value[iface.interface], iface.tx_mb_s)
    }
  }

  function setConnected(v: boolean) {
    connected.value = v
  }

  return {
    latest,
    connected,
    dockerAvailable,
    cpuHistory,
    memHistory,
    gpuHistory,
    netRxHistory,
    netTxHistory,
    processSort,
    processLimit,
    updateInterval,
    setUpdateInterval,
    handleSnapshot,
    setConnected,
  }
})
