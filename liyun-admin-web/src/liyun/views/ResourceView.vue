<script setup lang="ts">
import { computed, reactive, ref, watch } from 'vue'
import { useRoute, useRouter } from 'vue-router'
import { ArrowDown, Delete, Download, InfoFilled, Plus, Refresh, Search } from '@element-plus/icons-vue'
import { ElMessage, ElMessageBox } from 'element-plus'
import type { Action, Field, Row, Values } from '../model.ts'
import { supportsRecordMedia } from '../mediaSamples.ts'
import { actor, canExport, canView, download, labelOf, linkFor, revision, role, scoped, store, tagType, writable } from '../runtime.ts'
import { csvFor } from '../workspace.ts'
import ContentWrap from '../template/ContentWrap.vue'
import Pagination from '../template/Pagination.vue'
import FieldInput from './FieldInput.vue'
import RecordMedia from './RecordMedia.vue'

const route = useRoute()
const router = useRouter()
const slug = computed(() => String(route.params.slug))
const resource = computed(() => canView(slug.value) ? store.registry.get(slug.value) : undefined)
const keyword = ref('')
const appliedKeyword = ref('')
const status = ref('')
const city = ref('')
const current = ref(1)
const limit = ref(10)
const selected = ref<Row[]>([])
const detailId = ref('')
const drawer = ref(false)
const editor = ref(false)
const actionOpen = ref(false)
const working = ref(false)
const editingId = ref('')
const editing = ref<Values>({})
const activeAction = ref<Action>()
const actionRow = ref<Row>()
const actionValues = ref<Values>({})
const mediaRevisions = reactive(new Map<string, number>())
const hasThumbnails = computed(() => ['mall-products', 'mall-banners'].includes(slug.value))
const hasMedia = computed(() => supportsRecordMedia(slug.value))
const recordMedia = ref<InstanceType<typeof RecordMedia>>()
const focusMedia = ref(false)
const columnList = computed(() => resource.value?.fields.filter(field => field.table !== false && field.key !== 'title' && field.key !== 'status').slice(0, 6) || [])
const editableFields = computed(() => resource.value?.fields.filter(field => !field.readonly && field.key !== 'title' && field.key !== 'status') ?? [])
const showStateEditor = computed(() => (resource.value?.statuses?.length ?? 0) > 1 && !resource.value?.actions?.length)
const allRows = computed(() => {
  revision.value
  if (!resource.value) return []
  const base = store.rows(slug.value)
  if (slug.value === 'system-logs') {
    const activity = store.audit().map(log => ({
      id: log.id, title: log.title, status: '成功', resource: store.registry.get(log.resource)?.title || log.resource,
      action: log.action, operator: log.actor, recordId: log.recordId, createdAt: log.at, updatedAt: log.at,
      detail: log.action + ' · ' + log.recordId
    }))
    return [...activity, ...base]
  }
  return base
})
const availableRows = computed(() => scoped(allRows.value))
const cityOptions = computed(() => Array.from(new Set(availableRows.value.map(row => row.city).filter((value): value is string => typeof value === 'string' && !!value))))
const statuses = computed(() => Array.from(new Set([...(resource.value?.statuses || []), ...availableRows.value.map((row) => row.status)])))
const filtered = computed(() => {
  const word = appliedKeyword.value.toLowerCase()
  const rows = availableRows.value
  return rows.filter(row => (!status.value || row.status === status.value)
    && (!city.value || row.city === city.value)
    && (!word || [...Object.values(row), ...columnList.value.map(field => labelOf(field, row))]
      .some(value => value != null && String(value).toLowerCase().includes(word))))
})
const pageRows = computed(() => filtered.value.slice((current.value - 1) * limit.value, current.value * limit.value))
const focusedRow = computed(() => availableRows.value.find(row => row.id === detailId.value))
const history = computed(() => {
  revision.value
  return focusedRow.value ? store.audit(slug.value, focusedRow.value.id) : []
})
const buckets = computed(() => statuses.value.map(value => ({ label: value, count: filtered.value.filter(row => row.status === value).length })))
const currencyFields = computed(() => (resource.value?.fields ?? []).filter(field => field.type === 'currency').slice(0, 4))
const pending = computed(() => filtered.value.filter(row => /待|审核中|处理中|异常/.test(row.status)).length)

watch([status, city, limit, appliedKeyword], () => { current.value = 1 })
watch(() => filtered.value.length, (count) => {
  current.value = Math.min(current.value, Math.max(1, Math.ceil(count / limit.value)))
})
watch(() => route.query.record, (id) => {
  if (typeof id === 'string' && availableRows.value.some(row => row.id === id)) {
    detailId.value = id
    drawer.value = true
  }
}, { immediate: true })
watch(role, () => { selected.value = []; drawer.value = false; current.value = 1 })

