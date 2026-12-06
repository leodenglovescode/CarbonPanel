<template>
  <div class="settings-page">
    <main ref="mainEl" class="settings-main">
      <div class="settings-container">
        <div class="page-title">
          <router-link to="/" class="back-link">{{ t('ui.dashboard') }}</router-link>
          <h1>{{ t('nav.settings') }}</h1>
        </div>

        <label class="settings-search">
          <span class="sr-only">{{ t('ui.search_settings') }}</span>
          <input v-model="settingsSearch" type="search" :placeholder="t('ui.search_settings_layout_password_updates')" :aria-label="t('ui.search_settings')" />
          <button v-if="settingsSearch" type="button" :aria-label="t('ui.clear_settings_search')" @click="settingsSearch = ''">{{ t('logs.clear') }}</button>
        </label>
        <div class="settings-workspace">
          <nav class="settings-nav" :aria-label="t('ui.settings_categories')">
            <button v-for="group in settingsGroups" :key="group.id" class="category-button" :aria-pressed="!settingsSearch.trim() && activeGroup === group.id" @click="selectGroup(group.id)">
              <strong>{{ group.label }}</strong><span>{{ group.description }}</span>
            </button>
          </nav>
          <div class="settings-sections">
            <header class="settings-category-header">
              <h2>{{ settingsSearch.trim() ? t('ui.search_results') : currentGroup.label }}</h2>
              <p>{{ settingsSearch.trim() ? t('ui.length_matching_sections', { length: visibleSections.length }) : currentGroup.description }}</p>
              <nav v-if="visibleSections.length" class="section-shortcuts" :aria-label="t('ui.sections_in_this_category')">
                <button v-for="section in visibleSections" :key="section.id" @click="scrollTo(section.id)">{{ section.label }}</button>
              </nav>
            </header>
            <div v-if="!visibleSections.length" class="settings-empty" role="status"><h3>{{ t('ui.no_matching_settings') }}</h3><p>{{ t('ui.try_a_different_word_such_as_background_password_or') }}</p><button @click="settingsSearch = ''">{{ t('ui.clear_search') }}</button></div>
            <div id="section-dashboard" v-show="sectionVisible('section-dashboard')" class="section">
              <div class="section-header"><span class="section-title">{{ t('ui.dashboard_layout') }}</span></div>
              <label class="dashboard-placement">
                <input type="checkbox" role="switch" :checked="layoutStore.automatic" @change="layoutStore.setAutomatic(($event.target as HTMLInputElement).checked)" />
                <span><strong>{{ t('ui.automatic_placement') }}</strong><small>{{ t('ui.keep_related_metrics_together_and_fit_cards_to_the') }}</small></span>
              </label>
            </div>

            <!-- Theme Section -->
            <div id="section-appearance" v-show="sectionVisible('section-appearance')" class="section">
              <div class="section-header">
                <span class="section-title">{{ t('settings.appearance') }}</span>
                <span :class="['badge', theme.theme === 'dark' ? 'badge-gray' : 'badge-green']">
                  {{ theme.theme }}
                </span>
              </div>
              <p class="section-desc">{{ t('ui.switch_between_dark_and_light_mode') }}</p>
              <div class="theme-toggle-row">
                <button
                  type="button"
                  :class="['theme-btn', { active: theme.theme === 'dark' }]"
                  @click="theme.setTheme('dark')"
                >{{ t('ui.dark') }}</button>
                <button
                  type="button"
                  :class="['theme-btn', { active: theme.theme === 'light' }]"
                  @click="theme.setTheme('light')"
                >{{ t('ui.light') }}</button>
                <button
                  type="button"
                  :class="['theme-btn', { active: theme.theme === 'auto' }]"
                  @click="theme.setTheme('auto')"
                >{{ t('ui.auto') }}</button>
              </div>
              <label class="style-field" style="margin-top: 20px">
                <span class="style-lbl">{{ t('ui.surface_transparency') }} {{ bg.settings.surfaceTransparency }}%</span>
                <input type="range" class="interval-slider" min="0" max="90" step="1" :disabled="!bg.ready" :value="bg.settings.surfaceTransparency" @input="bg.setTransparency(+($event.target as HTMLInputElement).value)" />
                <span class="style-hint">{{ t('ui.let_the_background_show_through_cards_the_sidebar_navigation') }}</span>
              </label>
              <p v-if="bg.error" class="upload-error" role="alert">{{ bg.error }}</p>
            </div>

            <!-- Stylistic Settings Section -->
            <div id="section-style" v-show="sectionVisible('section-style')" class="section">
              <div class="section-header stylistic-header">
                <span class="section-title">{{ t('settings.stylistic') }}</span>
                <span :class="['badge', theme.hasStyleOverrides ? 'badge-green' : 'badge-gray']">
                  {{ theme.hasStyleOverrides ? t('ui.customized') : t('ui.defaults') }}
                </span>
              </div>
              <p class="section-desc">
                {{ t('ui.adjust_visual_styling_only_theme_mode_stays_unchanged_and') }}
              </p>

              <div class="style-grid">
                <label v-for="field in colorFields" :key="field.key" class="style-field">
                  <span class="style-lbl">{{ field.label }}</span>
                  <div class="color-control">
                    <input
                      type="color"
                      class="color-picker"
                      :value="theme.resolvedStyleSettings[field.key]"
                      @input="updateColorSetting(field.key, ($event.target as HTMLInputElement).value)"
                    />
                    <code class="color-value">{{ theme.resolvedStyleSettings[field.key] }}</code>
                  </div>
                </label>
              </div>

              <div class="style-toggles">
                <div class="toggle-setting-row">
                  <div>
                    <span class="style-lbl">{{ t('ui.high_contrast_mode') }}</span>
                    <p class="style-toggle-desc">
                      {{ t('ui.brighter_text_and_darker_backgrounds_for_night_viewing') }}
                    </p>
                  </div>
                  <button
                    type="button"
                    :class="['theme-btn', 'contrast-btn', { active: isHighContrast }]"
                    @click="updateHighContrast(!isHighContrast)"
                  >
                    {{ isHighContrast ? t('common.on') : t('common.off') }}
                  </button>
                </div>

                <div class="toggle-setting-row">
                  <div>
                    <span class="style-lbl">{{ t('ui.animation_level') }}</span>
                    <p class="style-toggle-desc">
                      {{ t('ui.control_how_much_motion_is_used_for_buttons_hovers') }}
                    </p>
                  </div>
                  <div class="theme-toggle-row animation-toggle-row">
                    <button
                      type="button"
                      :class="['theme-btn', { active: selectedAnimationLevel === 'all' }]"
                      @click="updateAnimationLevel('all')"
                    >
                      {{ t('ui.all_animations') }}
                    </button>
                    <button
                      type="button"
                      :class="['theme-btn', { active: selectedAnimationLevel === 'reduced' }]"
                      @click="updateAnimationLevel('reduced')"
                    >
                      {{ t('ui.reduced_animations') }}
                    </button>
                    <button
                      type="button"
                      :class="['theme-btn', { active: selectedAnimationLevel === 'none' }]"
                      @click="updateAnimationLevel('none')"
                    >
                      {{ t('ui.no_animations') }}
                    </button>
                  </div>
                </div>
              </div>

              <div class="typography-grid">
                <label class="style-field style-field-wide">
                  <span class="style-lbl">{{ t('ui.font') }}</span>
                  <select
                    class="style-select"
                    :value="theme.resolvedStyleSettings.font"
                    @change="updateFont(($event.target as HTMLSelectElement).value)"
                  >
                    <option v-for="option in fontOptions" :key="option.label" :value="option.value">
                      {{ option.label }}
                    </option>
                  </select>
                </label>

                <label class="style-field style-field-wide">
                  <span class="style-lbl">{{ t('ui.base_font_size') }}</span>
                  <div class="font-size-control">
                    <input
                      type="range"
                      class="interval-slider"
                      :value="theme.resolvedStyleSettings.fontSize"
                      min="10"
                      max="18"
                      step="1"
                      @input="updateFontSize(parseInt(($event.target as HTMLInputElement).value))"
                    />
                    <span class="font-size-value">{{ theme.resolvedStyleSettings.fontSize }}{{ t('ui.px') }}</span>
                  </div>
                </label>
              </div>

              <div class="style-reset-row">
                <BaseButton
                  variant="ghost"
                  :disabled="!theme.hasStyleOverrides"
                  @click="resetStyleSettings"
                >
                  {{ t('ui.return_stylistic_settings_to_defaults') }}
                </BaseButton>
              </div>
            </div>

            <!-- Background Section -->
            <div id="section-backgrounds" v-show="sectionVisible('section-backgrounds')" class="section">
              <div class="section-header">
                <span class="section-title">{{ t('settings.backgrounds') }}</span>
                <span :class="['badge', bg.hasCustomBg ? 'badge-green' : 'badge-gray']">
                  {{ bg.hasCustomBg ? 'customized' : 'defaults' }}
                </span>
              </div>
              <BackgroundSettings />
            </div>

            <!-- Display Preferences Section -->
            <div id="section-display" v-show="sectionVisible('section-display')" class="section">
              <div class="section-header">
                <span class="section-title">{{ t('settings.display') }}</span>
                <span class="badge badge-gray">{{ t('ui.units') }}</span>
              </div>
              <p class="section-desc">{{ t('ui.choose_how_memory_and_network_speed_are_displayed_across') }}</p>

              <div class="display-pref-row">
                <div>
                  <span class="style-lbl">{{ t('ui.ram_unit') }}</span>
                  <p class="style-toggle-desc">{{ t('ui.show_memory_values_in_gigabytes_or_megabytes') }}</p>
                </div>
                <div class="theme-toggle-row">
                  <button
                    type="button"
                    :class="['theme-btn', { active: displayPrefs.ramUnit === 'gb' }]"
                    @click="displayPrefs.setRamUnit('gb')"
                  >GB</button>
                  <button
                    type="button"
                    :class="['theme-btn', { active: displayPrefs.ramUnit === 'mb' }]"
                    @click="displayPrefs.setRamUnit('mb')"
                  >MB</button>
                </div>
              </div>

              <div class="display-pref-row">
                <div>
                  <span class="style-lbl">{{ t('ui.network_speed_unit') }}</span>
                  <p class="style-toggle-desc">{{ t('ui.mb_s_megabytes_per_second_mbps_megabits_per_second') }}</p>
                </div>
                <div class="theme-toggle-row">
                  <button
                    type="button"
                    :class="['theme-btn', { active: displayPrefs.networkUnit === 'mb_s' }]"
                    @click="displayPrefs.setNetworkUnit('mb_s')"
                  >{{ t('ui.mb_s') }}</button>
                  <button
                    type="button"
                    :class="['theme-btn', { active: displayPrefs.networkUnit === 'mbps' }]"
                    @click="displayPrefs.setNetworkUnit('mbps')"
                  >{{ t('ui.mbps') }}</button>
                </div>
              </div>

              <div class="display-pref-row">
                <div>
                  <span class="style-lbl">{{ t('ui.storage_unit') }}</span>
                  <p class="style-toggle-desc">{{ t('ui.gb_always_shows_gigabytes_tb_auto_switches_to_terabytes') }}</p>
                </div>
                <div class="theme-toggle-row">
                  <button
                    type="button"
                    :class="['theme-btn', { active: displayPrefs.storageUnit === 'gb' }]"
                    @click="displayPrefs.setStorageUnit('gb')"
                  >GB</button>
                  <button
                    type="button"
                    :class="['theme-btn', { active: displayPrefs.storageUnit === 'auto_tb' }]"
                    @click="displayPrefs.setStorageUnit('auto_tb')"
                  >{{ t('ui.tb_auto') }}</button>
                  <button
                    type="button"
                    :class="['theme-btn', { active: displayPrefs.storageUnit === 'tb' }]"
                    @click="displayPrefs.setStorageUnit('tb')"
                  >{{ t('ui.always_tb') }}</button>
                </div>
              </div>
            </div>

            <!-- Update Frequency Section -->
            <div id="section-frequency" v-show="sectionVisible('section-frequency')" class="section">
              <div class="section-header">
                <span class="section-title">{{ t('settings.frequency') }}</span>
                <span class="badge badge-green">{{ intervalLabel }}</span>
              </div>
              <p class="section-desc">{{ t('ui.how_often_the_dashboard_polls_new_metrics_lower_more') }}</p>

              <div class="interval-control">
                <span class="interval-bound">0.4s</span>
                <input
                  type="range"
                  class="interval-slider"
                  :value="metrics.updateInterval"
                  min="0.4"
                  max="30"
                  step="0.2"
                  @input="onSliderInput"
                />
                <span class="interval-bound">30s</span>
              </div>

              <div class="interval-presets">
                <button
                  v-for="p in presets"
                  :key="p.value"
                  type="button"
                  :class="['preset-btn', { active: metrics.updateInterval === p.value }]"
                  @click="applyPreset(p.value)"
                >{{ p.label }}</button>
              </div>
            </div>

            <!-- Alerts Section -->
            <div id="section-alerts" v-show="sectionVisible('section-alerts')" class="section">
              <div class="section-header">
                <span class="section-title">{{ t('settings.alerts') }}</span>
                <span class="badge badge-gray">{{ t('ui.always_on_monitoring') }}</span>
              </div>
              <p class="section-desc">{{ t('ui.configure_thresholds_sustained_timeframes_and_severity_for_cpu_ram') }}</p>

              <div class="disk-scope">
                <span class="style-lbl">{{ t('ui.disk_alert_source') }}</span>
                <div class="theme-toggle-row disk-scope-toggle">
                  <button
                    type="button"
                    :class="['theme-btn', { active: alerts.diskScope === 'physical' }]"
                    @click="alerts.setDiskScope('physical')"
                  >
                    {{ t('ui.actual_disks_only') }}
                  </button>
                  <button
                    type="button"
                    :class="['theme-btn', { active: alerts.diskScope === 'all' }]"
                    @click="alerts.setDiskScope('all')"
                  >
                    {{ t('ui.all_mounts') }}
                  </button>
                </div>
                <p class="disk-scope-note">
                  {{ t('ui.default_is_actual_storage_devices_only_so_virtual_mounts') }}
                </p>
              </div>

              <div class="alert-rules">
                <div v-for="metric in alertMetrics" :key="metric.key" class="alert-rule">
                  <div class="alert-rule-header">
                    <div>
                      <span class="alert-rule-label">{{ metric.label }}</span>
                      <p class="alert-rule-desc">{{ metric.description }}</p>
                    </div>
                    <span
                      :class="[
                        'alert-severity-badge',
                        `severity-${alerts.severities[metric.key]}`,
                      ]"
                    >{{ alerts.severities[metric.key] }}</span>
                  </div>
                  <div class="alert-rule-controls">
                    <label class="alert-threshold-field">
                      <span class="style-lbl">{{ t('ui.threshold') }}</span>
                      <span class="alert-threshold-input-wrap">
                        <input
                          type="number"
                          class="alert-threshold-input"
                          :value="alerts.thresholds[metric.key]"
                          min="0"
                          :max="metric.max"
                          :step="metric.step"
                          @input="alerts.setThreshold(
                            metric.key,
                            Number.parseFloat(($event.target as HTMLInputElement).value),
                          )"
                        />
                        <span class="alert-threshold-unit">{{ metric.unit }}</span>
                      </span>
                      <span class="alert-off-note">
                        {{ alerts.thresholds[metric.key] === 0 ? t('common.disabled') : t('ui.set_to_0_to_disable') }}
                      </span>
                    </label>
                    <label class="alert-duration-field">
                      <span class="style-lbl">{{ t('ui.sustain_for') }}</span>
                      <span class="alert-threshold-input-wrap">
                        <input
                          type="number"
                          class="alert-threshold-input"
                          :value="alerts.durations[metric.key]"
                          min="0"
                          max="86400"
                          step="1"
                          @input="alerts.setDuration(
                            metric.key,
                            Number.parseFloat(($event.target as HTMLInputElement).value),
                          )"
                        />
                        <span class="alert-threshold-unit">{{ t('ui.seconds') }}</span>
                      </span>
                      <span class="alert-off-note">
                        {{ alerts.durations[metric.key] === 0 ? t('ui.immediate') : t('ui.continuous_breach') }}
                      </span>
                    </label>
                    <div class="alert-severity-control">
                      <span class="style-lbl">{{ t('ui.severity') }}</span>
                      <div class="theme-toggle-row">
                        <button
                          v-for="severity in severityOptions"
                          :key="severity.value"
                          type="button"
                          :class="[
                            'theme-btn',
                            'severity-btn',
                            `severity-${severity.value}`,
                            { active: alerts.severities[metric.key] === severity.value },
                          ]"
                          @click="alerts.setSeverity(metric.key, severity.value)"
                        >{{ severity.label }}</button>
                      </div>
                    </div>
                  </div>
                </div>
              </div>
            </div>

            <div id="section-version" v-show="sectionVisible('section-version')" class="section">
              <div class="section-header">
                <span class="section-title">{{ t('settings.version') }}</span>
                <span
                  :class="[
                    'badge',
                    versionInfo?.update_available &&
                      !versionInfo?.update_in_progress &&
                      !versionInfo?.check_in_progress
                      ? 'badge-green'
                      : 'badge-gray',
                  ]"
                >
                  {{
                    versionInfo?.browser_updates_available === false
                      ? t('ui.manual_updates')
                      : restarting || versionInfo?.restart_pending
                        ? t('ui.restarting')
                        : versionInfo?.update_in_progress
                          ? t('ui.installing')
                          : versionInfo?.check_in_progress
                            ? t('ui.checking')
                            : versionInfo?.update_available
                              ? t('ui.update_available')
                              : t('ui.up_to_date')
                  }}
                </span>
              </div>
              <p v-if="versionInfo?.browser_updates_available === false" class="section-desc">
                {{ t('ui.the_browser_updater_needs_setup_run') }} <code>carbonpanelctl update</code> {{ t('ui.as_root_over_ssh_once_to_install_the_updater') }}
              </p>
              <p v-else class="section-desc">
                {{ t('ui.check_the_installed_github_branch_for_new_commits_and') }}
              </p>

              <div class="version-grid">
                <div class="info-row">
                  <span class="info-lbl">{{ t('ui.current') }}</span>
                  <span class="info-val">
                    {{ versionInfo?.current_version ?? t('common.unknown') }}
                    <span v-if="versionInfo?.current_commit" class="commit-id">
                      {{ versionInfo.current_commit.slice(0, 8) }}
                    </span>
                  </span>
                </div>
                <div class="info-row">
                  <span class="info-lbl">{{ t('ui.latest') }}</span>
                  <span class="info-val">
                    {{ versionInfo?.latest_version ?? t('ui.not_checked_yet') }}
                    <span v-if="versionInfo?.latest_commit" class="commit-id">
                      {{ versionInfo.latest_commit.slice(0, 8) }}
                    </span>
                  </span>
                </div>
                <div class="info-row">
                  <span class="info-lbl">{{ t('ui.checked') }}</span>
                  <span class="info-val text-muted">{{ versionInfo?.checked_at ?? t('ui.never') }}</span>
                </div>
                <div v-if="versionInfo?.error" class="info-row">
                  <span class="info-lbl">{{ t('docker.status') }}</span>
                  <span class="info-val text-muted">{{ versionInfo.error }}</span>
                </div>
              </div>

              <div
                v-if="restarting"
                :class="['restart-countdown', { 'restart-countdown-timeout': restartTimedOut }]"
              >
                <div class="restart-countdown-num">
                  {{ restartTimedOut ? '!' : restartCountdown > 0 ? restartCountdown : '…' }}
                </div>
                <div class="restart-countdown-copy">
                  <strong>
                    {{ restartTimedOut ? t('ui.panel_did_not_reconnect_automatically') : t('ui.panel_is_restarting') }}
                  </strong>
                  <template v-if="restartTimedOut">
                    <span>
                      {{ t('ui.the_automatic_wait_has_stopped_reload_now_if_the') }}
                    </span>
                    <div class="restart-countdown-actions">
                      <BaseButton variant="ghost" @click="retryRestartConnection">{{ t('ui.try_again') }}</BaseButton>
                      <BaseButton variant="primary" @click="reloadPanel">{{ t('ui.reload_now') }}</BaseButton>
                    </div>
                  </template>
                  <span v-else>
                    {{ t('ui.checking_every_2_seconds') }}
                    {{ restartCountdown > 0 ? t('ui.restartcountdown_s_until_manual_controls_appear', { restartCountdown: restartCountdown }) : t('ui.reconnecting') }}
                    {{ t('ui.this_page_will_reload_as_soon_as_the_updated') }}
                  </span>
                </div>
              </div>

              <template v-else>
                <div class="version-actions">
                  <BaseButton
                    variant="ghost"
                    :disabled="versionInfo?.browser_updates_available === false || versionActionLoading || !!versionInfo?.update_in_progress"
                    @click="checkForUpdates"
                  >
                    {{ versionInfo?.check_in_progress ? t('ui.checking_2') : t('ui.check_for_updates') }}
                  </BaseButton>

                  <BaseButton
                    variant="primary"
                    :disabled="
                      versionInfo?.browser_updates_available === false || versionActionLoading ||
                        !versionInfo?.update_available ||
                        !!versionInfo?.update_in_progress ||
                        !!versionInfo?.check_in_progress
                    "
                    @click="installUpdate"
                  >
                    {{
                      versionInfo?.update_in_progress
                        ? t('ui.installing_2')
                        : versionActionLoading
                          ? t('ui.working')
                          : t('ui.install_update')
                    }}
                  </BaseButton>

                  <a
                    v-if="versionInfo?.notes_url || versionInfo?.release_url"
                    class="version-link"
                    :href="versionInfo?.notes_url || versionInfo?.release_url || '#'"
                    target="_blank"
                    rel="noreferrer"
                  >
                    {{ t('ui.view_release_notes') }}
                  </a>
                </div>

                <div v-if="installing" class="update-progress">
                  <div class="update-progress-copy">
                    <span class="update-progress-label">{{ updateStepLabel }}</span>
                    <span class="update-progress-percent">{{ updateProgressPercent }}%</span>
                  </div>
                  <div
                    class="update-progress-track"
                    role="progressbar"
                    :aria-valuenow="updateProgressPercent"
                    aria-valuemin="0"
                    aria-valuemax="100"
                  >
                    <div class="update-progress-fill" :style="{ width: updateProgressPercent + '%' }" />
                  </div>
                </div>

                <p v-if="versionSuccess" class="success-msg">{{ versionSuccess }}</p>
                <p v-if="versionError" class="error-msg">{{ versionError }}</p>
              </template>

              <div class="log-box-wrap">
                <div class="log-box-header">
                  <span class="log-box-title">{{ t('ui.service_logs') }}</span>
                  <span v-if="logsLoading" class="log-box-hint">{{ t('ui.refreshing_2') }}</span>
                  <button class="log-refresh-btn" :disabled="logsLoading" @click="fetchServiceLogs">↺</button>
                </div>
                <div ref="logsBox" class="log-box">
                  <template v-if="serviceLogs.length">
                    <div v-for="(line, i) in serviceLogs" :key="i" class="log-line">{{ line }}</div>
                  </template>
                  <div v-else class="log-empty">{{ t('ui.no_logs_yet_run_a_check_or_update_to') }}</div>
                </div>
              </div>
            </div>

            <!-- 2FA Section -->
            <div id="section-2fa" v-show="sectionVisible('section-2fa')" class="section">
              <div class="section-header">
                <span class="section-title">{{ t('settings.twofa') }}</span>
                <span :class="['badge', auth.user?.totp_enabled ? 'badge-green' : 'badge-gray']">
                  {{ auth.user?.totp_enabled ? 'enabled' : 'disabled' }}
                </span>
              </div>

              <!-- Enable flow -->
              <template v-if="!auth.user?.totp_enabled">
                <p class="section-desc">{{ t('ui.add_an_extra_layer_of_security_with_a_totp') }}</p>

                <div v-if="!setupData" class="setup-start">
                  <BaseInput
                    v-model="setupPassword"
                    :label="t('ui.current_password_2')"
                    id="setup-password"
                    type="password"
                    autocomplete="current-password"
                    required
                  />
                  <p v-if="setupError" class="error-msg">{{ setupError }}</p>
                  <BaseButton
                    variant="ghost"
                    @click="startSetup"
                    :disabled="setupLoading || !setupPassword"
                  >
                    {{ setupLoading ? t('ui.loading') : t('ui.set_up_2fa') }}
                  </BaseButton>
                </div>

                <div v-else class="setup-flow">
                  <div class="qr-block">
                    <p class="step-label">{{ t('ui.1_scan_with_your_authenticator_app') }}</p>
                    <canvas ref="qrCanvas" class="qr-canvas" />
                    <details class="manual-entry">
                      <summary>{{ t('ui.enter_key_manually') }}</summary>
                      <code class="secret-key">{{ setupData.secret }}</code>
                    </details>
                  </div>

                  <form class="confirm-form" @submit.prevent="handleEnable">
                    <p class="step-label">{{ t('ui.2_enter_the_6_digit_code_to_confirm') }}</p>
                    <BaseInput
                      v-model="confirmCode"
                      :label="t('ui.code')"
                      id="enable-code"
                      placeholder="000000"
                      inputmode="numeric"
                      maxlength="6"
                      autofocus
                    />
                    <p v-if="enableError" class="error-msg">{{ enableError }}</p>
                    <BaseButton variant="primary" :disabled="confirmCode.length !== 6 || enableLoading">
                      {{ enableLoading ? t('ui.verifying') : t('ui.enable_2fa') }}
                    </BaseButton>
                  </form>
                </div>
              </template>

              <!-- Disable flow -->
              <template v-else>
                <p class="section-desc">{{ t('ui.2fa_is_active_re_enter_your_password_and_current') }}</p>
                <form class="confirm-form" @submit.prevent="handleDisable">
                  <BaseInput
                    v-model="disablePassword"
                    :label="t('ui.current_password_2')"
                    id="disable-password"
                    type="password"
                    autocomplete="current-password"
                    required
                  />
                  <BaseInput
                    v-model="disableCode"
                    :label="t('ui.current_totp_code')"
                    id="disable-code"
                    placeholder="000000"
                    inputmode="numeric"
                    maxlength="6"
                  />
                  <p v-if="disableError" class="error-msg">{{ disableError }}</p>
                  <BaseButton variant="danger" :disabled="!disablePassword || disableCode.length !== 6 || disableLoading">
                    {{ disableLoading ? t('ui.disabling') : t('ui.disable_2fa') }}
                  </BaseButton>
                </form>
              </template>
            </div>

            <!-- Passkeys Section -->
            <div id="section-passkeys" v-show="sectionVisible('section-passkeys')" class="section">
              <div class="section-header">
                <span class="section-title">{{ t('ui.passkeys') }}</span>
                <span class="badge badge-gray">{{ passkeys.length }}</span>
              </div>
              <p class="section-desc">
                {{ t('ui.passkeys_are_a_passwordless_sign_in_method_protected_by') }}
              </p>

              <p v-if="!passkeySupport.available" class="passkey-compat">
                {{ passkeySupport.reason }} {{ t('ui.open_carbonpanel_through_a_stable_https_hostname_whose_certificate') }}
              </p>

              <div v-if="passkeysLoading" class="section-loading">{{ t('ui.loading') }}</div>
              <div v-else-if="!passkeys.length" class="section-empty">{{ t('ui.no_passkeys_registered') }}</div>
              <div v-else class="device-list">
                <div v-for="passkey in passkeys" :key="passkey.id" class="device-row">
                  <div class="device-info">
                    <span class="device-name">{{ passkey.device_name }}</span>
                    <span class="device-meta">
                      {{ passkey.rp_id }} {{ t('ui.added') }} {{ fmtDate(passkey.created_at) }}
                      <template v-if="passkey.last_used_at"> {{ t('ui.used_2') }} {{ fmtDate(passkey.last_used_at) }}</template>
                    </span>
                  </div>
                  <button
                    class="revoke-btn"
                    :disabled="passkeyBusy || !passkeyPassword || (auth.user?.totp_enabled && passkeyTotp.length !== 6)"
                    :title="t('ui.enter_your_password_and_current_2fa_code_below_before')"
                    @click="deletePasskey(passkey)"
                  >{{ t('ui.remove') }}</button>
                </div>
              </div>

              <div class="passkey-form">
                <BaseInput
                  v-if="passkeySupport.available"
                  v-model="passkeyName"
                  :label="t('ui.passkey_name')"
                  id="passkey-name"
                  :placeholder="t('ui.macbook_touch_id_yubikey_etc')"
                  maxlength="80"
                />
                <BaseInput
                  v-model="passkeyPassword"
                  :label="t('ui.current_password_2')"
                  id="passkey-password"
                  type="password"
                  autocomplete="current-password"
                />
                <BaseInput
                  v-if="auth.user?.totp_enabled"
                  v-model="passkeyTotp"
                  :label="t('ui.current_totp_code')"
                  id="passkey-totp"
                  placeholder="000000"
                  inputmode="numeric"
                  maxlength="6"
                />
                <BaseButton
                  v-if="passkeySupport.available"
                  variant="ghost"
                  :disabled="passkeyBusy || !passkeyName.trim() || !passkeyPassword || (auth.user?.totp_enabled && passkeyTotp.length !== 6)"
                  @click="registerPasskey"
                >
                  {{ passkeyBusy ? t('ui.waiting_for_passkey') : t('ui.add_passkey') }}
                </BaseButton>
              </div>
              <p v-if="passkeyError" class="error-msg">{{ passkeyError }}</p>
              <p v-if="passkeySuccess" class="success-msg">{{ passkeySuccess }}</p>
            </div>

            <!-- Account info + change credentials -->
            <div id="section-account" v-show="sectionVisible('section-account')" class="section">
              <div class="section-header">
                <span class="section-title">{{ t('settings.account') }}</span>
              </div>
              <div class="account-info">
                <div class="info-row">
                  <span class="info-lbl">{{ t('ui.username') }}</span>
                  <span class="info-val">{{ auth.user?.username }}</span>
                </div>
                <div class="info-row">
                  <span class="info-lbl">{{ t('ui.user_id') }}</span>
                  <span class="info-val text-muted">{{ auth.user?.id }}</span>
                </div>
              </div>

              <div class="change-creds-toggle">
                <button type="button" class="toggle-link" @click="showChangeCreds = !showChangeCreds">
                  {{ showChangeCreds ? t('ui.hide') : t('ui.change_username_password') }}
                </button>
              </div>

              <form v-if="showChangeCreds" class="confirm-form" @submit.prevent="handleChangeCreds">
                <BaseInput
                  v-model="credsForm.currentPassword"
                  :label="t('ui.current_password_2')"
                  id="current-password"
                  type="password"
                  placeholder="••••••••"
                  required
                />
                <BaseInput
                  v-model="credsForm.newUsername"
                  :label="t('ui.new_username_optional_2')"
                  id="new-username"
                  :placeholder="auth.user?.username ?? ''"
                />
                <BaseInput
                  v-model="credsForm.newPassword"
                  :label="t('ui.new_password_optional_min_8_chars')"
                  id="new-password"
                  type="password"
                  placeholder="••••••••"
                />
                <p v-if="credsError" class="error-msg">{{ credsError }}</p>
                <p v-if="credsSuccess" class="success-msg">{{ credsSuccess }}</p>
                <BaseButton
                  variant="primary"
                  :disabled="!credsForm.currentPassword || credsLoading"
                >
                  {{ credsLoading ? t('settings.saving') : t('ui.save_changes') }}
                </BaseButton>
              </form>
            </div>

            <!-- Language Section -->
            <div id="section-language" v-show="sectionVisible('section-language')" class="section">
              <div class="section-header">
                <span class="section-title">{{ t('settings.language') }}</span>
              </div>
              <p class="section-desc">{{ t('settings.languageDesc') }}</p>
              <select v-model="locale.preference" class="style-select language-select" :aria-label="t('settings.language')">
                <option value="system">{{ t('ui.system_language') }}</option>
                <option v-for="(name, code) in languageNames" :key="code" :value="code" :lang="code">
                  {{ name }}
                </option>
              </select>
            </div>

            <!-- Notifications Section -->
            <div id="section-webhooks" v-show="sectionVisible('section-webhooks')" class="section">
              <div class="section-header">
                <span class="section-title">{{ t('settings.webhooks') }}</span>
                <span class="badge badge-gray">{{ t('ui.count_configured', { count: webhooks.length }) }}</span>
              </div>
              <p class="section-desc">{{ t('settings.webhooksDesc') }}</p>

              <div v-if="!webhooks.length" class="section-desc">{{ t('settings.noWebhooks') }}</div>

              <div v-for="wh in webhooks" :key="wh.id" class="webhook-row">
                <div class="webhook-info">
                  <span class="webhook-label-line">
                    <span class="webhook-label">{{ wh.label || channelKindLabel(wh.kind) }}</span>
                    <span class="notification-kind">{{ channelKindLabel(wh.kind) }}</span>
                  </span>
                  <span class="webhook-url">{{ channelTarget(wh) }}</span>
                  <div class="notification-event-chips">
                    <button
                      v-for="event in webhookEventOptions"
                      :key="event.value"
                      type="button"
                      :class="['notification-event-chip', { active: wh.events.includes(event.value) }]"
                      :title="event.label"
                      @click="toggleWebhookEvent(wh, event.value)"
                    >{{ event.short }}</button>
                  </div>
                </div>
                <div class="webhook-actions">
                  <button
                    :class="['theme-btn', 'wh-toggle', { active: wh.enabled }]"
                    @click="toggleWebhook(wh)"
                  >{{ wh.enabled ? t('common.enabled') : t('common.disabled') }}</button>
                  <button class="theme-btn wh-test" @click="testWebhook(wh)">{{ t('settings.testWebhook') }}</button>
                  <button class="theme-btn wh-del" @click="deleteWebhook(wh.id)">{{ t('common.delete') }}</button>
                </div>
              </div>

              <div class="webhook-add-form">
                <div class="wh-events">
                  <span class="style-lbl">{{ t('settings.notificationType') }}</span>
                  <div class="theme-toggle-row">
                    <button
                      v-for="kind in notificationKinds"
                      :key="kind.value"
                      type="button"
                      :class="['theme-btn', { active: newWebhookKind === kind.value }]"
                      @click="selectNotificationKind(kind.value)"
                    >{{ kind.label }}</button>
                  </div>
                </div>

                <BaseInput
                  v-model="newWebhookLabel"
                  :label="t('settings.webhookLabel')"
                  id="wh-label"
                  :placeholder="t('settings.notificationLabelPlaceholder')"
                />

                <BaseInput
                  v-if="newWebhookKind === 'webhook'"
                  v-model="newWebhookUrl"
                  :label="t('settings.webhookUrl')"
                  id="wh-url"
                  placeholder="https://example.com/hooks/carbonpanel"
                />

                <template v-if="newWebhookKind === 'ntfy'">
                  <BaseInput
                    v-model="newWebhookUrl"
                    :label="t('settings.ntfyServer')"
                    id="ntfy-server"
                    placeholder="http://127.0.0.1:8080"
                  />
                  <BaseInput
                    v-model="newNtfyTopic"
                    :label="t('settings.ntfyTopic')"
                    id="ntfy-topic"
                    placeholder="carbonpanel-alerts"
                  />
                  <BaseInput
                    v-model="newNtfyToken"
                    :label="t('settings.ntfyToken')"
                    id="ntfy-token"
                    type="password"
                    :placeholder="t('settings.optionalToken')"
                    autocomplete="new-password"
                  />
                  <p class="credential-note">{{ t('settings.credentialsEncrypted') }}</p>
                </template>

                <template v-if="newWebhookKind === 'email'">
                  <div class="smtp-grid">
                    <BaseInput
                      v-model="newSmtpHost"
                      :label="t('settings.smtpHost')"
                      id="smtp-host"
                      :placeholder="t('ui.smtp_example_com')"
                    />
                    <BaseInput
                      v-model="newSmtpPort"
                      :label="t('settings.smtpPort')"
                      id="smtp-port"
                      type="number"
                      min="1"
                      max="65535"
                    />
                  </div>
                  <div class="wh-events">
                    <span class="style-lbl">{{ t('settings.smtpSecurity') }}</span>
                    <div class="theme-toggle-row">
                      <button
                        v-for="mode in smtpSecurityModes"
                        :key="mode.value"
                        type="button"
                        :class="['theme-btn', { active: newSmtpSecurity === mode.value }]"
                        @click="selectSmtpSecurity(mode.value)"
                      >{{ mode.label }}</button>
                    </div>
                  </div>
                  <div class="smtp-grid">
                    <BaseInput
                      v-model="newEmailFrom"
                      :label="t('settings.emailFrom')"
                      id="email-from"
                      type="email"
                      placeholder="carbonpanel@example.com"
                    />
                    <BaseInput
                      v-model="newEmailTo"
                      :label="t('settings.emailTo')"
                      id="email-to"
                      type="email"
                      placeholder="admin@example.com"
                    />
                  </div>
                  <div class="smtp-grid">
                    <BaseInput
                      v-model="newSmtpUsername"
                      :label="t('settings.smtpUsername')"
                      id="smtp-username"
                      autocomplete="username"
                      :placeholder="t('settings.optionalUsername')"
                    />
                    <BaseInput
                      v-model="newSmtpPassword"
                      :label="t('settings.smtpPassword')"
                      id="smtp-password"
                      type="password"
                      autocomplete="new-password"
                      :placeholder="t('settings.optionalPassword')"
                    />
                  </div>
                  <p
                    v-if="smtpCredentialsMismatch"
                    class="error-msg credential-validation"
                  >{{ t('settings.smtpCredentialsPairRequired') }}</p>
                  <p v-else class="credential-note">
                    {{ t('settings.smtpCredentialsOptionalPair') }}
                  </p>
                  <p class="credential-note">{{ t('settings.credentialsEncrypted') }}</p>
                </template>

                <div class="wh-events">
                  <span class="style-lbl">{{ t('settings.webhookEvents') }}</span>
                  <div class="theme-toggle-row">
                    <button
                      v-for="ev in webhookEventOptions"
                      :key="ev.value"
                      type="button"
                      :class="['theme-btn', { active: newWebhookEvents.includes(ev.value) }]"
                      @click="toggleEvent(ev.value)"
                    >{{ ev.label }}</button>
                  </div>
                </div>
                <p v-if="webhookError" class="error-msg">{{ webhookError }}</p>
                <p v-if="webhookSuccess" class="success-msg">{{ webhookSuccess }}</p>
                <BaseButton variant="ghost" :disabled="!canAddNotification || webhookLoading" @click="addWebhook">
                  {{ webhookLoading ? t('settings.saving') : t('settings.addWebhook') }}
                </BaseButton>
              </div>
            </div>

            <!-- Proxy Section -->
            <!-- Devices Section -->
            <div id="section-devices" v-show="sectionVisible('section-devices')" class="section">
              <div class="section-header">
                <span class="section-title">{{ t('sessions.title') }}</span>
                <span class="badge badge-gray">{{ devices.length }}</span>
              </div>
              <p class="section-desc">
                {{ t('ui.devices_currently_signed_in_revoking_a_session_immediately_invalidates') }}
              </p>
              <div v-if="devicesLoading" class="section-loading">{{ t('ui.loading') }}</div>
              <div v-else-if="!devices.length" class="section-empty">{{ t('sessions.noSessions') }}</div>
              <div v-else class="device-list">
                <div v-for="dev in devices" :key="dev.id" class="device-row">
                  <div class="device-info">
                    <span class="device-name">{{ dev.name }}</span>
                    <span class="device-meta">{{ dev.ip_address || t('ui.unknown_ip') }} {{ t('ui.last_seen') }} {{ fmtDate(dev.last_seen) }}</span>
                  </div>
                  <button class="revoke-btn" @click="revokeDevice(dev.id)">{{ t('ui.revoke') }}</button>
                </div>
              </div>
              <p v-if="devicesError" class="error-msg">{{ devicesError }}</p>
            </div>

            <!-- Paired Devices Section -->
            <div id="section-pairing" v-show="sectionVisible('section-pairing')" class="section">
              <div class="section-header">
                <span class="section-title">{{ t('ui.paired_devices') }}</span>
                <span class="badge badge-gray">{{ pairedCount }}</span>
              </div>
              <p class="section-desc">
                {{ t('ui.pair_the_carbonpanel_android_app_by_scanning_a_qr') }}
              </p>

              <div class="pair-endpoints">
                <div class="pair-subhead">{{ t('ui.addresses_to_embed_in_the_code') }}</div>
                <p class="pair-hint">
                  {{ t('ui.the_phone_tries_these_in_order_until_one_answers') }}
                </p>
                <label
                  v-for="ep in allEndpoints"
                  :key="ep.url"
                  class="pair-ep-row"
                >
                  <input type="checkbox" :value="ep.url" v-model="selectedEndpoints" />
                  <span class="pair-ep-url">{{ ep.url }}</span>
                  <span :class="['pair-ep-kind', `kind-${ep.kind}`]">{{ endpointKindLabel(ep.kind) }}</span>
                </label>

                <div class="pair-add-row">
                  <BaseInput
                    v-model="newEndpoint"
                    placeholder="https://panel.example.com"
                    @keyup.enter="addEndpoint"
                  />
                  <button class="theme-btn" :disabled="!newEndpoint.trim()" @click="addEndpoint">
                    {{ t('common.add') }}
                  </button>
                </div>
                <p v-if="endpointError" class="error-msg">{{ endpointError }}</p>
              </div>

              <div class="confirm-form">
                <BaseInput
                  v-model="pairAuthPassword"
                  :label="t('ui.current_password_2')"
                  id="pair-password"
                  type="password"
                  autocomplete="current-password"
                  required
                />
                <BaseInput
                  v-if="auth.user?.totp_enabled"
                  v-model="pairAuthTotp"
                  :label="t('ui.current_totp_code')"
                  id="pair-totp"
                  placeholder="000000"
                  inputmode="numeric"
                  maxlength="6"
                  required
                />
              </div>

              <div class="pair-actions">
                <button
                  class="theme-btn active"
                  :disabled="pairingBusy || !selectedEndpoints.length || !pairAuthPassword || (auth.user?.totp_enabled && pairAuthTotp.length !== 6)"
                  @click="startPairing"
                >
                  {{ pairing ? t('ui.new_code') : t('ui.pair_a_device') }}
                </button>
                <button v-if="pairing" class="theme-btn" @click="cancelPairing">{{ t('ui.done') }}</button>
              </div>

              <div v-if="pairing" class="pair-panel" :class="{ 'pair-panel--done': pairStatus === 'claimed' }">
                <!-- Corner brackets frame the code the way a scanner viewfinder
                 does, so it reads as "point a camera here" rather than as a
                 decorative image. -->
                <div class="pair-qr-frame" :class="{ 'is-stale': pairStatus === 'expired' }">
                  <span class="pair-corner pair-corner--tl" />
                  <span class="pair-corner pair-corner--tr" />
                  <span class="pair-corner pair-corner--bl" />
                  <span class="pair-corner pair-corner--br" />
                  <img
                    class="pair-qr"
                    :src="`data:image/png;base64,${pairing.qr_png_b64}`"
                    :alt="t('ui.pairing_qr_code')"
                  />
                  <div v-if="pairStatus === 'claimed'" class="pair-qr-veil">✓</div>
                  <div v-else-if="pairStatus === 'expired'" class="pair-qr-veil pair-qr-veil--stale">
                    {{ t('ui.expired') }}
                  </div>
                </div>

                <div class="pair-side">
                  <div class="pair-steps">
                    <div class="pair-step"><i>1</i><span>{{ t('ui.install_the_carbonpanel_app_on_your_phone') }}</span></div>
                    <div class="pair-step"><i>2</i><span>{{ t('ui.open_it_and_tap') }} <b>{{ t('ui.scan_pairing_code') }}</b></span></div>
                    <div class="pair-step"><i>3</i><span>{{ t('ui.point_the_camera_at_this_code') }}</span></div>
                  </div>

                  <div class="pair-status" :class="pairStatusClass">
                    <template v-if="pairStatus === 'claimed'">
                      {{ t('ui.paired_with') }} {{ pairedName || 'device' }} {{ t('ui.it_s_ready_to_use') }}
                    </template>
                    <template v-else-if="pairStatus === 'expired'">
                      {{ t('ui.code_expired_generate_a_new_one_to_try_again') }}
                    </template>
                    <template v-else>
                      <span class="pair-pulse" />{{ t('ui.waiting_for_a_device_to_scan') }}
                    </template>
                  </div>

                  <!-- Time pressure is the point: the code is single-use and
                   short-lived, so the countdown is shown rather than left to
                   expire silently. -->
                  <div v-if="pairStatus === 'pending'" class="pair-timer">
                    <div class="pair-timer-bar">
                      <div class="pair-timer-fill" :style="{ width: pairTimerPct + '%' }" />
                    </div>
                    <span class="pair-timer-text">{{ pairCountdown }}s</span>
                  </div>

                  <div v-if="pairStatus === 'pending'" class="pair-manual">
                    <label v-if="pairing.manual_payload" class="pair-manual-label">
                      {{ t('ui.paste_full_pairing_code') }}
                      <input
                        class="pair-code pair-paste"
                        :value="pairing.manual_payload"
                        readonly
                        spellcheck="false"
                        autocomplete="off"
                        @focus="selectPairingText"
                      />
                    </label>
                    <template v-else-if="!pairing.certificate_fingerprint">
                      <span class="pair-manual-label">{{ t('ui.can_t_scan_type_this_code_in_the_app') }}</span>
                      <code class="pair-code">{{ pairing.code }}</code>
                    </template>
                  </div>
                </div>
              </div>
            </div>

            <div id="section-proxy" v-show="sectionVisible('section-proxy')" class="section">
              <div class="section-header">
                <span class="section-title">{{ t('ui.outbound_proxy') }}</span>
                <span :class="['badge', proxy.enabled ? 'badge-green' : 'badge-gray']">
                  {{ proxy.enabled ? 'enabled' : 'disabled' }}
                </span>
              </div>
              <p class="section-desc">
                {{ t('ui.route_update_checks_through_an_http_or_socks5_proxy') }}
              </p>

              <div class="proxy-row">
                <span class="style-lbl">{{ t('ui.enable_proxy') }}</span>
                <button
                  :class="['theme-btn', { active: proxy.enabled }]"
                  :disabled="proxySaving"
                  @click="setProxyEnabled(true)"
                >{{ t('common.on') }}</button>
                <button
                  :class="['theme-btn', { active: !proxy.enabled }]"
                  :disabled="proxySaving"
                  @click="setProxyEnabled(false)"
                >{{ t('common.off') }}</button>
              </div>

              <div class="proxy-row">
                <span class="style-lbl">{{ t('ui.type_2') }}</span>
                <button
                  :class="['theme-btn', { active: proxy.type === 'http' }]"
                  :disabled="proxySaving"
                  @click="setProxyType('http')"
                >HTTP</button>
                <button
                  :class="['theme-btn', { active: proxy.type === 'socks5' }]"
                  :disabled="proxySaving"
                  @click="setProxyType('socks5')"
                >SOCKS5</button>
              </div>

              <div class="proxy-fields">
                <div class="proxy-field">
                  <span class="style-lbl">{{ t('ui.host') }}</span>
                  <BaseInput v-model="proxy.host" placeholder="127.0.0.1" @blur="saveProxy" />
                </div>
                <div class="proxy-field proxy-field-port">
                  <span class="style-lbl">{{ t('ui.port_2') }}</span>
                  <BaseInput v-model.number="proxy.port" type="number" placeholder="7890" @blur="saveProxy" />
                </div>
              </div>

              <p v-if="proxyError" class="error-msg">{{ proxyError }}</p>
              <p v-if="proxySuccess" class="success-msg">{{ proxySuccess }}</p>

              <div class="proxy-actions">
                <BaseButton variant="ghost" :disabled="proxyTesting" @click="testProxy">
                  {{ proxyTesting ? t('ui.testing') : t('ui.test_connection') }}
                </BaseButton>
              </div>
            </div>
          </div>
        </div>
      </div>
    </main>
  </div>
