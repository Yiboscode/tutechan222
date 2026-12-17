import { mockDate, pick } from '../model.ts'
import type { Context, Resource, Row, Values } from '../model.ts'
import { choice, currency, date, flag, note, number, proof, record, ref, related, seq, text } from './partnerFields.ts'
import { merchantName, merchantRef, skuRef } from './partnerMerchants.ts'
import { cents, dayValue, ensure, firstSignature, FULL_DEPOSIT, merchantAmounts, monthDate, requiredText, whole, workingAfter, yuan } from './partnerRules.ts'

const DEPOSIT_TYPES = ['按货款扣留', '一次性缴纳', '书面免缴'] as const
const billRef = () => ref('billId', '签收分账单', 'merchant-settlements')
const depositRef = () => ref('depositId', '保证金账户', 'merchant-deposits')
const signedMethods = ['买家确认', '快递签收', '骑手照片回单', '驿站或快递柜取件'] as const
const dateList = (input: unknown) => String(input ?? '').split(/[,，、\s]+/).filter(Boolean).map(dayValue)
const moneyAvailable = (row: Row) => cents(row.net) - cents(row.paid || 0) - cents(row.frozen || 0) - cents(row.deducted || 0) - cents(row.credit || 0)
function state(ctx: Context, slug: string, row: Row, status: string, changes: Values = {}) {
  ctx.update(slug, row.id, { ...changes, status, checkedAt: ctx.now, checkedBy: ctx.actor })
}

function signatureInput(data: Values, ctx: Context) {
  const linked = data.orderId ? record(ctx, 'mall-orders', data.orderId, '商城订单') : null
  let orderNo = data.orderNo
  let signedAt = data.signedAt
  const quantity = whole(data.quantity, '签收数量', 1)
  if (linked) {
    ensure(['已签收', '已完成'].includes(linked.status) && linked.signedAt, '商城订单尚无首个有效签收')
    const sku = record(ctx, 'merchant-skus', data.skuId, '原订单价目快照')
    ensure(sku.mallProduct === linked.product, '价目所关联商城商品与订单商品不一致')
    if (linked.paidAt) ensure(dayValue(sku.effective) <= dayValue(linked.paidAt), '价目版本在原订单付款时尚未生效')
    ensure(quantity <= whole(linked.quantity, '原订单数量', 1), '签收件数超过商城订单数量')
    orderNo = linked.title
    signedAt = linked.signedAt
  }
  return { orderNo: requiredText(orderNo, '订单结算单元'), signedAt: firstSignature(signedAt).timestamp, quantity }
}

const signatures: Resource = {
  slug: 'merchant-signatures', title: '有效签收凭据', initial: '待核验', hideEdit: true, hideDelete: true,
  statuses: ['待核验', '有效签收', '重复凭据', '拒收失效'],
  description: '保存首个有效签收，补录或重复上传保留原 T 日。送达、出账和到账分别记录。',
  fields: [
    skuRef(), ref('orderId', '关联商城订单', 'mall-orders', { required: false }),
    text('orderNo', '订单结算单元', { table: true, required: false, help: '关联商城订单时自动引用原订单编号' }), text('externalNo', '原始凭据编号'),
    choice('method', '凭据来源', signedMethods, { table: true }), text('signedAt', '签收北京时间', { required: false, help: '关联商城订单时自动引用原签收时间，否则手填 YYYY-MM-DD HH:mm' }),
    number('quantity', '本结算单元已签收数量', { min: 1, step: 1 }), proof('签收图、物流回执或原始数据号'),
    date('tDay', '首个有效签收日', { readonly: true, table: true }), date('due', '次工作日', { readonly: true }),
    text('firstRecordedAt', '平台首次记录时间', { readonly: true }), ref('original', '原有效凭据', 'merchant-signatures', { readonly: true, required: false })
  ],
  seed: (i) => {
    const linked = [4, 5].includes(i % 6)
    return { title: '签收凭据 ' + seq(i), skuId: related('merchant-skus', i), orderId: linked ? related('mall-orders', i) : '',
      orderNo: linked ? 'LYSO-202612-' + String(i).padStart(5, '0') : 'LY-ORDER-' + seq(i), externalNo: 'SD-HZ-' + seq(i),
      method: pick(signedMethods, i), signedAt: mockDate(i) + (linked ? ' 14:20' : ' 09:15'), quantity: linked ? 1 + i % 4 : i % 9 + 1,
      proof: 'PS-' + seq(i), tDay: mockDate(i), due: workingAfter(mockDate(i), 1), firstRecordedAt: mockDate(i) + 'T01:15:00Z',
      status: linked ? '有效签收' : pick(['有效签收', '待核验', '有效签收', '待核验', '拒收失效'], i) }
  },
  validate(data, ctx) { signatureInput(data, ctx) },
  actions: [
    { label: '核验首个有效签收', from: ['待核验'], fields: [proof('复核证据档案号'),
      text('working', '调休工作日（可选，逗号分隔）', { required: false }),
      text('holidays', '补充休假日（可选，逗号分隔）', { required: false })], run: (row, input, ctx) => {
      const summary = signatureInput(row, ctx)
      const original = ctx.rows('merchant-signatures').find((item) => item.id !== row.id &&
        (item.orderNo === summary.orderNo || (row.orderId && item.orderId === row.orderId)) && item.status === '有效签收')
      if (original) {
        state(ctx, 'merchant-signatures', row, '重复凭据', { ...input, ...summary, original: original.id, tDay: original.tDay, due: original.due })
        return
      }
      const times = firstSignature(summary.signedAt, dateList(input.working), dateList(input.holidays))
      state(ctx, 'merchant-signatures', row, '有效签收', { ...input, ...summary, tDay: times.signedDay, due: times.dueDate, firstRecordedAt: ctx.now })
    }},
    { label: '登记拒收或凭据无效', from: ['待核验'], fields: [proof('拒收或核验材料')], run: (row, input, ctx) => {
      state(ctx, 'merchant-signatures', row, '拒收失效', input)
    }}
  ]
}