function allowed(row: Row) {
  return (resource.value?.actions || []).filter(action => (!action.from || action.from.includes(row.status)) && action.available?.(row) !== false)
}

function toForm(row?: Row) {
  if (!resource.value || !writable.value) return
  editingId.value = row?.id || ''
  editing.value = {
    ...Object.fromEntries(resource.value.fields.map(field => [field.key, field.default])),
    title: '',
    status: resource.value.initial || resource.value.statuses?.[0],
    ...row
  }
  editor.value = true
}

function detail(row: Row, showMedia = false) {
  focusMedia.value = showMedia
  detailId.value = row.id
  drawer.value = true
}

function showMediaSection() {
  if (focusMedia.value) recordMedia.value?.focusAttachments()
  focusMedia.value = false
}

function refreshMedia(id: string) {
  const key = `${slug.value}:${id}`
  mediaRevisions.set(key, (mediaRevisions.get(key) ?? 0) + 1)
}

function search() {
  appliedKeyword.value = keyword.value.trim()
  current.value = 1
}

function clear() {
  keyword.value = ''
  appliedKeyword.value = ''
  status.value = ''
  city.value = ''
  current.value = 1
}

async function execute(task: () => void, done: string) {
  if (working.value || !writable.value) return
  working.value = true
  try {
    // Serialize the read/check/write section in tabs sharing this origin.
    if (navigator.locks) await navigator.locks.request('liyun.admin.workspace.v1', task)
    else task()
    ElMessage.success(done)
  } catch (error) {
    ElMessage.error(error instanceof Error ? error.message : String(error))
  } finally {
    working.value = false
  }
}

function save() {
  const values = editing.value
  execute(() => {
    if (editingId.value) store.edit(slug.value, editingId.value, values, actor.value)
    else store.add(slug.value, { ...values, title: String(values.title || '') }, actor.value)
    editor.value = false
  }, '记录已保存')
}

async function remove(rows: Row[]) {
  try {
    await ElMessageBox.confirm('确定删除选中的 ' + rows.length + ' 条记录？', '删除记录', { type: 'warning', confirmButtonText: '删除' })
  } catch {
    return
  }
  execute(() => {
    store.remove(slug.value, rows.map(row => row.id), actor.value)
    selected.value = []
    if (rows.some(row => row.id === detailId.value)) drawer.value = false
  }, '记录已删除')
}

async function openAction(row: Row, action: Action) {
  activeAction.value = action
  actionRow.value = row
  actionValues.value = Object.fromEntries((action.fields || []).map(field => [field.key, field.default ?? row[field.key]]))
  if (action.fields?.length) {
    actionOpen.value = true
    return
  }
  if (action.confirm) {
    try { await ElMessageBox.confirm(action.confirm, action.label, { confirmButtonText: '确认', type: 'warning' }) } catch { return }
  }
  runAction()
}

function runAction() {
  const selectedAction = activeAction.value
  const row = actionRow.value
  if (!selectedAction || !row) return
  execute(() => {
    store.run(slug.value, row.id, selectedAction.label, actionValues.value, actor.value)
    actionOpen.value = false
  }, selectedAction.label + '已完成')
}

function exportRows() {
  if (!resource.value || !canExport.value) return
  const rows = selected.value.length ? selected.value : filtered.value
  download(resource.value.title + '.csv', csvFor(resource.value, rows, labelOf), 'text/csv;charset=utf-8')
  ElMessage.success('已导出 ' + rows.length + ' 条记录')
}

function openRelation(field: Field, row: Row) {
  if (field.relation && row[field.key]) void router.push({ path: linkFor(field.relation), query: { record: String(row[field.key]) } })
}

function cell(field: Field, row: Row) {
  const value = labelOf(field, row)
  return value === undefined || value === null || value === '' ? '—' : String(value)
}
</script>

