import { computed, ref } from 'vue'
import { cities } from './model.ts'
import type { ModuleGroup, Row, Field } from './model.ts'
import { createWorkspace, STORAGE_KEY } from './workspace.ts'

const modules = import.meta.glob<Record<string, ModuleGroup[]>>('./modules/*.ts', { eager: true })
const order = ['commerce', 'fulfillment', 'partners', 'office', 'system']
export const groups = order.flatMap(name => modules['./modules/' + name + '.ts']?.[name] ?? [])
export const sourceFor = (slug: string) => groups.find(group => group.resources.some(resource => resource.slug === slug))
export const linkFor = (slug: string) => '/workspace/' + slug
export const store = createWorkspace(groups, {
  read: () => localStorage.getItem(STORAGE_KEY),
  write: (value) => localStorage.setItem(STORAGE_KEY, value)
})
export const revision = ref(0)
store.subscribe(() => { revision.value++ })

type Role = '总部管理员' | '城市负责人' | '财务复核员' | '业务查阅员'
export const roles: Role[] = ['总部管理员', '城市负责人', '财务复核员', '业务查阅员']
export const role = ref<Role>('总部管理员')
export const cityScope = ref<string>(cities[0])
export const actor = computed(() => role.value === '总部管理员' ? '运营管理员' : role.value)
const roleRecord = computed(() => {
  revision.value
  return store.registry.has('system-roles') ? store.find('system-roles', 'system-roles-' + (roles.indexOf(role.value) + 1)) : undefined
})
export const writable = computed(() => roleRecord.value?.status !== '停用' && (roleRecord.value?.canEdit ?? role.value !== '业务查阅员'))
export const canExport = computed(() => roleRecord.value?.status !== '停用' && (roleRecord.value?.canExport ?? true))
export const availableGroups = computed(() => {
  if (role.value !== '总部管理员' && roleRecord.value?.status === '停用') return []
  const grants = String(roleRecord.value?.groups || '').split(/[,，、\s]+/).filter(Boolean)
  return groups.filter(group => role.value === '总部管理员' || (grants.length ? grants.includes(group.key) || grants.includes(group.title) : !['organization', 'systems'].includes(group.key)))
})
export const canView = (slug: string) => availableGroups.value.some(group => group.resources.some(resource => resource.slug === slug))

export function scoped(rows: Row[]) {
  if (roleRecord.value?.scope !== '本城市') return rows
  return rows.filter(row => {
    const cityGrant = row.cityId && store.registry.has('city-grants') ? store.find('city-grants', String(row.cityId)) : undefined
    const city = row.city || row.cityName || cityGrant?.cityName
    return !city || city === cityScope.value
  })
}

export function labelOf(field: Field, row: Row) {
  const value = row[field.key]
  if (field.type === 'relation' && field.relation && typeof value === 'string' && store.registry.has(field.relation)) {
    return store.find(field.relation, value)?.title || value
  }
  if (field.type === 'switch') return value ? '是' : '否'
  if (field.type === 'currency' && typeof value === 'number') return new Intl.NumberFormat('zh-CN', { style: 'currency', currency: 'CNY' }).format(value)
  if (typeof value === 'string' && (field.type === 'datetime' || /At$/.test(field.key))) {
    return value.replace('T', ' ').replace(/(?:\.\d+)?Z$/, '').slice(0, 19)
  }
  const option = field.options?.find(item => typeof item !== 'string' && item.value === value)
  if (typeof option === 'object') return option.label
  return value
}

export function download(name: string, content: string, type: string) {
  const url = URL.createObjectURL(new Blob([content], { type }))
  const anchor = document.createElement('a')
  anchor.href = url
  anchor.download = name
  anchor.click()
  setTimeout(() => URL.revokeObjectURL(url), 1000)
}

export function tagType(status: string) {
  if (/驳回|失败|作废|逾期|不合格|异常|停用|冻结|违规/.test(status)) return 'danger'
  if (/待|草稿|申请|复核|处理中|进行|审核中|待办/.test(status)) return 'warning'
  if (/已|有效|合格|可用|完成|正常|启用|在岗|在职/.test(status)) return 'success'
  return 'info'
}
