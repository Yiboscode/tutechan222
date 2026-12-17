import { pick } from '../model.ts'
import type { Context, Resource, Row, Values } from '../model.ts'
import {
  amount, city, cityField, dated, department, departmentField, employee, field, integer, money, move,
  noteText, notes, notify, nowDay, numbered, recordId, relation, required, roundMoney, select, value,
} from './office-kit.ts'

const budgetKinds = ['办公费用', '差旅费用', '采购支出', '培训支出', '物流费用', '营销支出'] as const
const paymentTypes = ['采购', '报销', '工资', '提成', '奖金', '备用金', '其他'] as const
const accountNames = ['基本账户', '运营结算账户', '城市结算账户', '备用金账户'] as const

export const availableBudget = (row: Values) => roundMoney(Number(row.limit || 0) - Number(row.used || 0) - Number(row.reserve || 0))

const budgets: Resource = {
  slug: 'fin-budgets', title: '预算台账', statuses: ['草稿', '待审核', '执行中', '已暂停', '已结案'], initial: '草稿',
  description: '审批提交时占用额度，驳回或撤回时释放。预算不足须先审批追加。',
  fields: [departmentField, cityField, select('kind', '预算科目', budgetKinds), required('period', '预算期间'),
    money('limit', '批准额度'), money('used', '已使用', true), money('reserve', '已占用', true), notes('purpose', '预算说明', true)],
  seed(i) {
    const kind = pick(budgetKinds, i)
    const status = pick(['执行中', '执行中', '待审核', '草稿', '已暂停', '已结案'], i)
    return { title: `${department(i)}${kind} ${numbered('BDG', i)}`, department: department(i), city: city(i), kind, period: dated(i).slice(0, 7),
      limit: 60_000 + i * 1800, reserve: status === '执行中' ? i * 60 : 0, used: status === '草稿' ? 0 : 7200 + i * 390, status,
      purpose: '用于对应期间的已批准采购及日常运营支出。' }
  },
  validate(v) {
    amount(v.limit, '预算额度', false)
    if (availableBudget(v) < 0) throw new Error('预算额度不得低于已使用和已占用合计')
  },
  actions: [move('fin-budgets', '提交预算', ['草稿'], '待审核'), move('fin-budgets', '批准执行', ['待审核', '已暂停'], '执行中'),
    { label: '提交额度追加', from: ['执行中'], fields: [money('increase', '追加金额'), notes('reason', '追加理由', true)], run(row, input, ctx) {
      const increase = amount(input.increase, '追加金额', false)
      if (ctx.rows('fin-budget-adjustments').some((item) => item.budget === row.id && item.status === '待审批')) throw new Error('该预算已有待审批的追加申请')
      ctx.create('fin-budget-adjustments', { title: `${row.title}额度追加`, budget: row.id, increase, original: row.limit, reason: noteText(input.reason, '追加理由'), status: '待审批' })
    } },
    move('fin-budgets', '暂停支出', ['执行中'], '已暂停'),
    move('fin-budgets', '结案', ['执行中', '已暂停'], '已结案', [], (row) => {
      if (Number(row.reserve || 0) > 0) throw new Error('仍有未释放的预算占用')
    })],
}

const budgetAdjustments: Resource = {
  slug: 'fin-budget-adjustments', title: '超额预算审批', statuses: ['待审批', '已追加', '已驳回'], initial: '待审批',
  fields: [relation('budget', '预算项目', 'fin-budgets'), money('original', '申请时额度', true), money('increase', '追加金额'),
    money('approvedLimit', '审批后额度', true), notes('reason', '超额原因', true), notes('review', '审批意见')],
  seed: (i) => ({ title: `${department(i)}预算调整 ${numbered('BDC', i)}`, budget: recordId('fin-budgets', i), increase: 1200 + i * 130, original: 60_000 + i * 1800,
    status: pick(['待审批', '已追加', '已驳回'], i), approvedLimit: i % 3 === 2 ? 61_200 + i * 1930 : 0, reason: '增加本月合规支出额度，附本期事项说明。' }),
  actions: [move('fin-budget-adjustments', '通过并增加额度', ['待审批'], '已追加', [notes('review', '审批意见')], (row, input, ctx) => {
    const budget = ctx.find('fin-budgets', value(row.budget))
    if (!budget || budget.status !== '执行中') throw new Error('关联预算当前无法调整')
    const approvedLimit = roundMoney(Number(budget.limit) + amount(row.increase, '追加金额', false))
    ctx.update('fin-budgets', budget.id, { limit: approvedLimit })
    return { approvedLimit, review: value(input.review), approvedAt: ctx.now }
  }), move('fin-budget-adjustments', '驳回追加', ['待审批'], '已驳回', [notes('review', '驳回意见', true)], (_row, input) => ({ review: noteText(input.review, '驳回意见') }))],
}

