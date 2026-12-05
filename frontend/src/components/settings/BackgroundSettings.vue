<template>
  <div>
    <p class="description">{{ t('ui.choose_a_photo_once_adjust_its_crop_and_save') }}</p>
    <p v-if="bg.error || error" role="alert" class="error">{{ error || bg.error }} <button @click="bg.loadShared()">{{ t('ui.reload') }}</button></p>
    <div class="photo-toolbar">
      <button class="primary" :disabled="busy || !bg.ready" @click="pickPhoto()">{{ t('ui.choose_photo') }}</button>
      <button v-if="bg.settings.sourceVersion" :disabled="busy" @click="adjustOriginal">{{ t('ui.adjust_last_uploaded_photo') }}</button>
      <span class="hint">{{ t('ui.one_upload_select_screens_and_crops_in_the_next') }}</span>
    </div>
    <p v-if="!bg.ready" role="status" class="description">{{ t('ui.loading_server_backgrounds') }}</p>
    <div v-else class="screen-previews">
      <article v-for="item in backgroundTargets" :key="item.key" class="screen-card">
        <div class="preview" :style="previewStyle(item.key)"><span>{{ t(item.label) }}</span></div>
        <div class="screen-caption"><span>{{ bg.settings.targets[item.key].type === 'color' ? t('ui.theme_color') : bg.settings.targets[item.key].type === 'image' ? t('ui.photo') : t('ui.gradient') }}</span><button :aria-label="t('ui.customize_label', { label: t(item.label) })" @click="customize(item.key)">{{ t('ui.customize') }}</button></div>
      </article>
    </div>
    <p class="hint">{{ t('ui.the_android_server_chooser_has_its_own_local_photo') }}</p>
    <details ref="details" class="individual-settings">
      <summary>{{ t('ui.settings_for_an_individual_screen') }}</summary>
      <div class="editor-controls">
        <label>{{ t('ui.screen') }}<select v-model="target"><option v-for="item in backgroundTargets" :key="item.key" :value="item.key">{{ t(item.label) }}</option></select></label>
        <label>{{ t('ui.background') }}<select :value="config.type" @change="bg.setBackground(target, { type: value($event) as BgConfig['type'] })"><option value="color">{{ t('ui.theme_color') }}</option><option value="gradient">{{ t('ui.gradient') }}</option><option value="image">{{ t('ui.photo') }}</option></select></label>
        <template v-if="config.type === 'gradient'">
          <label>{{ t('ui.start_color') }}<input type="color" :value="config.gradientStart" @change="bg.setBackground(target, { gradientStart: value($event) })" /></label>
          <label>{{ t('ui.end_color') }}<input type="color" :value="config.gradientEnd" @change="bg.setBackground(target, { gradientEnd: value($event) })" /></label>
          <label>{{ t('ui.angle') }} {{ config.gradientAngle }}°<input type="range" min="0" max="360" :value="config.gradientAngle" @change="bg.setBackground(target, { gradientAngle: +value($event) })" /></label>
        </template>
        <div v-if="config.type === 'image'" class="actions"><button :disabled="busy" @click="pickPhoto([target])">{{ t('ui.change_this_photo') }}</button><button v-if="bg.imageUrl(target)" :disabled="busy" @click="cropExisting">{{ t('ui.adjust_this_crop') }}</button></div>
        <template v-if="config.type !== 'color'">
          <label v-for="control in controls" :key="control.key">{{ control.label }} · {{ config[control.key] }}{{ control.unit }}<input type="range" :min="control.min" :max="control.max" :value="config[control.key]" @change="bg.setBackground(target, { [control.key]: +value($event) })" /></label>
        </template>
        <div class="actions"><button :disabled="busy" @click="run(() => bg.copy(target, backgroundTargets.map(t => t.key)))">{{ t('ui.use_this_background_on_all_three_screens') }}</button><button :disabled="busy" @click="run(() => bg.reset(target))">{{ t('ui.reset_this_screen') }}</button></div>
      </div>
    </details>
    <p class="hint" role="status">{{ busy || bg.saving ? t('ui.saving_to_server') : t('ui.photos_and_display_settings_are_saved_on_this_server') }}</p>
    <input ref="fileInput" type="file" accept="image/*" hidden @change="choose" />
    <BackgroundCrop :source="cropSource" :initial-targets="cropTargets" @close="cropSource = null" />
  </div>
</template>
<script setup lang="ts">
import { computed, ref } from 'vue'
import api from '@/api'
import { backgroundApi, type BackgroundTarget, type BgConfig } from '@/api/backgrounds'
import { backgroundTargets, useBackgroundStore } from '@/stores/background'
import BackgroundCrop from './BackgroundCrop.vue'
import { useLocaleStore } from '@/stores/locale'

