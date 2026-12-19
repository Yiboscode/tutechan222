<script setup lang="ts">
import { computed, onBeforeUnmount, ref, shallowRef, watch } from 'vue'
import { Delete, Document, Download, Picture, Upload } from '@element-plus/icons-vue'
import { ElMessage, ElMessageBox } from 'element-plus'
import type { Row } from '../model.ts'
import { sampleMedia } from '../mediaSamples.ts'
import { addRecordMedia, listRecordMedia, maximumFileSize, maximumRecordFiles, mediaAccept, removeRecordMedia } from '../recordMedia.ts'
import type { StoredMedia } from '../recordMedia.ts'

interface MediaItem {
  id: string
  name: string
  kind: 'image' | 'file'
  mime: string
  url: string
  uploaded?: boolean
}

const props = defineProps<{ slug: string; row: Row; writable?: boolean; listMode?: 'cover' | 'count'; revision?: number }>()
const emit = defineEmits<{ open: []; changed: [id: string] }>()
const input = ref<HTMLInputElement>()
const section = ref<HTMLElement>()
const busy = ref(false)
const loaded = ref(false)
const failed = ref(false)
const previewOpen = ref(false)
const previewItem = shallowRef<MediaItem>()
const stored = shallowRef<MediaItem[]>([])
const storedCount = ref(0)
const samples = computed(() => sampleMedia(props.slug, props.row))
const media = computed<MediaItem[]>(() => [...stored.value, ...samples.value])
const cover = computed(() => media.value.find(item => item.kind === 'image'))
const count = computed(() => storedCount.value + samples.value.length)
const maximumMegabytes = maximumFileSize / 1024 ** 2
const supportsInlinePdf = navigator.pdfViewerEnabled !== false
const canPreview = (item: MediaItem) => item.kind === 'image' || item.mime === 'application/pdf'
let request = 0

function fromBlob(item: StoredMedia): MediaItem {
  return { id: item.id, name: item.name, kind: item.kind, mime: item.mime, url: URL.createObjectURL(item.blob), uploaded: true }
}

function clearStored() {
  for (const item of stored.value) URL.revokeObjectURL(item.url)
  stored.value = []
}

async function load() {
  const current = ++request
  if (!props.listMode) {
    previewOpen.value = false
    previewItem.value = undefined
    loaded.value = false
  }
  clearStored()
  storedCount.value = 0
  failed.value = false
  try {
    const items = await listRecordMedia(props.slug, props.row.id)
    if (current !== request) return
    storedCount.value = items.length
    if (props.listMode !== 'count') {
      stored.value = (props.listMode === 'cover' ? items.filter(item => item.kind === 'image').slice(0, 1) : items).map(fromBlob)
    }
    loaded.value = true
  } catch {
    if (current === request) failed.value = true
  }
}

watch([() => props.slug, () => props.row.id, () => props.revision], load, { immediate: true })
onBeforeUnmount(() => { request++; clearStored() })

function focusAttachments() {
  section.value?.focus({ preventScroll: true })
  section.value?.scrollIntoView({ block: 'start' })
}

defineExpose({ focusAttachments })

function preview(item: MediaItem) {
  if (!canPreview(item)) return
  previewItem.value = item
  previewOpen.value = true
}

function errorMessage(error: unknown) {
  return error instanceof Error ? error.message : '请稍后重试'
}

async function add(event: Event) {
  const control = event.target as HTMLInputElement
  const files = Array.from(control.files || [])
  control.value = ''
  if (!props.writable || !loaded.value || busy.value || !files.length) return
  const current = request
  const { slug, row: { id } } = props
  busy.value = true
  let successes = 0
  const errors: string[] = []
  try {
    for (const file of files) {
      if (current !== request || !props.writable) break
      try {
        const item = await addRecordMedia(slug, id, file)
        if (current !== request) return
        stored.value = [fromBlob(item), ...stored.value]
        successes++
      } catch (error) {
        errors.push(`${file.name}：${errorMessage(error)}`)
      }
    }
    if (current !== request) return
    if (successes) {
      emit('changed', id)
      ElMessage.success(`已添加 ${successes} 个模拟附件`)
    }
    if (errors.length) ElMessage.error(errors.join('；'))
  } finally {
    if (current === request) busy.value = false
  }
}

