<script setup lang="ts">
import { computed, ref, shallowRef } from 'vue'
import { ElMessage, ElMessageBox } from 'element-plus'
import { Search } from '@element-plus/icons-vue'
import {
  dutyNames,
  officeAccess,
  money,
  names,
  toCents,
  type Budget,
  type WorkApi,
  type WorkPerson,
} from '../../work.ts'
import ContentWrap from '../../template/ContentWrap.vue'
import StaffCreate from './StaffCreate.vue'

const props = defineProps<{ api: WorkApi; person: WorkPerson }>()
const username = ref(''),
  department = ref(''),
  duties = ref<string[]>([])
const preview = computed(() => officeAccess(duties.value))
const busy = ref(false),
  employee = shallowRef<WorkPerson>(),
  balance = shallowRef<Budget>()
const period = ref(new Date(Date.now() + 28800000).toISOString().slice(0, 7)),
  amount = ref('')
const error = ref(''),
  problem = ref('')
const editable = computed(() => employee.value?.city_id && employee.value.id !== props.person.id)
const total = computed(() =>
  balance.value ? balance.value.limit_cents - balance.value.held_cents - balance.value.used_cents : 0
)
function clear() {
  employee.value = undefined
  balance.value = undefined
  duties.value = []
  amount.value = ''
  error.value = ''
  department.value = ''
  problem.value = ''
}
async function budget() {
  const staff = employee.value
  if (!staff?.city_id || !staff.department) return
  balance.value = undefined
  amount.value = ''
  problem.value = ''
  const params = new URLSearchParams({
    period: period.value,
    department: staff.department,
    city_id: staff.city_id,
  })
  try {
    balance.value = await props.api<Budget>('/work/budget?' + params)
  } catch (err) {
    problem.value = err instanceof Error ? err.message : '未能读取预算，请刷新'
  }
}
async function setEmployee(data: WorkPerson) {
  employee.value = data
  department.value = data.department || ''
  duties.value = [...data.duties]
  balance.value = undefined
  amount.value = ''
  await budget()
}
async function run(job: () => Promise<void>) {
  if (busy.value) return
  busy.value = true
  error.value = ''
  try {
    await job()
  } catch (err) {
    if (err instanceof Error) error.value = err.message
  } finally {
    busy.value = false
  }
}
function lookup() {
  void run(async () => {
    clear()
    if (!username.value.trim()) throw new Error('请输入员工登录账号')
    await setEmployee(
      await props.api<WorkPerson>('/work/staff?username=' + encodeURIComponent(username.value.trim()))
    )
  })
}
function showCreated(value: string) {
  username.value = value
  lookup()
}
function saveRoles() {
  void run(async () => {
    if (!employee.value || !editable.value) return
    const payload = { department: department.value.trim(), duties: duties.value.slice() }
    if (payload.duties.length && !payload.department) throw new Error('请输入部门名称')
    const label = payload.duties.map((d) => dutyNames[d]).join('、')
    await ElMessageBox.confirm(
      employee.value.name + ' · ' + (label ? payload.department + ' · ' + label : '撤销全部内部岗位'),
      '确认变更岗位',
      { confirmButtonText: '保存变更', cancelButtonText: '取消', type: 'warning' }
    )
    const updated = await props.api<WorkPerson>(
      '/work/staff/' + encodeURIComponent(employee.value.id),
      payload,
      'PUT'
    )
    await setEmployee(updated)
    ElMessage.success('岗位已更新')
  })
}
function saveLimit() {
  void run(async () => {
    const target = employee.value
    if (!target || !balance.value) return
    const limit = toCents(amount.value)
    const payload = {
      department: target.department,
      city_id: target.city_id,
      period: period.value,
      limit_cents: limit,
    }
    await ElMessageBox.confirm(
      period.value + ' · ' + target.department + ' 的月度预算将设为 ' + money(limit),
      '确认修改部门预算',
      { confirmButtonText: '设置额度', cancelButtonText: '取消', type: 'warning' }
    )
    balance.value = await props.api<Budget>('/work/budget', payload, 'PUT')
    amount.value = ''
    ElMessage.success('预算已更新')
  })
}
</script>
<template>
  <ContentWrap title="查找员工">
    <form class="lookup" @submit.prevent="lookup">
      <el-input
        v-model="username"
        :disabled="busy"
        @input="clear"
        maxlength="64"
        clearable
        placeholder="输入员工登录账号"
      />
      <el-button type="primary" native-type="submit" :loading="busy" :icon="Search">查询员工</el-button>
      <StaffCreate :api="api" @created="showCreated" />
    </form>
    <el-alert v-if="error" type="error" :title="error" :closable="false" />
  </ContentWrap>
  <div v-if="employee" class="staff-grid">
    <ContentWrap title="内部岗位">
      <h3>{{ employee.name }}</h3>
      <p>{{ employee.city_id || '未绑定城市' }} · {{ names(employee) }}</p>
      <el-alert
        v-if="!editable"
        :title="employee.id === person.id ? '不允许为本人调整岗位' : '请先绑定员工所属城市'"
        type="info"
        :closable="false"
      />
      <template v-else>
        <el-input v-model="department" :disabled="busy" placeholder="输入部门全称" maxlength="80" />
        <el-checkbox-group v-model="duties" :disabled="busy" class="duties">
          <el-checkbox v-for="(name, key) in dutyNames" :key="key" :value="key">{{ name }}</el-checkbox>
        </el-checkbox-group>
        <div class="mobile-grants">
          <strong>小程序办公入口</strong>
          <div class="grant-tags">
            <el-tag v-for="label in preview.links" :key="label" type="success">{{ label }}</el-tag>
            <span v-if="!preview.links.length">未分配内部办公入口</span>
          </div>
          <p v-if="duties.includes('city_lead')">
            城市负责人可处理所属城市、本部门的部门审批，并查看本月部门概览。
          </p>
          <p v-if="duties.includes('observer')">
            业务查阅员仅查看本月部门汇总。多岗权限会叠加，若只需查阅，请仅勾选该岗位。
          </p>
          <p>门店、商家、骑手身份及渠道资格由业务账号另行管理。</p>
        </div>
        <el-button :type="duties.length ? 'primary' : 'danger'" :loading="busy" @click="saveRoles">{{
          duties.length ? '保存岗位' : '撤销全部内部岗位'
        }}</el-button>
      </template>
    </ContentWrap>
    <ContentWrap title="月度预算">
      <template v-if="employee.department && employee.city_id">
        <h3>{{ employee.department }}</h3>
        <p>按已保存的部门设置月度总额，适用于报销和采购。</p>
        <el-date-picker
          v-model="period"
          :disabled="busy"
          :clearable="false"
          type="month"
          value-format="YYYY-MM"
          @change="run(budget)"
        />
        <el-alert v-if="problem" :title="problem" type="error" :closable="false" />
        <template v-else-if="balance">
          <dl>
            <dt>月度总额</dt>
            <dd>{{ balance.configured ? money(balance.limit_cents) : '未设置' }}</dd>
            <dt>已使用</dt>
            <dd>{{ money(balance.used_cents) }}</dd>
            <dt>审批占用</dt>
            <dd>{{ money(balance.held_cents) }}</dd>
            <dt>可用额度</dt>
            <dd>{{ money(total) }}</dd>
          </dl>
          <el-input
            v-model="amount"
            :disabled="busy"
            inputmode="decimal"
            maxlength="13"
            placeholder="新预算总额（元）"
          />
          <el-button type="primary" style="margin-top: 16px" :loading="busy" @click="saveLimit"
            >设置部门预算</el-button
          >
        </template>
      </template>
      <el-empty v-else description="请先保存所属城市和部门" />
    </ContentWrap>
  </div>
