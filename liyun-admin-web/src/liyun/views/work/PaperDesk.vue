<script setup lang="ts">
import { computed, onMounted, ref } from 'vue'
import { ElMessage, ElMessageBox } from 'element-plus'
import type { WorkApi } from '../../work.ts'
import ContentWrap from '../../template/ContentWrap.vue'

interface Option {
  id: string
  name: string
  city_id: string
  city_name?: string
  community_name?: string
}
interface Options {
  stores: Option[]
  products: Option[]
  default_terms: string
  max_batch: number
  qrcode: { printable: boolean; warning: string; hint: string }
}
interface Batch {
  id: string
  store_name: string
  product_name: string
  first_serial: string
  last_serial: string
  quantity: number
  redeemed_count: number
  issued_count: number
  void_count: number
  created_at: number
  note: string
}
interface Ticket {
  id: string
  serial: string
  status: string
  status_text: string
  redeemed_by_name?: string
  redeemed_at?: number
  void_reason?: string
}
interface Page<T> {
  items: T[]
  total: number
}

const props = defineProps<{ api: WorkApi }>()
const base = '/admin/paper-tickets'
const choices = ref<Options>(),
  batches = ref<Batch[]>([]),
  active = ref<Batch>(),
  tickets = ref<Ticket[]>([])
const page = ref(1),
  total = ref(0),
  ticketPage = ref(1),
  ticketCount = ref(0),
  search = ref('')
const busy = ref(false),
  error = ref(''),
  edit = ref(false),
  drawer = ref(false)
const currentStore = ref(''),
  product = ref(''),
  quantity = ref(1),
  hotline = ref(''),
  terms = ref(''),
  note = ref('')
const available = computed(
  () =>
    choices.value?.products.filter(
      (p) => p.city_id === choices.value?.stores.find((s) => s.id === currentStore.value)?.city_id
    ) ?? []
)
let issueKey = ''
const time = (seconds: number) => new Date(seconds * 1000).toLocaleString('zh-CN', { hour12: false })
const printLink = (batch: Batch) =>
  '/mall-api' + base + '/batches/' + encodeURIComponent(batch.id) + '/print?layout=ticket'
