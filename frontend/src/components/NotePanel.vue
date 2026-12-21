<script setup>
import { onMounted, onUnmounted, ref, watch, nextTick } from 'vue'
import { useRoute } from 'vue-router'
import { api } from '../api/client'
import { useUi } from '../stores/ui'
import { useAuth } from '../stores/auth'

const ui = useUi(), auth = useAuth(), route = useRoute()
const title = ref(''), body = ref(''), images = ref([]), url = ref(''), sending = ref(false), drag = ref(false)
const fileEl = ref(null), titleEl = ref(null)

watch(() => ui.noteOpen, (o) => {
  document.body.style.overflow = o ? 'hidden' : ''
  if (o) { url.value = location.href; setTimeout(() => titleEl.value?.focus(), 280) }
})
function close() { ui.noteOpen = false }
const onKey = (e) => { if (e.key === 'Escape' && ui.noteOpen) close() }
onMounted(() => document.addEventListener('keydown', onKey))
onUnmounted(() => document.removeEventListener('keydown', onKey))

function add(file) {
  if (!file || !file.type.startsWith('image/')) return
  if (images.value.length >= 10) return ui.toast('Maximum 10 images', 'error')
  const r = new FileReader()
  r.onload = (e) => images.value.push(e.target.result)
  r.readAsDataURL(file)
}
function onPaste(e) {
  let added = false
  for (const it of e.clipboardData?.items || []) if (it.type.startsWith('image/')) { add(it.getAsFile()); added = true }
  if (added) e.preventDefault()
}
async function send() {
  if (!body.value.trim() && !images.value.length) return ui.toast('Please write something or add a screenshot.', 'error')
  sending.value = true
  try {
    await api.post('/notes', { url: url.value, title: title.value.trim(), body: body.value.trim(), images: images.value })
    title.value = ''; body.value = ''; images.value = []
    close(); ui.ok('Note sent — thank you!')
  } catch (e) { ui.toast('Failed to send: ' + e.message, 'error') } finally { sending.value = false }
}
</script>

<template>
  <div class="note-panel-overlay" :class="{ open: ui.noteOpen }" @click="close" />
  <aside class="note-panel" :class="{ open: ui.noteOpen }" role="dialog" aria-label="Write a note" data-test="note-panel" @paste="onPaste">
    <div class="note-panel-head">
      <h2><i class="fa-solid fa-pen-to-square" style="opacity:.6;margin-right:6px" />Write a note</h2>
      <button class="note-panel-close" aria-label="Close" @click="close"><i class="fa-solid fa-xmark" /></button>
    </div>
    <div class="note-panel-body">
      <div><span class="note-label upper"><i class="fa-solid fa-link" /> Page</span><div class="note-panel-url">{{ url }}</div></div>
      <div><label class="note-label" for="note-title"><i class="fa-solid fa-heading" /> Title <span class="opt">(optional)</span></label>
        <input id="note-title" ref="titleEl" v-model="title" maxlength="255" placeholder="Short summary of the issue or idea…" /></div>
      <div><label class="note-label" for="note-body"><i class="fa-solid fa-align-left" /> Note</label>
        <textarea id="note-body" v-model="body" placeholder="Describe the issue, idea, or improvement…" /></div>
      <div>
        <label class="note-label"><i class="fa-solid fa-image" /> Screenshots <span class="opt">(paste, drag &amp; drop, or click)</span></label>
        <div class="note-drop-zone" :class="{ 'drag-over': drag }" @click="fileEl.click()" @dragover.prevent="drag = true" @dragleave="drag = false"
          @drop.prevent="drag = false; [...$event.dataTransfer.files].forEach(add)">
          <i class="fa-solid fa-cloud-arrow-up" />Drag &amp; drop or click to add screenshots<br />
          <span style="font-size:11px;opacity:.7">Or just paste with Ctrl+V / ⌘+V anywhere in this panel</span>
        </div>
        <input ref="fileEl" type="file" accept="image/*" multiple class="hidden" @change="[...$event.target.files].forEach(add); $event.target.value = ''" />
        <div class="note-thumbs">
          <div v-for="(src, i) in images" :key="i" class="note-thumb-wrap"><img :src="src" :alt="'Screenshot ' + (i + 1)" />
            <button class="note-thumb-del" title="Remove" @click.stop="images.splice(i, 1)"><i class="fa-solid fa-xmark" /></button></div>
        </div>
      </div>
    </div>
    <div class="note-panel-foot">
      <button class="note-cancel" @click="close">Cancel</button>
      <router-link v-if="auth.isAdmin" to="/notes" class="note-cancel" style="text-decoration:none" @click="close"><i class="fa-solid fa-comments" /> All notes</router-link>
      <button class="note-submit" :disabled="sending" data-test="note-send" @click="send">
        <i class="fa-solid" :class="sending ? 'fa-spinner fa-spin' : 'fa-paper-plane'" /> {{ sending ? 'Sending…' : 'Send note' }}
      </button>
    </div>
  </aside>
</template>
