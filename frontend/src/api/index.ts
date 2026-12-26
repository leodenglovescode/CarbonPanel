import axios from 'axios'
import { useAuthStore } from '@/stores/auth'
import router, { loginLocation } from '@/router'
import type {
  SiteCreate,
  SiteUpdate,
  SiteResponse,
  SiteActionResponse,
  ConfigReadResponse,
  SystemServiceResponse,
  SiteAction,
  NginxDiscoverResponse,
  NginxImportResponse,
  SiteTrafficResponse,
} from '@/types/sites'

const api = axios.create({
  baseURL: import.meta.env.VITE_API_BASE_URL || '/api/v1',
  // Session lives in an httpOnly cookie now, not a header we attach — the
  // browser only sends it automatically if we opt in to credentialed requests.
  withCredentials: true,
})

// Persistent per-browser fingerprint so re-logging in (session expiry, logout,
// etc.) from the same browser updates its existing "Active Sessions" entry
// instead of registering a new device every time.
const DEVICE_ID_STORAGE_KEY = 'cp_device_id'
function generateId(): string {
  // crypto.randomUUID() throws outside secure contexts (HTTPS/localhost) —
  // local or legacy non-secure origins can still lack randomUUID(), so a
  // fresh browser with no cached device id would otherwise throw on every
  // request, including login, before the request ever left the browser.
  // getRandomValues() has no such restriction.
  if (typeof crypto !== 'undefined' && typeof crypto.randomUUID === 'function') {
    try {
      return crypto.randomUUID()
    } catch {
      // fall through to the getRandomValues-based UUID below
    }
  }
  if (typeof crypto !== 'undefined' && typeof crypto.getRandomValues === 'function') {
    const bytes = crypto.getRandomValues(new Uint8Array(16))
    bytes[6] = (bytes[6] & 0x0f) | 0x40
    bytes[8] = (bytes[8] & 0x3f) | 0x80
    const hex = Array.from(bytes, (b) => b.toString(16).padStart(2, '0')).join('')
    return `${hex.slice(0, 8)}-${hex.slice(8, 12)}-${hex.slice(12, 16)}-${hex.slice(16, 20)}-${hex.slice(20)}`
  }
  return `${Date.now().toString(16)}-${Math.random().toString(16).slice(2)}`
}

function getDeviceId(): string {
  let id = localStorage.getItem(DEVICE_ID_STORAGE_KEY)
  if (!id) {
    id = generateId()
    localStorage.setItem(DEVICE_ID_STORAGE_KEY, id)
  }
  return id
}

api.interceptors.request.use((config) => {
  config.headers['X-Device-Id'] = getDeviceId()
  return config
})

api.interceptors.response.use(
  (r) => r,
  (err) => {
    if (err.response?.status === 401) {
      const auth = useAuthStore()
      auth.logout()
      const current = router.currentRoute.value
      if (current.name && !current.meta.public) {
        router.replace(loginLocation(current.fullPath))
      }
    }
    return Promise.reject(err)
  },
)

export default api

export interface LoginResponse {
  success?: boolean
  totp_required?: boolean
  session_token?: string
}

export interface UserInfo {
  id: string
  username: string
  totp_enabled: boolean
  onboarding_completed: boolean
  onboarding_credentials_saved: boolean
}

export interface TOTPSetupResponse {
  secret: string
  otpauth_uri: string
  qr_png_b64: string
}

export interface PasskeyCredential {
  id: string
  device_name: string
  rp_id: string
  backed_up: boolean
  created_at: string
  last_used_at: string | null
}

export interface PasskeyOptionsResponse {
  challenge_id: string
  public_key: Record<string, any>
}