const unsettled = ['待结算', '部分结清']
const transactionStatuses = ['草稿', '待审核', '待执行', '已登记', '已取消'] as const

function dispatchPayment(ctx: Context, title: string, variables: Values) {
  return ctx.create('fin-payments', { title, status: '草稿', ...variables })
}

function openBalance(row: Values) {
  return roundMoney(Number(row.amount) - Number(row.settled || 0))
}

function completeBalance(slug: string, row: Row, delta: number, ctx: Context) {
  if (!unsettled.includes(row.status) || delta > openBalance(row) + 0.001) throw new Error('本次登记金额超过未结金额，或往来单已结清')
  const settled = roundMoney(Number(row.settled || 0) + delta)
  ctx.update(slug, row.id, { settled, status: roundMoney(Number(row.amount) - settled) === 0 ? '已结清' : '部分结清' })
}

function balances(incoming: boolean): Resource {
  const slug = incoming ? 'fin-receivables' : 'fin-payables'
  const title = incoming ? '应收账款' : '应付账款'
  const statuses = ['待结算', '部分结清', '已结清', '已冲销'] as const
  return {
    slug, title, statuses, initial: '待结算',
    fields: [required('counterparty', incoming ? '客户' : '供应商'), departmentField, cityField, required('source', '原单编号'),
      money('amount', '往来金额'), money('settled', '已结金额', true), required('due', '到期日期', 'date'), notes('memo', '说明')],
    seed(i) {
      const amount = 1300 + i * 279
      const status = pick(statuses, i)
      const settled = status === '已结清' ? amount : status === '部分结清' ? roundMoney(amount / 2) : 0
      return { title: `${title} ${numbered(incoming ? 'AR' : 'AP', i)}`, counterparty: `${city(i)}${incoming ? '客户' : '供货方'} ${1 + i % 18}`, department: department(i),
        city: city(i), source: numbered(incoming ? 'SO' : 'PO', i), amount, settled, due: dated(i, 30), status,
        createdAt: `${dated(i)}T09:00:00+08:00`, memo: '与原业务单及对账结果关联。' }
    },
    actions: [
      { label: incoming ? '生成收款单' : '生成付款单', from: unsettled, fields: [money('amount', incoming ? '本次拟收金额' : '本次拟付金额')], run(row, input, ctx) {
        const next = amount(input.amount, '本次金额', false)
        const settlementSlug = incoming ? 'fin-receipts' : 'fin-payments'
        const drafts = ctx.rows(settlementSlug).filter((item) => item.balance === row.id && ['草稿', '待审核', '待执行'].includes(item.status))
        const pending = drafts.reduce((sum, item) => sum + Number(item.amount || 0), 0)
        if (pending + next > openBalance(row) + 0.001) throw new Error('未完成单据与本次金额合计不能超过未结金额')
        ctx.create(settlementSlug, { title: `${row.title}${incoming ? '收款单' : '付款单'}`, balance: row.id, source: row.source, amount: next, department: row.department,
          [incoming ? 'payer' : 'payee']: row.counterparty, paymentType: '采购', status: '草稿' })
      } },
      move(slug, '冲销未结账款', ['待结算'], '已冲销', [notes('memo', '冲销依据', true)], (row, input, ctx) => {
        const settlementSlug = incoming ? 'fin-receipts' : 'fin-payments'
        if (ctx.rows(settlementSlug).some((item) => item.balance === row.id && item.status !== '已取消')) throw new Error('请先撤销关联收付款单再冲销')
        return { memo: noteText(input.memo, '冲销依据') }
      }),
    ],
  }
}

