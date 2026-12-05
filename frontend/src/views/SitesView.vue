<template>
  <div class="sites-page">
    <div class="page-header">
      <h1 class="page-title">{{ t('nav.sites') }}</h1>
      <div class="header-actions">
        <button class="add-btn secondary" @click="openDiscover">{{ t('ui.from_nginx') }}</button>
        <button class="add-btn" @click="showForm = true">{{ t('ui.add_site') }}</button>
      </div>
    </div>

    <div v-if="store.loading" class="state-msg">{{ t('ui.loading') }}</div>
    <div v-else-if="store.error" class="state-msg error">{{ store.error }}</div>
    <div v-else-if="store.sites.length === 0" class="state-msg muted">
      {{ t('ui.no_sites_registered_yet_add_one_to_get_started') }}
    </div>

    <div v-else class="sites-grid">
      <SiteCard v-for="site in store.sites" :key="site.id" :site="site" />
    </div>

    <BaseModal :open="showForm" :title="t('ui.add_site_2')" @close="cancelForm">
      <form class="site-form" @submit.prevent="submitForm">
        <div class="form-row">
          <label class="form-label" for="site-name">{{ t('docker.name') }}</label>
          <input id="site-name" v-model="form.name" class="form-input" :placeholder="t('ui.my_site')" required autofocus />
        </div>

        <div class="form-row">
          <label class="form-label" for="site-type">{{ t('ui.type_2') }}</label>
          <select id="site-type" v-model="form.type" class="form-input">
            <option value="nginx">{{ t('ui.nginx') }}</option>
            <option value="python">{{ t('ui.python') }}</option>
            <option value="wordpress">{{ t('ui.wordpress') }}</option>
            <option value="nodejs">{{ t('ui.nodejs') }}</option>
          </select>
        </div>

        <div class="form-row">
          <label class="form-label" for="site-manager">{{ t('ui.service_manager') }}</label>
          <select id="site-manager" v-model="form.service_manager" class="form-input">
            <option value="systemd">{{ t('ui.systemd') }}</option>
            <option value="pm2">{{ t('ui.pm2') }}</option>
          </select>
        </div>

        <div class="form-row">
          <label class="form-label" for="site-service">{{ t('ui.service_name') }}</label>
          <input
            id="site-service"
            v-model="form.service_name"
            class="form-input"
            :placeholder="form.service_manager === 'systemd' ? t('ui.nginx_service') : 'my-app'"
            required
          />
        </div>

        <div class="form-row">
          <label class="form-label" for="site-config">{{ t('ui.config_file') }}</label>
          <input id="site-config" v-model="form.config_file_path" class="form-input" placeholder="/etc/nginx/nginx.conf" />
        </div>

        <div class="form-row">
          <label class="form-label" for="site-logs">{{ t('ui.log_paths') }}</label>
          <input id="site-logs" v-model="logPathsRaw" class="form-input" :placeholder="t('ui.var_log_nginx_access_log_var_log_nginx_error')" />
          <span class="form-hint">{{ t('ui.comma_separated') }}</span>
        </div>

        <div class="form-row">
          <label class="form-label" for="site-description">{{ t('ui.description') }}</label>
          <input id="site-description" v-model="form.description" class="form-input" :placeholder="t('ui.optional')" />
        </div>

        <p v-if="formError" class="form-error">{{ formError }}</p>

        <div class="modal-actions">
          <button type="button" class="btn-ghost" @click="cancelForm">{{ t('common.cancel') }}</button>
          <button type="submit" class="btn-primary" :disabled="submitting">
            {{ submitting ? t('settings.saving') : t('ui.add_site_3') }}
          </button>
        </div>
      </form>
    </BaseModal>
    <BaseModal :open="showDiscover" :title="t('ui.discover_nginx_sites')" @close="showDiscover = false">
      <div class="discover-body">
        <div v-if="discoverLoading" class="state-msg">{{ t('ui.scanning_2') }}</div>
        <div v-else-if="discoverError" class="state-msg error">{{ discoverError }}</div>
        <div v-else-if="!discoverData?.nginx_available" class="state-msg muted">
          {{ t('ui.etc_nginx_sites_available_not_found_on_this_server') }}
        </div>
        <div v-else-if="!discoverData.candidates.length" class="state-msg muted">
          {{ t('ui.no_config_files_found_in_etc_nginx_sites_available') }}
        </div>
        <template v-else>
          <p class="discover-hint">
            {{ t('ui.select_configs_to_import_as_sites_already_registered_configs') }}
          </p>
          <div class="candidate-list">
            <label
              v-for="c in discoverData.candidates"
              :key="c.config_file_path"
              class="candidate-row"
            >
              <input
                type="checkbox"
                :value="c.config_file_path"
                v-model="selectedPaths"
                :disabled="c.already_exists"
                class="cand-check"
              />
              <div class="cand-info">
                <span class="cand-name">{{ c.name }}</span>
                <span class="cand-path">{{ c.config_file_path }}</span>
                <span v-if="c.already_exists" class="cand-exists">{{ t('ui.already_added') }}</span>
                <span v-else-if="c.server_names.length" class="cand-meta">
                  {{ c.server_names.join(', ') }}
                </span>
              </div>
            </label>
          </div>
          <p v-if="importError" class="form-error">{{ importError }}</p>
          <div class="modal-actions">
            <button class="btn-ghost" @click="showDiscover = false">{{ t('common.cancel') }}</button>
            <button
              class="btn-primary"
              :disabled="importing || !selectedPaths.length"
              @click="doImport"
            >
              {{ importing ? t('ui.importing') : t('ui.import_length', { length: selectedPaths.length }) }}
            </button>
          </div>
        </template>
      </div>
    </BaseModal>
  </div>
