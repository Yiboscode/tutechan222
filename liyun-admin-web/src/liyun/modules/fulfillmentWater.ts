import QRCode from 'qrcode'
import { localId } from '../localId.ts'
import { cities, mockDate, pick, staffNames } from '../model.ts'
import type { Context, ModuleGroup, Row, Values } from '../model.ts'
import { display, entity, field, integer, note, rel, related, required, select } from './fulfillmentWarehouse.ts'
import { normalizeWaterCode, requireValue, takeWaterBalance, textValue, units, yuanToCents } from './fulfillmentRules.ts'

const water = {
  products: 'water-catalog',
  areas: 'water-communities',
  outlets: 'water-outlets',
  batches: 'water-paper-batches',
  paper: 'water-paper-vouchers',
  electronic: 'water-electronic-cards',
  counter: 'water-redemption-counter',
  log: 'water-ticket-logs',
} as const

const yuan = (key: string, label: string) => field(key, label, { type: 'currency', min: 0, step: 0.01, required: true })
const formats = ['15L 桶装水', '12.5L 桶装水', '18.9L 桶装水', '4L 家庭装'] as const
const cardTypes = ['电子水卡', '电子水票'] as const
const logTypes = ['发票', '激活', '查验', '刷新核销码', '核销', '部分退款', '作废', '拒绝'] as const
const paperNumber = (number: number) => 'TY' + String(number).padStart(8, '0')
const formatNumber = (number: number) => String(number).padStart(5, '0')
const seedCode = (i: number, prefix: string) => prefix + '-LY2026-' + formatNumber(i)

function validOutlet(ctx: Context, value: Values[string]) {
  const outlet = related(ctx, water.outlets, value, '核销门店')
  requireValue(outlet.status === '营业', '该门店当前暂停服务')
  const area = related(ctx, water.areas, outlet.area, '服务小区')
  requireValue(area.status === '已开通' && area.city === outlet.city, '门店所属社区当前未开通')
  return outlet
}

function activeProduct(ctx: Context, value: Values[string]) {
  const product = related(ctx, water.products, value, '水品')
  requireValue(product.status === '可售', '该水品当前暂停发票')
  return product
}

function uniqueCode(prefix: string) {
  return prefix + '-' + localId().slice(0, 18).toUpperCase()
}

function waterLog(ctx: Context, row: Row, action: typeof logTypes[number], quantity = 0, noteText = '', amount = 0) {
  return ctx.create(water.log, {
    title: row.title + ' · ' + action, ticket: row.title, outlet: row.outlet, product: row.product, city: row.city,
    action, quantity, amount, note: noteText, operator: ctx.actor, recorded: ctx.now, status: '已留痕',
  })
}

