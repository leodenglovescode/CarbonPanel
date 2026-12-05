<template>
  <main class="not-found">
    <p class="code">404</p>
    <h1>{{ t('ui.page_not_found') }}</h1>
    <p>{{ t('ui.the_address_may_be_incorrect_or_the_page_may') }}</p>
    <RouterLink class="home-link" to="/">{{ t('ui.return_to_dashboard') }}</RouterLink>
  </main>
</template>

<script setup lang="ts">
import { useLocaleStore } from '@/stores/locale'

const { t } = useLocaleStore()
</script>

<style scoped>
.not-found {
  min-height: 60dvh; display: grid; place-content: center; justify-items: center;
  gap: 10px; padding: 24px; text-align: center; color: var(--fg-muted);
}
.code { margin: 0; color: var(--accent); font-size: clamp(36px, 10vw, 72px); font-weight: 700; }
h1 { margin: 0; color: var(--fg); font-size: 18px; }
p { margin: 0; font-size: 12px; }
.home-link {
  margin-top: 8px; padding: 7px 12px; border: 1px solid var(--accent-border);
  border-radius: var(--radius-sm); color: var(--accent); text-decoration: none;
}
.home-link:hover, .home-link:focus-visible { background: var(--accent-dim); }
</style>
