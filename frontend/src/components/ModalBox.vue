<script setup>
defineProps({ title: String, width: { type: String, default: 'max-w-lg' } })
const emit = defineEmits(['close'])
</script>
<template>
  <div class="fixed inset-0 z-[60] flex items-center justify-center bg-black/50 p-4" @mousedown.self="emit('close')" @keydown.esc="emit('close')">
    <div class="card flex max-h-[90vh] w-full flex-col" :class="width" role="dialog" aria-modal="true">
      <div class="flex items-center justify-between border-b border-ui-border px-5 py-3">
        <h3 class="text-[15px] font-bold">{{ title }}</h3>
        <button class="text-xl leading-none text-ui-muted hover:text-ui-text" aria-label="Close" @click="emit('close')">&times;</button>
      </div>
      <div class="min-h-0 flex-1 overflow-auto p-5"><slot /></div>
      <div v-if="$slots.footer" class="flex justify-end gap-2 border-t border-ui-border px-5 py-3"><slot name="footer" /></div>
    </div>
  </div>
</template>
