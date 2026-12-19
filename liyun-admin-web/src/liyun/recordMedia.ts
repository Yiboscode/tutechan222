import { localId } from './localId.ts'

export interface StoredMedia {
  id: string
  name: string
  kind: 'image' | 'file'
  mime: string
  blob: Blob
  uploadedAt: string
}

export const mediaAccept = '.png,.jpg,.jpeg,.webp,.gif,.pdf,.doc,.docx,.xls,.xlsx,.txt,.csv'
export const maximumFileSize = 12 * 1024 * 1024
export const maximumRecordFiles = 10

// Sample business records have no authenticated owner. Never persist or auto-upload a visitor's documents.
// Previously stored browser files are left untouched.
const session = new Map<string, StoredMedia[]>()
const recordKey = (resource: string, id: string) => JSON.stringify([resource, id])

const images = {
  png: 'image/png',
  jpg: 'image/jpeg',
  jpeg: 'image/jpeg',
  webp: 'image/webp',
  gif: 'image/gif'
}
const documents = {
  pdf: 'application/pdf',
  doc: 'application/msword',
  docx: 'application/vnd.openxmlformats-officedocument.wordprocessingml.document',
  xls: 'application/vnd.ms-excel',
  xlsx: 'application/vnd.openxmlformats-officedocument.spreadsheetml.sheet',
  txt: 'text/plain',
  csv: 'text/csv'
}

function matches(bytes: Uint8Array, signature: number[], offset = 0) {
  return signature.every((byte, i) => bytes[i + offset] === byte)
}

async function classify(file: File) {
  if (!file.size) throw new Error('请选择有内容的文件')
  if (file.size > maximumFileSize) throw new Error('单个附件不能超过 12 MB')
  const extension = file.name.split('.').pop()?.toLowerCase() || ''
  const image = images[extension as keyof typeof images]
  const mime = image || documents[extension as keyof typeof documents]
  if (!mime) throw new Error('请选择图片、PDF、Word、Excel 或文本文件')

  const bytes = new Uint8Array(await file.slice(0, 16).arrayBuffer())
  const binarySignatures: Partial<Record<string, boolean>> = {
    png: matches(bytes, [137, 80, 78, 71, 13, 10, 26, 10]),
    jpg: matches(bytes, [255, 216, 255]),
    jpeg: matches(bytes, [255, 216, 255]),
    webp: matches(bytes, [82, 73, 70, 70]) && matches(bytes, [87, 69, 66, 80], 8),
    gif: matches(bytes, [71, 73, 70, 56]),
    pdf: matches(bytes, [37, 80, 68, 70, 45]),
    docx: matches(bytes, [80, 75, 3, 4]),
    xlsx: matches(bytes, [80, 75, 3, 4]),
    doc: matches(bytes, [208, 207, 17, 224, 161, 177, 26, 225]),
    xls: matches(bytes, [208, 207, 17, 224, 161, 177, 26, 225])
  }
  if (binarySignatures[extension] === false) throw new Error('文件内容与所选格式不一致')
  return { mime, kind: image ? 'image' as const : 'file' as const }
}

export async function listRecordMedia(resource: string, recordId: string): Promise<StoredMedia[]> {
  return [...(session.get(recordKey(resource, recordId)) || [])]
}

export async function addRecordMedia(resource: string, recordId: string, file: File): Promise<StoredMedia> {
  if (!resource || !recordId) throw new Error('请先保存业务记录，再添加附件')
  const { kind, mime } = await classify(file)
  const key = recordKey(resource, recordId)
  const existing = session.get(key) || []
  if (existing.length >= maximumRecordFiles) throw new Error('每条记录最多暂存 10 个附件')
  const used = Array.from(session.values()).flat().reduce((sum, item) => sum + item.blob.size, 0)
  if (used + file.size > 48 * 1024 * 1024) throw new Error('本次预览附件已达 48 MB，请先移除部分文件')
  const entry: StoredMedia = {
    id: localId(), name: file.name, kind, mime,
    blob: file.slice(0, file.size, mime), uploadedAt: new Date().toISOString()
  }
  session.set(key, [entry, ...existing])
  return entry
}

export async function removeRecordMedia(resource: string, recordId: string, mediaId: string): Promise<void> {
  const key = recordKey(resource, recordId)
  const items = session.get(key)
  if (!items?.some(item => item.id === mediaId)) throw new Error('没有找到这条记录的附件')
  session.set(key, items.filter(item => item.id !== mediaId))
}
