import { localId as newId } from './localId.ts'
import type { Context, Field, ModuleGroup, Resource, Row, Values } from './model.ts'

export const SEED_COUNT = 100
export const STORAGE_KEY = 'liyun.admin.workspace.v1'

interface Audit {
  id: string
  resource: string
  recordId: string
  title: string
  action: string
  actor: string
  at: string
}

interface Snapshot {
  overrides: Record<string, Record<string, Row | null>>
  audit: Audit[]
}

interface Storage {
  read(): string | null | undefined
  write(value: string): void
}

const empty = (): Snapshot => ({ overrides: {}, audit: [] })
const text = (value: unknown) => String(value ?? '').trim()
const has = (value: object, name: string) => Object.prototype.hasOwnProperty.call(value, name)

function restore(raw: string | null): Snapshot {
  try {
    const value = JSON.parse(raw || 'null') as Snapshot | null
    if (value?.overrides && Array.isArray(value.audit)) return value
  } catch {
    // A malformed local snapshot falls back to the original sample records.
  }
  return empty()
}

function validateFields(fields: Field[], values: Values) {
  for (const field of fields) {
    const value = values[field.key]
    if (field.required && !text(value)) throw new Error('请填写或选择' + field.label)
    if (!text(value)) continue
    if (field.type === 'number' || field.type === 'currency') {
      const number = Number(value)
      if (!Number.isFinite(number)) throw new Error(field.label + '须填写有效数字')
      if (field.min != null && number < field.min) throw new Error(field.label + '不能小于 ' + field.min)
      if (field.max != null && number > field.max) throw new Error(field.label + '不能超过 ' + field.max)
    }
    if (field.type === 'select' && field.options && !field.options.some((option) =>
      (typeof option === 'string' ? option : option.value) === value
    )) throw new Error('请选择有效的' + field.label)
  }
}

