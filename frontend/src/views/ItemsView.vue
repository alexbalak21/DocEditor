<script setup>
import { onMounted, ref, watch } from 'vue'
import { useDebounceFn } from '@vueuse/core'
import { api } from '../api/client'
import { useUi } from '../stores/ui'
import { fmt } from '../utils/money'
import ModalBox from '../components/ModalBox.vue'
import BulkIO from '../components/BulkIO.vue'

const ui = useUi()
const rows = ref([]), q = ref(''), edit = ref(null), loading = ref(true)
const blank = () => ({ reference: '', title: '', unit: '', price: 0, description: '' })

async function load() { try { rows.value = (await api.get('/items?q=' + encodeURIComponent(q.value))).items } catch (e) { ui.err(e) } loading.value = false }
watch(q, useDebounceFn(load, 250))
onMounted(load)

async function save() {
  try {
    edit.value.id ? await api.put('/items/' + edit.value.id, edit.value) : await api.post('/items', edit.value)
    edit.value = null; ui.ok('Item saved'); load()
  } catch (e) { ui.err(e) }
}
async function remove(i) {
  if (!(await ui.confirm({ title: 'Delete item', message: `Delete “${i.title}”?`, okLabel: 'Delete', danger: true }))) return
  try { await api.del('/items/' + i.id); ui.ok('Deleted'); load() } catch (e) { ui.err(e) }
}
</script>

<template>
  <div class="mx-auto max-w-5xl">
    <div class="mb-4 flex flex-wrap items-center gap-3">
      <h1 class="text-xl font-bold">Items catalogue</h1>
      <input v-model="q" class="!w-64" placeholder="Search reference, title…" aria-label="Search items" />
      <div class="ml-auto flex gap-2"><BulkIO entity="items" :batch="500" @imported="load" /><button class="btn btn-primary" data-test="new" @click="edit = blank()">+ New item</button></div>
    </div>
    <div class="card overflow-hidden">
      <table class="w-full text-[13px]">
        <thead><tr><th class="th">Reference</th><th class="th">Title</th><th class="th">Unit</th><th class="th text-right">Price</th><th class="th w-28" /></tr></thead>
        <tbody>
          <tr v-for="i in rows" :key="i.id" class="hover:bg-ui-bg/60">
            <td class="td font-mono text-xs">{{ i.reference }}</td>
            <td class="td"><b>{{ i.title }}</b><div v-if="i.description" class="hint line-clamp-1">{{ i.description }}</div></td>
            <td class="td">{{ i.unit }}</td><td class="td text-right">{{ fmt(i.price) }}</td>
            <td class="td text-right"><button class="btn btn-secondary btn-sm" @click="edit = { ...i }">Edit</button> <button class="btn btn-secondary btn-sm text-ui-danger" @click="remove(i)">Delete</button></td>
          </tr>
          <tr v-if="!loading && !rows.length"><td colspan="5" class="td py-8 text-center text-ui-muted">No items yet.</td></tr>
        </tbody>
      </table>
    </div>
    <ModalBox v-if="edit" :title="edit.id ? 'Edit item' : 'New item'" @close="edit = null">
      <form id="iform" @submit.prevent="save">
        <div class="field"><label for="i-ref">Reference</label><input id="i-ref" v-model="edit.reference" required /></div>
        <div class="field"><label for="i-title">Title</label><input id="i-title" v-model="edit.title" required /></div>
        <div class="grid grid-cols-2 gap-3"><div class="field"><label for="i-unit">Unit</label><input id="i-unit" v-model="edit.unit" /></div><div class="field"><label for="i-price">Price</label><input id="i-price" v-model="edit.price" type="number" step="0.01" min="0" /></div></div>
        <div class="field"><label for="i-desc">Description</label><textarea id="i-desc" v-model="edit.description" rows="3" /></div>
      </form>
      <template #footer><button class="btn btn-secondary" @click="edit = null">Cancel</button><button class="btn btn-primary" form="iform" type="submit">Save</button></template>
    </ModalBox>
  </div>
</template>
