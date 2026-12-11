<script setup>
import { ref } from 'vue'
const props = defineProps({ label: String, open: Boolean })
const isOpen = ref(props.open)
</script>
<template>
  <section class="border-b border-ui-border">
    <button type="button" class="flex w-full items-center justify-between bg-ui-bg px-4 py-2.5 text-left text-[12.5px] font-bold uppercase tracking-wide text-ui-soft hover:bg-gray-200/60" :aria-expanded="isOpen" @click="isOpen = !isOpen">
      <span>{{ label }}</span>
      <span class="flex items-center gap-3"><slot name="actions" /><span class="transition" :class="isOpen && 'rotate-180'">▾</span></span>
    </button>
    <div v-show="isOpen" class="px-4 py-3"><slot /></div>
  </section>
</template>
