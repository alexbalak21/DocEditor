<script setup>
import { useUi } from '../stores/ui'
import ModalBox from './ModalBox.vue'
const ui = useUi()
</script>
<template>
  <ModalBox v-if="ui.confirmState" :title="ui.confirmState.title" width="max-w-md" @close="ui.answer(false)">
    <p class="whitespace-pre-line text-ui-soft">{{ ui.confirmState.message }}</p>
    <template #footer>
      <button class="btn btn-secondary" @click="ui.answer(false)">Cancel</button>
      <button class="btn" :class="ui.confirmState.danger ? 'btn-danger' : 'btn-primary'" data-test="confirm-ok" @click="ui.answer(true)">{{ ui.confirmState.okLabel }}</button>
    </template>
  </ModalBox>
</template>