</template>

<script setup lang="ts">
import { ref, computed, nextTick, onMounted, onUnmounted, watch } from 'vue'
import { useRoute } from 'vue-router'
import BaseButton from '@/components/ui/BaseButton.vue'
import BaseInput from '@/components/ui/BaseInput.vue'
import { useAuthStore } from '@/stores/auth'
import { useLayoutStore } from '@/stores/layout'
import { useMetricsStore } from '@/stores/metrics'
import { useThemeStore, type AnimationLevel } from '@/stores/theme'
import { useAlertsStore, type AlertRuleKey, type AlertSeverity } from '@/stores/alerts'
import BackgroundSettings from '@/components/settings/BackgroundSettings.vue'
import { useBackgroundStore } from '@/stores/background'
import { useDisplayPrefsStore } from '@/stores/displayPrefs'
import { useLocaleStore } from '@/stores/locale'
import { languageNames } from '@/i18n'
import { useDialogStore } from '@/stores/dialog'
import { useWebSocket } from '@/composables/useWebSocket'
import { settingsApi, systemApi, webhooksApi, proxyApi, devicesApi, pairingApi, passkeysApi, type SystemVersionResponse, type WebhookResponse, type WebhookCreate, type NotificationKind, type ProxyConfig, type DeviceInfo, type PairingEndpoint, type PairingStart, type PasskeyCredential } from '@/api'
import { createPasskey, passkeyAvailability } from '@/utils/passkeys'
import QRCode from 'qrcode'

