<script setup lang="ts">
import { computed, onMounted, ref, shallowRef } from 'vue'
import { ElMessage, ElMessageBox } from 'element-plus'
import { Refresh, Search } from '@element-plus/icons-vue'
import ContentWrap from '../../template/ContentWrap.vue'
import {
  decisions,
  fields,
  kinds,
  money,
  stages,
  officeAccess,
  stamp,
  status,
  WorkFailure,
  type WorkApi,
  type WorkPerson,
  type WorkItem,
} from '../../work.ts'

const props = defineProps<{ api: WorkApi; person: WorkPerson }>()
const tabs = [
  { id: 'pending', title: '待我审批' },
  { id: 'done', title: '我已办理' },
  { id: 'mine', title: '我的申请' },
  { id: 'revision', title: '待补件' },
]
const tab = ref(officeAccess(props.person.duties).reviewer ? 'pending' : 'mine')
const busy = ref(false),
  keyword = ref(''),
  applied = ref(''),
  note = ref(''),
  page = ref(1),
  size = 20
const list = shallowRef<WorkItem[]>([]),
  detail = shallowRef<WorkItem>()
const attributes = computed(() =>
  Object.entries(detail.value?.form ?? {})
    .filter(([key]) => !!fields[key])
    .map(([key, value]) => ({
      key,
      label: fields[key],
      value: key.endsWith('_cents') ? money(Number(value)) : value,
    }))
)
const path = (id: string) => '/work/applications/' + encodeURIComponent(id)
const images = computed(() =>
  (detail.value?.form.attachments || [])
    .filter((id) => /^m_[0-9a-f]{32}$/.test(id))
    .map((id) => '/mall-api/media/' + id)
)
const error = ref('')
async function refresh(next = 1, selected = tab.value, query = applied.value) {
  if (busy.value) return
  busy.value = true
  error.value = ''
  try {
    const batch = await props.api<WorkItem[]>(
      '/work/applications?tab=' +
        selected +
        '&page_size=' +
        size +
        '&page=' +
        next +
        (query ? '&q=' + encodeURIComponent(query) : '')
    )
    if (next > 1 && !batch.length) {
      ElMessage.info('已到最后一页')
      return
    }
    list.value = batch
    tab.value = selected
    page.value = next
    applied.value = query
    keyword.value = query
  } catch (err) {
    list.value = []
    error.value = err instanceof Error ? err.message : '待办读取失败'
  } finally {
    busy.value = false
  }
}
async function inspect(item: WorkItem) {
  if (busy.value) return
  busy.value = true
  try {
    detail.value = await props.api<WorkItem>(path(item.id))
    note.value = ''
  } catch (err) {
    ElMessage.error(err instanceof Error ? err.message : '申请读取失败')
  } finally {
    busy.value = false
  }
}
async function decide(action: string) {
  if (busy.value || !detail.value) return
  const row = detail.value,
    opinion = note.value.trim()
  if (!opinion && action !== 'approve') {
    ElMessage.warning('请填写办理意见或原因')
    return
  }
  busy.value = true
  let update = false
  try {
    await ElMessageBox.confirm(row.title + ' · ' + (opinion || '同意本次申请'), '确认' + decisions[action], {
      confirmButtonText: '确认办理',
      cancelButtonText: '取消',
      type: 'warning',
    })
    const result = await props.api<WorkItem>(path(row.id) + '/decision', {
      action,
      note: opinion,
      version: row.version,
    })
    ElMessage.success('办理成功，' + status(result))
    detail.value = undefined
    update = true
  } catch (err) {
    if (err instanceof Error) ElMessage.error(err.message)
    if (err instanceof WorkFailure && (err.status === 403 || err.code === 'STALE')) {
      detail.value = undefined
      update = true
    }
  } finally {
    busy.value = false
  }
  if (update) await refresh()
}
onMounted(() => refresh())
</script>
<template>
  <ContentWrap title="审批中心">
    <div class="live-work-tools approval-tools">
      <el-radio-group :model-value="tab" :disabled="busy" @change="refresh(1, String($event), '')">
        <el-radio-button v-for="entry in tabs" :key="entry.id" :value="entry.id">{{
          entry.title
        }}</el-radio-button>
      </el-radio-group>
      <el-input
        v-model="keyword"
        :prefix-icon="Search"
        clearable
        maxlength="100"
        :disabled="busy"
        placeholder="标题、申请人、部门或类型"
        @keyup.enter="refresh(1, tab, keyword.trim())"
        @clear="refresh(1, tab, '')"
      />
      <el-button type="primary" :disabled="busy" @click="refresh(1, tab, keyword.trim())">搜索</el-button>
      <el-button :icon="Refresh" :loading="busy" @click="refresh(page)">刷新</el-button>
    </div>
    <el-alert v-if="error" :closable="false" type="error" :title="error" />
    <el-table
      v-else
      :data="list"
      row-key="id"
      v-loading="busy"
      @row-dblclick="inspect"
      empty-text="没有符合条件的申请"
    >
      <el-table-column label="申请标题" min-width="200"
        ><template #default="{ row }">
          <el-button type="primary" link @click="inspect(row)">{{ row.title }}</el-button>
        </template></el-table-column
      >
      <el-table-column label="类型" width="76"
        ><template #default="{ row }">{{ kinds[row.kind] }}</template></el-table-column
      >
      <el-table-column label="申请人" prop="applicant" min-width="90" />
      <el-table-column label="部门" prop="department" min-width="90" />
      <el-table-column label="金额" align="right" min-width="110"
        ><template #default="{ row }">{{
          row.amount_cents ? money(row.amount_cents) : '—'
        }}</template></el-table-column
      >
      <el-table-column label="进度" min-width="122" align="center"
        ><template #default="{ row }">
          <el-tag
            :type="row.status === 2 ? 'success' : row.status === 1 ? 'warning' : 'info'"
            effect="light"
            >{{ status(row) }}</el-tag
          >
        </template></el-table-column
      >
      <el-table-column label="更新时间" min-width="170"
        ><template #default="{ row }">{{ stamp(row.updated_at) }}</template></el-table-column
      >
      <el-table-column label="操作" width="90" align="right" fixed="right"
        ><template #default="{ row }">
          <el-button link type="primary" @click="inspect(row)">{{
            row.can_review ? '去审批' : '查看'
          }}</el-button>
        </template></el-table-column
      >
    </el-table>
    <div class="live-page">
      <span>第 {{ page }} 页 · 本页 {{ list.length }} 条</span>
      <el-button :disabled="busy || page === 1" @click="refresh(page - 1)">上一页</el-button>
      <el-button :disabled="busy || list.length < size" @click="refresh(page + 1)">下一页</el-button>
    </div>
  </ContentWrap>
  <el-drawer
    :model-value="!!detail"
    class="work-detail"
    size="min(610px,95vw)"
    :title="detail?.title"
    destroy-on-close
    :close-on-click-modal="!busy"
    @close="detail = undefined"
  >
    <template v-if="detail">
      <el-descriptions :column="2" border>
        <el-descriptions-item label="申请人"
          >{{ detail.applicant }} · {{ detail.department }}</el-descriptions-item
        >
        <el-descriptions-item label="当前进度"
          ><el-tag>{{ status(detail) }}</el-tag></el-descriptions-item
        >
        <el-descriptions-item v-for="field in attributes" :key="field.key" :label="field.label">{{
          field.value
        }}</el-descriptions-item>
        <el-descriptions-item v-if="detail.kind === 'purchase'" label="采购合计">{{
          money(detail.amount_cents)
        }}</el-descriptions-item>
        <el-descriptions-item label="说明" :span="2">{{ detail.form.reason }}</el-descriptions-item>
        <el-descriptions-item v-if="images.length" label="申请凭证" :span="2">
          <el-image
            v-for="(url, i) in images"
            :key="url"
            :src="url"
            :alt="'申请凭证 ' + (i + 1)"
            fit="contain"
            :preview-src-list="images"
            :initial-index="i"
            preview-teleported
            hide-on-click-modal
            style="
              width: 106px;
              height: 80px;
              margin-right: 8px;
              background: #eff5f3;
              border: 1px solid #dce7e3;
              border-radius: 6px;
              cursor: zoom-in;
            "
          >
            <template #error>当前无法查看</template>
          </el-image>
        </el-descriptions-item>
      </el-descriptions>
      <el-alert
        v-if="detail.budget"
        type="warning"
        :closable="false"
        :title="
          detail.budget.period +
          ' 可用预算 ' +
          money(detail.budget.limit_cents - detail.budget.held_cents - detail.budget.used_cents)
        "
      />
      <h3>办理进度</h3>
      <el-timeline>
        <el-timeline-item
          v-for="record in detail.history"
          :key="record.version"
          type="success"
          :timestamp="stamp(record.created_at)"
        >
          <strong>{{ record.actor }} · {{ decisions[record.action] }}</strong>
          <small>{{ stages[record.stage] }}</small>
          <p>{{ record.note }}</p>
        </el-timeline-item>
        <el-timeline-item v-if="detail.status === 1" type="warning">{{ status(detail) }}</el-timeline-item>
      </el-timeline>
      <template v-if="detail.status === 1 && (detail.mine || detail.can_review)">
        <h3>{{ detail.can_review ? '审批意见' : '撤回说明' }}</h3>
        <el-input
          v-model="note"
          type="textarea"
          :rows="3"
          maxlength="500"
          show-word-limit
          placeholder="退回、驳回或撤回时请填写原因"
        />
        <el-alert
          v-if="detail.stage === 'revision'"
          type="info"
          :closable="false"
          title="请在小程序“我的申请”中按意见补充材料并重新提交。"
        />
      </template>
    </template>
    <template #footer>
      <el-button :disabled="busy" @click="detail = undefined">关闭</el-button>
      <template v-if="detail?.can_review">
        <el-button type="danger" plain :disabled="busy" @click="decide('reject')">驳回</el-button>
        <el-button type="warning" plain :disabled="busy" @click="decide('return')">退回补件</el-button>
        <el-button type="primary" :disabled="busy" @click="decide('approve')">同意</el-button>
      </template>
      <el-button
        v-else-if="detail?.mine && detail.status === 1"
        type="danger"
        plain
        :disabled="busy"
        @click="decide('withdraw')"
        >撤回申请</el-button
      >
    </template>
  </el-drawer>
</template>
<style scoped>
.live-work-tools.approval-tools {
  justify-content: flex-start;
  gap: 10px;
}
.approval-tools .el-radio-group {
  margin-right: auto;
}
</style>
