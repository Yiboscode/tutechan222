import { cities, mockDate, pick, productNames, staffNames } from '../model.ts'
import type { Context, Field, ModuleGroup, Row, Values } from '../model.ts'
import { calculateInventory, requireValue, textValue, units } from './fulfillmentRules.ts'

export const stores = {
  sites: 'wh-sites',
  bins: 'wh-bins',
  receipts: 'wh-receipts',
  picks: 'wh-picks',
  transfers: 'wh-transfers',
  counts: 'wh-counts',
  movements: 'wh-movements',
} as const

export const entity = (resource: string, i: number) => resource + '-' + i
export const field = (key: string, label: string, options: Omit<Field, 'key' | 'label'> = {}): Field => ({ key, label, ...options })
export const rel = (key: string, label: string, relation: string, required = true): Field => field(key, label, { type: 'relation', relation, required })
export const select = (key: string, label: string, options: readonly string[]): Field => field(key, label, { type: 'select', options, required: true })
export const integer = (key: string, label: string, min = 1): Field => field(key, label, { type: 'number', min, step: 1, required: true })
export const required = (key: string, label: string): Field => field(key, label, { required: true })
export const note = (key: string, label: string): Field => field(key, label, { type: 'textarea', table: false, required: true })
export const display = (key: string, label: string, type?: Field['type']): Field => field(key, label, { readonly: true, type })

export function related(ctx: Context, resource: string, value: Values[string], label: string) {
  const row = ctx.find(resource, textValue(value, label))
  requireValue(row, label + '不存在')
  return row
}

function activeBin(ctx: Context, value: Values[string], label = '库存货位') {
  const row = related(ctx, stores.bins, value, label)
  requireValue(row.status === '在用', label + '已冻结')
  const site = related(ctx, stores.sites, row.warehouse, '仓库')
  requireValue(site.status === '在用', '仓库已停用')
  return row
}

function officialBinKey(warehouse: unknown, location: unknown, sku: unknown, batch: unknown) {
  return [warehouse, location, sku, batch].map((value) => String(value ?? '').trim().toUpperCase()).join('|')
}

function uniqueBin(values: Values, ctx: Context, previous?: Row) {
  values.city = related(ctx, stores.sites, values.warehouse, '仓库').city
  const key = officialBinKey(values.warehouse, values.location, values.sku, values.batch)
  requireValue(!ctx.rows(stores.bins).some((row) => row.id !== previous?.id &&
    officialBinKey(row.warehouse, row.location, row.sku, row.batch) === key), '同仓同货位的商品批次已存在')
}

function movement(ctx: Context, bin: Row, reference: string, action: string, physical: number, earmarked: number, reason = '') {
  const result = calculateInventory(Number(bin.quantity ?? 0), Number(bin.reserved ?? 0), physical, earmarked)
  ctx.update(stores.bins, bin.id, result)
  ctx.create(stores.movements, {
    title: bin.sku + ' · ' + action, status: '已记账', bin: bin.id, warehouse: bin.warehouse, sku: bin.sku,
    batch: bin.batch, city: bin.city, reference, action, physical, earmarked, balance: result.quantity,
    reservations: result.reserved, operator: ctx.actor, recorded: ctx.now, reason,
  })
}

function checkTransfer(row: Values, ctx: Context) {
  const source = activeBin(ctx, row.source, '调出货位')
  const target = activeBin(ctx, row.target, '调入货位')
  requireValue(source.id !== target.id, '调出与调入货位必须不同')
  requireValue(source.sku === target.sku && source.batch === target.batch, '调拨货位必须使用相同的商品及批次')
  return { source, target }
}

function checkPick(row: Values, ctx: Context) {
  const bin = activeBin(ctx, row.bin)
  const amount = units(row.amount, '出库数量')
  return { bin, amount }
}

