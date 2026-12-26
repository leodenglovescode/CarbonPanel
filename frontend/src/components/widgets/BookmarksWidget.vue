<template>
  <BaseCard>
    <template #header>
      <span class="card-title">{{ t('ui.quick_links') }}</span>
      <button ref="addButton" type="button" class="add-btn" :disabled="formOpen" @click="openAdd" :title="t('ui.add_bookmark')" :aria-label="t('ui.add_bookmark')">+</button>
    </template>

    <!-- Add / Edit form -->
    <form v-if="formOpen" class="bm-form" :aria-busy="saving" @submit.prevent="submitForm" @keydown.esc.stop.prevent="closeForm" @click.stop>
      <div class="form-fields">
        <label class="bm-field">
          {{ t('ui.bookmark_url') }}
          <input ref="urlInput" v-model="formUrl" :disabled="saving" class="bm-input" inputmode="url" placeholder="https://…" required spellcheck="false" autocapitalize="off" />
        </label>
        <label class="bm-field">
          {{ t('ui.title') }}
          <input v-model="formTitle" :disabled="saving" class="bm-input" />
        </label>
        <label class="bm-field">
          {{ t('ui.icon_url_optional') }}
          <input v-model="formIconUrl" :disabled="saving" class="bm-input" inputmode="url" spellcheck="false" autocapitalize="off" />
        </label>
      </div>
      <div v-if="formError" class="form-error" role="alert">{{ formError }}</div>
      <div class="form-row">
        <button type="button" class="fm-cancel" :disabled="saving" @click="closeForm">{{ t('common.cancel') }}</button>
        <button type="submit" class="fm-save" :disabled="saving || !formUrl.trim()">
          {{ saving ? t('settings.saving') : editId ? t('common.save') : t('common.add') }}
        </button>
      </div>
    </form>

    <div v-else-if="!bookmarks.length && !loadError" class="empty-state">
      {{ t('ui.no_links_yet_click') }} <strong>+</strong> {{ t('ui.to_add_one') }}
    </div>

    <div v-else class="bm-grid">
      <div v-for="bm in bookmarks" :key="bm.id" class="bm-tile">
        <a :id="`bookmark-${bm.id}`" :href="safeHref(bm.url)" target="_blank" rel="noopener noreferrer" class="bm-link" @click.stop>
          <div class="bm-icon-wrap">
            <img
              v-if="!iconErrors.has(bm.id)"
              class="bm-icon"
              :src="iconSrc(bm)"
              alt=""
              @error="onIconError($event, bm)"
            />
            <div v-else class="bm-icon-fallback" :style="{ background: tileColor(bm.title) }" aria-hidden="true">
              {{ bm.title.charAt(0).toUpperCase() }}
            </div>
          </div>
          <span class="bm-label">{{ bm.title }}</span>
        </a>
        <div class="bm-actions">
          <button class="bm-edit" @click.stop="openEdit(bm)" :title="t('common.edit')" :aria-label="`${t('common.edit')} · ${bm.title}`">✎</button>
          <button class="bm-del" @click.stop="deleteBookmark(bm.id)" :disabled="deleting" :title="t('ui.remove')" :aria-label="`${t('ui.remove')} · ${bm.title}`">×</button>
        </div>
      </div>
    </div>
    <div v-if="loadError" class="form-error" role="alert">{{ loadError }}</div>
    <div v-if="deleteError" class="form-error" role="alert">{{ deleteError }}</div>
  </BaseCard>
</template>

<script setup lang="ts">
import { ref, reactive, nextTick, onMounted } from 'vue'
import { isAxiosError } from 'axios'
import BaseCard from '@/components/ui/BaseCard.vue'
import { bookmarksApi, type BookmarkInfo } from '@/api'
import { useLocaleStore } from '@/stores/locale'

const { t } = useLocaleStore()


const bookmarks = ref<BookmarkInfo[]>([])
const iconErrors = reactive(new Set<string>())

const formOpen = ref(false)
const addButton = ref<HTMLButtonElement | null>(null)
const urlInput = ref<HTMLInputElement | null>(null)
const editId = ref<string | null>(null)
const formTitle = ref('')
const formUrl = ref('')
const formIconUrl = ref('')
const formError = ref('')
const loadError = ref('')
const deleteError = ref('')
const saving = ref(false)
const deleting = ref(false)

function failureMessage(error: unknown, fallback: string) {
  const detail = isAxiosError(error) ? error.response?.data?.detail : undefined
  return typeof detail === 'string' && detail.trim() ? detail : fallback
}

