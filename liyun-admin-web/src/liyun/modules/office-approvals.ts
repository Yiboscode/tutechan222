import { pick } from '../model.ts'
import type { Action, Context, Field, Resource, Row, Values } from '../model.ts'
import {
  amount, city, cityField, dated, dayRange, department, departmentField, employee, field, hoursBetween,
  integer, money, move, noteText, notes, notify, numbered, recordId, relation, required, roundMoney, select, value,
} from './office-kit.ts'

const stages = ['待部门审批', '待人事复核', '待采购审核', '待财务复核', '待法务复核', '待风控复核', '待预算确认'] as const
type Stage = (typeof stages)[number]

interface Approval {
  slug: string
  title: string
  code: string
  fields: Field[]
  seed(index: number): Values
  validate(values: Values): void
  afterDepartment?: (row: Row) => Stage | undefined
  afterStage?: (row: Row) => Stage | undefined
  compute?: (row: Row) => Values
  budget?: boolean
  payment?: boolean
}

const days = (v: Values) => dayRange(v.start, v.end)
const workload = (v: Values) => hoursBetween(v.startTime, v.endTime)
const expenseTotal = (v: Values) => roundMoney(amount(v.transport || 0) + amount(v.hotel || 0) + amount(v.other || 0))
const purchaseTotal = (v: Values) => roundMoney(amount(v.quantity, '数量', false) * amount(v.unitPrice, '含税单价', false))
const activeTasks = ['待办理', '已转办']
const completed = ['已通过', '已驳回', '已撤回']
const ownerFor: Record<Stage, string> = {
  待部门审批: '部门主管', 待人事复核: '人事主管', 待采购审核: '采购负责人', 待财务复核: '财务会计',
  待法务复核: '法务专员', 待风控复核: '风险控制负责人', 待预算确认: '预算负责人',
}

function assigneeFor(row: Row, stage: Stage) {
  if (stage === '待部门审批') {
    if (row.subject === '城市分公司') return `${row.city}负责人`
    if (row.subject === '授权门店经营主体') return `${row.city}门店运营主管`
    return `${row.department}主管`
  }
  if (stage === '待财务复核' && row.subject === '城市分公司') return `${row.city}财务会计`
  return ownerFor[stage]
}

