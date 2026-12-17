import { cities, mockDate, pick, productNames, staffNames } from '../model.ts'
import type { Action, Context, ModuleGroup, Row, Values } from '../model.ts'
import { display, entity, field, integer, note, rel, related, required, select, stores } from './fulfillmentWarehouse.ts'
import { assertDeliveryStage, locationPoint, numberValue, reconciliationFee, requireValue, textValue, units, yuanToCents } from './fulfillmentRules.ts'

export const dispatch = {
  riders: 'delivery-riders',
  routes: 'delivery-routes',
  jobs: 'delivery-jobs',
  evidence: 'delivery-events',
  exceptions: 'delivery-exceptions',
  cash: 'delivery-receivables',
  containers: 'delivery-containers',
  fees: 'delivery-fees',
  reports: 'delivery-reports',
} as const

const steps = ['已下单', '已推送', '已接单', '已派单', '已出库交接', '配送中', '已签到', '已签收', '已登记收款',
  '已登记空桶', '已核验异常', '已完成', '已结算', '已归档'] as const
const shiftOptions = ['早班 06:00–14:00', '中班 10:00–18:00', '晚班 14:00–22:00'] as const
const chargeOptions = ['平台已支付', '货到付款', '授权应收'] as const
const incidentOptions = ['客户无人', '地址错误', '商品破损', '拒收退单', '客户改约', '定位异常', '运力不足'] as const
const asId = (value: unknown) => String(value ?? '')
const orderNo = (number: number) => 'PS-' + String(number).padStart(5, '0')
const yuan = (key: string, label: string) => field(key, label, { type: 'currency', required: true, min: 0, step: 0.01 })
const distanceField = (label: string) => field('distance', label, { type: 'number', min: 0.01, step: 0.01, required: true })
const riderField = () => rel('rider', '交付骑手', dispatch.riders)
const timestamp = (ctx: Context) => ctx.now.slice(0, 10)

export function warehouseProductName(value: unknown) {
  const label = asId(value).trim()
  return productNames.find((name) => label === name || label.startsWith(name + ' · ')) ?? label
}

function stage(row: Row) { return steps.indexOf(row.status as typeof steps[number]) + 1 }

function stepLog(ctx: Context, row: Row, position: number, action: string, evidence?: string) {
  ctx.create(dispatch.evidence, {
    title: row.title + ' · ' + action, status: '已留痕', order: row.id, city: row.city, position, action,
    rider: row.rider, operator: ctx.actor, evidence, time: ctx.now,
  })
}

function recordOrderSubmission(ctx: Context, row: Row) {
  if (ctx.rows(dispatch.evidence).some((event) => event.order === row.id && event.position === 1 && event.action === '客户下单')) return
  ctx.create(dispatch.evidence, { title: row.title + ' · 客户下单', status: '已留痕', order: row.id, city: row.city,
    position: 1, action: '客户下单', operator: '订单系统', evidence: row.address + ' · ' + row.slot, time: row.createdAt })
}

function progress(position: number, action: Omit<Action, 'from' | 'run'> & {
  apply(row: Row, input: Values, ctx: Context): Values | false
  riderEvidence?: boolean
}): Action {
  return {
    label: action.label, fields: action.fields, confirm: action.confirm, from: [steps[position - 2]!],
    run(row, input, ctx) {
      assertDeliveryStage({ stage: stage(row), rider: asId(row.rider), exceptionState: asId(row.exceptionState) },
        position, action.riderEvidence ? asId(input.rider) : undefined)
      const changes = action.apply(row, input, ctx)
      if (changes === false) return
      const next = ctx.update(dispatch.jobs, row.id, { ...changes, status: steps[position - 1] })
      stepLog(ctx, next, position, action.label, asId(changes.evidence))
    },
  }
}

function authorizedRider(ctx: Context, row: Row, value: Values[string]) {
  const rider = related(ctx, dispatch.riders, value, '骑手')
  requireValue(rider.status === '在岗' && rider.city === row.city, '请分派同城、在岗并已排班的骑手')
  requireValue(rider.shift, '该骑手尚未排班')
  const occupied = ctx.rows(dispatch.jobs).filter((job) =>
    job.id !== row.id && job.rider === rider.id && stage(job) >= 4 && stage(job) < 12,
  ).length
  requireValue(occupied < Number(rider.limit), '该骑手当前配送运力已满')
  return rider
}

