<script setup>
import { computed } from 'vue'
import { SECTIONS, getPath, setPath, visible } from './fields'
import { calculate } from '../../utils/calculators'
import { fmt } from '../../utils/money'
import CollapsibleSection from './CollapsibleSection.vue'
import LineItemsTable from './LineItemsTable.vue'

const props = defineProps({ doc: Object, template: Object })
const emit = defineEmits(['generate-number', 'pick-customer', 'pick-item', 'type-change'])
const features = computed(() => props.template?.features || {})
const sections = computed(() => SECTIONS.filter((s) => visible(s, features.value)))
const meta = (s) => props.template?.sections?.[s.id] || {}
const label = (s) => (s.id === 'customer' && features.value.show_delivery ? 'Deliver to' : s.label || meta(s).label || s.id)
const totals = computed(() => calculate(props.template?.calculator || 'totals_with_vat', props.doc))
const TYPES = [['INVOICE', 'Invoice'], ['QUOTE', 'Quote'], ['PROFORMA', 'Proforma'], ['CREDIT NOTE', 'Credit note'], ['DELIVERY NOTE', 'Delivery note']]

const val = (f) => getPath(props.doc, f.path)
const upd = (f, v) => setPath(props.doc, f.path, v)
</script>

<template>
  <CollapsibleSection v-for="s in sections" :key="s.id + (template?.id || '')" :label="label(s)" :open="s.id === 'delivery' ? true : !!meta(s).open" :data-section="s.id">
    <template v-if="s.picker" #actions>
      <span class="btn btn-secondary btn-sm !normal-case" role="button" tabindex="0" :data-test="`pick-${s.picker}-btn`" @click.stop="emit(s.picker === 'customer' ? 'pick-customer' : 'pick-item')" @keydown.enter.stop="emit(s.picker === 'customer' ? 'pick-customer' : 'pick-item')">{{ s.picker === 'customer' ? 'Pick customer' : 'Pick item' }}</span>
    </template>
    <div class="grid grid-cols-2 gap-x-3">
      <template v-for="f in s.fields.filter((x) => visible(x, features))" :key="f.path">
        <div v-if="f.type === 'items'" class="col-span-2">
          <LineItemsTable :items="doc.items" :show-prices="!!features.show_prices" :symbol="doc.currency_symbol" @pick="emit('pick-item')" />
        </div>
        <div v-else-if="f.type === 'totals'" class="col-span-2 mt-1 rounded bg-ui-bg p-2 text-[12.5px]" data-test="totals-summary">
          <div class="flex justify-between"><span>Subtotal</span><b>{{ fmt(totals.subtotal) }}</b></div>
          <div class="flex justify-between"><span>VAT</span><b>{{ fmt(totals.vatAmount) }}</b></div>
          <div class="flex justify-between border-t border-ui-border pt-1"><span>Balance</span><b>{{ doc.currency_symbol }} {{ fmt(totals.balance) }}</b></div>
        </div>
        <div v-else-if="f.type === 'checkbox'" class="col-span-2 mb-3">
          <label class="mb-0 flex items-center gap-2 !text-[13px] font-normal"><input type="checkbox" :checked="!!val(f)" @change="upd(f, $event.target.checked)" /> {{ f.label }}</label>
        </div>
        <div v-else class="field" :class="f.half ? 'col-span-1' : 'col-span-2'">
          <label :for="'f-' + f.path">{{ f.label }}</label>
          <select v-if="f.type === 'type'" :id="'f-' + f.path" :value="val(f)" @change="upd(f, $event.target.value); emit('type-change', $event.target.value)">
            <option v-for="[v, l] in TYPES" :key="v" :value="v">{{ l }}</option>
            <option v-if="!TYPES.some(([v]) => v === val(f))" :value="val(f)">{{ val(f) }}</option>
          </select>
          <select v-else-if="f.type === 'select'" :id="'f-' + f.path" :value="val(f)" @change="upd(f, $event.target.value)">
            <option v-for="o in f.options" :key="o">{{ o }}</option>
          </select>
          <textarea v-else-if="f.type === 'textarea'" :id="'f-' + f.path" :value="val(f)" :rows="f.rows || 3" @input="upd(f, $event.target.value)" />
          <div v-else-if="f.generate" class="flex gap-1.5">
            <input :id="'f-' + f.path" :value="val(f)" placeholder="INV-20261006-1" @input="upd(f, $event.target.value)" />
            <button type="button" class="btn btn-secondary !px-2.5" title="Generate next document number" data-test="gen-number" @click="emit('generate-number')">✨</button>
          </div>
          <input v-else-if="f.type === 'number' && f.min !== undefined" :id="'f-' + f.path" type="number" :min="f.min" :max="f.max" :step="f.step" :value="val(f)" @input="upd(f, $event.target.value === '' ? 0 : Number($event.target.value))" />
          <input v-else :id="'f-' + f.path" :type="f.type === 'date' ? 'date' : 'text'" :maxlength="f.maxlength" :value="val(f)" @input="upd(f, $event.target.value)" />
        </div>
      </template>
    </div>
  </CollapsibleSection>
</template>