function computeBill(data: Values, ctx: Context, previous?: Row) {
  const signature = record(ctx, 'merchant-signatures', data.signatureId, '首个签收凭据')
  ensure(signature.status === '有效签收', '须先核验首个有效签收')
  ensure(!ctx.rows('merchant-settlements').some((row) => row.id !== previous?.id && row.signatureId === signature.id), '该签收凭据已生成分账单')
  const sku = record(ctx, 'merchant-skus', signature.skuId, '原订单合同价目版本')
  ensure(['已上架', '历史版本', '已暂停'].includes(sku.status), '价目必须曾生效')
  const ledger = record(ctx, 'merchant-deposits', data.depositId, '质量保证金账户')
  ensure(ledger.merchantId === sku.merchantId, '保证金账户与原签收商家不一致')
  const due = signature.due ? dayValue(signature.due) : firstSignature(signature.signedAt).dueDate
  const usableWaiver = ledger.status === '免缴有效' && dayValue(ledger.expires) >= due &&
    String(ledger.scope).split(/[,，、]/).map((item) => item.trim()).some((item) => item === '全部已审商品' || item === sku.sku)
  const depositMode = usableWaiver ? '书面免缴'
    : ledger.mode === '一次性缴纳' && ledger.status === '已足额' ? '一次性缴纳' : '按货款扣留'
  const quantity = whole(signature.quantity, '签收数量', 1)
  const order = signature.orderId ? record(ctx, 'mall-orders', signature.orderId, '商城订单') : null
  const mallPaid = order ? Math.floor(cents(order.amount) * quantity / whole(order.quantity, '下单数量', 1)) : null
  const mallRefund = order ? Math.floor(cents(order.refunded || 0) * quantity / whole(order.quantity, '下单数量', 1)) : 0
  const itemPaid = cents(data.itemPaid ?? (mallPaid === null ? undefined : yuan(mallPaid)), '实付商品额')
  const refund = cents(data.refund ?? yuan(mallRefund), '已退款额')
  if (mallPaid !== null) ensure(itemPaid <= mallPaid && refund >= mallRefund, '结算录入须与商城原实付及退款对齐')
  const summary = merchantAmounts({
    mode: String(sku.mode), itemPaid, refund,
    platformCoupon: cents(data.platformCoupon || 0, '平台券补贴'), deductions: cents(data.deductions || 0, '其他扣项'),
    unitCost: cents(sku.unitCost, '原供货价'), quantity,
    depositMode, depositBalance: cents(ledger.balance || 0, '保证金余额')
  })
  return { signature, sku, ledger, due, depositMode, itemPaid, refund, summary }
}