const approvals: Approval[] = [
  {
    slug: 'oa-leave', title: '请假申请', code: 'LV',
    fields: [select('leaveType', '请假类型', ['年假', '事假', '病假', '调休', '陪产假']), required('start', '开始日期', 'date'), required('end', '结束日期', 'date'),
      field('days', '请假天数', 'number', { readonly: true }), required('deputy', '交接人'), notes('handover', '交接事项', true)],
    seed: (i) => ({ leaveType: pick(['年假', '病假', '调休', '事假'], i), start: dated(i), end: dated(i, i % 4), days: i % 4 + 1, deputy: employee(i + 1), handover: '请接收人跟进待回复事项和日常检查。' }),
    validate: days, compute: (row) => ({ days: days(row) }), afterDepartment: (row) => days(row) >= 3 || row.leaveType === '病假' ? '待人事复核' : undefined,
  },
  {
    slug: 'oa-expenses', title: '报销申请', code: 'EXP', budget: true, payment: true,
    fields: [select('expenseType', '费用类型', ['差旅', '办公', '业务招待']), required('occurred', '发生日期', 'date'),
      money('transport', '交通费'), money('hotel', '住宿费'), money('other', '其他费用'), money('amount', '报销合计', true),
      required('invoiceNo', '发票号码'), required('payee', '收款人'), relation('budget', '预算项目', 'fin-budgets')],
    seed: (i) => ({ expenseType: pick(['差旅', '办公', '业务招待'], i), occurred: dated(i), transport: 100 + i * 7, hotel: 420 + i * 11, other: 60, amount: 580 + i * 18,
      invoiceNo: numbered('INV', i), payee: employee(i), budget: recordId('fin-budgets', i) }),
    validate(v) { if (expenseTotal(v) <= 0 || !value(v.invoiceNo)) throw new Error('报销金额须大于零且应登记发票号码') },
    compute: (row) => ({ amount: expenseTotal(row) }), afterDepartment: () => '待财务复核',
  },
  {
    slug: 'oa-seal', title: '用章申请', code: 'SEAL',
    fields: [select('seal', '印章类型', ['公章', '合同章', '财务章', '业务专用章']), required('document', '用印文件'),
      relation('contract', '关联合同', 'oa-contracts', false), integer('copies', '用章份数', 1, 99), required('useOn', '使用日期', 'date'), select('external', '文件方向', ['内部留存', '对外送达'])],
    seed: (i) => ({ seal: pick(['公章', '合同章', '财务章', '业务专用章'], i), document: `${department(i)}合作文件 ${i}`, contract: recordId('oa-contracts', i), copies: i % 8 + 1, useOn: dated(i, 7), external: pick(['内部留存', '对外送达'], i) }),
    validate(v) { if (!Number.isInteger(Number(v.copies)) || Number(v.copies) < 1 || Number(v.copies) > 99) throw new Error('用章份数须为 1 到 99 的整数') },
    afterDepartment: (row) => row.seal === '合同章' || row.external === '对外送达' ? '待法务复核' : row.seal === '财务章' ? '待财务复核' : undefined,
  },
  {
    slug: 'oa-purchase', title: '采购申请', code: 'REQ', budget: true, payment: true,
    fields: [select('kind', '采购品类', ['包装', '办公用品', '原辅料', '仓储设备', '服务']), required('item', '采购内容'),
      integer('quantity', '采购数量', 1), money('unitPrice', '含税单价'), money('amount', '采购预算', true),
      required('supplier', '拟选供应商'), required('needBy', '期望到货日', 'date'), relation('budget', '预算项目', 'fin-budgets'), notes('quotations', '比价记录', true)],
    seed: (i) => ({ kind: pick(['包装', '办公用品', '原辅料', '仓储设备', '服务'], i), item: `区域运营采购批次 ${i}`, quantity: 10 + i, unitPrice: 125 + i * 15,
      amount: (10 + i) * (125 + i * 15), supplier: `湘西供应商 ${1 + i % 12}`, needBy: dated(i, 14), budget: recordId('fin-budgets', i), quotations: '已询三家，记录交期、含税单价和服务承诺。' }),
    validate(v) { if (!Number.isInteger(Number(v.quantity))) throw new Error('采购数量须为整数'); purchaseTotal(v) },
    compute: (row) => ({ amount: purchaseTotal(row) }), afterDepartment: () => '待采购审核',
    afterStage: (row) => {
      if (row.status === '待采购审核') return row.kind === '服务' ? '待法务复核' : '待财务复核'
      if (row.status === '待法务复核') return '待财务复核'
    },
  },
  {
    slug: 'oa-contracts', title: '合同审批', code: 'CTR',
    fields: [select('kind', '合同类型', ['采购合同', '服务合同', '合作协议', '保密协议']), required('counterparty', '相对方'),
      money('amount', '合同金额'), select('risk', '风险等级', ['低', '中', '高']), required('start', '生效日期', 'date'), required('end', '到期日期', 'date'),
      required('contractVersion', '合同版本'), notes('clauses', '重点条款', true)],
    seed: (i) => ({ kind: pick(['采购合同', '服务合同', '合作协议', '保密协议'], i), counterparty: `合作主体 ${1 + i % 24}`, amount: i * 2680, risk: pick(['低', '中', '高'], i),
      start: dated(i), end: dated(i, 365), contractVersion: `V${1 + i % 4}`, clauses: '核对付款节点、交付验收、保密责任及合同期限。' }),
    validate(v) { dayRange(v.start, v.end); amount(v.amount) }, afterDepartment: () => '待法务复核',
    afterStage: (row) => row.status === '待法务复核' && (row.risk === '高' || Number(row.amount) >= 100_000) ? '待风控复核' : undefined,
  },
  {
    slug: 'oa-trip', title: '出差申请', code: 'TRP',
    fields: [required('destination', '出差目的地'), select('transport', '交通方式', ['高铁', '飞机', '汽车', '自驾']),
      required('start', '开始日期', 'date'), required('end', '结束日期', 'date'), field('days', '出差天数', 'number', { readonly: true }),
      money('amount', '预计差旅费'), notes('itinerary', '行程及任务', true)],
    seed: (i) => ({ destination: city(i + 2), transport: pick(['高铁', '飞机', '汽车', '自驾'], i), start: dated(i), end: dated(i, 1 + i % 4),
      days: 2 + i % 4, amount: 900 + i * 70, itinerary: `到${city(i + 2)}复核合作门店交付情况。` }),
    validate(v) { days(v); amount(v.amount) }, compute: (row) => ({ days: days(row) }), afterDepartment: (row) => Number(row.amount) >= 5000 ? '待财务复核' : undefined,
  },
  {
    slug: 'oa-outing', title: '外出申请', code: 'OUT',
    fields: [required('day', '外出日期', 'date'), required('startTime', '开始时间'), required('endTime', '结束时间'),
      field('hours', '外出时长', 'number', { readonly: true }), required('destination', '前往地点'), notes('purpose', '外出事由', true)],
    seed: (i) => ({ day: dated(i), startTime: '13:30', endTime: '16:30', hours: 3, destination: `${city(i)}社区合作门店`, purpose: '完成门店现场核验与签收资料整理。' }),
    validate: workload, compute: (row) => ({ hours: workload(row) }),
  },
]

