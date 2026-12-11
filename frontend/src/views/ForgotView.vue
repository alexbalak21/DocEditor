<script setup>
import { ref } from 'vue'
import { api } from '../api/client'
import Shell from './_AuthShell.vue'
const email = ref(''), done = ref(false), busy = ref(false), error = ref('')
async function submit() {
  busy.value = true; error.value = ''
  try { await api.post('/auth/forgot', { email: email.value }, { public: true }); done.value = true }
  catch (e) { error.value = e.message } finally { busy.value = false }
}
</script>
<template>
  <Shell>
    <div v-if="done" class="text-center">
      <p class="mb-3 rounded bg-green-50 px-3 py-3 text-ui-success">If that address belongs to an account, a reset link is on its way. It works once and expires in 15 minutes.</p>
      <router-link to="/login" class="text-ui-primary hover:underline">Back to sign in</router-link>
    </div>
    <form v-else @submit.prevent="submit">
      <p class="mb-3 text-ui-soft">Enter your email and we will send you a link to choose a new password.</p>
      <div class="field"><label for="email">Email</label><input id="email" v-model="email" type="email" required autofocus /></div>
      <p v-if="error" class="mb-3 text-ui-danger">{{ error }}</p>
      <button class="btn btn-primary w-full" :disabled="busy">Send reset link</button>
      <div class="mt-4 text-center"><router-link to="/login" class="text-ui-primary hover:underline">Back to sign in</router-link></div>
    </form>
  </Shell>
</template>
