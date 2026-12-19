<script setup lang="ts">
import { computed, onMounted, ref, shallowRef } from 'vue'
import { Connection, Lock, User, SwitchButton } from '@element-plus/icons-vue'
import { ElMessage } from 'element-plus'
import {
  names,
  officeAccess,
  WorkFailure,
  workApi,
  type WorkApi,
  type WorkPerson,
  type WorkSession,
} from '../work.ts'
import DepartmentBoard from './work/DepartmentBoard.vue'
import ApprovalInbox from './work/ApprovalInbox.vue'
import DispatchBoard from './work/DispatchBoard.vue'
import StaffDesk from './work/StaffDesk.vue'
import RefundDesk from './work/RefundDesk.vue'
import MerchantReview from './work/MerchantReview.vue'
import PaperDesk from './work/PaperDesk.vue'
import FlowSettings from './work/FlowSettings.vue'
import PrivateFiles from './work/PrivateFiles.vue'

const privateLogin = window.isSecureContext && !document.querySelector('meta[name="liyun-sample"]')
const person = shallowRef<WorkPerson>()
const stateKey = 'liyun.work.web.active'
const username = ref(''),
  password = ref(''),
  second = ref(''),
  change = ref(false)
const message = ref(''),
  busy = ref(false),
  tab = ref('')
let csrf = ''
const transport = workApi(() => csrf)
const access = computed(() => {
  const user = person.value,
    roles = user?.duties ?? []
  const entries = []
  const { office, board, station } = officeAccess(roles)
  if (office) entries.push({ value: 'inbox', label: '审批中心' })
  if (board) entries.push({ value: 'board', label: '部门概览' })
  if (station) entries.push({ value: 'station', label: '调度仓储' })
  if (user?.role === 'admin') entries.push({ value: 'admin', label: '岗位与预算' })
  if (user?.role === 'admin') entries.push({ value: 'flows', label: '审批流程' })
  if (user?.role === 'admin') entries.push({ value: 'paper', label: '纸票管理' })
  if (user?.role === 'admin') entries.push({ value: 'merchants', label: '商家入驻' })
  if (user?.role === 'admin') entries.push({ value: 'refunds', label: '退款审核' })
  if (user && (roles.length || user.role === 'admin')) entries.push({ value: 'files', label: '我的文件' })
  return entries
})
function clear() {
  person.value = undefined
  csrf = ''
  password.value = ''
  second.value = ''
  change.value = false
  sessionStorage.removeItem(stateKey)
}
const api: WorkApi = async <T>(path: string, body?: object, method?: 'POST' | 'PUT') => {
  try {
    return await transport<T>(path, body, method)
  } catch (err) {
    if (err instanceof WorkFailure && (err.status === 401 || err.code === 'CSRF')) {
      clear()
      message.value = '登录信息已变化，请重新登录或恢复当前会话。'
    }
    throw err
  }
}
async function signIn(restore = false) {
  if (busy.value) return
  busy.value = true
  message.value = ''
  try {
    if (!window.isSecureContext) throw new Error('请在 HTTPS 或本机环境下登录岗位账号')
    if (change.value) {
      await api('/auth/password', { old_password: password.value, new_password: second.value })
      clear()
      message.value = '密码已修改，请使用新密码登录'
      return
    }
    const session = restore
      ? await api<WorkSession>('/auth/me')
      : await api<WorkSession>('/auth/login', { username: username.value.trim(), password: password.value })
    csrf = session.csrf_token
    change.value = session.user.must_change_password
    if (change.value) return
    person.value = await api<WorkPerson>('/work/me')
    sessionStorage.setItem(stateKey, 'yes')
    tab.value = access.value.some((item) => item.value === 'station')
      ? 'station'
      : access.value[0]?.value || ''
  } catch (err) {
    message.value = err instanceof Error ? err.message : '登录失败，请重试'
  } finally {
    busy.value = false
    password.value = ''
    second.value = ''
  }
}
async function logout() {
  if (busy.value) return
  busy.value = true
  try {
    await api('/auth/logout', {})
    clear()
    username.value = ''
    message.value = ''
  } catch (err) {
    ElMessage.error(err instanceof Error ? err.message : '注销未完成，请重试')
  } finally {
    busy.value = false
  }
}
onMounted(() => {
  if (privateLogin && sessionStorage.getItem(stateKey) === 'yes') void signIn(true)
})
</script>