const receivables = balances(true)
const payables = balances(false)

const invoices: Resource = {
  slug: 'fin-invoices', title: '发票登记与校验', statuses: ['草稿', '待校验', '已校验', '待更正', '已作废'], initial: '草稿',
  description: '核对发票号码、附件和价税合计，保留重复登记与差额校验结果。',
  fields: [select('direction', '发票方向', ['销项', '进项']), required('serial', '发票号码'), required('issuer', '开票方'),
    required('day', '开票日期', 'date'), money('net', '未税金额'), money('tax', '税额'), money('total', '价税合计'),
    required('source', '关联单号'), required('file', '发票附件'), notes('review', '校验说明')],
  seed(i) {
    const net = 700 + i * 880
    const tax = roundMoney(net * 0.06)
    return { title: `业务发票 ${numbered('FP', i)}`, direction: pick(['进项', '销项'], i), serial: `F202612${String(i).padStart(9, '0')}`, issuer: `${city(i)}合作单位`, day: dated(i), net,
      tax, total: roundMoney(net + tax), status: pick(['草稿', '待校验', '已校验', '待更正', '已作废'], i), source: numbered('INVREF', i), file: `${numbered('FP', i)}.pdf` }
  },
  actions: [move('fin-invoices', '送校验', ['草稿', '待更正'], '待校验'),
    { label: '执行票面校验', from: ['待校验'], run(row, _input, ctx) {
      const duplicate = ctx.rows('fin-invoices').some((other) => other.id !== row.id && other.serial === row.serial && other.status !== '已作废')
      const total = roundMoney(amount(row.net, '未税金额') + amount(row.tax, '税额'))
      const review = duplicate ? '该发票号码已经登记' : total !== roundMoney(amount(row.total, '价税合计')) ? `价税合计应为 ${total.toFixed(2)} 元` : '号码与价税合计核对通过'
      const status = duplicate || total !== roundMoney(Number(row.total)) ? '待更正' : '已校验'
      ctx.update('fin-invoices', row.id, { status, review, reviewedAt: ctx.now })
    } },
    move('fin-invoices', '记录发票作废', ['已校验', '待更正'], '已作废', [notes('review', '作废凭证与说明', true)], (_row, input) => ({ review: noteText(input.review, '作废凭证与说明') }))],
}

function createVoucher(ctx: Context, row: Row, incoming: boolean, funds: number, proof: string) {
  if (ctx.rows('fin-vouchers').some((entry) => entry.source === row.id)) throw new Error('该资金单据已经生成凭证')
  ctx.create('fin-vouchers', { title: `${row.title}凭证`, status: '草稿', source: row.id, period: ctx.now.slice(0, 7), debit: funds,
    debitAccount: incoming ? '银行存款' : row.loan ? '其他应收款' : '应付账款', credit: funds,
    creditAccount: incoming ? row.loan ? '其他应收款' : '应收账款' : '银行存款', proof, preparedBy: ctx.actor })
}

