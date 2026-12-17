<script setup lang="ts">
import { computed, onMounted, ref, shallowRef } from 'vue'
import { Refresh } from '@element-plus/icons-vue'
import { kinds, type WorkApi } from '../../work.ts'
import ContentWrap from '../../template/ContentWrap.vue'

const { api } = defineProps<{ api: WorkApi }>()
const columns = [
  ['total', '全部'],
  ['running', '审批中'],
  ['revision', '待补件'],
  ['approved', '已通过'],
  ['rejected', '已驳回'],
  ['withdrawn', '已撤回'],
] as const
type Metric = (typeof columns)[number][0]
type Row = { kind: string } & Record<Metric, number>
type Department = { period: string; department: string; rows: Row[] }
const report = shallowRef<Department>()
const error = ref('')
const busy = ref(false)
const metrics = computed(() =>
  columns.map(([key, label]) => ({
    key,
    label,
    value: report.value?.rows.reduce((n, row) => n + row[key], 0) || 0,
  }))
)

async function refresh() {
  if (busy.value) return
  busy.value = true
  error.value = ''
  report.value = undefined
  try {
    const result = await api<{ department_report?: Department }>('/work/summary?dashboard=true')
    if (!result.department_report) throw new Error('当前账号未开通部门概览')
    report.value = result.department_report
  } catch (e) {
    error.value = e instanceof Error ? e.message : '获取概览失败，请重试'
  } finally {
    busy.value = false
  }
}
onMounted(refresh)
</script>
<template>
  <ContentWrap title="部门概览">
    <div class="scope-row">
      <div>
        <b v-if="report">{{ report.department }} · {{ report.period }}</b>
        <p>按申请发起月份统计所属城市和本部门的件数。仅展示汇总，不提供申请人、金额及附件。</p>
      </div>
      <el-button :loading="busy" :icon="Refresh" @click="refresh">刷新概览</el-button>
    </div>
    <el-alert v-if="error" type="warning" :closable="false" :title="error" />
    <template v-if="report">
      <div class="department-stats">
        <el-statistic v-for="m in metrics" :key="m.key" :title="m.label" :value="m.value" />
      </div>
      <el-table :data="report.rows" row-key="kind" stripe empty-text="本部门本月暂无申请">
        <el-table-column label="申请类型" min-width="110">
          <template #default="{ row }">{{ kinds[row.kind] || '其他' }}</template>
        </el-table-column>
        <el-table-column
          v-for="[key, label] in columns"
          :key="key"
          :prop="key"
          :label="label"
          align="right"
          min-width="95"
        />
      </el-table>
    </template>
  </ContentWrap>
</template>
<style scoped>
.scope-row {
  display: flex;
  justify-content: space-between;
  align-items: center;
  flex-wrap: wrap;
  gap: 12px;
}
.scope-row p {
  font-size: 14px;
  color: var(--el-text-color-regular);
  line-height: 1.6;
  margin: 6px 0;
}
.department-stats {
  display: grid;
  grid-template-columns: repeat(auto-fit, minmax(125px, 1fr));
  gap: 12px;
  margin: 18px 0;
}
.department-stats > * {
  padding: 15px;
  border: 1px solid var(--el-border-color-lighter);
  border-radius: 12px;
}
.department-stats > *:first-child {
  background: var(--el-color-success-light-9);
}
</style>
