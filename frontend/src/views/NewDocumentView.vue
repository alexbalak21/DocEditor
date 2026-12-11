<script setup>
import { onMounted, ref } from 'vue'
import { api } from '../api/client'
import { useUi } from '../stores/ui'

const ui = useUi(), templates = ref([])
onMounted(async () => { try { templates.value = (await api.get('/templates')).templates } catch (e) { ui.err(e) } })
</script>
<template>
  <div class="mx-auto max-w-4xl">
    <h1 class="mb-1 text-xl font-bold">New document</h1>
    <p class="mb-5 text-ui-soft">Choose a template. Each one is a folder in the backend's <code class="rounded bg-white px-1">templates/</code> directory.</p>
    <div class="grid gap-4 sm:grid-cols-2 lg:grid-cols-3">
      <router-link v-for="t in templates" :key="t.id" :to="`/documents/new/${t.id}`" :data-test="`tpl-${t.id}`"
        class="card block border-l-4 p-5 transition hover:-translate-y-0.5 hover:shadow-md" :style="{ borderLeftColor: t.color || '#3771c8' }">
        <div class="text-[15px] font-bold">{{ t.name }}</div>
        <p class="mt-1 text-[13px] text-ui-soft">{{ t.description }}</p>
        <div class="mt-3 flex gap-2 text-[11px] text-ui-muted"><span class="rounded bg-ui-bg px-1.5 py-0.5 font-mono">{{ t.numbering?.prefix }}-…</span><span class="rounded bg-ui-bg px-1.5 py-0.5">v{{ t.version }}</span></div>
      </router-link>
    </div>
  </div>
</template>