function closeTasks(ctx: Context, slug: string, id: string, status = '已办理') {
  for (const task of ctx.rows('oa-tasks')) {
    if (task.source === slug && task.businessId === id && activeTasks.includes(task.status)) {
      ctx.update('oa-tasks', task.id, { status, completedAt: ctx.now })
    }
  }
}

function newTask(ctx: Context, slug: string, row: Row, stage: Stage, assignee = assigneeFor(row, stage)) {
  ctx.create('oa-tasks', { title: row.title, source: slug, businessId: row.id, applicant: row.applicant,
    assignee, stage, due: row.due, city: row.city, department: row.department, status: '待办理' })
}

function audit(row: Row, ctx: Context, description: string) {
  return [value(row.approvalTrail), `${ctx.now.slice(0, 16).replace('T', ' ')} · ${ctx.actor} · ${description}`].filter(Boolean).join('\n')
}

function reserve(row: Row, ctx: Context) {
  const budget = ctx.find('fin-budgets', value(row.budget))
  const current = Number(row.reserved || 0)
  const requested = amount(row.amount, '预算占用金额', false)
  if (!budget || budget.status !== '执行中') throw new Error('请选择执行中的预算项目')
  const available = Number(budget.limit) - Number(budget.used || 0) - Number(budget.reserve || 0) + current
  if (requested > available + 0.001) return false
  ctx.update('fin-budgets', budget.id, { reserve: roundMoney(Number(budget.reserve || 0) + requested - current) })
  return true
}

function accountForBudget(row: Row, ctx: Context, use: boolean) {
  const held = Number(row.reserved || 0)
  if (!held) return
  const budget = ctx.find('fin-budgets', value(row.budget))
  if (!budget) throw new Error('预算项目已不可用，请核对关联台账')
  if (Number(budget.reserve || 0) < held - 0.001) throw new Error('预算占用记录不一致，请核对余额')
  ctx.update('fin-budgets', budget.id, { reserve: roundMoney(Number(budget.reserve) - held), used: roundMoney(Number(budget.used || 0) + (use ? held : 0)) })
}

function submitApproval(config: Approval, row: Row, ctx: Context) {
  config.validate(row)
  const source = { ...row, ...config.compute?.(row) }
  const hasBudget = config.budget ? reserve(source, ctx) : false
  const status: Stage = config.budget && !hasBudget ? '待预算确认' : '待部门审批'
  const definition = ctx.rows('oa-flow-definitions').find((item) => item.flow === config.slug && item.status === '已发布')
  closeTasks(ctx, config.slug, row.id, '已撤销')
  newTask(ctx, config.slug, row, status)
  const assignee = assigneeFor(row, status)
  ctx.update(config.slug, row.id, { ...config.compute?.(row), status, reserved: hasBudget ? source.amount : 0,
    approvalVersion: definition?.version || row.approvalVersion || 1, assignee, approvalTrail: audit(row, ctx, `提交至${assignee}`) })
}

