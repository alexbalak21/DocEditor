<script setup>
import { computed, onMounted, onUnmounted, watch } from 'vue'
import { useRoute } from 'vue-router'
import { useAuth } from './stores/auth'
import { api } from './api/client'
import AppLayout from './components/AppLayout.vue'
import ToastHost from './components/ToastHost.vue'
import ConfirmHost from './components/ConfirmHost.vue'
import NotePanel from './components/NotePanel.vue'
import TemplateChooser from './components/TemplateChooser.vue'

const route = useRoute()
const auth = useAuth()
const layout = computed(() => route.meta.layout || 'app')

// keep-alive: refreshes the access token and re-checks the device every 4 minutes
let timer
const ping = () => auth.user && api.get('/auth/session', { public: true }).catch(() => {})
onMounted(() => { timer = setInterval(ping, 4 * 60 * 1000) })
onUnmounted(() => clearInterval(timer))
</script>

<template>
  <ToastHost /><ConfirmHost /><NotePanel v-if="auth.user" /><TemplateChooser v-if="auth.user" />
  <AppLayout v-if="layout === 'app' && auth.user"><router-view /></AppLayout>
  <router-view v-else />
</template>