const settlements: Resource = {
  slug: 'merchant-settlements', title: '商家逐单签收分账', initial: '待出账', hideDelete: true, hideEdit: true,
  statuses: ['待出账', '待划付', '争议冻结', '部分已付', '已划付', '已到账', '异常挂起', '已冲回'],
  fields: [
    ref('signatureId', '有效签收凭据', 'merchant-signatures'), depositRef(),
    ref('merchantId', '结算商家', 'merchant-onboarding', { readonly: true, table: true }),
    currency('itemPaid', '实付商品额', { table: true, required: false, help: '已关联商城订单时可用原实付商品金额' }), currency('freight', '运费单列', { default: 0 }),
    currency('platformCoupon', '平台券补贴', { default: 0 }), currency('refund', '签收时已退款额', { required: false }),
    currency('deductions', '代垫、赔付及其他扣项', { default: 0 }), date('due', 'T+1 工作日', { readonly: true, table: true }),
    text('deadlines', '出账和划付截止', { readonly: true }), text('modeSnapshot', '原价目版本及合作模式', { readonly: true }),
    currency('serviceFee', '平台服务费', { readonly: true }), currency('withheld', '保证金留存', { readonly: true }),
    currency('net', '待结算净额', { readonly: true, table: true }), currency('frozen', '争议冻结', { readonly: true }),
    currency('paid', '已划付', { readonly: true }), currency('deducted', '复核扣减', { readonly: true }),
    currency('credit', '后续退款红字', { readonly: true }), currency('lateCompensation', '逾期划付参考额', { readonly: true }),
    text('receipt', '通道及到账回执', { readonly: true, required: false })
  ],
  seed: (i) => ({
    title: '商家分账 ' + seq(i), signatureId: related('merchant-signatures', i), depositId: related('merchant-deposits', i), merchantId: related('merchant-onboarding', i),
    itemPaid: 450 + i * 8, freight: 12, platformCoupon: 20, refund: 0, deductions: 5, due: workingAfter(mockDate(i), 1),
    deadlines: '12:00 出账 / 18:00 划付（北京时间）', modeSnapshot: i % 2 ? '进货价供货 / V1.0' : '平台服务 / V1.0',
    serviceFee: i % 2 ? 0 : (450 + i * 8) / 5, withheld: 25, net: 350 + i, frozen: i % 5 === 0 ? 50 : 0,
    paid: i % 6 === 0 ? 350 + i : 0, deducted: 0, credit: 0, sentOn: workingAfter(mockDate(i), 1),
    status: pick(['待出账', '待划付', '待出账', '部分已付', '争议冻结', '已划付'], i)
  }),
  validate(data, ctx, previous) { computeBill(data, ctx, previous) },
  actions: [
    { label: '按首次签收生成 T+1 分账', from: ['待出账'], fields: [date('sentOn', '账单送达日'), proof('原始账单或书面集中结算约定')], run: (row, input, ctx) => {
      const { signature, sku, ledger, due, depositMode, itemPaid, refund, summary } = computeBill(row, ctx, row)
      ensure(dayValue(input.sentOn) >= due, '送达日不可早于合同 T+1 出账日')
      if (summary.withheld) {
        const balance = cents(ledger.balance || 0) + summary.withheld
        ctx.update('merchant-deposits', ledger.id, { balance: yuan(balance), status: balance === FULL_DEPOSIT ? '已足额' : ledger.status })
        ctx.create('merchant-deposit-ledger', { title: row.title + ' 质量款扣留', depositId: ledger.id, operation: '货款扣留',
          amount: yuan(summary.withheld), proof: input.proof, source: row.id, status: '已确认' })
      }
      state(ctx, 'merchant-settlements', row, '待划付', { ...input, due, itemPaid: yuan(itemPaid), refund: yuan(refund), merchantId: sku.merchantId, orderNo: signature.orderNo,
        deadlines: '12:00 出账 / 18:00 划付（北京时间）', modeSnapshot: sku.mode + ' / ' + String(sku.version),
        depositMode, serviceFee: yuan(summary.serviceFee), withheld: yuan(summary.withheld), net: yuan(summary.net),
        frozen: 0, paid: 0, deducted: 0, credit: 0, lateCompensation: 0 })
    }},
    { label: '提交账单异议并冻结争议额', from: ['待划付', '部分已付', '争议冻结'], fields: [
      currency('amount', '本次争议金额'), date('filed', '申诉日'), note('reason', '异议说明'), proof()
    ], run: (row, input, ctx) => {
      const amount = cents(input.amount)
      const available = moneyAvailable(row)
      const sent = dayValue(row.sentOn)
      const filed = dayValue(input.filed)
      ensure(filed >= sent && filed <= workingAfter(sent, 3), '请在收到对账单后 3 个工作日内提交异议')
      ensure(amount > 0 && amount <= available, '仅可冻结尚未划付的争议金额')
      ctx.create('merchant-disputes', { ...input, title: row.title + ' 异议', billId: row.id, status: '待复核', responseDue: workingAfter(filed, 3) })
      state(ctx, 'merchant-settlements', row, '争议冻结', { frozen: yuan(cents(row.frozen || 0) + amount) })
    }},
    { label: '发起模拟划付可用部分', from: ['待划付', '争议冻结', '部分已付'], fields: [proof('对公户复核、会计确认和划付凭证'),
      date('paidOn', '模拟划付日（可选）', { required: false }), flag('writtenDelay', '已有书面顺延依据')], run: (row, input, ctx) => {
      const available = moneyAvailable(row)
      ensure(available > 0, '没有可划付余额')
      const paidOn = dayValue(input.paidOn || ctx.now)
      const days = Math.max(0, (Date.parse(paidOn) - Date.parse(dayValue(row.due))) / 86400000)
      const compensation = input.writtenDelay ? 0 : Math.floor(available * days * 0.0005)
      state(ctx, 'merchant-settlements', row, cents(row.frozen || 0) ? '部分已付' : '已划付', {
        paid: yuan(cents(row.paid || 0) + available), receipt: input.proof, paidOn,
        lateCompensation: yuan(cents(row.lateCompensation || 0) + compensation)
      })
    }},
    { label: '登记模拟到账回执', from: ['已划付'], fields: [proof('银行到账回执编号')], run: (row, input, ctx) => {
      state(ctx, 'merchant-settlements', row, '已到账', { receipt: input.proof })
    }},
    { label: '发票或银行异常挂起', from: ['待划付', '部分已付', '已划付'], fields: [
      choice('reason', '挂起原因', ['发票待齐', '银行或账号异常', '书面月结', '待对公复核']), proof()
    ], run: (row, input, ctx) => state(ctx, 'merchant-settlements', row, '异常挂起', { ...input, savedStatus: row.status }) },
    { label: '复核凭证并解除挂起', from: ['异常挂起'], fields: [proof()], run: (row, input, ctx) =>
      state(ctx, 'merchant-settlements', row, String(row.savedStatus || '待划付'), input) },
    { label: '登记退款红字或拒收', from: ['待划付', '已划付', '已到账'], fields: [
      currency('amount', '本次客户商品退款额'), flag('refused', '拒收整单'), proof('原退款流水和优惠分摊凭据')
    ], run: (row, input, ctx) => {
      const prior = cents(row.credit || 0)
      const paidItems = cents(row.itemPaid) - cents(row.refund || 0)
      const original = cents(row.net)
      const refundedItems = cents(row.refundedItems || 0) + cents(input.amount)
      ensure(cents(input.amount) > 0 && refundedItems <= paidItems, '累计退款不得超过原净实付商品额')
      if (input.refused) ensure(refundedItems === paidItems, '整单拒收须完整冲回原净实付')
      const total = Math.floor(original * refundedItems / paidItems)
      const amount = total - prior
      ctx.create('merchant-settlement-adjustments', { title: row.title + ' 红字冲回', billId: row.id,
        amount: yuan(amount), reason: input.refused ? '拒收' : '部分退款', proof: input.proof, status: '已记账' })
      state(ctx, 'merchant-settlements', row, total === original ? '已冲回' : row.status, { credit: yuan(total), refundedItems: yuan(refundedItems) })
    }}
  ]
}

