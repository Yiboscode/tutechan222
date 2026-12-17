<script setup lang="ts">
import { computed, onMounted, ref } from 'vue'
import { ArrowDown, ArrowUp, Close, Plus, Right } from '@element-plus/icons-vue'
import { ElMessage, ElMessageBox } from 'element-plus'
import { kinds, stages, type WorkApi } from '../../work.ts'

interface Rule { kind: string; roles: string[]; revision: number }
interface Definitions { enabled: boolean; rules: Rule[]; options: string[] }
const props = defineProps<{ api: WorkApi }>()
const busy = ref(false), problem = ref(''), current = ref('leave')
const rules = ref<Definitions>(), reviewers = ref<string[]>([])
const active = computed(() => rules.value?.rules.find(row => row.kind === current.value))
const edited = computed(() => !!active.value && reviewers.value.join(',') !== active.value.roles.join(','))
const available = computed(() => (rules.value?.options || []).filter(role =>
  !reviewers.value.includes(role) && !(mandatory[current.value] || []).includes(role)))
const mandatory: Record<string, string[]> = {
  expenses: ['finance'], purchase: ['buyer', 'finance'], contracts: ['legal'],
}
const policy: Record<string, string> = {
  leave: '病假或请假满 3 天须经人事复核。',
  expenses: '预算不足先由预算岗处理，审批通过后生成付款草稿。',
  purchase: '采购岗审核后由财务复核。服务采购还需法务复核，预算不足时先经预算确认。',
  contracts: '法务复核后，高风险或金额满 10 万元的合同须经风控复核。',
  seal: '合同章或对外送达须经法务复核，其他财务章申请须经财务复核。',
  trip: '预计费用满 5,000 元须经财务复核。',
  outing: '外出时段由申请人所在部门主管审批。',
}
async function confirmDiscard() {
  if (!edited.value) return true
  return ElMessageBox.confirm('本次加签调整尚未保存，继续会丢弃修改。', '切换审批流程', {
    confirmButtonText: '丢弃修改', cancelButtonText: '继续编辑', type: 'warning',
  }).then(() => true, () => false)
}
function reset() { reviewers.value = [...(active.value?.roles || [])] }
async function open(kind: string) {
  if (busy.value || kind === current.value || !(await confirmDiscard())) return
  current.value = kind
  problem.value = ''
  reset()
}
async function load() {
  if (busy.value || !(await confirmDiscard())) return
  busy.value = true
  problem.value = ''
  try {
    rules.value = await props.api<Definitions>('/work/flows')
    reset()
  } catch (error) {
    problem.value = error instanceof Error ? error.message : '审批流程加载失败'
  } finally { busy.value = false }
}
function swap(index: number, distance: number) {
  const values = reviewers.value
  const next = index + distance
  if (next < 0 || next >= values.length) return
  const old = values[index]!
  values[index] = values[next]!
  values[next] = old
}
async function publish() {
  const item = active.value
  if (!item || busy.value || !edited.value || !rules.value?.enabled) return
  const ok = await ElMessageBox.confirm('发布后仅对新提交的' + kinds[item.kind] + '申请生效，办理中和补件中的申请沿用原流程。',
    '确认发布审批流程', { confirmButtonText: '发布', cancelButtonText: '取消' }).then(() => true, () => false)
  if (!ok || current.value !== item.kind || busy.value) return
  busy.value = true
  problem.value = ''
  try {
    const saved = await props.api<Rule>('/work/flows/' + item.kind,
      { roles: [...reviewers.value], revision: item.revision }, 'PUT')
    Object.assign(item, saved)
    reset()
    ElMessage.success(kinds[item.kind] + '审批流程已发布')
  } catch (error) {
    problem.value = error instanceof Error ? error.message : '流程保存失败，请刷新后重试'
  } finally { busy.value = false }
}
onMounted(load)
</script>

