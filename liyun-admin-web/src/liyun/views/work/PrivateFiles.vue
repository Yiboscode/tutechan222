<script setup lang="ts">
import { computed, onMounted, onBeforeUnmount, ref } from 'vue'
import { ElMessage, ElMessageBox } from 'element-plus'
import { Upload, FolderOpened } from '@element-plus/icons-vue'
import type { WorkApi } from '../../work.ts'

type Entry = { id:string; name:string; bytes:number; sha256:string; created_at:number }
type Storage = { items:Entry[]; used:number; quota:number; max_files:number }
const props = defineProps<{ api:WorkApi }>()
const disk = ref<Storage>()
const busy = ref(false)
const error = ref('')
const input = ref<HTMLInputElement>()
const filter = ref('')
const progress = ref('')
let active = true
const visible = computed(() => (disk.value?.items || []).filter(f => f.name.toLowerCase().includes(filter.value.trim().toLowerCase())))
const size = (bytes:number) => bytes > 1024 * 1024 ? (bytes / 1024 / 1024).toFixed(1) + ' MB' : Math.ceil(bytes / 1024) + ' KB'
const describe = (e:unknown) => e instanceof Error ? e.message : '文件操作失败，请刷新重试'
async function reload() {
  error.value = ''
  try { disk.value = await props.api<Storage>('/work/files') }
  catch (e) { error.value = describe(e) }
}
async function upload(event:Event) {
  const control = event.target as HTMLInputElement
  const files = Array.from(control.files || [])
  control.value = ''
  if (!files.length || busy.value) return
  busy.value = true
  let saved = 0, duplicates = 0
  const issues:string[] = []
  try {
    const seen = new Set(disk.value?.items.map(item => item.id))
    for (const file of files) {
      if (!active) return
      progress.value = '正在上传 ' + file.name
      const limit = /\.(mp4|mov)$/i.test(file.name) ? 100 : 12
      if (!file.size || file.size > limit * 1024 * 1024) {
        issues.push(file.name + ' 不能为空或超过 ' + limit + ' MB')
        continue
      }
      const data = new FormData()
      data.append('file',file)
      try {
        const result = await props.api<Entry>('/work/files',data)
        if (seen.has(result.id)) duplicates++
        else { saved++; seen.add(result.id) }
      } catch(e) { issues.push(file.name + ' ' + describe(e)) }
    }
    if (!active) return
    await reload()
    if (duplicates || saved) ElMessage.success('已保存 ' + saved + ' 个文件' + (duplicates ? '，跳过 ' + duplicates + ' 个重复文件' : ''))
    if (issues.length) error.value = [...issues,error.value].filter(Boolean).join('，')
  } finally { busy.value = false; progress.value = '' }
}
async function remove(item:Entry) {
  if (busy.value) return
  try {
    await ElMessageBox.confirm('将从服务器删除“' + item.name + '”，删除后无法恢复。','删除文件',
      {type:'warning',confirmButtonText:'确认删除',cancelButtonText:'取消'})
  } catch { return }
  if (!active) return
  busy.value = true
  try {
    await props.api('/work/files/' + encodeURIComponent(item.id) + '/remove',{})
    await reload()
    ElMessage.success('文件已删除')
  } catch(e) { error.value = describe(e) }
  finally { busy.value = false }
}
onMounted(reload)
onBeforeUnmount(() => { active = false })
</script>
<template>
  <section class="my-files" v-loading="!disk && !error">
    <div class="file-heading">
      <div>
        <h2><el-icon><FolderOpened /></el-icon>我的文件</h2>
        <p>文件保存在服务器，仅本人可访问。视频最大 100 MB，图片和文档最大 12 MB。</p>
      </div>
      <input ref="input" type="file" multiple hidden data-testid="private-files-upload" @change="upload"
        accept=".png,.jpg,.jpeg,.gif,.webp,.pdf,.txt,.csv,.docx,.xlsx,.pptx,.mp4,.mov"/>
      <el-button :icon="Upload" type="primary" :loading="busy" :disabled="!disk" @click="input?.click()">上传文件</el-button>
    </div>
    <el-alert v-if="error" type="error" :closable="false" show-icon><span role="alert">{{ error }}</span>
      <el-button link @click="reload">重新读取</el-button></el-alert>
    <p v-if="progress" role="status">{{ progress }}</p>
    <div v-if="disk" class="file-tools">
      <el-input v-model="filter" clearable placeholder="按文件名搜索" />
      <span>已用 {{ size(disk.used) }} / {{ size(disk.quota) }} · {{ disk.items.length }} / {{ disk.max_files }} 个文件</span>
    </div>
    <el-table v-if="disk" :data="visible" row-key="id" :empty-text="filter ? '没有匹配的文件' : '暂无文件，上传后可跨设备下载'">
      <el-table-column prop="name" label="文件名" min-width="190" show-overflow-tooltip/>
      <el-table-column label="大小" width="110"><template #default="{ row }">{{ size(row.bytes) }}</template></el-table-column>
      <el-table-column label="保存时间" width="205"><template #default="{ row }">{{ new Date(row.created_at * 1000).toLocaleString('zh-CN',{hour12:false}) }}</template></el-table-column>
      <el-table-column label="操作" width="145" fixed="right">
        <template #default="{ row }">
          <a :href="'/mall-api/work/files/' + encodeURIComponent(row.id)" :download="row.name">下载</a>
          <el-button text type="danger" :disabled="busy" @click="remove(row)">删除</el-button>
        </template>
      </el-table-column>
    </el-table>
  </section>
</template>
<style scoped>
.my-files { background:var(--el-bg-color); border:1px solid var(--el-border-color-lighter); border-radius:12px; padding:24px; min-height:240px }
.file-heading,.file-tools,h2 { display:flex; gap:12px; flex-wrap:wrap; align-items:center; justify-content:space-between }
h2 { justify-content:flex-start; margin:0; font-size:19px }
h2 .el-icon, a { color:var(--el-color-primary) }
p,.file-tools { color:var(--el-text-color-secondary); font-size:14px; line-height:1.65; overflow-wrap:anywhere }
.file-tools { margin:20px 0 12px }
.file-tools .el-input { max-width:300px }
a { margin-right:12px; text-decoration:none }
</style>
