<script setup>
import { computed, ref } from 'vue'
import { useAuth } from '../stores/auth'

const auth = useAuth()
const hidden = ref(false)
const text = computed(() => {
  const m = auth.demo?.reset_minutes
  return `Live demo · fictional data${m ? ` · resets every ${m >= 60 ? m / 60 + ' h' : m + ' min'}` : ''}`
})
</script>

<template>
  <div v-if="auth.demo && !hidden" class="print:hidden fixed bottom-3 left-3 z-[60] flex items-center gap-2 rounded-full bg-ui-text/90 px-3 py-1.5 text-[11px] font-semibold text-white shadow-lg" data-test="demo-badge">
    <span class="h-2 w-2 rounded-full bg-emerald-400" />{{ text }}
    <button class="ml-1 text-white/60 hover:text-white" aria-label="Hide" @click="hidden = true">✕</button>
  </div>
</template>
