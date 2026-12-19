<script setup lang="ts">
import { onMounted, ref } from 'vue'
import { ElMessage } from 'element-plus'
import type { WorkApi } from '../../work.ts'

type Action = 'approve' | 'reject' | 'return'
interface Application {
  id: string
  version: number
  name: string
  registration_no: string
  legal_name: string
  phone: string
  city_id: string
  address: string
  license_id: string
  status: string
  updated_at: number
  merchant_id?: string
  history: { action: string; version: number; note: string; created_at: number }[]
}
interface ReviewResult {
  application: Application
  account?: { temporary_password: string; user: { username: string } }
}
const props = defineProps<{ api: WorkApi }>()
const states: Record<string, string> = {pending:'待审核', revision:'待补件', approved:'已通过', rejected:'已驳回'}
const events: Record<string, string> = {submit:'提交', resubmit:'补件重提', approve:'通过', return:'退回补件', reject:'驳回'}
const status = ref('pending'), rows = ref<Application[]>([]), page = ref(1), total = ref(0)
const selected = ref<Application>(), loading = ref(false), saving = ref(false)
const action = ref<Action>('return'), note = ref(''), username = ref('')
const account = ref<ReviewResult['account']>()
const error = ref('')
const time = (value:number) => new Date(1000*value).toLocaleString('zh-CN')
function open(row:Application) {
  selected.value=row
  action.value='return'
  note.value=''
  username.value=''
}
async function load(p=1) {
  if (loading.value) return
  loading.value=true
  error.value=''
  rows.value=[]
  total.value=0
  page.value=p
  try {
    const result=await props.api<{items:Application[];total:number}>(
      '/admin/merchant-applications?status='+status.value+'&page='+p+'&page_size=20')
    rows.value=result.items
    total.value=result.total
    if (!result.items.length && p>1 && result.total>0) {
      loading.value=false
      await load(Math.ceil(result.total/20))
    }
  } catch(e) {
    error.value=e instanceof Error?e.message:'读取入驻资料失败'
  } finally { loading.value=false }
}
async function decide() {
  const row=selected.value
  if (!row || row.status!=='pending' || saving.value) return
  const kind=action.value
  if (kind!=='approve' && !note.value.trim()) return ElMessage.warning('请写明补件要求或驳回原因')
  if (kind==='approve' && username.value.trim().length<3) return ElMessage.warning('请填写商户登录名')
  saving.value=true
  try {
    const result=await props.api<ReviewResult>('/admin/merchant-applications/'+encodeURIComponent(row.id)+'/decision',{
      action:kind, version:row.version, note:note.value.trim(),
      ...(kind==='approve'?{username:username.value.trim()}:{}),
    })
    selected.value=undefined
    account.value=result.account
    ElMessage.success('已记录审核结果')
    await load(page.value)
  } catch(e) {
    ElMessage.error(e instanceof Error?e.message:'审核未完成')
    if ((e as {code?:string})?.code==='STALE') {
      selected.value=undefined
      await load(page.value)
    }
  } finally { saving.value=false }
}
onMounted(()=>load())
</script>
<template>
  <section class="onboarding">
    <div class="tools">
      <el-select v-model="status" aria-label="申请状态" style="width:160px" :disabled="loading" @change="load(1)">
        <el-option label="全部状态" value="" />
        <el-option v-for="(label,key) in states" :key="key" :label="label" :value="key" />
      </el-select>
      <el-button :loading="loading" @click="load(page)">刷新申请</el-button>
    </div>
    <el-alert v-if="error" :title="error" type="error" :closable="false" />
    <el-table :data="rows" v-loading="loading" row-key="id" empty-text="此状态下暂无申请">
      <el-table-column label="商家名称" prop="name" min-width="155" />
      <el-table-column label="登记号" prop="registration_no" min-width="190" />
      <el-table-column label="状态" width="95"><template #default="{row}">{{states[row.status]}}</template></el-table-column>
      <el-table-column label="最近更新" min-width="175"><template #default="{row}">{{time(row.updated_at)}}</template></el-table-column>
      <el-table-column label="操作" fixed="right" width="100">
        <template #default="{row}"><el-button text type="primary" @click="open(row)">{{row.status==='pending'?'审核资料':'查看详情'}}</el-button></template>
      </el-table-column>
    </el-table>
    <el-pagination v-if="total>20" :current-page="page" :total="total" :page-size="20" :disabled="loading" layout="prev,pager,next" @current-change="load" />
    <el-dialog :model-value="!!selected" title="商家入驻资料" width="min(94vw, 640px)" :close-on-click-modal="false" :show-close="!saving" :close-on-press-escape="!saving" @close="selected=undefined">
      <template v-if="selected">
        <h3>{{selected.name}} · {{states[selected.status]}}</h3>
        <p>申请编号 {{selected.id}}　版本 {{selected.version}}</p>
        <p>登记号 {{selected.registration_no}}</p>
        <p>法定代表人 {{selected.legal_name}}　联系电话 {{selected.phone}}</p>
        <p>经营地址 {{selected.address}}　城市 {{selected.city_id}}</p>
        <a :href="'/mall-api/media/'+encodeURIComponent(selected.license_id)" target="_blank" rel="noopener noreferrer">查看本次申请的营业执照</a>
        <p v-if="selected.merchant_id">商户编号 {{selected.merchant_id}}</p>
        <ol><li v-for="h in selected.history" :key="h.version">{{time(h.created_at)}}　{{events[h.action] || h.action}}　{{h.note}}</li></ol>
        <el-form v-if="selected.status==='pending'" label-position="top" :disabled="saving" @submit.prevent="decide">
          <el-radio-group v-model="action"><el-radio value="return">退回补件</el-radio><el-radio value="reject">驳回</el-radio><el-radio value="approve">通过并开户</el-radio></el-radio-group>
          <el-form-item v-if="action==='approve'" label="新商户登录名"><el-input v-model="username" maxlength="64" /></el-form-item>
          <el-form-item label="审核意见"><el-input v-model="note" type="textarea" maxlength="500" :rows="3" show-word-limit /></el-form-item>
          <el-button type="primary" :loading="saving" native-type="submit">确认{{events[action]}}</el-button>
        </el-form>
      </template>
    </el-dialog>
    <el-dialog :model-value="!!account" title="商家账号已建立" width="min(94vw, 460px)" :close-on-click-modal="false" :close-on-press-escape="false" @close="account=undefined">
      <template v-if="account">
        <p>登录名 {{account.user.username}}</p>
        <p>临时密码 <code>{{account.temporary_password}}</code></p>
        <p>仅本次显示，请通过受控方式交付商户，首次登录后修改密码。</p>
        <el-button type="primary" @click="account=undefined">已妥善交付</el-button>
      </template>
    </el-dialog>
  </section>
</template>
<style scoped>
.onboarding{padding:16px 0;overflow-wrap:anywhere}.tools{display:flex;gap:10px;margin-bottom:16px}
ol{padding:12px 12px 12px 32px;line-height:1.9;background:#f3f8f7;border-radius:8px}
a{color:#057364}.el-pagination{margin-top:16px}
</style>
