<script setup lang="ts">
import { computed } from 'vue'
import type { Cell, Field } from '../model.ts'
import { revision, scoped, store } from '../runtime.ts'

const props = defineProps<{ field: Field; modelValue: Cell }>()
const emit = defineEmits<{ 'update:modelValue': [value: Cell] }>()
const options = computed(() => {
  revision.value
  if (props.field.type === 'relation' && props.field.relation && store.registry.has(props.field.relation)) {
    return scoped(store.rows(props.field.relation)).map(row => ({ value: row.id, label: row.title + ' · ' + row.id }))
  }
  return props.field.options?.map(item => typeof item === 'string' ? { label: item, value: item } : item) ?? []
})
const numeric = computed(() => typeof props.modelValue === 'number' ? props.modelValue : undefined)
const stringValue = computed(() => String(props.modelValue ?? ''))
const selection = computed(() => typeof props.modelValue === 'boolean' ? undefined : props.modelValue ?? undefined)
</script>

<template>
  <el-select v-if="field.type === 'select' || (field.type === 'relation' && options.length)"
    :model-value="selection" filterable clearable :placeholder="'请选择' + field.label"
    @update:model-value="emit('update:modelValue', $event)">
    <el-option v-for="option in options" :key="option.value" :label="option.label" :value="option.value" />
  </el-select>
  <el-input-number v-else-if="field.type === 'number' || field.type === 'currency'" :model-value="numeric"
    :min="field.min" :max="field.max" :precision="field.type === 'currency' ? 2 : undefined"
    :step="field.step || 1" controls-position="right" @update:model-value="emit('update:modelValue', $event)" />
  <el-switch v-else-if="field.type === 'switch'" :model-value="Boolean(modelValue)"
    @update:model-value="emit('update:modelValue', Boolean($event))" />
  <el-input v-else :model-value="stringValue" :type="field.type === 'datetime' ? 'datetime-local' : field.type === 'date' ? 'date' : field.type === 'textarea' ? 'textarea' : 'text'"
    :rows="field.type === 'textarea' ? 3 : undefined" :readonly="field.readonly"
    :placeholder="'请输入' + field.label" @update:model-value="emit('update:modelValue', $event)" />
  <small v-if="field.help" class="field-help">{{ field.help }}</small>
</template>