const auth = useAuthStore()
const metrics = useMetricsStore()
const layoutStore = useLayoutStore()
const theme = useThemeStore()
const alerts = useAlertsStore()
const bg = useBackgroundStore()
const displayPrefs = useDisplayPrefsStore()
const locale = useLocaleStore()
const dialog = useDialogStore()
const { t } = locale
const { sendInterval } = useWebSocket()

const mainEl = ref<HTMLElement | null>(null)

const settingsSearch = ref('')
const activeGroup = ref('general')
const settingsGroups = computed(() => [
  { id: 'general', label: t('ui.general'), description: t('ui.dashboard_display_language_and_refresh_rate') },
  { id: 'appearance', label: t('settings.appearance'), description: t('ui.theme_backgrounds_colors_and_motion') },
  { id: 'notifications', label: t('settings.webhooks'), description: t('ui.alerts_and_webhook_delivery') },
  { id: 'security', label: t('ui.account_security'), description: t('ui.password_passkeys_sessions_and_paired_devices') },
  { id: 'server', label: t('ui.server'), description: t('ui.updates_service_logs_and_network_proxy') },
])
const currentGroup = computed(() => settingsGroups.value.find(group => group.id === activeGroup.value) || settingsGroups.value[0])
const navSections = computed(() => [
  { id: 'section-dashboard', group: 'general', label: t('ui.dashboard_layout'), keywords: 'automatic auto placement arrange cards widgets manual grid screen' },
  { id: 'section-appearance', group: 'appearance', label: t('ui.theme_transparency'), keywords: 'dark light auto appearance surfaces opacity' },
  { id: 'section-style', group: 'appearance', label: t('ui.colors_typography_motion'), keywords: 'stylistic style font size animation contrast accent reset' },
  { id: 'section-backgrounds', group: 'appearance', label: t('settings.backgrounds'), keywords: 'wallpaper image crop login mobile android picture' },
  { id: 'section-display', group: 'general', label: t('ui.display'), keywords: 'disks network interfaces metrics scale zoom' },
  { id: 'section-frequency', group: 'general', label: t('ui.refresh_rate'), keywords: 'frequency interval polling updates seconds live' },
  { id: 'section-alerts', group: 'notifications', label: t('ui.alerts'), keywords: 'threshold cpu ram memory disk gpu temperature severity warning critical' },
  { id: 'section-version', group: 'server', label: t('ui.updates_service_logs'), keywords: 'version release install restart backend check progress' },
  { id: 'section-2fa', group: 'security', label: t('ui.two_factor_authentication'), keywords: '2fa totp authenticator otp security' },
  { id: 'section-passkeys', group: 'security', label: t('ui.passkeys'), keywords: 'fingerprint biometric webauthn security key' },
  { id: 'section-account', group: 'security', label: t('settings.account'), keywords: 'username password login credentials' },
  { id: 'section-language', group: 'general', label: t('settings.language'), keywords: 'language locale translation' },
  { id: 'section-webhooks', group: 'notifications', label: t('settings.webhooks'), keywords: 'notifications webhook delivery url secret test' },
  { id: 'section-devices', group: 'security', label: t('nav.sessions'), keywords: 'devices active revoke token browser sign out' },
  { id: 'section-pairing', group: 'security', label: t('ui.paired_devices'), keywords: 'phone android qr pair endpoint certificate https' },
  { id: 'section-proxy', group: 'server', label: t('ui.outbound_proxy_2'), keywords: 'network http socks connection host port authentication' },
])
const visibleSections = computed(() => {
  const words = settingsSearch.value.toLocaleLowerCase().trim().split(/\s+/).filter(Boolean)
  return navSections.value.filter(section => words.length
    ? words.every(word => `${section.label} ${section.keywords}`.toLocaleLowerCase().includes(word))
    : section.group === activeGroup.value)
})
function sectionVisible(id: string) { return visibleSections.value.some(section => section.id === id) }
function selectGroup(id: string) {
  settingsSearch.value = ''; activeGroup.value = id
  mainEl.value?.scrollTo({ top: 0, behavior: 'instant' })
}
async function scrollTo(id: string) {
  const section = navSections.value.find(section => section.id === id)
  if (!section) return
  settingsSearch.value = ''; activeGroup.value = section.group
  await nextTick()
  const target = document.getElementById(id), container = mainEl.value
  if (!target || !container) return
  const delta = target.getBoundingClientRect().top - container.getBoundingClientRect().top
  container.scrollBy({ top: delta - 16, behavior: 'instant' })
}

