<script setup>
import { onMounted, reactive, ref } from 'vue'
import QRCode from 'qrcode'
import { api } from '../api/client'
import { useAuth } from '../stores/auth'
import { useUi } from '../stores/ui'
import ModalBox from '../components/ModalBox.vue'

const ui = useUi(), auth = useAuth()
const devices = ref([]), recoveryLeft = ref(0)
const me = reactive({ name: '', email: '' })
const pw = reactive({ current_password: '', new_password: '', confirm_password: '' })
const setup = ref(null), qr = ref(''), code = ref(''), codes = ref(null)
const off = reactive({ open: false, password: '', code: '' })
const regen = reactive({ open: false, password: '', code: '' })

async function load() {
  const r = await api.get('/profile')
  Object.assign(me, { name: r.user.name, email: r.user.email }); auth.user = r.user
  devices.value = r.devices; recoveryLeft.value = r.recovery_left
}
onMounted(() => load().catch(ui.err))

const run = async (fn, okMsg) => { try { const r = await fn(); if (okMsg) ui.ok(okMsg); return r } catch (e) { ui.err(e) } }
const saveMe = () => run(async () => { await api.put('/profile', me); await load() }, 'Profile saved')
const savePw = () => run(async () => { await api.put('/profile/password', pw); Object.assign(pw, { current_password: '', new_password: '', confirm_password: '' }); await load() }, 'Password changed — other sessions were signed out')
const revoke = (d) => run(async () => { await api.del('/profile/devices/' + d.id); await load() }, 'Device signed out')
const revokeOthers = async () => { if (await ui.confirm({ title: 'Sign out other devices', message: 'Every other browser will have to sign in again.', okLabel: 'Sign them out' })) run(async () => { await api.post('/profile/devices/revoke-others'); await load() }, 'Other devices signed out') }

async function startSetup() {
  const r = await run(() => api.post('/profile/2fa/setup')); if (!r) return
  setup.value = r; qr.value = await QRCode.toDataURL(r.uri, { width: 200, margin: 1 }); code.value = ''
}
async function enable() {
  const r = await run(() => api.post('/profile/2fa/enable', { code: code.value })); if (!r) return
  codes.value = r.recovery_codes; setup.value = null; await load()
}
async function disable() { if (await run(() => api.post('/profile/2fa/disable', { current_password: off.password, code: off.code }), 'Two-step verification turned off')) { off.open = false; await load() } }
async function newCodes() { const r = await run(() => api.post('/profile/2fa/recovery-codes', { current_password: regen.password, code: regen.code })); if (r) { codes.value = r.recovery_codes; regen.open = false; await load() } }
const copyCodes = () => navigator.clipboard?.writeText(codes.value.join('\n')).then(() => ui.ok('Copied'))
</script>