function printableTicket(row: Row, ctx: Context) {
  const outlet = related(ctx, water.outlets, row.outlet, '发行门店')
  const product = related(ctx, water.products, row.product, '指定水品')
  const print = window.open('', '_blank', 'popup,width=1000,height=880')
  requireValue(print, '浏览器拦截了打印窗口，请允许弹出后重试')
  const doc = print.document
  doc.title = row.title + ' 双联纸质水票'
  const style = doc.createElement('style')
  style.textContent = `
    body{margin:24px auto;max-width:900px;padding:0 16px;background:#f2f7f8;font:16px "Microsoft YaHei",sans-serif;color:#123843}
    h1,h2,p{margin:0 0 8px}
    small{display:block;margin-bottom:12px}
    button{padding:10px 18px;border:0;border-radius:6px;background:#126583;color:white;font:inherit;margin-bottom:16px}
    .scene{margin:16px 0;display:grid;grid-template-columns:7fr 3fr;min-height:240px;border-radius:10px;overflow:hidden;color:white;background:linear-gradient(145deg,#58a2d9,#1f78ae)}
    .stub{position:relative;padding:22px;border-left:2px dashed #dcefff}
    .ticket-head{padding:18px;display:grid;grid-template-columns:27% minmax(0,1fr) auto;align-items:center;gap:14px;overflow-wrap:anywhere}
    .dragon{width:100%;height:210px;object-fit:contain}
    .brands{display:flex;align-items:center;font-size:18px;line-height:1;font-weight:700;margin-bottom:8px;white-space:nowrap}
    .brands span+span{margin-left:10px;padding-left:10px;border-left:1px solid #cbeeff}
    .order-phone{margin-bottom:8px;line-height:1.3;font-weight:600;font-variant-numeric:tabular-nums;white-space:nowrap}
    .face{display:flex;align-items:baseline;gap:12px;flex-wrap:wrap}
    .face span{font-size:20px}
    .face-note{opacity:.92;font-size:14px}
    .mark{color:#ffe174}
    .reverse{grid-template-columns:3fr 7fr;background:linear-gradient(145deg,#2c718b,#23474e);min-height:190px}
    .reverse .stub{border-left:0;border-right:2px dashed #dcefff}
    .reverse .ticket-head{grid-template-columns:minmax(0,1fr) auto;align-items:start}
    .guide p:last-child{margin-bottom:0}
    .mini-entry{margin:0}
    .mini-entry img{display:block;width:126px;height:126px;object-fit:contain}
    .qr{width:108px;height:108px;background:#fff;display:block;margin:10px 0}
    @media print {
      body{background:white;margin:0;max-width:none;padding:0}
      button{display:none}
      .scene{break-inside:avoid;print-color-adjust:exact;-webkit-print-color-adjust:exact}
    }`
  doc.head.append(style)
  const append = (parent: HTMLElement, tag: string, value?: unknown, className?: string) => {
    const element = doc.createElement(tag)
    if (value !== undefined && value !== null) element.textContent = String(value)
    if (className) element.className = className
    parent.append(element)
    return element
  }
  append(doc.body, 'h1', row.title + ' 双联纸质水票')
  append(doc.body, 'small', '澧沄臻品 · 核销状态以系统记录为准。')
  const button = append(doc.body, 'button', '打印正反双面') as HTMLButtonElement
  button.disabled = true
  button.addEventListener('click', () => print.print())
  const front = append(doc.body, 'section', undefined, 'scene')
  const head = append(front, 'div', undefined, 'ticket-head')
  const mascot = append(head, 'img', undefined, 'dragon') as HTMLImageElement
  mascot.alt = '澧沄臻品白龙'
  mascot.src = new URL('../assets/dragon.png', import.meta.url).href
  const details = append(head, 'div')
  const brands = append(details, 'div', undefined, 'brands')
  append(brands, 'span', '天源森泉')
  append(brands, 'span', '澧沄臻品')
  append(details, 'p', '订水电话 15207446688', 'order-phone')
  append(details, 'small', '客户联')
  append(details, 'h1', '森林岩隙水', 'mark')
  const face = append(details, 'h2', '一票壹桶', 'face')
  append(face, 'span', String(product.volume).split(' ')[0], 'mark')
  append(details, 'p', row.title + ' · ' + row.status, 'face-note')
  const customerQr = append(head, 'canvas', undefined, 'qr') as HTMLCanvasElement
  const stub = append(front, 'div', undefined, 'stub')
  append(stub, 'small', '核销联')
  append(stub, 'h2', product.volume, 'mark')
  append(stub, 'p', row.title)
  const storeQr = append(stub, 'canvas', undefined, 'qr') as HTMLCanvasElement
  const back = append(doc.body, 'section', undefined, 'scene reverse')
  const history = append(back, 'div', undefined, 'stub')
  append(history, 'h2', '核销记录')
  append(history, 'p', row.usedAt || '核销时间待登记')
  append(history, 'p', row.usedBy || '核销人待登记')
  const reverse = append(back, 'div', undefined, 'ticket-head')
  const guide = append(reverse, 'div', undefined, 'guide')
  append(guide, 'h2', '适用门店与商品')
  append(guide, 'p', outlet.title + ' · ' + product.title)
  append(guide, 'p', '当前有效状态：' + row.status)
  append(guide, 'p', '批次：' + row.batch + ' · 票号：' + row.title)
  append(guide, 'p', '限归属门店使用，客户联与核销联使用同一票号及核销码。')
  const entry = append(reverse, 'figure', undefined, 'mini-entry')
  const miniCode = append(entry, 'img') as HTMLImageElement
  miniCode.alt = '澧沄臻品微信小程序码'
  miniCode.src = new URL('../assets/wechat-mini-code-white.png', import.meta.url).href
  if (row.status === '未使用') {
    const options = { width: 112, margin: 2, errorCorrectionLevel: 'M' as const }
    Promise.all([
      mascot.decode(),
      miniCode.decode(),
      ...[customerQr, storeQr].map((item) => QRCode.toCanvas(item, 't=' + row.code, options)),
    ])
      .then(() => { button.disabled = false })
      .catch(() => { append(stub, 'p', '票面未加载完整，请关闭后重试') })
  } else {
    customerQr.remove()
    storeQr.remove()
    append(stub, 'p', row.reason || '该票已结束使用')
  }
}

