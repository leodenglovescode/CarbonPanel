<template>
  <select v-model="locale.preference" class="language-select" :aria-label="t('settings.language')">
    <option value="system">{{ t('ui.system_language') }} ({{ languageNames[locale.browserLocale] }})</option>
    <option v-for="(name, code) in languageNames" :key="code" :value="code" :lang="code">
      {{ name }}
    </option>
  </select>
</template>

<script setup lang="ts">
import { languageNames } from '@/i18n'
import { useLocaleStore } from '@/stores/locale'

const locale = useLocaleStore()
const { t } = locale
</script>

<style scoped>
.language-select {
  width: 100%;
  padding: 8px 10px;
  border: 1px solid var(--border);
  border-radius: var(--radius-sm);
  background: var(--bg-input);
  color: var(--fg);
  font: inherit;
  font-size: 12px;
}

.language-select:focus-visible {
  outline: 1px solid var(--accent);
  outline-offset: 2px;
}
</style>