<template>
  <section class="live-area">
    <header class="page-heading">
      <div>
        <h1>移动协同</h1>
        <p v-if="privateLogin">查看小程序提交的申请和配送任务。办理结果会同步到经办人和申请人的工作台。</p>
        <p v-else>当前为模拟数据，可切换岗位体验审批、配送和核销。在此页面办理的事项仅保存在当前浏览器。</p>
      </div>
      <el-button v-if="person" :icon="SwitchButton" :loading="busy" @click="logout">退出岗位账号</el-button>
    </header>
    <div v-if="!privateLogin" class="office-preview">
      <iframe title="移动岗位工作台" src="/pages/liyun-work/index" />
      <div>
        <el-tag effect="light" round type="success">模拟数据</el-tag>
        <h2>移动岗位工作台</h2>
        <p>在工作台里切换员工、部门主管、财务或骑手等岗位，查看相应的常用操作。</p>
        <p>公开预览使用模拟数据。岗位登录和个人文件区仅在已连接的业务站点开放。</p>
        <a href="/pages/liyun-work/index" target="_blank" rel="noopener">在新窗口打开工作台 ↗</a>
      </div>
    </div>
    <template v-else-if="person">
      <div class="staff-summary">
        <div class="profile-line">
          <span class="initials">{{ person.name.slice(0, 1) }}</span>
          <div>
            <b>{{ person.name }}</b>
            <p>{{ [person.department, names(person)].filter(Boolean).join(' · ') }}</p>
          </div>
        </div>
        <el-radio-group v-if="access.length > 1" v-model="tab">
          <el-radio-button v-for="item in access" :key="item.value" :value="item.value">{{
            item.label
          }}</el-radio-button>
        </el-radio-group>
        <el-tag type="success" round><i class="green-dot"></i>业务后台已连接</el-tag>
      </div>
      <ApprovalInbox v-if="tab === 'inbox'" :api="api" :person="person" />
      <DepartmentBoard v-else-if="tab === 'board'" :api="api" />
      <DispatchBoard v-else-if="tab === 'station'" :api="api" :person="person" />
      <StaffDesk v-else-if="tab === 'admin'" :api="api" :person="person" />
      <FlowSettings v-else-if="tab === 'flows'" :api="api" />
      <MerchantReview v-else-if="tab === 'merchants'" :api="api" />
      <PaperDesk v-else-if="tab === 'paper'" :api="api" />
      <RefundDesk v-else-if="tab === 'refunds'" :api="api" />
      <PrivateFiles v-else-if="tab === 'files'" :api="api" />
      <el-empty v-else description="该账号尚未开通办公岗位。骑手、门店和商家请从小程序办理业务。" />
    </template>
    <form v-else class="sign-in" @submit.prevent="signIn(false)">
      <el-icon :size="26" class="glyph"><Connection /></el-icon>
      <h2>{{ change ? '修改临时密码' : '登录岗位账号' }}</h2>
      <p>仅显示业务后台授权的部门、城市与工作事项。</p>
      <el-input
        v-if="!change"
        v-model="username"
        :prefix-icon="User"
        placeholder="请输入登录账号"
        autocomplete="username"
        maxlength="64"
        size="large"
        required
      />
      <el-input
        v-model="password"
        :prefix-icon="Lock"
        :placeholder="change ? '原密码' : '请输入账号密码'"
        type="password"
        autocomplete="current-password"
        maxlength="128"
        size="large"
        required
        show-password
      />
      <el-input
        v-if="change"
        v-model="second"
        :prefix-icon="Lock"
        type="password"
        placeholder="新密码"
        autocomplete="new-password"
        maxlength="128"
        size="large"
        required
        show-password
      />
      <el-alert v-if="message" :title="message" type="warning" :closable="false" />
      <el-button type="primary" size="large" native-type="submit" :loading="busy">{{
        change ? '确认修改' : '登录移动协同'
      }}</el-button>
      <el-button v-if="!change" link type="primary" :disabled="busy" @click="signIn(true)"
        >恢复当前会话</el-button
      >
      <el-button v-else link type="primary" :disabled="busy" @click="logout">取消并退出</el-button>
    </form>
  </section>