const disputes: Resource = {
  slug: 'merchant-disputes', title: '对账异议和部分冻结', initial: '待复核', hideCreate: true, hideDelete: true, hideEdit: true,
  statuses: ['待复核', '已放行', '已扣减'],
  fields: [billRef(), currency('amount', '申诉金额', { table: true }), date('filed', '申诉日'), note('reason', '异议说明'),
    proof(), date('responseDue', '答复截止', { readonly: true }), note('decision', '复核结论与通知', { readonly: true, required: false })],
  seed: (i) => ({ title: '对账异议 ' + seq(i), billId: related('merchant-settlements', i), amount: 50,
    filed: mockDate(i), reason: '凭据和结算数量有差异', proof: 'ZY-HZ-' + seq(i), responseDue: workingAfter(mockDate(i), 3),
    status: i % 5 === 0 ? '待复核' : pick(['已放行', '已扣减'], i) }),
  actions: [{ label: '复核放行或扣减', from: ['待复核'], fields: [
    choice('outcome', '处理结果', ['放行', '扣减']), note('decision', '复核决定及通知依据'), proof()
  ], run: (row, input, ctx) => {
    const bill = record(ctx, 'merchant-settlements', row.billId, '原分账单')
    const amount = cents(row.amount)
    const frozen = cents(bill.frozen || 0) - amount
    ensure(frozen >= 0, '冻结金额与异议不一致，请核对原账')
    const deduct = input.outcome === '扣减'
    const deducted = cents(bill.deducted || 0) + (deduct ? amount : 0)
    const paid = cents(bill.paid || 0)
    const status = frozen ? paid ? '部分已付' : '争议冻结' : paid >= cents(bill.net) - deducted - cents(bill.credit || 0) ? '已划付' : '待划付'
    ctx.update('merchant-settlements', bill.id, { frozen: yuan(frozen), deducted: yuan(deducted), status })
    state(ctx, 'merchant-disputes', row, deduct ? '已扣减' : '已放行', input)
  }}]
}