// Bookmark URLs are user-supplied and rendered straight into an <a href>/
// <img src> — without a scheme allowlist, a "bookmark" of javascript:... or
// data:... would execute in-page on click instead of navigating.
function isHttpUrl(value: string): boolean {
  try {
    const u = new URL(value)
    return u.protocol === 'http:' || u.protocol === 'https:'
  } catch {
    return false
  }
}

function safeHref(url: string): string {
  return isHttpUrl(url) ? url : '#'
}

onMounted(async () => {
  try {
    const { data } = await bookmarksApi.list()
    bookmarks.value = data
  } catch (error) {
    loadError.value = failureMessage(error, t('ui.failed_to_load_bookmarks'))
  }
})

function faviconUrl(url: string) {
  try {
    const domain = new URL(url).hostname
    return `https://www.google.com/s2/favicons?sz=64&domain_url=${domain}`
  } catch { return '' }
}

function iconSrc(bm: BookmarkInfo) {
  if (bm.icon_url && isHttpUrl(bm.icon_url)) return bm.icon_url
  return isHttpUrl(bm.url) ? faviconUrl(bm.url) : ''
}

function onIconError(e: Event, bm: BookmarkInfo) {
  iconErrors.add(bm.id)
  ;(e.target as HTMLImageElement).style.display = 'none'
}

const PALETTE = ['#4f46e5','#0891b2','#059669','#d97706','#dc2626','#7c3aed','#db2777','#0284c7']
function tileColor(title: string) {
  let hash = 0
  for (let i = 0; i < title.length; i++) hash = (hash * 31 + title.charCodeAt(i)) & 0xffffffff
  return PALETTE[Math.abs(hash) % PALETTE.length]
}

async function showForm() {
  formError.value = ''
  formOpen.value = true
  await nextTick()
  urlInput.value?.focus()
}

function openAdd() {
  editId.value = null
  formTitle.value = ''
  formUrl.value = ''
  formIconUrl.value = ''
  void showForm()
}

function openEdit(bm: BookmarkInfo) {
  editId.value = bm.id
  formTitle.value = bm.title
  formUrl.value = bm.url
  formIconUrl.value = bm.icon_url || ''
  void showForm()
}

async function closeForm() {
  if (saving.value) return
  const id = editId.value
  formOpen.value = false
  editId.value = null
  formError.value = ''
  await nextTick()
  const bookmark = id ? document.getElementById(`bookmark-${id}`) : null
  const focusTarget = bookmark ?? addButton.value
  focusTarget?.focus()
}

async function submitForm() {
  const url = formUrl.value.trim()
  if (saving.value || !url) return
  if (!isHttpUrl(url)) {
    formError.value = t('ui.url_must_start_with_http_or_https')
    return
  }
  const iconUrlTrimmed = formIconUrl.value.trim()
  if (iconUrlTrimmed && !isHttpUrl(iconUrlTrimmed)) {
    formError.value = t('ui.icon_url_must_start_with_http_or_https')
    return
  }
  formError.value = ''
  const title = formTitle.value.trim() || url
  const icon_url = formIconUrl.value.trim() || null
  const sort_order = editId.value
    ? (bookmarks.value.find(b => b.id === editId.value)?.sort_order ?? 0)
    : bookmarks.value.length
  saving.value = true
  try {
    if (editId.value) {
      const { data } = await bookmarksApi.update(editId.value, { title, url, icon_url, sort_order })
      const idx = bookmarks.value.findIndex(b => b.id === editId.value)
      if (idx !== -1) bookmarks.value[idx] = data
    } else {
      const { data } = await bookmarksApi.create({ title, url, icon_url, sort_order })
      bookmarks.value.push(data)
    }
  } catch (error) {
    formError.value = failureMessage(error, t('ui.failed_to_save_changes'))
  } finally {
    saving.value = false
  }
  if (!formError.value) {
    await closeForm()
  } else if (document.activeElement === document.body) {
    await nextTick()
    urlInput.value?.focus()
  }
}

async function deleteBookmark(id: string) {
  if (deleting.value) return
  deleting.value = true
  deleteError.value = ''
  try {
    await bookmarksApi.delete(id)
    bookmarks.value = bookmarks.value.filter(b => b.id !== id)
  } catch (error) {
    deleteError.value = failureMessage(error, t('ui.failed_to_remove_bookmark'))
  } finally {
    deleting.value = false
  }
}
</script>

<style scoped>
.card-title { font-size: 10px; font-weight: 600; letter-spacing: 0.08em; text-transform: uppercase; color: var(--fg-muted); }

