<script setup>
import { computed, onMounted, ref } from 'vue'
import ModalBox from '../components/ModalBox.vue'
import { api } from '../api/client'
import { useAuth } from '../stores/auth'
import { useUi } from '../stores/ui'

const ui = useUi(), auth = useAuth()
const users = ref([]), loading = ref(true), q = ref(''), menuFor = ref(null)
const dlg = ref(null)          // { kind: 'create'|'edit'|'password'|'sessions'|'delete'|'result', user?, ... }
const form = ref({}), busy = ref(false), result = ref(null), devices = ref([])

async function load() {
  try { users.value = (await api.get('/admin/users')).users } catch (e) { ui.err(e) } finally { loading.value = false }
}
onMounted(load)
const shown = computed(() => users.value.filter((u) => !q.value || (u.name + ' ' + u.email).toLowerCase().includes(q.value.toLowerCase())))
const activeAdmins = computed(() => users.value.filter((u) => u.role === 'admin' && !u.disabled).length)
const fmt = (s) => (s ? s.replace(' ', ' · ').slice(0, 18) : '—')

const open = (kind, user = null) => {
  menuFor.value = null; result.value = null; dlg.value = { kind, user }
  if (kind === 'create') form.value = { name: '', email: '', role: 'user', mode: 'invite', password: '' }
  if (kind === 'edit') form.value = { name: user.name, email: user.email, role: user.role }
  if (kind === 'password') form.value = { mode: 'email', password: '' }
  if (kind === 'delete') form.value = { reassign_to: '' }
  if (kind === 'sessions') loadDevices(user)
}
const close = () => { dlg.value = null; result.value = null; load() }
async function loadDevices(u) { devices.value = []; try { devices.value = (await api.get(`/admin/users/${u.id}/devices`)).devices } catch (e) { ui.err(e) } }

async function run(fn, done) {
  busy.value = true
  try { const r = await fn(); await done?.(r) } catch (e) { ui.err(e) } finally { busy.value = false }
}
const create = () => run(() => api.post('/admin/users', form.value), (r) => { result.value = { ...r, title: 'Account created', user: r.user }; dlg.value = { kind: 'result' } })
const save = () => run(() => api.put(`/admin/users/${dlg.value.user.id}`, form.value), async (r) => {
  ui.ok('Saved' + (r.user.id === auth.user.id ? '' : ' — they were signed out so the change applies.'))
  if (r.user.id === auth.user.id) await auth.load()
  close()
})
const resetPw = () => run(() => api.post(`/admin/users/${dlg.value.user.id}/reset-password`, form.value), (r) => {
  result.value = { ...r, title: 'Password reset', user: r.user }; dlg.value = { kind: 'result' }
})
const doDelete = () => run(() => api.delBody(`/admin/users/${dlg.value.user.id}`, { reassign_to: form.value.reassign_to || null }), () => { ui.ok('Account deleted'); close() })

async function quick(u, action, okMsg, confirmOpts) {
  menuFor.value = null
  if (confirmOpts && !(await ui.confirm(confirmOpts))) return
  try { await api.post(`/admin/users/${u.id}/${action}`); ui.ok(okMsg); load() } catch (e) { ui.err(e) }
}
const disable = (u) => quick(u, 'disable', `${u.name} disabled`, { title: 'Disable account', message: `${u.name} is signed out immediately and cannot sign in until you enable the account again. Their documents stay.`, okLabel: 'Disable', danger: true })
const enable = (u) => quick(u, 'enable', `${u.name} enabled`)
const unlock = (u) => quick(u, 'unlock', 'Lockout cleared')
const signOut = (u) => quick(u, 'sign-out', `${u.name} signed out everywhere`, { title: 'Sign out everywhere', message: `End all ${u.sessions} session(s) of ${u.name}?`, okLabel: 'Sign out' })
const reset2fa = (u) => quick(u, 'reset-2fa', 'Two-step verification turned off', { title: 'Reset two-step verification', message: `Turn off 2FA for ${u.name} (lost phone and recovery codes)? They are signed out and can enable it again in My Profile.`, okLabel: 'Reset 2FA', danger: true })
async function revoke(d) { try { await api.del(`/admin/users/${dlg.value.user.id}/devices/${d.id}`); loadDevices(dlg.value.user) } catch (e) { ui.err(e) } }
async function copy(text) { try { await navigator.clipboard.writeText(text); ui.ok('Copied') } catch { ui.err(new Error('Copy failed — select the text and copy it manually.')) } }
const others = (u) => users.value.filter((x) => x.id !== u.id && !x.disabled)
</script>

