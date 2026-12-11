import { defineStore } from 'pinia'
import { api } from '../api/client'

export const useTemplates = defineStore('templates', {
  state: () => ({ list: null }),
  getters: {
    byType: (s) => (type) => (s.list || []).find((t) => t.type === String(type || '').toUpperCase()),
  },
  actions: {
    async load() {
      if (!this.list) this.list = (await api.get('/templates')).templates
      return this.list
    },
  },
})