async function remove(item: MediaItem) {
  if (!props.writable || busy.value || !item.uploaded) return
  const current = request
  const { slug, row: { id } } = props
  try {
    await ElMessageBox.confirm(`确定移除「${item.name}」？`, '移除附件', { type: 'warning', confirmButtonText: '移除' })
  } catch {
    return
  }
  if (current !== request || !props.writable || busy.value) return
  busy.value = true
  try {
    await removeRecordMedia(slug, id, item.id)
    if (current !== request) return
    if (previewItem.value === item) {
      previewOpen.value = false
      previewItem.value = undefined
    }
    stored.value = stored.value.filter(candidate => candidate.id !== item.id)
    URL.revokeObjectURL(item.url)
    emit('changed', id)
    ElMessage.success('附件已移除')
  } catch (error) {
    if (current === request) ElMessage.error(errorMessage(error))
  } finally {
    if (current === request) busy.value = false
  }
}
</script>

<template>
  <template v-if="listMode === 'cover'">
    <button v-if="cover" type="button" class="table-cover" data-testid="record-thumbnail" :aria-label="`查看 ${row.title}`" @click="emit('open')">
      <img :src="cover.url" alt="" loading="lazy" width="56" height="44" />
    </button>
    <span v-else class="empty-cover" aria-label="暂无图片"><el-icon><Picture /></el-icon></span>
  </template>
  <template v-else-if="listMode === 'count'">
    <button v-if="count" class="media-action" type="button" data-testid="record-attachment-count" :aria-label="`查看 ${row.title} 的 ${count} 个附件`" @click="emit('open')">{{ count }} 个</button>
    <span v-else aria-label="暂无附件">—</span>
  </template>
  <section v-else ref="section" class="record-media" data-testid="record-media" aria-labelledby="record-media-heading" tabindex="-1">
    <header class="media-header">
      <h3 id="record-media-heading">图片与附件</h3>
      <div v-if="writable">
        <input ref="input" type="file" :accept="mediaAccept" multiple hidden data-testid="record-media-input" @change="add" />
        <el-button size="small" :icon="Upload" :loading="busy" :disabled="!loaded" data-testid="record-media-upload" @click="input?.click()">添加附件</el-button>
      </div>
    </header>
    <p v-if="writable" class="media-hint">模拟记录的附件仅在当前页面暂存，刷新后清除。请勿添加真实资料。支持图片、PDF、Word、Excel、TXT 和 CSV。单个最多 {{ maximumMegabytes }} MB，每条记录可上传 {{ maximumRecordFiles }} 个。</p>
    <p v-if="failed" class="media-hint" role="alert">附件读取失败 <el-button text size="small" type="primary" @click="load">重试</el-button></p>
    <p v-else-if="!media.length" class="media-hint" role="status">{{ loaded ? '暂无图片或附件' : '正在读取附件' }}</p>
    <ul v-if="media.length" class="media-list">
      <li v-for="item in media" :key="`${item.uploaded ? 'upload' : 'sample'}-${item.id}`" class="media-file" data-testid="record-media-item">
        <button v-if="item.kind === 'image'" type="button" class="media-tile" :aria-label="`放大 ${item.name}`" @click="preview(item)">
          <img :src="item.url" alt="" loading="lazy" />
        </button>
        <span v-else class="media-tile document-tile" aria-hidden="true"><el-icon><Document /></el-icon></span>
        <div class="file-meta">
          <span class="file-name" :title="item.name">{{ item.name }}</span>
          <div class="media-controls">
            <button v-if="canPreview(item)" class="media-action" type="button" data-testid="record-media-preview" @click="preview(item)">预览</button>
            <a class="media-action" :href="item.url" :download="item.name" data-testid="record-media-download"><el-icon><Download /></el-icon>下载</a>
            <button v-if="writable && item.uploaded" class="media-action media-remove" type="button" :disabled="busy" data-testid="record-media-remove" @click="remove(item)"><el-icon><Delete /></el-icon>移除</button>
          </div>
        </div>
      </li>
    </ul>
    <el-dialog v-model="previewOpen" :title="previewItem?.name" width="min(920px, 94vw)" append-to-body destroy-on-close>
      <template v-if="previewItem">
        <img v-if="previewItem.kind === 'image'" class="preview-image" :src="previewItem.url" :alt="previewItem.name" data-testid="record-image-preview" />
        <iframe v-else-if="supportsInlinePdf" class="preview-pdf" :src="previewItem.url" :title="previewItem.name" data-testid="record-pdf-preview" />
        <p v-else class="media-hint">当前浏览器的 PDF 阅读器不可用，可在新标签打开或下载原文件。</p>
        <div class="preview-actions">
          <a v-if="previewItem.mime === 'application/pdf'" class="media-action" :href="previewItem.url" target="_blank" rel="noopener noreferrer">在新标签打开</a>
          <a class="media-action" :href="previewItem.url" :download="previewItem.name" data-testid="record-preview-download"><el-icon><Download /></el-icon>下载原文件</a>
        </div>
      </template>
    </el-dialog>
  </section>
