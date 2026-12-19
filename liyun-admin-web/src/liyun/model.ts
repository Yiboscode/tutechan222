export type Cell = string | number | boolean | null | undefined
export type Values = Record<string, Cell>
export type Row = Values & {
  id: string
  title: string
  status: string
  createdAt: string
  updatedAt: string
}

export interface Field {
  key: string
  label: string
  type?: 'text' | 'textarea' | 'number' | 'currency' | 'date' | 'datetime' | 'select' | 'switch' | 'relation'
  options?: readonly (string | { label: string; value: string | number })[]
  relation?: string
  required?: boolean
  readonly?: boolean
  table?: boolean
  min?: number
  max?: number
  step?: number
  default?: Cell
  help?: string
}

export interface Context {
  rows(resource: string): Row[]
  find(resource: string, id: string): Row | undefined
  create(resource: string, values: Values & { title: string }): Row
  update(resource: string, id: string, changes: Values): Row
  now: string
  actor: string
}

export interface Action {
  label: string
  from?: readonly string[]
  available?(row: Row): boolean
  fields?: Field[]
  confirm?: string
  run(row: Row, input: Values, ctx: Context): void
}

export interface Resource {
  slug: string
  title: string
  description?: string
  titleLabel?: string
  statuses?: readonly string[]
  initial?: string
  fields: Field[]
  seed?(i: number): Values & { title: string }
  actions?: Action[]
  validate?(values: Values, ctx: Context, previous?: Row): void
  hideCreate?: boolean
  hideDelete?: boolean
  hideEdit?: boolean
  report?: boolean
}

export interface ModuleGroup {
  key: string
  title: string
  icon?: string
  resources: Resource[]
}

export const cities = ['张家界市', '常德市', '长沙市', '湘西州', '怀化市', '益阳市', '岳阳市', '衡阳市', '株洲市', '郴州市'] as const
export const staffNames = ['李晓林', '陈文静', '罗佳宁', '张俊峰', '王晨曦', '周思琪', '田明远', '赵雨晴', '刘若涵', '彭建华', '吴思敏', '杨静'] as const
export const productNames = ['张家界高山莓茶', '山花土蜂蜜', '土家烟熏腊肉', '山珍干香菇', '澧沄 15L 桶装水', '澧沄 12.5L 桶装水', '森林岩隙 520mL 瓶装水', '湘西野生葛粉'] as const

export function pick<T>(values: readonly T[], i: number): T {
  return values[((i - 1) % values.length + values.length) % values.length]!
}

export function mockDate(i: number): string {
  return new Date(Date.UTC(2026, 11, 9 - ((i - 1) % 95))).toISOString().slice(0, 10)
}

