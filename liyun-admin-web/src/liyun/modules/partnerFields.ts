import type { Context, Field } from '../model.ts'
import { ensure, requiredText } from './partnerRules.ts'

export function text(key: string, label: string, options: Partial<Field> = {}): Field {
  return { key, label, required: !options.readonly, ...options }
}
export function choice(key: string, label: string, options: readonly string[], base: Partial<Field> = {}): Field {
  return text(key, label, { type: 'select', options, ...base })
}
export function ref(key: string, label: string, target: string, base: Partial<Field> = {}): Field {
  return text(key, label, { type: 'relation', relation: target, ...base })
}
export function date(key: string, label: string, base: Partial<Field> = {}): Field {
  return text(key, label, { type: 'date', ...base })
}
export function number(key: string, label: string, base: Partial<Field> = {}): Field {
  return text(key, label, { type: 'number', min: 0, ...base })
}
export function currency(key: string, label: string, base: Partial<Field> = {}): Field {
  return text(key, label, { type: 'currency', min: 0, step: 0.01, ...base })
}
export function flag(key: string, label: string, base: Partial<Field> = {}): Field {
  return { key, label, type: 'switch', default: false, ...base }
}
export function note(key: string, label: string, base: Partial<Field> = {}) {
  return text(key, label, { type: 'textarea', ...base })
}
export const proof = (label = '证明及附件编号') => text('proof', label)
export const seq = (value: number) => String(value).padStart(4, '0')
export const related = (slug: string, i: number) => slug + '-' + i

export function record(ctx: Context, resource: string, id: unknown, label: string) {
  const row = ctx.find(resource, requiredText(id, label))
  ensure(row, '未找到' + label)
  return row
}
