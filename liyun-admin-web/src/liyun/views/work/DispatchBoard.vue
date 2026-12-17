<script setup lang="ts">
import { onMounted, ref, shallowRef } from 'vue'
import { ElMessage } from 'element-plus'
import { Refresh } from '@element-plus/icons-vue'
import { phases, WorkFailure, type Rider, type Trip, type WorkApi, type WorkPerson } from '../../work.ts'
import ContentWrap from '../../template/ContentWrap.vue'

const props = defineProps<{ api: WorkApi; person: WorkPerson }>()
const dispatch = props.person.duties.includes('dispatcher')
const load = props.person.duties.includes('warehouse')
const rows = shallowRef<Trip[]>([])
const riders = shallowRef<Rider[]>([])
const busy = ref(false),
  page = ref(1),
  size = 20,
  filter = ref('all')
const selected = shallowRef<Trip>(),
  action = ref(''),
  rider = ref(''),
  note = ref(''),
  amount = ref('')
const labels: Record<string, string> = {
  assign: '指派骑手',
  release: '退回任务池',
  resume: '恢复配送',
  load: '清点装车',
}
const filters = [
  { key: 'all', title: '全部' },
  { key: 'pool', title: '待派单' },
  { key: 'accepted', title: '待装车' },
  { key: 'paused', title: '异常暂停' },
]
const error = ref('')
async function refresh(n = 1) {
  if (busy.value) return
  busy.value = true
  error.value = ''
  try {
    const batch = await props.api<Trip[]>(
      '/work/deliveries?tab=station&page_size=' + size + '&page=' + n + '&filter=' + filter.value
    )
    if (n > 1 && !batch.length) {
      ElMessage.info('已到最后一页')
      return
    }
    page.value = n
    rows.value = batch
  } catch (err) {
    rows.value = []
    error.value = err instanceof Error ? err.message : '运单读取失败'
  } finally {
    busy.value = false
  }
}
async function edit(row: Trip, key: string) {
  if (busy.value) return
  busy.value = true
  try {
    if (key === 'assign') riders.value = await props.api<Rider[]>('/work/riders')
    selected.value = row
    action.value = key
    rider.value = ''
    note.value = ''
    amount.value = ''
  } catch (err) {
    ElMessage.error(err instanceof Error ? err.message : '运力读取失败')
  } finally {
    busy.value = false
  }
}
async function save() {
  if (busy.value || !selected.value) return
  const row = selected.value,
    key = action.value
  const body: Record<string, number | string> = { action: key }
  if (key === 'assign') {
    if (!rider.value) {
      ElMessage.warning('请选择骑手')
      return
    }
    body.rider_id = rider.value
  } else body.version = row.version
  if (key === 'load') {
    if (!/^[1-9]\d*$/.test(amount.value) || Number(amount.value) !== row.units) {
      ElMessage.warning('装车实物数量与订单不一致')
      return
    }
    body.units = Number(amount.value)
  }
  if (key === 'release') {
    if (!note.value.trim()) {
      ElMessage.warning('请填写退回原因')
      return
    }
    body.note = note.value.trim()
  }
  busy.value = true
  let update = false
  try {
    await props.api('/work/deliveries/' + encodeURIComponent(row.id), body)
    ElMessage.success(labels[key] + '成功')
    update = true
  } catch (err) {
    ElMessage.error(err instanceof Error ? err.message : '操作失败')
    update = err instanceof WorkFailure && [403, 409].includes(err.status)
  } finally {
    busy.value = false
  }
  if (update) {
    selected.value = undefined
    await refresh()
  }
}
onMounted(() => refresh())
</script>
<template>
  <ContentWrap title="同城配送任务" message="仅显示当前城市可分派及配送中的社区订单。">
    <div class="live-work-tools">
      <el-radio-group v-model="filter" :disabled="busy" @change="refresh(1)">
        <el-radio-button v-for="f in filters" :key="f.key" :value="f.key">{{ f.title }}</el-radio-button>
      </el-radio-group>
      <el-button :icon="Refresh" :loading="busy" @click="refresh(page)">刷新</el-button>
    </div>
    <el-alert v-if="error" type="error" :closable="false" :title="error" />
    <el-table v-else :data="rows" row-key="id" v-loading="busy" empty-text="本页暂无匹配任务">
      <el-table-column label="门店 / 社区" min-width="180"
        ><template #default="{ row }">
          <b>{{ row.store }}</b>
          <p>{{ row.community }}</p>
        </template></el-table-column
      >
      <el-table-column label="订单与装车内容" min-width="235"
        ><template #default="{ row }">
          <small>{{ row.number }}</small>
          <div v-for="line in row.items" :key="line.name">{{ line.name }} × {{ line.quantity }}</div>
        </template></el-table-column
      >
      <el-table-column label="骑手" min-width="100"
        ><template #default="{ row }">{{ row.rider_name || '未指派' }}</template></el-table-column
      >
      <el-table-column label="进度" min-width="130"
        ><template #default="{ row }">
          <el-tag :type="row.exception_note ? 'danger' : 'success'">{{
            row.exception_note ? '异常暂停' : phases[row.phase]
          }}</el-tag>
          <p v-if="row.exception_note">{{ row.exception_note }}</p>
        </template></el-table-column
      >
      <el-table-column label="操作" min-width="175" fixed="right"
        ><template #default="{ row }">
          <template v-if="row.exception_note">
            <el-button v-if="dispatch" type="primary" link @click="edit(row, 'resume')">恢复配送</el-button>
            <el-button v-if="dispatch" type="danger" link @click="edit(row, 'release')"
              >退回任务池</el-button
            >
            <span v-if="!dispatch">等待调度处理</span>
          </template>
          <template v-else-if="row.phase === 'accepted'">
            <el-button v-if="load" type="primary" link @click="edit(row, 'load')">清点装车</el-button>
            <el-button v-if="dispatch" type="danger" link @click="edit(row, 'release')">撤销指派</el-button>
          </template>
          <el-button
            v-else-if="row.phase === 'pool' && dispatch"
            type="primary"
            link
            @click="edit(row, 'assign')"
            >指派骑手</el-button
          >
          <span v-else>{{ row.phase === 'pool' ? '等待派单' : '等待骑手办理' }}</span>
        </template></el-table-column
      >
    </el-table>
    <div class="live-page">
      <span>第 {{ page }} 页 · 本页 {{ rows.length }} 条</span>
      <el-button :disabled="busy || page === 1" @click="refresh(page - 1)">上一页</el-button>
      <el-button :disabled="busy || rows.length < size" @click="refresh(page + 1)">下一页</el-button>
    </div>
  </ContentWrap>
  <el-dialog
    :model-value="!!selected"
    :title="labels[action]"
    width="min(520px,92vw)"
    @close="selected = undefined"
  >
    <template v-if="selected">
      <p>{{ selected.number }}</p>
      <p class="route">{{ selected.store }} → {{ selected.community }}</p>
      <el-select
        v-if="action === 'assign'"
        v-model="rider"
        placeholder="选择同城骑手"
        no-data-text="本城暂无在岗骑手"
      >
        <el-option
          v-for="entry in riders"
          :key="entry.id"
          :value="entry.id"
          :label="entry.name + ' · 配送中 ' + entry.active_count + ' 单'"
        />
      </el-select>
      <el-input
        v-if="action === 'release'"
        v-model="note"
        type="textarea"
        maxlength="300"
        placeholder="请说明退回原因"
      />
      <el-input
        v-if="action === 'load'"
        v-model="amount"
        inputmode="numeric"
        :placeholder="'应装 ' + selected.units + ' 件，请输入实物数量'"
      />
      <el-alert
        v-if="action === 'resume'"
        type="warning"
        :closable="false"
        :title="'确认异常已处理并继续原任务。原因为' + selected.exception_note"
      />
    </template>
    <template #footer
      ><el-button :disabled="busy" @click="selected = undefined">取消</el-button>
      <el-button type="primary" :loading="busy" @click="save">确认{{ labels[action] }}</el-button></template
    >
  </el-dialog>
</template>
<style scoped>
small {
  color: #5b786e;
  font-size: 12px;
  overflow-wrap: anywhere;
}
p {
  margin: 2px 0;
  overflow-wrap: anywhere;
}
.route {
  font-size: 16px;
  font-weight: 600;
  margin: 12px 0 20px;
}
</style>
