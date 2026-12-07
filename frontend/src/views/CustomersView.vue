<script setup>
import { onMounted, ref, watch } from 'vue'
import { useDebounceFn } from '@vueuse/core'
import { api } from '../api/client'
import { useUi } from '../stores/ui'
import ModalBox from '../components/ModalBox.vue'
import BulkIO from '../components/BulkIO.vue'

const ui = useUi()
const rows = ref([]), q = ref(''), edit = ref(null), loading = ref(true)
const blank = () => ({ name: '', address: '', city: '', contact: '', phone: '', vat: '' })
const fields = [['name', 'Company / name'], ['address', 'Address'], ['city', 'City / country'], ['contact', 'Contact'], ['phone', 'Phone'], ['vat', 'VAT number']]

async function load() { try { rows.value = (await api.get('/customers?q=' + encodeURIComponent(q.value))).customers } catch (e) { ui.err(e) } loading.value = false }
watch(q, useDebounceFn(load, 250))
onMounted(load)

async function save() {
  try {
    edit.value.id ? await api.put('/customers/' + edit.value.id, edit.value) : await api.post('/customers', edit.value)
    edit.value = null; ui.ok('Customer saved'); load()
  } catch (e) { ui.err(e) }
}
async function remove(c) {
  if (!(await ui.confirm({ title: 'Delete customer', message: `Delete “${c.name}”? Existing documents are not changed.`, okLabel: 'Delete', danger: true }))) return
  try { await api.del('/customers/' + c.id); ui.ok('Deleted'); load() } catch (e) { ui.err(e) }
}
</script>

<template>
  <div class="mx-auto max-w-5xl">
    <div class="mb-4 flex flex-wrap items-center gap-3">
      <h1 class="text-xl font-bold">Customers</h1>
      <input v-model="q" class="!w-64" placeholder="Search name, city, contact…" aria-label="Search customers" />
      <div class="ml-auto flex gap-2"><BulkIO entity="customers" :batch="500" @imported="load" /><button class="btn btn-primary" data-test="new" @click="edit = blank()">+ New customer</button></div>
    </div>
    <div class="card overflow-hidden">
      <table class="w-full text-[13px]">
        <thead><tr><th class="th">Name</th><th class="th">City</th><th class="th">Contact</th><th class="th">Phone</th><th class="th">VAT</th><th class="th w-28" /></tr></thead>
        <tbody>
          <tr v-for="c in rows" :key="c.id" class="hover:bg-ui-bg/60">
            <td class="td font-semibold">{{ c.name }}</td><td class="td">{{ c.city }}</td><td class="td">{{ c.contact }}</td><td class="td">{{ c.phone }}</td><td class="td">{{ c.vat }}</td>
            <td class="td text-right"><button class="btn btn-secondary btn-sm" @click="edit = { ...c }">Edit</button> <button class="btn btn-secondary btn-sm text-ui-danger" @click="remove(c)">Delete</button></td>
          </tr>
          <tr v-if="!loading && !rows.length"><td colspan="6" class="td py-8 text-center text-ui-muted">No customers yet — they are also added automatically when you save a document.</td></tr>
        </tbody>
      </table>
    </div>
    <ModalBox v-if="edit" :title="edit.id ? 'Edit customer' : 'New customer'" @close="edit = null">
      <form id="cform" @submit.prevent="save"><div v-for="[k, l] in fields" :key="k" class="field"><label :for="'c-' + k">{{ l }}</label><input :id="'c-' + k" v-model="edit[k]" :required="k === 'name'" /></div></form>
      <template #footer><button class="btn btn-secondary" @click="edit = null">Cancel</button><button class="btn btn-primary" form="cform" type="submit">Save</button></template>
    </ModalBox>
  </div>
</template>
