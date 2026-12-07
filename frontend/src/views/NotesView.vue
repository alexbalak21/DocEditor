<script setup>
import { onMounted, ref } from 'vue'
import { api } from '../api/client'
import { useUi } from '../stores/ui'

const ui = useUi(), notes = ref([]), f = ref({ title: '', url: '', body: '' }), images = ref([])
const load = async () => { try { notes.value = (await api.get('/notes')).notes } catch (e) { ui.err(e) } }
onMounted(load)

function addFile(file) {
  if (!file || !file.type.startsWith('image/')) return
  if (images.value.length >= 10) return ui.err(new Error('Max 10 images'))
  if (file.size > 5 * 1024 * 1024) return ui.err(new Error('Image larger than 5 MB'))
  const r = new FileReader(); r.onload = () => images.value.push(r.result); r.readAsDataURL(file)
}
const onPaste = (e) => [...(e.clipboardData?.files || [])].forEach(addFile)
async function save() {
  try { await api.post('/notes', { ...f.value, images: images.value }); f.value = { title: '', url: '', body: '' }; images.value = []; ui.ok('Note saved'); load() } catch (e) { ui.err(e) }
}
async function remove(n) { if (await ui.confirm({ title: 'Delete note', message: 'Delete this note?', okLabel: 'Delete', danger: true })) { await api.del('/notes/' + n.id); load() } }
</script>
<template>
  <div class="mx-auto max-w-3xl">
    <h1 class="mb-4 text-xl font-bold">Notes</h1>
    <form class="card mb-5 p-4" @submit.prevent="save" @paste="onPaste">
      <div class="grid gap-3 sm:grid-cols-2"><div class="field"><label>Title</label><input v-model="f.title" /></div><div class="field"><label>Page / URL</label><input v-model="f.url" /></div></div>
      <div class="field"><label>Note <span class="font-normal">(paste screenshots here, max 10 × 5 MB)</span></label><textarea v-model="f.body" rows="4" /></div>
      <div v-if="images.length" class="mb-3 flex flex-wrap gap-2"><div v-for="(im, i) in images" :key="i" class="relative"><img :src="im" class="h-20 rounded border border-ui-border" /><button type="button" class="absolute -right-1 -top-1 h-5 w-5 rounded-full bg-ui-danger text-xs text-white" @click="images.splice(i, 1)">×</button></div></div>
      <div class="flex gap-2"><input type="file" accept="image/*" multiple class="!w-auto" @change="[...$event.target.files].forEach(addFile); $event.target.value = ''" /><button class="btn btn-primary ml-auto">Save note</button></div>
    </form>
    <div v-for="n in notes" :key="n.id" class="card mb-3 p-4">
      <div class="flex items-start gap-2"><div class="min-w-0 flex-1"><b>{{ n.title || '(untitled)' }}</b><div class="hint">{{ n.created_at }} · {{ n.user_name || n.user_email }} <span v-if="n.url">· {{ n.url }}</span></div></div><button class="btn btn-secondary btn-sm text-ui-danger" @click="remove(n)">Delete</button></div>
      <p class="mt-2 whitespace-pre-wrap">{{ n.body }}</p>
      <div v-if="n.images.length" class="mt-2 flex flex-wrap gap-2"><a v-for="(im, i) in n.images" :key="i" :href="im" target="_blank"><img :src="im" class="h-24 rounded border border-ui-border" /></a></div>
    </div>
  </div>
</template>