// Lets the command palette (or any external link) jump straight to a section via #section-id
const route = useRoute()
watch(() => route.hash, (hash) => {
  if (!hash) return
  nextTick(() => scrollTo(hash.slice(1)))
}, { immediate: true })

const alertMetrics = computed<Array<{
  key: AlertRuleKey
  label: string
  description: string
  unit: string
  step: number
  max?: number
}>>(() => [
  { key: 'cpu', label: t('ui.cpu_usage'), description: t('ui.aggregate_utilization_across_all_cpu_cores'), unit: '%', step: 5, max: 100 },
  { key: 'ram', label: t('ui.ram_usage'), description: t('ui.percentage_of_physical_memory_currently_in_use'), unit: '%', step: 5, max: 100 },
  { key: 'disk', label: t('ui.disk_usage'), description: t('ui.used_capacity_on_each_selected_mount'), unit: '%', step: 5, max: 100 },
  { key: 'gpuUsage', label: t('ui.gpu_utilization'), description: t('ui.utilization_on_each_detected_nvidia_gpu'), unit: '%', step: 5, max: 100 },
  { key: 'gpuTemp', label: t('ui.gpu_temperature'), description: t('ui.temperature_on_each_detected_nvidia_gpu'), unit: '°C', step: 5, max: 150 },
  { key: 'networkRx', label: t('ui.network_receive'), description: t('ui.inbound_throughput_on_each_non_loopback_interface'), unit: 'MB/s', step: 0.1 },
  { key: 'networkTx', label: t('ui.network_transmit'), description: t('ui.outbound_throughput_on_each_non_loopback_interface'), unit: 'MB/s', step: 0.1 },
])

const severityOptions = computed<Array<{ value: AlertSeverity; label: string }>>(() => [
  { value: 'info', label: t('ui.info') },
  { value: 'warning', label: t('ui.warning') },
  { value: 'critical', label: t('ui.critical') },
])

const presets = [
  { label: '0.4s', value: 0.4 },
  { label: '1s',   value: 1 },
  { label: '2s',   value: 2 },
  { label: '5s',   value: 5 },
  { label: '10s',  value: 10 },
  { label: '30s',  value: 30 },
]

const colorFields = computed(() => [
  { key: 'bg', label: t('ui.app_background') },
  { key: 'bgCard', label: t('ui.card_background') },
  { key: 'bgInput', label: t('ui.input_background') },
  { key: 'border', label: t('ui.border') },
  { key: 'fg', label: t('ui.primary_text') },
  { key: 'fgMuted', label: t('ui.muted_text') },
  { key: 'fgDim', label: t('ui.dim_text') },
  { key: 'accent', label: t('ui.accent') },
  { key: 'warning', label: t('ui.warning') },
  { key: 'danger', label: t('ui.danger') },
  { key: 'info', label: t('ui.info') },
] as const)

type StyleColorKey = (typeof colorFields.value)[number]['key']

const fontOptions = computed(() => [
  { label: t('ui.jetbrains_mono'), value: "'JetBrains Mono', 'Fira Code', 'Cascadia Code', monospace" },
  { label: t('ui.fira_code'), value: "'Fira Code', 'JetBrains Mono', 'Cascadia Code', monospace" },
  { label: t('ui.cascadia_code'), value: "'Cascadia Code', 'JetBrains Mono', 'Fira Code', monospace" },
  { label: t('ui.system_sans'), value: "Inter, system-ui, -apple-system, BlinkMacSystemFont, 'Segoe UI', sans-serif" },
  { label: t('ui.system_serif'), value: "Georgia, 'Times New Roman', serif" },
])

const intervalLabel = computed(() => {
  const v = metrics.updateInterval
  return v < 1 ? `${v.toFixed(1)}s` : `${v % 1 === 0 ? v.toFixed(0) : v.toFixed(1)}s`
})

const isHighContrast = computed(() => theme.resolvedStyleSettings.highContrast)
const selectedAnimationLevel = computed<AnimationLevel>(
  () => theme.resolvedStyleSettings.animationLevel,
)

function onSliderInput(e: Event) {
  const val = parseFloat((e.target as HTMLInputElement).value)
  metrics.setUpdateInterval(val)
  sendInterval(val)
}

function applyPreset(val: number) {
  metrics.setUpdateInterval(val)
  sendInterval(val)
}

function updateColorSetting(key: StyleColorKey, value: string) {
  theme.setStyleSetting(key, value)
}

function updateHighContrast(value: boolean) {
  theme.setStyleSetting('highContrast', value)
}

function updateAnimationLevel(value: 'all' | 'reduced' | 'none') {
  theme.setStyleSetting('animationLevel', value)
}

function updateFont(value: string) {
  theme.setStyleSetting('font', value)
}

function updateFontSize(value: number) {
  theme.setStyleSetting('fontSize', Math.min(18, Math.max(10, value)))
}

function resetStyleSettings() {
  theme.resetStyleSettings()
}

function wait(ms: number) {
  return new Promise((resolve) => window.setTimeout(resolve, ms))
}

const versionInfo = ref<SystemVersionResponse | null>(null)
const versionActionLoading = ref(false)
const versionError = ref('')
const versionSuccess = ref('')

const serviceLogs = ref<string[]>([])
const logsLoading = ref(false)
const logsBox = ref<HTMLElement | null>(null)

async function fetchServiceLogs() {
  logsLoading.value = true
  try {
    const res = await systemApi.serviceLogs()
    serviceLogs.value = res.data.lines
    await nextTick()
    if (logsBox.value) logsBox.value.scrollTop = logsBox.value.scrollHeight
  } catch {
    // silently ignore — not critical
  } finally {
    logsLoading.value = false
  }
}

// True network-level failure (request never got a response — backend process
// down/restarting) vs. a normal HTTP error response from a live server. Only
// the former means "the panel is mid-restart," which is what the reconnect
// countdown below reacts to.
function isNetworkFailure(e: any): boolean {
  return !e.response
}

// Returns whether the backend was actually reachable (a network failure
// means "no response at all," not "responded with an error").
async function loadVersionInfo(): Promise<boolean> {
  versionError.value = ''

  try {
    const res = await systemApi.version()
    versionInfo.value = res.data
    if (res.data.error) {
      versionError.value = res.data.error
    }
    return true
  } catch (e: any) {
    versionError.value = e.response?.data?.detail || t('ui.failed_to_load_version_status')
    return !isNetworkFailure(e)
  }
}

async function checkForUpdates() {
  if (versionInfo.value?.update_in_progress) return

  versionActionLoading.value = true
  versionError.value = ''
  versionSuccess.value = ''

  try {
    const { data } = await systemApi.checkUpdates()
    const expectedCheckId = data.check_id
    versionSuccess.value = data.message || t('ui.checking_for_updates')

    let matchedRequest = false
    const deadline = Date.now() + 90_000
    while (Date.now() < deadline) {
      await wait(1000)
      const [reachable] = await Promise.all([loadVersionInfo(), fetchServiceLogs()])
      if (!reachable) {
        throw new Error('Backend became unreachable during the update check')
      }

      const info = versionInfo.value
      if (!info || info.check_id !== expectedCheckId) continue
      matchedRequest = true
      if (
        info.check_state === 'queued' ||
        info.check_state === 'running' ||
        info.check_in_progress
      ) {
        continue
      }
      break
    }

    const info = versionInfo.value
    if (!matchedRequest || info?.check_id !== expectedCheckId) {
      versionSuccess.value = ''
      versionError.value = t('ui.the_updater_did_not_acknowledge_this_check_no_version')
    } else if (info.check_state === 'failed' || info.status === 'check_failed') {
      versionSuccess.value = ''
      versionError.value = info.error || t('ui.update_check_failed_github_was_unreachable')
    } else if (info.check_state !== 'succeeded') {
      versionSuccess.value = ''
      versionError.value = t('ui.the_update_check_is_still_running_its_result_will')
    } else if (info.update_available) {
      versionSuccess.value = t('ui.update_available_2')
    } else {
      versionSuccess.value = t('ui.already_up_to_date')
    }
  } catch (e: any) {
    const detail = e.response?.data?.detail || e.response?.data?.message
    const network = e.code === 'ECONNABORTED'
      ? 'Request timed out — backend may be unreachable'
      : e.message
        ? `Update check failed: ${e.message}`
        : null
    versionError.value = detail || network || t('ui.failed_to_start_update_check')
  } finally {
    versionActionLoading.value = false
  }
}

