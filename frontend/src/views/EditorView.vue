<script setup>
import { BASE } from '../utils/base'
import UserMenu from '../components/UserMenu.vue'
import { computed, onBeforeUnmount, onMounted, reactive, ref, watch } from 'vue'
import { onBeforeRouteLeave, useRoute, useRouter } from 'vue-router'
import { useDebounceFn } from '@vueuse/core'
import { api, download } from '../api/client'
import { useAuth } from '../stores/auth'
import { useUi } from '../stores/ui'
import { buildModelJson, mergeOntoDefaults, parseJsonLoose, unwrapModelJson } from '../utils/json'
import DynamicForm from '../components/form/DynamicForm.vue'
import Pickers from '../components/Pickers.vue'
import ModalBox from '../components/ModalBox.vue'

const route = useRoute(), router = useRouter(), ui = useUi(), auth = useAuth()
const AUTOSAVE_MS = 8000

const doc = reactive({ items: [], issuer: {}, customer: {}, bank: {} })
const template = ref(null), defaultsOf = ref({})
const docId = ref(null), status = ref('draft'), loading = ref(true), loadError = ref('')
const snapshot = ref(''), saving = ref(false), savedAt = ref(null)
const picker = ref(null), pasteOpen = ref(false), pasteText = ref(''), pasteErr = ref(''), emailOpen = ref(false)
const email = reactive({ to: '', subject: '', message: '', busy: false })
const previewHtml = ref(''), previewStale = ref(false), frame = ref(null), fileEl = ref(null)

const cur = () => JSON.stringify([doc, status.value])
const dirty = computed(() => !loading.value && snapshot.value !== cur())
const sectionTitle = computed(() => `${doc.type || ''} ${doc.number || ''}`.trim() || 'New document')

function replaceDoc(data) {
  for (const k of Object.keys(doc)) delete doc[k]
  Object.assign(doc, data)
}

async function applyTemplate(slug) {
  const r = await api.get('/templates/' + encodeURIComponent(slug))
  template.value = r.template; defaultsOf.value = r.defaults
  return r
}

async function init() {
  loading.value = true; loadError.value = ''
  try {
    if (route.params.id) {
      const d = (await api.get('/documents/' + route.params.id)).document
      docId.value = d.id; status.value = d.status
      const r = await applyTemplate(d.template_id || 'invoice')
      replaceDoc(mergeOntoDefaults(r.defaults, d.data))
      Object.assign(doc, { type: d.data.type || d.type })
    } else {
      const r = await applyTemplate(route.params.template)
      replaceDoc(r.defaults)
    }
    snapshot.value = cur()
  } catch (e) { loadError.value = e.message } finally { loading.value = false }
  refreshPreview()
}

// ── preview: server-rendered HTML in a sandboxed iframe, debounced, stale requests cancelled ──
let ctl = null
const refreshPreview = useDebounceFn(async () => {
  ctl?.abort(); ctl = new AbortController(); previewStale.value = true
  try { previewHtml.value = (await api.post('/render', { data: { ...doc } }, { signal: ctl.signal })).html; previewStale.value = false }
  catch (e) { if (e.name !== 'AbortError') previewStale.value = true }
}, 300)
// A4 is 794 px wide: scale the page down to fit a narrow preview pane (never up) instead of scrolling sideways
const panel = ref(null), scale = ref(1), frameH = ref(1123)
const PAGE_W = 794
function fit() { const w = panel.value?.clientWidth; if (w) scale.value = Math.min(1, (w - 32) / PAGE_W) }
let ro
onMounted(() => { fit(); if (window.ResizeObserver && panel.value) { ro = new ResizeObserver(fit); ro.observe(panel.value) } })
onBeforeUnmount(() => ro?.disconnect())
function sizeFrame() { const b = frame.value?.contentDocument?.documentElement; if (b) frameH.value = Math.max(b.scrollHeight, 1123) }

// ── autosave (8 s after the last change) ──
let timer = null
watch(doc, () => { if (loading.value) return; refreshPreview(); schedule() }, { deep: true })
watch(status, () => { if (!loading.value) schedule() })
function schedule() { clearTimeout(timer); timer = setTimeout(() => save({ silent: true }), AUTOSAVE_MS) }
onBeforeUnmount(() => { clearTimeout(timer); ctl?.abort(); window.removeEventListener('beforeunload', beforeUnload) })