function transactions(incoming: boolean): Resource {
  const slug = incoming ? 'fin-receipts' : 'fin-payments'
  const title = incoming ? '收款登记' : '付款申请与执行'
  const ledgerSlug = incoming ? 'fin-receivables' : 'fin-payables'
  return {
    slug, title, statuses: transactionStatuses, initial: '草稿',
    description: '会计审核后由出纳登记执行结果。回单编号、金额和入账凭证均可追溯。',
    fields: [required(incoming ? 'payer' : 'payee', incoming ? '付款方' : '收款方'), departmentField, money('amount', '本次金额'),
      ...(incoming ? [] : [select('paymentType', '付款用途', paymentTypes)]),
      select('account', '收付账户', accountNames, false), relation('balance', incoming ? '关联应收' : '关联应付', ledgerSlug, false),
      relation('loan', '关联借款', 'fin-loans', false), field('source', '来源单据'), field('proof', '往来回单编号', 'text', { readonly: true }),
      field('recordedAt', '入账日期', 'date', { readonly: true }), notes('memo', '审核说明')],
    seed(i) {
      const status = pick(transactionStatuses, i)
      return { title: `${incoming ? '客户收款' : '供应与经营付款'} ${numbered(incoming ? 'RCV' : 'PY', i)}`, status, amount: 800 + i * 175, department: department(i),
        [incoming ? 'payer' : 'payee']: `${city(i)}${incoming ? '客户' : '收款方'} ${1 + i % 19}`, paymentType: pick(paymentTypes, i), account: pick(accountNames, i),
        source: numbered(incoming ? 'AR' : 'AP', i), proof: status === '已登记' ? numbered('BANK', i) : '', recordedAt: status === '已登记' ? dated(i) : '' }
    },
    validate(v) {
      amount(v.amount, '本次金额', false)
      if (v.balance && v.loan) throw new Error('同一单据只能关联往来账款或借款之一')
    },
    actions: [move(slug, '送会计审核', ['草稿'], '待审核'), move(slug, '会计审核通过', ['待审核'], '待执行', [notes('memo', '审核意见')], (_row, input) => ({ memo: value(input.memo) })),
      move(slug, incoming ? '登记收款回单' : '登记付款回单', ['待执行'], '已登记', [select('account', '实际收付账户', accountNames), required('proof', '回单编号'), required('recordedAt', '实际入账日', 'date')], (row, input, ctx) => {
        const proof = noteText(input.proof, '回单编号')
        if ([...ctx.rows('fin-payments'), ...ctx.rows('fin-receipts')].some((record) => record.id !== row.id && record.proof === proof && record.status === '已登记')) throw new Error('该回单已登记')
        const funds = amount(row.amount, '本次金额', false)
        if (row.balance) {
          const ledger = ctx.find(ledgerSlug, value(row.balance))
          if (!ledger) throw new Error('关联往来账款不存在')
          completeBalance(ledgerSlug, ledger, funds, ctx)
        }
        if (row.loan) {
          const loan = ctx.find('fin-loans', value(row.loan))
          if (!loan) throw new Error('关联借款不存在')
          if (incoming) {
            const returned = roundMoney(Number(loan.returned || 0) + funds)
            if (!['借款中', '部分已还'].includes(loan.status) || returned > Number(loan.amount) + 0.001) throw new Error('还款超过借款余额')
            ctx.update('fin-loans', loan.id, { returned, status: returned >= Number(loan.amount) ? '已结清' : '部分已还' })
          } else {
            if (loan.status !== '待拨款' || Number(loan.amount) !== funds) throw new Error('借款状态或金额与拨款单不符')
            ctx.update('fin-loans', loan.id, { status: '借款中', disbursedAt: input.recordedAt })
          }
        }
        createVoucher(ctx, row, incoming, funds, proof)
        return { account: input.account, proof, recordedAt: input.recordedAt, cashier: ctx.actor }
      }), move(slug, '退回草稿', ['待审核'], '草稿', [notes('memo', '退回原因', true)], (_row, input) => ({ memo: noteText(input.memo, '退回原因') })),
      move(slug, '取消单据', ['草稿', '待审核', '待执行'], '已取消')],
  }
}

const pay = transactions(false)
const receipts = transactions(true)

