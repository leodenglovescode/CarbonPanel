<template>
  <div class="onboarding-page">
    <div class="onboarding-box">
      <div class="onboarding-logo">
        <span class="bracket">[</span>Carbon<span class="accent">Panel</span><span class="bracket">]</span>
      </div>

      <div v-if="step >= 0" class="step-track">
        <div
          v-for="(title, i) in STEP_TITLES"
          :key="title"
          :class="['step-dot', { active: i === step, done: i < step }]"
        />
      </div>
      <p v-if="step >= 0" class="step-label">
        {{ t('ui.onboarding_step', { current: step + 1, total: STEP_TITLES.length }) }} — {{ t(STEP_TITLES[step]) }}
      </p>

      <div v-if="step === -1" class="step-panel">
        <h1 class="step-heading">{{ t('ui.welcome_to_carbonpanel') }}</h1>
        <label class="language-label" for="onboarding-language">{{ t('settings.language') }}</label>
        <LanguageSelect id="onboarding-language" />
        <p class="step-desc">
          {{ t('ui.you_re_logged_in_with_the_credentials_generated_at') }}
        </p>
        <div class="step-actions">
          <BaseButton variant="primary" style="width:100%; justify-content:center" @click="next">
            {{ t('ui.get_started') }}
          </BaseButton>
        </div>
      </div>

      <form v-else-if="step === 0" class="step-panel" @submit.prevent="saveAccount">
        <h1 class="step-heading">{{ t('ui.secure_your_account') }}</h1>
        <p class="step-desc">{{ t('ui.set_a_password_only_you_know_you_can_change') }}</p>

        <BaseInput
          v-model="currentPassword"
          :label="t('ui.current_password')"
          id="ob-current-password"
          type="password"
          :placeholder="t('ui.the_one_from_first_install_txt')"
          autocomplete="current-password"
          autofocus
        />
        <BaseInput
          v-if="auth.user?.totp_enabled"
          v-model="currentTotp"
          :label="t('ui.current_totp_code')"
          inputmode="numeric"
          maxlength="6"
          required
        />
        <BaseInput
          v-model="newUsername"
          :label="t('ui.new_username_optional')"
          id="ob-new-username"
          :placeholder="auth.user?.username || 'admin'"
          autocomplete="username"
        />
        <BaseInput
          v-model="newPassword"
          :label="t('ui.new_password')"
          id="ob-new-password"
          type="password"
          placeholder="••••••••"
          autocomplete="new-password"
        />
        <BaseInput
          v-model="confirmPassword"
          :label="t('ui.confirm_new_password')"
          id="ob-confirm-password"
          type="password"
          placeholder="••••••••"
          autocomplete="new-password"
        />
        <p v-if="accountError" class="error-msg">{{ accountError }}</p>

        <div class="step-actions">
          <button type="button" class="skip-btn" @click="next">{{ t('ui.skip_for_now') }}</button>
          <BaseButton variant="primary" :disabled="accountLoading" style="flex:1; justify-content:center">
            {{ accountLoading ? t('settings.saving') : t('ui.save_continue') }}
          </BaseButton>
        </div>
      </form>

      <div v-else-if="step === 1" class="step-panel">
        <h1 class="step-heading">{{ t('ui.two_factor_authentication') }}</h1>
        <p class="step-desc">{{ t('ui.add_a_totp_authenticator_app_google_authenticator_authy_etc') }}</p>

        <div v-if="!setupData" class="setup-start">
          <BaseInput
            v-model="totpPassword"
            :label="t('ui.current_password')"
            id="ob-totp-password"
            type="password"
            autocomplete="current-password"
            required
          />
          <BaseButton variant="ghost" :disabled="setupLoading || !totpPassword" @click="startTotpSetup">
            {{ setupLoading ? t('ui.loading') : t('ui.set_up_2fa') }}
          </BaseButton>
        </div>

        <div v-else class="setup-flow">
          <div class="qr-block">
            <p class="sub-label">{{ t('ui.1_scan_with_your_authenticator_app') }}</p>
            <img
              class="totp-qr"
              :src="`data:image/png;base64,${setupData.qr_png_b64}`"
              :alt="t('ui.pairing_qr_code')"
              width="180"
              height="180"
            />
            <details class="manual-entry">
              <summary>{{ t('ui.enter_key_manually') }}</summary>
              <code class="secret-key">{{ setupData.secret }}</code>
            </details>
          </div>
          <form class="confirm-form" @submit.prevent="confirmTotp">
            <p class="sub-label">{{ t('ui.2_enter_the_6_digit_code_to_confirm') }}</p>
            <BaseInput
              v-model="confirmCode"
              :label="t('ui.code')"
              id="ob-totp-code"
              placeholder="000000"
              inputmode="numeric"
              maxlength="6"
              autofocus
            />
            <BaseButton variant="primary" :disabled="confirmCode.length !== 6 || totpLoading" style="width:100%; justify-content:center">
              {{ totpLoading ? t('ui.verifying') : t('ui.enable_2fa') }}
            </BaseButton>
          </form>
        </div>
        <p v-if="totpError" class="error-msg">{{ totpError }}</p>

        <div class="step-actions">
          <button type="button" class="skip-btn" @click="next">{{ t('ui.skip_for_now') }}</button>
        </div>
      </div>

      <div v-else class="step-panel">
        <h1 class="step-heading">{{ t('ui.you_re_all_set') }}</h1>
        <p class="step-desc">{{ t('ui.your_account_is_ready_head_to_the_dashboard_to') }}</p>
        <div class="step-actions">
          <BaseButton variant="primary" :disabled="finishing" style="width:100%; justify-content:center" @click="finish">
            {{ finishing ? t('ui.finishing') : t('ui.go_to_dashboard') }}
          </BaseButton>
        </div>
      </div>
    </div>
  </div>