function incident(ctx: Context, row: Row, reason: string, description: string) {
  requireValue(row.exceptionState !== '待处理', '该订单已有待处理异常')
  const report = ctx.create(dispatch.exceptions, {
    title: row.title + ' · ' + reason, status: '待处理', order: row.id, city: row.city, reason, description,
    rider: row.rider, reporter: ctx.actor, occurred: ctx.now, workStage: stage(row),
  })
  ctx.update(dispatch.jobs, row.id, { exceptionState: '待处理', exceptionId: report.id })
  stepLog(ctx, row, stage(row), '异常挂起', report.title)
}

function draftSignature(id: string) { return 'liyun.delivery-signature:' + id }

function openSignaturePad(row: Row) {
  const win = window.open('', '_blank', 'popup,width=620,height=430')
  requireValue(win, '浏览器拦截了签收窗口，请允许弹出后重试')
  win.document.title = '纸笔签收 · ' + row.title
  const form = win.document.createElement('main')
  form.style.cssText = 'max-width:560px;margin:24px auto;font:16px system-ui;padding:0 12px;color:#174642'
  const title = win.document.createElement('h2')
  title.textContent = row.title + ' 手写签收'
  const instruction = win.document.createElement('p')
  instruction.textContent = '请在画板内签名，保存后返回订单提交签收。'
  const canvas = win.document.createElement('canvas')
  canvas.width = 520
  canvas.height = 180
  canvas.style.cssText = 'width:100%;background:#f3f9f7;border:1px solid #80a79b;border-radius:10px;touch-action:none;display:block;margin:12px 0'
  const clear = win.document.createElement('button')
  clear.type = 'button'
  clear.textContent = '重写'
  const save = win.document.createElement('button')
  save.type = 'button'
  save.textContent = '保存签名'
  save.disabled = true
  save.style.marginLeft = '12px'
  const context = canvas.getContext('2d')
  requireValue(context, '当前浏览器不支持签字画板')
  context.lineWidth = 3
  context.strokeStyle = '#152f2c'
  context.lineCap = 'round'
  let drawing = false
  function point(event: PointerEvent) {
    const bounds = canvas.getBoundingClientRect()
    return [(event.clientX - bounds.left) * canvas.width / bounds.width, (event.clientY - bounds.top) * canvas.height / bounds.height] as const
  }
  canvas.addEventListener('pointerdown', (event) => {
    drawing = true
    canvas.setPointerCapture(event.pointerId)
    context.beginPath()
    context.moveTo(...point(event))
  })
  canvas.addEventListener('pointermove', (event) => {
    if (!drawing) return
    context.lineTo(...point(event))
    context.stroke()
    save.disabled = false
  })
  for (const name of ['pointerup', 'pointercancel']) canvas.addEventListener(name, () => { drawing = false })
  clear.addEventListener('click', () => { context.clearRect(0, 0, canvas.width, canvas.height); save.disabled = true })
  save.addEventListener('click', () => {
    window.sessionStorage.setItem(draftSignature(row.id), canvas.toDataURL('image/png'))
    win.close()
  })
  form.append(title, instruction, canvas, clear, save)
  win.document.body.append(form)
}

