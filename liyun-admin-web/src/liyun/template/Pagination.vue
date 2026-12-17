<!-- Adapted from Yudao Pagination (MIT), upstream 09932226. -->
<script setup lang="ts">
import { computed } from 'vue'
import { ElPagination } from 'element-plus'
const props = withDefaults(defineProps<{ total: number; page?: number; limit?: number; pagerCount?: number }>(), {
  page: 1,
  limit: 20,
  pagerCount: 7
})
const emit = defineEmits<{ 'update:page': [number]; 'update:limit': [number] }>()
const currentPage = computed({ get: () => props.page, set: (value) => emit('update:page', value) })
const pageSize = computed({ get: () => props.limit, set: (value) => {
  emit('update:limit', value)
  emit('update:page', 1)
} })
</script>

<template>
  <ElPagination v-show="total > 0" v-model:current-page="currentPage" v-model:page-size="pageSize"
    background :page-sizes="[10, 20, 30, 50, 100]" :pager-count="pagerCount" :total="total"
    layout="total, sizes, prev, pager, next, jumper" />
</template>
