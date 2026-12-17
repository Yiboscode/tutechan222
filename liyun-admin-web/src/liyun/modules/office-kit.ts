import { cities, mockDate, pick, staffNames } from '../model.ts'
import type { Action, Cell, Context, Field, Row, Values } from '../model.ts'

export const departments = ['综合管理部', '行政人事部', '财务部', '运营部', '产品采购部', '仓储物流部', '销售管理部', '技术部'] as const
export const employee = (index: number) => pick(staffNames, index)
export const department = (index: number) => pick(departments, index)
export const city = (index: number) => pick(cities, index)

export function field(key: string, label: string, type: Field['type'] = 'text', options: Partial<Field> = {}): Field {
  return { key, label, type, ...options }
}

export const select = (key: string, label: string, options: NonNullable<Field['options']>, required = true) => field(key, label, 'select', { options, required })
export const relation = (key: string, label: string, resource: string, required = true) => field(key, label, 'relation', { relation: resource, required })
export const required = (key: string, label: string, type: Field['type'] = 'text') => field(key, label, type, { required: true })
export const money = (key: string, label: string, readOnly = false) => field(key, label, 'currency', { min: 0, step: 0.01, required: !readOnly, readonly: readOnly })
export const integer = (key: string, label: string, min = 0, max?: number) => field(key, label, 'number', { min, max, step: 1, required: true })
export const departmentField = select('department', '部门', departments)
export const cityField = select('city', '城市', cities)
export const notes = (key: string, label: string, mustFill = false) => field(key, label, 'textarea', { required: mustFill, table: false })

export function value(input: Cell) {
  return String(input ?? '').trim()
}

export function amount(input: Cell, label = '金额', allowZero = true) {
  const number = Number(input)
  if (input == null || input === '' || !Number.isFinite(number) || number < 0 || (!allowZero && number === 0)) {
    throw new Error(`${label}须为${allowZero ? '不小于零的' : '大于零的'}有效数值`)
  }
  return number
}

export const roundMoney = (input: number) => Math.round((input + Number.EPSILON) * 100) / 100
export const datePlus = (day: string, offset: number) => new Date(Date.parse(`${day.slice(0, 10)}T00:00:00Z`) + offset * 86_400_000).toISOString().slice(0, 10)
export const dated = (index: number, offset = 0) => datePlus(mockDate(index), offset)
export const numbered = (prefix: string, index: number) => `${prefix}-2026-${String(index).padStart(4, '0')}`
export const recordId = (resource: string, index: number) => `${resource}-${index}`
export const nowDay = (ctx: Context) => ctx.now.slice(0, 10)

export function dayRange(start: Cell, end: Cell) {
  const first = Date.parse(value(start))
  const last = Date.parse(value(end))
  if (!Number.isFinite(first) || !Number.isFinite(last) || last < first) {
    throw new Error('请选择有效日期，结束日期不得早于开始日期')
  }
  return Math.floor((last - first) / 86_400_000) + 1
}

export function clockMinutes(input: Cell) {
  const match = /^([01]\d|2[0-3]):([0-5]\d)$/.exec(value(input))
  if (!match) throw new Error('请输入 24 小时制时间，例如 09:00')
  return Number(match[1]) * 60 + Number(match[2])
}

export function hoursBetween(start: Cell, end: Cell) {
  const duration = clockMinutes(end) - clockMinutes(start)
  if (duration <= 0) throw new Error('结束时间须晚于开始时间')
  return Math.round(duration / 60 * 100) / 100
}

export function noteText(input: Cell, label = '意见') {
  const text = value(input)
  if (!text) throw new Error(`请填写${label}`)
  return text
}

export type Change = (row: Row, input: Values, ctx: Context) => Values | void

export function move(slug: string, label: string, from: readonly string[], status: string, fields: Field[] = [], changes?: Change): Action {
  return {
    label,
    from,
    fields,
    run(row, input, ctx) {
      if (!from.includes(row.status)) throw new Error('记录状态已变化，请刷新后重试')
      const patch = changes?.(row, input, ctx)
      ctx.update(slug, row.id, { ...patch, status })
    },
  }
}

export function notify(ctx: Context, title: string, receiver: string, source: string, summary: string, channel = '站内') {
  ctx.create('enterprise-notices', { title, receiver, source, summary, channel, retries: 0, status: '待发送' })
}