</template>

<script setup lang="ts">
import { ref, onMounted, onUnmounted } from 'vue'
import { useSitesStore } from '@/stores/sites'
import SiteCard from '@/components/sites/SiteCard.vue'
import BaseModal from '@/components/ui/BaseModal.vue'
import { sitesApi } from '@/api/index'
import type { SiteType, ServiceManager, NginxDiscoverResponse } from '@/types/sites'
import { useLocaleStore } from '@/stores/locale'

const { t } = useLocaleStore()


const store = useSitesStore()

let siteRefresh: ReturnType<typeof setInterval> | undefined
onMounted(() => {
  void store.fetchSites()
  siteRefresh = setInterval(() => {
    if (!document.hidden && !store.loading && !store.error) void store.fetchSites(true)
  }, 30_000)
})
onUnmounted(() => clearInterval(siteRefresh))

const showForm = ref(false)
const submitting = ref(false)
const formError = ref('')
const logPathsRaw = ref('')

const defaultForm = () => ({
  name: '',
  type: 'nginx' as SiteType,
  service_manager: 'systemd' as ServiceManager,
  service_name: '',
  config_file_path: '',
  description: '',
})

const form = ref(defaultForm())

function cancelForm() {
  showForm.value = false
  form.value = defaultForm()
  logPathsRaw.value = ''
  formError.value = ''
}

// ── nginx discovery ────────────────────────────────────────────
const showDiscover = ref(false)
const discoverLoading = ref(false)
const discoverError = ref('')
const discoverData = ref<NginxDiscoverResponse | null>(null)
const selectedPaths = ref<string[]>([])
const importing = ref(false)
const importError = ref('')

async function openDiscover() {
  showDiscover.value = true
  discoverLoading.value = true
  discoverError.value = ''
  discoverData.value = null
  selectedPaths.value = []
  try {
    const { data } = await sitesApi.discoverNginx()
    discoverData.value = data
    selectedPaths.value = data.candidates
      .filter(c => !c.already_exists)
      .map(c => c.config_file_path)
  } catch (e: any) {
    discoverError.value = e.response?.data?.detail || t('ui.failed_to_scan_nginx')
  } finally {
    discoverLoading.value = false
  }
}

async function doImport() {
  importing.value = true
  importError.value = ''
  try {
    await sitesApi.importNginx(selectedPaths.value)
    showDiscover.value = false
    await store.fetchSites()
  } catch (e: any) {
    importError.value = e.response?.data?.detail || t('ui.import_failed')
  } finally {
    importing.value = false
  }
}

async function submitForm() {
  formError.value = ''
  submitting.value = true
  try {
    const log_paths = logPathsRaw.value
      .split(',')
      .map(s => s.trim())
      .filter(Boolean)

    await store.createSite({
      name: form.value.name,
      type: form.value.type,
      service_manager: form.value.service_manager,
      service_name: form.value.service_name,
      config_file_path: form.value.config_file_path || undefined,
      log_paths: log_paths.length ? log_paths : undefined,
      description: form.value.description || undefined,
    })
    cancelForm()
  } catch (e: any) {
    formError.value = e.response?.data?.detail || t('ui.failed_to_create_site')
  } finally {
    submitting.value = false
  }
}
</script>

<style scoped>
.sites-page { padding: 20px; display: flex; flex-direction: column; gap: 16px; }

.page-header { display: flex; align-items: center; justify-content: space-between; flex-wrap: wrap; gap: 8px; }
.page-title { font-size: 16px; font-weight: 700; color: var(--fg); }
.header-actions { display: flex; gap: 8px; }

