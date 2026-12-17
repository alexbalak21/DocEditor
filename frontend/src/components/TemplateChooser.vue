<script setup>
import { ref, watch, onMounted, onUnmounted } from 'vue'
import { useRouter } from 'vue-router'
import { api } from '../api/client'
import { useUi } from '../stores/ui'

const ui = useUi(), router = useRouter()
const templates = ref([]), loading = ref(false), error = ref('')

watch(() => ui.chooserOpen, async (o) => {
  if (!o) return
  loading.value = true; error.value = ''
  try { templates.value = (await api.get('/templates')).templates } catch (e) { error.value = e.message } finally { loading.value = false }
})
function close() { ui.chooserOpen = false }
function pick(t) { close(); router.push(`/documents/new/${t.id}`) }
const onKey = (e) => { if (e.key === 'Escape') close() }
onMounted(() => document.addEventListener('keydown', onKey))
onUnmounted(() => document.removeEventListener('keydown', onKey))
</script>

<template>
  <div v-if="ui.chooserOpen" class="tpl-overlay" data-test="tpl-chooser" @click.self="close">
    <div class="tpl-modal" role="dialog" aria-label="Choose a document type">
      <div class="tpl-modal-head">
        <h2><i class="fa-solid fa-layer-group" style="margin-right:8px;opacity:.6" />Choose a document type</h2>
        <button class="tpl-modal-close" aria-label="Close" @click="close"><i class="fa-solid fa-xmark" /></button>
      </div>
      <div class="tpl-modal-body">
        <div class="tpl-grid">
          <div v-if="loading" class="tpl-loading"><i class="fa-solid fa-spinner fa-spin" /> Loading templates…</div>
          <div v-else-if="error" class="tpl-loading" style="color:var(--ui-danger)">{{ error }}</div>
          <button v-for="t in templates" :key="t.id" class="tpl-card" :style="{ '--tpl-color': t.color }" :data-test="`tpl-${t.id}`" @click="pick(t)">
            <span class="tpl-icon"><i class="fa-solid" :class="t.icon" /></span>
            <span class="tpl-name">{{ t.name }}</span>
            <span class="tpl-desc">{{ t.description }}</span>
          </button>
        </div>
      </div>
    </div>
  </div>
</template>