function printOutgoing(row: Row, ctx: Context) {
  const bin = related(ctx, stores.bins, row.bin, '出库货位')
  const warehouse = related(ctx, stores.sites, bin.warehouse, '仓库')
  const rider = row.rider ? ctx.find('delivery-riders', String(row.rider)) : undefined
  const win = window.open('', '_blank', 'popup,width=690,height=620')
  requireValue(win, '浏览器拦截了打印窗口，请允许弹出后重试')
  const doc = win.document
  doc.title = row.title + ' 仓库出库交接单'
  const style = doc.createElement('style')
  style.textContent = 'body{margin:32px;font:16px system-ui;color:#1b3d37}table{width:100%;border-collapse:collapse}td{border:1px solid #b4cfc5;padding:12px}td:first-child{width:130px;font-weight:700}button{margin-top:18px;padding:8px 18px}@media print{button{display:none}}'
  doc.head.append(style)
  const title = doc.createElement('h2')
  title.textContent = '仓库出库交接单'
  const table = doc.createElement('table')
  for (const [label, value] of Object.entries({
    出库单: row.title, 关联配送单: row.order, 发货仓库: warehouse.title, 货位: bin.location,
    水品或土产: bin.sku, 批次: bin.batch, 出库数量: row.amount, 经手拣货员: row.picker,
    接货骑手: rider?.title, 当前状态: row.status, 签收凭证: row.handoff,
  })) {
    const tr = table.insertRow()
    tr.insertCell().textContent = label
    tr.insertCell().textContent = String(value ?? '待登记')
  }
  const button = doc.createElement('button')
  button.type = 'button'
  button.textContent = '打印出库交接单'
  button.addEventListener('click', () => win.print())
  doc.body.append(title, table, button)
}