const deposits: Resource = {
  slug: 'merchant-deposits', title: '质量保证金三路径', initial: '待审批', hideDelete: true, hideEdit: true,
  statuses: ['待审批', '扣留中', '已足额', '免缴有效', '撤销待补', '退出退还', '已结清', '驳回'],
  fields: [
    merchantRef(), choice('mode', '缴纳方式', DEPOSIT_TYPES, { table: true }), currency('balance', '实有余额', { readonly: true, table: true }),
    currency('frozen', '未结案件冻结额', { readonly: true }), date('starts', '书面有效日'), date('expires', '免缴截止', { required: false, table: true }),
    text('scope', '适用 SKU 或全部已审商品', { required: false }), proof('补充协议、银行回单或证明材料'),
    choice('guarantee', '增信方式', ['个人连带担保', '银行保函', '履约保险', '第三方担保'], { required: false }),
    currency('guaranteeAmount', '保函／保险或担保金额', { default: 0 }), flag('risk', '有首次高风险、处罚、失信或拒绝来源核验'),
    note('reason', '免缴理由和历史流水材料', { required: false }), date('due', '办理或补缴截止', { readonly: true })
  ],
  seed: (i) => ({ title: '质量保证金账户 ' + seq(i), merchantId: related('merchant-onboarding', i),
    mode: pick(DEPOSIT_TYPES, i), balance: i % 3 === 1 ? 19500 : i % 3 === 2 ? 20000 : 0, frozen: 0,
    starts: mockDate(i), expires: i % 3 === 0 ? monthDate(mockDate(i), 12) : '',
    scope: i % 3 === 0 ? '全部已审商品' : '', proof: 'BZJ-' + seq(i), guarantee: '个人连带担保',
    guaranteeAmount: i % 3 === 0 ? 20000 : 0, risk: false, reason: '历史流水复核确认', due: workingAfter(mockDate(i), 5),
    status: pick(['扣留中', '已足额', '免缴有效', '待审批'], i) }),
  validate(data, ctx, previous) {
    ensure(!ctx.rows('merchant-deposits').some((row) => row.id !== previous?.id && row.merchantId === data.merchantId &&
      !['已结清', '驳回'].includes(row.status)), '该商家已存在未结清质量保证金账户')
    dayValue(data.starts)
  },
  actions: [
    { label: '审批书面缴纳方式', from: ['待审批'], fields: [proof('书面审批及到账凭证')], run: (row, input, ctx) => {
      let balance = cents(row.balance || 0)
      let status = '扣留中'
      if (row.mode === '书面免缴') {
        ensure(!row.risk && !balance, '高风险、拒绝举证、失信或未结清已有保证金不可免缴')
        requiredText(row.scope, '免缴范围')
        requiredText(row.reason, '免缴理由')
        requiredText(row.guarantee, '担保方式')
        ensure(dayValue(row.expires) > dayValue(row.starts) && dayValue(row.expires) <= monthDate(row.starts, 12), '免缴不得超过十二个月')
        if (row.guarantee !== '个人连带担保') ensure(cents(row.guaranteeAmount) >= FULL_DEPOSIT, '增信覆盖不少于 20,000 元')
        status = '免缴有效'
      } else if (row.mode === '一次性缴纳') {
        if (balance < FULL_DEPOSIT) ctx.create('merchant-deposit-ledger', { title: row.title + ' 一次入账', depositId: row.id,
          operation: '一次缴纳', amount: yuan(FULL_DEPOSIT - balance), proof: input.proof, status: '已确认' })
        balance = FULL_DEPOSIT
        status = '已足额'
      }
      state(ctx, 'merchant-deposits', row, status, { ...input, balance: yuan(balance), due: workingAfter(row.createdAt, 5) })
    }},
    { label: '驳回并书面告知', from: ['待审批'], fields: [note('reason', '驳回依据'), proof()], run: (row, input, ctx) =>
      state(ctx, 'merchant-deposits', row, '驳回', { ...input, due: workingAfter(row.createdAt, 5) }) },
    { label: '撤销免缴或登记扣划', from: ['免缴有效', '扣留中', '已足额'], fields: [
      currency('amount', '本次从实有余额扣划额', { default: 0 }), note('reason', '召回、失信、逾期或投诉超限依据'), proof()
    ], run: (row, input, ctx) => {
      const balance = cents(row.balance || 0)
      const deduction = cents(input.amount)
      ensure(deduction <= balance - cents(row.frozen || 0), '扣划金额超出可用质量保证金')
      ctx.create('merchant-deposit-ledger', { title: row.title + ' 扣划或撤销', depositId: row.id,
        operation: deduction ? '案件扣划' : '撤销免缴', amount: -yuan(deduction), proof: input.proof, status: '已确认' })
      state(ctx, 'merchant-deposits', row, '撤销待补', { ...input, mode: row.mode === '书面免缴' ? '一次性缴纳' : row.mode,
        balance: yuan(balance - deduction), due: workingAfter(ctx.now, 10) })
    }},
    { label: '补足或核定逾期停售', from: ['撤销待补'], fields: [choice('decision', '处理', ['确认补足', '逾期暂停商品']), proof()], run: (row, input, ctx) => {
      if (input.decision === '逾期暂停商品') {
        ensure(dayValue(ctx.now) > dayValue(row.due), '补缴期限尚未届满')
        ctx.rows('merchant-skus').filter((sku) => sku.merchantId === row.merchantId && sku.status === '已上架')
          .forEach((sku) => ctx.update('merchant-skus', sku.id, { status: '已暂停' }))
        state(ctx, 'merchant-deposits', row, '撤销待补', input)
        return
      }
      const remainder = FULL_DEPOSIT - cents(row.balance || 0)
      ensure(remainder > 0, '当前无需补缴')
      ctx.create('merchant-deposit-ledger', { title: row.title + ' 补足', depositId: row.id,
        operation: '补缴', amount: yuan(remainder), proof: input.proof, status: '已确认' })
      state(ctx, 'merchant-deposits', row, '已足额', { ...input, balance: yuan(FULL_DEPOSIT) })
    }},
    { label: '退出后退还无争议余额', from: ['扣留中', '已足额', '免缴有效', '撤销待补', '退出退还'], fields: [
      currency('frozen', '未结案件保留金额', { default: 0 }), proof('终止证明及无息退还准备回执')
    ], run: (row, input, ctx) => {
      const merchant = record(ctx, 'merchant-onboarding', row.merchantId, '退出商家')
      ensure(['退出交接', '已退出'].includes(merchant.status), '商家须已进入退出或终止流程')
      const balance = cents(row.balance || 0)
      const frozen = cents(input.frozen)
      ensure(frozen <= balance, '保留争议金额不能超过余额')
      if (balance > frozen) ctx.create('merchant-deposit-ledger', { title: row.title + ' 退还', depositId: row.id,
        operation: '无息退还', amount: yuan(frozen - balance), proof: input.proof, status: '已确认' })
      state(ctx, 'merchant-deposits', row, frozen ? '退出退还' : '已结清', { ...input, balance: yuan(frozen), due: workingAfter(ctx.now, 3) })
    }}
  ]
}