export const authApi = {
  login: (username: string, password: string) =>
    api.post<LoginResponse>('/auth/login', { username, password }),
  loginTotp: (session_token: string, totp_code: string) =>
    api.post<{ success: boolean }>('/auth/login/totp', { session_token, totp_code }),
  me: () => api.get<UserInfo>('/auth/me'),
  logout: () => api.post('/auth/logout'),
  saveOnboardingProfile: (new_username?: string, new_password?: string) =>
    api.put<UserInfo>('/auth/onboarding/profile', { new_username, new_password }),
  startOnboarding2fa: () => api.post<TOTPSetupResponse>('/auth/onboarding/2fa/setup'),
  enableOnboarding2fa: (totp_code: string) =>
    api.post<UserInfo>('/auth/onboarding/2fa/enable', { totp_code }),
  completeOnboarding: () => api.post<UserInfo>('/auth/onboarding/complete'),
}

export const passkeysApi = {
  registerBegin: (
    device_name: string,
    current_password: string,
    current_totp_code?: string,
  ) => api.post<PasskeyOptionsResponse>('/auth/passkey/register/begin', {
    device_name,
    current_password,
    current_totp_code,
  }),
  registerComplete: (
    challenge_id: string,
    credential: Record<string, any>,
    device_name: string,
  ) => api.post<PasskeyCredential>('/auth/passkey/register/complete', {
    challenge_id,
    credential,
    device_name,
  }),
  list: () => api.get<PasskeyCredential[]>('/auth/passkey/credentials'),
  delete: (id: string, current_password: string, current_totp_code?: string) =>
    api.delete(`/auth/passkey/credentials/${id}`, {
      data: { current_password, current_totp_code },
    }),
  loginBegin: () => api.post<PasskeyOptionsResponse>('/auth/passkey/login/begin'),
  loginComplete: (challenge_id: string, credential: Record<string, any>) =>
    api.post<{ success: boolean }>('/auth/passkey/login/complete', {
      challenge_id,
      credential,
    }),
}

export const settingsApi = {
  setup2fa: (current_password: string, current_totp_code?: string) =>
    api.post<TOTPSetupResponse>('/settings/2fa/setup', { current_password, current_totp_code }),
  enable2fa: (current_password: string, totp_code: string) =>
    api.post('/settings/2fa/enable', { current_password, totp_code }),
  disable2fa: (current_password: string, totp_code: string) =>
    api.post('/settings/2fa/disable', { current_password, totp_code }),
  changeProfile: (current_password: string, new_username?: string, new_password?: string, current_totp_code?: string) =>
    api.put('/settings/profile', { current_password, new_username, new_password, current_totp_code }),
}

export const backgroundImageApi = {
  upload: (target: 'app' | 'login', file: File) => {
    const form = new FormData()
    form.append('file', file)
    return api.post<{ ok: boolean; bytes: number }>(`/settings/background-image/${target}`, form, {
      headers: { 'Content-Type': 'multipart/form-data' },
      timeout: 30_000,
    })
  },
  remove: (target: 'app' | 'login') => api.delete(`/settings/background-image/${target}`),
}

export interface SystemVersionResponse {
  browser_updates_available?: boolean
  configured: boolean
  repo_url: string
  current_version: string | null
  current_commit: string | null
  current_source_type: string | null
  installed_at: string | null
  latest_version: string | null
  latest_commit: string | null
  latest_source_type: string | null
  checked_at: string | null
  update_available: boolean
  update_in_progress: boolean
  check_in_progress: boolean
  status: string
  error: string | null
  release_url: string | null
  notes_url: string | null
  check_id: string | null
  check_state: 'queued' | 'running' | 'succeeded' | 'failed' | null
  check_started_at: string | null
  check_finished_at: string | null
  operation_id: string | null
  operation_kind: 'update' | null
  operation_state: 'queued' | 'running' | 'succeeded' | 'failed' | null
  operation_started_at: string | null
  operation_updated_at: string | null
  operation_finished_at: string | null
  progress_phase: string | null
  progress_label: string | null
  progress_percent: number | null
  restart_pending: boolean
  restart_performed: boolean
}

