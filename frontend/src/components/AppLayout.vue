<script setup>
import UserMenu from './UserMenu.vue'
const nav = [['/documents', 'fa-file-lines', 'Documents'], ['/customers', 'fa-users', 'Customers'], ['/items', 'fa-boxes-stacked', 'Items']]
</script>

<template>
  <div class="flex h-full flex-col">
    <header class="topbar">
      <router-link to="/documents" class="topbar-brand">
        <svg width="20" height="20" viewBox="0 0 20 20" fill="none"><rect x="3" y="2" width="14" height="16" rx="2" fill="rgba(255,255,255,0.25)" stroke="white" stroke-width="1.5"/><line x1="6" y1="7" x2="14" y2="7" stroke="white" stroke-width="1.2"/><line x1="6" y1="10" x2="14" y2="10" stroke="white" stroke-width="1.2"/><line x1="6" y1="13" x2="11" y2="13" stroke="white" stroke-width="1.2"/></svg>
        DocEditor
      </router-link>
      <div class="topbar-divider" />
      <nav class="topbar-nav">
        <router-link v-for="[to, icon, label] in nav" :key="to" :to="to"><i class="fa-solid" :class="icon" /> {{ label }}</router-link>
      </nav>
      <UserMenu />
    </header>
    <main class="min-h-0 flex-1 overflow-auto p-5"><slot /></main>
  </div>
</template>
