import { createRouter, createWebHistory } from 'vue-router'
import { useAuthStore } from '@/stores/auth'

const router = createRouter({
  history: createWebHistory(),
  routes: [
    {
      path: '/login',
      name: 'login',
      component: () => import('@/views/LoginView.vue'),
      meta: { public: true },
    },
    {
      path: '/onboarding',
      name: 'onboarding',
      component: () => import('@/views/OnboardingView.vue'),
    },
    {
      path: '/',
      name: 'dashboard',
      component: () => import('@/views/DashboardView.vue'),
    },
    {
      path: '/settings',
      name: 'settings',
      component: () => import('@/views/SettingsView.vue'),
    },
    {
      path: '/sites',
      name: 'sites',
      component: () => import('@/views/SitesView.vue'),
    },
    {
      path: '/sites/:id',
      name: 'site-detail',
      component: () => import('@/views/SiteDetailView.vue'),
    },
    {
      path: '/system-services',
      name: 'system-services',
      component: () => import('@/views/SystemServicesView.vue'),
    },
    {
      path: '/disks',
      name: 'disks',
      component: () => import('@/views/DisksView.vue'),
    },
    { path: '/files', name: 'files', component: () => import('@/views/FilesView.vue') },
    {
      path: '/apps',
      name: 'apps',
      component: () => import('@/views/AppsView.vue'),
    },
    {
      path: '/docker',
      name: 'docker',
      component: () => import('@/views/DockerView.vue'),
    },
    {
      path: '/logs',
      name: 'logs',
      component: () => import('@/views/LogsView.vue'),
    },
    {
      path: '/cron',
      name: 'cron',
      component: () => import('@/views/CronView.vue'),
    },
    {
      path: '/sessions',
      name: 'sessions',
      component: () => import('@/views/SessionsView.vue'),
    },
    {
      path: '/:pathMatch(.*)*',
      name: 'not-found',
      component: () => import('@/views/NotFoundView.vue'),
    },
  ],
})

export function loginLocation(destination: string) {
  const target = router.resolve(destination)
  if (target.name === 'onboarding') destination = postLoginDestination(target.query.redirect)
  return { name: 'login', query: { redirect: destination } }
}

export function postLoginDestination(value: unknown): string {
  if (typeof value !== 'string' || !value.startsWith('/') || value.startsWith('//')) return '/'
  const [path] = value.split(/[?#]/, 1)
  if (/[\\\u0000-\u001f\u007f]/.test(path)) return '/'
  const target = router.resolve(value)
  if (target.meta.public || target.name === 'onboarding') return '/'
  return target.fullPath
}

router.beforeEach(async (to) => {
  const auth = useAuthStore()
  // The session lives in an httpOnly cookie the client can't read directly,
  // so the first navigation has to ask the backend whether it's still valid.
  if (!auth.authChecked) {
    await auth.loadUser()
  }
  if (!to.meta.public && !auth.isAuthenticated) {
    return loginLocation(to.fullPath)
  }
  if (to.name === 'login' && auth.isAuthenticated) {
    return postLoginDestination(to.query.redirect)
  }
  if (
    auth.isAuthenticated &&
    !auth.user?.onboarding_completed &&
    to.name !== 'onboarding'
  ) {
    return { name: 'onboarding', query: { redirect: to.fullPath } }
  }
  if (to.name === 'onboarding' && auth.user?.onboarding_completed) {
    return postLoginDestination(to.query.redirect)
  }
})

export default router
