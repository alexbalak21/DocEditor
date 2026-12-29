<script setup>
import { ref } from 'vue'
import { useRouter } from 'vue-router'
import { useAuth } from '../stores/auth'
import { useUi } from '../stores/ui'

defineProps({ compact: Boolean })
const auth = useAuth(), ui = useUi(), router = useRouter()
const open = ref(false)
async function logout() { open.value = false; await auth.logout(); router.replace('/login') }
function go(path) { open.value = false; router.push(path) }
function note() { open.value = false; ui.noteOpen = true }
</script>

<template>
  <div v-if="auth.user" class="user-menu-wrap" @keydown.esc="open = false">
    <div v-if="open" class="fixed inset-0 z-[3999]" @click="open = false" />
    <button class="user-menu-trigger" :aria-expanded="open" data-test="user-menu" @click="open = !open">
      <i class="fa-solid fa-circle-user" />
      <span v-if="!compact">{{ auth.user.name || auth.user.email }}</span>
      <i class="fa-solid fa-chevron-down chevron" />
    </button>
    <div class="user-dropdown" :class="{ open }" role="menu">
      <div class="dropdown-header"><div class="dd-name">{{ auth.user.name || auth.user.email }}</div><div class="dd-email">{{ auth.user.email }}</div></div>
      <a class="dropdown-item" :href="$router.resolve('/profile').href" @click.prevent="go('/profile')"><i class="fa-solid fa-user-pen" /> My Profile</a>
      <a class="dropdown-item" :href="$router.resolve('/settings').href" @click.prevent="go('/settings')"><i class="fa-solid fa-gear" /> Settings</a>
      <a class="dropdown-item" :href="$router.resolve('/documentation').href" @click.prevent="go('/documentation')"><i class="fa-solid fa-book-open" /> Documentation</a>
      <div class="dropdown-divider" />
      <button class="dropdown-item" data-test="write-note" @click="note"><i class="fa-solid fa-pen-to-square" /> Write a note</button>
      <div class="dropdown-divider" />
      <button class="dropdown-item danger" data-test="logout" @click="logout"><i class="fa-solid fa-right-from-bracket" /> Log out</button>
    </div>
  </div>
</template>
