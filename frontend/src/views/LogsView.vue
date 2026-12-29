<script setup>
import { BASE } from '../utils/base'
import { onMounted, reactive, ref, watch } from 'vue'
import { api } from '../api/client'
import { useUi } from '../stores/ui'

const ui = useUi(), data = ref({ files: [], lines: [], total: 0, active: null }), f = reactive({ file: '', level: '', q: '' })
async function load() { try { data.value = await api.get('/logs?' + new URLSearchParams(f)) ; f.file = data.value.active || '' } catch (e) { ui.err(e) } }
watch(() => [f.level, f.file], load); onMounted(load)
const color = (l) => l.includes('[ERROR]') ? 'text-red-600' : l.includes('[WARNING]') ? 'text-amber-600' : l.includes('[DEBUG]') ? 'text-gray-400' : 'text-gray-800'
</script>
<template>
  <div class="mx-auto max-w-6xl">
    <div class="mb-3 flex flex-wrap items-end gap-3">
      <h1 class="mr-2 text-xl font-bold">Server logs</h1>
      <div><label>File</label><select v-model="f.file"><option v-for="x in data.files" :key="x">{{ x }}</option></select></div>
      <div><label>Level</label><select v-model="f.level"><option value="">All</option><option>DEBUG</option><option>INFO</option><option>WARNING</option><option>ERROR</option></select></div>
      <div class="flex-1"><label>Search</label><input v-model="f.q" @keydown.enter="load" placeholder="login, 2fa, mail…" /></div>
      <a v-if="data.active" :href="`${BASE}api/v1/logs/download?file=${data.active}`" class="btn btn-secondary">Download</a>
    </div>
    <div class="card overflow-auto bg-white p-3 font-mono text-[11.5px] leading-relaxed" data-test="log-lines">
      <div v-for="(l, i) in data.lines" :key="i" :class="color(l)" class="whitespace-pre-wrap break-all">{{ l }}</div>
      <p v-if="!data.lines.length" class="text-ui-muted">No log lines.</p>
    </div>
    <p class="hint mt-1">{{ data.total }} matching lines (newest first, first 300 shown)</p>
  </div>
</template>