export const systemApi = {
  version: () => api.get<SystemVersionResponse>('/system/version', {
    timeout: 10_000,
    params: { _ts: Date.now() },
  }),
  checkUpdates: () => api.post<{ success: boolean; message: string; check_id: string }>('/system/check-updates', null, { timeout: 30_000 }),
  installUpdate: () => api.post<{ success: boolean; message: string; operation_id: string }>('/system/install-update'),
  serviceLogs: () => api.get<{ lines: string[] }>('/system/service-logs', { timeout: 12_000 }),
}

export interface SmartResult {
  device: string
  model: string
  serial: string
  firmware: string
  drive_type: 'hdd' | 'ssd' | 'nvme' | 'unknown'
  capacity_bytes: number | null
  health: 'PASSED' | 'FAILED' | 'UNKNOWN'
  health_percentage: number | null
  health_assessment: string
  health_basis: string
  health_notes: string[] | null
  temperature_c: number | null
  temperature_sensors_c: (number | null)[] | null
  highest_temperature_c: number | null
  power_on_hours: number | null
  power_cycle_count: number | null
  start_stop_count: number | null
  load_cycle_count: number | null
  reallocated_sectors: number | null
  pending_sectors: number | null
  uncorrectable_errors: number | null
  reported_uncorrectable_errors: number | null
  command_timeouts: number | null
  crc_errors: number | null
  wear_percentage_used: number | null
  rated_endurance_tbw: number | null
  lifetime_written_tb: number | null
  tbw_used_percent: number | null
  effective_wear_percent: number | null
  critical_warning: number | null
  available_spare_percent: number | null
  available_spare_threshold: number | null
  unsafe_shutdowns: number | null
  media_errors: number | null
  error_log_entries: number | null
  error_log_context: string | null
  data_read_bytes: number | null
  data_written_bytes: number | null
  last_checked: string
  error: string | null
}

export interface DiskInfo {
  device: string
  mountpoint: string
  extra_mounts: string[]
  physical_device: string
  fstype: string
  opts: string
  total_gb: number
  used_gb: number
  free_gb: number
  usage_percent: number
  read_mb_s: number
  write_mb_s: number
  is_removable: boolean
  is_virtual: boolean
  can_unmount: boolean
  bus_type: string
  smart: SmartResult | null
  mounted?: boolean
}

export interface AppInfo {
  port: number
  protocol: string
  pid: number | null
  process_name: string
  user: string
  cmdline: string
  auto_label: string
  custom_label: string | null
  bound_addresses: string[]
  binding_scope: 'local' | 'network' | 'unknown'
}

export interface ApiActionResponse {
  success: boolean
  output: string
}

export const disksApi = {
  list: () => api.get<DiskInfo[]>('/disks', { params: { include_unmounted: true } }),
  unmount: (mountpoint: string) => api.post<ApiActionResponse>('/disks/unmount', { mountpoint }),
  check: (mountpoint: string) => api.post<ApiActionResponse>('/disks/check', { mountpoint }),
  refreshSmart: () => api.post<SmartResult[]>('/disks/smart/refresh'),
}

export const appsApi = {
  list: () => api.get<AppInfo[]>('/apps'),
  setLabel: (port: number, label: string) =>
    api.put<ApiActionResponse>(`/apps/${port}/label`, { label }),
  deleteLabel: (port: number) =>
    api.delete<ApiActionResponse>(`/apps/${port}/label`),
  kill: (port: number, pid: number, protocol: string) =>
    api.post<ApiActionResponse>(`/apps/${port}/kill`, undefined, { params: { pid, protocol } }),
}

export interface ContainerInfo {
  id: string
  name: string
  image: string
  status: string
  state: string
  ports: string
  created: string
  cpu_percent: number
  mem_usage_mb: number
  mem_limit_mb: number
  mem_percent: number
  stats_available: boolean
}

export type NotificationKind = 'webhook' | 'ntfy' | 'email'

export interface WebhookResponse {
  id: string
  label: string
  kind: NotificationKind
  url: string
  topic: string | null
  has_token: boolean
  smtp_host: string | null
  smtp_port: number | null
  smtp_security: 'starttls' | 'ssl' | 'none' | null
  has_smtp_credentials: boolean
  email_from: string | null
  email_to: string | null
  enabled: boolean
  events: string[]
}