async function run(fn: () => Promise<void>) {
  if (busy.value) return
  busy.value = true
  error.value = ''
  try {
    await fn()
  } catch (e) {
    if (e instanceof Error) {
      error.value = e.message
      ElMessage.error(e.message)
    }
  } finally {
    busy.value = false
  }
}
async function list(number = 1) {
  const result = await props.api<Page<Batch>>(base + '/batches?page_size=10&page=' + number)
  batches.value = result.items
  total.value = result.total
  page.value = number
}
async function load() {
  const data = await props.api<Options>(base + '/options')
  choices.value = data
  await list()
}
function begin() {
  currentStore.value = choices.value?.stores[0]?.id || ''
  product.value = available.value[0]?.id || ''
  terms.value = choices.value?.default_terms || ''
  quantity.value = 1
  hotline.value = ''
  note.value = ''
  issueKey = crypto.randomUUID()
  edit.value = true
}
function create() {
  void run(async () => {
    if (!currentStore.value || !product.value || !quantity.value) throw Error('请选择门店、商品和张数')
    const merchant = choices.value?.stores.find((s) => s.id === currentStore.value)?.name
    const goods = available.value.find((p) => p.id === product.value)?.name
    const payload = {
      store_id: currentStore.value,
      product_id: product.value,
      quantity: quantity.value,
      hotline: hotline.value.trim(),
      terms: terms.value.trim(),
      note: note.value.trim(),
      idempotency_key: issueKey,
    }
    await ElMessageBox.confirm([merchant, goods, quantity.value + ' 张'].join(' · '), '确认发放纸票', {
      confirmButtonText: '确认发放',
      cancelButtonText: '返回核对',
      type: 'warning',
    })
    const batch = await props.api<Batch>(base + '/batches', payload)
    edit.value = false
    ElMessage.success('已生成 ' + batch.quantity + ' 张水票')
    await list()
    await detail(batch)
  })
}
async function detail(row: Batch, n = 1, q = '') {
  const params = new URLSearchParams({ batch_id: row.id, page: String(n), page_size: '20', q: q.trim() })
  const result = await props.api<Page<Ticket>>(base + '?' + params)
  tickets.value = result.items
  ticketCount.value = result.total
  active.value = row
  ticketPage.value = n
  search.value = q
  drawer.value = true
}
function queryTicket(n = 1) {
  if (active.value) void run(() => detail(active.value!, n, search.value))
}
function invalidate(row: Ticket) {
  void run(async () => {
    const batch = active.value
    if (!batch || row.status !== 'issued') return
    const { value } = await ElMessageBox.prompt(
      '仅作废 ' + row.serial + '。票据将无法继续使用。',
      '作废水票',
      {
        inputPlaceholder: '请填写作废原因',
        inputValidator: (v: string) =>
          (!!v && v.trim().length >= 2 && v.trim().length <= 200) || '请输入 2 至 200 个字',
        confirmButtonText: '确认作废',
        cancelButtonText: '取消',
        type: 'warning',
      }
    )
    await props.api(base + '/' + encodeURIComponent(row.id) + '/void', { reason: value.trim() })
    ElMessage.success('该张水票已作废')
    await list(page.value)
    await detail(batches.value.find((b) => b.id === batch.id) ?? batch, ticketPage.value, search.value)
  })
}
onMounted(() => run(load))
</script>
<template>
  <ContentWrap title="纸质水票">
    <div class="tools">
      <div>
        <b>一票一桶 · 门店核销</b>
        <p>按门店与商品生成连续票号。核销后可查到办理人和时间。</p>
      </div>
      <div>
        <el-button :disabled="busy" @click="run(load)">刷新批次</el-button>
        <el-button type="primary" :disabled="busy || !choices?.stores.length" @click="begin"
          >发放纸票</el-button
        >
      </div>
    </div>
    <el-alert v-if="error && !edit" :title="error" type="error" :closable="false" />
    <el-alert
      v-if="choices?.qrcode.warning"
      :title="choices.qrcode.warning"
      type="warning"
      :closable="false"
    />
    <el-alert v-else-if="choices?.qrcode.hint" :title="choices.qrcode.hint" type="info" :closable="false" />
    <el-table v-loading="busy && !edit && !drawer" :data="batches" row-key="id" empty-text="暂无发放记录">
      <el-table-column label="发放门店" min-width="195">
        <template #default="{ row }"
          ><b>{{ row.store_name }}</b>
          <p>{{ row.product_name }}</p></template
        >
      </el-table-column>
      <el-table-column label="票号与发放时间" min-width="226">
        <template #default="{ row }"
          >{{ row.first_serial }} 至 {{ row.last_serial }}
          <p>{{ time(row.created_at) }}</p></template
        >
      </el-table-column>
      <el-table-column label="总张数" prop="quantity" width="78" />
      <el-table-column label="未使用" prop="issued_count" width="78" />
      <el-table-column label="已核销" prop="redeemed_count" width="78" />
      <el-table-column label="已作废" prop="void_count" width="78" />
      <el-table-column label="操作" width="180" fixed="right">
        <template #default="{ row }">
          <el-button link type="primary" :disabled="busy" @click="run(() => detail(row))"
            >票据明细</el-button
          >
          <a
            v-if="choices?.qrcode.printable && row.issued_count"
            :href="printLink(row)"
            target="_blank"
            rel="noopener noreferrer"
            >双联打印</a
          >
        </template>
      </el-table-column>
    </el-table>
    <el-pagination
      v-if="total > 10"
      :current-page="page"
      :total="total"
      :page-size="10"
      layout="prev,pager,next"
      @current-change="(n:number)=>run(()=>list(n))"
    />
  </ContentWrap>
  <el-dialog
    v-model="edit"
    title="新建水票批次"
    width="min(520px,94vw)"
    :close-on-click-modal="false"
    :show-close="!busy"
  >
    <el-form v-if="choices" :disabled="busy" label-position="top">
      <el-form-item label="发放门店"
        ><el-select v-model="currentStore" filterable @change="product = available[0]?.id || ''">
          <el-option
            v-for="s in choices.stores"
            :key="s.id"
            :value="s.id"
            :label="[s.city_name, s.name].join(' · ')"
          /> </el-select
      ></el-form-item>
      <el-form-item label="兑换商品"
        ><el-select v-model="product" placeholder="当前城市没有可用商品">
          <el-option v-for="p in available" :key="p.id" :value="p.id" :label="p.name" /> </el-select
      ></el-form-item>
      <el-form-item label="水票张数"
        ><el-input-number v-model="quantity" :min="1" :max="choices.max_batch" :precision="0"
      /></el-form-item>
      <el-form-item label="订水热线"
        ><el-input v-model="hotline" maxlength="40" placeholder="选填，印在票面上"
      /></el-form-item>
      <el-form-item label="使用须知"
        ><el-input type="textarea" :rows="3" maxlength="600" v-model="terms"
      /></el-form-item>
      <el-form-item label="内部备注"
        ><el-input v-model="note" maxlength="200" placeholder="仅后台可见"
      /></el-form-item>
    </el-form>
    <el-alert v-if="error" :title="error" type="error" :closable="false" />
    <template #footer>
      <el-button :disabled="busy" @click="edit = false">取消</el-button>
      <el-button type="primary" :loading="busy" @click="create">生成水票</el-button>
    </template>
  </el-dialog>
  <el-drawer v-model="drawer" title="票据明细" size="min(710px,95vw)">
    <template v-if="active">
      <b>{{ active.store_name }} · {{ active.product_name }}</b>
      <p>
        共 {{ active.quantity }} 张　未使用 {{ active.issued_count }} 张　已核销
        {{ active.redeemed_count }} 张　已作废 {{ active.void_count }} 张
      </p>
      <p v-if="active.note">{{ active.note }}</p>
      <div class="tools">
        <el-input
          v-model="search"
          maxlength="40"
          placeholder="输入票号"
          clearable
          @keyup.enter="queryTicket()"
        />
        <el-button type="primary" :disabled="busy" @click="queryTicket()">查询票号</el-button>
      </div>
      <el-table v-loading="busy" :data="tickets" row-key="id">
        <el-table-column label="票号" prop="serial" width="145" />
        <el-table-column label="状态" prop="status_text" width="100" />
        <el-table-column label="核销记录 / 作废原因" min-width="172">
          <template #default="{ row }">
            <template v-if="row.redeemed_at"
              >{{ row.redeemed_by_name }}
              <p>{{ time(row.redeemed_at) }}</p></template
            >
            <template v-else>{{ row.void_reason || '—' }}</template>
          </template>
        </el-table-column>
        <el-table-column label="操作" width="82"
          ><template #default="{ row }">
            <el-button
              v-if="row.status === 'issued'"
              type="danger"
              link
              :disabled="busy"
              @click="invalidate(row)"
              >作废</el-button
            >
          </template></el-table-column
        >
      </el-table>
      <el-pagination
        v-if="ticketCount > 20"
        :total="ticketCount"
        :page-size="20"
        :current-page="ticketPage"
        layout="prev,pager,next"
        @current-change="queryTicket"
      />
    </template>
  </el-drawer>
</template>
<style scoped>
.tools {
  display: flex;
  align-items: center;
  justify-content: space-between;
  gap: 16px;
  margin-bottom: 16px;
}
.tools p,
p {
  font-size: 13px;
  color: #697d8a;
  line-height: 1.55;
  margin: 5px 0;
  overflow-wrap: anywhere;
}
.el-alert,
.el-table {
  margin-bottom: 18px;
}
a {
  color: var(--el-color-primary);
  text-decoration: none;
  font-size: 14px;
  margin-left: 12px;
}
.el-pagination {
  justify-content: flex-end;
}
</style>