const deliverActions: Action[] = [
  progress(2, { label: '02 推送调度与仓库', fields: [required('messageId', '推送凭证或消息编号')], apply(row, input, ctx) {
    recordOrderSubmission(ctx, row)
    return { pushedAt: ctx.now, evidence: textValue(input.messageId, '消息编号') }
  } }),
  { label: '记录推送失败', from: ['已下单'], fields: [note('reason', '失败原因')], run(row, input, ctx) {
    recordOrderSubmission(ctx, row)
    stepLog(ctx, row, 1, '推送失败待重试', textValue(input.reason, '失败原因'))
  } },
  progress(3, { label: '03 接单确认', fields: [select('decision', '接单意向', ['接受', '拒单', '超时']), field('reason', '拒单或超时需填原因', { type: 'textarea' })], apply(row, input, ctx) {
    if (input.decision !== '接受') {
      stepLog(ctx, row, 2, '接单未成功', textValue(input.reason, '拒单或超时原因'))
      return false
    }
    return { acceptedAt: ctx.now, acceptedBy: ctx.actor, evidence: '由调度确认可履约' }
  } }),
  progress(4, { label: '04 派单与运力分配', fields: [riderField(), distanceField('预计距离（公里）'), required('slot', '配送时段')], apply(row, input, ctx) {
    const rider = authorizedRider(ctx, row, input.rider)
    const distance = numberValue(input.distance, '预计距离', .01)
    const slot = textValue(input.slot, '配送时段')
    return { rider: rider.id, plannedKm: distance, slot, assignedAt: ctx.now, evidence: rider.title + ' · ' + rider.shift + ' · ' + distance + ' 公里' }
  } }),
  { label: '主管改派骑手', from: ['已派单'], fields: [riderField(), note('reason', '改派原因')], run(row, input, ctx) {
    const rider = authorizedRider(ctx, row, input.rider)
    requireValue(row.rider !== rider.id, '请选择另一位骑手')
    requireValue(row.exceptionState !== '待处理', '请先处理已登记的配送异常')
    const reason = textValue(input.reason, '改派原因')
    const previous = ctx.find(dispatch.riders, asId(row.rider))?.title || asId(row.rider)
    const next = ctx.update(dispatch.jobs, row.id, { rider: rider.id, reassignedAt: ctx.now })
    stepLog(ctx, next, 4, '主管改派', previous + ' → ' + rider.title + ' · ' + reason)
  } },
  progress(5, { label: '05 出库装车与交接', fields: [rel('pick', '已签字的出库单', stores.picks)], apply(row, input, ctx) {
    const pickOrder = related(ctx, stores.picks, input.pick, '出库单')
    requireValue(pickOrder.status === '已交接' && pickOrder.order === row.title && pickOrder.rider === row.rider &&
      Number(pickOrder.amount) === Number(row.quantity) && pickOrder.handoff, '需要本订单、同一骑手和相同数量的仓库交接凭证')
    const bin = related(ctx, stores.bins, pickOrder.bin, '出库货位')
    requireValue(bin.sku === warehouseProductName(row.product), '出库货位商品与订单不一致')
    return { pick: pickOrder.id, handoff: pickOrder.handoff, loadedAt: ctx.now, evidence: pickOrder.title + ' · ' + pickOrder.handoff }
  } }),
  progress(6, { label: '06 开始配送并安排路线', riderEvidence: true,
    fields: [riderField(), rel('route', '同城配送路线', dispatch.routes), field('startFix', '出发定位（纬度, 经度）', { help: '留空时记录所选路线的模拟起点。' })], apply(row, input, ctx) {
      const route = related(ctx, dispatch.routes, input.route, '配送路线')
      requireValue(route.city === row.city && route.rider === row.rider && route.status === '已启用', '路线必须启用且与订单城市和骑手相符')
      const startFix = locationPoint(input.startFix || route.startFix)
      return { route: route.id, startFix, departedAt: ctx.now, evidence: startFix + ' · ' + route.title }
    } }),
  progress(7, { label: '07 到户签到', riderEvidence: true, fields: [riderField(), field('arrivalFix', '到达定位（纬度, 经度）', { help: '留空时记录所选路线的模拟终点。' }), distanceField('实跑里程（公里）')], apply(row, input, ctx) {
    const route = related(ctx, dispatch.routes, row.route, '配送路线')
    const arrivalFix = locationPoint(input.arrivalFix || route.endFix)
    const distance = numberValue(input.distance, '实跑里程', .01)
    return { arrivalFix, distance, arrivedAt: ctx.now, evidence: arrivalFix + ' · ' + distance + ' 公里' }
  } }),
  { label: '打开手写签收画板', from: ['已签到'], run(row) { openSignaturePad(row) } },
  progress(8, { label: '08 交付并签收', riderEvidence: true, fields: [riderField(), required('recipient', '签收人'),
    select('signatureType', '凭证类型', ['手写签名', '电子签收', '照片回单', '扫码确认']), field('signatureRef', '电子、照片或扫码凭证号')], apply(row, input, ctx) {
    const signatureType = textValue(input.signatureType, '签收类型')
    const handwriting = signatureType === '手写签名' ? window.sessionStorage.getItem(draftSignature(row.id)) : null
    if (signatureType === '手写签名') requireValue(handwriting, '请先打开签收画板并保存签名')
    const signature = handwriting ? '已保存手写签名' : textValue(input.signatureRef, '签收凭证')
    const recipient = textValue(input.recipient, '签收人')
    return { recipient, signatureType, signature, handwriting, signedAt: ctx.now, evidence: signatureType + ' · ' + signature }
  } }),
  { label: '查看手写签收回单', from: steps.slice(7), run(row) {
    requireValue(typeof row.handwriting === 'string' && row.handwriting.startsWith('data:image/png;base64,'), '该订单未使用手写签收')
    const win = window.open('', '_blank', 'popup,width=620,height=450')
    requireValue(win, '浏览器拦截了签收回单窗口')
    win.document.title = '签收回单 · ' + row.title
    const heading = win.document.createElement('h2')
    heading.textContent = row.title + ' · ' + row.recipient
    const image = win.document.createElement('img')
    image.src = row.handwriting
    image.alt = '手写签收图'
    win.document.body.append(heading, image)
  } },
  progress(9, { label: '09 登记收款或授权应收', fields: [select('charge', '款项方式', chargeOptions), field('receipt', '支付凭证或收款码流水'),
    rel('authorization', '应收授权单', dispatch.cash, false)], apply(row, input, ctx) {
    const charge = textValue(input.charge, '款项方式')
    requireValue(row.charge === charge, '收款方式必须与该订单约定一致')
    if (charge === '授权应收') {
      const approval = related(ctx, dispatch.cash, input.authorization, '应收授权单')
      requireValue(approval.status === '已授权' && approval.order === row.id &&
        yuanToCents(approval.amount) >= yuanToCents(row.amount), '应收未获有效授权，或金额不足')
      ctx.update(dispatch.cash, approval.id, { status: '待补付', registeredAt: ctx.now })
      return { authorization: approval.id, receipt: approval.title, evidence: '已登记授权应收 · ' + approval.title, collectedAt: ctx.now }
    }
    const receipt = textValue(input.receipt, '收款流水')
    return { receipt, evidence: charge + ' · ' + receipt, collectedAt: ctx.now }
  } }),
  progress(10, { label: '10 空桶与押金登记', riderEvidence: true,
    fields: [riderField(), integer('returned', '回收空桶数', 0), integer('damaged', '破损桶数', 0), yuan('depositUnit', '单桶押金'), required('destination', '空桶去向或无回收说明')], apply(row, input, ctx) {
      const returned = units(input.returned, '回收空桶数', 0)
      const damaged = units(input.damaged, '破损桶数', 0)
      requireValue(damaged <= returned, '破损桶数量不可多于回收量')
      const issued = warehouseProductName(row.product).includes('桶装水') ? units(row.quantity, '交付桶数') : 0
      requireValue(issued > 0 || (returned === 0 && damaged === 0), '非桶装水订单无需空桶回收')
      const net = (issued - returned + damaged) * yuanToCents(input.depositUnit)
      const destination = textValue(input.destination, '空桶去向')
      const entry = ctx.create(dispatch.containers, { title: row.title + ' · 空桶押金', order: row.id, rider: row.rider, city: row.city,
        issued, returned, damaged, destination, amount: net / 100, status: '待对账', recorded: ctx.now })
      return { returned, damaged, container: entry.id, evidence: '回收 ' + returned + ' 桶 · ' + destination }
    } }),
  progress(11, { label: '11 核验异常是否结案', fields: [required('inspection', '无异常或处理结论')], apply(row, input) {
    requireValue(row.exceptionState !== '待处理', '尚有待处理异常')
    return { exceptionConclusion: textValue(input.inspection, '异常复核结论'), evidence: asId(input.inspection) }
  } }),
  progress(12, { label: '12 核验签收并完成订单', fields: [required('completion', '签收复核凭证或确认说明')], apply(row, input, ctx) {
    requireValue(row.signedAt && row.receipt && row.container, '签收、款项和空桶交接记录尚未完整')
    const completion = textValue(input.completion, '签收复核凭证')
    if (row.orderId) {
      const order = ctx.find('mall-orders', asId(row.orderId))
      if (order) {
        requireValue((!order.deliveryNo || order.deliveryNo === row.id) && order.city === row.city &&
          Number(order.quantity) === Number(row.quantity), '商城订单与本次配送的单号、城市或数量不符')
        requireValue(['配送中', '已签收', '已完成'].includes(order.status), '该商城订单当前状态不支持签收')
        ctx.update('mall-orders', order.id, {
          status: order.status === '已完成' ? '已完成' : '已签收',
          deliveryNo: order.deliveryNo || row.id,
          signedAt: order.signedAt || row.signedAt,
          signedProof: order.signedProof || row.signature,
          reviewOpen: true,
        })
      }
    }
    return { completedAt: ctx.now, completion, reviewOpen: true, evidence: completion }
  } }),
  progress(13, { label: '13 生成配送费用结算', fields: [yuan('base', '单量基础费'), yuan('perKm', '每公里费用'), yuan('deduction', '扣减金额')],
    apply(row, input, ctx) {
      requireValue(!ctx.rows(dispatch.fees).some((fee) => fee.order === row.id), '本订单已有配送结算单')
      const distance = numberValue(row.distance, '实跑里程', .01)
      const amount = reconciliationFee(distance, yuanToCents(input.base), yuanToCents(input.perKm), yuanToCents(input.deduction))
      const fee = ctx.create(dispatch.fees, { title: row.title + ' · 配送费', status: '待确认', order: row.id, rider: row.rider,
        city: row.city, period: timestamp(ctx), distance, amount: amount / 100, base: input.base, perKm: input.perKm, deduction: input.deduction })
      return { fee: fee.id, evidence: fee.title + ' · ' + (amount / 100).toFixed(2) + ' 元' }
    } }),
  progress(14, { label: '14 归档并汇总数据', fields: [select('timeliness', '配送时效', ['准时', '超时']), integer('complaints', '投诉件数', 0)],
    apply(row, input, ctx) {
      const fee = related(ctx, dispatch.fees, row.fee, '配送结算单')
      requireValue(fee.status === '已确认', '请先在配送费用结算中确认本单费用')
      const period = timestamp(ctx)
      const existing = ctx.rows(dispatch.reports).find((report) => report.period === period && report.city === row.city && report.rider === row.rider)
      const complaints = units(input.complaints, '投诉件数', 0)
      const onTime = (input.timeliness === '准时' ? 1 : 0) + Number(existing?.onTime ?? 0)
      const orderCount = Number(existing?.orderCount ?? 0) + 1
      const report = { period, city: row.city, rider: row.rider, onTime, orderCount,
        rate: (onTime / orderCount * 100).toFixed(1) + '%', complaints: Number(existing?.complaints ?? 0) + complaints,
        distance: Math.round((Number(existing?.distance ?? 0) + Number(row.distance)) * 100) / 100,
        amount: (yuanToCents(existing?.amount ?? 0) + yuanToCents(fee.amount)) / 100, lastOrder: row.title }
      if (existing) ctx.update(dispatch.reports, existing.id, report)
      else ctx.create(dispatch.reports, { title: period + ' · ' + asId(row.city), status: '已汇总', ...report })
      return { archivedAt: ctx.now, evidence: period + ' 配送报表已更新' }
    } }),
  { label: '登记异常并暂停', from: steps.slice(1, 11), fields: [select('reason', '异常类型', incidentOptions), note('description', '现场事实、处理建议或证据')], run(row, input, ctx) {
    incident(ctx, row, textValue(input.reason, '异常类型'), textValue(input.description, '异常事实'))
  } },
]


