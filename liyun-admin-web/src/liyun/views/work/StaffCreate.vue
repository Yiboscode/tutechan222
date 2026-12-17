<script setup lang="ts">
import { onBeforeUnmount, ref } from 'vue'
import { ElMessage } from 'element-plus'
import type { WorkApi } from '../../work.ts'

const props = defineProps<{ api: WorkApi }>()
const emit = defineEmits<{ created: [username: string] }>()
const dialog = ref(false),
  busy = ref(false),
  error = ref(''),
  temporary = ref('')
const account = ref({ name: '', username: '', role: 'user', city_id: '' })
const cities = ref<{ id: string; name: string }[]>([])
let closed = false
onBeforeUnmount(() => {
  closed = true
  temporary.value = ''
})
async function start() {
  if (busy.value) return
  busy.value = true
  try {
    cities.value = (await props.api<{ items: { id: string; name: string }[] }>('/cities')).items
    if (!cities.value.length) throw new Error('暂无已开通的城市')
    account.value = { name: '', username: '', role: 'user', city_id: cities.value[0].id }
    temporary.value = ''
    error.value = ''
    dialog.value = true
  } catch (e) {
    ElMessage.error(e instanceof Error ? e.message : '读取城市失败')
  } finally {
    busy.value = false
  }
}
function finish() {
  if (busy.value) return
  const created = !!temporary.value
  temporary.value = ''
  dialog.value = false
  if (created) emit('created', account.value.username.trim())
}
async function submit() {
  if (busy.value || temporary.value) return
  const data = {
    ...account.value,
    username: account.value.username.trim(),
    name: account.value.name.trim(),
  }
  if (!data.name || data.username.length < 3) {
    error.value = '请填写姓名和至少三位的登录账号'
    return
  }
  busy.value = true
  error.value = ''
  try {
    const saved = await props.api<{ temporary_password: string }>('/admin/users', data)
    if (!closed) temporary.value = saved.temporary_password
  } catch (e) {
    error.value = e instanceof Error ? e.message : '账号创建失败'
  } finally {
    busy.value = false
  }
}
</script>
<template>
  <el-button :disabled="busy" @click="start">新增员工或骑手</el-button>
  <el-dialog
    :model-value="dialog"
    :title="temporary ? '账号已创建' : '新增员工或骑手'"
    width="min(470px, 94vw)"
    :close-on-click-modal="false"
    :close-on-press-escape="false"
    :show-close="!busy"
    destroy-on-close
    @close="finish"
  >
    <template v-if="temporary">
      <el-alert
        type="warning"
        title="仅在此处显示一次，请单独交给本人。首次登录须修改密码。"
        :closable="false"
      />
      <p>登录账号　{{ account.username }}</p>
      <p>
        临时密码　<code class="issued-code">{{ temporary }}</code>
      </p>
    </template>
    <el-form v-else :model="account" label-position="top" @submit.prevent="submit" :disabled="busy">
      <el-form-item label="账号用途">
        <el-radio-group v-model="account.role">
          <el-radio-button value="user">内部员工</el-radio-button>
          <el-radio-button value="rider">配送骑手</el-radio-button>
        </el-radio-group>
      </el-form-item>
      <el-form-item label="登录账号"
        ><el-input v-model="account.username" placeholder="新登录账号，至少 3 个字符" maxlength="64"
      /></el-form-item>
      <el-form-item label="姓名"
        ><el-input v-model="account.name" maxlength="100" placeholder="员工姓名"
      /></el-form-item>
      <el-form-item label="所属城市">
        <el-select v-model="account.city_id">
          <el-option v-for="c in cities" :key="c.id" :label="c.name" :value="c.id" />
        </el-select>
      </el-form-item>
      <el-alert
        type="info"
        :closable="false"
        :title="
          account.role === 'rider' ? '骑手可以接取本城任务并核销水票。' : '创建后请继续设置部门和内部岗位。'
        "
      />
      <el-alert v-if="error" type="error" :title="error" :closable="false" />
    </el-form>
    <template #footer>
      <el-button v-if="temporary" type="primary" @click="finish">已记录，查看账号</el-button>
      <template v-else>
        <el-button :disabled="busy" @click="finish">取消</el-button>
        <el-button type="primary" :loading="busy" @click="submit">创建账号</el-button>
      </template>
    </template>
  </el-dialog>
</template>
<style scoped>
.issued-code {
  font-size: 16px;
  user-select: all;
  overflow-wrap: anywhere;
}
</style>