const installing = ref(false)

// This value comes directly from the updater status file. It advances only
// when the server enters a real phase; old journal entries and browser timers
// cannot move it.
const updateProgressPercent = computed(() => {
  const value = versionInfo.value?.progress_percent
  if (typeof value !== 'number' || !Number.isFinite(value)) return 1
  return Math.min(100, Math.max(0, Math.round(value)))
})

const updateStepLabel = computed(() =>
  versionInfo.value?.progress_label || 'Waiting for updater status',
)

// ── Restart countdown ────────────────────────────────────────────────────
// The updater announces the restart immediately before it stops the backend.
// Probe throughout the countdown and reload as soon as the new backend reports
// that the operation completed (or after an observed disconnect/reconnect).
// Never reset the countdown indefinitely: after one bounded window, give the
// user explicit retry/reload controls.
const restarting = ref(false)
const restartCountdown = ref(0)
const restartTimedOut = ref(false)
let restartCountdownTimer: ReturnType<typeof setInterval> | null = null
let restartProbeTimer: ReturnType<typeof setTimeout> | null = null
let restartProbeInFlight = false
let restartDeadline = 0
let restartOperationId: string | null = null
let restartObservedOffline = false
let restartGeneration = 0

function stopRestartCountdown() {
  restartGeneration += 1
  if (restartCountdownTimer) {
    clearInterval(restartCountdownTimer)
    restartCountdownTimer = null
  }
  if (restartProbeTimer) {
    clearTimeout(restartProbeTimer)
    restartProbeTimer = null
  }
  restartProbeInFlight = false
}

function reloadPanel() {
  stopRestartCountdown()
  const url = new URL(window.location.href)
  url.searchParams.set('_restart', Date.now().toString())
  window.location.replace(url.toString())
}

async function probeRestart(generation: number) {
  if (!restarting.value || restartTimedOut.value || generation !== restartGeneration) return
  if (restartProbeInFlight) return

  restartProbeInFlight = true
  const reachable = await loadVersionInfo()
  restartProbeInFlight = false

  if (!restarting.value || generation !== restartGeneration) return

  if (!reachable) {
    restartObservedOffline = true
  } else {
    const info = versionInfo.value
    const operationMatches = !restartOperationId || info?.operation_id === restartOperationId
    const operationFinished = Boolean(
      info &&
        operationMatches &&
        !info.restart_pending &&
        (info.operation_state === 'succeeded' || info.restart_performed),
    )

    if (restartObservedOffline || operationFinished) {
      reloadPanel()
      return
    }
  }

  if (Date.now() >= restartDeadline) {
    stopRestartCountdown()
    restartCountdown.value = 0
    restartTimedOut.value = true
    return
  }

  restartProbeTimer = setTimeout(() => void probeRestart(generation), 2000)
}

function startRestartCountdown(seconds = 60, operationId: string | null = null) {
  if (restarting.value && !restartTimedOut.value) return

  stopRestartCountdown()
  restarting.value = true
  restartTimedOut.value = false
  restartCountdown.value = seconds
  restartDeadline = Date.now() + seconds * 1000
  restartOperationId = operationId ?? versionInfo.value?.operation_id ?? null
  restartObservedOffline = false
  const generation = restartGeneration

  restartCountdownTimer = setInterval(() => {
    if (restartCountdown.value > 0) {
      restartCountdown.value -= 1
    }
  }, 1000)

  void probeRestart(generation)
}

function retryRestartConnection() {
  startRestartCountdown(60, restartOperationId)
}

onUnmounted(stopRestartCountdown)

async function pollInstallProgress(operationId: string) {
  installing.value = true
  let matchedRequest = false
  const deadline = Date.now() + 20 * 60_000

  while (Date.now() < deadline && !restarting.value) {
    const [reachable] = await Promise.all([loadVersionInfo(), fetchServiceLogs()])
    if (!reachable) {
      startRestartCountdown(60, operationId)
      return
    }

    const info = versionInfo.value
    if (!info || info.operation_id !== operationId) {
      await wait(1000)
      continue
    }
    matchedRequest = true

    if (info.restart_pending) {
      versionSuccess.value = t('ui.the_new_release_is_ready_the_backend_is_restarting')
      startRestartCountdown(60, operationId)
      return
    }
    if (info.operation_state === 'failed') {
      versionSuccess.value = ''
      versionError.value = info.error || info.progress_label || t('ui.update_failed')
      installing.value = false
      return
    }
    if (info.operation_state === 'succeeded') {
      if (info.restart_performed) {
        versionSuccess.value = t('ui.update_installed_reconnecting_to_the_restarted_panel')
        startRestartCountdown(60, operationId)
      } else {
        versionSuccess.value = info.progress_label || t('ui.already_up_to_date')
        installing.value = false
        await loadVersionInfo()
      }
      return
    }
    if (
      info.operation_state === 'queued' ||
      info.operation_state === 'running' ||
      info.update_in_progress
    ) {
      await wait(2000)
      continue
    }

    versionSuccess.value = ''
    versionError.value = t('ui.the_updater_stopped_without_reporting_a_final_result')
    installing.value = false
    return
  }

  if (!restarting.value) {
    versionSuccess.value = ''
    versionError.value = matchedRequest
      ? t('ui.the_update_is_still_running_after_20_minutes_check')
      : t('ui.the_updater_did_not_acknowledge_this_installation_request')
    installing.value = false
  }
}

async function installUpdate() {
  if (
    !versionInfo.value?.update_available ||
    versionInfo.value.update_in_progress ||
    versionInfo.value.check_in_progress
  ) return

  const targetVersion = versionInfo.value.latest_version ?? 'the latest version'
  const confirmed = await dialog.confirm({
    title: t('ui.install_update_2'),
    message: t('ui.install_carbonpanel_targetversion_now_live_server_progress_will_remain', { targetVersion: targetVersion }),
    confirmLabel: t('ui.install'),
  })

  if (!confirmed) return

  versionActionLoading.value = true
  versionError.value = ''
  versionSuccess.value = ''
  installing.value = true

  try {
    const { data } = await systemApi.installUpdate()
    versionSuccess.value = data.message || t('ui.installing_update')
    await pollInstallProgress(data.operation_id)
  } catch (e: any) {
    const detail = e.response?.data?.detail || e.response?.data?.message
    const network = e.code === 'ECONNABORTED'
      ? 'Request timed out — backend may be unreachable'
      : e.message ? `Network error: ${e.message}` : null
    versionError.value = detail || network || t('ui.failed_to_start_update_installation')
    installing.value = false
  } finally {
    versionActionLoading.value = false
  }
}

const setupData = ref<{ secret: string; otpauth_uri: string } | null>(null)
const setupLoading = ref(false)
const setupPassword = ref('')
const setupError = ref('')
const qrCanvas = ref<HTMLCanvasElement | null>(null)

const confirmCode = ref('')
const enableLoading = ref(false)
const enableError = ref('')

const disablePassword = ref('')
const disableCode = ref('')
const disableLoading = ref(false)
const disableError = ref('')

async function startSetup() {
  if (!setupPassword.value) return
  setupLoading.value = true
  setupError.value = ''
  try {
    const res = await settingsApi.setup2fa(setupPassword.value)
    setupData.value = res.data
    await nextTick()
    if (qrCanvas.value) {
      const style = getComputedStyle(document.documentElement)
      const fg = style.getPropertyValue('--fg').trim() || '#e0e0e0'
      const bg = style.getPropertyValue('--bg-card').trim() || '#111111'
      await QRCode.toCanvas(qrCanvas.value, res.data.otpauth_uri, {
        width: 180,
        color: { dark: fg, light: bg },
      })
    }
  } catch (e: any) {
    setupError.value = e.response?.data?.detail || t('ui.could_not_start_2fa_setup')
  } finally {
    setupLoading.value = false
  }
}

async function handleEnable() {
  if (confirmCode.value.length !== 6) return
  enableError.value = ''
  enableLoading.value = true
  try {
    await settingsApi.enable2fa(setupPassword.value, confirmCode.value)
    await auth.loadUser()
    setupData.value = null
    setupPassword.value = ''
    confirmCode.value = ''
  } catch (e: any) {
    enableError.value = e.response?.data?.detail || t('ui.invalid_code')
    confirmCode.value = ''
  } finally {
    enableLoading.value = false
  }
}

async function handleDisable() {
  if (disableCode.value.length !== 6) return
  disableError.value = ''
  disableLoading.value = true
  try {
    await settingsApi.disable2fa(disablePassword.value, disableCode.value)
    await auth.loadUser()
    disablePassword.value = ''
    disableCode.value = ''
  } catch (e: any) {
    disableError.value = e.response?.data?.detail || t('ui.invalid_code')
    disableCode.value = ''
  } finally {
    disableLoading.value = false
  }
}

// Passkeys
const passkeySupport = passkeyAvailability()
const passkeys = ref<PasskeyCredential[]>([])
const passkeysLoading = ref(false)
const passkeyBusy = ref(false)
const passkeyName = ref('This device')
const passkeyPassword = ref('')
const passkeyTotp = ref('')
const passkeyError = ref('')
const passkeySuccess = ref('')

async function loadPasskeys() {
  passkeysLoading.value = true
  try {
    const { data } = await passkeysApi.list()
    passkeys.value = data
  } catch (e: any) {
    passkeyError.value = e.response?.data?.detail || t('ui.could_not_load_passkeys')
  } finally {
    passkeysLoading.value = false
  }
}

async function registerPasskey() {
  if (!passkeySupport.available || passkeyBusy.value) return
  passkeyError.value = ''
  passkeySuccess.value = ''
  passkeyBusy.value = true
  try {
    const name = passkeyName.value.trim()
    const { data } = await passkeysApi.registerBegin(
      name,
      passkeyPassword.value,
      passkeyTotp.value || undefined,
    )
    const credential = await createPasskey(data.public_key)
    await passkeysApi.registerComplete(data.challenge_id, credential, name)
    passkeySuccess.value = t('ui.passkey_added_you_can_now_use_it_from_the')
    passkeyName.value = 'This device'
    passkeyPassword.value = ''
    passkeyTotp.value = ''
    await loadPasskeys()
  } catch (e: any) {
    passkeyError.value = e.response?.data?.detail || (
      e.name === 'NotAllowedError'
        ? 'Passkey registration was cancelled or timed out.'
        : e.message || 'Could not register passkey.'
    )
  } finally {
    passkeyBusy.value = false
  }
}

async function deletePasskey(passkey: PasskeyCredential) {
  if (!passkeyPassword.value || passkeyBusy.value) return
  const confirmed = await dialog.confirm({
    title: t('ui.remove_passkey'),
    message: t('ui.remove_device_name_it_will_no_longer_sign_in', { device_name: passkey.device_name, rp_id: passkey.rp_id }),
    confirmLabel: t('ui.remove'),
    variant: 'danger',
  })
  if (!confirmed) return

  passkeyError.value = ''
  passkeySuccess.value = ''
  passkeyBusy.value = true
  try {
    await passkeysApi.delete(
      passkey.id,
      passkeyPassword.value,
      passkeyTotp.value || undefined,
    )
    passkeyPassword.value = ''
    passkeyTotp.value = ''
    passkeySuccess.value = t('ui.passkey_removed')
    await loadPasskeys()
  } catch (e: any) {
    passkeyError.value = e.response?.data?.detail || t('ui.could_not_remove_passkey')
  } finally {
    passkeyBusy.value = false
  }
}

// Change credentials
const showChangeCreds = ref(false)
const credsLoading = ref(false)
const credsError = ref('')
const credsSuccess = ref('')
const credsForm = ref({ currentPassword: '', newUsername: '', newPassword: '' })

async function handleChangeCreds() {
  credsError.value = ''
  credsSuccess.value = ''
  if (!credsForm.value.newUsername && !credsForm.value.newPassword) {
    credsError.value = t('ui.enter_a_new_username_or_password')
    return
  }
  credsLoading.value = true
  try {
    await settingsApi.changeProfile(
      credsForm.value.currentPassword,
      credsForm.value.newUsername || undefined,
      credsForm.value.newPassword || undefined,
    )
    await auth.loadUser()
    credsSuccess.value = t('ui.changes_saved_successfully')
    credsForm.value = { currentPassword: '', newUsername: '', newPassword: '' }
  } catch (e: any) {
    credsError.value = e.response?.data?.detail || t('ui.failed_to_save_changes_2')
  } finally {
    credsLoading.value = false
  }
}

// Notifications
type SmtpSecurity = 'starttls' | 'ssl' | 'none'

const webhooks = ref<WebhookResponse[]>([])
const newWebhookKind = ref<NotificationKind>('ntfy')
const newWebhookUrl = ref('http://127.0.0.1:8080')
const newWebhookLabel = ref('')
const newNtfyTopic = ref('carbonpanel-alerts')
const newNtfyToken = ref('')
const newSmtpHost = ref('')
const newSmtpPort = ref('587')
const newSmtpSecurity = ref<SmtpSecurity>('starttls')
const newSmtpUsername = ref('')
const newSmtpPassword = ref('')
const newEmailFrom = ref('')
const newEmailTo = ref('')
const newWebhookEvents = ref<string[]>([
  'alert.cpu',
  'alert.ram',
  'alert.disk',
  'alert.gpu',
  'alert.gpu_temperature',
  'alert.network_rx',
  'alert.network_tx',
])
const webhookLoading = ref(false)
const webhookError = ref('')
const webhookSuccess = ref('')

const notificationKinds = computed<{ value: NotificationKind; label: string }[]>(() => [
  { value: 'ntfy', label: 'ntfy' },
  { value: 'email', label: t('ui.email') },
  { value: 'webhook', label: t('ui.webhook') },
])
const smtpSecurityModes = computed<{ value: SmtpSecurity; label: string }[]>(() => [
  { value: 'starttls', label: t('ui.starttls') },
  { value: 'ssl', label: t('ui.ssl_tls') },
  { value: 'none', label: t('ui.none_local') },
])
const webhookEventOptions = computed(() => [
  { value: 'alert.cpu', label: t('ui.cpu_usage'), short: 'CPU' },
  { value: 'alert.ram', label: t('ui.ram_usage'), short: 'RAM' },
  { value: 'alert.disk', label: t('ui.disk_usage'), short: 'Disk' },
  { value: 'alert.gpu', label: t('ui.gpu_utilization'), short: 'GPU' },
  { value: 'alert.gpu_temperature', label: t('ui.gpu_temperature'), short: 'Temp' },
  { value: 'alert.network_rx', label: t('ui.network_receive'), short: 'RX' },
  { value: 'alert.network_tx', label: t('ui.network_transmit'), short: 'TX' },
])