export function createWorkspace(groups: ModuleGroup[], storage: Storage) {
  const registry = new Map<string, Resource>()
  for (const group of groups) {
    for (const resource of group.resources) {
      if (registry.has(resource.slug)) throw new Error('重复页面：' + resource.slug)
      registry.set(resource.slug, resource)
    }
  }

  let persisted: string | null = null
  try { persisted = storage.read() ?? null } catch { /* Read-only browser sessions still see the samples. */ }
  let snapshot = restore(persisted)
  const seeded = new Map<string, Row[]>()
  const listeners = new Set<() => void>()

  function resourceFor(slug: string) {
    const resource = registry.get(slug)
    if (!resource) throw new Error('无法找到页面：' + slug)
    return resource
  }

  function initialRows(slug: string): Row[] {
    const cached = seeded.get(slug)
    if (cached) return cached
    const resource = resourceFor(slug)
    const date = '2026-12-09T09:00:00+08:00'
    const defaults = Object.fromEntries(resource.fields.map((field) => [field.key, field.default]))
    const values = Array.from({ length: SEED_COUNT }, (_, offset): Row => {
      const i = offset + 1
      const fields = resource.seed?.(i) ?? { title: resource.title + ' ' + i }
      return {
        ...defaults,
        ...fields,
        id: text(fields.id || slug + '-' + i),
        title: fields.title,
        status: text(fields.status || resource.initial || resource.statuses?.[0] || '有效'),
        createdAt: text(fields.createdAt || date),
        updatedAt: text(fields.updatedAt || fields.createdAt || date)
      }
    })
    if (new Set(values.map((row) => row.id)).size !== SEED_COUNT) throw new Error('模拟编号重复：' + slug)
    seeded.set(slug, values)
    return values
  }

  function rowsFrom(state: Snapshot, slug: string) {
    const values = initialRows(slug)
    const edits = state.overrides[slug]
    if (!edits) return values.map((row) => ({ ...row }))
    const result = new Map(values.map((record) => [record.id, record]))
    for (const [id, row] of Object.entries(edits)) {
      if (row) result.set(id, row)
      else result.delete(id)
    }
    const base = new Set(values.map((row) => row.id))
    const inserted = Array.from(result.values()).filter((r) => !base.has(r.id)).reverse()
    const originals = values.flatMap((row) => {
      const selected = result.get(row.id)
      return selected ? [selected] : []
    })
    return [...inserted, ...originals].map((row) => ({ ...row }))
  }

  function findIn(state: Snapshot, slug: string, id: string) {
    const edits = state.overrides[slug]
    const row = edits && has(edits, id) ? edits[id] : initialRows(slug).find((record) => record.id === id)
    return row ? { ...row } : undefined
  }

  function transact<T>(actor: string, task: (ctx: Context, draft: Snapshot) => T): T {
    const draft = structuredClone(snapshot)
    const now = new Date().toISOString()
    function write(resource: string, id: string, row: Row | null) {
      draft.overrides[resource] ??= Object.create(null)
      Object.defineProperty(draft.overrides[resource], id, { value: row, enumerable: true, configurable: true, writable: true })
    }

    const ctx: Context = {
      now,
      actor,
      rows: (resource) => rowsFrom(draft, resource),
      find: (resource, id) => findIn(draft, resource, id),
      create(slug, values) {
        const resource = resourceFor(slug)
        const id = text(values.id || slug + '-' + newId())
        if (findIn(draft, slug, id)) throw new Error('业务编号已存在')
        const defaults = Object.fromEntries(resource.fields.map((field) => [field.key, field.default]))
        const row: Row = {
          ...defaults,
          ...values,
          id,
          title: text(values.title),
          status: text(values.status || resource.initial || resource.statuses?.[0] || '有效'),
          createdAt: text(values.createdAt || now),
          updatedAt: now
        }
        if (!row.title) throw new Error('请输入' + (resource.titleLabel || '名称'))
        write(slug, id, row)
        return { ...row }
      },
      update(slug, id, changes) {
        const row = findIn(draft, slug, id)
        if (!row) throw new Error('记录已不存在，请刷新后重试')
        const next: Row = { ...row, ...changes, id, updatedAt: now, title: text(changes.title ?? row.title), status: text(changes.status ?? row.status), createdAt: row.createdAt }
        if (!next.title) throw new Error('名称不能为空')
        write(slug, id, next)
        return { ...next }
      }
    }

    const result = task(ctx, draft)
    // A form may have been left open while another tab posted a transaction.
    // Refuse to replay its assumptions against changed rows or overwrite the other tab's audit.
    if ((storage.read() ?? null) !== persisted) throw new Error('其他窗口已更新资料，请刷新页面并核对后重新办理')
    const serialized = JSON.stringify(draft)
    storage.write(serialized)
    persisted = serialized
    snapshot = draft
    listeners.forEach((listener) => listener())
    return result
  }

  function appendAudit(draft: Snapshot, ctx: Context, resource: string, row: Row, action: string) {
    draft.audit.unshift({ id: newId(), resource, recordId: row.id, title: row.title, action, actor: ctx.actor, at: ctx.now })
    draft.audit = draft.audit.slice(0, 1200)
  }

  return {
    registry,
    rows: (slug: string) => rowsFrom(snapshot, slug),
    find: (slug: string, id: string) => findIn(snapshot, slug, id),
    audit: (slug?: string, id?: string) => snapshot.audit.filter((log) => (!slug || slug === log.resource) && (!id || id === log.recordId)),
    subscribe(listener: () => void) {
      listeners.add(listener)
      return () => listeners.delete(listener)
    },
    add(slug: string, values: Values & { title: string }, actor: string) {
      return transact(actor, (ctx, draft) => {
        const resource = resourceFor(slug)
        if (resource.hideCreate) throw new Error('该记录由业务流程生成')
        validateFields(resource.fields, values)
        resource.validate?.(values, ctx)
        const row = ctx.create(slug, values)
        appendAudit(draft, ctx, slug, row, '新增')
        return row
      })
    },
    edit(slug: string, id: string, changes: Values, actor: string) {
      return transact(actor, (ctx, draft) => {
        const resource = resourceFor(slug)
        if (resource.hideEdit) throw new Error('请通过业务操作更新该记录')
        const previous = ctx.find(slug, id)
        if (!previous) throw new Error('记录已不存在')
        const values = { ...previous, ...changes }
        validateFields(resource.fields, values)
        resource.validate?.(values, ctx, previous)
        const row = ctx.update(slug, id, values)
        appendAudit(draft, ctx, slug, row, '编辑')
        return row
      })
    },
    remove(slug: string, ids: string[], actor: string) {
      return transact(actor, (ctx, draft) => {
        if (resourceFor(slug).hideDelete) throw new Error('该业务记录须保留')
        draft.overrides[slug] ??= Object.create(null)
        for (const id of new Set(ids)) {
          const row = ctx.find(slug, id)
          if (!row) continue
          Object.defineProperty(draft.overrides[slug], id, { value: null, enumerable: true, configurable: true, writable: true })
          appendAudit(draft, ctx, slug, row, '删除')
        }
      })
    },
    run(slug: string, id: string, label: string, values: Values, actor: string) {
      return transact(actor, (ctx, draft) => {
        const resource = resourceFor(slug)
        const action = resource.actions?.find((item) => item.label === label)
        if (!action) throw new Error('未找到该业务操作')
        const row = ctx.find(slug, id)
        if (!row || (action.from && !action.from.includes(row.status)) || action.available?.(row) === false) throw new Error('当前状态不支持该操作')
        validateFields(action.fields ?? [], values)
        action.run(row, values, ctx)
        appendAudit(draft, ctx, slug, row, label)
      })
    },
    backup: () => JSON.stringify({ ...snapshot, version: 1 }, null, 2)
  }
}

export function csvFor(resource: Resource, rows: Row[], resolve?: (field: Field, row: Row) => CellValue) {
  const fields = [
    { key: 'id', label: '编号' },
    { key: 'title', label: resource.titleLabel || '名称' },
    ...resource.fields.filter((field) => !['id', 'title', 'status'].includes(field.key)),
    { key: 'status', label: '状态' }
  ]
  const escape = (value: unknown) => {
    let token = String(value ?? '')
    if (typeof value === 'string' && /^[=+\-@\t\r]/.test(token)) token = "'" + token
    return '"' + token.replace(/"/g, '""') + '"'
  }
  return '\uFEFF' + [fields.map((field) => escape(field.label)).join(','), ...rows.map((row) =>
    fields.map((field) => escape(resolve ? resolve(field, row) : row[field.key])).join(',')
  )].join('\r\n')
}

type CellValue = Values[string]