async function save({ silent = false } = {}) {
  clearTimeout(timer)
  if (saving.value) return false
  if (!dirty.value && docId.value) return true
  saving.value = true
  const sent = cur()
  try {
    const payload = { data: { ...doc, template_id: template.value.id }, status: status.value }
    if (docId.value) await api.put('/documents/' + docId.value, payload)
    else {
      const r = await api.post('/documents', payload)
      docId.value = r.id
      window.history.replaceState(window.history.state, '', `/documents/${r.id}`)   // no remount while typing
    }
    snapshot.value = sent; savedAt.value = new Date()
    if (!silent) ui.ok('Saved')
    if (cur() !== sent) schedule()
    return true
  } catch (e) { ui.err(new Error('Save failed: ' + e.message)); return false } finally { saving.value = false }
}
const beforeUnload = (e) => { if (dirty.value) { e.preventDefault(); e.returnValue = '' } }
window.addEventListener('beforeunload', beforeUnload)
onBeforeRouteLeave(async () => {
  if (!dirty.value) return true
  return ui.confirm({ title: 'Unsaved changes', message: 'Leave without saving your latest changes?', okLabel: 'Leave' })
})

const autosaveLabel = computed(() => saving.value ? 'Saving…' : dirty.value ? 'Unsaved changes…' : savedAt.value ? 'Saved ' + savedAt.value.toLocaleTimeString() : docId.value ? 'All changes saved' : 'Not saved yet')

// ── form events ──
async function generateNumber() {
  try { doc.number = (await api.post('/numbers/next', { type: doc.type })).number } catch (e) { ui.err(e) }
}
async function onTypeChange(type) {
  const old = defaultsOf.value
  try {
    const r = await applyTemplate(type.toLowerCase().replace(/ /g, '-'))
    for (const k of ['balance_label', 'vat_mention', 'terms']) if (doc[k] === old[k]) doc[k] = r.defaults[k]
    doc.template_id = r.template.id
    if (!r.template.statuses.includes(status.value)) status.value = 'draft'
  } catch { /* custom type: keep the current template */ }
}
function pick(kind, r) {
  if (kind === 'customer') Object.assign(doc.customer, { name: r.name, address: r.address, city: r.city, contact: r.contact, phone: r.phone, vat: r.vat })
  else doc.items.push({ name: r.title, description: r.description, reference: r.reference, unit_price: r.price, qty: 1, is_free: false })
  picker.value = null
}

// ── JSON in / out ──
const fileBase = () => [doc.type, doc.number].filter(Boolean).join('_').replace(/\s+/g, '-') || 'document'
const exportJson = () => { download(fileBase() + '.json', { ...doc, issuer: { ...doc.issuer, logo_base64: '' } }); ui.ok('Exported ' + fileBase() + '.json') }
const modelJson = () => { download((doc.type || 'INVOICE').replace(/\s+/g, '-') + '_model.json', buildModelJson(doc)); ui.ok('Model JSON downloaded') }
function importText(text) {
  const d = unwrapModelJson(parseJsonLoose(text))
  if (!d || typeof d !== 'object' || Array.isArray(d)) throw new Error('expected a JSON object describing one document')
  const type = String(d.type || doc.type).toUpperCase()
  replaceDoc(mergeOntoDefaults({ ...defaultsOf.value, ...doc }, { ...d, type }))
  if (type !== defaultsOf.value.type) applyTemplate(type.toLowerCase().replace(/ /g, '-')).catch(() => {})
}
async function onFile(ev) {
  const f = ev.target.files[0]; ev.target.value = ''
  if (!f) return
  try { importText(await f.text()); ui.ok('JSON imported') } catch (e) { ui.err(new Error('Import failed: ' + e.message)) }
}
function loadPasted() { try { importText(pasteText.value); pasteText.value = ''; pasteOpen.value = false; ui.ok('JSON loaded into the editor') } catch (e) { pasteErr.value = 'Could not load: ' + e.message } }

