<script setup>
import { ref } from 'vue'
import { useRouter } from 'vue-router'
import { useAuth } from '../stores/auth'

const auth = useAuth(), router = useRouter()
const menu = ref(false)
const nav = [['/documents', 'Documents'], ['/customers', 'Customers'], ['/items', 'Items']]
async function logout() { await auth.logout(); router.replace('/login') }
</script>

<template>
  <div class="flex h-full flex-col">
    <header class="relative flex h-[52px] shrink-0 items-center gap-1 bg-ui-primary px-4 text-white">
      <router-link to="/documents" class="mr-1 flex items-center gap-2 text-[15px] font-bold tracking-wide hover:opacity-85">
        <svg width="20" height="20" viewBox="0 0 20 20" fill="none"><rect x="3" y="2" width="14" height="16" rx="2" fill="rgba(255,255,255,.25)" stroke="white" stroke-width="1.5"/><path d="M6 7h8M6 10h8M6 13h5" stroke="white" stroke-width="1.2"/></svg>
        DocEditor
      </router-link>
      <div class="mx-2 h-5 w-px bg-white/25" />
      <nav class="flex gap-1">
        <router-link v-for="[to, label] in nav" :key="to" :to="to" class="rounded px-3 py-1.5 text-[13px] font-semibold text-white/80 hover:bg-white/15 hover:text-white" active-class="!bg-white/20 !text-white">{{ label }}</router-link>
      </nav>
      <div class="ml-auto">
        <button class="flex items-center gap-2 rounded px-2 py-1 hover:bg-white/15" @click="menu = !menu" data-test="user-menu">
          <span class="grid h-7 w-7 place-items-center rounded-full bg-white/25 text-xs font-bold uppercase">{{ (auth.user.name || auth.user.email)[0] }}</span>
          <span class="hidden text-[13px] sm:inline">{{ auth.user.name || auth.user.email }}</span>
        </button>
        <div v-if="menu" class="fixed inset-0 z-40" @click="menu = false" />
        <div v-if="menu" class="absolute right-3 top-[48px] z-50 w-52 rounded-lg border border-ui-border bg-white py-1 text-ui-text shadow-lg" @click="menu = false">
          <router-link v-if="!auth.demo" to="/profile" class="block px-4 py-2 hover:bg-ui-bg">Profile &amp; security</router-link>
          <router-link to="/settings" class="block px-4 py-2 hover:bg-ui-bg">Settings &amp; backup</router-link>
          <router-link to="/notes" class="block px-4 py-2 hover:bg-ui-bg">Notes</router-link>
          <router-link to="/logs" class="block px-4 py-2 hover:bg-ui-bg">Logs</router-link>
          <router-link to="/documentation" class="block px-4 py-2 hover:bg-ui-bg">Documentation</router-link>
          <div v-if="!auth.demo" class="my-1 border-t border-ui-border" />
          <button v-if="!auth.demo" class="block w-full px-4 py-2 text-left text-ui-danger hover:bg-ui-bg" data-test="logout" @click="logout">Sign out</button>
        </div>
      </div>
    </header>
    <main class="min-h-0 flex-1 overflow-auto p-5"><slot /></main>
  </div>
</template>
