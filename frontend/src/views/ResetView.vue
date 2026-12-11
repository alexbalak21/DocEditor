<script setup>
import { onMounted, ref } from 'vue'
import { useRoute, useRouter } from 'vue-router'
import { api } from '../api/client'
import { useUi } from '../stores/ui'
import Shell from './_AuthShell.vue'

const route = useRoute(), router = useRouter(), ui = useUi()
const token = ref(''), valid = ref(null), pw = ref(''), confirm = ref(''), error = ref(''), busy = ref(false)

onMounted(async () => {
  token.value = String(route.query.token || '')
  router.replace({ query: {} })                       // never leave the token in the address bar / history
  try { valid.value = (await api.get(`/auth/reset/check?token=${encodeURIComponent(token.value)}`, { public: true })).valid }
  catch { valid.value = false }
})
async function submit() {
  busy.value = true; error.value = ''
  try {
    await api.post('/auth/reset', { token: token.value, password: pw.value, confirm_password: confirm.value }, { public: true })
    ui.ok('Password changed. Please sign in.'); router.replace('/login')
  } catch (e) { error.value = e.message; if (e.code === 'invalid_token') valid.value = false } finally { busy.value = false }
}
</script>
<template>
  <Shell>
    <p v-if="valid === null" class="text-center text-ui-soft">Checking link…</p>
    <div v-else-if="!valid" class="text-center">
      <p class="mb-3 rounded bg-red-50 px-3 py-3 text-ui-danger">This link is invalid or has expired.</p>
      <router-link to="/forgot-password" class="text-ui-primary hover:underline">Request a new link</router-link>
    </div>
    <form v-else @submit.prevent="submit">
      <div class="field"><label for="pw">New password</label><input id="pw" v-model="pw" type="password" minlength="10" autocomplete="new-password" required autofocus /><p class="hint mt-1">At least 10 characters.</p></div>
      <div class="field"><label for="pw2">Confirm password</label><input id="pw2" v-model="confirm" type="password" autocomplete="new-password" required /></div>
      <p v-if="error" class="mb-3 text-ui-danger" role="alert">{{ error }}</p>
      <button class="btn btn-primary w-full" :disabled="busy">Set new password</button>
    </form>
  </Shell>
</template>