const auditLedger: Resource = {
  slug: 'merchant-deposit-ledger', title: '保证金独立流水', report: true, hideCreate: true, hideEdit: true, hideDelete: true,
  statuses: ['已确认'], fields: [depositRef(), text('operation', '流水方式', { table: true }),
    currency('amount', '变动金额', { table: true }), text('source', '原业务流水号', { required: false }), proof()],
  seed: (i) => ({
    title: '质保金流水 ' + seq(i), depositId: related('merchant-deposits', i), operation: pick(['货款扣留', '一次缴纳', '无息退还'], i),
    amount: i % 3 === 0 ? -500 : i % 3 === 1 ? 500 : 20000, source: related('merchant-settlements', i), proof: 'BZ-HZ-' + seq(i), status: '已确认'
  })
}
const adjustments: Resource = {
  slug: 'merchant-settlement-adjustments', title: '退款冲回与财务凭证', report: true, hideCreate: true, hideEdit: true, hideDelete: true,
  statuses: ['已记账'], fields: [billRef(), currency('amount', '红字金额', { table: true }), text('reason', '冲回原因', { table: true }), proof()],
  seed: (i) => ({ title: '调整凭证 ' + seq(i), amount: 20 + i, billId: related('merchant-settlements', i), reason: pick(['部分退款', '拒收', '差额补账'], i), proof: 'TZZ-' + seq(i), status: '已记账' })
}