</template>

<script setup lang="ts">
import { ref, watch } from 'vue'
import { useRouter } from 'vue-router'
import { useAuthStore } from '@/stores/auth'
import { authApi, settingsApi, type TOTPSetupResponse } from '@/api'
import BaseInput from '@/components/ui/BaseInput.vue'
import BaseButton from '@/components/ui/BaseButton.vue'
import LanguageSelect from '@/components/ui/LanguageSelect.vue'
import { useLocaleStore } from '@/stores/locale'

const { t } = useLocaleStore()


const router = useRouter()
const auth = useAuthStore()

const STEP_TITLES = ['ui.secure_your_account', 'ui.two_factor_auth', 'ui.all_set'] as const
const step = ref(-1)

function next() {
  if (step.value < STEP_TITLES.length - 1) step.value++
}

// Step 1: account
const currentPassword = ref('')
const currentTotp = ref('')
const newUsername = ref('')
const newPassword = ref('')
const confirmPassword = ref('')
const accountError = ref('')
const accountLoading = ref(false)

async function saveAccount() {
  accountError.value = ''
  if (!currentPassword.value) {
    accountError.value = t('ui.enter_your_current_password')
    return
  }
  if (!newUsername.value && !newPassword.value) {
    accountError.value = t('ui.set_a_new_username_or_password_or_skip_for')
    return
  }
  if (newPassword.value && newPassword.value !== confirmPassword.value) {
    accountError.value = t('ui.passwords_do_not_match')
    return
  }
  if (newPassword.value && newPassword.value.length < 8) {
    accountError.value = t('ui.new_password_must_be_at_least_8_characters')
    return
  }
  accountLoading.value = true
  try {
    await settingsApi.changeProfile(
      currentPassword.value,
      newUsername.value || undefined,
      newPassword.value || undefined,
      currentTotp.value || undefined,
    )
    await auth.loadUser()
    totpPassword.value = newPassword.value || currentPassword.value
    next()
  } catch (e: any) {
    accountError.value = e.response?.data?.detail || t('ui.failed_to_save_changes')
  } finally {
    accountLoading.value = false
  }
}

// Step 2: 2FA
const setupData = ref<TOTPSetupResponse | null>(null)
const setupLoading = ref(false)
const totpPassword = ref('')
const confirmCode = ref('')
const totpError = ref('')
const totpLoading = ref(false)

watch(confirmCode, (value) => {
  const digits = value.replace(/\D/g, '').slice(0, 6)
  if (digits !== value) confirmCode.value = digits
})

