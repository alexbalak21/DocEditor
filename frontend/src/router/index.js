import { createRouter, createWebHistory } from 'vue-router'
import { useAuth } from '../stores/auth'

const routes = [
  { path: '/login', name: 'login', component: () => import('../views/LoginView.vue'), meta: { public: true, layout: 'bare' } },
  { path: '/forgot-password', name: 'forgot', component: () => import('../views/ForgotView.vue'), meta: { public: true, layout: 'bare' } },
  { path: '/reset-password', name: 'reset', component: () => import('../views/ResetView.vue'), meta: { public: true, layout: 'bare' } },
  { path: '/', redirect: '/documents' },
  { path: '/documents', name: 'documents', component: () => import('../views/DocumentsView.vue') },
  { path: '/documents/new', name: 'new', redirect: '/documents?new=1' },
  { path: '/documents/new/:template', name: 'editor-new', component: () => import('../views/EditorView.vue'), meta: { layout: 'editor' } },
  { path: '/documents/:id(\\d+)', name: 'editor', component: () => import('../views/EditorView.vue'), meta: { layout: 'editor' } },
  { path: '/documents/:id(\\d+)/print', name: 'print', component: () => import('../views/PrintView.vue'), meta: { layout: 'bare' } },
  { path: '/customers', name: 'customers', component: () => import('../views/CustomersView.vue') },
  { path: '/items', name: 'items', component: () => import('../views/ItemsView.vue') },
  { path: '/profile', name: 'profile', component: () => import('../views/ProfileView.vue') },
  { path: '/notes', name: 'notes', component: () => import('../views/NotesView.vue') },
  { path: '/admin/users', name: 'admin-users', component: () => import('../views/AdminUsersView.vue'), meta: { admin: true } },
  { path: '/logs', name: 'logs', component: () => import('../views/LogsView.vue'), meta: { admin: true } },
  { path: '/settings', name: 'settings', component: () => import('../views/SettingsView.vue'), meta: { admin: true } },
  { path: '/documentation', name: 'docs', component: () => import('../views/DocsView.vue') },
  { path: '/:pathMatch(.*)*', redirect: '/documents' },
]

const router = createRouter({ history: createWebHistory(), routes })

router.beforeEach((to) => {
  const auth = useAuth()
  if (!to.meta.public && !auth.user) return { name: 'login', query: to.fullPath !== '/documents' ? { next: to.fullPath } : {} }
  if (to.name === 'login' && auth.user) return { name: 'documents' }
  if (to.meta.admin && !auth.isAdmin) return { name: 'documents' }      // plain users have no Settings / Logs
})
export default router
