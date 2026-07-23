import { createRouter, createWebHistory } from 'vue-router'

const routes = [
  // Public routes
  { path: '/', redirect: '/chat' },
  { path: '/chat', name: 'chat', component: () => import('../pages/public/ChatPage.vue') },
  { path: '/contribute', name: 'contribute', component: () => import('../pages/public/ContributePage.vue') },
  { path: '/contribute/my', name: 'my-contributions', component: () => import('../pages/public/MyContributionsPage.vue') },
  { path: '/login', name: 'login', component: () => import('../pages/public/LoginPage.vue') },
  { path: '/register', name: 'register', component: () => import('../pages/public/RegisterPage.vue') },

  // Admin routes
  { path: '/admin', redirect: '/admin/knowledge' },
  { path: '/admin/login', name: 'admin-login', component: () => import('../pages/admin/AdminLoginPage.vue') },
  { path: '/admin/knowledge', name: 'admin-knowledge', component: () => import('../pages/admin/KnowledgePage.vue') },
  { path: '/admin/scrape', name: 'admin-scrape', component: () => import('../pages/admin/ScrapePage.vue') },
  { path: '/admin/audit', name: 'admin-audit', component: () => import('../pages/admin/AuditPage.vue') },
  { path: '/admin/analytics', name: 'admin-analytics', component: () => import('../pages/admin/AnalyticsPage.vue') },
  { path: '/admin/agents', name: 'admin-agents', component: () => import('../pages/admin/AgentsPlaceholder.vue') },
]

const router = createRouter({
  history: createWebHistory(),
  routes,
})

// Navigation guard for admin routes
router.beforeEach((to, _from, next) => {
  const token = localStorage.getItem('access_token')
  const userRole = localStorage.getItem('user_role')

  if (to.path.startsWith('/admin')) {
    if (!token) {
      next('/admin/login')
    } else if (userRole !== 'admin') {
      next('/chat')
    } else {
      next()
    }
  } else if (to.path !== '/login' && to.path !== '/register') {
    if (!token) {
      next('/login')
    } else {
      next()
    }
  } else {
    next()
  }
})

export default router
