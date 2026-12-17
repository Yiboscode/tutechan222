import { localId } from './localId.ts'

export interface StoredMedia {
  id: string
  name: string
  kind: 'image' | 'file'
  mime: string
  blob: Blob
  uploadedAt: string
}

interface Entry extends StoredMedia {
  resource: string
  recordId: string
}

export const mediaAccept = '.png,.jpg,.jpeg,.webp,.gif,.pdf,.doc,.docx,.xls,.xlsx,.txt,.csv'
export const maximumFileSize = 12 * 1024 * 1024
export const maximumRecordFiles = 10

const databaseName = 'liyun.admin.record-media'
const storeName = 'attachments'
const lookupIndex = 'record'
let connection: Promise<IDBDatabase> | undefined

function openDatabase() {
  if (connection) return connection
  connection = new Promise<IDBDatabase>((resolve, reject) => {
    if (typeof indexedDB === 'undefined') {
      reject(new Error('当前浏览器无法保存本机附件'))
      return
    }
    const request = indexedDB.open(databaseName, 1)
    request.onupgradeneeded = () => {
      const store = request.result.createObjectStore(storeName, { keyPath: 'id' })
      store.createIndex(lookupIndex, ['resource', 'recordId'])
    }
    request.onsuccess = () => {
      const db = request.result
      db.onversionchange = () => { db.close(); connection = undefined }
      resolve(db)
    }
    request.onerror = () => reject(request.error ?? new Error('无法打开本机附件库'))
    request.onblocked = () => reject(new Error('请关闭正在占用附件库的后台标签页后重试'))
  }).catch(error => {
    connection = undefined
    throw error
  })
  return connection
}

function requestResult<T>(request: IDBRequest<T>): Promise<T> {
  return new Promise((resolve, reject) => {
    request.onsuccess = () => resolve(request.result)
    request.onerror = () => reject(request.error ?? new Error('附件操作失败'))
  })
}

function transactionDone(transaction: IDBTransaction) {
  return new Promise<void>((resolve, reject) => {
    transaction.oncomplete = () => resolve()
    transaction.onabort = () => reject(transaction.error ?? new Error('附件操作已取消'))
    transaction.onerror = () => reject(transaction.error ?? new Error('附件无法保存'))
  })
}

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
  const db = await openDatabase()
  const transaction = db.transaction(storeName, 'readonly')
  const request = transaction.objectStore(storeName).index(lookupIndex).getAll([resource, recordId])
  const rows = await requestResult(request) as Entry[]
  return rows.sort((left, right) => right.uploadedAt.localeCompare(left.uploadedAt))
}

export async function addRecordMedia(resource: string, recordId: string, file: File): Promise<StoredMedia> {
  if (!resource || !recordId) throw new Error('请先保存业务记录，再添加附件')
  const { kind, mime } = await classify(file)
  const db = await openDatabase()
  const entry: Entry = {
    id: localId(),
    resource,
    recordId,
    name: file.name,
    kind,
    mime,
    blob: file.slice(0, file.size, mime),
    uploadedAt: new Date().toISOString()
  }
  const transaction = db.transaction(storeName, 'readwrite')
  const done = transactionDone(transaction)
  const store = transaction.objectStore(storeName)
  const countRequest = store.index(lookupIndex).count([resource, recordId])
  const write = new Promise<void>((resolve, reject) => {
    countRequest.onerror = () => reject(countRequest.error)
    countRequest.onsuccess = () => {
      if (countRequest.result >= maximumRecordFiles) {
        reject(new Error('每条记录最多保存 10 个本机附件'))
        return
      }
      const task = store.add(entry)
      task.onsuccess = () => resolve()
      task.onerror = () => reject(task.error ?? new Error('附件无法保存'))
    }
  })
  await Promise.all([write, done])
  return entry
}

export async function removeRecordMedia(resource: string, recordId: string, mediaId: string): Promise<void> {
  const db = await openDatabase()
  const transaction = db.transaction(storeName, 'readwrite')
  const done = transactionDone(transaction)
  const store = transaction.objectStore(storeName)
  const read = store.get(mediaId)
  const write = new Promise<void>((resolve, reject) => {
    read.onerror = () => reject(read.error)
    read.onsuccess = () => {
      const current: Entry | undefined = read.result
      if (!current || current.resource !== resource || current.recordId !== recordId) {
        reject(new Error('没有找到这条记录的附件'))
        return
      }
      const task = store.delete(mediaId)
      task.onsuccess = () => resolve()
      task.onerror = () => reject(task.error)
    }
  })
  await Promise.all([write, done])
}