export interface WebhookCreate {
  label?: string
  kind?: NotificationKind
  url?: string
  topic?: string
  token?: string
  smtp_host?: string
  smtp_port?: number
  smtp_security?: 'starttls' | 'ssl' | 'none'
  smtp_username?: string
  smtp_password?: string
  email_from?: string
  email_to?: string
  enabled?: boolean
  events?: string[]
}

export type HistoryPoint = import('@/types/metrics').HistoryPoint

export const dockerApi = {
  list: () => api.get<ContainerInfo[]>('/docker/containers'),
  start: (id: string) => api.post<ApiActionResponse>(`/docker/containers/${id}/start`),
  stop: (id: string) => api.post<ApiActionResponse>(`/docker/containers/${id}/stop`),
  restart: (id: string) => api.post<ApiActionResponse>(`/docker/containers/${id}/restart`),
}

export const processesApi = {
  kill: (pid: number, force = false) =>
    api.post<{ success: boolean; message: string }>(`/processes/${pid}/kill`, { force }),
}

export const webhooksApi = {
  list: () => api.get<WebhookResponse[]>('/notifications'),
  create: (data: WebhookCreate) => api.post<WebhookResponse>('/notifications', data),
  update: (id: string, data: Partial<WebhookCreate>) => api.put<WebhookResponse>(`/notifications/${id}`, data),
  delete: (id: string) => api.delete(`/notifications/${id}`),
  test: (id: string) => api.post(`/notifications/${id}/test`),
  trigger: (
    event: string,
    metric: string,
    value: number,
    threshold: number,
    message?: string,
    severity: 'info' | 'warning' | 'critical' = 'warning',
    unit = '%',
    label?: string,
  ) =>
    api.post('/notifications/trigger', { event, metric, value, threshold, message, severity, unit, label }),
}

export const metricsApi = {
  history: () => api.get<HistoryPoint[]>('/metrics/history'),
}

export interface CronJob {
  id: string
  label: string
  schedule: string
  command: string
}

export interface CronJobIn {
  current_password: string
  current_totp_code?: string
  label: string
  schedule: string
  command: string
}

export const cronApi = {
  listManaged: () => api.get<CronJob[]>('/cron/managed'),
  create: (data: CronJobIn) => api.post<CronJob>('/cron/managed', data),
  update: (id: string, data: CronJobIn) => api.put<CronJob>(`/cron/managed/${id}`, data),
  delete: (id: string, data: Pick<CronJobIn, 'current_password' | 'current_totp_code'>) =>
    api.delete(`/cron/managed/${id}`, { data }),
}

export interface ProxyConfig {
  enabled: boolean
  type: 'http' | 'socks5'
  host: string
  port: number
}

export const proxyApi = {
  get: () => api.get<ProxyConfig>('/settings/proxy'),
  update: (config: ProxyConfig) => api.put<ProxyConfig>('/settings/proxy', config),
  test: () => api.post<{ success: boolean; message: string }>('/settings/proxy/test'),
}

export interface DeviceInfo {
  id: string
  name: string
  kind: string
  ip_address: string | null
  last_seen: string
  created_at: string
  expires_at: string | null
}

export const devicesApi = {
  list: () => api.get<DeviceInfo[]>('/devices'),
  revoke: (id: string) => api.delete(`/devices/${id}`),
}

export interface PairingEndpoint {
  url: string
  kind: 'custom' | 'overlay' | 'current' | 'lan' | 'public'
  label: string
}

export interface PairingEndpoints {
  discovered: PairingEndpoint[]
  extra: string[]
}

export interface PairingStart {
  code: string
  status_id: string
  expires_in: number
  endpoints: PairingEndpoint[]
  selected: string[]
  certificate_fingerprint: string | null
  qr_png_b64: string
  manual_payload?: string
}

