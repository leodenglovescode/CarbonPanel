import { createApp } from 'vue'
import { createPinia } from 'pinia'
import App from './App.vue'
import router from './router'
import { useLocaleStore } from './stores/locale'
// Self-hosted (OFL-1.1 licensed) instead of the Google Fonts CDN — the page
// no longer has to wait on an external font host before it can render text.
import '@fontsource/jetbrains-mono/300.css'
import '@fontsource/jetbrains-mono/400.css'
import '@fontsource/jetbrains-mono/500.css'
import '@fontsource/jetbrains-mono/600.css'
import '@fontsource/jetbrains-mono/700.css'
import './assets/main.css'

// Installed panels use TLS. Vite development servers also support HTTP when
// accessed from another development device; production builds keep the redirect.
const loopback = ['localhost', '127.0.0.1', '[::1]'].includes(window.location.hostname)
if (window.location.protocol === 'http:' && !loopback && !import.meta.env.DEV) {
  window.location.replace(`https://${window.location.host}${window.location.pathname}${window.location.search}${window.location.hash}`)
} else {
  // Apply saved theme before first render to avoid flash
  const savedTheme = localStorage.getItem('cp_theme') ?? 'dark'
  const resolvedTheme = savedTheme === 'auto'
    ? (window.matchMedia('(prefers-color-scheme: dark)').matches ? 'dark' : 'light')
    : savedTheme
  document.documentElement.setAttribute('data-theme', resolvedTheme)

  const app = createApp(App)
  app.use(createPinia())
  app.use(router)
  void useLocaleStore().ready.then(() => app.mount('#app'))
}