// ── actions ──
async function print() { if (await save({ silent: true })) router.push(`/documents/${docId.value}/print`) }
async function pdf() { if (await save({ silent: true })) window.open(`${BASE}api/v1/documents/${docId.value}/pdf`, '_blank') }
async function sendEmail() {
  if (!(await save({ silent: true }))) return
  email.busy = true
  try { await api.post(`/documents/${docId.value}/email`, { to: email.to, subject: email.subject, message: email.message }); ui.ok('Email sent'); emailOpen.value = false }
  catch (e) { ui.err(e) } finally { email.busy = false }
}
function openEmail() { email.subject = `${doc.type} ${doc.number}`.trim(); emailOpen.value = true }
async function convert(force = false) {
  if (!(await save({ silent: true }))) return
  try { const r = await api.post(`/documents/${docId.value}/convert`, { force }); ui.ok(`Invoice ${r.number} created`); snapshot.value = cur(); router.push(`/documents/${r.id}`) }
  catch (e) {
    if (e.code === 'already_converted') { if (await ui.confirm({ title: 'Already converted', message: `This quote was already converted (${e.body.invoices.join(', ')}).\n\nCreate another invoice anyway?`, okLabel: 'Create another' })) return convert(true) }
    else ui.err(e)
  }
}

onMounted(init)
watch(() => route.params.id, (n, o) => { if (n && n !== o && Number(n) !== docId.value) init() })
</script>

