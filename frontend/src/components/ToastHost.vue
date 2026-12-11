<script setup>
import { useUi } from '../stores/ui'
const ui = useUi()
</script>
<template>
  <div class="pointer-events-none fixed bottom-4 right-4 z-[100] flex flex-col gap-2">
    <div v-for="t in ui.toasts" :key="t.id" role="status"
      class="pointer-events-auto max-w-sm rounded-lg px-4 py-2.5 text-[13px] font-semibold text-white shadow-lg"
      :class="t.type === 'error' ? 'bg-ui-danger' : t.type === 'success' ? 'bg-ui-success' : 'bg-gray-800'">{{ t.message }}</div>
  </div>
</template>