export const delivery: ModuleGroup = {
  key: 'delivery', title: '水速送调度', icon: 'truck',
  resources: [
    {
      slug: dispatch.jobs, title: '订单调度与 14 步履约', titleLabel: '配送单号', initial: steps[0], statuses: steps, hideEdit: true, hideDelete: true,
      description: '客户已下单后，依次办理推送、接单、派单、出库交接、配送、签收、收款、空桶、异常、结算和归档。',
      fields: [select('city', '服务城市', cities), select('product', '配送商品', productNames), integer('quantity', '商品数量'), required('customer', '客户'),
        required('address', '配送地址'), required('slot', '配送时段'), select('charge', '款项方式', chargeOptions), yuan('amount', '订单金额'),
        { ...rel('rider', '已派骑手', dispatch.riders, false), readonly: true }, display('exceptionState', '异常状态'), display('handoff', '装车交接凭证'),
        display('startFix', '出发定位'), display('arrivalFix', '到户定位'), display('distance', '实跑里程', 'number'),
        display('recipient', '签收人'), display('signatureType', '签收方式'), display('signature', '签收凭证'), display('receipt', '收款流水'),
        display('reviewOpen', '评价已开放', 'switch'), display('archivedAt', '归档时间', 'datetime')],
      seed: (i) => ({ title: orderNo(i), city: pick(cities, i), product: pick(productNames, i), quantity: 2 + i % 7, customer: '客户 ' + i,
        address: pick(cities, i) + '中心社区 ' + i + ' 栋', slot: '今日 14:00–18:00', charge: pick(chargeOptions, i), amount: (2 + i % 7) * 18,
        exceptionState: '无异常', createdAt: mockDate(i) }),
      validate(values, ctx) {
        units(values.quantity, '商品数量')
        requireValue(yuanToCents(values.amount) > 0, '订单金额须大于零')
        requireValue(!ctx.rows(dispatch.jobs).some((row) => row.title === values.title), '配送单号不能重复')
      },
      actions: deliverActions,
    },
    {
      slug: dispatch.routes, title: '配送路线与定位', initial: '待启用', statuses: ['待启用', '已启用', '停用'], hideDelete: true,
      description: '按同城合单、起点及站点计划组织配送。定位和里程为本机模拟数据。',
      fields: [select('city', '服务城市', cities), rel('rider', '服务骑手', dispatch.riders), required('start', '出发仓或配送点'), note('stops', '按顺序填写站点'),
        required('startFix', '起点坐标（纬度, 经度）'), required('endFix', '终点坐标（纬度, 经度）'), distanceField('预计里程（公里）')],
      seed: (i) => ({ title: '同城线路 ' + String(i).padStart(3, '0'), city: pick(cities, i), rider: entity(dispatch.riders, i),
        start: '城区分拨点 ' + i, stops: '配送点 → 一号社区 → 二号社区', startFix: '29.11709, 110.48016', endFix: '29.13330, 110.49361',
        distance: 2.5 + i % 20, status: i % 3 === 0 ? '待启用' : '已启用' }),
      validate(values, ctx) {
        const rider = related(ctx, dispatch.riders, values.rider, '骑手')
        requireValue(values.city === rider.city, '路线所属城市与骑手不一致')
        locationPoint(values.startFix)
        locationPoint(values.endFix)
      },
      actions: [
        { label: '启用路线', from: ['待启用', '停用'], run(row, _, ctx) {
          requireValue(row.city === related(ctx, dispatch.riders, row.rider, '骑手').city, '先确认路线与骑手同城')
          ctx.update(dispatch.routes, row.id, { status: '已启用' })
        } },
        { label: '停用路线', from: ['已启用'], run(row, _, ctx) { ctx.update(dispatch.routes, row.id, { status: '停用' }) } },
      ],
    },
    {
      slug: dispatch.riders, title: '骑手档案与排班', initial: '休班', statuses: ['在岗', '休班', '停用'], hideDelete: true,
      fields: [select('city', '服务城市', cities), required('phone', '联系号码'), required('certificate', '证件或培训记录'),
        field('shift', '当前排班', { type: 'select', options: shiftOptions }), integer('limit', '可同时接单量'),
        yuan('deposit', '骑手押金'), display('changes', '最近排班原因')],
      seed: (i) => ({ title: pick(staffNames, i) + ' · ' + String(i).padStart(3, '0'), city: pick(cities, i), phone: '1990000' + String(i).padStart(4, '0'),
        certificate: 'PZ-' + i, shift: pick(shiftOptions, i), limit: 8 + i % 6, deposit: 100, status: i % 4 === 0 ? '休班' : '在岗' }),
      actions: [
        { label: '分配排班并上线', from: ['休班', '在岗'], fields: [select('shift', '工作班次', shiftOptions), note('changes', '排班原因')], run(row, input, ctx) {
          ctx.update(dispatch.riders, row.id, { status: '在岗', shift: textValue(input.shift, '班次'), changes: textValue(input.changes, '排班原因') })
        } },
        { label: '结束排班', from: ['在岗'], run(row, _, ctx) {
          requireValue(!ctx.rows(dispatch.jobs).some((job) => job.rider === row.id && stage(job) >= 4 && stage(job) < 12), '尚有在途订单，请完成或联系主管改派')
          ctx.update(dispatch.riders, row.id, { status: '休班' })
        } },
        { label: '停用骑手', from: ['休班'], run(row, _, ctx) { ctx.update(dispatch.riders, row.id, { status: '停用' }) } },
        { label: '恢复骑手档案', from: ['停用'], run(row, _, ctx) { ctx.update(dispatch.riders, row.id, { status: '休班' }) } },
      ],
    },
    {
      slug: dispatch.exceptions, title: '异常与主管复核', initial: '待处理', statuses: ['待处理', '已结案'], hideCreate: true, hideDelete: true, hideEdit: true,
      fields: [rel('order', '原配送订单', dispatch.jobs), rel('rider', '配送骑手', dispatch.riders, false), display('reason', '异常原因'),
        field('description', '现场依据', { type: 'textarea', readonly: true, table: false }), display('workStage', '挂起时的环节', 'number'),
        display('reporter', '登记人'), display('occurred', '发现时间', 'datetime'), display('resolution', '处理意见'),
        display('resolvedBy', '复核人'), display('resolvedAt', '结案时间', 'datetime')],
      seed: (i) => ({ title: '已归档异常-' + i, order: entity(dispatch.jobs, i), city: pick(cities, i), reason: pick(incidentOptions, i), description: '当地客服已回访并确认处理结果。',
        workStage: 7, reporter: pick(staffNames, i), occurred: mockDate(i), resolution: '复核后已结案', resolvedBy: pick(staffNames, i + 2), resolvedAt: mockDate(i), status: '已结案' }),
      actions: [{ label: '主管复核并恢复配送', from: ['待处理'], fields: [note('resolution', '处理结论及凭证')], run(row, input, ctx) {
        const order = related(ctx, dispatch.jobs, row.order, '配送订单')
        requireValue(order.exceptionId === row.id && order.exceptionState === '待处理', '订单已没有此待处理异常')
        const resolution = textValue(input.resolution, '处理结论')
        ctx.update(dispatch.exceptions, row.id, { status: '已结案', resolution, resolvedBy: ctx.actor, resolvedAt: ctx.now })
        ctx.update(dispatch.jobs, order.id, { exceptionState: '已处理', exceptionConclusion: resolution })
        stepLog(ctx, order, stage(order), '主管结案恢复原步骤', resolution)
      } }],
    },
    {
      slug: dispatch.cash, title: '应收授权与核对', initial: '待审批', statuses: ['待审批', '已授权', '待补付', '已收款', '已驳回'], hideEdit: true, hideDelete: true,
      fields: [rel('order', '配送订单', dispatch.jobs), yuan('amount', '授权金额'), note('purpose', '客户应收原因'), display('approval', '授权人'),
        display('audit', '审批依据'), display('registeredAt', '交付登记时间', 'datetime'), display('receipt', '平台补付流水')],
      seed: (i) => ({ title: 'YS-' + String(i).padStart(5, '0'), order: entity(dispatch.jobs, i), city: pick(cities, i), amount: (2 + i % 7) * 18, purpose: '同城月结客户', status: '已收款', receipt: 'RECEIPT-' + i }),
      validate(values, ctx) {
        const order = related(ctx, dispatch.jobs, values.order, '配送订单')
        values.city = order.city
        requireValue(order.charge === '授权应收', '订单收款方式不是授权应收')
        requireValue(yuanToCents(values.amount) > 0 && yuanToCents(values.amount) <= yuanToCents(order.amount), '授权金额不可超过订单金额')
        requireValue(!ctx.rows(dispatch.cash).some((row) => row.order === order.id && ['待审批', '已授权', '待补付'].includes(row.status)), '该订单存在待办理的应收')
      },
      actions: [
        { label: '审批授权应收', from: ['待审批'], fields: [required('audit', '总部批准编号')], run(row, input, ctx) {
          requireValue(['运营管理员', '总部管理员', '财务复核员'].includes(ctx.actor), '应收款须由总部或财务复核员授权')
          const audit = textValue(input.audit, '总部批准编号')
          ctx.update(dispatch.cash, row.id, { status: '已授权', approval: ctx.actor, audit })
        } },
        { label: '驳回应收', from: ['待审批'], fields: [note('audit', '驳回原因')], run(row, input, ctx) {
          ctx.update(dispatch.cash, row.id, { status: '已驳回', approval: ctx.actor, audit: textValue(input.audit, '驳回原因') })
        } },
        { label: '核对平台补款', from: ['待补付'], fields: [required('receipt', '微信或支付宝补付流水'), yuan('paid', '实付金额')], run(row, input, ctx) {
          requireValue(yuanToCents(input.paid) === yuanToCents(row.amount), '实付金额与应收授权金额不一致')
          const receipt = textValue(input.receipt, '补款流水')
          requireValue(!ctx.rows(dispatch.cash).some((entry) => entry.receipt === receipt), '该收款流水已登记，不能重复收款')
          ctx.update(dispatch.cash, row.id, { status: '已收款', receipt, receivedAt: ctx.now })
        } },
      ],
    },
    {
      slug: dispatch.containers, title: '空桶与押金台账', initial: '待对账', statuses: ['待对账', '已核销'], hideCreate: true, hideEdit: true, hideDelete: true,
      fields: [rel('order', '配送订单', dispatch.jobs, false), display('history', '历史业务单号'), rel('rider', '经办骑手', dispatch.riders, false), display('issued', '交付桶数', 'number'),
        display('returned', '回收桶数', 'number'), display('damaged', '破损桶数', 'number'), display('destination', '回仓或客户记录'),
        display('amount', '押金净额', 'currency'), display('recorded', '记录时间', 'datetime'), display('receipt', '核销凭证')],
      seed: (i) => ({ title: 'KT-' + i, history: '历史配送单-' + i, city: pick(cities, i), rider: entity(dispatch.riders, i), issued: 2, returned: i % 3, damaged: 0,
        destination: '回收暂存仓 ' + i, amount: (2 - i % 3) * 20, recorded: mockDate(i), status: '已核销', receipt: '押金对账-' + i }),
      actions: [{ label: '复核空桶与押金', from: ['待对账'], fields: [required('receipt', '实物入库单或押金流水')], run(row, input, ctx) {
        ctx.update(dispatch.containers, row.id, { status: '已核销', receipt: textValue(input.receipt, '核销凭证'), reconciledAt: ctx.now, reconciledBy: ctx.actor })
      } }],
    },
    {
      slug: dispatch.fees, title: '配送费用结算', initial: '待确认', statuses: ['待确认', '已确认'], hideCreate: true, hideDelete: true, hideEdit: true,
      fields: [rel('order', '配送订单', dispatch.jobs, false), display('history', '历史业务单号'), rel('rider', '经办骑手', dispatch.riders), display('city', '城市'), display('period', '结算日', 'date'),
        display('distance', '计费里程', 'number'), display('base', '单量基础费', 'currency'), display('perKm', '公里费率', 'currency'), display('deduction', '扣减', 'currency'),
        display('amount', '应结金额', 'currency'), display('receipt', '对账凭证')],
      seed: (i) => ({ title: 'JS-' + i, history: '历史配送单-' + i, rider: entity(dispatch.riders, i), city: pick(cities, i), period: mockDate(i),
        distance: 2 + i % 9, base: 5, perKm: 1.6, deduction: 0, amount: (500 + (2 + i % 9) * 160) / 100, status: '已确认' }),
      actions: [{ label: '确认费用对账', from: ['待确认'], fields: [required('receipt', '日结/月结对账单编号')], run(row, input, ctx) {
        ctx.update(dispatch.fees, row.id, { status: '已确认', receipt: textValue(input.receipt, '费用对账凭证'), confirmedBy: ctx.actor, confirmedAt: ctx.now })
      } }],
    },
    {
      slug: dispatch.reports, title: '配送经营分析', initial: '已汇总', statuses: ['已汇总'], report: true, hideCreate: true, hideEdit: true, hideDelete: true,
      fields: [display('period', '日期', 'date'), display('city', '城市'), rel('rider', '骑手', dispatch.riders),
        display('orderCount', '完成单量', 'number'), display('onTime', '准时单量', 'number'), display('rate', '准时率'), display('distance', '配送里程', 'number'),
        display('amount', '配送成本', 'currency'), display('complaints', '投诉件数', 'number'), display('lastOrder', '最近归档单号')],
      seed: (i) => ({ title: '配送日报 · ' + i, period: mockDate(i), city: pick(cities, i), rider: entity(dispatch.riders, i), orderCount: 10, onTime: 9,
        rate: '90.0%', distance: 30 + i, amount: 62 + i, complaints: i % 2, lastOrder: orderNo(i) }),
    },
    {
      slug: dispatch.evidence, title: '全流程事件日志', initial: '已留痕', statuses: ['已留痕'], report: true, hideCreate: true, hideEdit: true, hideDelete: true,
      fields: [rel('order', '配送订单', dispatch.jobs), display('position', '步骤', 'number'), display('action', '业务动作'), rel('rider', '经手骑手', dispatch.riders, false),
        display('operator', '操作人'), display('evidence', '证据'), display('time', '操作时间', 'datetime')],
      seed: (i) => ({ title: orderNo(i) + ' · 客户下单', order: entity(dispatch.jobs, i), city: pick(cities, i), position: 1, action: '客户下单', operator: '订单系统', evidence: '订单资料与约定配送时段已记录', time: mockDate(i) }),
    },
  ],
}

