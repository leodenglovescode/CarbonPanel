import en from './en.json'
export const languageNames = {
  en: 'English',
  zh: '简体中文',
  hi: 'हिन्दी',
  es: 'Español',
  ar: 'العربية',
  fr: 'Français',
  bn: 'বাংলা',
  pt: 'Português',
  id: 'Bahasa Indonesia',
  ur: 'اردو',
  ru: 'Русский',
  de: 'Deutsch',
} as const

export type Locale = keyof typeof languageNames
export type LanguagePreference = Locale | 'system'
export type TranslationKey = keyof typeof en

export type Catalog = Record<TranslationKey, string>
export const english: Catalog = en

const catalogs = {
  en: () => Promise.resolve({ default: english }),
  zh: () => import('./zh.json'),
  hi: () => import('./hi.json'),
  es: () => import('./es.json'),
  ar: () => import('./ar.json'),
  fr: () => import('./fr.json'),
  bn: () => import('./bn.json'),
  pt: () => import('./pt.json'),
  id: () => import('./id.json'),
  ur: () => import('./ur.json'),
  ru: () => import('./ru.json'),
  de: () => import('./de.json'),
} satisfies Record<Locale, () => Promise<{ default: Catalog }>>

export async function loadCatalog(locale: Locale): Promise<Catalog> {
  return (await catalogs[locale]()).default
}

export function isLocale(value: string | null): value is Locale {
  return value !== null && Object.prototype.hasOwnProperty.call(languageNames, value)
}

export function systemLocale(languages: readonly string[]): Locale {
  for (const tag of languages) {
    const language = tag.toLowerCase().split('-')[0]
    if (isLocale(language)) return language
  }
  return 'en'
}