const recovery: Resource = {
  slug: 'merchant-recovery', title: '先赔、追偿及逾期', initial: '待通知', hideDelete: true, hideEdit: true,
  statuses: ['待通知', '待偿付', '争议待复核', '逾期追偿', '已结案'],
  fields: [
    merchantRef(), choice('kind', '适用事项', ['主合同普通售后', '补充协议普通追偿', '食品安全或紧急事件', '平台先赔']), currency('amount', '追偿金额', { table: true }),
    date('noticeOn', '实际送达或先赔日期'), text('paidAt', '先赔或紧急事件时点', { required: false }),
    note('reason', '责任、查验凭证与追偿顺序'), proof(), text('due', '偿付截止', { readonly: true, table: true }),
    currency('dailyPenalty', '每日逾期金额', { readonly: true }), currency('frozen', '争议暂停额', { readonly: true })
  ],
  seed: (i) => ({ title: '追偿计划 ' + seq(i), merchantId: related('merchant-onboarding', i),
    kind: pick(['主合同普通售后', '补充协议普通追偿', '平台先赔'], i), amount: 100 * i, noticeOn: mockDate(i),
    reason: '退运和赔付凭证复核', proof: 'ZC-' + seq(i), due: workingAfter(mockDate(i), (i % 3 === 1 ? 5 : 3)),
    dailyPenalty: (i * 5) / 100, frozen: 0, status: pick(['待通知', '待偿付', '逾期追偿'], i) }),
  actions: [
    { label: '书面送达并计算时限', from: ['待通知'], run: (row, _, ctx) => {
      const due = row.kind === '食品安全或紧急事件'
        ? new Date(Date.parse(firstSignature(row.paidAt).timestamp + ':00+08:00') + 86400000).toISOString()
        : workingAfter(row.noticeOn, row.kind === '主合同普通售后' ? 5 : 3)
      const dailyPenalty = Math.floor(cents(row.amount) * 0.0005) / 100
      state(ctx, 'merchant-recovery', row, '待偿付', { due, dailyPenalty })
    }},
    { label: '受理部分申诉', from: ['待偿付', '逾期追偿'], fields: [currency('amount', '争议金额'), date('filed', '申诉日'), proof()], run: (row, input, ctx) => {
      const filed = dayValue(input.filed)
      ensure(filed >= dayValue(row.noticeOn) && filed <= workingAfter(row.noticeOn, 3), '申诉须在送达后三个工作日内')
      ensure(cents(input.amount) > 0 && cents(input.amount) <= cents(row.amount), '暂停额超出未偿付金额')
      state(ctx, 'merchant-recovery', row, '争议待复核', { frozen: input.amount, filed, responseDue: workingAfter(filed, 3), appealProof: input.proof })
    }},
    { label: '答复申诉并恢复追偿', from: ['争议待复核'], fields: [proof('书面答复及送达')], run: (row, input, ctx) =>
      state(ctx, 'merchant-recovery', row, '待偿付', { ...input, frozen: 0 }) },
    { label: '登记逾期升级', from: ['待偿付'], fields: [proof('逾期、暂停、后续扣款或先赔依据')], run: (row, input, ctx) => {
      ensure(dayValue(ctx.now) > dayValue(row.due), '偿付时限尚未届满')
      state(ctx, 'merchant-recovery', row, '逾期追偿', { ...input, escalate: dayValue(ctx.now) > workingAfter(row.due, 5) })
    }},
    { label: '核对付款和结案', from: ['待偿付', '逾期追偿'], fields: [proof('实际付款及财务结案依据')], run: (row, input, ctx) => {
      state(ctx, 'merchant-recovery', row, '已结案', input)
    }}
  ]
}

const payeeAccounts: Resource = {
  slug: 'merchant-payees', title: '对公账户与票账款', initial: '待复核', hideEdit: true, hideDelete: true,
  statuses: ['待复核', '已核验', '已停用'],
  fields: [
    merchantRef(), text('holder', '对公户名', { table: true }), text('accountTail', '账号尾号', { table: true }),
    text('invoice', '发票抬头、税号及规格'), proof('对公证明、盖章申请与授权档案'),
    text('verified', '复核者', { readonly: true })
  ],
  seed: (i) => ({ title: '对公账户 ' + seq(i), merchantId: related('merchant-onboarding', i), holder: merchantName(i),
    accountTail: seq(7000 + i), invoice: '税号及 SKU ' + seq(i), proof: 'KP-' + seq(i), status: pick(['待复核', '已核验', '已停用'], i) }),
  actions: [
    { label: '核对主体和发票', from: ['待复核'], fields: [proof('对公主体、交易与发票比对凭证')], run: (row, input, ctx) => {
      const merchant = record(ctx, 'merchant-onboarding', row.merchantId, '签约商家')
      ensure(String(row.holder).trim() === merchant.title, '对公户名须与签约主体一致')
      ensure(/^\d{4}$/.test(String(row.accountTail)), '请填写四位账户尾号')
      state(ctx, 'merchant-payees', row, '已核验', { ...input, verified: ctx.actor })
    }},
    { label: '停用并保留历史凭证', from: ['已核验'], fields: [proof('账户变更、撤权或异常凭证')], run: (row, input, ctx) =>
      state(ctx, 'merchant-payees', row, '已停用', input) }
  ]
}