</template>

<style scoped>
.office-preview {
  display: flex;
  gap: clamp(24px, 5vw, 70px);
  justify-content: center;
  align-items: center;
  flex-wrap: wrap;
  padding: 22px;
  background: linear-gradient(125deg,#eaf5ef,#fafdfc 74%);
  border: 1px solid #deeae6;
  border-radius: 12px;
}
.office-preview iframe {
  width: min(394px,100%);
  height: clamp(570px, calc(100dvh - 280px), 824px);
  border: 1px solid #c3dad2;
  border-radius: 22px;
  box-shadow: 0 15px 25px #0b584412;
  background: white;
}
.office-preview div { max-width: 360px; }
.office-preview h2 { margin: 16px 0; font-size: 24px; color: #194a42; }
.office-preview p { margin: 12px 0; color: #526965; line-height: 1.75; }
.office-preview a { display: inline-block; margin-top: 12px; color: #08715e; text-decoration: none; }

.staff-summary,
.profile-line {
  display: flex;
  align-items: center;
  gap: 12px;
}
.staff-summary {
  justify-content: space-between;
  flex-wrap: wrap;
  padding: 16px 19px;
  background: white;
  border-radius: 12px;
  border: 1px solid #dfebe7;
  margin-bottom: 15px;
}
.initials,
.glyph {
  display: grid;
  place-items: center;
  border-radius: 14px;
  width: 45px;
  height: 45px;
  font-weight: 700;
  color: #fff;
  background: #11796e;
}
.glyph.el-icon {
  background: #e1f5ee;
  color: #087869;
  width: 54px;
  height: 54px;
}
.staff-summary p,
.sign-in p {
  font-size: 13px;
  color: #57726d;
  line-height: 1.6;
  margin: 4px 0 0;
}
.green-dot {
  display: inline-block;
  width: 7px;
  height: 7px;
  border-radius: 50%;
  margin-right: 6px;
  background: #0d9977;
}
.sign-in {
  display: grid;
  gap: 16px;
  max-width: 440px;
  margin: clamp(30px, 9vh, 120px) auto;
  padding: 34px;
  border-radius: 18px;
  background: #fff;
  border: 1px solid #dceae5;
  box-shadow: 0 15px 50px #18483b0b;
}
.sign-in h2 {
  font-size: 24px;
  margin: 4px 0 -10px;
  font-weight: 700;
}
.sign-in .el-button {
  margin: 0;
}
</style>
<style>
.live-work-tools {
  display: flex;
  align-items: center;
  justify-content: space-between;
  flex-wrap: wrap;
  gap: 12px;
  margin: 0 0 14px;
}
.live-work-tools .el-input {
  width: min(270px, 100%);
}
.live-work-tools .el-button {
  margin: 0;
}
.live-page {
  margin: 16px 0 0;
  display: flex;
  align-items: center;
  justify-content: flex-end;
  gap: 10px;
  font-size: 13px;
  color: #547168;
}
.live-page .el-button {
  margin: 0;
}
.work-detail .el-drawer__header {
  color: #163a34;
  font-weight: 700;
  margin-bottom: 0;
}
.work-detail .el-descriptions {
  margin-bottom: 16px;
}
.work-detail h3 {
  font-size: 15px;
  margin: 20px 0 12px;
}
.work-detail p {
  margin: 6px 0;
  white-space: pre-wrap;
  overflow-wrap: anywhere;
  line-height: 1.65;
}
.work-detail small {
  font-size: 12px;
  font-weight: 500;
  color: #627b72;
}
.work-detail .el-textarea {
  margin-bottom: 14px;
}
</style>