<template>
  <div class="mx-auto max-w-3xl space-y-5">
    <h1 class="text-xl font-bold">Profile &amp; security</h1>

    <form class="card p-5" @submit.prevent="saveMe">
      <h2 class="mb-3 font-bold">Your details</h2>
      <div class="grid gap-3 sm:grid-cols-2"><div><label for="p-name">Name</label><input id="p-name" v-model="me.name" required /></div><div><label for="p-email">Email</label><input id="p-email" v-model="me.email" type="email" required /></div></div>
      <button class="btn btn-primary mt-3">Save</button>
    </form>

    <form class="card p-5" @submit.prevent="savePw">
      <h2 class="mb-3 font-bold">Change password</h2>
      <div class="grid gap-3 sm:grid-cols-3">
        <div><label for="pw0">Current</label><input id="pw0" v-model="pw.current_password" type="password" autocomplete="current-password" required /></div>
        <div><label for="pw1">New (min 10)</label><input id="pw1" v-model="pw.new_password" type="password" autocomplete="new-password" minlength="10" required /></div>
        <div><label for="pw2">Confirm</label><input id="pw2" v-model="pw.confirm_password" type="password" autocomplete="new-password" required /></div>
      </div>
      <button class="btn btn-primary mt-3">Change password</button>
    </form>

    <section class="card p-5" data-test="twofa">
      <h2 class="mb-1 font-bold">Two-step verification (authenticator app)</h2>
      <template v-if="auth.user?.totp_enabled">
        <p class="mb-3 text-ui-success">✓ On. {{ recoveryLeft }} recovery code{{ recoveryLeft === 1 ? '' : 's' }} left.</p>
        <div class="flex gap-2"><button class="btn btn-secondary" @click="regen.open = true">New recovery codes</button><button class="btn btn-secondary text-ui-danger" @click="off.open = true">Turn off</button></div>
      </template>
      <template v-else-if="!setup">
        <p class="mb-3 text-ui-soft">Ask for a 6-digit code from an app such as Google Authenticator, Aegis or 1Password at every sign-in.</p>
        <button class="btn btn-primary" data-test="2fa-start" @click="startSetup">Set up</button>
      </template>
      <div v-else class="flex flex-wrap gap-5">
        <img :src="qr" alt="QR code" width="200" height="200" class="rounded border border-ui-border" />
        <div class="min-w-[220px] flex-1">
          <p class="mb-2 text-ui-soft">1. Scan the QR code, or type this key into your app:</p>
          <code class="mb-3 block break-all rounded bg-ui-bg p-2 font-mono text-xs" data-test="2fa-secret">{{ setup.secret }}</code>
          <p class="mb-1 text-ui-soft">2. Enter the 6-digit code it shows:</p>
          <form class="flex gap-2" @submit.prevent="enable"><input v-model="code" inputmode="numeric" autocomplete="one-time-code" placeholder="123456" class="!w-32 font-mono" data-test="2fa-code" /><button class="btn btn-primary" data-test="2fa-enable">Turn on</button><button type="button" class="btn btn-secondary" @click="setup = null">Cancel</button></form>
        </div>
      </div>
    </section>

    <section class="card p-5">
      <div class="mb-3 flex items-center"><h2 class="font-bold">Signed-in devices</h2><button class="btn btn-secondary btn-sm ml-auto" @click="revokeOthers">Sign out all others</button></div>
      <ul class="divide-y divide-ui-border">
        <li v-for="d in devices" :key="d.id" class="flex items-center gap-3 py-2" :data-test="`device-${d.id}`">
          <div class="min-w-0 flex-1"><b>{{ d.label }}</b><span v-if="d.current" class="badge badge-paid ml-2">this device</span>
            <div class="hint">IP {{ d.ip }} · signed in {{ d.signed_in }} · last used {{ d.last_used }}</div></div>
          <button v-if="!d.current" class="btn btn-secondary btn-sm text-ui-danger" @click="revoke(d)">Sign out</button>
        </li>
      </ul>
    </section>

    <ModalBox v-if="codes" title="Your recovery codes" @close="codes = null">
      <p class="mb-3 text-ui-soft">Keep these somewhere safe. Each works once if you lose your phone. <b>They are shown only now.</b></p>
      <div class="grid grid-cols-2 gap-1 rounded bg-ui-bg p-3 font-mono text-[13px]" data-test="recovery-codes"><span v-for="c in codes" :key="c">{{ c }}</span></div>
      <template #footer><button class="btn btn-secondary" @click="copyCodes">Copy</button><button class="btn btn-primary" @click="codes = null">I saved them</button></template>
    </ModalBox>
    <ModalBox v-if="off.open" title="Turn off two-step verification" @close="off.open = false">
      <div class="field"><label>Password</label><input v-model="off.password" type="password" /></div><div class="field"><label>Authenticator or recovery code</label><input v-model="off.code" /></div>
      <template #footer><button class="btn btn-secondary" @click="off.open = false">Cancel</button><button class="btn btn-danger" @click="disable">Turn off</button></template>
    </ModalBox>
    <ModalBox v-if="regen.open" title="New recovery codes" @close="regen.open = false">
      <p class="mb-3 text-ui-soft">The old codes stop working.</p>
      <div class="field"><label>Password</label><input v-model="regen.password" type="password" /></div><div class="field"><label>Authenticator code</label><input v-model="regen.code" /></div>
      <template #footer><button class="btn btn-secondary" @click="regen.open = false">Cancel</button><button class="btn btn-primary" @click="newCodes">Generate</button></template>
    </ModalBox>
  </div>
</template>