const smtpCredentialsMismatch = computed(() =>
  Boolean(newSmtpUsername.value.trim()) !== Boolean(newSmtpPassword.value),
)

const canAddNotification = computed(() => {
  if (!newWebhookEvents.value.length) return false
  if (newWebhookKind.value === 'webhook') return Boolean(newWebhookUrl.value.trim())
  if (newWebhookKind.value === 'ntfy') {
    return Boolean(newWebhookUrl.value.trim() && newNtfyTopic.value.trim())
  }
  return Boolean(
    newSmtpHost.value.trim() &&
    newSmtpPort.value &&
    newEmailFrom.value.trim() &&
    newEmailTo.value.trim(),
  )
})

function channelKindLabel(kind: NotificationKind) {
  if (kind === 'ntfy') return 'ntfy'
  return kind === 'email' ? t('ui.email') : t('ui.webhook')
}

function channelTarget(channel: WebhookResponse) {
  if (channel.kind === 'ntfy') return `${channel.url} / ${channel.topic}`
  if (channel.kind === 'email') {
    return `${channel.email_to} via ${channel.smtp_host}:${channel.smtp_port}`
  }
  return channel.url
}

function selectNotificationKind(kind: NotificationKind) {
  newWebhookKind.value = kind
  webhookError.value = ''
  webhookSuccess.value = ''
  if (kind === 'ntfy' && !newWebhookUrl.value) {
    newWebhookUrl.value = 'http://127.0.0.1:8080'
  } else if (kind === 'email') {
    newWebhookUrl.value = ''
  }
}

function selectSmtpSecurity(mode: SmtpSecurity) {
  const oldDefault = ['25', '465', '587'].includes(newSmtpPort.value)
  newSmtpSecurity.value = mode
  if (oldDefault) {
    newSmtpPort.value = mode === 'ssl' ? '465' : mode === 'starttls' ? '587' : '25'
  }
}

function toggleEvent(ev: string) {
  const idx = newWebhookEvents.value.indexOf(ev)
  if (idx === -1) newWebhookEvents.value.push(ev)
  else newWebhookEvents.value.splice(idx, 1)
}

async function loadWebhooks() {
  try {
    const { data } = await webhooksApi.list()
    webhooks.value = data
  } catch { /* ignore */ }
}

function resetNotificationDraft(kind: NotificationKind) {
  newWebhookLabel.value = ''
  if (kind === 'webhook') {
    newWebhookUrl.value = ''
  } else if (kind === 'ntfy') {
    newWebhookUrl.value = 'http://127.0.0.1:8080'
    newNtfyTopic.value = 'carbonpanel-alerts'
    newNtfyToken.value = ''
  } else {
    newSmtpHost.value = ''
    newSmtpPort.value = '587'
    newSmtpSecurity.value = 'starttls'
    newSmtpUsername.value = ''
    newSmtpPassword.value = ''
    newEmailFrom.value = ''
    newEmailTo.value = ''
  }
}

async function addWebhook() {
  webhookError.value = ''
  webhookSuccess.value = ''
  if (!canAddNotification.value) return
  if (newWebhookKind.value === 'email' && smtpCredentialsMismatch.value) {
    webhookError.value = t('settings.smtpCredentialsPairRequired')
    return
  }
  webhookLoading.value = true
  try {
    const payload: WebhookCreate = {
      kind: newWebhookKind.value,
      label: newWebhookLabel.value,
      events: newWebhookEvents.value,
    }
    if (newWebhookKind.value === 'webhook') {
      payload.url = newWebhookUrl.value.trim()
    } else if (newWebhookKind.value === 'ntfy') {
      payload.url = newWebhookUrl.value.trim()
      payload.topic = newNtfyTopic.value.trim()
      if (newNtfyToken.value) payload.token = newNtfyToken.value
    } else {
      payload.smtp_host = newSmtpHost.value.trim()
      payload.smtp_port = Number.parseInt(newSmtpPort.value, 10)
      payload.smtp_security = newSmtpSecurity.value
      payload.email_from = newEmailFrom.value.trim()
      payload.email_to = newEmailTo.value.trim()
      if (newSmtpUsername.value.trim()) payload.smtp_username = newSmtpUsername.value.trim()
      if (newSmtpPassword.value) payload.smtp_password = newSmtpPassword.value
    }
    await webhooksApi.create(payload)
    resetNotificationDraft(newWebhookKind.value)
    webhookSuccess.value = t('settings.notificationAdded')
    await loadWebhooks()
  } catch (e: any) {
    webhookError.value = e.response?.data?.detail || t('settings.notificationSaveFailed')
  } finally {
    webhookLoading.value = false
  }
}

async function toggleWebhook(wh: WebhookResponse) {
  webhookError.value = ''
  try {
    await webhooksApi.update(wh.id, { enabled: !wh.enabled })
    await loadWebhooks()
  } catch (e: any) {
    webhookError.value = e.response?.data?.detail || t('settings.notificationSaveFailed')
  }
}

async function toggleWebhookEvent(wh: WebhookResponse, event: string) {
  webhookError.value = ''
  webhookSuccess.value = ''
  const events = wh.events.includes(event)
    ? wh.events.filter((value) => value !== event)
    : [...wh.events, event]
  if (!events.length) {
    webhookError.value = t('ui.each_notification_channel_must_subscribe_to_at_least_one')
    return
  }
  try {
    await webhooksApi.update(wh.id, { events })
    await loadWebhooks()
  } catch (e: any) {
    webhookError.value = e.response?.data?.detail || t('settings.notificationSaveFailed')
  }
}

async function deleteWebhook(id: string) {
  const confirmed = await dialog.confirm({
    title: t('settings.deleteNotification'),
    message: t('settings.deleteNotificationConfirm'),
    confirmLabel: t('common.delete'),
    variant: 'danger',
  })
  if (!confirmed) return
  await webhooksApi.delete(id)
  await loadWebhooks()
}

async function testWebhook(wh: WebhookResponse) {
  webhookError.value = ''
  webhookSuccess.value = ''
  try {
    await webhooksApi.test(wh.id)
    webhookSuccess.value = t('settings.notificationTestSent')
  } catch (e: any) {
    webhookError.value = e.response?.data?.detail || t('settings.notificationTestFailed')
  }
}

// ── Devices ────────────────────────────────────────────────────────────────────

const devices = ref<DeviceInfo[]>([])
const devicesLoading = ref(false)
const devicesError = ref('')

async function loadDevices() {
  devicesLoading.value = true
  try {
    const { data } = await devicesApi.list()
    devices.value = data
  } catch { /* ignore */ } finally {
    devicesLoading.value = false
  }
}

async function revokeDevice(id: string) {
  try {
    await devicesApi.revoke(id)
    devices.value = devices.value.filter(d => d.id !== id)
  } catch (e: any) {
    devicesError.value = e.response?.data?.detail || t('ui.failed_to_revoke_session')
  }
}

// ── Pairing ────────────────────────────────────────────────────────────────────

const discoveredEndpoints = ref<PairingEndpoint[]>([])
const extraEndpoints = ref<string[]>([])
const selectedEndpoints = ref<string[]>([])
const newEndpoint = ref('')
const endpointError = ref('')
const pairing = ref<PairingStart | null>(null)
const pairAuthPassword = ref('')
const pairAuthTotp = ref('')
const pairingBusy = ref(false)
const pairStatus = ref<'pending' | 'claimed' | 'expired'>('pending')
const pairedName = ref<string | null>(null)
const pairCountdown = ref(0)
let pairPoll: ReturnType<typeof setInterval> | null = null
let pairTick: ReturnType<typeof setInterval> | null = null

function selectPairingText(event: FocusEvent) {
  if (event.target instanceof HTMLInputElement) event.target.select()
}

const pairedCount = computed(() => devices.value.filter(d => d.kind === 'android').length)

// Manually-added URLs the server hasn't detected on an interface still belong
// in the list — they're usually the only ones that work from outside the LAN.
const allEndpoints = computed<PairingEndpoint[]>(() => {
  const seen = new Set(discoveredEndpoints.value.map(e => e.url))
  const extras = extraEndpoints.value
    .filter(u => !seen.has(u))
    .map(u => ({ url: u, kind: 'custom' as const, label: t('ui.configured_manually') }))
  return [...extras, ...discoveredEndpoints.value]
})

const pairStatusClass = computed(() => ({
  'pair-ok': pairStatus.value === 'claimed',
  'pair-stale': pairStatus.value === 'expired',
}))

// Drains as the code ages. Guarded against a zero expires_in so a bad
// response can't produce a NaN width.
const pairTimerPct = computed(() => {
  const total = pairing.value?.expires_in || 0
  if (total <= 0) return 0
  return Math.max(0, Math.min(100, (pairCountdown.value / total) * 100))
})

function endpointKindLabel(kind: string) {
  switch (kind) {
    case 'overlay': return 'VPN — works anywhere'
    case 'custom':  return 'manual'
    case 'current': return 'this browser'
    case 'lan':     return 'LAN only'
    case 'public':  return 'public'
    default:        return kind
  }
}

async function loadEndpoints() {
  try {
    const { data } = await pairingApi.endpoints()
    discoveredEndpoints.value = data.discovered
    extraEndpoints.value = data.extra
    if (!selectedEndpoints.value.length) {
      // Default to everything reachable off-LAN plus the address that's
      // demonstrably working right now.
      selectedEndpoints.value = allEndpoints.value
        .filter(e => e.kind !== 'public')
        .map(e => e.url)
    }
  } catch { /* section just stays empty */ }
}

async function addEndpoint() {
  const url = newEndpoint.value.trim().replace(/\/+$/, '')
  if (!url) return
  endpointError.value = ''
  try {
    const { data } = await pairingApi.setEndpoints([...extraEndpoints.value, url])
    extraEndpoints.value = data.extra
    discoveredEndpoints.value = data.discovered
    if (!selectedEndpoints.value.includes(url)) selectedEndpoints.value.push(url)
    newEndpoint.value = ''
  } catch (e: any) {
    endpointError.value = e.response?.data?.detail || t('ui.could_not_save_that_address')
  }
}

function stopPairPolling() {
  if (pairPoll) { clearInterval(pairPoll); pairPoll = null }
  if (pairTick) { clearInterval(pairTick); pairTick = null }
}

async function startPairing() {
  pairingBusy.value = true
  endpointError.value = ''
  stopPairPolling()
  try {
    const { data } = await pairingApi.start(
      selectedEndpoints.value,
      pairAuthPassword.value,
      pairAuthTotp.value || undefined,
    )
    pairing.value = data
    pairStatus.value = 'pending'
    pairedName.value = null
    pairCountdown.value = data.expires_in
    pairAuthPassword.value = ''
    pairAuthTotp.value = ''

    pairTick = setInterval(() => {
      if (pairCountdown.value > 0) pairCountdown.value--
    }, 1000)

    pairPoll = setInterval(async () => {
      if (!pairing.value) return
      try {
        const { data: s } = await pairingApi.status(pairing.value.code)
        pairStatus.value = s.status
        if (s.status === 'claimed') {
          pairedName.value = s.device_name
          stopPairPolling()
          void loadDevices()
        } else if (s.status === 'expired') {
          stopPairPolling()
        }
      } catch { /* keep polling */ }
    }, 2000)
  } catch (e: any) {
    endpointError.value = e.response?.data?.detail || t('ui.could_not_start_pairing')
  } finally {
    pairingBusy.value = false
  }
}

function cancelPairing() {
  stopPairPolling()
  pairing.value = null
}

onUnmounted(stopPairPolling)

function fmtDate(iso: string) {
  try {
    return new Date(iso).toLocaleString()
  } catch { return iso }
}

// ── Proxy ──────────────────────────────────────────────────────────────────────

const proxy = ref<ProxyConfig>({ enabled: false, type: 'http', host: '127.0.0.1', port: 7890 })
const proxySaving = ref(false)
const proxyTesting = ref(false)
const proxyError = ref('')
const proxySuccess = ref('')

async function loadProxy() {
  try {
    const { data } = await proxyApi.get()
    proxy.value = data
  } catch (e: any) {
    // Was previously a silent no-op — a failed fetch here looked identical
    // to "no proxy configured," which is exactly backwards for a feature
    // whose entire point is "make requests work when the network is
    // unreliable." Surface it instead of quietly showing the default.
    proxyError.value = e.response?.data?.detail || t('ui.failed_to_load_proxy_settings')
  }
}

async function saveProxy() {
  proxySaving.value = true
  proxyError.value = ''
  proxySuccess.value = ''
  try {
    await proxyApi.update(proxy.value)
    proxySuccess.value = t('ui.proxy_settings_saved')
  } catch (e: any) {
    proxyError.value = e.response?.data?.detail || t('ui.failed_to_save_proxy_settings')
  } finally {
    proxySaving.value = false
  }
}

// Every other settings section in this page auto-saves the instant you
// change something — Proxy used to be the one exception, requiring a
// separate "Save" click after toggling. That mismatch is exactly what led
// to "I turned it on but it's still off": the toggle alone never reached
// the server. These wrappers make on/off and type auto-save immediately,
// same as clicking Save used to; host/port auto-save on blur instead of on
// every keystroke (see the @blur binding in the template).
function setProxyEnabled(enabled: boolean) {
  proxy.value.enabled = enabled
  void saveProxy()
}

function setProxyType(type: ProxyConfig['type']) {
  proxy.value.type = type
  void saveProxy()
}

async function testProxy() {
  proxyTesting.value = true
  proxyError.value = ''
  proxySuccess.value = ''
  try {
    await proxyApi.update(proxy.value)
    const { data } = await proxyApi.test()
    if (data.success) {
      proxySuccess.value = data.message
    } else {
      proxyError.value = data.message
    }
  } catch (e: any) {
    proxyError.value = e.response?.data?.detail || t('ui.test_failed')
  } finally {
    proxyTesting.value = false
  }
}

onMounted(async () => {
  void layoutStore.loadRemote()
  void loadWebhooks()
  void loadProxy()
  void loadDevices()
  void loadEndpoints()
  void loadPasskeys()

  await Promise.all([loadVersionInfo(), fetchServiceLogs()])
  // An install kicked off from this page (or another tab/session) can still
  // be running server-side after this component remounts — resume showing
  // live progress instead of a blank slate.
  const operationId = versionInfo.value?.operation_id
  const operationState = versionInfo.value?.operation_state
  if (
    operationId &&
    (versionInfo.value?.update_in_progress ||
      operationState === 'queued' ||
      operationState === 'running')
  ) {
    installing.value = true
    if (versionInfo.value?.restart_pending) startRestartCountdown(60, operationId)
    else void pollInstallProgress(operationId)
  }
})
</script>

<style scoped>
.settings-page { height: 100%; display: flex; flex-direction: column; }
.settings-main { flex: 1; overflow-y: auto; padding: 20px; display: flex; justify-content: center; }
.settings-container { width: 100%; max-width: 1080px; display: flex; flex-direction: column; gap: 20px; }

.back-link { color: var(--fg-muted); font-size: 11px; text-decoration: none; }
.back-link:hover { color: var(--accent); }

.page-title { display: flex; align-items: center; gap: 14px; }