const loans: Resource = {
  slug: 'fin-loans', title: '借款与还款', statuses: ['草稿', '待审核', '待拨款', '借款中', '部分已还', '已结清'], initial: '草稿',
  fields: [required('borrower', '借款人'), departmentField, money('amount', '借款金额'), money('returned', '已还金额', true), required('due', '预计归还日', 'date'),
    notes('purpose', '借款用途', true), field('disbursedAt', '实际拨款日期', 'date', { readonly: true })],
  seed(i) {
    const status = pick(['草稿', '待审核', '待拨款', '借款中', '部分已还', '已结清'], i)
    const amount = 2000 + i * 100
    return { title: `${employee(i)}备用金 ${numbered('LOAN', i)}`, borrower: employee(i), department: department(i), amount, returned: status === '已结清' ? amount : status === '部分已还' ? amount / 2 : 0,
      due: dated(i, 45), purpose: '差旅垫付及城市业务日常周转。', status }
  },
  actions: [move('fin-loans', '提交借款', ['草稿'], '待审核'), move('fin-loans', '审核并生成拨款单', ['待审核'], '待拨款', [], (row, _input, ctx) => {
    const funds = amount(row.amount, '借款金额', false)
    dispatchPayment(ctx, `${row.title}拨款`, { loan: row.id, source: row.id, amount: funds, department: row.department, payee: row.borrower, paymentType: '备用金' })
  }),
  { label: '发起还款登记', from: ['借款中', '部分已还'], fields: [money('amount', '拟还款金额')], run(row, input, ctx) {
    const funds = amount(input.amount, '还款金额', false)
    const pending = ctx.rows('fin-receipts').filter((entry) => entry.loan === row.id && ['草稿', '待审核', '待执行'].includes(entry.status)).reduce((sum, entry) => sum + Number(entry.amount), 0)
    if (funds + pending > roundMoney(Number(row.amount) - Number(row.returned || 0)) + 0.001) throw new Error('待处理与本次还款之和超过未还金额')
    ctx.create('fin-receipts', { title: `${row.title}还款`, loan: row.id, source: row.id, amount: funds, payer: row.borrower, department: row.department, status: '草稿' })
  } }],
}

const reconciliations: Resource = {
  slug: 'fin-supplier-reconciliation', title: '供应商对账', statuses: ['待对账', '有差异', '已确认', '已转应付'], initial: '待对账',
  fields: [required('supplier', '供应商'), departmentField, cityField, required('period', '对账月份'), required('source', '供应商账单编号'), money('book', '内部入账'),
    money('statement', '供应商账单'), field('difference', '双方差额（元）', 'number', { readonly: true }), notes('review', '差异说明')],
  seed(i) {
    const book = 25_000 + i * 2880
    const status = pick(['待对账', '有差异', '已确认', '已转应付'], i)
    const difference = status === '有差异' ? 120 + i * 3 : 0
    return { title: `${city(i)}供货单位 ${1 + i % 25}月度对账`, supplier: `${city(i)}供货单位 ${1 + i % 25}`, department: department(i), city: city(i), period: dated(i).slice(0, 7),
      source: numbered('REC', i), book, statement: book + difference, difference, status }
  },
  actions: [
    { label: '核对双方金额', from: ['待对账', '有差异'], run(row, _input, ctx) {
      const difference = roundMoney(amount(row.statement, '供应商账单') - amount(row.book, '内部入账'))
      ctx.update('fin-supplier-reconciliation', row.id, { difference, status: difference === 0 ? '已确认' : '有差异' })
    } },
    move('fin-supplier-reconciliation', '登记差异处理', ['有差异'], '待对账', [money('statement', '确认后的供应商账单'), notes('review', '差异证据和双方结论', true)], (_row, input) => ({ statement: amount(input.statement), review: noteText(input.review, '差异处理说明') })),
    move('fin-supplier-reconciliation', '转为应付账款', ['已确认'], '已转应付', [required('due', '应付到期日', 'date')], (row, input, ctx) => {
      if (ctx.rows('fin-payables').some((ledger) => ledger.source === row.id && ledger.status !== '已冲销')) throw new Error('该对账记录已有应付单')
      const ledger = ctx.create('fin-payables', { title: `${row.title}应付`, counterparty: row.supplier, department: row.department, city: row.city, source: row.id,
        amount: amount(row.book, '应付金额', false), settled: 0, due: input.due, status: '待结算' })
      return { payable: ledger.id }
    })],
}

