<script setup>
import { onMounted, ref } from 'vue'
import { useRoute } from 'vue-router'
import { api } from '../api/client'

const route = useRoute(), html = ref(''), frame = ref(null), error = ref('')
onMounted(async () => {
  try {
    const d = (await api.get('/documents/' + route.params.id)).document
    html.value = (await api.post('/render', { data: d.data })).html
  } catch (e) { error.value = e.message }
})
function sizeFrame() { const b = frame.value?.contentDocument?.body; if (b) frame.value.style.height = b.scrollHeight + 'px' }
function print() { frame.value?.contentWindow?.print() }
</script>
<template>
  <div class="min-h-full bg-[#ececec] print:bg-white">
    <div class="sticky top-0 z-10 flex items-center gap-2 bg-ui-primary px-4 py-2 text-white print:hidden">
      <router-link :to="`/documents/${route.params.id}`" class="btn btn-ghost btn-sm">← Back to editor</router-link>
      <button class="btn btn-ghost btn-sm" data-test="do-print" @click="print">Print / Save as PDF</button>
    </div>
    <p v-if="error" class="p-6 text-ui-danger">{{ error }}</p>
    <iframe v-else-if="html" ref="frame" :srcdoc="html" sandbox="allow-same-origin allow-modals" class="mx-auto block w-[210mm] max-w-full border-0" @load="sizeFrame" title="Document" />
  </div>
</template>
