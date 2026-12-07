import { defineStore } from 'pinia'
import { computed, ref, shallowRef, watch } from 'vue'
import { useEventListener } from '@vueuse/core'
import { english, isLocale, loadCatalog, systemLocale, type LanguagePreference, type Locale, type TranslationKey } from '@/i18n'

const STORAGE_KEY = 'cp_locale'

function detectBrowserLocale() {
  const languages = navigator.languages?.length
    ? navigator.languages
    : navigator.language ? [navigator.language] : []
  return systemLocale(languages)
}

export const useLocaleStore = defineStore('locale', () => {
  const saved = localStorage.getItem(STORAGE_KEY)
  const preference = ref<LanguagePreference>(isLocale(saved) ? saved : 'system')
  const browserLocale = ref(detectBrowserLocale())

  useEventListener(window, 'languagechange', () => {
    browserLocale.value = detectBrowserLocale()
  })

  const locale = computed(() => preference.value === 'system' ? browserLocale.value : preference.value)

  watch(preference, value => {
    if (value === 'system') localStorage.removeItem(STORAGE_KEY)
    else localStorage.setItem(STORAGE_KEY, value)
  })
  const catalog = shallowRef(english)
  let loadId = 0

  async function applyLocale(value: Locale) {
    const id = ++loadId
    let resolved = value
    let messages = english
    if (value !== 'en') {
      try {
        messages = await loadCatalog(value)
      } catch {
        resolved = 'en'
      }
    }
    if (id !== loadId) return
    catalog.value = messages
    document.documentElement.lang = resolved
    document.documentElement.dir = resolved === 'ar' || resolved === 'ur' ? 'rtl' : 'ltr'
  }

  const ready = applyLocale(locale.value)
  watch(locale, applyLocale)

  function t(key: TranslationKey, vars?: Record<string, string | number>): string {
    const message = catalog.value[key] ?? english[key] ?? key
    return vars ? message.replace(/\{(\w+)\}/g, (match, name: string) =>
      Object.prototype.hasOwnProperty.call(vars, name) ? String(vars[name]) : match,
    ) : message
  }

  return { locale, browserLocale, preference, ready, t }
})
