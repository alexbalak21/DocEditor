<script setup>
import BulkIO from '../components/BulkIO.vue'
import SystemPanel from '../components/SystemPanel.vue'
import NumberingPanel from '../components/NumberingPanel.vue'
import { onMounted, ref } from 'vue'
import { api, download } from '../api/client'
import { useUi } from '../stores/ui'
import { useAuth } from '../stores/auth'

const ui = useUi(), auth = useAuth()
const stats = ref({}), pass = ref(''), result = ref(null), file = ref(null), importPass = ref(''), parsed = ref(null), complete = ref(true)
async function refreshStats() { try { stats.value = (await api.get('/settings/stats')).stats } catch (e) { ui.err(e) } }
onMounted(refreshStats)
const lists = [['documents', 'Documents', 'fa-file-lines', 200], ['customers', 'Customers', 'fa-users', 500], ['items', 'Items', 'fa-boxes-stacked', 500]]
const stamp = () => new Date().toISOString().slice(0, 10)
const plain = async () => { try { download(`doceditor-backup-${stamp()}.json`, await api.post('/settings/export')); ui.ok('Backup downloaded') } catch (e) { ui.err(e) } }
const encrypted = async () => { try { download(`doceditor-backup-${stamp()}.enc.json`, await api.post('/settings/export/encrypted', { passphrase: pass.value, include_private: complete.value })); ui.ok('Encrypted backup downloaded') } catch (e) { ui.err(e) } }
async function pick(ev) { const f = ev.target.files[0]; ev.target.value = ''; if (!f) return; try { parsed.value = JSON.parse(await f.text()); result.value = null } catch { ui.err(new Error('That file is not valid JSON.')); parsed.value = null } }
async function doImport() { try { result.value = await api.post('/settings/import', { payload: parsed.value, passphrase: importPass.value }); parsed.value = null; stats.value = (await api.get('/settings/stats')).stats } catch (e) { ui.err(e) } }
</script>
<template>
  <div class="mx-auto max-w-3xl space-y-5">
    <h1 class="text-xl font-bold">Settings &amp; backup</h1>
    <div class="grid grid-cols-2 gap-3 sm:grid-cols-4"><div v-for="(v, k) in stats" :key="k" class="card p-3 text-center"><div class="text-2xl font-bold text-ui-primary">{{ v }}</div><div class="hint capitalize">{{ k }}</div></div></div>
    <section class="card p-5" data-test="json-lists">
      <h2 class="mb-1 font-bold">Import / export JSON</h2><p class="mb-3 text-ui-soft">One file per list, in the same format as the old app. Importing skips what already exists, so it is safe to run twice.</p>
      <div class="divide-y divide-ui-border">
        <div v-for="[key, label, icon, batch] in lists" :key="key" class="flex flex-wrap items-center gap-3 py-3 first:pt-0 last:pb-0">
          <div class="flex min-w-[140px] flex-1 items-center gap-2 font-semibold"><i class="fa-solid text-ui-soft" :class="icon" /> {{ label }}<span class="hint font-normal">({{ stats[key] ?? '…' }})</span></div>
          <BulkIO :entity="key" :batch="batch" @imported="refreshStats" />
        </div>
      </div>
    </section>
    <section class="card p-5">
      <h2 class="mb-1 font-bold">Export everything</h2><p class="mb-3 text-ui-soft">Documents, customers and items in one file. The <b>encrypted</b> backup can also carry user accounts (password hashes, never 2FA secrets) and users' notes, so a lost server can be restored completely.</p>
      <div class="flex flex-wrap items-end gap-3"><button class="btn btn-secondary" data-test="export-plain" @click="plain">Plain JSON</button>
        <div class="flex items-end gap-2"><div><label>Passphrase (min 4)</label><input v-model="pass" type="password" /></div><button class="btn btn-primary" :disabled="pass.length < 4" data-test="export-encrypted" @click="encrypted">Encrypted export</button></div>
        <label class="flex items-center gap-2 !font-normal"><input v-model="complete" type="checkbox" class="!w-auto" data-test="include-private" /> Include accounts &amp; notes</label></div>
    </section>
    <section class="card p-5">
      <h2 class="mb-1 font-bold">Import a backup</h2><p class="mb-3 text-ui-soft">Plain or encrypted. Existing documents (same type + number), customers, items, accounts (same email) and notes are skipped; nothing is overwritten. Restored accounts keep their password but must set up two-step verification again.</p>
      <input ref="file" type="file" accept=".json,application/json" class="hidden" data-test="import-file" @change="pick" />
      <button class="btn btn-secondary" @click="file.click()">Choose file…</button>
      <div v-if="parsed" class="mt-3 flex items-end gap-2"><div v-if="parsed.format === 'doceditor-encrypted'"><label>Passphrase</label><input v-model="importPass" type="password" /></div><button class="btn btn-primary" data-test="do-import" @click="doImport">Import</button></div>
      <p v-if="result" class="mt-3 rounded bg-green-50 p-3 text-ui-success" data-test="import-summary">{{ result.summary }}</p>
    </section>
    <NumberingPanel />
    <SystemPanel />
    <section class="card p-5"><h2 class="mb-1 font-bold">Server PDF</h2><p class="text-ui-soft">{{ auth.capabilities.pdf ? 'Available: PDF download and “Email PDF” are enabled in the editor.' : 'Not available on this server (WeasyPrint is not installed). Use Print → Save as PDF in your browser.' }}</p></section>
  </div>
</template>