const { t } = useLocaleStore()

const bg = useBackgroundStore(), target = ref<BackgroundTarget>('app')
const config = computed(() => bg.settings.targets[target.value])
const busy = ref(false), error = ref(''), fileInput = ref<HTMLInputElement | null>(null), cropSource = ref<Blob | null>(null)
const details = ref<HTMLDetailsElement | null>(null), cropTargets = ref<BackgroundTarget[] | undefined>()
const controls = [
  { key: 'blur' as const, label: t('ui.blur'), min: 0, max: 20, unit: 'px' },
  { key: 'brightness' as const, label: t('ui.brightness'), min: 30, max: 150, unit: '%' },
  { key: 'overlay' as const, label: t('ui.contrast_overlay'), min: 0, max: 80, unit: '%' },
]
function previewStyle(destination: BackgroundTarget) {
  const cfg = bg.settings.targets[destination]
  return { backgroundImage: cfg.type === 'gradient' ? bg.gradientPreview(cfg) : cfg.type === 'image' && bg.imageUrl(destination) ? `url("${bg.imageUrl(destination)}")` : undefined }
}
function value(e: Event) { return (e.target as HTMLInputElement).value }
function customize(destination: BackgroundTarget) { target.value = destination; if (details.value) { details.value.open = true; details.value.scrollIntoView({ block: 'nearest' }) } }
async function run(action: () => Promise<unknown>) { busy.value = true; error.value = ''; try { await action() } catch { error.value = t('ui.the_background_could_not_be_saved_please_try_again') } finally { busy.value = false } }
function pickPhoto(destinations?: BackgroundTarget[]) { cropTargets.value = destinations; fileInput.value?.click() }
function choose(e: Event) {
  const input = e.target as HTMLInputElement, file = input.files?.[0]; input.value = ''; error.value = ''
  if (!file) return
  if (file.size > 20 * 1024 * 1024) { error.value = t('ui.image_too_large_max_20_mb'); return }
  cropSource.value = file
}
async function adjustOriginal() { cropTargets.value = undefined; await run(async () => { cropSource.value = (await backgroundApi.source()).data }) }
async function cropExisting() { cropTargets.value = [target.value]; await run(async () => { cropSource.value = (await api.get(bg.imageUrl(target.value)!, { responseType: 'blob' })).data }) }
</script>
<style scoped>
.description { color: var(--fg-muted); font-size: 11px; line-height: 1.7; margin: 16px 0; }
.photo-toolbar, .actions { display: flex; flex-wrap: wrap; gap: 8px; align-items: center; }
button, select { font: 11px var(--font); padding: 9px 12px; color: var(--fg-muted); background: var(--bg-input); border: 1px solid var(--border); border-radius: var(--radius-sm); }
button { cursor: pointer; transition: color var(--transition), border-color var(--transition); }
button:hover, button.primary { color: var(--accent); border-color: var(--accent-border); } button.primary { background: var(--accent-dim); } button:disabled { opacity: .5; cursor: default; }
.screen-previews { display: grid; grid-template-columns: repeat(3, minmax(0, 1fr)); gap: 12px; margin-top: 20px; }
.screen-card { border: 1px solid var(--border); border-radius: var(--radius); overflow: hidden; min-width: 0; }
.preview { height: 140px; background: var(--bg); background-size: cover; background-position: center; display: flex; align-items: end; }
.preview span { width: 100%; padding: 10px; background: rgba(0,0,0,.65); color: #fff; font-size: 11px; }
.screen-caption { padding: 8px; display: flex; justify-content: space-between; align-items: center; gap: 8px; font-size: 10px; color: var(--fg-dim); } .screen-caption button { padding: 6px 8px; }
.individual-settings { border-top: 1px solid var(--border); margin-top: 16px; padding-top: 16px; }
summary { cursor: pointer; color: var(--fg-muted); font-size: 11px; }
.editor-controls { display: flex; flex-direction: column; gap: 16px; margin-top: 16px; }
label { display: flex; flex-direction: column; gap: 8px; color: var(--fg-muted); font-size: 11px; }
input[type=range] { width: 100%; accent-color: var(--accent); } input[type=color] { width: 48px; height: 28px; border: none; background: transparent; }
.hint { color: var(--fg-dim); font-size: 10px; line-height: 1.7; margin: 10px 0; }
.error { color: var(--danger); font-size: 11px; margin: 8px 0; }
@media(max-width: 600px) { .screen-previews { grid-template-columns: 1fr; } .preview { height: 120px; } }
</style>
