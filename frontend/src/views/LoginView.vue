<script setup>
import { ref, nextTick } from 'vue'
import { useRoute, useRouter } from 'vue-router'
import { useAuth } from '../stores/auth'
import Shell from './_AuthShell.vue'

const auth = useAuth(), route = useRoute(), router = useRouter()
const email = ref(''), password = ref(''), remember = ref(true), code = ref('')
const step = ref('password'), error = ref(''), busy = ref(false), codeEl = ref(null)

const dest = () => { const n = route.query.next; return typeof n === 'string' && n.startsWith('/') && !n.startsWith('//') ? n : '/documents' }

async function submit() {
  error.value = ''; busy.value = true
  try {
    if (step.value === 'password') {
      const r = await auth.login(email.value, password.value, remember.value)
      if (r.needs_2fa) { step.value = 'code'; await nextTick(); codeEl.value?.focus(); return }
    } else {
      await auth.verify2fa(code.value)
    }
    router.replace(dest())
  } catch (e) {
    error.value = e.message
    if (e.code === 'pending_expired') { step.value = 'password'; code.value = '' }
  } finally { busy.value = false }
}
</script>

<template>
  <Shell>
    <form @submit.prevent="submit" novalidate>
      <template v-if="step === 'password'">
        <div class="field"><label for="email">Email</label><input id="email" v-model="email" type="email" autocomplete="username" autofocus required /></div>
        <div class="field"><label for="password">Password</label><input id="password" v-model="password" type="password" autocomplete="current-password" required /></div>
        <label class="mb-3 flex items-center gap-2 !text-[13px] font-normal"><input v-model="remember" type="checkbox" /> Keep me signed in on this device</label>
      </template>
      <template v-else>
        <p class="mb-3 text-ui-soft">Open your authenticator app and enter the 6-digit code, or one of your recovery codes.</p>
        <div class="field"><label for="code">Code</label><input id="code" ref="codeEl" v-model="code" inputmode="text" autocomplete="one-time-code" placeholder="123456" class="text-center font-mono text-lg tracking-widest" required /></div>
      </template>
      <p v-if="error" class="mb-3 rounded bg-red-50 px-3 py-2 text-ui-danger" role="alert">{{ error }}</p>
      <button class="btn btn-primary w-full" :disabled="busy" type="submit">{{ step === 'password' ? 'Sign in' : 'Verify' }}</button>
      <div class="mt-4 text-center text-[13px]">
        <router-link v-if="step === 'password'" to="/forgot-password" class="text-ui-primary hover:underline">Forgot password?</router-link>
        <button v-else type="button" class="text-ui-primary hover:underline" @click="step = 'password'; code = ''; error = ''">← Back</button>
      </div>
    </form>
  </Shell>
</template>