<template>
  <div class="flex h-full flex-col">
    <header class="topbar">
      <router-link to="/documents" class="topbar-brand">
        <svg width="20" height="20" viewBox="0 0 20 20" fill="none"><rect x="3" y="2" width="14" height="16" rx="2" fill="rgba(255,255,255,0.25)" stroke="white" stroke-width="1.5"/><line x1="6" y1="7" x2="14" y2="7" stroke="white" stroke-width="1.2"/><line x1="6" y1="10" x2="14" y2="10" stroke="white" stroke-width="1.2"/><line x1="6" y1="13" x2="11" y2="13" stroke="white" stroke-width="1.2"/></svg>
        DocEditor
      </router-link>
      <span class="topbar-doc-type" data-test="title">{{ sectionTitle }}</span>
      <select v-if="template" v-model="status" class="topbar-select" aria-label="Status" data-test="status">
        <option v-for="s in template.statuses" :key="s" :value="s">{{ s }}</option>
      </select>
      <nav class="topbar-nav compact" style="margin-left:12px">
        <router-link to="/documents" data-test="back"><i class="fa-solid fa-arrow-left" /> <span>History</span></router-link>
        <router-link to="/customers"><i class="fa-solid fa-users" /> <span>Customers</span></router-link>
        <router-link to="/items"><i class="fa-solid fa-boxes-stacked" /> <span>Items</span></router-link>
      </nav>
      <div class="topbar-actions">
        <button v-if="doc.type === 'QUOTE'" class="btn btn-ghost btn-sm" data-test="convert" title="Create an invoice from this quote (customer, items and PO are copied)" @click="convert(false)"><i class="fa-solid fa-file-invoice-dollar" /> <span>Convert to Invoice</span></button>
        <button class="btn btn-ghost btn-sm" title="Download annotated JSON template for AI" @click="modelJson"><i class="fa-solid fa-cube" /> <span>Model JSON</span></button>
        <button class="btn btn-ghost btn-sm" title="Download current document as JSON" @click="exportJson"><i class="fa-solid fa-download" /> <span>Export JSON</span></button>
        <button class="btn btn-ghost btn-sm" title="Import JSON into editor" @click="fileEl.click()"><i class="fa-solid fa-upload" /> <span>Import JSON</span></button>
        <input ref="fileEl" type="file" accept=".json,application/json" class="hidden" data-test="import-file" @change="onFile" />
        <button class="btn btn-ghost btn-sm" data-test="paste-btn" title="Paste JSON text generated by an AI" @click="pasteOpen = true; pasteErr = ''"><i class="fa-solid fa-paste" /> <span>Paste JSON</span></button>
        <button class="btn btn-ghost btn-sm" data-test="print" @click="print"><i class="fa-solid fa-print" /> <span>Print</span></button>
        <button v-if="auth.capabilities.pdf" class="btn btn-ghost btn-sm" @click="pdf"><i class="fa-solid fa-file-pdf" /> <span>PDF</span></button>
        <button v-if="auth.capabilities.pdf" class="btn btn-ghost btn-sm" data-test="email-btn" @click="openEmail"><i class="fa-solid fa-envelope" /> <span>Email PDF</span></button>
        <button class="btn btn-primary btn-sm" data-test="save" :disabled="saving" @click="save()"><i class="fa-solid fa-floppy-disk" /> <span>{{ saving ? 'Saving…' : 'Save' }}</span></button>
      </div>
      <UserMenu compact />
    </header>

    <p v-if="loadError" class="m-6 rounded bg-red-50 p-4 text-ui-danger">{{ loadError }}</p>
    <div v-else class="flex min-h-0 flex-1 flex-col lg:flex-row">
      <aside class="flex min-h-0 w-full flex-col border-r border-ui-border bg-white lg:w-[560px] lg:shrink-0" data-test="form-panel">
        <div class="min-h-0 flex-1 overflow-y-auto">
          <DynamicForm v-if="template" :doc="doc" :template="template" @generate-number="generateNumber" @pick-customer="picker = 'customer'" @pick-item="picker = 'item'" @type-change="onTypeChange" />
        </div>
        <div class="flex items-center gap-2 border-t border-ui-border bg-ui-bg px-4 py-1.5 text-xs text-ui-soft" data-test="autosave">
          <span class="h-2 w-2 rounded-full" :class="saving ? 'bg-ui-warning' : dirty ? 'bg-ui-warning' : 'bg-ui-success'" />{{ autosaveLabel }}
        </div>
      </aside>
      <main ref="panel" class="relative min-h-[60vh] min-w-0 flex-1 overflow-auto bg-[#ececec] p-4" data-test="preview-panel">
        <div v-if="previewStale" class="absolute right-4 top-2 rounded bg-white/90 px-2 py-0.5 text-xs text-ui-soft shadow">Updating…</div>
        <div v-if="previewHtml" class="mx-auto" :style="{ width: PAGE_W * scale + 'px', height: frameH * scale + 'px' }">
          <iframe ref="frame" :srcdoc="previewHtml" sandbox="allow-same-origin" title="Preview" class="block border-0 bg-white shadow-lg" :style="{ width: PAGE_W + 'px', height: frameH + 'px', transform: `scale(${scale})`, transformOrigin: 'top left' }" data-test="preview" @load="sizeFrame" />
        </div>
      </main>
    </div>

    <Pickers v-if="picker" :kind="picker" @close="picker = null" @pick="(r) => pick(picker, r)" />

    <ModalBox v-if="pasteOpen" title="Paste JSON" width="max-w-xl" @close="pasteOpen = false">
      <p class="mb-2 text-ui-soft">Paste a JSON document — plain or from an AI chat (code fences and surrounding text are handled).</p>
      <textarea v-model="pasteText" rows="12" class="font-mono !text-xs" placeholder='{ "type": "INVOICE", "number": "INV-…", … }' data-test="paste-area" @keydown.ctrl.enter="loadPasted" @keydown.meta.enter="loadPasted" />
      <p class="mt-1 min-h-[16px] text-xs text-ui-danger" data-test="paste-error">{{ pasteErr }}</p>
      <template #footer><button class="btn btn-secondary" @click="pasteOpen = false">Cancel</button><button class="btn btn-primary" data-test="paste-load" @click="loadPasted">Load into editor</button></template>
    </ModalBox>

    <ModalBox v-if="emailOpen" title="Email this document as PDF" @close="emailOpen = false">
      <div class="field"><label for="em-to">To</label><input id="em-to" v-model="email.to" type="email" placeholder="customer@example.com" autofocus /></div>
      <div class="field"><label for="em-sub">Subject</label><input id="em-sub" v-model="email.subject" /></div>
      <div class="field"><label for="em-msg">Message</label><textarea id="em-msg" v-model="email.message" rows="4" /></div>
      <template #footer><button class="btn btn-secondary" @click="emailOpen = false">Cancel</button><button class="btn btn-primary" :disabled="email.busy" data-test="email-send" @click="sendEmail">{{ email.busy ? 'Sending…' : 'Send' }}</button></template>
    </ModalBox>
  </div>
</template>