.settings-search { display: flex; gap: 10px; align-items: center; border: 1px solid var(--border); background: var(--bg-input); border-radius: var(--radius); padding: 4px 8px; }
.settings-search input { width: 100%; min-width: 0; background: transparent; border: 0; padding: 12px; color: var(--fg); font-family: var(--font); font-size: 12px; }
.settings-search button { flex-shrink: 0; }
.settings-workspace { display: grid; grid-template-columns: 220px minmax(0, 1fr); gap: 24px; align-items: start; }
.settings-nav { position: sticky; top: 0; display: flex; flex-direction: column; gap: 6px; }
.category-button { background: transparent; border: 1px solid transparent; border-radius: var(--radius); font-family: var(--font); cursor: pointer; text-align: start; padding: 14px; display: flex; flex-direction: column; gap: 7px; border-color: transparent; }
.category-button strong { font-size: 12px; color: var(--fg); }
.category-button span { font-size: 10px; color: var(--fg-muted); line-height: 1.6; }
.category-button[aria-pressed="true"] { background: var(--accent-dim); border-color: var(--accent-border); }
.category-button[aria-pressed="true"] strong { color: var(--accent); }
.settings-sections { min-width: 0; display: flex; flex-direction: column; gap: 20px; }
.settings-category-header h2 { font-size: 18px; margin-bottom: 6px; }
.settings-category-header p, .settings-empty p { color: var(--fg-muted); font-size: 11px; line-height: 1.7; }
.section-shortcuts { display: flex; gap: 6px; flex-wrap: wrap; margin-top: 14px; }
.section-shortcuts button, .settings-search button, .settings-empty button { background: var(--surface-panel); border: 1px solid var(--border); border-radius: var(--radius-sm); color: var(--fg-muted); font-family: var(--font); cursor: pointer; }
.section-shortcuts button:hover, .category-button:hover { background: var(--bg-hover); color: var(--fg); }
.section-shortcuts button { font-size: 10px; padding: 6px 9px; }
.settings-empty { padding: 24px; border: 1px solid var(--border); border-radius: var(--radius); }
.settings-empty button { margin-top: 12px; }
.dashboard-placement { display: flex; align-items: flex-start; gap: 12px; cursor: pointer; }
.dashboard-placement input { margin-top: 3px; accent-color: var(--accent); }
.dashboard-placement strong { font-size: 12px; }
.dashboard-placement small { display: block; margin-top: 8px; font-size: 11px; color: var(--fg-muted); line-height: 1.7; }
.sr-only { position: absolute; width: 1px; height: 1px; overflow: hidden; clip-path: inset(50%); }
@media (max-width: 800px) { .settings-workspace { grid-template-columns: minmax(0, 1fr); gap: 18px; } .settings-nav { position: static; display: grid; grid-template-columns: repeat(auto-fit, minmax(140px, 1fr)); } .category-button { border-color: var(--border); padding: 12px; } .category-button span { display: none; } }
.section {
  background: var(--surface-glass);
  backdrop-filter: blur(14px);
  -webkit-backdrop-filter: blur(14px);
  border: 1px solid var(--border);
  border-radius: var(--radius);
  padding: 16px 18px;
  display: flex;
  flex-direction: column;
  gap: 14px;
  transition: border-color var(--transition), background var(--transition);
}
.section-header { display: flex; align-items: center; gap: 10px; }
.section-title { font-size: 12px; font-weight: 600; color: var(--fg); }
.section-desc { font-size: 11px; color: var(--fg-muted); line-height: 1.6; }

.stylistic-header {
  justify-content: space-between;
  flex-wrap: wrap;
}

.style-grid,
.typography-grid {
  display: grid;
  grid-template-columns: repeat(2, minmax(0, 1fr));
  gap: 10px;
}

.style-field {
  display: flex;
  flex-direction: column;
  gap: 6px;
}

.style-field-wide {
  grid-column: 1 / -1;
}

.style-hint {
  font-size: 10px;
  color: var(--fg-dim);
}

.style-lbl {
  font-size: 10px;
  text-transform: uppercase;
  letter-spacing: 0.06em;
  color: var(--fg-dim);
}

.color-control,
.font-size-control {
  display: flex;
  align-items: center;
  gap: 10px;
}

.color-picker {
  width: 42px;
  height: 28px;
  padding: 0;
  border: 1px solid var(--border);
  border-radius: var(--radius-sm);
  background: transparent;
  cursor: pointer;
}

.color-value {
  font-size: 11px;
  color: var(--fg-muted);
}

.style-select {
  width: 100%;
  background: var(--bg-input);
  border: 1px solid var(--border);
  color: var(--fg);
  font-family: var(--font);
  font-size: 11px;
  padding: 8px 10px;
  border-radius: var(--radius-sm);
  outline: none;
}

.language-select { max-width: 20rem; }

.style-select:focus {
  border-color: var(--accent);
}

.font-size-value {
  min-width: 38px;
  text-align: right;
  font-size: 11px;
  color: var(--fg-muted);
}

.style-toggles {
  display: flex;
  flex-direction: column;
  gap: 10px;
}

.toggle-setting-row {
  display: flex;
  align-items: center;
  justify-content: space-between;
  gap: 12px;
  padding: 10px 12px;
  background: var(--bg-input);
  border: 1px solid var(--border);
  border-radius: var(--radius-sm);
}

.style-toggle-desc {
  margin-top: 4px;
  font-size: 11px;
  color: var(--fg-muted);
  line-height: 1.5;
}

.contrast-btn {
  flex: 0 0 auto;
  min-width: 72px;
  padding-inline: 14px;
}

.animation-toggle-row {
  width: 100%;
}

.style-reset-row {
  display: flex;
  justify-content: flex-start;
}

.version-grid {
  display: flex;
  flex-direction: column;
  gap: 8px;
}

.commit-id {
  margin-left: 5px;
  color: var(--fg-dim);
  font-size: 10px;
}

.version-actions {
  display: flex;
  flex-wrap: wrap;
  align-items: center;
  gap: 10px;
}

.version-link {
  color: var(--accent);
  text-decoration: none;
  font-size: 11px;
  transition: color var(--transition);
}

.version-link:hover {
  color: var(--fg);
}

.log-box-wrap {
  margin-top: 16px;
  border: 1px solid var(--border);
  border-radius: var(--radius);
  overflow: hidden;
}
.log-box-header {
  display: flex; align-items: center; gap: 8px;
  padding: 6px 10px;
  background: color-mix(in srgb, var(--bg) 60%, var(--bg-card));
  border-bottom: 1px solid var(--border);
}
.log-box-title { font-size: 10px; font-weight: 600; color: var(--fg-muted); text-transform: uppercase; letter-spacing: 0.06em; flex: 1; }
.log-box-hint { font-size: 10px; color: var(--fg-dim); }
.log-refresh-btn {
  background: none; border: none; color: var(--fg-dim); font-size: 13px;
  cursor: pointer; padding: 0 2px; line-height: 1;
  transition: color var(--transition);
}
.log-refresh-btn:hover:not(:disabled) { color: var(--accent); }
.log-refresh-btn:disabled { opacity: 0.4; cursor: default; }
.log-box {
  height: 180px; overflow-y: auto;
  background: var(--bg); padding: 8px 10px;
  font-family: var(--font); font-size: 10.5px; line-height: 1.55;
}
.log-line { color: var(--fg-muted); white-space: pre-wrap; word-break: break-all; }
.log-empty { color: var(--fg-dim); font-size: 10.5px; padding: 4px 0; }

.webhook-row {
  display: flex;
  align-items: center;
  justify-content: space-between;
  gap: 10px;
  padding: 8px 12px;
  background: var(--bg-input);
  border: 1px solid var(--border);
  border-radius: var(--radius-sm);
  flex-wrap: wrap;
}
.webhook-info { display: flex; flex-direction: column; gap: 2px; flex: 1; min-width: 0; }
.webhook-label-line { display: flex; align-items: center; gap: 7px; }
.webhook-label { font-size: 11px; font-weight: 500; color: var(--fg); }
.notification-kind { font-size: 9px; color: var(--accent); text-transform: uppercase; letter-spacing: 0.06em; }
.webhook-url { font-size: 10px; color: var(--fg-dim); overflow: hidden; text-overflow: ellipsis; white-space: nowrap; }
.notification-event-chips { display: flex; flex-wrap: wrap; gap: 3px; margin-top: 4px; }
.notification-event-chip {
  padding: 2px 5px;
  color: var(--fg-dim);
  background: transparent;
  border: 1px solid var(--border);
  border-radius: 999px;
  font: 8px var(--font);
  cursor: pointer;
  transition: color var(--transition), border-color var(--transition), background var(--transition);
}
.notification-event-chip:hover { color: var(--fg-muted); border-color: var(--fg-dim); }
.notification-event-chip.active {
  color: var(--accent);
  border-color: var(--accent-border);
  background: var(--accent-dim);
}
.webhook-actions { display: flex; gap: 6px; flex-shrink: 0; }
.wh-toggle.active { border-color: var(--accent-border); color: var(--accent); background: var(--accent-dim); }
.wh-del:hover { border-color: rgba(255,68,68,0.4); color: var(--danger); }
.wh-test:hover { border-color: color-mix(in srgb, var(--info) 40%, transparent); color: var(--info); }
.webhook-add-form { display: flex; flex-direction: column; gap: 10px; padding-top: 6px; border-top: 1px solid var(--border-subtle); }
.wh-events { display: flex; flex-direction: column; gap: 6px; }
.smtp-grid { display: grid; grid-template-columns: minmax(0, 1fr) minmax(0, 1fr); gap: 10px; }
.credential-note { margin: -3px 0 0; color: var(--fg-dim); font-size: 9.5px; line-height: 1.45; }
.credential-validation { margin: -3px 0 0; }
@media (max-width: 640px) { .smtp-grid { grid-template-columns: 1fr; } }

.display-pref-row {
  display: flex;
  align-items: center;
  justify-content: space-between;
  gap: 12px;
  padding: 10px 12px;
  background: var(--bg-input);
  border: 1px solid var(--border);
  border-radius: var(--radius-sm);
}

.disk-scope {
  display: flex;
  flex-direction: column;
  gap: 8px;
}

.disk-scope-toggle {
  width: 100%;
}

.disk-scope-note {
  font-size: 11px;
  color: var(--fg-muted);
  line-height: 1.5;
}

@media (max-width: 640px) {
  .settings-main { padding: 12px; }
  .settings-nav { gap: 4px; padding: 8px 10px; }

  .style-grid,
  .typography-grid {
    grid-template-columns: 1fr;
  }

  .toggle-setting-row {
    flex-direction: column;
    align-items: stretch;
  }

  .display-pref-row {
    flex-direction: column;
    align-items: stretch;
    gap: 8px;
  }

  .proxy-fields { flex-direction: column; }
  .proxy-field-port { max-width: 100%; }

  .version-actions { flex-direction: column; align-items: stretch; }
  .version-link { text-align: center; }
}

/* Theme toggle */
.theme-toggle-row { display: flex; gap: 8px; }
.theme-btn {
  flex: 1;
  background: none;
  border: 1px solid var(--border);
  color: var(--fg-dim);
  font-family: var(--font);
  font-size: 11px;
  padding: 7px 0;
  border-radius: var(--radius-sm);
  cursor: pointer;
  transition: all var(--transition);
  letter-spacing: 0.04em;
}
.theme-btn:hover:not(.active) { border-color: var(--fg-dim); color: var(--fg-muted); }
.theme-btn:disabled { opacity: 0.5; cursor: default; }
.theme-btn.active {
  border-color: var(--accent-border);
  color: var(--accent);
  background: var(--accent-dim);
}

.setup-flow { display: flex; flex-direction: column; gap: 18px; }

.qr-block { display: flex; flex-direction: column; gap: 8px; }
.step-label { font-size: 11px; font-weight: 500; color: var(--fg); }
.qr-canvas { border-radius: 6px; }

.manual-entry { margin-top: 4px; }
.manual-entry summary { font-size: 10px; color: var(--fg-muted); cursor: pointer; }
.secret-key {
  display: block;
  margin-top: 6px;
  padding: 8px;
  background: var(--bg-input);
  border: 1px solid var(--border);
  border-radius: var(--radius-sm);
  font-size: 12px;
  color: var(--accent);
  word-break: break-all;
  letter-spacing: 0.05em;
}

.confirm-form, .setup-start { display: flex; flex-direction: column; gap: 10px; }
.passkey-form { display: flex; flex-direction: column; gap: 10px; }
.passkey-compat {
  font-size: 11px;
  line-height: 1.55;
  color: var(--warning);
  background: var(--warning-dim);
  border: 1px solid rgba(255, 184, 0, 0.25);
  border-radius: var(--radius-sm);
  padding: 8px 10px;
}

.error-msg {
  font-size: 11px;
  color: var(--danger);
  padding: 6px 10px;
  background: var(--danger-dim);
  border-radius: var(--radius-sm);
  animation: slide-in 150ms ease;
}
.success-msg {
  font-size: 11px;
  color: var(--accent);
  padding: 6px 10px;
  background: var(--accent-dim);
  border: 1px solid var(--accent-border);
  border-radius: var(--radius-sm);
  animation: slide-in 150ms ease;
}

.update-progress {
  display: flex;
  flex-direction: column;
  gap: 7px;
  margin-top: 4px;
  animation: slide-in 150ms ease;
}
.update-progress-copy {
  display: flex;
  align-items: center;
  justify-content: space-between;
  gap: 12px;
}
.update-progress-track {
  width: 100%;
  height: 6px;
  border-radius: 3px;
  background: var(--bg-input);
  border: 1px solid var(--border);
  overflow: hidden;
}
.update-progress-fill {
  height: 100%;
  background: var(--accent);
  border-radius: 3px;
  transition: width var(--bar-transition);
}
.update-progress-label {
  min-width: 0;
  overflow: hidden;
  text-overflow: ellipsis;
  font-size: 11px;
  color: var(--fg-muted);
  white-space: nowrap;
}
.update-progress-percent {
  flex-shrink: 0;
  font-size: 11px;
  color: var(--accent);
  font-variant-numeric: tabular-nums;
}

.restart-countdown {
  display: flex;
  align-items: center;
  gap: 14px;
  padding: 14px;
  border-radius: var(--radius);
  border: 1px solid var(--accent-border);
  background: var(--accent-dim);
  animation: slide-in 150ms ease;
}
.restart-countdown-num {
  flex-shrink: 0;
  width: 40px;
  height: 40px;
  display: flex;
  align-items: center;
  justify-content: center;
  border-radius: 50%;
  border: 2px solid var(--accent-border);
  color: var(--accent);
  font-size: 15px;
  font-weight: 700;
  font-variant-numeric: tabular-nums;
}
.restart-countdown-copy {
  display: flex;
  flex-direction: column;
  gap: 3px;
  min-width: 0;
}
.restart-countdown-copy strong { font-size: 12px; color: var(--fg); }
.restart-countdown-copy span { font-size: 11px; color: var(--fg-muted); line-height: 1.5; }
.restart-countdown-actions { display: flex; flex-wrap: wrap; gap: 8px; margin-top: 7px; }
.restart-countdown-timeout {
  border-color: color-mix(in srgb, var(--warning) 45%, transparent);
  background: var(--warning-dim);
}
.restart-countdown-timeout .restart-countdown-num {
  border-color: color-mix(in srgb, var(--warning) 45%, transparent);
  color: var(--warning);
}

@keyframes slide-in {
  from { opacity: 0; transform: translateY(-4px); }
  to   { opacity: 1; transform: translateY(0); }
}