function findTicket(row: Values, ctx: Context) {
  const source = normalizeWaterCode(row.code)
  const isElectronic = source.startsWith('E-')
  const bucket = isElectronic ? water.electronic : water.paper
  const ticket = ctx.rows(bucket).find((entry) => entry.code === source || (!isElectronic && entry.title === source))
  requireValue(ticket, '未找到对应票券，或二维码已使用、刷新')
  requireValue(ticket.outlet === row.outlet, '票券仅可在发放绑定的门店核销')
  const outlet = validOutlet(ctx, row.outlet)
  requireValue(outlet.region === ticket.region, '票券和门店的服务范围不一致')
  if (isElectronic) {
    requireValue(Number(ticket.codeUntil) >= Date.parse(ctx.now), '电子码已失效，请先刷新')
    takeWaterBalance(Number(ticket.remaining), 1, asString(ticket.status), asString(ticket.expires), Date.parse(ctx.now))
  } else {
    requireValue(ticket.status === '未使用', ticket.status === '已核销' ? '该纸票已核销，不可重复使用' : '该纸票不可核销')
  }
  return { ticket, bucket, isElectronic }
}

const asString = (value: unknown) => String(value ?? '')

export const waterTickets: ModuleGroup = {
  key: 'water-tickets', title: '水票水卡', icon: 'tickets',
  resources: [
    {
      slug: water.products, title: '水品与票券商品', initial: '可售', statuses: ['可售', '停售'], hideDelete: true,
      fields: [select('volume', '桶装规格', formats), integer('perPack', '每票兑换桶数'), yuan('price', '单桶定价'), required('sku', '水品编码'), field('description', '领取与配送须知', { type: 'textarea' })],
      seed: (i) => ({ title: '澧沄 ' + pick(formats, i) + ' · ' + formatNumber(i), volume: pick(formats, i), perPack: 1, price: 15 + i % 7, sku: 'W-' + formatNumber(i), description: '到所属门店办理同城配送或核销。' }),
      validate(values, ctx, previous) {
        const sku = textValue(values.sku, '水品编码')
        requireValue(!ctx.rows(water.products).some((item) => item.id !== previous?.id && item.sku === sku), '水品编码不能重复')
        yuanToCents(values.price)
      },
      actions: [
        { label: '暂停发票', from: ['可售'], run(row, _, ctx) { ctx.update(water.products, row.id, { status: '停售' }) } },
        { label: '开放发票', from: ['停售'], run(row, _, ctx) { ctx.update(water.products, row.id, { status: '可售' }) } },
      ],
    },
    {
      slug: water.areas, title: '城市与社区范围', initial: '已开通', statuses: ['已开通', '暂停'], hideDelete: true,
      fields: [select('city', '所属城市', cities), required('district', '区县'), required('boundary', '地址和服务边界'), select('window', '配送服务时段', ['08:00–17:00', '08:00–20:00', '09:00–18:00'])],
      seed: (i) => ({ title: pick(cities, i) + '服务社区 ' + i, city: pick(cities, i), district: '中心城区', boundary: '社区管理区及相邻楼栋', window: '08:00–20:00' }),
      actions: [
        { label: '暂停服务', from: ['已开通'], run(row, _, ctx) { ctx.update(water.areas, row.id, { status: '暂停' }) } },
        { label: '开通服务', from: ['暂停'], run(row, _, ctx) { ctx.update(water.areas, row.id, { status: '已开通' }) } },
      ],
    },
    {
      slug: water.outlets, title: '门店与票务范围', initial: '营业', statuses: ['营业', '休业'], hideDelete: true,
      fields: [select('city', '城市', cities), rel('area', '绑定社区', water.areas), required('region', '核销服务标识'), required('address', '门店地址'),
        required('manager', '门店负责人'), required('phone', '门店联系电话')],
      seed: (i) => ({ title: '澧沄社区送水点 ' + i, city: pick(cities, i), area: entity(water.areas, i), region: 'REG-' + formatNumber(i),
        address: pick(cities, i) + '社区服务站 ' + i + ' 号', manager: pick(staffNames, i), phone: '1991000' + String(i).padStart(4, '0') }),
      validate(values, ctx, old) {
        const area = related(ctx, water.areas, values.area, '绑定社区')
        requireValue(area.city === values.city, '门店与社区须同城')
        requireValue(!old || old.region === values.region ||
          !ctx.rows(water.paper).some((item) => item.outlet === old.id && item.status === '未使用') &&
          !ctx.rows(water.electronic).some((item) => item.outlet === old.id && item.status === '可用'), '有在用票券时不能改核销服务标识')
      },
      actions: [
        { label: '暂停营业', from: ['营业'], run(row, _, ctx) { ctx.update(water.outlets, row.id, { status: '休业' }) } },
        { label: '恢复营业', from: ['休业'], run(row, _, ctx) { ctx.update(water.outlets, row.id, { status: '营业' }) } },
      ],
    },
    {
      slug: water.batches, title: '纸质水票批次印发', titleLabel: '纸票批次名称', initial: '待发放', statuses: ['待发放', '已发放'], hideEdit: true, hideDelete: true,
      fields: [rel('outlet', '发放门店', water.outlets), rel('product', '指定水品', water.products), integer('quantity', '本批票数'), note('purpose', '发放用途'),
        display('first', '起始票号'), display('last', '截止票号'), display('issuedAt', '发票时间', 'datetime'), display('operator', '发放人')],
      seed: (i) => ({ title: 'PB-' + formatNumber(i), outlet: entity(water.outlets, i), city: pick(cities, i), product: entity(water.products, i), quantity: 1,
        purpose: '门店纸票留档', first: paperNumber(i), last: paperNumber(i), status: '已发放', issuedAt: mockDate(i), operator: pick(staffNames, i) }),
      validate(values, ctx) {
        values.city = validOutlet(ctx, values.outlet).city
        activeProduct(ctx, values.product)
        requireValue(units(values.quantity, '票数') <= 500, '单批最多发放 500 张纸票')
      },
      actions: [{ label: '批量生成票号和二维码', from: ['待发放'], confirm: '按所选门店与水品生成。每张纸票只可核销一次。', run(row, _, ctx) {
        const outlet = validOutlet(ctx, row.outlet)
        const product = activeProduct(ctx, row.product)
        requireValue(Number(product.perPack) === 1, '双联纸票要求所选商品的每票兑付数量为一桶')
        const count = units(row.quantity, '本批票数')
        requireValue(count <= 500, '单批最多发放 500 张纸票')
        const current = Math.max(0, ...ctx.rows(water.paper).map((item) => Number(item.title.match(/^TY(\d+)$/)?.[1] || 0)))
        for (let i = 1; i <= count; i += 1) {
          const ticket = ctx.create(water.paper, { title: paperNumber(current + i), status: '未使用', outlet: outlet.id, region: outlet.region, city: outlet.city,
            product: product.id, batch: row.title, code: uniqueCode('P'), issuedAt: ctx.now, issuer: ctx.actor, quantity: 1 })
          waterLog(ctx, ticket, '发票', 1, row.title)
        }
        ctx.update(water.batches, row.id, { status: '已发放', first: paperNumber(current + 1), last: paperNumber(current + count), issuedAt: ctx.now, operator: ctx.actor })
      } }],
    },
    {
      slug: water.paper, title: '纸票双联预览与作废', titleLabel: '纸票编号', initial: '未使用', statuses: ['未使用', '已核销', '已作废'], hideCreate: true, hideEdit: true, hideDelete: true,
      fields: [rel('outlet', '发行门店', water.outlets), rel('product', '指定水品', water.products), display('batch', '发放批次'), display('code', '二维码内容'),
        display('issuedAt', '发票时间', 'datetime'), display('usedAt', '核销时间', 'datetime'), display('usedBy', '核销经办人'), display('reason', '作废凭证')],
      seed: (i) => ({ title: paperNumber(i), outlet: entity(water.outlets, i), city: pick(cities, i), product: entity(water.products, i), batch: 'PB-' + formatNumber(i),
        region: 'REG-' + formatNumber(i), code: seedCode(i, 'P'), issuedAt: mockDate(i), quantity: 1, issuer: pick(staffNames, i),
        status: i % 5 === 0 ? '已核销' : '未使用' }),
      actions: [
        { label: '查看正反面与打印', from: ['未使用', '已核销', '已作废'], run(row, _, ctx) { printableTicket(row, ctx) } },
        { label: '作废未使用纸票', from: ['未使用'], fields: [note('reason', '作废原因或审批编号')], run(row, input, ctx) {
          const reason = textValue(input.reason, '作废原因')
          ctx.update(water.paper, row.id, { status: '已作废', reason, voidedBy: ctx.actor, voidedAt: ctx.now })
          waterLog(ctx, row, '作废', 1, reason)
        } },
      ],
    },
    {
      slug: water.electronic, title: '电子水卡与购水券', initial: '待收款', statuses: ['待收款', '可用', '已用完', '已退款'], hideEdit: true, hideDelete: true,
      fields: [rel('outlet', '归属门店', water.outlets), rel('product', '适用水品', water.products), select('kind', '票券种类', cardTypes),
        required('customer', '客户或账号编号'), integer('quantity', '购买桶数'), display('remaining', '可用桶数', 'number'),
        display('unitQuote', '下单单桶报价', 'currency'), display('expires', '有效期至', 'date'), display('code', '当前核销码'),
        display('payment', '支付凭证'), display('refunded', '累计退款桶数', 'number')],
      seed: (i) => ({ title: '电子票卡 ' + formatNumber(i), outlet: entity(water.outlets, i), city: pick(cities, i), product: entity(water.products, i), kind: pick(cardTypes, i),
        customer: '账户 ' + i, quantity: 12 + i % 20, remaining: i % 3 === 0 ? 0 : 12 + i % 20,
        region: 'REG-' + formatNumber(i), status: i % 3 === 0 ? '待收款' : '可用',
        unitQuote: 15 + i % 7, expires: pick(cardTypes, i) === '电子水卡' ? '2027-12-09' : '', refunded: 0 }),
      validate(values, ctx) {
        values.city = validOutlet(ctx, values.outlet).city
        const product = activeProduct(ctx, values.product)
        units(values.quantity, '购买桶数')
        values.unitQuote = yuanToCents(product.price) / 100
      },
      actions: [
        { label: '核对收款并激活', from: ['待收款'], fields: [yuan('paid', '订单实付'), required('payment', '模拟支付凭证号')], run(row, input, ctx) {
          const outlet = validOutlet(ctx, row.outlet)
          const product = activeProduct(ctx, row.product)
          const quantity = units(row.quantity, '购买桶数')
          const unitQuote = yuanToCents(row.unitQuote ?? product.price)
          requireValue(yuanToCents(input.paid) === unitQuote * quantity, '实付不等于购水报价乘购买桶数')
          const payment = textValue(input.payment, '支付凭证号')
          requireValue(!ctx.rows(water.electronic).some((item) => item.payment === payment), '该凭证已经激活过票券')
          const expires = row.kind === '电子水卡' ? new Date(Date.parse(ctx.now) + 365 * 86400000).toISOString().slice(0, 10) : ''
          const ticket = ctx.update(water.electronic, row.id, { status: '可用', remaining: quantity, unitQuote: unitQuote / 100, region: outlet.region,
            expires, payment, paidAt: ctx.now, refunded: 0 })
          waterLog(ctx, ticket, '激活', quantity, payment, unitQuote * quantity / 100)
        } },
        { label: '刷新十分钟核销码', from: ['可用'], run(row, _, ctx) {
          takeWaterBalance(Number(row.remaining), 1, row.status, asString(row.expires), Date.parse(ctx.now))
          const code = uniqueCode('E')
          ctx.update(water.electronic, row.id, { code, codeUntil: Date.parse(ctx.now) + 600000 })
          waterLog(ctx, row, '刷新核销码', 0, '前一核销码立即失效')
        } },
        { label: '退还未使用桶数', from: ['可用'], fields: [integer('amount', '退款桶数'), required('reference', '退款复核单号')], run(row, input, ctx) {
          const amount = units(input.amount, '退款桶数')
          const remaining = takeWaterBalance(Number(row.remaining), amount, row.status, asString(row.expires), Date.parse(ctx.now))
          const reference = textValue(input.reference, '退款复核单号')
          requireValue(!ctx.rows(water.log).some((item) => item.action === '部分退款' && item.note === reference), '该退款复核单已经使用')
          const refund = yuanToCents(row.unitQuote) * amount / 100
          ctx.update(water.electronic, row.id, { remaining, refunded: Number(row.refunded ?? 0) + amount,
            status: remaining ? '可用' : '已退款', code: '', codeUntil: 0 })
          waterLog(ctx, row, '部分退款', amount, reference, refund)
        } },
      ],
    },
    {
      slug: water.counter, title: '柜台查验与一次核销', titleLabel: '业务查询名称', initial: '待查验', statuses: ['待查验', '已查验', '已核销', '已拒绝'], hideEdit: true, hideDelete: true,
      fields: [rel('outlet', '办理门店', water.outlets), required('code', '纸票编号 / 核销码'), display('ticket', '查验票号'), display('available', '可用桶数', 'number'),
        display('result', '查验或核销结果'), display('operator', '操作员'), display('recorded', '操作时间', 'datetime')],
      seed: (i) => ({ title: '历史柜台查询 · ' + i, outlet: entity(water.outlets, i), city: pick(cities, i), code: paperNumber(i), ticket: paperNumber(i),
        result: '已核验所属门店与水品', available: 1, operator: pick(staffNames, i), recorded: mockDate(i), status: '已核销' }),
      validate(values, ctx) { values.city = validOutlet(ctx, values.outlet).city; values.code = normalizeWaterCode(values.code) },
      actions: [
        { label: '查验水票或水卡', from: ['待查验'], run(row, _, ctx) {
          try {
            const match = findTicket(row, ctx)
            const ticket = match.ticket
            ctx.update(water.counter, row.id, { status: '已查验', ticket: ticket.title, ticketId: ticket.id,
              available: match.isElectronic ? ticket.remaining : 1, result: '归属门店、状态与票码校验通过', operator: ctx.actor, recorded: ctx.now })
            waterLog(ctx, ticket, '查验')
          } catch (error) {
            const message = error instanceof Error ? error.message : '查验失败'
            ctx.update(water.counter, row.id, { status: '已拒绝', result: message, operator: ctx.actor, recorded: ctx.now })
            waterLog(ctx, row, '拒绝', 0, message)
          }
        } },
        { label: '确认交付并核销', from: ['已查验'], fields: [integer('count', '本次核销桶数'), required('handoff', '交付凭证或签收号')], run(row, input, ctx) {
          const match = findTicket(row, ctx)
          const ticket = match.ticket
          requireValue(row.ticketId === ticket.id, '票券已变更，请重新查验')
          const count = units(input.count, '本次核销桶数')
          const handoff = textValue(input.handoff, '交付凭证')
          if (match.isElectronic) {
            const remaining = takeWaterBalance(Number(ticket.remaining), count, ticket.status, asString(ticket.expires), Date.parse(ctx.now))
            ctx.update(match.bucket, ticket.id, { remaining, status: remaining ? '可用' : '已用完', code: '', codeUntil: 0, usedAt: ctx.now, usedBy: ctx.actor })
          } else {
            requireValue(count === 1, '每张纸票一次兑换一桶')
            ctx.update(match.bucket, ticket.id, { status: '已核销', usedAt: ctx.now, usedBy: ctx.actor })
          }
          ctx.update(water.counter, row.id, { status: '已核销', result: '已核销 ' + count + ' 桶 · ' + handoff, recorded: ctx.now, operator: ctx.actor })
          waterLog(ctx, ticket, '核销', count, handoff)
        } },
      ],
    },
    {
      slug: water.log, title: '票务核销与退款日志', report: true, initial: '已留痕', statuses: ['已留痕'], hideCreate: true, hideEdit: true, hideDelete: true,
      fields: [display('ticket', '票号或业务单号'), rel('outlet', '经办门店', water.outlets, false), rel('product', '指定水品', water.products, false),
        display('action', '动作'), display('quantity', '变动桶数', 'number'), display('amount', '票款或退款金额', 'currency'),
        display('operator', '经办人'), display('recorded', '记账时间', 'datetime'), display('note', '凭证与原因')],
      seed: (i) => ({ title: '票务历史 · ' + i, ticket: paperNumber(i), outlet: entity(water.outlets, i), city: pick(cities, i), product: entity(water.products, i),
        action: '发票', quantity: 1, amount: 0, operator: pick(staffNames, i), recorded: mockDate(i), note: 'PB-' + formatNumber(i) }),
    },
  ],
}