</template>

<style scoped>
.table-cover, .media-tile, .empty-cover {
  display: inline-grid;
  place-items: center;
  padding: 0;
  overflow: hidden;
  border: 1px solid var(--el-border-color-light);
  border-radius: 6px;
  background: var(--el-fill-color-light);
  color: var(--el-text-color-secondary);
}
.table-cover { cursor: pointer; }
button.media-tile { cursor: zoom-in; }
.table-cover, .empty-cover { width: 56px; height: 44px; vertical-align: middle; }
.table-cover img, .media-tile img { width: 100%; height: 100%; object-fit: contain; }
.record-media { margin-top: 20px; scroll-margin-top: 8px; outline: none; }
.media-header { display: flex; align-items: center; justify-content: space-between; gap: 12px; }
.media-header h3 { margin: 0; color: var(--el-text-color-primary); font-size: 15px; }
.media-hint { margin: 7px 0 0; color: var(--el-text-color-secondary); font-size: 12px; line-height: 1.7; }
.media-list { display: grid; grid-template-columns: repeat(auto-fit, minmax(min(234px, 100%), 1fr)); gap: 8px; padding: 0; margin: 12px 0 0; list-style: none; }
.media-file { display: flex; align-items: center; gap: 10px; min-width: 0; padding: 9px; border: 1px solid var(--el-border-color-light); border-radius: 8px; }
.media-tile { flex: 0 0 56px; height: 48px; }
.document-tile { font-size: 20px; }
.file-meta { flex: 1; min-width: 0; }
.file-name { display: block; overflow: hidden; color: var(--el-text-color-primary); font-size: 13px; text-overflow: ellipsis; white-space: nowrap; }
.media-controls, .preview-actions { display: flex; flex-wrap: wrap; align-items: center; gap: 4px 10px; margin-top: 6px; }
.media-action { display: inline-flex; align-items: center; gap: 3px; padding: 0; border: 0; background: transparent; color: var(--el-color-primary); font-family: inherit; font-size: 12px; text-decoration: none; cursor: pointer; }
.media-action:hover { text-decoration: underline; }
.media-remove { color: var(--el-color-danger); }
.media-remove:disabled { color: var(--el-text-color-disabled); cursor: default; }
.preview-image { display: block; width: 100%; height: min(66vh, 640px); object-fit: contain; background: var(--el-fill-color-light); }
.preview-pdf { display: block; width: 100%; height: min(66vh, 640px); border: 0; background: var(--el-fill-color-light); }
.preview-actions { justify-content: flex-end; gap: 16px; margin-top: 14px; }
</style>
