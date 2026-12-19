<script setup>
/** Export / import JSON for documents, customers or items (same file format as the PHP app). */
import { ref } from 'vue'
import { api, download } from '../api/client'
import { useUi } from '../stores/ui'
import ModalBox from './ModalBox.vue'

const props = defineProps({
  entity: { type: String, required: true },          // documents | customers | items
  batch: { type: Number, default: 200 },
})
const emit = defineEmits(['imported'])
const ui = useUi()
const result = ref(null), busy = ref(false), file = ref(null)

async function doExport() {
  try {
    const data = await api.get(`/${props.entity}/export`)
    download(`${props.entity}-${new Date().toISOString().slice(0, 10)}.json`, data)
  } catch (e) { ui.err(e) }
}

async function onFile(ev) {
  const f = ev.target.files[0]; ev.target.value = ''
  if (!f) return
  busy.value = true
  try {
    const parsed = JSON.parse(await f.text())
    const rows = Array.isArray(parsed) ? parsed : parsed?.[props.entity]
    if (!Array.isArray(rows)) throw new Error(`Expected a list or an object with a "${props.entity}" list`)
    const total = { imported: 0, skipped: 0, failed: 0, errors: [] }
    for (let i = 0; i < rows.length; i += props.batch) {
      const r = await api.post(`/${props.entity}/import`, { [props.entity]: rows.slice(i, i + props.batch) })
      total.imported += r.imported; total.skipped += r.skipped; total.failed += r.failed; total.errors.push(...r.errors)
    }
    result.value = total
    emit('imported')
  } catch (e) { ui.err(e.message.startsWith('Unexpected') ? new Error('That file is not valid JSON.') : e) }
  finally { busy.value = false }
}
</script>

<template>
  <div class="flex gap-2">
    <button class="btn btn-secondary" :data-test="`export-json-${entity}`" @click="doExport"><i class="fa-solid fa-download" /> Export JSON</button>
    <button class="btn btn-secondary" :disabled="busy" @click="file.click()"><i class="fa-solid fa-upload" /> {{ busy ? 'Importing…' : 'Import JSON' }}</button>
    <input ref="file" type="file" accept=".json,application/json" class="hidden" :data-test="`import-file-${entity}`" @change="onFile" />
  </div>
  <ModalBox v-if="result" title="Import finished" @close="result = null">
    <p class="mb-2 text-[14px]"><b class="text-ui-success">{{ result.imported }}</b> imported · <b>{{ result.skipped }}</b> skipped (already there) · <b class="text-ui-danger">{{ result.failed }}</b> failed</p>
    <ul v-if="result.errors.length" class="max-h-48 overflow-auto rounded bg-ui-bg p-2 font-mono text-xs text-ui-danger"><li v-for="e in result.errors" :key="e">{{ e }}</li></ul>
    <template #footer><button class="btn btn-primary" @click="result = null">OK</button></template>
  </ModalBox>
</template>