function approve(config: Approval, row: Row, input: Values, ctx: Context) {
  if (!stages.includes(row.status as Stage)) throw new Error('当前状态没有待审批事项')
  let next: Stage | undefined
  let reserved = Number(row.reserved || 0)
  if (row.status === '待预算确认') {
    if (!reserve(row, ctx)) throw new Error('预算余额不足，请先在预算台账完成追加或降低申请金额')
    reserved = Number(row.amount)
    next = '待部门审批'
  } else if (row.status === '待部门审批') next = config.afterDepartment?.(row)
  else next = config.afterStage?.(row)
  closeTasks(ctx, config.slug, row.id)
  const comment = value(input.comment) || '同意'
  const update: Values = { status: next || '已通过', approvalTrail: audit(row, ctx, comment), assignee: next ? assigneeFor(row, next) : '', reserved }
  if (next) newTask(ctx, config.slug, row, next)
  else {
    accountForBudget(row, ctx, true)
    update.reserved = 0
    if (config.payment && !ctx.rows('fin-payments').some((payment) => payment.source === row.id)) {
      ctx.create('fin-payments', { title: `${row.title}付款申请`, source: row.id, paymentType: config.budget && config.slug === 'oa-purchase' ? '采购' : '报销',
        amount: Number(row.amount), payee: value(row.supplier || row.payee || row.applicant), department: row.department, status: '草稿' })
    }
    notify(ctx, `${row.title}已审批`, value(row.applicant), row.id, comment)
  }
  ctx.update(config.slug, row.id, update)
}

function returnApproval(config: Approval, row: Row, input: Values, ctx: Context, next: string) {
  const reason = noteText(input.reason, '办理意见')
  closeTasks(ctx, config.slug, row.id, next === '已撤回' ? '已撤销' : '已办理')
  accountForBudget(row, ctx, false)
  ctx.update(config.slug, row.id, { status: next, reserved: 0, assignee: '', approvalTrail: audit(row, ctx, `${next}：${reason}`) })
  notify(ctx, `${row.title}${next}`, value(row.applicant), row.id, reason)
}

function approvalActions(config: Approval): Action[] {
  return [
    { label: '提交审批', from: ['草稿', '待补件', '已撤回'], run: (row, _input, ctx) => submitApproval(config, row, ctx) },
    { label: '同意审批', from: stages, fields: [notes('comment', '审批意见')], run: (row, input, ctx) => approve(config, row, input, ctx) },
    { label: '退回补件', from: stages, fields: [notes('reason', '补件要求', true)], run: (row, input, ctx) => returnApproval(config, row, input, ctx, '待补件') },
    { label: '驳回', from: stages, fields: [notes('reason', '驳回意见', true)], run: (row, input, ctx) => returnApproval(config, row, input, ctx, '已驳回') },
    { label: '撤回', from: [...stages, '待补件'], fields: [notes('reason', '撤回原因', true)], run: (row, input, ctx) => returnApproval(config, row, input, ctx, '已撤回') },
    { label: '转办', from: stages, fields: [required('assignee', '转办给'), notes('reason', '转办备注')], run(row, input, ctx) {
      const assignee = noteText(input.assignee, '接收人')
      closeTasks(ctx, config.slug, row.id)
      newTask(ctx, config.slug, row, row.status as Stage, assignee)
      ctx.update(config.slug, row.id, { assignee, approvalTrail: audit(row, ctx, `转办给 ${assignee} ${value(input.reason)}`) })
    } },
    { label: '抄送', from: [...stages, ...completed], fields: [required('receiver', '抄送给'), notes('message', '抄送说明')], run(row, input, ctx) {
      const receiver = noteText(input.receiver, '抄送人')
      notify(ctx, `审批抄送：${row.title}`, receiver, row.id, value(input.message) || value(row.subject))
      ctx.update(config.slug, row.id, { approvalTrail: audit(row, ctx, `抄送 ${receiver}`) })
    } },
    { label: '发送提醒', from: stages, run(row, _input, ctx) {
      const overdue = value(row.due) && value(row.due) < ctx.now.slice(0, 10)
      notify(ctx, `${overdue ? '超时' : '待办'}提醒：${row.title}`, value(row.assignee) || assigneeFor(row, row.status as Stage), row.id, `办理截止 ${row.due}`)
    } },
  ]
}