const withdrawals: Resource = {
  slug: 'merchant-withdrawals', title: '集中提现、撤销与回执', initial: '待审核', hideEdit: true, hideDelete: true,
  statuses: ['待审核', '待模拟支付', '已到账', '已撤销', '异常挂起'],
  fields: [
    merchantRef(), ref('accountId', '收款账户', 'merchant-payees'), currency('amount', '提现金额', { table: true }),
    choice('cycle', '归集周期', ['按周', '按月'], { table: true }), note('reason', '书面约定及关联逐单分账范围'),
    proof('收款、额度或票据依据'), text('receipt', '模拟划付与到账凭证', { readonly: true, required: false })
  ],
  seed: (i) => ({ title: '集中提现 ' + seq(i), merchantId: related('merchant-onboarding', i),
    accountId: related('merchant-payees', i), amount: 100 + i, cycle: pick(['按周', '按月'], i),
    reason: '按逐单原始分账保存归集记录', proof: 'TX-' + seq(i), status: pick(['待审核', '待模拟支付', '已到账', '已撤销', '异常挂起'], i) }),
  validate(data, ctx, previous) {
    const account = record(ctx, 'merchant-payees', data.accountId, '收款账户')
    ensure(account.merchantId === data.merchantId && account.status === '已核验', '须使用本商家已核验对公账户')
    const available = ctx.rows('merchant-settlements').filter((bill) => bill.merchantId === data.merchantId &&
      ['待划付', '争议冻结', '部分已付'].includes(bill.status))
      .reduce((sum, bill) => sum + Math.max(0, cents(bill.net) - cents(bill.paid || 0) - cents(bill.frozen || 0) - cents(bill.deducted || 0) - cents(bill.credit || 0)), 0)
    const reserved = ctx.rows('merchant-withdrawals').filter((other) => other.id !== previous?.id && other.merchantId === data.merchantId &&
      ['待审核', '待模拟支付', '异常挂起'].includes(other.status)).reduce((sum, other) => sum + cents(other.amount), 0)
    const amount = cents(data.amount)
    ensure(amount > 0 && amount <= available - reserved, '申请超出未冻结可提现余额')
  },
  actions: [
    { label: '会计审核和保留提现额度', from: ['待审核'], fields: [proof('核对账户及票账款凭证')], run: (row, input, ctx) => {
      withdrawals.validate?.(row, ctx, row)
      state(ctx, 'merchant-withdrawals', row, '待模拟支付', input)
    }},
    { label: '出纳登记模拟归集到账', from: ['待模拟支付'], fields: [proof('模拟付款回执和银行到账证明')], run: (row, input, ctx) => {
      withdrawals.validate?.(row, ctx, row)
      let remaining = cents(row.amount)
      for (const bill of ctx.rows('merchant-settlements')) {
        if (!remaining) break
        if (bill.merchantId !== row.merchantId || !['待划付', '争议冻结', '部分已付'].includes(bill.status)) continue
        const already = cents(bill.paid || 0)
        const frozen = cents(bill.frozen || 0)
        const available = Math.max(0, cents(bill.net) - already - frozen - cents(bill.deducted || 0) - cents(bill.credit || 0))
        const paid = Math.min(remaining, available)
        if (!paid) continue
        remaining -= paid
        ctx.update('merchant-settlements', bill.id, { paid: yuan(already + paid), receipt: input.proof,
          status: frozen || paid < available ? '部分已付' : '已到账' })
      }
      ensure(remaining === 0, '提现和逐单分账金额不一致')
      state(ctx, 'merchant-withdrawals', row, '已到账', { receipt: input.proof })
    }},
    { label: '挂起核对银行异常', from: ['待模拟支付'], fields: [proof('异常回执')], run: (row, input, ctx) =>
      state(ctx, 'merchant-withdrawals', row, '异常挂起', input) },
    { label: '复核后重新提交', from: ['异常挂起'], fields: [proof('异常解除证明')], run: (row, input, ctx) =>
      state(ctx, 'merchant-withdrawals', row, '待模拟支付', input) },
    { label: '撤销未出款申请', from: ['待审核', '待模拟支付', '异常挂起'], fields: [proof('撤销依据')], run: (row, input, ctx) =>
      state(ctx, 'merchant-withdrawals', row, '已撤销', input) }
  ]
}

export const financeResources = [signatures, settlements, deposits, auditLedger, disputes, recovery, adjustments, payeeAccounts, withdrawals]
