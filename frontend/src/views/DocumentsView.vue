<script setup>
import { computed, onMounted, reactive, ref, watch } from 'vue'
import { useRouter } from 'vue-router'
import { useDebounceFn } from '@vueuse/core'
import { api } from '../api/client'
import { useUi } from '../stores/ui'
import { displayToIso, isoToDisplay, presetRange } from '../utils/dates'
import BulkIO from '../components/BulkIO.vue'

const ui = useUi(), router = useRouter()
const KEY = 'doceditor.filters'
const saved = (() => { try { return JSON.parse(sessionStorage.getItem(KEY)) || {} } catch { return {} } })()
const f = reactive({ q: '', type: '', status: '', from: '', to: '', ...saved })   // from/to are dd/mm/yyyy text
const docs = ref([]), loading = ref(true)
const types = ['INVOICE', 'QUOTE', 'PROFORMA', 'CREDIT NOTE', 'DELIVERY NOTE']
const presets = [['today', 'Today'], ['month', 'This month'], ['last-month', 'Last month'], ['quarter', 'This quarter'], ['year', 'This year'], ['all', 'All']]
const fromIso = computed(() => displayToIso(f.from)), toIso = computed(() => displayToIso(f.to))
const badDate = computed(() => (f.from && !fromIso.value) || (f.to && !toIso.value))

async function load() {
  try { sessionStorage.setItem(KEY, JSON.stringify(f)) } catch { /* private mode */ }
  if (badDate.value) return
  const p = new URLSearchParams({ q: f.q, type: f.type, status: f.status, date_from: fromIso.value, date_to: toIso.value })
  try { docs.value = (await api.get('/documents?' + p)).documents } catch (e) { ui.err(e) }
  loading.value = false
}
watch(() => [f.type, f.status, f.from, f.to], load)
watch(() => f.q, useDebounceFn(load, 250))
onMounted(load)

function preset(name) { const [a, b] = presetRange(name); f.from = isoToDisplay(a); f.to = isoToDisplay(b) }
function reset() { Object.assign(f, { q: '', type: '', status: '', from: '', to: '' }) }

async function duplicate(d) { try { const r = await api.post(`/documents/${d.id}/duplicate`); ui.ok('Copied'); router.push(`/documents/${r.id}`) } catch (e) { ui.err(e) } }
async function remove(d) {
  if (!(await ui.confirm({ title: 'Delete document', message: `Delete ${d.type} ${d.number || '#' + d.id}? This cannot be undone.`, okLabel: 'Delete', danger: true }))) return
  try { await api.del('/documents/' + d.id); ui.ok('Deleted'); load() } catch (e) { ui.err(e) }
}
async function convert(d, force = false) {
  try { const r = await api.post(`/documents/${d.id}/convert`, { force }); ui.ok(`Invoice ${r.number} created`); router.push(`/documents/${r.id}`) }
  catch (e) {
    if (e.code === 'already_converted' && await ui.confirm({ title: 'Already converted', message: `This quote was already converted (${e.body.invoices.join(', ')}).\n\nCreate another invoice anyway?`, okLabel: 'Create another' })) return convert(d, true)
    if (e.code !== 'already_converted') ui.err(e)
  }
}
</script>

<template>
  <div class="mx-auto max-w-6xl">
    <div class="mb-4 flex flex-wrap items-center gap-3">
      <h1 class="text-xl font-bold">Documents</h1>
      <div class="ml-auto flex flex-wrap gap-2"><BulkIO entity="documents" @imported="load" /><router-link to="/documents/new" class="btn btn-primary" data-test="new-doc">+ New document</router-link></div>
    </div>

    <div class="card mb-4 p-3">
      <div class="grid gap-3 sm:grid-cols-2 lg:grid-cols-5">
        <div class="lg:col-span-2"><label for="q">Search number / customer</label><input id="q" v-model="f.q" placeholder="INV-2026… or customer" /></div>
        <div><label for="type">Type</label><select id="type" v-model="f.type"><option value="">All types</option><option v-for="t in types" :key="t">{{ t }}</option></select></div>
        <div><label for="status">Status</label><select id="status" v-model="f.status"><option value="">All statuses</option><option>draft</option><option>final</option><option>paid</option></select></div>
        <div class="flex gap-2">
          <div><label for="from">From</label><input id="from" v-model="f.from" placeholder="dd/mm/yyyy" :class="f.from && !fromIso && 'border-ui-danger'" inputmode="numeric" /></div>
          <div><label for="to">To</label><input id="to" v-model="f.to" placeholder="dd/mm/yyyy" :class="f.to && !toIso && 'border-ui-danger'" inputmode="numeric" /></div>
        </div>
      </div>
      <div class="mt-2 flex flex-wrap items-center gap-1.5">
        <button v-for="[k, l] in presets" :key="k" class="btn btn-secondary btn-sm" @click="preset(k)">{{ l }}</button>
        <button class="btn btn-secondary btn-sm ml-auto" @click="reset">Reset filters</button>
      </div>
      <p v-if="badDate" class="mt-1 text-xs text-ui-danger">Use the format dd/mm/yyyy.</p>
    </div>

    <div class="card overflow-x-auto">
      <table class="w-full text-[13px]">
        <thead><tr><th class="th">Type</th><th class="th">Number</th><th class="th">Customer</th><th class="th">Date</th><th class="th">Status</th><th class="th w-64" /></tr></thead>
        <tbody>
          <tr v-for="d in docs" :key="d.id" class="hover:bg-ui-bg/60" :data-test="`row-${d.id}`">
            <td class="td text-xs font-semibold text-ui-soft">{{ d.type }}</td>
            <td class="td"><router-link :to="`/documents/${d.id}`" class="font-semibold text-ui-primary hover:underline">{{ d.number || `(no number #${d.id})` }}</router-link></td>
            <td class="td">{{ d.customer }}</td>
            <td class="td whitespace-nowrap">{{ isoToDisplay(d.date) }}</td>
            <td class="td"><span class="badge" :class="`badge-${d.status}`">{{ d.status }}</span></td>
            <td class="td whitespace-nowrap text-right">
              <router-link :to="`/documents/${d.id}`" class="btn btn-secondary btn-sm">Open</router-link>
              <button class="btn btn-secondary btn-sm" @click="duplicate(d)">Copy</button>
              <button v-if="d.type === 'QUOTE'" class="btn btn-secondary btn-sm" data-test="convert" @click="convert(d)">→ Invoice</button>
              <button class="btn btn-secondary btn-sm text-ui-danger" @click="remove(d)">Delete</button>
            </td>
          </tr>
          <tr v-if="!loading && !docs.length"><td colspan="6" class="td py-10 text-center text-ui-muted">No documents match.</td></tr>
        </tbody>
      </table>
    </div>
    <p class="hint mt-2">{{ docs.length }} document{{ docs.length === 1 ? '' : 's' }}</p>
  </div>
</template>