async function startTotpSetup() {
  if (!totpPassword.value) return
  setupLoading.value = true
  totpError.value = ''
  try {
    const res = await settingsApi.setup2fa(totpPassword.value)
    setupData.value = res.data
  } catch (e: any) {
    totpError.value = e.response?.data?.detail || t('ui.failed_to_start_2fa_setup')
  } finally {
    setupLoading.value = false
  }
}

async function confirmTotp() {
  if (!/^\d{6}$/.test(confirmCode.value) || totpLoading.value) return
  totpError.value = ''
  totpLoading.value = true
  try {
    await settingsApi.enable2fa(totpPassword.value, confirmCode.value)
    await auth.loadUser()
    next()
  } catch (e: any) {
    totpError.value = e.response?.data?.detail || t('ui.invalid_code_2')
    confirmCode.value = ''
  } finally {
    totpLoading.value = false
  }
}

// Finish
const finishing = ref(false)
async function finish() {
  finishing.value = true
  try {
    await authApi.completeOnboarding()
    await auth.loadUser()
    router.push('/')
  } finally {
    finishing.value = false
  }
}
</script>

<style scoped>
.onboarding-page {
  min-height: 100vh;
  display: flex;
  align-items: center;
  justify-content: center;
  background: var(--bg);
  padding: 20px;
}

.onboarding-box {
  width: 100%;
  max-width: 380px;
  display: flex;
  flex-direction: column;
  align-items: center;
  gap: 6px;
}

.onboarding-logo {
  font-size: 22px;
  font-weight: 700;
  letter-spacing: -0.02em;
  margin-bottom: 12px;
}
.bracket { color: var(--fg-dim); }
.accent { color: var(--accent); }

.step-track { display: flex; gap: 6px; margin-bottom: 6px; }
.step-dot {
  width: 28px;
  height: 3px;
  border-radius: 2px;
  background: var(--border);
  transition: background var(--transition);
}
.step-dot.done { background: var(--accent); opacity: 0.5; }
.step-dot.active { background: var(--accent); }

.step-label {
  font-size: 10px;
  font-weight: 600;
  letter-spacing: 0.06em;
  text-transform: uppercase;
  color: var(--fg-muted);
  margin-bottom: 18px;
}

.step-panel {
  width: 100%;
  display: flex;
  flex-direction: column;
  gap: 14px;
  background: var(--bg-card);
  border: 1px solid var(--border);
  border-radius: var(--radius);
  padding: 24px;
}

.step-heading { font-size: 16px; font-weight: 700; margin: 0; }
.language-label { font-size: 12px; color: var(--fg-muted); margin-bottom: -8px; }
.step-desc { font-size: 12px; color: var(--fg-muted); line-height: 1.5; margin: 0; }
.sub-label { font-size: 11px; color: var(--fg-muted); margin: 0 0 8px; }

.step-actions { display: flex; gap: 10px; align-items: center; margin-top: 4px; }

.skip-btn {
  background: none;
  border: none;
  color: var(--fg-muted);
  font-family: var(--font);
  font-size: 11px;
  cursor: pointer;
  padding: 0;
  transition: color var(--transition);
  white-space: nowrap;
}
.skip-btn:hover { color: var(--accent); }

.setup-flow { display: flex; flex-direction: column; gap: 16px; }
.qr-block { display: flex; flex-direction: column; align-items: center; gap: 8px; text-align: center; }
.totp-qr { display: block; max-width: 100%; height: auto; }
.manual-entry { font-size: 10px; color: var(--fg-dim); }
.manual-entry summary { cursor: pointer; }
.secret-key { display: block; margin-top: 6px; word-break: break-all; font-size: 10px; color: var(--fg-muted); }
.confirm-form { display: flex; flex-direction: column; gap: 10px; }

.error-msg { font-size: 11px; color: var(--danger); padding: 6px 10px; background: var(--danger-dim); border-radius: var(--radius-sm); border: 1px solid rgba(255,68,68,0.2); }
.success-msg { font-size: 11px; color: var(--accent); padding: 6px 10px; background: var(--accent-dim); border-radius: var(--radius-sm); border: 1px solid var(--accent-border); }
</style>