function approvalResource(config: Approval): Resource {
  const statuses = ['草稿', ...stages, '待补件', ...completed]
  return {
    slug: config.slug, title: config.title, statuses, initial: '草稿', description: '保留申请资料、适用审批版本与办理轨迹。按业务条件将待办交给下一审批岗位。',
    fields: [required('applicant', '申请人'), departmentField, cityField, required('subject', '申请主体'), required('due', '办理截止日', 'date'),
      ...config.fields, notes('reason', '申请说明', true), field('attachments', '附件标识', 'text', { table: false }),
      field('approvalVersion', '审批版本', 'number', { readonly: true, default: 1 }), field('assignee', '待办人', 'text', { readonly: true }),
      field('approvalTrail', '审批轨迹', 'textarea', { readonly: true, table: false })],
    seed(i) {
      const status = pick(['草稿', '待部门审批', '待补件', '已通过', '已驳回', '已撤回'], i)
      return { title: `${config.title} ${numbered(config.code, i)}`, status, applicant: employee(i), department: department(i), city: city(i),
        subject: pick(['总部运营主体', '城市分公司', '授权门店经营主体'], i), due: dated(i, 8), reason: `按${department(i)}职责申请并提交相关附件。`,
        attachments: `${numbered(config.code, i)}-附件.pdf`, approvalVersion: 1 + i % 3, assignee: status === '待部门审批' ? '部门主管' : '',
        approvalTrail: status === '草稿' ? '' : `${dated(i)} · ${employee(i)} · 已提交申请`, ...config.seed(i) }
    },
    validate: config.validate, actions: approvalActions(config),
  }
}

function taskApplication(row: Row, ctx: Context) {
  const slug = value(row.source)
  const config = approvals.find((item) => item.slug === slug)
  const application = ctx.find(slug, value(row.businessId))
  if (!config || !application || !stages.includes(application.status as Stage)) throw new Error('关联申请当前没有待审批事项')
  return { config, application }
}

const tasks: Resource = {
  slug: 'oa-tasks', title: '审批待办与已办', statuses: ['待办理', '已转办', '已办理', '已撤销'], initial: '待办理',
  hideCreate: true, hideEdit: true, hideDelete: true,
  fields: [select('source', '流程类型', approvals.map(({ slug, title }) => ({ label: title, value: slug }))), required('businessId', '关联申请 ID'),
    required('applicant', '申请人'), cityField, departmentField, required('assignee', '办理人'), select('stage', '流程节点', stages), required('due', '办理截止日', 'date'), field('completedAt', '办理时间', 'datetime')],
  seed(i) {
    const config = pick(approvals, i)
    const sourceIdx = Math.max(2, i - ((i + 4) % 6))
    return { title: `${config.title} · ${numbered(config.code, i)}`, source: config.slug, businessId: recordId(config.slug, sourceIdx), applicant: employee(sourceIdx), city: city(sourceIdx), department: department(sourceIdx),
      assignee: '部门主管', stage: '待部门审批', due: dated(i, 5), status: sourceIdx === i ? '待办理' : pick(['已办理', '已撤销'], i) }
  },
  actions: [
    { label: '同意关联申请', from: activeTasks, fields: [notes('comment', '审批意见')], run(row, input, ctx) { const { config, application } = taskApplication(row, ctx); approve(config, application, input, ctx) } },
    { label: '退回关联申请', from: activeTasks, fields: [notes('reason', '补件要求', true)], run(row, input, ctx) { const { config, application } = taskApplication(row, ctx); returnApproval(config, application, input, ctx, '待补件') } },
  ],
}

const definitions: Resource = {
  slug: 'oa-flow-definitions', title: '审批流程定义', statuses: ['草稿', '已发布', '已停用'], initial: '草稿',
  fields: [select('flow', '审批类型', approvals.map(({ slug, title }) => ({ label: title, value: slug }))), departmentField,
    integer('version', '流程版本', 1), integer('sla', '办理时限（小时）', 1), notes('routing', '路由规则', true), field('publishedAt', '发布时间', 'datetime', { readonly: true })],
  seed: (i) => ({ title: `${pick(approvals, i).title}流程 V${i}`, flow: pick(approvals, i).slug, department: department(i), version: i, sla: 24 + i % 3 * 24,
    status: i <= approvals.length ? '已发布' : pick(['草稿', '已停用'], i), routing: '先由部门主管办理，再按申请类型、金额及风险条件转人事、采购、财务或法务。' }),
  actions: [move('oa-flow-definitions', '发布流程版本', ['草稿'], '已发布', [], (row, _input, ctx) => {
    const previous = ctx.rows('oa-flow-definitions').filter((item) => item.id !== row.id && item.flow === row.flow && item.status === '已发布')
    if (previous.some((item) => Number(item.version) >= Number(row.version))) throw new Error('发布版本号须高于当前有效版本')
    for (const item of previous) ctx.update('oa-flow-definitions', item.id, { status: '已停用' })
    return { publishedAt: ctx.now }
  }), move('oa-flow-definitions', '停止新单使用', ['已发布'], '已停用')],
}

export const approvalResources = [tasks, ...approvals.map(approvalResource), definitions]
