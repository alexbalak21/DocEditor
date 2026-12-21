<script setup>
import { onMounted, ref } from 'vue'
import { api } from '../api/client'
import { useUi } from '../stores/ui'

const ui = useUi(), rows = ref([]), edit = ref({})
async function load() { try { rows.value = (await api.get('/admin/numbering')).counters; edit.value = Object.fromEntries(rows.value.map((r) => [r.id, r.counter])) } catch (e) { ui.err(e) } }
onMounted(load)
async function save(r) {
  try { await api.put('/admin/numbering/' + r.id, { counter: edit.value[r.id] }); ui.ok('Counter updated'); load() } catch (e) { ui.err(e); edit.value[r.id] = r.counter }
}
const d = (k) => `${k.slice(6)}/${k.slice(4, 6)}/${k.slice(0, 4)}`
</script>

<template>
  <section class="card p-5" data-test="numbering-panel">
    <h2 class="mb-1 font-bold">Document numbering</h2>
    <p class="mb-3 text-ui-soft">Numbers are <code>PREFIX-YYYYMMDD-N</code> and count per type and day. Change a counter to continue after a manual import, or to skip numbers. It can never go below the highest number already used.</p>
    <p v-if="!rows.length" class="hint">No number has been issued yet.</p>
    <table v-else class="w-full text-left"><thead><tr><th class="th">Day</th><th class="th">Prefix</th><th class="th">Last issued</th><th class="th">Highest in documents</th><th class="th">Next number</th><th class="th" /></tr></thead>
      <tbody>
        <tr v-for="r in rows" :key="r.id" data-test="counter-row"><td class="td">{{ d(r.date_key) }}</td><td class="td">{{ r.prefix }}</td>
          <td class="td"><input v-model.number="edit[r.id]" type="number" min="0" class="!w-24" :data-test="'counter-' + r.prefix + '-' + r.date_key" /></td>
          <td class="td">{{ r.highest_used }}</td><td class="td font-mono text-xs">{{ r.next }}</td>
          <td class="td text-right"><button class="btn btn-secondary btn-sm" :disabled="edit[r.id] === r.counter" @click="save(r)">Save</button></td></tr>
      </tbody></table>
  </section>
</template>