export const warehouse: ModuleGroup = {
  key: 'warehouse',
  title: '采购仓储',
  icon: 'box',
  resources: [
    {
      slug: stores.sites, title: '仓库档案', initial: '在用', statuses: ['在用', '停用'], hideDelete: true, hideEdit: true,
      fields: [select('city', '城市', cities), required('address', '仓库地址'), required('manager', '仓库负责人'), integer('capacity', '设计容量')],
      seed: (i) => ({ title: pick(cities, i) + '配送仓 ' + i, city: pick(cities, i), address: '物流园 ' + i + ' 号库', manager: pick(staffNames, i), capacity: 800 + i * 15 }),
      actions: [
        { label: '停用仓库', from: ['在用'], confirm: '停用前检查全部货位的实物库存。', run(row, _, ctx) {
          requireValue(!ctx.rows(stores.bins).some((bin) => bin.warehouse === row.id && Number(bin.quantity ?? 0) > 0), '请先调拨或清点现有仓库库存')
          ctx.update(stores.sites, row.id, { status: '停用' })
        } },
        { label: '启用仓库', from: ['停用'], run(row, _, ctx) { ctx.update(stores.sites, row.id, { status: '在用' }) } },
      ],
    },
    {
      slug: stores.bins, title: '库位批次与库存', initial: '在用', statuses: ['在用', '冻结'], hideDelete: true, hideEdit: true,
      description: '库位账、占用和实物结存由入库、拣货、盘点和调拨生成。',
      fields: [rel('warehouse', '所属仓库', stores.sites), required('location', '库位码'), select('sku', '商品', productNames), required('batch', '批次码'),
        display('quantity', '实物结存', 'number'), display('reserved', '预留数量', 'number'), integer('warning', '库存预警线', 0)],
      seed: (i) => ({ title: '货位 A' + String(i).padStart(3, '0'), warehouse: entity(stores.sites, i), city: pick(cities, i), location: 'A-' + i, sku: pick(productNames, i <= 50 ? i : i - 50), batch: 'LY-B' + (i <= 50 ? i : i - 50), quantity: 120 + i * 3, reserved: 0, warning: 20 }),
      validate: uniqueBin,
      actions: [
        { label: '冻结盘查', from: ['在用'], fields: [note('reason', '冻结原因')], run(row, input, ctx) {
          requireValue(Number(row.reserved ?? 0) === 0, '有待出库任务，请先完成拣货交接')
          ctx.update(stores.bins, row.id, { status: '冻结' })
          movement(ctx, row, row.id, '库位冻结', 0, 0, textValue(input.reason, '冻结原因'))
        } },
        { label: '解除冻结', from: ['冻结'], run(row, _, ctx) { ctx.update(stores.bins, row.id, { status: '在用' }); movement(ctx, row, row.id, '解除冻结', 0, 0) } },
      ],
    },
    {
      slug: stores.receipts, title: '采购验收入库', titleLabel: '采购单号', initial: '待验收', statuses: ['待验收', '已入库', '不合格'], hideEdit: true, hideDelete: true,
      fields: [required('supplier', '供货商'), rel('bin', '入库货位', stores.bins), integer('amount', '计划数量'), display('accepted', '入库数量', 'number'),
        display('inspection', '品控记录'), display('posted', '入库时间', 'datetime')],
      seed: (i) => ({ title: 'RK-' + String(i).padStart(5, '0'), supplier: pick(cities, i) + '供货站', city: pick(cities, i), bin: entity(stores.bins, i), amount: 12 + i % 40 }),
      validate(values, ctx) { values.city = activeBin(ctx, values.bin).city; units(values.amount, '计划数量') },
      actions: [
        { label: '验收并入库', from: ['待验收'], fields: [integer('accepted', '实际验收数量'), required('inspection', '品控单号或验收凭证')], run(row, input, ctx) {
          const bin = activeBin(ctx, row.bin)
          const amount = units(input.accepted, '实际验收数量')
          requireValue(amount <= Number(row.amount), '实收数量不可超过采购单数量')
          const inspection = textValue(input.inspection, '验收凭证')
          movement(ctx, bin, row.title, '采购入库', amount, 0, inspection)
          ctx.update(stores.receipts, row.id, { status: '已入库', accepted: amount, inspection, posted: ctx.now })
        } },
        { label: '登记不合格', from: ['待验收'], fields: [note('inspection', '质检原因或退货编号')], run(row, input, ctx) {
          ctx.update(stores.receipts, row.id, { status: '不合格', inspection: textValue(input.inspection, '质检原因') })
        } },
      ],
    },
    {
      slug: stores.picks, title: '拣货、装车与交接', titleLabel: '出库单号', initial: '待拣货',
      statuses: ['待拣货', '已拣货', '已装车', '已交接', '已取消'], hideEdit: true, hideDelete: true,
      fields: [rel('bin', '出库货位', stores.bins), required('order', '配送订单号'), integer('amount', '发货数量'), display('picker', '拣货人'),
        display('check', '装车核对码'), display('handoff', '交接凭证'), display('rider', '接收骑手'), display('signedAt', '交接时间', 'datetime')],
      seed: (i) => ({ title: 'CK-' + String(i).padStart(5, '0'), bin: entity(stores.bins, i), order: 'PS-' + String(i).padStart(5, '0'), city: pick(cities, i), amount: 2 + i % 7 }),
      validate(values, ctx) { values.city = checkPick(values, ctx).bin.city },
      actions: [
        { label: '预览并打印出库单', from: ['待拣货', '已拣货', '已装车', '已交接'], run(row, _, ctx) { printOutgoing(row, ctx) } },
        { label: '确认拣货', from: ['待拣货'], fields: [required('pickedBatch', '扫描商品批次码')], run(row, input, ctx) {
          const { bin, amount } = checkPick(row, ctx)
          requireValue(textValue(input.pickedBatch, '商品批次码').toUpperCase() === String(bin.batch).toUpperCase(), '扫描批次与货位批次不一致')
          movement(ctx, bin, row.title, '拣货预留', 0, amount)
          ctx.update(stores.picks, row.id, { status: '已拣货', picker: ctx.actor })
        } },
        { label: '扫码装车', from: ['已拣货'], fields: [required('check', '扫描商品批次码'), integer('loaded', '实际装车数量')], run(row, input, ctx) {
          const { bin, amount } = checkPick(row, ctx)
          const check = textValue(input.check, '商品批次码')
          requireValue(check.toUpperCase() === String(bin.batch).toUpperCase() && units(input.loaded, '实际装车数量') === amount,
            '装车批次或数量与拣货记录不符')
          movement(ctx, bin, row.title, '装车出库', -amount, -amount, check)
          ctx.update(stores.picks, row.id, { status: '已装车', check })
        } },
        { label: '双方交接签字', from: ['已装车'], fields: [rel('rider', '接收骑手', 'delivery-riders'), required('handoff', '仓管与骑手签字或凭证号')], run(row, input, ctx) {
          const rider = related(ctx, 'delivery-riders', input.rider, '接收骑手')
          const handoff = textValue(input.handoff, '交接凭证')
          ctx.update(stores.picks, row.id, { status: '已交接', rider: rider.id, handoff, signedAt: ctx.now })
        } },
        { label: '取消预留', from: ['待拣货', '已拣货'], fields: [note('reason', '取消原因')], run(row, input, ctx) {
          if (row.status === '已拣货') {
            const { bin, amount } = checkPick(row, ctx)
            movement(ctx, bin, row.title, '解除预留', 0, -amount, textValue(input.reason, '取消原因'))
          }
          ctx.update(stores.picks, row.id, { status: '已取消', handoff: textValue(input.reason, '取消原因') })
        } },
      ],
    },
    {
      slug: stores.transfers, title: '库间调拨', titleLabel: '调拨单号', initial: '待审核', statuses: ['待审核', '待出库', '在途', '已入库', '已驳回'],
      hideDelete: true, hideEdit: true,
      fields: [rel('source', '调出货位', stores.bins), rel('target', '调入货位', stores.bins), integer('amount', '调拨数量'), display('approver', '审核人'),
        display('sent', '出库时间', 'datetime'), display('received', '入库时间', 'datetime'), display('evidence', '单据凭证')],
      seed: (i) => {
        const source = ((i - 1) % 50) + 1
        return { title: 'DB-' + String(i).padStart(5, '0'), source: entity(stores.bins, source), city: pick(cities, source), target: entity(stores.bins, source + 50), amount: 3 + i % 16 }
      },
      validate(values, ctx) { values.city = checkTransfer(values, ctx).source.city; units(values.amount, '调拨数量') },
      actions: [
        { label: '审核通过', from: ['待审核'], run(row, _, ctx) {
          checkTransfer(row, ctx)
          ctx.update(stores.transfers, row.id, { status: '待出库', approver: ctx.actor })
        } },
        { label: '驳回申请', from: ['待审核'], fields: [note('reason', '驳回原因')], run(row, input, ctx) { ctx.update(stores.transfers, row.id, { status: '已驳回', evidence: textValue(input.reason, '驳回原因') }) } },
        { label: '确认调出', from: ['待出库'], fields: [required('evidence', '调出物流单号')], run(row, input, ctx) {
          const { source } = checkTransfer(row, ctx)
          const evidence = textValue(input.evidence, '调出物流单号')
          movement(ctx, source, row.title, '调拨出库', -units(row.amount, '调拨数量'), 0, evidence)
          ctx.update(stores.transfers, row.id, { status: '在途', sent: ctx.now, evidence })
        } },
        { label: '确认调入', from: ['在途'], fields: [integer('received', '实收数量'), required('receipt', '签收入库凭证')], run(row, input, ctx) {
          const { target } = checkTransfer(row, ctx)
          requireValue(units(input.received, '实收数量') === Number(row.amount), '实收数量与调拨出库数量不符，请先核对物流')
          const receipt = textValue(input.receipt, '签收入库凭证')
          movement(ctx, target, row.title, '调拨入库', Number(row.amount), 0, receipt)
          ctx.update(stores.transfers, row.id, { status: '已入库', received: ctx.now, evidence: row.evidence + '/' + receipt })
        } },
      ],
    },
    {
      slug: stores.counts, title: '盘点差异复核', titleLabel: '盘点单号', initial: '待盘点', statuses: ['待盘点', '待复核', '已过账'], hideDelete: true, hideEdit: true,
      fields: [rel('bin', '盘点货位', stores.bins), display('book', '盘点时账面', 'number'), display('actual', '盘点实物', 'number'), display('variance', '盘点差异', 'number'),
        display('memo', '差异说明'), display('counter', '盘点员'), display('verifier', '复核人')],
      seed: (i) => ({ title: 'PD-' + String(i).padStart(5, '0'), bin: entity(stores.bins, i), city: pick(cities, i) }),
      validate(values, ctx) { values.city = related(ctx, stores.bins, values.bin, '盘点货位').city },
      actions: [
        { label: '录入实物数量', from: ['待盘点'], fields: [integer('actual', '实物数量', 0), note('memo', '现场或差异说明')], run(row, input, ctx) {
          const bin = related(ctx, stores.bins, row.bin, '盘点货位')
          const actual = units(input.actual, '实物数量', 0)
          const book = Number(bin.quantity ?? 0)
          requireValue(actual >= Number(bin.reserved ?? 0), '盘点实物不能少于预留数量，先核对出库单')
          ctx.update(stores.counts, row.id, { status: '待复核', actual, book, variance: actual - book, memo: textValue(input.memo, '差异说明'), counter: ctx.actor })
        } },
        { label: '复核过账', from: ['待复核'], fields: [required('review', '复核凭证或编号')], run(row, input, ctx) {
          const bin = related(ctx, stores.bins, row.bin, '盘点货位')
          requireValue(Number(bin.quantity ?? 0) === row.book, '已有新库存流水，请退回复盘后再过账')
          const review = textValue(input.review, '复核凭证')
          movement(ctx, bin, row.title, '盘点调整', Number(row.variance), 0, row.memo + '/' + review)
          ctx.update(stores.counts, row.id, { status: '已过账', verifier: ctx.actor })
        } },
        { label: '退回复盘', from: ['待复核'], fields: [note('reason', '复盘原因')], run(row, input, ctx) { ctx.update(stores.counts, row.id, { status: '待盘点', memo: textValue(input.reason, '复盘原因') }) } },
      ],
    },
    {
      slug: stores.movements, title: '实时库存流水', report: true, initial: '已记账', statuses: ['已记账'], hideCreate: true, hideEdit: true, hideDelete: true,
      fields: [rel('warehouse', '仓库', stores.sites), rel('bin', '货位', stores.bins), display('sku', '商品'), display('batch', '品控批次'),
        display('reference', '业务单号'), display('action', '业务动作'), display('physical', '实物增减', 'number'), display('earmarked', '预留增减', 'number'),
        display('balance', '实物余额', 'number'), display('reservations', '预留余额', 'number'), display('operator', '操作员'), display('recorded', '记账时间', 'datetime'), display('reason', '凭证/备注')],
      seed: (i) => ({ title: '期初库存 · ' + i, warehouse: entity(stores.sites, i), bin: entity(stores.bins, i), city: pick(cities, i), sku: pick(productNames, i <= 50 ? i : i - 50),
        batch: 'LY-B' + (i <= 50 ? i : i - 50), reference: 'OPEN-' + i, action: '初始化盘点', physical: 120 + i * 3, earmarked: 0,
        balance: 120 + i * 3, reservations: 0, operator: pick(staffNames, i), recorded: mockDate(i) }),
    },
  ],
}