.add-btn {
  background: none;
  border: 1px solid var(--border);
  color: var(--fg-dim);
  font-family: var(--font);
  font-size: 14px;
  line-height: 1;
  width: 20px;
  height: 20px;
  border-radius: 4px;
  cursor: pointer;
  display: flex;
  align-items: center;
  justify-content: center;
  transition: all var(--transition);
}
.add-btn:hover { border-color: var(--accent-border); color: var(--accent); background: var(--accent-dim); }

.empty-state { font-size: 11px; color: var(--fg-dim); padding: 4px 0; }

/* App-icon grid */
.bm-grid {
  display: flex;
  flex-wrap: wrap;
  gap: 12px;
  align-content: flex-start;
}

.bm-tile {
  position: relative;
  display: flex;
  flex-direction: column;
  align-items: center;
  width: 68px;
}

.bm-link {
  display: flex;
  flex-direction: column;
  align-items: center;
  gap: 6px;
  text-decoration: none;
  color: var(--fg);
  width: 100%;
}

.bm-icon-wrap {
  width: 48px;
  height: 48px;
  border-radius: 12px;
  background: var(--bg-subtle, rgba(128,128,128,0.08));
  border: 1px solid var(--border);
  display: flex;
  align-items: center;
  justify-content: center;
  overflow: hidden;
  transition: border-color var(--transition), box-shadow var(--transition);
  flex-shrink: 0;
}
.bm-tile:hover .bm-icon-wrap {
  border-color: var(--accent-border);
  box-shadow: 0 0 0 2px var(--accent-border);
}

.bm-icon { width: 32px; height: 32px; object-fit: contain; }

.bm-icon-fallback {
  width: 100%;
  height: 100%;
  display: flex;
  align-items: center;
  justify-content: center;
  font-size: 20px;
  font-weight: 700;
  color: #fff;
  border-radius: 12px;
}

.bm-label {
  font-size: 10px;
  text-align: center;
  white-space: nowrap;
  overflow: hidden;
  text-overflow: ellipsis;
  width: 100%;
  color: var(--fg-muted);
}

/* Edit / Delete overlay buttons */
.bm-actions {
  position: absolute;
  top: -5px;
  right: 2px;
  display: none;
  gap: 2px;
}
.bm-tile:hover .bm-actions,
.bm-tile:focus-within .bm-actions { display: flex; }

@media (any-pointer: coarse) {
  .bm-actions {
    display: flex;
    position: static;
    justify-content: center;
    margin-top: 4px;
  }
}

.bm-edit, .bm-del {
  background: var(--bg-card);
  border: 1px solid var(--border);
  color: var(--fg-dim);
  font-size: 10px;
  width: 24px;
  height: 24px;
  border-radius: 4px;
  cursor: pointer;
  display: flex;
  align-items: center;
  justify-content: center;
  padding: 0;
  line-height: 1;
  transition: color var(--transition), border-color var(--transition);
}
.bm-edit:hover { color: var(--accent); border-color: var(--accent-border); }
.bm-del:hover { color: var(--danger); border-color: rgba(255,68,68,0.4); }

/* Inline add/edit form */
.bm-form { display: flex; flex-direction: column; gap: 8px; }
.form-fields { display: flex; flex-direction: column; gap: 6px; }
.bm-field { display: flex; flex-direction: column; gap: 4px; font-size: 11px; color: var(--fg-muted); }
.bm-input {
  background: var(--bg);
  border: 1px solid var(--border);
  border-radius: var(--radius-sm);
  color: var(--fg);
  font-family: var(--font);
  font-size: 11px;
  padding: 5px 8px;
  width: 100%;
  box-sizing: border-box;
  outline: none;
  transition: border-color var(--transition);
}
.bm-input:focus { border-color: var(--accent-border); }
.form-error { font-size: 10px; color: var(--danger); }
.form-row { display: flex; gap: 6px; justify-content: flex-end; }
.fm-cancel, .fm-save {
  background: none;
  border: 1px solid var(--border);
  color: var(--fg-muted);
  font-family: var(--font);
  font-size: 10px;
  padding: 4px 12px;
  border-radius: var(--radius-sm);
  cursor: pointer;
  transition: all var(--transition);
}
.fm-cancel:hover { color: var(--fg); }
.fm-save { border-color: var(--accent-border); color: var(--accent); background: var(--accent-dim); }
.fm-save:hover { filter: brightness(1.1); }
.fm-save:disabled { opacity: 0.4; cursor: not-allowed; }

@media (pointer: coarse) {
  .bm-input { min-height: 36px; font-size: 16px; }
  .fm-cancel, .fm-save { min-height: 36px; }
}
</style>
