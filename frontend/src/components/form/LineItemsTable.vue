<script setup>
import { fmt } from '../../utils/money'
const props = defineProps({ items: Array, showPrices: Boolean, symbol: String })
const emit = defineEmits(['pick'])
const add = () => props.items.push({ name: '', description: '', reference: '', unit_price: 0, qty: 1, is_free: false })
const total = (i) => (i.is_free ? 0 : (parseFloat(i.unit_price) || 0) * (parseFloat(i.qty) || 0))
defineExpose({ add })
</script>
<template>
  <div>
    <div v-for="(it, idx) in items" :key="idx" class="mb-2 rounded border border-ui-border bg-white p-2" :data-test="`line-${idx}`">
      <div class="grid grid-cols-12 gap-2">
        <input v-model="it.name" class="col-span-12 sm:col-span-7" placeholder="Name" aria-label="Line name" />
        <input v-model="it.reference" class="col-span-6 sm:col-span-5" placeholder="Ref." aria-label="Reference" />
        <input v-if="showPrices" v-model.number="it.unit_price" type="number" step="0.01" min="0" class="col-span-5 sm:col-span-5" placeholder="Unit price" aria-label="Unit price" :disabled="it.is_free" />
        <input v-model.number="it.qty" type="number" step="any" min="0" :class="showPrices ? 'col-span-3 sm:col-span-3' : 'col-span-6'" placeholder="Qty" aria-label="Quantity" />
        <div class="col-span-4 flex items-center justify-between gap-2" :class="showPrices ? 'sm:col-span-4' : 'col-span-6'">
          <label v-if="showPrices" class="mb-0 flex items-center gap-1 whitespace-nowrap !text-[11px] font-normal"><input v-model="it.is_free" type="checkbox" /> offert</label>
          <span v-if="showPrices" class="hint whitespace-nowrap">{{ symbol }} {{ it.is_free ? '0.00' : fmt(total(it)) }}</span>
          <button type="button" class="ml-auto text-lg leading-none text-ui-danger" aria-label="Remove line" @click="items.splice(idx, 1)">&times;</button>
        </div>
        <textarea v-model="it.description" rows="2" class="col-span-12" placeholder="Description (optional)" aria-label="Description" />
      </div>
    </div>
    <p v-if="!items.length" class="hint mb-2">No lines yet.</p>
    <button type="button" class="btn btn-primary btn-sm" data-test="add-line" @click="add">+ Add line</button>
    <button type="button" class="btn btn-secondary btn-sm ml-1.5" data-test="pick-item" @click="emit('pick')">Pick item</button>
  </div>
</template>
