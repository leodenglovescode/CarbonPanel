<template>
  <Teleport to="body">
    <div class="toast-stack" aria-live="polite" aria-relevant="additions">
      <TransitionGroup name="toast">
        <div
          v-for="toast in alerts.toasts"
          :key="toast.id"
          :class="['toast', `toast-${toast.level}`]"
          :role="toast.level === 'danger' ? 'alert' : 'status'"
        >
          <span class="toast-icon">{{ toast.level === 'danger' ? '⚠' : toast.level === 'info' ? 'i' : '!' }}</span>
          <span class="toast-msg">{{ toast.message }}</span>
          <button
            type="button"
            class="toast-close"
            :aria-label="t('ui.dismiss_notification_message', { message: toast.message })"
            @click="alerts.dismiss(toast.id)"
          >✕</button>
        </div>
      </TransitionGroup>
    </div>
  </Teleport>
</template>

<script setup lang="ts">
import { useAlertsStore } from '@/stores/alerts'
import { useLocaleStore } from '@/stores/locale'

const { t } = useLocaleStore()

const alerts = useAlertsStore()
</script>

<style scoped>
.toast-stack {
  position: fixed;
  bottom: 20px;
  inset-inline-end: 20px;
  display: flex;
  flex-direction: column;
  gap: 8px;
  z-index: 9999;
  pointer-events: none;
}

.toast {
  display: flex;
  align-items: center;
  gap: 8px;
  padding: 9px 12px;
  border-radius: var(--radius);
  border: 1px solid;
  font-size: 11px;
  font-family: var(--font);
  pointer-events: auto;
  min-width: 220px;
  max-width: 340px;
  box-shadow: 0 4px 16px rgba(0,0,0,0.4);
  transition: opacity var(--transition), transform var(--transition);
}

.toast-warning {
  background: var(--warning-dim);
  border-color: rgba(255,170,0,0.35);
  color: var(--warning);
}
.toast-info {
  background: color-mix(in srgb, var(--info) 12%, var(--bg-card));
  border-color: color-mix(in srgb, var(--info) 38%, transparent);
  color: var(--info);
}
.toast-danger {
  background: var(--danger-dim);
  border-color: rgba(255,68,68,0.35);
  color: var(--danger);
}

.toast-icon { font-size: 12px; flex-shrink: 0; }
.toast-msg  { flex: 1; color: var(--fg); }
.toast-close {
  background: none; border: none; color: var(--fg-dim);
  font-size: 10px; cursor: pointer; padding: 0; line-height: 1;
  flex-shrink: 0;
}
.toast-close:hover, .toast-close:focus-visible { color: var(--fg); }

@media (max-width: 480px) {
  .toast-stack { left: 12px; right: 12px; bottom: 12px; }
  .toast { min-width: 0; max-width: none; }
}

/* TransitionGroup animations */
.toast-enter-active { transition: opacity 200ms ease, transform 200ms ease; }
.toast-leave-active { transition: opacity 180ms ease, transform 180ms ease; }
.toast-enter-from   { opacity: 0; transform: translateX(24px); }
.toast-leave-to     { opacity: 0; transform: translateX(24px); }
</style>