<template>
  <section v-if="resource" class="work-page">
    <header class="page-heading">
      <div><h1>{{ resource.title }}</h1><p v-if="resource.description">{{ resource.description }}</p></div>
      <div class="source-tools">
        <el-button v-if="slug === 'oa-tasks'" type="primary" plain @click="router.push('/work')">处理小程序待办</el-button>
        <el-tag type="success" effect="plain" round>模拟数据</el-tag>
      </div>
    </header>

    <ContentWrap class="filters-panel" :body-style="{ padding: '16px 20px' }">
      <form class="filter-row" @submit.prevent="search">
        <label><span>关键词</span><el-input v-model="keyword" clearable placeholder="名称、业务单号或其他字段" :prefix-icon="Search" /></label>
        <label v-if="statuses.length > 1"><span>状态</span>
          <el-select v-model="status" clearable placeholder="全部状态" class="filter-select">
            <el-option v-for="item in statuses" :key="item" :value="item" :label="item" />
          </el-select>
        </label>
        <label v-if="cityOptions.length > 1"><span>城市</span>
          <el-select v-model="city" clearable placeholder="全部城市" class="filter-select">
            <el-option v-for="item in cityOptions" :key="item" :value="item" :label="item" />
          </el-select>
        </label>
        <el-button type="primary" native-type="submit" :icon="Search">搜索</el-button>
        <el-button :icon="Refresh" @click="clear">重置</el-button>
      </form>
    </ContentWrap>

    <div v-if="resource.report" class="report-row">
      <div class="report-card"><span>当前统计记录</span><strong>{{ filtered.length }}</strong></div>
      <div class="report-card"><span>待处理</span><strong>{{ pending }}</strong></div>
      <div v-for="field in currencyFields" :key="field.key" class="report-card"><span>{{ field.label }}合计</span>
        <strong>{{ Intl.NumberFormat('zh-CN', { style: 'currency', currency: 'CNY' }).format(filtered.reduce((sum, row) => sum + (Number(row[field.key]) || 0), 0)) }}</strong>
      </div>
      <div v-for="bucket in buckets.slice(0, currencyFields.length ? 1 : 4)" :key="bucket.label" class="report-card"><span>{{ bucket.label }}</span><strong>{{ bucket.count }}</strong></div>
    </div>

    <ContentWrap>
      <div class="table-tools">
        <div class="list-label"><strong>{{ resource.report ? '统计明细' : '业务列表' }}</strong><span>{{ filtered.length }} 条记录</span></div>
        <div class="table-buttons">
          <el-button v-if="selected.length && writable && !resource.hideDelete" type="danger" plain :icon="Delete" @click="remove(selected)">删除 {{ selected.length }} 条</el-button>
          <el-button v-if="canExport" :icon="Download" @click="exportRows">导出{{ selected.length ? '选中' : '' }}</el-button>
          <el-button v-if="writable && !resource.hideCreate" type="primary" :icon="Plus" @click="toForm()">新增</el-button>
        </div>
      </div>

      <el-table :data="pageRows" row-key="id" stripe table-layout="auto" @selection-change="selected = $event">
        <el-table-column type="selection" width="46" />
        <el-table-column v-if="hasMedia" :label="hasThumbnails ? '图片' : '附件'" :width="hasThumbnails ? 80 : 87" align="center">
          <template #default="{ row }">
            <RecordMedia :slug="slug" :row="row" :revision="mediaRevisions.get(`${slug}:${row.id}`)" :list-mode="hasThumbnails ? 'cover' : 'count'" @open="detail(row, true)" />
          </template>
        </el-table-column>
        <el-table-column :label="resource.titleLabel || '名称 / 编号'" min-width="170">
          <template #default="{ row }">
            <button class="record-link" @click="detail(row)">{{ row.title }}</button>
            <div class="record-id">{{ row.id }}</div>
          </template>
        </el-table-column>
        <el-table-column v-for="field in columnList" :key="field.key" :label="field.label" min-width="92" show-overflow-tooltip>
          <template #default="{ row }">{{ cell(field, row) }}</template>
        </el-table-column>
        <el-table-column label="状态" width="118" align="center">
          <template #default="{ row }"><el-tag size="small" :type="tagType(row.status)" effect="light">{{ row.status }}</el-tag></template>
        </el-table-column>
        <el-table-column label="操作" :width="writable ? 180 : 85" fixed="right">
          <template #default="{ row }">
            <el-button link type="primary" @click="detail(row)">查看</el-button>
            <el-button v-if="writable && !resource.hideEdit" link type="primary" @click="toForm(row)">编辑</el-button>
            <el-dropdown v-if="writable && (allowed(row).length || !resource.hideDelete)" trigger="click">
              <el-button link type="primary">更多<el-icon><ArrowDown /></el-icon></el-button>
              <template #dropdown>
                <el-dropdown-menu>
                  <el-dropdown-item v-for="action in allowed(row)" :key="action.label" @click="openAction(row, action)">{{ action.label }}</el-dropdown-item>
                  <el-dropdown-item v-if="!resource.hideDelete" divided @click="remove([row])">删除</el-dropdown-item>
                </el-dropdown-menu>
              </template>
            </el-dropdown>
          </template>
        </el-table-column>
        <template #empty><el-empty :image-size="70" description="没有符合当前条件的记录" /></template>
      </el-table>
      <div class="pagination-row"><Pagination v-model:page="current" v-model:limit="limit" :total="filtered.length" /></div>
    </ContentWrap>

    <el-drawer v-model="drawer" :title="focusedRow?.title || resource.title" size="min(620px, 95vw)" append-to-body @opened="showMediaSection">
      <template v-if="focusedRow">
        <div class="detail-top">
          <el-tag :type="tagType(focusedRow.status)">{{ focusedRow.status }}</el-tag><span>{{ focusedRow.id }}</span>
        </div>
        <el-descriptions :column="2" border class="row-detail">
          <el-descriptions-item label="创建时间">{{ focusedRow.createdAt.replace('T', ' ').slice(0, 19) }}</el-descriptions-item>
          <el-descriptions-item label="更新时间">{{ focusedRow.updatedAt.replace('T', ' ').slice(0, 19) }}</el-descriptions-item>
          <el-descriptions-item v-for="field in resource.fields.filter(item => !['title', 'status'].includes(item.key))"
            :key="field.key" :label="field.label" :span="field.type === 'textarea' ? 2 : 1">
            <el-button v-if="field.relation && focusedRow[field.key] && store.registry.has(field.relation)"
              link type="primary" @click="openRelation(field, focusedRow)">{{ cell(field, focusedRow) }}</el-button>
            <span v-else>{{ cell(field, focusedRow) }}</span>
          </el-descriptions-item>
        </el-descriptions>
        <RecordMedia v-if="drawer && hasMedia" ref="recordMedia" :key="`${slug}:${focusedRow.id}`" :slug="slug" :row="focusedRow"
          :writable="Boolean(writable) && !resource.hideEdit" @changed="refreshMedia" />
        <div v-if="writable && allowed(focusedRow).length" class="drawer-actions">
          <el-button v-for="(action, index) in allowed(focusedRow)" :key="action.label"
            :type="index === 0 ? 'primary' : 'default'" @click="openAction(focusedRow, action)">{{ action.label }}</el-button>
        </div>
        <div class="history">
          <h3>操作记录</h3>
          <el-empty v-if="!history.length" description="当前记录暂无新增操作" :image-size="58" />
          <el-timeline v-else>
            <el-timeline-item v-for="entry in history" :key="entry.id" :timestamp="entry.at.replace('T', ' ').slice(0, 19)">
              {{ entry.actor }} · {{ entry.action }}
            </el-timeline-item>
          </el-timeline>
        </div>
      </template>
    </el-drawer>

    <el-dialog v-model="editor" :title="(editingId ? '编辑' : '新增') + resource.title" width="min(690px, 95vw)" append-to-body>
      <el-form label-position="top" class="form-grid" @submit.prevent="save">
        <el-form-item :label="resource.titleLabel || '名称'" required>
          <el-input :model-value="String(editing.title ?? '')" @update:model-value="editing.title = $event" maxlength="120" />
        </el-form-item>
        <el-form-item v-if="showStateEditor" label="状态">
          <el-select v-model="editing.status"><el-option v-for="option in statuses" :key="option" :value="option" :label="option" /></el-select>
        </el-form-item>
        <el-form-item v-for="field in editableFields" :key="field.key" :label="field.label" :required="field.required"
          :class="{ 'form-full':field.type === 'textarea' }">
          <FieldInput v-model="editing[field.key]" :field="field" />
        </el-form-item>
      </el-form>
      <template #footer><el-button @click="editor = false">取消</el-button>
        <el-button type="primary" :loading="working" @click="save">保存</el-button></template>
    </el-dialog>

    <el-dialog v-model="actionOpen" :title="activeAction?.label" width="min(630px, 95vw)" append-to-body>
      <el-alert v-if="activeAction?.confirm" :title="activeAction.confirm" :icon="InfoFilled" :closable="false" class="action-note" />
      <el-form label-position="top" class="form-grid" @submit.prevent="runAction">
        <el-form-item v-for="field in activeAction?.fields" :key="field.key" :label="field.label" :required="field.required"
          :class="{ 'form-full': field.type === 'textarea' }">
          <FieldInput v-model="actionValues[field.key]" :field="field" />
        </el-form-item>
      </el-form>
      <template #footer><el-button @click="actionOpen = false">取消</el-button>
        <el-button type="primary" :loading="working" @click="runAction">确认{{ activeAction?.label }}</el-button></template>
    </el-dialog>
  </section>
  <el-empty v-else description="这个页面暂不可用"><el-button type="primary" @click="router.push('/')">返回工作台</el-button></el-empty>
</template>