</template>
<style scoped>
.lookup {
  display: flex;
  gap: 12px;
  max-width: 530px;
}
.staff-grid {
  display: grid;
  grid-template-columns: 1.25fr 1fr;
  gap: 15px;
  margin-top: 16px;
}
h3 {
  margin: 0 0 8px;
}
p {
  color: #62786f;
  font-size: 13px;
  margin: 6px 0 18px;
  line-height: 1.65;
  overflow-wrap: anywhere;
}
.mobile-grants {
  margin: 16px 0;
  padding: 14px 16px;
  background: var(--el-fill-color-lighter);
  border-radius: 10px;
  line-height: 1.65;
  font-size: 14px;
}
.mobile-grants p {
  margin: 5px 0;
  color: var(--el-text-color-regular);
}
.grant-tags {
  display: flex;
  flex-wrap: wrap;
  gap: 8px;
  margin: 10px 0;
}
.duties {
  display: grid;
  grid-template-columns: repeat(auto-fit, minmax(132px, 1fr));
  gap: 4px;
  margin: 15px 0;
}
.duties label {
  margin-right: 6px;
}
dl {
  display: grid;
  grid-template-columns: 1fr 1fr;
  gap: 14px;
  font-size: 14px;
  margin: 20px 0;
}
dd {
  text-align: right;
  font-weight: 600;
  font-variant-numeric: tabular-nums;
}
.el-alert {
  margin-top: 16px;
}
@media (max-width: 960px) {
  .staff-grid {
    grid-template-columns: 1fr;
  }
}
</style>