<template>
  <div class="mx-auto max-w-5xl space-y-4" data-test="admin-users">
    <div class="flex flex-wrap items-center gap-3">
      <h1 class="text-xl font-bold">Users</h1>
      <span class="hint">{{ users.length }} account(s) · {{ activeAdmins }} active admin(s)</span>
      <input v-model="q" type="search" placeholder="Search name or email…" class="ml-auto !w-56" data-test="user-search" />
      <button class="btn btn-primary" data-test="new-user" @click="open('create')"><i class="fa-solid fa-user-plus" /> New user</button>
    </div>

    <div class="card overflow-visible">
      <table class="w-full text-left" data-test="users-table">
        <thead><tr><th class="th">User</th><th class="th">Role</th><th class="th">Status</th><th class="th">Last sign-in</th><th class="th text-center">Sessions</th><th class="th text-center">Docs</th><th class="th" /></tr></thead>
        <tbody>
          <tr v-if="loading"><td colspan="7" class="td hint">Loading…</td></tr>
          <tr v-for="u in shown" :key="u.id" data-test="user-row" :class="{ 'opacity-60': u.disabled }">
            <td class="td"><div class="font-semibold">{{ u.name || '—' }} <span v-if="u.is_self" class="hint">(you)</span></div><div class="hint">{{ u.email }}</div></td>
            <td class="td"><span class="badge" :class="u.role === 'admin' ? 'badge-final' : 'badge-draft'">{{ u.role === 'admin' ? 'Admin' : 'User' }}</span></td>
            <td class="td whitespace-nowrap">
              <span v-if="u.disabled" class="badge badge-draft" style="background:#fdecea;color:#c0392b">Disabled</span>
              <span v-else-if="u.pending" class="badge badge-draft">Invited</span>
              <span v-else class="badge badge-final">Active</span>
              <i v-if="u.totp_enabled" class="fa-solid fa-shield-halved ml-2 text-ui-success" title="Two-step verification on" />
            </td>
            <td class="td hint whitespace-nowrap">{{ fmt(u.last_login_at) }}</td>
            <td class="td text-center">{{ u.sessions }}</td><td class="td text-center">{{ u.documents }}</td>
            <td class="td relative whitespace-nowrap text-right">
              <button class="btn btn-secondary btn-sm" :data-test="'edit-' + u.email" title="Edit" @click="open('edit', u)"><i class="fa-solid fa-pen" /></button>
              <button class="btn btn-secondary btn-sm ml-1" :data-test="'pw-' + u.email" title="Reset password" @click="open('password', u)"><i class="fa-solid fa-key" /></button>
              <button class="btn btn-secondary btn-sm ml-1" :data-test="'more-' + u.email" title="More" @click.stop="menuFor = menuFor === u.id ? null : u.id"><i class="fa-solid fa-ellipsis" /></button>
              <div v-if="menuFor === u.id" class="fixed inset-0 z-40" @click="menuFor = null" />
              <div v-if="menuFor === u.id" class="card absolute right-2 top-full z-50 mt-1 w-56 py-1 text-left shadow-lg">
                <button class="dropdown-item w-full" @click="open('sessions', u)"><i class="fa-solid fa-laptop" /> Sessions &amp; devices</button>
                <button class="dropdown-item w-full" :disabled="!u.sessions" @click="signOut(u)"><i class="fa-solid fa-right-from-bracket" /> Sign out everywhere</button>
                <button class="dropdown-item w-full" @click="unlock(u)"><i class="fa-solid fa-unlock" /> Clear sign-in lockout</button>
                <button v-if="u.totp_enabled" class="dropdown-item w-full" :data-test="'reset2fa-' + u.email" @click="reset2fa(u)"><i class="fa-solid fa-shield-halved" /> Reset two-step verification</button>
                <div class="dropdown-divider" />
                <template v-if="!u.is_self">
                  <button v-if="!u.disabled" class="dropdown-item w-full" :data-test="'disable-' + u.email" @click="disable(u)"><i class="fa-solid fa-user-slash" /> Disable account</button>
                  <button v-else class="dropdown-item w-full" :data-test="'enable-' + u.email" @click="enable(u)"><i class="fa-solid fa-user-check" /> Enable account</button>
                  <button class="dropdown-item danger w-full" :data-test="'delete-' + u.email" @click="open('delete', u)"><i class="fa-solid fa-trash" /> Delete…</button>
                </template>
                <div v-else class="hint px-3 py-1">You cannot disable or delete yourself.</div>
              </div>
            </td>
          </tr>
          <tr v-if="!loading && !shown.length"><td colspan="7" class="td hint">No user matches.</td></tr>
        </tbody>
      </table>
    </div>
    <p class="hint">Role and e-mail changes, disabling and password resets sign the person out immediately. The last active administrator cannot be demoted, disabled or deleted.</p>

    <!-- create -->
    <ModalBox v-if="dlg?.kind === 'create'" title="New user" @close="close">
      <form class="space-y-1" @submit.prevent="create">
        <div class="field"><label>Name</label><input v-model="form.name" required data-test="nu-name" /></div>
        <div class="field"><label>Email</label><input v-model="form.email" type="email" required data-test="nu-email" /></div>
        <div class="field"><label>Role</label><select v-model="form.role" data-test="nu-role"><option value="user">User — daily work</option><option value="admin">Admin — full access</option></select></div>
        <div class="field"><label>How do they get their password?</label>
          <label class="flex items-start gap-2 !font-normal"><input v-model="form.mode" type="radio" value="invite" class="!w-auto" data-test="nu-mode-invite" /><span><b>Send an invitation link</b> (recommended)<br><span class="hint">They choose their own password. Link valid 48 hours, works once.</span></span></label>
          <label class="mt-2 flex items-start gap-2 !font-normal"><input v-model="form.mode" type="radio" value="password" class="!w-auto" data-test="nu-mode-password" /><span><b>I set the password myself</b><br><span class="hint">You pass it on to them; ask them to change it in My Profile.</span></span></label>
        </div>
        <div v-if="form.mode === 'password'" class="field"><label>Password <span class="hint">(leave empty to generate one)</span></label><input v-model="form.password" type="text" autocomplete="off" minlength="10" data-test="nu-password" /></div>
        <div class="flex justify-end gap-2 pt-2"><button type="button" class="btn btn-secondary" @click="close">Cancel</button><button class="btn btn-primary" :disabled="busy" data-test="nu-submit">Create account</button></div>
      </form>
    </ModalBox>

    <!-- edit -->
    <ModalBox v-if="dlg?.kind === 'edit'" :title="'Edit ' + dlg.user.name" @close="close">
      <form class="space-y-1" @submit.prevent="save">
        <div class="field"><label>Name</label><input v-model="form.name" required data-test="ed-name" /></div>
        <div class="field"><label>Email</label><input v-model="form.email" type="email" required data-test="ed-email" /></div>
        <div class="field"><label>Role</label><select v-model="form.role" data-test="ed-role"><option value="user">User</option><option value="admin">Admin</option></select></div>
        <p class="hint">Changing the role or the email signs the person out so it applies cleanly.</p>
        <div class="flex justify-end gap-2 pt-2"><button type="button" class="btn btn-secondary" @click="close">Cancel</button><button class="btn btn-primary" :disabled="busy" data-test="ed-submit">Save</button></div>
      </form>
    </ModalBox>

    <!-- reset password -->
    <ModalBox v-if="dlg?.kind === 'password'" :title="'Reset password — ' + dlg.user.name" @close="close">
      <form class="space-y-2" @submit.prevent="resetPw">
        <label class="flex items-start gap-2 !font-normal"><input v-model="form.mode" type="radio" value="email" class="!w-auto" data-test="pw-mode-email" /><span><b>Email them a reset link</b><br><span class="hint">Single use, valid 48 hours. If email is not configured you get the link to pass on yourself.</span></span></label>
        <label class="flex items-start gap-2 !font-normal"><input v-model="form.mode" type="radio" value="link" class="!w-auto" data-test="pw-mode-link" /><span><b>Just show me the link</b><br><span class="hint">Nothing is emailed; you copy the link and send it your own way.</span></span></label>
        <label class="flex items-start gap-2 !font-normal"><input v-model="form.mode" type="radio" value="password" class="!w-auto" data-test="pw-mode-password" /><span><b>Set a new password now</b><br><span class="hint">Choose one, or leave empty to generate it.</span></span></label>
        <div v-if="form.mode === 'password'" class="field"><label>New password</label><input v-model="form.password" type="text" autocomplete="off" data-test="pw-value" /></div>
        <p class="hint">Their current password stops working and every session ends right away.</p>
        <div class="flex justify-end gap-2 pt-2"><button type="button" class="btn btn-secondary" @click="close">Cancel</button><button class="btn btn-primary" :disabled="busy" data-test="pw-submit">Reset password</button></div>
      </form>
    </ModalBox>

    <!-- result: link / temporary password, shown once -->
    <ModalBox v-if="dlg?.kind === 'result' && result" :title="result.title" @close="close">
      <p v-if="result.emailed" class="mb-3 rounded bg-green-50 p-3 text-ui-success" data-test="res-emailed"><i class="fa-solid fa-envelope-circle-check" /> An email with the link was sent to <b>{{ result.user.email }}</b>.</p>
      <p v-else-if="result.link" class="mb-3 rounded bg-amber-50 p-3 text-ui-warning">No email was sent (email is not configured on this server). Send this link to <b>{{ result.user.email }}</b> yourself.</p>
      <div v-if="result.link" class="field"><label>Set-password link <span class="hint">(valid 48 hours, works once — shown only now)</span></label>
        <div class="flex gap-2"><input :value="result.link" readonly data-test="res-link" @focus="$event.target.select()" /><button class="btn btn-secondary" @click="copy(result.link)"><i class="fa-solid fa-copy" /></button></div></div>
      <div v-if="result.temporary_password" class="field"><label>Temporary password <span class="hint">(shown only now)</span></label>
        <div class="flex gap-2"><input :value="result.temporary_password" readonly data-test="res-password" @focus="$event.target.select()" /><button class="btn btn-secondary" @click="copy(result.temporary_password)"><i class="fa-solid fa-copy" /></button></div>
        <p class="hint mt-1">Ask them to change it in My Profile after signing in.</p></div>
      <div class="flex justify-end pt-2"><button class="btn btn-primary" data-test="res-close" @click="close">Done</button></div>
    </ModalBox>

    <!-- sessions -->
    <ModalBox v-if="dlg?.kind === 'sessions'" :title="'Sessions — ' + dlg.user.name" width="max-w-2xl" @close="close">
      <p v-if="!devices.length" class="hint">No active session.</p>
      <table v-else class="w-full text-left"><thead><tr><th class="th">Device</th><th class="th">IP</th><th class="th">Last used</th><th class="th" /></tr></thead><tbody>
        <tr v-for="d in devices" :key="d.id"><td class="td">{{ d.browser }} · {{ d.os }}</td><td class="td">{{ d.ip }}</td><td class="td hint">{{ fmt(d.last_used_at) }}</td><td class="td text-right"><button class="btn btn-secondary btn-sm text-ui-danger" @click="revoke(d)">End</button></td></tr>
      </tbody></table>
    </ModalBox>

    <!-- delete -->
    <ModalBox v-if="dlg?.kind === 'delete'" :title="'Delete ' + dlg.user.name" @close="close">
      <p class="mb-3">This permanently deletes the account <b>{{ dlg.user.email }}</b> and ends its sessions. This cannot be undone. <span class="text-ui-soft">To keep the account but block access, use Disable instead.</span></p>
      <div v-if="dlg.user.documents" class="field"><label>They created {{ dlg.user.documents }} document(s). Give them to:</label>
        <select v-model="form.reassign_to" data-test="del-reassign"><option value="">Nobody (only admins can then delete them)</option><option v-for="o in others(dlg.user)" :key="o.id" :value="o.id">{{ o.name }} ({{ o.email }})</option></select></div>
      <div class="flex justify-end gap-2 pt-2"><button class="btn btn-secondary" @click="close">Cancel</button><button class="btn btn-danger" :disabled="busy" data-test="del-confirm" @click="doDelete">Delete account</button></div>
    </ModalBox>
  </div>
</template>
