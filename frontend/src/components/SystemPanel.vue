<script setup>
import { onMounted, ref } from 'vue'
import { api } from '../api/client'
import { useAuth } from '../stores/auth'
import { useUi } from '../stores/ui'

const ui = useUi(), auth = useAuth()
const sys = ref(null), to = ref(auth.user?.email || ''), busy = ref(false), cleaned = ref(null), days = ref(90)
async function load() { try { sys.value = await api.get('/admin/system') } catch (e) { ui.err(e) } }
onMounted(load)
async function testMail() {
  busy.value = true
  try { const r = await api.post('/admin/test-email', { to: to.value }); r.sent ? ui.ok(r.message) : ui.toast(r.message, 'info') } catch (e) { ui.err(e) } finally { busy.value = false }
}
async function cleanup() {
  if (!(await ui.confirm({ title: 'Clean up', message: `Delete expired sessions, used reset links, old sign-in counters and log lines/files older than ${days.value} days?`, okLabel: 'Clean up' }))) return
  try { cleaned.value = (await api.post('/admin/cleanup', { log_days: days.value })).removed; load() } catch (e) { ui.err(e) }
}
const icon = { ok: 'fa-circle-check text-ui-success', warn: 'fa-triangle-exclamation text-ui-warning', error: 'fa-circle-xmark text-ui-danger' }
const kb = (b) => (b > 1048576 ? (b / 1048576).toFixed(1) + ' MB' : Math.ceil(b / 1024) + ' KB')
</script>

<template>
  <section class="card p-5" data-test="system-panel">
    <h2 class="mb-3 font-bold">System status</h2>
    <ul v-if="sys" class="mb-4 space-y-1.5">
      <li v-for="c in sys.checks" :key="c.key" class="flex items-start gap-2" :data-test="'check-' + c.key"><i class="fa-solid mt-0.5" :class="icon[c.level]" />
        <div><b>{{ c.label }}</b><div v-if="c.detail" class="hint">{{ c.detail }}</div></div></li>
    </ul>
    <p v-if="sys" class="hint mb-4">{{ sys.info.users_active }}/{{ sys.info.users }} active accounts · {{ sys.info.admins }} admin(s) · {{ sys.info.sessions }} live session(s) · {{ sys.info.documents }} documents · {{ sys.info.log_files }} log file(s) ({{ kb(sys.info.log_bytes) }}) · Python {{ sys.info.python }}</p>
    <div class="grid gap-4 sm:grid-cols-2">
      <div><label>Send a test email to</label><div class="flex gap-2"><input v-model="to" type="email" data-test="test-mail-to" /><button class="btn btn-secondary" :disabled="busy" data-test="test-mail" @click="testMail">Send</button></div>
        <div class="hint mt-1">Checks that invitations and reset links will really arrive.</div></div>
      <div><label>Clean up old data (keep logs for … days)</label><div class="flex gap-2"><input v-model.number="days" type="number" min="7" max="3650" class="!w-24" /><button class="btn btn-secondary" data-test="cleanup" @click="cleanup">Clean up</button></div>
        <div v-if="cleaned" class="hint mt-1" data-test="cleanup-result">Removed: {{ cleaned.sessions }} sessions, {{ cleaned.reset_links }} reset links, {{ cleaned.log_rows }} log rows, {{ cleaned.log_files }} log files.</div></div>
    </div>
  </section>
</template>