.interval-control { display: flex; align-items: center; gap: 10px; }
.interval-bound { font-size: 10px; color: var(--fg-dim); width: 26px; flex-shrink: 0; }
.interval-slider {
  flex: 1;
  -webkit-appearance: none;
  appearance: none;
  height: 4px;
  border-radius: 2px;
  background: var(--border);
  outline: none;
  cursor: pointer;
  transition: background var(--transition);
}
.interval-slider:hover { background: var(--fg-dim); }
.interval-slider::-webkit-slider-thumb {
  -webkit-appearance: none;
  width: 14px;
  height: 14px;
  border-radius: 50%;
  background: var(--accent);
  cursor: pointer;
  border: 2px solid var(--bg-card);
  transition: transform var(--transition), box-shadow var(--transition);
}
.interval-slider::-webkit-slider-thumb:hover {
  transform: scale(1.2);
  box-shadow: 0 0 8px rgba(0,255,136,0.4);
}
.interval-slider::-moz-range-thumb {
  width: 14px;
  height: 14px;
  border-radius: 50%;
  background: var(--accent);
  cursor: pointer;
  border: 2px solid var(--bg-card);
}

.interval-presets { display: flex; gap: 6px; flex-wrap: wrap; }
.preset-btn {
  background: none;
  border: 1px solid var(--border);
  color: var(--fg-dim);
  font-family: var(--font);
  font-size: 10px;
  padding: 3px 10px;
  border-radius: 3px;
  cursor: pointer;
  transition: all var(--transition);
}
.preset-btn:hover:not(.active) { color: var(--fg-muted); border-color: var(--fg-dim); }
.preset-btn.active { border-color: var(--accent-border); color: var(--accent); background: var(--accent-dim); }

.account-info { display: flex; flex-direction: column; gap: 8px; }
.info-row { display: flex; gap: 10px; align-items: center; }
.info-lbl { font-size: 10px; text-transform: uppercase; letter-spacing: 0.06em; color: var(--fg-dim); width: 80px; flex-shrink: 0; }
.info-val { font-size: 12px; color: var(--fg); min-width: 0; overflow-wrap: anywhere; }

.change-creds-toggle { }
.toggle-link {
  background: none;
  border: none;
  color: var(--fg-muted);
  font-family: var(--font);
  font-size: 11px;
  cursor: pointer;
  padding: 0;
  transition: color var(--transition);
}
.toggle-link:hover { color: var(--accent); }

.alert-rules { display: flex; flex-direction: column; gap: 10px; }
.alert-rule {
  display: flex;
  flex-direction: column;
  gap: 12px;
  padding: 12px;
  background: var(--bg-input);
  border: 1px solid var(--border);
  border-radius: var(--radius-sm);
}
.alert-rule-header {
  display: flex;
  align-items: flex-start;
  justify-content: space-between;
  gap: 12px;
}
.alert-rule-label { font-size: 11px; font-weight: 600; color: var(--fg); }
.alert-rule-desc {
  margin: 3px 0 0;
  font-size: 9.5px;
  line-height: 1.45;
  color: var(--fg-dim);
}
.alert-rule-controls {
  display: grid;
  grid-template-columns: minmax(105px, 0.6fr) minmax(115px, 0.7fr) minmax(245px, 1.4fr);
  gap: 12px;
  align-items: end;
}
.alert-threshold-field,
.alert-duration-field,
.alert-severity-control {
  display: flex;
  flex-direction: column;
  gap: 6px;
}
.alert-threshold-input-wrap {
  display: flex;
  align-items: center;
  overflow: hidden;
  background: var(--bg);
  border: 1px solid var(--border);
  border-radius: var(--radius-sm);
  transition: border-color var(--transition);
}
.alert-threshold-input-wrap:focus-within { border-color: var(--accent); }
.alert-threshold-input {
  width: 100%;
  min-width: 0;
  padding: 7px 8px;
  color: var(--fg);
  background: transparent;
  border: 0;
  outline: 0;
  font: 11px var(--font);
}
.alert-threshold-unit {
  padding: 0 8px;
  color: var(--fg-dim);
  font-size: 10px;
  white-space: nowrap;
}
.alert-off-note { color: var(--fg-dim); font-size: 9px; }
.alert-severity-badge {
  flex-shrink: 0;
  padding: 2px 6px;
  border: 1px solid;
  border-radius: 999px;
  font-size: 8.5px;
  letter-spacing: 0.05em;
  text-transform: uppercase;
}
.alert-severity-badge.severity-info { color: var(--info); border-color: color-mix(in srgb, var(--info) 40%, transparent); }
.alert-severity-badge.severity-warning { color: var(--warning); border-color: color-mix(in srgb, var(--warning) 40%, transparent); }
.alert-severity-badge.severity-critical { color: var(--danger); border-color: color-mix(in srgb, var(--danger) 40%, transparent); }
.severity-btn.active.severity-info { color: var(--info); border-color: color-mix(in srgb, var(--info) 50%, transparent); background: color-mix(in srgb, var(--info) 10%, transparent); }
.severity-btn.active.severity-warning { color: var(--warning); border-color: color-mix(in srgb, var(--warning) 50%, transparent); background: var(--warning-dim); }
.severity-btn.active.severity-critical { color: var(--danger); border-color: color-mix(in srgb, var(--danger) 50%, transparent); background: var(--danger-dim); }
@media (max-width: 640px) {
  .alert-rule-controls { grid-template-columns: 1fr; }
}

/* Background settings */
.bg-block { display: flex; flex-direction: column; gap: 10px; }
.bg-block-head { display: flex; align-items: center; justify-content: space-between; }
.bg-divider { height: 1px; background: var(--border-subtle); margin: 4px 0; }

.bg-type-row { display: flex; gap: 6px; }
.type-btn {
  flex: 1; background: none; border: 1px solid var(--border); color: var(--fg-dim);
  font-family: var(--font); font-size: 11px; padding: 6px 0; border-radius: var(--radius-sm);
  cursor: pointer; transition: all var(--transition); text-align: center;
}
.type-btn:hover:not(.active) { border-color: var(--fg-dim); color: var(--fg-muted); }
.type-btn.active { border-color: var(--accent-border); color: var(--accent); background: var(--accent-dim); }

.gradient-preview {
  height: 40px; border-radius: var(--radius-sm); border: 1px solid var(--border);
  transition: all var(--transition);
}

.upload-drop {
  width: 100%; background: none; font-family: var(--font);
  border: 1px dashed var(--border); border-radius: var(--radius-sm);
  padding: 20px; display: flex; flex-direction: column; align-items: center; gap: 4px;
  cursor: pointer; transition: all var(--transition); color: var(--fg-muted); font-size: 11px;
}
.upload-drop:hover:not(:disabled) { border-color: var(--accent-border); color: var(--accent); background: var(--accent-dim); }
.upload-drop:focus-visible { outline: 2px solid var(--accent); outline-offset: 2px; }
.upload-drop:disabled { cursor: default; opacity: 0.6; }
.upload-hint { font-size: 10px; color: var(--fg-dim); }

.img-preview-row { display: flex; align-items: center; gap: 10px; }
.img-thumb {
  width: 80px; height: 48px; object-fit: cover; border-radius: var(--radius-sm);
  border: 1px solid var(--border);
}

.file-hidden { display: none; }

.reset-sm {
  background: none; border: 1px solid var(--border); color: var(--fg-dim);
  font-family: var(--font); font-size: 10px; padding: 3px 8px; border-radius: 3px;
  cursor: pointer; transition: all var(--transition);
}
.reset-sm:hover { border-color: var(--fg-dim); color: var(--fg); }
.danger-sm { border-color: rgba(255,68,68,0.3); color: var(--danger); }
.danger-sm:hover { background: var(--danger-dim); border-color: rgba(255,68,68,0.5); }

.upload-error { font-size: 11px; color: var(--danger); }

/* Proxy section */
.proxy-row { display: flex; align-items: center; gap: 8px; margin-bottom: 10px; }
.proxy-row .style-lbl { width: 64px; flex-shrink: 0; }
.proxy-fields { display: flex; gap: 10px; margin-bottom: 10px; }
.proxy-field { display: flex; flex-direction: column; gap: 4px; flex: 1; }
.proxy-field-port { max-width: 110px; }
.proxy-actions { display: flex; gap: 8px; margin-top: 10px; }

/* Devices section */
.section-loading { font-size: 11px; color: var(--fg-dim); }
.section-empty { font-size: 11px; color: var(--fg-dim); }
.device-list { display: flex; flex-direction: column; gap: 8px; }
.device-row {
  display: flex;
  align-items: center;
  justify-content: space-between;
  padding: 8px 10px;
  background: var(--bg);
  border: 1px solid var(--border);
  border-radius: var(--radius-sm);
  gap: 10px;
}
.device-info { display: flex; flex-direction: column; gap: 2px; min-width: 0; }
.device-name {
  font-size: 12px; color: var(--fg);
  min-width: 0; overflow: hidden; white-space: nowrap; text-overflow: ellipsis;
}
.device-meta { font-size: 10px; color: var(--fg-dim); white-space: nowrap; overflow: hidden; text-overflow: ellipsis; }
.revoke-btn {
  background: none;
  border: 1px solid rgba(255,68,68,0.3);
  color: var(--danger);
  font-family: var(--font);
  font-size: 10px;
  padding: 3px 10px;
  border-radius: var(--radius-sm);
  cursor: pointer;
  transition: all var(--transition);
  white-space: nowrap;
  flex-shrink: 0;
}
.revoke-btn:hover { background: var(--danger-dim); border-color: rgba(255,68,68,0.5); }
.revoke-btn:disabled { opacity: 0.45; cursor: default; }

/* Paired devices / QR pairing */
.pair-endpoints { margin-top: 4px; }
.pair-subhead { font-size: 11px; color: var(--fg-muted); margin-bottom: 4px; }
.pair-hint { font-size: 10px; color: var(--fg-dim); line-height: 1.5; margin: 0 0 8px; }
.pair-ep-row {
  display: flex;
  align-items: center;
  gap: 8px;
  padding: 5px 8px;
  border: 1px solid var(--border);
  border-radius: var(--radius-sm);
  background: var(--bg);
  margin-bottom: 4px;
  cursor: pointer;
  transition: border-color var(--transition);
}
.pair-ep-row:hover { border-color: var(--accent); }
.pair-ep-url {
  font-size: 11px; color: var(--fg); flex: 1;
  min-width: 0; overflow: hidden; white-space: nowrap; text-overflow: ellipsis;
}
.pair-ep-kind {
  font-size: 9px;
  padding: 2px 6px;
  border-radius: var(--radius-sm);
  white-space: nowrap;
  flex-shrink: 0;
  color: var(--fg-dim);
  background: var(--bg-card);
  border: 1px solid var(--border);
}
.pair-ep-kind.kind-overlay { color: var(--accent); border-color: var(--accent); }
.pair-ep-kind.kind-lan { color: var(--warning); border-color: var(--warning); }
.pair-add-row { display: flex; gap: 8px; margin-top: 8px; align-items: center; }
.pair-add-row > :first-child { flex: 1; }
.pair-actions { display: flex; gap: 8px; margin-top: 12px; }
.pair-panel {
  display: flex;
  gap: 20px;
  align-items: flex-start;
  margin-top: 12px;
  padding: 18px;
  background:
    radial-gradient(120% 100% at 0% 0%, rgba(0, 255, 136, 0.05), transparent 60%),
    var(--bg);
  border: 1px solid var(--border);
  border-radius: var(--radius);
  transition: border-color var(--transition), background var(--transition);
}
.pair-panel--done { border-color: var(--accent); }

/* Viewfinder framing — corner brackets around the code. */
.pair-qr-frame {
  position: relative;
  flex-shrink: 0;
  padding: 10px;
  border-radius: var(--radius);
  background: #fff;
}
.pair-corner {
  position: absolute;
  width: 16px; height: 16px;
  border: 2px solid var(--accent);
  transition: border-color var(--transition);
}
.pair-corner--tl { top: -3px; left: -3px;  border-right: none; border-bottom: none; border-radius: 5px 0 0 0; }
.pair-corner--tr { top: -3px; right: -3px; border-left: none;  border-bottom: none; border-radius: 0 5px 0 0; }
.pair-corner--bl { bottom: -3px; left: -3px;  border-right: none; border-top: none; border-radius: 0 0 0 5px; }
.pair-corner--br { bottom: -3px; right: -3px; border-left: none;  border-top: none; border-radius: 0 0 5px 0; }
.pair-qr-frame.is-stale .pair-corner { border-color: var(--warning); }

.pair-qr {
  display: block;
  width: 168px; height: 168px;
  image-rendering: pixelated;   /* keep the modules crisp when upscaled */
  border-radius: 2px;
}
/* Covers the code once it can no longer be used, so nobody scans a dead one. */
.pair-qr-veil {
  position: absolute; inset: 10px;
  display: flex; align-items: center; justify-content: center;
  background: rgba(10, 14, 13, 0.88);
  color: var(--accent);
  font-size: 44px;
  border-radius: 2px;
}
.pair-qr-veil--stale { color: var(--warning); font-size: 13px; letter-spacing: 1px; }

.pair-side {
  display: flex; flex-direction: column; gap: 14px;
  min-width: 0; flex: 1;
}

.pair-steps { display: flex; flex-direction: column; gap: 8px; }
.pair-step {
  display: flex; align-items: flex-start; gap: 10px;
  font-size: 11px; color: var(--fg-muted); line-height: 1.5;
}
.pair-step i {
  flex-shrink: 0;
  width: 18px; height: 18px;
  display: flex; align-items: center; justify-content: center;
  border-radius: 50%;
  background: rgba(0, 255, 136, 0.14);
  color: var(--accent);
  font-style: normal; font-size: 10px;
}
.pair-step b { color: var(--fg); font-weight: 500; }

.pair-status {
  display: flex; align-items: center; gap: 7px;
  font-size: 11px; color: var(--fg-muted);
}
.pair-status.pair-ok { color: var(--accent); }
.pair-status.pair-stale { color: var(--warning); }
.pair-pulse {
  width: 7px; height: 7px; border-radius: 50%;
  background: var(--accent);
  animation: pair-pulse 1.6s ease-in-out infinite;
}
@keyframes pair-pulse {
  0%, 100% { opacity: 1;   transform: scale(1); }
  50%      { opacity: 0.35; transform: scale(0.72); }
}
/* Respect a reduced-motion preference rather than pulsing regardless. */
@media (prefers-reduced-motion: reduce) {
  .pair-pulse { animation: none; }
}

.pair-timer { display: flex; align-items: center; gap: 8px; }
.pair-timer-bar {
  flex: 1; height: 3px;
  background: var(--bg-card);
  border-radius: 2px; overflow: hidden;
}
.pair-timer-fill {
  height: 100%;
  background: var(--accent);
  border-radius: 2px;
  transition: width 1s linear;
}
.pair-timer-text { font-size: 10px; color: var(--fg-dim); min-width: 26px; text-align: right; }

.pair-manual { display: flex; flex-direction: column; gap: 5px; }
.pair-manual-label { font-size: 10px; color: var(--fg-dim); }
.pair-code {
  font-family: var(--font);
  font-size: 20px;
  letter-spacing: 4px;
  color: var(--fg);
  background: var(--bg-card);
  border: 1px dashed var(--border);
  border-radius: var(--radius-sm);
  padding: 8px 12px;
  text-align: center;
  user-select: all;   /* one click selects the whole code for copying */
}
.pair-paste { display: block; width: 100%; margin-top: 5px; font-size: 12px; letter-spacing: normal; text-align: start; }

@media (max-width: 560px) {
  .pair-panel { flex-direction: column; }
}
</style>
