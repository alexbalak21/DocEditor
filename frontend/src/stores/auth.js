import { defineStore } from 'pinia'
import { api } from '../api/client'

export const useAuth = defineStore('auth', {
  state: () => ({ user: null, ready: false, loggingOut: false, capabilities: { pdf: false } }),
  getters: {
    isAdmin: (s) => s.user?.role === 'admin',
    // a plain user may delete only the drafts they created; an admin may delete anything
    canDelete: (s) => (doc) => s.user?.role === 'admin' || (doc.status === 'draft' && doc.created_by === s.user?.id),
  },
  actions: {
    async load() {
      try {
        const r = await api.get('/auth/session', { public: true })
        this.user = r.user
        this.loadCapabilities()
      } catch { this.user = null }
      this.ready = true
    },
    async loadCapabilities() { try { this.capabilities = await api.get('/capabilities') } catch { /* optional */ } },
    async login(email, password, remember) {
      const r = await api.post('/auth/login', { email, password, remember }, { public: true })
      if (!r.needs_2fa) { this.user = r.user; this.loadCapabilities() }
      return r
    },
    async verify2fa(code) {
      const r = await api.post('/auth/2fa/verify', { code }, { public: true })
      this.user = r.user; this.loadCapabilities()
      return r
    },
    async logout() {
      this.loggingOut = true   // views unmounting during sign-out must not bounce to /login?next=…
      try { await api.post('/auth/logout', {}, { public: true }) } catch { /* already gone */ }
      this.user = null
      setTimeout(() => { this.loggingOut = false }, 1500)
    },
    clear() { this.user = null },
  },
})