.add-btn {
  background: none;
  border: 1px solid var(--accent-border);
  color: var(--accent);
  font-family: var(--font);
  font-size: 11px;
  padding: 5px 12px;
  border-radius: 3px;
  cursor: pointer;
  transition: all var(--transition);
}
.add-btn:hover { background: var(--accent-dim); }
.add-btn.secondary { border-color: var(--border); color: var(--fg-muted); }
.add-btn.secondary:hover { border-color: var(--fg-dim); color: var(--fg); background: none; }

.state-msg { font-size: 12px; color: var(--fg-muted); padding: 40px 0; text-align: center; }
.state-msg.error { color: var(--danger); }
.state-msg.muted { color: var(--fg-dim); }

.sites-grid {
  display: grid;
  grid-template-columns: repeat(auto-fill, minmax(260px, 1fr));
  gap: 10px;
}

/* Discover modal specifics */
.site-form, .discover-body { display: flex; flex-direction: column; gap: 12px; }
.discover-hint { font-size: 11px; color: var(--fg-muted); line-height: 1.5; }

.candidate-list { display: flex; flex-direction: column; gap: 4px; max-height: 300px; overflow-y: auto; }
.candidate-row {
  display: flex; align-items: flex-start; gap: 10px; padding: 8px 10px;
  border: 1px solid var(--border); border-radius: var(--radius-sm); cursor: pointer;
  transition: border-color var(--transition);
}
.candidate-row:has(.cand-check:not(:disabled)):hover { border-color: var(--accent-border); }
.candidate-row:has(.cand-check:disabled) { opacity: 0.5; cursor: default; }
.cand-check { margin-top: 2px; flex-shrink: 0; accent-color: var(--accent); }
.cand-info { display: flex; flex-direction: column; gap: 2px; min-width: 0; }
.cand-name {
  font-size: 12px; font-weight: 600; color: var(--fg);
  min-width: 0; overflow: hidden; white-space: nowrap; text-overflow: ellipsis;
}
.cand-path { font-size: 10px; color: var(--fg-dim); font-family: monospace; word-break: break-all; }
.cand-exists { font-size: 10px; color: var(--accent); }
.cand-meta { font-size: 10px; color: var(--fg-muted); }

@media (max-width: 640px) {
  .sites-page { padding: 12px; gap: 12px; }
  .sites-grid { grid-template-columns: 1fr; }
  .header-actions { flex-wrap: wrap; }
}

/* Modal */
.modal-overlay {
  position: fixed;
  inset: 0;
  background: rgba(0, 0, 0, 0.6);
  display: flex;
  align-items: center;
  justify-content: center;
  z-index: 100;
}

.modal {
  background: var(--bg-card);
  border: 1px solid var(--border);
  border-radius: var(--radius);
  width: 440px;
  max-width: 95vw;
  max-height: 90vh;
  overflow-y: auto;
}

.modal-header {
  display: flex;
  align-items: center;
  justify-content: space-between;
  padding: 14px 16px;
  border-bottom: 1px solid var(--border);
}
.modal-title { font-size: 13px; font-weight: 600; }
.close-btn {
  background: none; border: none; color: var(--fg-dim); font-size: 12px;
  cursor: pointer; padding: 2px 4px; line-height: 1;
}
.close-btn:hover { color: var(--fg); }

.modal-body { padding: 16px; display: flex; flex-direction: column; gap: 12px; }

.form-row { display: flex; flex-direction: column; gap: 4px; }
.form-label { font-size: 10px; text-transform: uppercase; letter-spacing: 0.06em; color: var(--fg-dim); }
.form-input {
  background: var(--bg-input);
  border: 1px solid var(--border);
  color: var(--fg);
  font-family: var(--font);
  font-size: 12px;
  padding: 6px 8px;
  border-radius: var(--radius-sm);
  outline: none;
  transition: border-color var(--transition);
}
.form-input:focus { border-color: var(--accent-border); }
.form-hint { font-size: 10px; color: var(--fg-dim); }

.form-error { font-size: 11px; color: var(--danger); padding: 6px 10px; background: var(--danger-dim); border-radius: var(--radius-sm); }

.modal-actions { display: flex; justify-content: flex-end; gap: 8px; padding-top: 4px; }

.btn-ghost {
  background: none; border: 1px solid var(--border); color: var(--fg-dim);
  font-family: var(--font); font-size: 11px; padding: 5px 12px; border-radius: 3px;
  cursor: pointer; transition: all var(--transition);
}
.btn-ghost:hover { border-color: var(--fg-dim); color: var(--fg); }

.btn-primary {
  background: var(--accent-dim); border: 1px solid var(--accent-border); color: var(--accent);
  font-family: var(--font); font-size: 11px; padding: 5px 14px; border-radius: 3px;
  cursor: pointer; transition: all var(--transition);
}
.btn-primary:hover:not(:disabled) { background: rgba(0,255,136,0.15); }
.btn-primary:disabled { opacity: 0.4; cursor: not-allowed; }
</style>
