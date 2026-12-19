<script setup lang="ts">
import { onMounted, ref } from 'vue'
import { ElMessage, ElMessageBox } from 'element-plus'
import { type WorkApi, money } from '../../work.ts'
import { type Refund, refundDecision, refundStates } from '../../refundDecision.ts'
import ContentWrap from '../../template/ContentWrap.vue'

const props = defineProps<{ api: WorkApi }>()
const rows = ref<Refund[]>([]), active = ref<Refund>()
const page = ref(1), total = ref(0), filter = ref('requested')
const busy = ref(false), error = ref(''), note = ref(''), compensation = ref('')
async function list(n: number): Promise<void> {
  const query = new URLSearchParams({ status: filter.value, page: String(n), page_size: '20' })
  const result = await props.api<{ items: Refund[], total: number }>('/refunds?' + query)
  if (!result.items.length && n > 1) return list(1)
  page.value = n
  rows.value = result.items
  total.value = result.total
}
async function load(n = 1) {
  if (busy.value) return
  error.value = ''
  busy.value = true
  rows.value = []
  try { await list(n) }
  catch (e) { error.value = e instanceof Error ? e.message : '加载失败，请重试' }
  finally { busy.value = false }
}
function open(row: Refund) {
  note.value = ''
  compensation.value = ''
  active.value = row
}
async function decide(approve: boolean) {
  const row = active.value
  if (busy.value || !row) return
  busy.value = true
  try {
    const body = refundDecision(row, approve, note.value, compensation.value)
    const prompt = approve
      ? '同意退款 ' + money(row.amount_cents) + '，另赔偿 ' + money(body.approved_compensation_cents) + '。提交后将进入退款流程。'
      : '驳回该申请并将处理意见反馈给客户。'
    const confirmed = await ElMessageBox.confirm(prompt, '核对订单 ' + row.order_number, {
      type: 'warning', confirmButtonText: '确认办理', cancelButtonText: '返回核对',
    }).then(() => true, () => false)
    if (!confirmed) return
    const result = await props.api<Refund>('/refunds/' + encodeURIComponent(row.id) + '/decision', body)
    active.value = undefined
    ElMessage.success(refundStates[result.status] || '申请已处理，请核对退款状态')
    rows.value = []
    try { await list(page.value) }
    catch { error.value = '申请已处理，列表刷新失败，请重新加载' }
  } catch (e) {
    ElMessage.error(e instanceof Error ? e.message : '未确认处理结果，请刷新核对')
  } finally { busy.value = false }
}
onMounted(() => load())
</script>

<template>
  <ContentWrap title="退款审核">
    <div class="toolbar">
      <el-select v-model="filter" :disabled="busy" @change="load(1)" style="width: 210px">
        <el-option label="全部状态" value="" />
        <el-option v-for="(name, key) in refundStates" :key="key" :value="key" :label="name" />
      </el-select>
      <el-button :loading="busy" @click="load(page)">刷新进度</el-button>
    </div>
    <el-alert v-if="error" :title="error" type="error" :closable="false" />
    <el-table :data="rows" row-key="id" v-loading="busy" empty-text="暂无退款申请">
      <el-table-column label="订单编号" prop="order_number" min-width="215" />
      <el-table-column label="申请时间" min-width="165">
        <template #default="{ row }">{{ new Date(row.created_at * 1000).toLocaleString('zh-CN') }}</template>
      </el-table-column>
      <el-table-column label="类型" width="100">
        <template #default="{ row }">{{ row.type === 'counterfeit' ? '假货赔付' : '普通退款' }}</template>
      </el-table-column>
      <el-table-column label="申请退款" width="115">
        <template #default="{ row }">{{ money(row.amount_cents) }}</template>
      </el-table-column>
      <el-table-column label="状态" min-width="132">
        <template #default="{ row }">{{ refundStates[row.status] || row.status }}</template>
      </el-table-column>
      <el-table-column label="操作" width="88" fixed="right">
        <template #default="{ row }">
          <el-button type="primary" link @click="open(row)">{{ row.status === 'requested' ? '审核' : '详情' }}</el-button>
        </template>
      </el-table-column>
    </el-table>
    <el-pagination v-if="total > 20" layout="prev,pager,next" :total="total" :page-size="20"
      :current-page="page" :disabled="busy" @current-change="load" />
  </ContentWrap>
  <el-dialog :model-value="!!active" title="核对售后申请" width="min(560px,94vw)"
    :close-on-click-modal="false" :close-on-press-escape="!busy" :show-close="!busy" @close="active = undefined">
    <div v-if="active" class="review">
      <p>订单 {{ active.order_number }}</p>
      <p>售后编号 {{ active.id }}</p>
      <p>原实付 {{ money(active.original_total_cents) }} · 申请退款 {{ money(active.amount_cents) }}</p>
      <p>申请原因 · {{ active.reason }}</p>
      <template v-if="active.status === 'requested'">
        <template v-if="active.type === 'counterfeit'">
          <p>按订单约定可额外赔偿至 {{ money(active.expected_compensation_cents ?? 0) }}</p>
          <el-input v-model="compensation" placeholder="批准赔偿金额（元），不赔偿请填 0" :disabled="busy" />
        </template>
        <el-input v-model="note" type="textarea" maxlength="2000" :rows="4" placeholder="必填，请说明处理依据" :disabled="busy" />
      </template>
      <template v-else>
        <p>处理状态 · {{ refundStates[active.status] || active.status }}</p>
        <p>已批准赔偿 {{ money(active.approved_compensation_cents) }}</p>
        <p>处理意见 · {{ active.note || '暂无' }}</p>
      </template>
    </div>
    <template #footer>
      <template v-if="active?.status === 'requested'">
        <el-button :disabled="busy" @click="decide(false)">驳回申请</el-button>
        <el-button type="primary" :loading="busy" @click="decide(true)">同意退款</el-button>
      </template>
    </template>
  </el-dialog>
</template>
<style scoped>
.toolbar { display: flex; gap: 12px; margin-bottom: 16px; }
.review { display: grid; gap: 12px; overflow-wrap: anywhere; }
.review p { margin: 0; }
</style>
