/** Cookie-session transport for the mobile collaboration workspace. No mock data or role overrides. */
export interface WorkPerson {
  id: string
  name: string
  role: string
  department: string
  city_id: string | null
  duties: string[]
  channel: boolean
}
export interface WorkSession {
  csrf_token: string
  user: { name: string; must_change_password: boolean }
}
export interface Budget {
  configured: boolean
  limit_cents: number
  used_cents: number
  held_cents: number
  period: string
}
export interface WorkItem {
  id: string
  title: string
  kind: string
  applicant: string
  department: string
  amount_cents: number
  updated_at: number
  stage: string
  status: number
  version: number
  can_review: boolean
  mine: boolean
  form: Record<string, string | number | string[]> & { attachments?: string[] }
  route: string[]
  history: {
    version: number
    actor: string
    action: string
    note: string
    stage: string
    created_at: number
  }[]
  budget?: Budget
}
export interface Trip {
  id: string
  number: string
  store: string
  community: string
  phase: string
  version: number
  rider_name: string | null
  exception_note: string | null
  units: number
  items: { name: string; quantity: number }[]
}
export interface Rider {
  id: string
  name: string
  active_count: number
}
export class WorkFailure extends Error {
  code: string
  status: number
  constructor(message: string, code = '', status = 0) {
    super(message)
    this.code = code
    this.status = status
  }
}
export type WorkApi = <T>(path: string, body?: object, method?: 'POST' | 'PUT') => Promise<T>
export function workApi(csrf: () => string, transport: typeof fetch = fetch): WorkApi {
  return async function call<T>(path: string, body?: object, method: 'POST' | 'PUT' = 'POST'): Promise<T> {
    const onboarding =
      (body === undefined && /^\/admin\/merchant-applications(?:\?|$)/.test(path)) ||
      (body !== undefined && method === 'POST' && /^\/admin\/merchant-applications\/[\w-]+\/decision$/.test(path)) ||
      (path === '/cities' && body === undefined) ||
      (path === '/admin/users' && body !== undefined && method === 'POST')
    const refund =
      body === undefined
        ? /^\/refunds(?:\?|$)/.test(path)
        : method === 'POST' && /^\/refunds\/[a-zA-Z0-9_-]+\/decision$/.test(path)
    const paper =
      body === undefined
        ? /^\/admin\/paper-tickets(?:\/(options|batches))?(?:\?|$)/.test(path)
        : method === 'POST' &&
          /^\/admin\/paper-tickets\/(?:batches|(?:batches\/)?[a-zA-Z0-9_-]+\/void)$/.test(path)
    if ((!onboarding && !paper && !refund && !/^\/(auth|work)\//.test(path)) || path.includes('..'))
      throw new WorkFailure('业务路径无效')
    const token = csrf()
    const write = body !== undefined
    const multipart = typeof FormData !== 'undefined' && body instanceof FormData
    if (multipart && (method !== 'POST' || path !== '/work/files'))
      throw new WorkFailure('文件上传路径无效')
    if (write && !token && path !== '/auth/login') throw new WorkFailure('请重新登录岗位账号', 'CSRF', 401)
    const response = await transport('/mall-api' + path, {
      method: write ? method : 'GET',
      headers: {
        Accept: 'application/json',
        ...(write && !multipart ? { 'Content-Type': 'application/json' } : {}),
        ...(write && token ? { 'X-CSRF-Token': token } : {}),
      },
      credentials: 'same-origin',
      redirect: 'error',
      cache: 'no-store',
      signal: AbortSignal.timeout(multipart ? 300000 : 15000),
      body: multipart ? body : write ? JSON.stringify(body) : undefined,
    }).catch(() => {
      throw new WorkFailure('连接业务后台失败，请检查网络后刷新')
    })
    const payload = await response.json().catch(() => null)
    if (!response.ok || !payload || typeof payload !== 'object' || !('data' in payload)) {
      throw new WorkFailure(
        payload?.error?.message || '本站业务服务尚未连接，请检查 /mall-api 配置',
        payload?.error?.code || '',
        response.status
      )
    }
    return payload.data as T
  }
}
export const kinds: Record<string, string> = {
  leave: '请假',
  expenses: '报销',
  seal: '用章',
  purchase: '采购',
  contracts: '合同',
  trip: '出差',
  outing: '外出',
}
export const dutyNames: Record<string, string> = {
  employee: '员工',
  manager: '部门主管',
  hr: '人事主管',
  finance: '财务复核员',
  city_lead: '城市负责人',
  observer: '业务查阅员',
  buyer: '采购负责人',
  legal: '法务专员',
  risk: '风控负责人',
  budget: '预算负责人',
  dispatcher: '配送调度',
  warehouse: '仓管员',
  channel: '渠道人员',
}
export const stages: Record<string, string> = {
  manager: '部门审批',
  hr: '人事复核',
  finance: '财务复核',
  buyer: '采购审核',
  legal: '法务复核',
  risk: '风控复核',
  budget: '预算确认',
  revision: '补件',
  applicant: '申请人',
}
export const decisions: Record<string, string> = {
  submit: '发起申请',
  resubmit: '补件重提',
  approve: '同意',
  return: '退回补件',
  reject: '驳回',
  withdraw: '撤回',
}
export const fields: Record<string, string> = {
  leave_type: '请假类型',
  start: '开始日期',
  end: '结束日期',
  deputy: '交接人',
  category: '类别',
  date: '业务日期',
  amount_cents: '申请金额',
  invoice: '发票号码',
  payee: '收款人',
  seal: '印章类型',
  document: '文件',
  copies: '份数',
  direction: '文件方向',
  item: '采购内容',
  quantity: '数量',
  price_cents: '单价',
  supplier: '供应商',
  counterparty: '相对方',
  risk: '风险等级',
  revision: '合同版本',
  destination: '目的地',
  transport: '交通方式',
  start_time: '开始时间',
  end_time: '结束时间',
}
export const phases: Record<string, string> = {
  pool: '待派单',
  accepted: '待装车',
  loaded: '待出发',
  departed: '配送中',
  checked: '已签到',
  signed: '已签收',
}
export const money = (cents: number) =>
  '¥' + (cents / 100).toLocaleString('zh-CN', { minimumFractionDigits: 2, maximumFractionDigits: 2 })
export const stamp = (time: number) =>
  new Date(time * 1000).toLocaleString('zh-CN', { timeZone: 'Asia/Shanghai', hour12: false })
export const status = (row: WorkItem) =>
  row.status === 2
    ? '已通过'
    : row.status === 3
    ? '已驳回'
    : row.status === 4
    ? '已撤回'
    : '待' + (stages[row.stage] || '处理')
export const names = (person: WorkPerson) =>
  [person.role === 'admin' && '总部管理员', ...person.duties.map((d) => dutyNames[d])]
    .filter(Boolean)
    .join('、') || '未分配内部岗位'

// This is only a preview of the internal grants. Ordinary rider, store, merchant
// and administrator entries come from the account, not from the set of checkboxes.
export function officeAccess(duties: string[]) {
  const has = (d: string) => duties.includes(d)
  const board = has('observer') || has('city_lead')
  const office = duties.some((d) => d !== 'observer' && Object.hasOwn(dutyNames, d))
  const reviewer =
    has('city_lead') || ['manager', 'hr', 'finance', 'buyer', 'legal', 'risk', 'budget'].some(has)
  const station = has('dispatcher') || has('warehouse')
  const links = [
    ...(office ? ['发起申请', '我的申请', '待补件'] : []),
    ...(reviewer ? ['待我审批', '我已办理'] : []),
    ...(board ? ['部门概览'] : []),
    ...(station ? ['调度仓储'] : []),
    ...(has('channel') ? ['城市与渠道'] : []),
  ]
  return { board, office, reviewer, station, links }
}
export function toCents(raw: string): number {
  if (!/^\d{1,10}(\.\d{1,2})?$/.test(raw.trim()))
    throw new WorkFailure('请输入正确的预算金额，最多保留两位小数')
  const [whole, tail = ''] = raw.trim().split('.')
  const n = Number(whole) * 100 + Number(tail.padEnd(2, '0'))
  if (n > 100000000000) throw new WorkFailure('预算金额过大')
  return n
}
