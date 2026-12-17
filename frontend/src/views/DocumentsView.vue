<script setup>
import { computed, onMounted, reactive, ref, watch } from 'vue'
import { useRoute, useRouter } from 'vue-router'
import { useDebounceFn } from '@vueuse/core'
import { api } from '../api/client'
import { useUi } from '../stores/ui'
import { displayToIso, isoToDisplay, presetRange } from '../utils/dates'
import BulkIO from '../components/BulkIO.vue'

const ui = useUi(), router = useRouter(), route = useRoute()
const KEY = 'doceditor.filters'
const saved = (() => { try { return JSON.parse(sessionStorage.getItem(KEY)) || {} } catch { return {} } })()
const f = reactive({ q: '', type: '', status: '', from: '', to: '', ...saved })   // from/to are dd/mm/yyyy text
const docs = ref([]), loading = ref(true)
const types = ['INVOICE', 'QUOTE', 'PROFORMA', 'CREDIT NOTE', 'DELIVERY NOTE']
const presets = [['month', 'This month'], ['last-month', 'Last month'], ['year', 'This year']]
const hasFilter = computed(() => !!(f.q || f.type || f.status || f.from || f.to))
const typeClass = (t) => ({ INVOICE: 'type-invoice', QUOTE: 'type-quote', 'CREDIT NOTE': 'type-credit', 'DELIVERY NOTE': 'type-delivery', PROFORMA: 'type-proforma' }[t] || 'type-other')
const fmtUpdated = (s) => { const m = /^(\d{4})-(\d{2})-(\d{2})[ T](\d{2}):(\d{2})/.exec(s || ''); return m ? `${m[3]}/${m[2]}/${m[1]} ${m[4]}:${m[5]}` : isoToDisplay(s) }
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
onMounted(() => { load(); if (route.query.new) { ui.chooserOpen = true; router.replace('/documents') } })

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
  <div class="history-layout">
    <div class="history-topbar">
      <h1>Documents</h1>
      <div style="display:flex;gap:8px"><BulkIO entity="documents" @imported="load" /><button class="btn btn-primary btn-sm" data-test="new-doc" @click="ui.chooserOpen = true"><i class="fa-solid fa-plus" /> New Document</button></div>
    </div>

    <div class="filter-bar">
      <input id="q" v-model="f.q" type="search" class="f-search" placeholder="Search number or client…" autocomplete="off" aria-label="Search" />
      <select id="type" v-model="f.type" aria-label="Type"><option value="">All types</option><option v-for="t in types" :key="t">{{ t }}</option></select>
      <select id="status" v-model="f.status" aria-label="Status"><option value="">All statuses</option><option value="draft">Draft</option><option value="final">Final</option><option value="paid">Paid</option></select>
      <span class="f-dates">
        <label>Date from <input id="from" v-model="f.from" class="f-date" :class="{ bad: f.from && !fromIso }" placeholder="dd/mm/yyyy" inputmode="numeric" maxlength="10" autocomplete="off" /></label>
        <label>to <input id="to" v-model="f.to" class="f-date" :class="{ bad: f.to && !toIso }" placeholder="dd/mm/yyyy" inputmode="numeric" maxlength="10" autocomplete="off" /></label>
      </span>
      <span class="f-presets"><button v-for="[k, l] in presets" :key="k" type="button" @click="preset(k)">{{ l }}</button></span>
      <button type="button" class="f-clear" title="Reset all filters" @click="reset">✕ Clear</button>
      <span class="f-count">{{ docs.length }} document{{ docs.length === 1 ? '' : 's' }}</span>
    </div>
    <p v-if="badDate" class="mb-2 text-xs text-ui-danger">Use the format dd/mm/yyyy.</p>

    <div v-if="!loading && !docs.length" class="empty-state">
      <template v-if="hasFilter"><div class="empty-icon">🔍</div><h2>No document matches</h2><p>Try other filters, or press “Clear”.</p></template>
      <template v-else><div class="empty-icon">📄</div><h2>No documents yet</h2><p>Create your first invoice or quote above.</p></template>
    </div>
    <table v-else class="doc-table">
      <thead><tr><th>Type</th><th>Number</th><th>Client</th><th>Date</th><th>Status</th><th>Updated</th><th style="text-align:right">Actions</th></tr></thead>
      <tbody>
        <tr v-for="d in docs" :key="d.id" :data-test="`row-${d.id}`">
          <td><span class="type-badge" :class="typeClass(d.type)">{{ d.type }}</span></td>
          <td style="font-weight:600"><router-link :to="`/documents/${d.id}`">{{ d.number || `(no number #${d.id})` }}</router-link></td>
          <td>{{ d.customer || '—' }}</td>
          <td class="whitespace-nowrap">{{ isoToDisplay(d.date) }}</td>
          <td><span class="badge" :class="`badge-${d.status}`">{{ d.status }}</span></td>
          <td style="color:#9098a8;font-size:12px" class="whitespace-nowrap">{{ fmtUpdated(d.updated_at) }}</td>
          <td><div class="action-btns">
            <router-link :to="`/documents/${d.id}`" class="btn btn-secondary btn-sm">Edit</router-link>
            <router-link :to="`/documents/${d.id}/print`" target="_blank" class="btn btn-secondary btn-sm">Print</router-link>
            <button class="btn btn-secondary btn-sm" @click="duplicate(d)">Copy</button>
            <button v-if="d.type === 'QUOTE'" class="btn btn-primary btn-sm" title="Create an invoice from this quote" data-test="convert" @click="convert(d)">→ Invoice</button>
            <button class="btn btn-danger btn-sm" @click="remove(d)">Del</button>
          </div></td>
        </tr>
      </tbody>
    </table>
  </div>
</template>
