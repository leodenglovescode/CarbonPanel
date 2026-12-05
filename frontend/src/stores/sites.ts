import { defineStore } from 'pinia'
import { ref } from 'vue'
import { sitesApi } from '@/api'
import { useDialogStore } from '@/stores/dialog'
import { useLocaleStore } from '@/stores/locale'
import type { SiteResponse, SiteCreate, SiteUpdate, SiteAction } from '@/types/sites'

function getErrorMessage(error: unknown, fallback: string): string {
  if (
    typeof error === 'object' &&
    error !== null &&
    'response' in error &&
    typeof error.response === 'object' &&
    error.response !== null &&
    'data' in error.response &&
    typeof error.response.data === 'object' &&
    error.response.data !== null &&
    'detail' in error.response &&
    typeof error.response.detail === 'string'
  ) {
    return error.response.detail
  }

  return fallback
}

export const useSitesStore = defineStore('sites', () => {
  const sites = ref<SiteResponse[]>([])
  const loading = ref(false)
  const error = ref<string | null>(null)
  const { t } = useLocaleStore()
  const dialog = useDialogStore()
  let fetchRequest = 0

  async function fetchSites(quiet = false) {
    const request = ++fetchRequest
    if (!quiet) {
      loading.value = true
      error.value = null
    }
    try {
      const res = await sitesApi.list()
      if (request === fetchRequest) sites.value = res.data
    } catch (e: unknown) {
      if (!quiet && request === fetchRequest) error.value = getErrorMessage(e, 'Failed to load sites')
    } finally {
      if (request === fetchRequest) loading.value = false
    }
  }

  async function createSite(data: SiteCreate): Promise<SiteResponse | null> {
    try {
      const res = await sitesApi.create(data)
      await fetchSites()
      return res.data
    } catch (e: unknown) {
      error.value = getErrorMessage(e, 'Failed to create site')
      return null
    }
  }

  async function updateSite(id: string, data: SiteUpdate): Promise<boolean> {
    try {
      await sitesApi.update(id, data)
      await fetchSites()
      return true
    } catch (e: unknown) {
      error.value = getErrorMessage(e, 'Failed to update site')
      return false
    }
  }

  async function confirmRemoveSite(site: SiteResponse): Promise<boolean> {
    const confirmed = await dialog.confirm({
      title: t('ui.remove_site'),
      message: t('ui.remove_site_confirmation', { name: site.name }),
      confirmLabel: t('ui.remove'),
      variant: 'danger',
    })
    if (!confirmed) return false
    try {
      await sitesApi.delete(site.id)
      sites.value = sites.value.filter(item => item.id !== site.id)
      // Discard any list response started before the deletion completed.
      ++fetchRequest
      loading.value = false
      return true
    } catch (error: unknown) {
      await dialog.alert({
        title: t('ui.remove_site'),
        message: getErrorMessage(error, t('ui.failed_to_remove_site')),
        variant: 'danger',
      })
      return false
    }
  }

  async function runAction(id: string, action: SiteAction): Promise<{ success: boolean; output: string }> {
    try {
      const res = await sitesApi.action(id, action)
      const updated = await sitesApi.get(id)
      const idx = sites.value.findIndex((s) => s.id === id)
      if (idx !== -1) sites.value[idx] = updated.data
      return res.data
    } catch (e: unknown) {
      return { success: false, output: getErrorMessage(e, 'Action failed') }
    }
  }

  return { sites, loading, error, fetchSites, createSite, updateSite, confirmRemoveSite, runAction }
})
