import { defineStore } from 'pinia'

let n = 0
export const useUi = defineStore('ui', {
  state: () => ({ toasts: [], confirmState: null, noteOpen: false, chooserOpen: false }),
  actions: {
    toast(message, type = '') {
      const id = ++n
      this.toasts.push({ id, message, type })
      setTimeout(() => { this.toasts = this.toasts.filter((t) => t.id !== id) }, type === 'error' ? 6000 : 3000)
    },
    ok(m) { this.toast(m, 'success') },
    err(e) { this.toast(e?.message || String(e), 'error') },
    confirm(opts) {
      return new Promise((resolve) => { this.confirmState = { title: 'Are you sure?', okLabel: 'Confirm', danger: false, ...opts, resolve } })
    },
    answer(v) { this.confirmState?.resolve(v); this.confirmState = null },
  },
})