<template>
  <section class="flow-settings" v-loading="busy">
    <header>
      <h3>审批流程</h3>
      <el-button :disabled="busy" @click="load">刷新</el-button>
    </header>
    <el-alert v-if="problem" :title="problem" type="error" :closable="false" />
    <el-alert v-if="rules && !rules.enabled" title="当前环境未启用流程引擎，只能查看规则。" type="info" :closable="false" />
    <div v-if="rules && active" class="columns">
      <nav aria-label="申请类别">
        <button v-for="item in rules.rules" :key="item.kind" :aria-pressed="item.kind === current"
          :disabled="busy" @click="open(item.kind)">
          {{ kinds[item.kind] }}<span>{{ item.revision ? '第 ' + item.revision + ' 版' : '默认' }}</span>
        </button>
      </nav>
      <article>
        <h4>{{ kinds[current] }}审批</h4>
        <p>{{ policy[current] }}</p>
        <div class="route">
          <el-tag size="large" type="info">部门审批</el-tag>
          <template v-for="role in reviewers" :key="role">
            <el-icon><Right /></el-icon><el-tag size="large">{{ stages[role] }}</el-tag>
          </template>
          <el-icon><Right /></el-icon><el-tag type="success" size="large">按规则完成必审节点</el-tag>
        </div>
        <p>加签排在部门审批之后。已在必审流程中的岗位仍按原顺序办理，只审一次。</p>
        <div v-if="rules.enabled">
          <div v-for="(role, index) in reviewers" :key="role" class="review">
            <span>{{ index + 1 }}　{{ stages[role] }}</span>
            <el-button :icon="ArrowUp" :disabled="busy || index === 0" aria-label="上移" @click="swap(index, -1)" />
            <el-button :icon="ArrowDown" :disabled="busy || index === reviewers.length - 1" aria-label="下移" @click="swap(index, 1)" />
            <el-button :icon="Close" :disabled="busy" :aria-label="'移除' + stages[role]" @click="reviewers.splice(index, 1)" />
          </div>
          <div class="route">
            <el-button v-for="role in available" :key="role" type="primary" plain :icon="Plus" :disabled="busy"
              @click="reviewers.push(role)">{{ stages[role] }}</el-button>
          </div>
          <footer>
            <el-button :disabled="!edited || busy" @click="reset">撤销修改</el-button>
            <el-button type="primary" :disabled="!edited || busy" @click="publish">发布流程</el-button>
          </footer>
        </div>
      </article>
    </div>
  </section>
</template>

<style scoped>
.flow-settings { padding: 20px 22px; background: white; border: 1px solid var(--el-border-color-lighter); border-radius: 12px; }
header, .route, .review, nav button, footer { display: flex; align-items: center; }
header, nav button { justify-content: space-between; }
h3, h4 { margin: 0; color: #1b3540; }
h4 { font-size: 17px; }
.columns { display: grid; grid-template-columns: minmax(158px, 20%) 1fr; gap: 24px; margin-top: 20px; }
nav { padding-right: 14px; border-right: 1px solid var(--el-border-color-lighter); }
nav button { width: 100%; padding: 12px; margin-bottom: 4px; color: #314357; border: none; cursor: pointer; border-radius: 7px; background: transparent; font: inherit; }
nav button span { color: #657684; font-size: 12px; }
nav button[aria-pressed=true], nav button:hover { background: var(--el-color-primary-light-9); color: var(--el-color-primary); }
p { color: #5d6e7d; font-size: 14px; line-height: 1.75; }
.route { flex-wrap: wrap; gap: 10px; margin: 20px 0; }
.route .el-button { margin: 0; }
.review { border-bottom: 1px solid var(--el-border-color-lighter); padding: 10px 0; }
.review span { margin-right: auto; }
footer { margin-top: 28px; justify-content: flex-end; }
.el-alert { margin-top: 16px; }
@media (max-width: 760px) {
  .columns { grid-template-columns: 1fr; gap: 12px; }
  nav { display: flex; overflow-x: auto; border: 0; padding: 0; }
  nav button { flex-shrink: 0; width: auto; gap: 12px; }
  .review .el-button { padding-inline: 9px; margin-left: 5px; }
}
</style>