const vouchers: Resource = {
  slug: 'fin-vouchers', title: '会计凭证', statuses: ['草稿', '待复核', '已过账', '已作废'], initial: '草稿',
  fields: [required('period', '会计期间'), required('source', '来源单据'), required('debitAccount', '借方科目'), money('debit', '借方金额'),
    required('creditAccount', '贷方科目'), money('credit', '贷方金额'), required('proof', '凭证或回单编号'), required('preparedBy', '制单人'), field('postedAt', '过账时间', 'datetime', { readonly: true }), notes('memo', '凭证说明')],
  seed: (i) => ({ title: `记账凭证 ${numbered('VOU', i)}`, period: dated(i).slice(0, 7), source: numbered('LEDGER', i), debitAccount: pick(['银行存款', '应付账款', '库存商品'], i), creditAccount: pick(['应收账款', '银行存款', '应付账款'], i),
    debit: 3200 + i * 210, credit: 3200 + i * 210, proof: numbered('PROOF', i), preparedBy: employee(i), status: pick(['草稿', '待复核', '已过账', '已作废'], i) }),
  actions: [move('fin-vouchers', '检查平衡并送审', ['草稿'], '待复核', [], (row) => checkVoucher(row)),
    move('fin-vouchers', '复核过账', ['待复核'], '已过账', [], (row, _input, ctx) => {
      checkVoucher(row)
      return { postedAt: ctx.now }
    }), move('fin-vouchers', '退回修改', ['待复核'], '草稿', [notes('memo', '复核意见', true)], (_row, input) => ({ memo: noteText(input.memo, '复核意见') })),
    move('fin-vouchers', '作废草稿', ['草稿'], '已作废')],
}

function checkVoucher(row: Values) {
  if (value(row.debitAccount) === value(row.creditAccount)) throw new Error('借、贷方科目不能相同')
  if (roundMoney(amount(row.debit, '借方金额', false)) !== roundMoney(amount(row.credit, '贷方金额', false))) throw new Error('借方与贷方金额不平衡')
}

const reports: Resource = {
  slug: 'fin-reports', title: '财务报表', statuses: ['待核算', '已生成', '已归档'], initial: '待核算', report: true,
  description: '按会计期间汇总已过账凭证、收付款净额及未结余额。可从列表导出结果。',
  fields: [required('period', '会计期间'), select('kind', '报表口径', ['科目余额', '收支汇总', '往来款汇总']),
    integer('count', '已过账张数'), money('debit', '借方合计', true), money('credit', '贷方合计', true),
    money('receivable', '未收金额', true), money('payable', '未付金额', true), field('cash', '收付款净额（元）', 'number', { readonly: true }), field('generatedAt', '生成时间', 'datetime', { readonly: true })],
  seed: (i) => ({ title: `${dated(i).slice(0, 7)}${pick(['科目余额', '收支汇总', '往来款汇总'], i)} ${i}`, period: dated(i).slice(0, 7), kind: pick(['科目余额', '收支汇总', '往来款汇总'], i),
    count: i % 12 + 3, debit: 62_000 + i * 2650, credit: 62_000 + i * 2650, receivable: i * 1200, payable: i * 760, cash: i * 800, status: pick(['待核算', '已生成', '已归档'], i) }),
  actions: [move('fin-reports', '汇总已过账数据', ['待核算', '已生成'], '已生成', [], (row, _input, ctx) => {
    const period = value(row.period)
    const posted = ctx.rows('fin-vouchers').filter((item) => item.period === period && item.status === '已过账')
    const sum = (collection: Row[], key: string) => collection.reduce((total, item) => total + Number(item[key] || 0), 0)
    const paid = (slug: string) => sum(ctx.rows(slug).filter((item) => item.status === '已登记' && value(item.recordedAt).startsWith(period)), 'amount')
    const balance = (slug: string) => ctx.rows(slug).filter((item) => unsettled.includes(item.status) && item.createdAt.startsWith(period)).reduce((total, item) => total + openBalance(item), 0)
    return { count: posted.length, debit: roundMoney(sum(posted, 'debit')), credit: roundMoney(sum(posted, 'credit')),
      receivable: roundMoney(balance('fin-receivables')), payable: roundMoney(balance('fin-payables')), cash: roundMoney(paid('fin-receipts') - paid('fin-payments')), generatedAt: ctx.now }
  }), move('fin-reports', '归档财务报表', ['已生成'], '已归档')],
}

export const financeResources = [budgets, budgetAdjustments, receivables, payables, invoices, pay, receipts, loans, reconciliations, vouchers, reports]
