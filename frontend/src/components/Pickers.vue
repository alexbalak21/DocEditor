<script setup>
/** Searchable picker for customers or items, with inline "create new" (the PHP app could not do that). */
import { onMounted, ref, watch } from 'vue'
import { useDebounceFn } from '@vueuse/core'
import { api } from '../api/client'
import { useUi } from '../stores/ui'
import ModalBox from './ModalBox.vue'

const props = defineProps({ kind: { type: String, required: true } })   // customer | item
const emit = defineEmits(['pick', 'close'])
const ui = useUi()
const isCust = props.kind === 'customer'
const q = ref(''), rows = ref([]), creating = ref(false), form = ref({})
const blank = () => (isCust ? { name: '', address: '', city: '', contact: '', phone: '', vat: '' } : { reference: '', title: '', unit: '', price: 0, description: '' })

async function load() { try { rows.value = (await api.get(`/${props.kind}s?q=` + encodeURIComponent(q.value)))[`${props.kind}s`] } catch (e) { ui.err(e) } }
watch(q, useDebounceFn(load, 250)); onMounted(load)

async function create() {
  try { const r = await api.post(`/${props.kind}s`, form.value); ui.ok('Saved to your catalogue'); emit('pick', r[props.kind]) } catch (e) { ui.err(e) }
}
</script>
<template>
  <ModalBox :title="isCust ? 'Pick a customer' : 'Pick an item'" @close="emit('close')">
    <template v-if="!creating">
      <input v-model="q" :placeholder="isCust ? 'Search name, city…' : 'Search reference, title…'" aria-label="Search" autofocus class="mb-3" />
      <ul class="divide-y divide-ui-border rounded border border-ui-border">
        <li v-for="r in rows" :key="r.id"><button type="button" class="block w-full px-3 py-2 text-left hover:bg-ui-bg" data-test="pick-row" @click="emit('pick', r)">
          <template v-if="isCust"><b>{{ r.name }}</b><span class="hint ml-2">{{ r.city }}</span></template>
          <template v-else><b>{{ r.title }}</b><span class="hint ml-2 font-mono">{{ r.reference }}</span><span class="hint float-right">{{ r.price }}</span></template>
        </button></li>
        <li v-if="!rows.length" class="px-3 py-6 text-center text-ui-muted">Nothing found.</li>
      </ul>
    </template>
    <form v-else id="pform" @submit.prevent="create">
      <template v-if="isCust">
        <div class="field"><label>Name</label><input v-model="form.name" required autofocus /></div>
        <div class="field"><label>Address</label><input v-model="form.address" /></div>
        <div class="field"><label>City / country</label><input v-model="form.city" /></div>
        <div class="grid grid-cols-2 gap-3"><div class="field"><label>Contact</label><input v-model="form.contact" /></div><div class="field"><label>Phone</label><input v-model="form.phone" /></div></div>
        <div class="field"><label>VAT number</label><input v-model="form.vat" /></div>
      </template>
      <template v-else>
        <div class="grid grid-cols-2 gap-3"><div class="field"><label>Reference</label><input v-model="form.reference" required autofocus /></div><div class="field"><label>Unit</label><input v-model="form.unit" /></div></div>
        <div class="field"><label>Title</label><input v-model="form.title" required /></div>
        <div class="field"><label>Price</label><input v-model="form.price" type="number" step="0.01" min="0" /></div>
        <div class="field"><label>Description</label><textarea v-model="form.description" rows="3" /></div>
      </template>
    </form>
    <template #footer>
      <template v-if="!creating"><button class="btn btn-secondary" data-test="create-new" @click="form = blank(); creating = true">+ Create new {{ kind }}</button></template>
      <template v-else><button class="btn btn-secondary" @click="creating = false">Back</button><button class="btn btn-primary" form="pform" type="submit">Save &amp; use</button></template>
    </template>
  </ModalBox>
</template>