export interface PairingStatus {
  status: 'pending' | 'claimed' | 'expired'
  device_name: string | null
}

export const pairingApi = {
  endpoints: () => api.get<PairingEndpoints>('/pairing/endpoints'),
  setEndpoints: (extra: string[], current_password: string, current_totp_code?: string) =>
    api.put<PairingEndpoints>('/pairing/endpoints', { extra, current_password, current_totp_code }),
  start: (
    endpoints: string[],
    current_password: string,
    current_totp_code?: string,
  ) => api.post<PairingStart>('/pairing/start', {
    endpoints,
    current_password,
    current_totp_code,
  }),
  status: (id: string) => api.get<PairingStatus>(`/pairing/status/${id}`),
}

export interface BookmarkInfo {
  id: string
  title: string
  url: string
  icon_url: string | null
  sort_order: number
}

export const bookmarksApi = {
  list: () => api.get<BookmarkInfo[]>('/bookmarks'),
  create: (data: Omit<BookmarkInfo, 'id'>) => api.post<BookmarkInfo>('/bookmarks', data),
  update: (id: string, data: Omit<BookmarkInfo, 'id'>) => api.put<BookmarkInfo>(`/bookmarks/${id}`, data),
  delete: (id: string) => api.delete(`/bookmarks/${id}`),
}

export const dashboardApi = {
  getLayout: () => api.get<{ layout: Record<string, object> } | null>('/dashboard/layout'),
  saveLayout: (layout: Record<string, unknown>) => api.put('/dashboard/layout', { layout }),
}

export const userPrefsApi = {
  get: () => api.get<{ prefs: Record<string, unknown> }>('/settings/preferences'),
  save: (prefs: Record<string, unknown>) => api.put('/settings/preferences', { prefs }),
}

export const sitesApi = {
  list: () => api.get<SiteResponse[]>('/sites'),
  get: (id: string) => api.get<SiteResponse>(`/sites/${id}`),
  create: (data: SiteCreate) => api.post<SiteResponse>('/sites', data),
  update: (id: string, data: SiteUpdate) => api.put<SiteResponse>(`/sites/${id}`, data),
  delete: (id: string) => api.delete(`/sites/${id}`),
  action: (id: string, action: SiteAction) =>
    api.post<SiteActionResponse>(`/sites/${id}/action`, { action }),
  getConfig: (id: string) => api.get<ConfigReadResponse>(`/sites/${id}/config`),
  traffic: (id: string, minutes = 30) =>
    api.get<SiteTrafficResponse>(`/sites/${id}/traffic`, { params: { minutes } }),
  saveConfig: (id: string, content: string) =>
    api.put(`/sites/${id}/config`, { content }),
  listSystemServices: (includeAll = false, starredOnly = false) =>
    api.get<SystemServiceResponse[]>('/sites/system-services', {
      params: {
        include_all: includeAll,
        starred_only: starredOnly,
      },
    }),
  systemServiceAction: (serviceName: string, action: SiteAction) =>
    api.post<SiteActionResponse>(
      `/sites/system-services/${encodeURIComponent(serviceName)}/action`,
      { action },
    ),
  setSystemServiceAutostart: (serviceName: string, enabled: boolean) =>
    api.post<SiteActionResponse>(
      `/sites/system-services/${encodeURIComponent(serviceName)}/autostart`,
      { enabled },
    ),
  setSystemServiceStar: (serviceName: string, starred: boolean) =>
    api.post<SiteActionResponse>(
      `/sites/system-services/${encodeURIComponent(serviceName)}/star`,
      { starred },
    ),
  reorderStarredSystemServices: (serviceNames: string[]) =>
    api.post<SiteActionResponse>('/sites/system-services/starred/reorder', {
      service_names: serviceNames,
    }),
  discoverNginx: () => api.get<NginxDiscoverResponse>('/sites/discover/nginx'),
  importNginx: (config_file_paths: string[]) =>
    api.post<NginxImportResponse>('/sites/discover/nginx', { config_file_paths }),
}
