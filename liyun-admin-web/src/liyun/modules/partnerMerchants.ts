import { cities, mockDate, pick, productNames, staffNames } from '../model.ts'
import type { Context, Resource, Row, Values } from '../model.ts'
import { choice, currency, date, flag, note, number, proof, record, ref, related, seq, text } from './partnerFields.ts'
import { calendarAfter, cents, dayValue, ensure, monthDate, qualityAssessment, requiredText, whole, workingAfter } from './partnerRules.ts'

export const MODES = ['进货价供货', '平台服务'] as const
const CATEGORIES = ['食品及土特产', '生产食品', '生鲜禽蛋', '桶装及瓶装水', '酒类', '茶叶', '化妆及日化', '保健食品', '进口商品', '二类医疗器械', '出版物', '活体及宠物用品', '其他特殊品类']
export const merchantName = (i: number) => pick(cities, i).replace(/[市州]$/, '') + '澧源供销' + seq(i)
export const merchantRef = () => ref('merchantId', '商家档案', 'merchant-onboarding')
export const skuRef = () => ref('skuId', '合同价目', 'merchant-skus')
const contractRef = () => ref('contractId', '主合同', 'merchant-contracts')
const result = (ctx: Context, slug: string, row: Row, status: string, input: Values = {}) =>
  ctx.update(slug, row.id, { ...input, status, reviewedBy: ctx.actor, reviewedAt: ctx.now })

const merchantCode = (code: unknown) => requiredText(code, '信用代码').replace(/\s+/g, '').toUpperCase()
const materialKeys = ['title', 'city', 'creditCode', 'bank', 'representative', 'office', 'category', 'invoice', 'proof']
const materialEntry = (row: Values, ctx: Context, step: string) =>
  [row.materialHistory, [ctx.now, ctx.actor, step, row.creditCode, row.bank, row.proof, row.submissionProof,
    row.initialProof, row.financeProof, row.correction].filter(Boolean).join(' · ')].filter(Boolean).join('\n')

function checkMerchant(code: unknown, ctx: Context, id?: string) {
  const normalized = merchantCode(code)
  ensure(!ctx.rows('merchant-onboarding').some(r =>
    r.id !== id && r.status !== '已退出' && merchantCode(r.creditCode) === normalized),
    '该信用代码已有入驻档案，请在原档案上补件或更新资料')
  return normalized
}

const onboarding: Resource = {
  slug: 'merchant-onboarding', title: '商家入驻与退出',
  description: '资料提交、三工作日初审、品控与财务复核、签约开通和退出交接。',
  statuses: ['草稿', '待初审', '待补件', '待品控', '待财务', '待签约', '已开通', '退出交接', '已退出'],
  initial: '草稿', hideDelete: true,
  fields: [
    choice('city', '签约城市', cities, { table: true }), text('creditCode', '统一社会信用代码', { table: true }),
    text('representative', '法人或授权经办人'), text('office', '主体住所'), text('contact', '联系人及电话'),
    text('deliveryAddress', '合同送达地址'), choice('category', '主营品类', CATEGORIES),
    text('warehouse', '仓库地址及日发货能力'), text('supportContact', '售后联系人'),
    text('invoice', '发票抬头和税号', { required: false }), text('bank', '经核对的对公账户尾号'),
    proof('承诺书、授权书及资质附件编号'),
    text('submissionProof', '最近提交凭证', { readonly: true }),
    text('initialProof', '初审核对凭证', { readonly: true }),
    text('financeProof', '财务核对凭证', { readonly: true }),
    note('materialHistory', '历次材料与复核记录', { readonly: true }),
    text('reviewDue', '初审截止', { readonly: true }),
    note('correction', '补件记录', { required: false, readonly: true }), text('exitDue', '尾账及交接截止', { readonly: true })
  ],
  seed: (i) => ({
    title: merchantName(i), city: pick(cities, i), creditCode: '91430000SIMU' + seq(i) + 'AX',
    representative: pick(staffNames, i), office: '经开区供应链园 ' + i + ' 号', contact: '联络编号 ' + i,
    deliveryAddress: '园区收发室 ' + i, category: pick(CATEGORIES, i), warehouse: '一号仓／日发 ' + (80 + i) + ' 单',
    supportContact: pick(staffNames, i + 5), invoice: '对公票据 ' + seq(i), bank: seq(7000 + i),
    proof: 'RZ-FJ-' + seq(i), reviewDue: workingAfter(mockDate(i), 3),
    status: pick(['已开通', '待初审', '待品控', '待财务', '待签约', '待补件'], i)
  }),
  validate(values, ctx, previous) {
    ensure(!previous || !['退出交接', '已退出'].includes(previous.status), '已开始退出，不能继续修改入驻资料')
    values.creditCode = checkMerchant(values.creditCode, ctx, previous?.id)
    values.status = previous?.status ?? '草稿'
    if (!previous || !materialKeys.some(key => String(previous[key] ?? '').trim() !== String(values[key] ?? '').trim())) return
    values.materialHistory = materialEntry(previous, ctx, '资料变更前')
    if (previous.status === '草稿' || previous.status === '待补件') return
    if (previous.status === '已开通') {
      ctx.rows('merchant-skus').filter(sku => sku.merchantId === previous.id && sku.status === '已上架')
        .forEach(sku => ctx.update('merchant-skus', sku.id, { status: '待书面确认' }))
    }
    Object.assign(values, { status: '待补件', submissionProof: '', initialProof: '', financeProof: '',
      reviewDue: '', correction: '主体、账户或资质材料已改变，请重新提交审核' })
  },
  actions: [
    { label: '提交入驻', from: ['草稿', '待补件'], fields: [proof()], run: (row, input, ctx) => {
      checkMerchant(row.creditCode, ctx, row.id)
      requiredText(row.bank, '对公账户')
      result(ctx, 'merchant-onboarding', row, '待初审', {
        submissionProof: input.proof, initialProof: '', financeProof: '', reviewDue: workingAfter(ctx.now, 3),
        materialHistory: materialEntry({ ...row, submissionProof: input.proof }, ctx, '提交入驻')
      })
    }},
    { label: '一次性通知补件', from: ['待初审', '待品控', '待财务'], fields: [note('correction', '完整补件清单和理由')], run: (row, input, ctx) => {
      result(ctx, 'merchant-onboarding', row, '待补件', {
        correction: input.correction, materialHistory: materialEntry({ ...row, correction: input.correction }, ctx, '通知补件')
      })
    }},
    { label: '确认资质初审', from: ['待初审'], fields: [proof('原件核对及盖章件编号')], run: (row, input, ctx) => {
      checkMerchant(row.creditCode, ctx, row.id)
      result(ctx, 'merchant-onboarding', row, '待品控', { initialProof: input.proof,
        materialHistory: materialEntry({ ...row, initialProof: input.proof }, ctx, '确认资质初审') })
    }},
    { label: '通过品控审核', from: ['待品控'], run: (row, _, ctx) => {
      ensure(ctx.rows('merchant-licenses').some((license) => license.merchantId === row.id &&
        license.status === '有效' && dayValue(license.expires) >= dayValue(ctx.now)), '请先核验并启用至少一项有效经营资质')
      result(ctx, 'merchant-onboarding', row, '待财务')
    }},
    { label: '通过财务审核', from: ['待财务'], fields: [proof('对公账户、户名与开票核对凭证')], run: (row, input, ctx) => {
      result(ctx, 'merchant-onboarding', row, '待签约', { financeProof: input.proof,
        materialHistory: materialEntry({ ...row, financeProof: input.proof }, ctx, '通过财务审核') })
    }},
    { label: '签约并开通', from: ['待签约'], run: (row, _, ctx) => {
      checkMerchant(row.creditCode, ctx, row.id)
      ensure(ctx.rows('merchant-contracts').some((contract) => contract.merchantId === row.id &&
        contract.status === '已生效' && dayValue(contract.starts) <= dayValue(ctx.now) && dayValue(contract.ends) >= dayValue(ctx.now)), '须关联已生效的主合同')
      result(ctx, 'merchant-onboarding', row, '已开通')
    }},
    { label: '发起退出', from: ['已开通'], fields: [note('reason', '终止依据及书面送达'), proof('退出通知签收凭证')], run: (row, input, ctx) => {
      ctx.rows('merchant-skus').filter((sku) => sku.merchantId === row.id && sku.status === '已上架')
        .forEach((sku) => ctx.update('merchant-skus', sku.id, { status: '已暂停' }))
      result(ctx, 'merchant-onboarding', row, '退出交接', { exitReason: input.reason, exitProof: input.proof, exitDue: calendarAfter(ctx.now, 30) })
    }},
    { label: '确认退出和尾账', from: ['退出交接'], fields: [proof('权限回收、物料处置与尾账证明')], run: (row, input, ctx) => {
      result(ctx, 'merchant-onboarding', row, '已退出', { handoverProof: input.proof })
    }}
  ]
}

const licenses: Resource = {
  slug: 'merchant-licenses', title: '商家资质与续期', initial: '待核验', hideDelete: true,
  statuses: ['待核验', '有效', '待补件', '已暂停', '已失效'],
  fields: [
    merchantRef(), choice('category', '约束品类', CATEGORIES, { table: true }),
    choice('kind', '证照材料', ['营业执照', '食品经营／小作坊证明', 'SC 许可', '产地与检疫证明', '取水许可及水源检测', '原产地与海关中文标签', '保健食品与特种注册备案', '医械／出版／防疫资质', 'CMA／CNAS 质检报告', '商标和线上授权', '认证或从业者健康证明'], { table: true }),
    text('authority', '发证机关'), text('certificate', '证照号码'), date('expires', '有效期至', { table: true }), proof('盖章扫描件及原件核验编号'),
    text('renewOn', '续期提醒日', { readonly: true }), text('reviewedBy', '核验人员', { readonly: true }),
    note('reason', '补件或停用依据', { required: false, readonly: true })
  ],
  seed: (i) => ({
    title: '资质 ' + seq(i), merchantId: related('merchant-onboarding', i), category: pick(CATEGORIES, i),
    kind: pick(['营业执照', '食品经营／小作坊证明', '取水许可及水源检测', 'CMA／CNAS 质检报告'], i),
    authority: pick(cities, i) + '行政服务机构', certificate: 'ZS-' + seq(i), expires: monthDate(mockDate(i), 12),
    renewOn: calendarAfter(monthDate(mockDate(i), 12), -30), proof: 'ZZ-FJ-' + seq(i), reviewedBy: pick(staffNames, i),
    status: pick(['有效', '有效', '待核验', '待补件', '已暂停'], i)
  }),
  actions: [
    { label: '核对原件并启用', from: ['待核验', '待补件', '已暂停'], fields: [proof()], run: (row, input, ctx) => {
      ensure(dayValue(row.expires) >= dayValue(ctx.now), '过期证照须先提交续期资料')
      result(ctx, 'merchant-licenses', row, '有效', { ...input, renewOn: calendarAfter(row.expires, -30) })
    }},
    { label: '提交续期', from: ['有效', '待补件', '已暂停', '已失效'], fields: [date('expires', '新有效期'), proof('续证凭证')], run: (row, input, ctx) => {
      ensure(dayValue(input.expires) > dayValue(ctx.now), '续期日期应晚于当前日期')
      result(ctx, 'merchant-licenses', row, '待核验', input)
    }},
    { label: '暂停涉及商品', from: ['有效', '待核验'], fields: [note('reason', '失效或补件原因')], run: (row, input, ctx) => {
      ctx.rows('merchant-skus').filter((sku) => sku.licenseId === row.id && sku.status === '已上架')
        .forEach((sku) => ctx.update('merchant-skus', sku.id, { status: '已暂停' }))
      const status = dayValue(row.expires) < dayValue(ctx.now) ? '已失效' : '已暂停'
      result(ctx, 'merchant-licenses', row, status, input)
    }}
  ]
}

const contracts: Resource = {
  slug: 'merchant-contracts', title: '商家合同与附件', initial: '待法务', hideDelete: true, hideEdit: true,
  statuses: ['待法务', '待签章', '已生效', '已届满', '已终止'],
  fields: [
    merchantRef(), choice('kind', '文件类型', ['主合同', '续约', '变更', '补充协议']),
    ref('parentId', '原合同', 'merchant-contracts', { required: false }), text('contractNo', '合同编号', { table: true }),
    text('version', '签署版本', { table: true }), text('platform', '平台营业主体与执照'),
    date('starts', '生效日', { table: true }), date('ends', '截止日', { table: true }),
    text('attachments', '资质、价目、保密、商标授权附件编号'), text('handler', '经办声明及原件编号'),
    text('signatures', '双方签章凭证', { readonly: true }), text('renewReminder', '续约提醒日', { readonly: true })
  ],
  seed: (i) => ({
    title: '商家入驻主合同 ' + seq(i), merchantId: related('merchant-onboarding', i), kind: '主合同',
    contractNo: 'LYZP-RZ-2026-' + seq(i), version: 'V1.0', platform: '澧沄平台（模拟组织）',
    starts: mockDate(i), ends: monthDate(mockDate(i), 12), renewReminder: calendarAfter(monthDate(mockDate(i), 12), -30),
    attachments: '附件一至四 ' + seq(i), handler: '原件 ' + seq(i), signatures: '双章留档 ' + seq(i),
    status: pick(['已生效', '已生效', '待签章', '待法务'], i)
  }),
  validate(data, ctx, previous) {
    ensure(dayValue(data.ends) > dayValue(data.starts), '合同截止日应晚于生效日')
    const year = dayValue(data.starts).slice(0, 4)
    const no = requiredText(data.contractNo, '合同编号')
    if (data.kind === '主合同') {
      ensure(new RegExp('^LYZP-RZ-' + year + '-[0-9]{4}$').test(no), '请输入 LYZP-RZ-年度-四位流水的编号')
    } else {
      const parent = record(ctx, 'merchant-contracts', data.parentId, '原合同')
      ensure(parent.merchantId === data.merchantId && no.startsWith(String(parent.contractNo) + '-') &&
        /^[1-9][0-9]*$/.test(no.slice(String(parent.contractNo).length + 1)), '续补变更须于同主体主合同后附有效流水号')
    }
    ensure(!ctx.rows('merchant-contracts').some((other) => other.id !== previous?.id && other.contractNo === no), '合同编号已存在')
  },
  actions: [
    { label: '法务定稿', from: ['待法务'], fields: [proof('法务审核和最终版编号')], run: (row, input, ctx) => {
      result(ctx, 'merchant-contracts', row, '待签章', { legalProof: input.proof })
    }},
    { label: '登记双章使合同生效', from: ['待签章'], fields: [text('signatureA', '平台签章档案号'), text('signatureB', '对方签章档案号')], run: (row, input, ctx) => {
      requiredText(row.attachments, '签约所需附件')
      const merchant = record(ctx, 'merchant-onboarding', row.merchantId, '签约商家')
      ensure(['待签约', '已开通'].includes(merchant.status), '商家须完成资质、品控和财务审核')
      result(ctx, 'merchant-contracts', row, '已生效', { signatures: String(input.signatureA) + ' / ' + input.signatureB, renewReminder: calendarAfter(row.ends, -30) })
    }},
    { label: '续签一年', from: ['已生效', '已届满'], fields: [proof('无异议续期确认或双方签章')], run: (row, input, ctx) => {
      ensure(dayValue(ctx.now) >= calendarAfter(row.ends, -30), '在到期前 30 日内处理续期')
      const suffix = ctx.rows('merchant-contracts').filter((other) => other.parentId === row.id).length + 1
      const starts = calendarAfter(row.ends, 1)
      ctx.create('merchant-contracts', { ...row, id: undefined, title: row.title + ' 续约', kind: '续约',
        parentId: row.id, contractNo: row.contractNo + '-' + suffix, starts, ends: monthDate(starts, 12),
        renewReminder: calendarAfter(monthDate(starts, 12), -30), signatures: input.proof, status: '已生效' })
    }},
    { label: '书面解除或终止', from: ['已生效'], fields: [proof('书面终止和送达记录')], run: (row, input, ctx) => {
      ctx.rows('merchant-skus').filter((sku) => sku.contractId === row.id && sku.status === '已上架')
        .forEach((sku) => ctx.update('merchant-skus', sku.id, { status: '已暂停' }))
      result(ctx, 'merchant-contracts', row, '已终止', { terminationProof: input.proof, terminatedDay: dayValue(ctx.now) })
    }}
  ]
}

const priceList: Resource = {
  slug: 'merchant-skus', title: 'SKU 合作模式与价目', initial: '待核价', hideDelete: true, hideEdit: true,
  description: '供货使用审批进货价，平台服务按实付商品额收费。订单引用原生效价目版本。',
  statuses: ['待核价', '待书面确认', '已上架', '已暂停', '历史版本'],
  fields: [
    merchantRef(), contractRef(), ref('licenseId', '对应资质', 'merchant-licenses'),
    ref('mallProduct', '关联商城商品', 'mall-products', { required: false }), choice('mode', '合作方式', MODES, { table: true }),
    text('sku', 'SKU 编码', { table: true }), text('spec', '规格、条码与包装'), text('life', '保质期'),
    currency('unitCost', '合同供货价', { table: true }), currency('retail', '建议或自主零售价', { table: true }),
    date('effective', '生效日'), text('costProof', '发票、供货合同或成本证据'),
    text('freightOwner', '正向物流承担', { readonly: true }), number('serviceRate', '平台服务费率 %', { readonly: true }),
    text('version', '价格版本', { readonly: true }), text('priceDeadline', '补证或整改截止', { readonly: true }),
    note('promotion', '营销分担与促销依据', { required: false })
  ],
  seed: (i) => ({
    title: pick(productNames, i) + ' · ' + seq(i), merchantId: related('merchant-onboarding', i),
    contractId: related('merchant-contracts', i), licenseId: related('merchant-licenses', i), mallProduct: related('mall-products', i),
    mode: pick(MODES, i), sku: 'LY-SKU-' + seq(i), spec: '原装 / ' + (69010000 + i), life: '180 天',
    unitCost: 32 + i, retail: 58 + i * 2, effective: mockDate(i), costProof: 'CG-PZ-' + seq(i),
    version: 'V1.0', freightOwner: i % 2 ? '平台' : '商家', serviceRate: i % 2 ? 0 : 20,
    promotion: '平台自有优惠由平台承担', status: pick(['已上架', '已上架', '待核价', '待书面确认', '已暂停'], i)
  }),
  validate(data, ctx) {
    const contract = record(ctx, 'merchant-contracts', data.contractId, '主合同')
    const license = record(ctx, 'merchant-licenses', data.licenseId, '关联资质')
    ensure(contract.merchantId === data.merchantId && license.merchantId === data.merchantId, '合同与资质均须属于该商家')
    ensure(cents(data.retail) > 0 && (data.mode !== '进货价供货' || cents(data.unitCost) > 0), '请填写有效零售价与审核供货价')
    dayValue(data.effective)
  },
  actions: [
    { label: '要求成本补证', from: ['待核价', '待书面确认'], fields: [note('reason', '补证或明显高价整改理由'), choice('deadline', '时限', ['成本补证三工作日', '高价整改五工作日'])], run: (row, input, ctx) => {
      result(ctx, 'merchant-skus', row, '待核价', { reason: input.reason, priceDeadline: workingAfter(ctx.now, input.deadline === '高价整改五工作日' ? 5 : 3) })
    }},
    { label: '核定价目与费用', from: ['待核价'], fields: [proof('比价、核价和书面确认编号')], run: (row, input, ctx) => {
      const service = row.mode === '平台服务'
      result(ctx, 'merchant-skus', row, '待书面确认', { approvalProof: input.proof,
        freightOwner: service ? '商家' : '平台', serviceRate: service ? 20 : 0, version: row.version || 'V1.0' })
    }},
    { label: '按书面确认启用', from: ['待书面确认'], run: (row, _, ctx) => {
      ensure(record(ctx, 'merchant-onboarding', row.merchantId, '商家档案').status === '已开通', '商家尚未通过复核开通')
      const contract = record(ctx, 'merchant-contracts', row.contractId, '已签主合同')
      const license = record(ctx, 'merchant-licenses', row.licenseId, '有效资质')
      const current = dayValue(ctx.now)
      ensure(contract.status === '已生效' && dayValue(contract.starts) <= current && current <= dayValue(contract.ends), '关联主合同须在有效期')
      ensure(license.status === '有效' && dayValue(license.expires) >= current, '关联资质须核验且有效')
      ensure(dayValue(row.effective) <= current, '待价目生效日方可启用')
      ctx.rows('merchant-skus').filter((other) => other.id !== row.id && other.sku === row.sku &&
        other.merchantId === row.merchantId && other.status === '已上架')
        .forEach((other) => ctx.update('merchant-skus', other.id, { status: '历史版本' }))
      result(ctx, 'merchant-skus', row, '已上架')
    }},
    { label: '申请新价目或模式', from: ['已上架'], fields: [
      choice('mode', '新合作方式', MODES), currency('unitCost', '新审核供货价'), currency('retail', '新零售价'),
      date('effective', '新生效日'), text('costProof', '调价成本证明')
    ], run: (row, input, ctx) => {
      ensure(dayValue(input.effective) >= calendarAfter(ctx.now, 7), '新价目须至少提前 7 个自然日申请')
      if (row.mode !== input.mode) ensure(dayValue(input.effective) >= calendarAfter(ctx.now, 30), '变更计费方式须提前 30 日书面通知')
      ensure(cents(input.retail) > 0 && (input.mode !== '进货价供货' || cents(input.unitCost) > 0), '新价格无效')
      const version = Number(String(row.version || 'V1.0').match(/\d+/)?.[0] || 1) + 1
      ctx.create('merchant-skus', { ...row, id: undefined, ...input, title: row.title + ' V' + version, version: 'V' + version + '.0', status: '待核价' })
    }},
    { label: '暂停上架', from: ['已上架'], fields: [note('reason', '暂停依据')], run: (row, input, ctx) => {
      result(ctx, 'merchant-skus', row, '已暂停', input)
    }}
  ]
}

const quality: Resource = {
  slug: 'quality-lots', title: '批次质检与验收', initial: '待抽检', hideDelete: true,
  statuses: ['待抽检', '合格', '临期待复核', '已拒收', '不合格待整改', '已召回'],
  fields: [
    skuRef(), text('lot', '生产批号', { table: true }), date('produced', '生产日期'), date('expires', '有效期至'),
    date('supplied', '交付日'), proof('进货、报告、标签及进口证明编号'),
    text('orderRefs', '影响订单或库位范围'), number('shelfPercent', '剩余保质期 %', { readonly: true, table: true }),
    text('quality', '交付判断', { readonly: true }), note('reason', '不合格或复验结论', { required: false, readonly: true })
  ],
  seed: (i) => ({
    title: '质量抽检批次 ' + seq(i), skuId: related('merchant-skus', i), lot: 'QC-' + seq(i),
    produced: calendarAfter(mockDate(i), -12), supplied: mockDate(i), expires: calendarAfter(mockDate(i), 48),
    proof: 'CMA/CNAS-' + seq(i), orderRefs: 'LY' + seq(i), shelfPercent: 80, quality: '正常',
    status: pick(['待抽检', '合格', '不合格待整改', '已召回'], i)
  }),
  validate(data) {
    qualityAssessment({ produced: String(data.produced), expires: String(data.expires), supplied: String(data.supplied) })
  },
  actions: [
    { label: '登记抽检结果', from: ['待抽检', '不合格待整改'], fields: [choice('inspection', '抽检判断', ['合格', '不合格']), note('reason', '抽检报告和留样说明')], run: (row, input, ctx) => {
      const assessment = qualityAssessment({ produced: String(row.produced), expires: String(row.expires), supplied: String(row.supplied) })
      const status = input.inspection === '不合格' ? '不合格待整改' : assessment.category === '禁止上架'
        ? '已拒收' : assessment.category === '临期复核' ? '临期待复核' : '合格'
      result(ctx, 'quality-lots', row, status, { ...input, shelfPercent: assessment.ratio, quality: assessment.category,
        costOwner: input.inspection === '不合格' ? '商家承担复检及退批' : '平台承担例检' })
    }},
    { label: '复核临期专区边界', from: ['临期待复核'], fields: [choice('decision', '复核决定', ['拒收', '限专区书面确认']), proof()], run: (row, input, ctx) => {
      result(ctx, 'quality-lots', row, input.decision === '拒收' ? '已拒收' : '合格', { ...input, quality: input.decision })
    }},
    { label: '冻结价目并发起召回', from: ['合格', '已拒收', '临期待复核', '不合格待整改'], fields: [note('reason', '召回原因和影响范围')], run: (row, input, ctx) => {
      const sku = record(ctx, 'merchant-skus', row.skuId, '批次价目')
      ctx.update('merchant-skus', sku.id, { status: '已暂停' })
      ctx.create('quality-recalls', { title: row.title + ' 召回', lotId: row.id, skuId: row.skuId,
        cases: row.orderRefs, reason: input.reason, status: '拦截追溯' })
      result(ctx, 'quality-lots', row, '已召回', input)
    }}
  ]
}

const recalls: Resource = {
  slug: 'quality-recalls', title: '召回与质量案件', initial: '待立案', hideDelete: true,
  statuses: ['待立案', '拦截追溯', '召回处置', '赔付复核', '已结案'],
  fields: [
    ref('lotId', '批次', 'quality-lots'), skuRef(), note('reason', '事件及证据', { table: true }),
    text('cases', '影响库存、订单与通知范围'), proof('鉴定、客诉、侵权或食品安全凭证'),
    currency('sale', '消费者成交价'), currency('salesTotal', '涉案商品销售额'),
    currency('consumerComp', '消费者赔付测算', { readonly: true }), currency('supplierComp', '商家赔付测算', { readonly: true }),
    currency('supplierPenalty', '商家违约金测算', { readonly: true }), note('disposition', '退运、销毁及凭证', { required: false })
  ],
  seed: (i) => ({ title: '质量异常案件 ' + seq(i), lotId: related('quality-lots', i), skuId: related('merchant-skus', i),
    reason: '批次异味反馈和批检复核', cases: '库存区 ' + i + ' / 订单 LY' + seq(i), proof: 'HJ-' + seq(i),
    sale: 100 + i, salesTotal: 1000 + i, status: pick(['待立案', '拦截追溯', '召回处置', '赔付复核', '已结案'], i) }),
  actions: [
    { label: '拦截并反查订单', from: ['待立案'], fields: [proof()], run: (row, input, ctx) => {
      const lot = record(ctx, 'quality-lots', row.lotId, '质量批次')
      const sku = record(ctx, 'merchant-skus', lot.skuId, '影响价目')
      ctx.update('merchant-skus', sku.id, { status: '已暂停' })
      ctx.update('quality-lots', lot.id, { status: '已召回' })
      result(ctx, 'quality-recalls', row, '拦截追溯', { ...input, skuId: sku.id, cases: lot.orderRefs })
    }},
    { label: '发停售通知并记录召回', from: ['拦截追溯'], fields: [proof('消费者、仓库及商家通知证明')], run: (row, input, ctx) => {
      result(ctx, 'quality-recalls', row, '召回处置', input)
    }},
    { label: '登记处置和赔付测算', from: ['召回处置'], fields: [
      note('disposition', '退货、运输、销毁、医疗及处罚证据'), choice('cause', '责任类型', ['普通质量异常', '核实售假', '三无', '隐瞒临期'])
    ], run: (row, input, ctx) => {
      const fake = input.cause === '核实售假'
      result(ctx, 'quality-recalls', row, '赔付复核', { ...input,
        consumerComp: fake ? Number(row.sale || 0) * 10 : 0, supplierComp: fake ? Number(row.salesTotal || 0) * 10 : 0,
        supplierPenalty: fake ? 5000 : input.cause === '三无' ? 2000 : input.cause === '隐瞒临期' ? 1000 : 0 })
    }},
    { label: '复核并关闭案件', from: ['赔付复核'], fields: [proof('鉴定、赔付、追偿及叠加口径审批')], run: (row, input, ctx) => {
      result(ctx, 'quality-recalls', row, '已结案', input)
    }}
  ]
}

const brands: Resource = {
  slug: 'merchant-brands', title: '商标授权与保密', initial: '待核验', hideDelete: true,
  statuses: ['待核验', '已启用', '已撤销', '已处置'],
  fields: [
    merchantRef(), skuRef(), text('brand', '商标及注册号', { table: true }), text('owner', '注册人及授权链'),
    text('scope', '属地、渠道及材料使用范围'), flag('sublicense', '允许转授权'), date('expires', '授权截止', { table: true }),
    proof('登记、授权书、附件三及附件四档案号'), text('checkDue', '核验截止', { readonly: true }),
    text('leakDue', '泄露通知截止', { readonly: true }), text('disposeDue', '资料返还或销毁截止', { readonly: true })
  ],
  seed: (i) => ({ title: '品牌与保密档案 ' + seq(i), merchantId: related('merchant-onboarding', i), skuId: related('merchant-skus', i),
    brand: '澧沄精选 ' + seq(i), owner: merchantName(i), scope: '签约城市内线上渠道', sublicense: false,
    expires: monthDate(mockDate(i), 12), proof: 'SB-FJ-' + seq(i), checkDue: workingAfter(mockDate(i), 3),
    status: pick(['待核验', '已启用', '已撤销', '已处置'], i) }),
  actions: [
    { label: '核实授权链', from: ['待核验'], fields: [proof()], run: (row, input, ctx) => {
      ensure(dayValue(row.expires) >= dayValue(ctx.now), '品牌授权已经到期')
      result(ctx, 'merchant-brands', row, '已启用', { ...input, checkDue: workingAfter(row.createdAt, 3) })
    }},
    { label: '登记泄露并启动通知', from: ['已启用'], fields: [proof('泄露证据及通知对象')], run: (row, input, ctx) => {
      result(ctx, 'merchant-brands', row, '已启用', { leakProof: input.proof, leakDue: new Date(Date.parse(ctx.now) + 86400000).toISOString() })
    }},
    { label: '撤销授权并暂停商品', from: ['已启用'], fields: [proof('授权撤销或终止决定')], run: (row, input, ctx) => {
      const sku = record(ctx, 'merchant-skus', row.skuId, '授权商品')
      ctx.update('merchant-skus', sku.id, { status: '已暂停' })
      result(ctx, 'merchant-brands', row, '已撤销', { ...input, disposeDue: calendarAfter(ctx.now, 10), confidentialityUntil: monthDate(ctx.now, 36) })
    }},
    { label: '归档物料返还与销毁', from: ['已撤销'], fields: [proof('实物清单及书面确认')], run: (row, input, ctx) => {
      result(ctx, 'merchant-brands', row, '已处置', input)
    }}
  ]
}

const notices: Resource = {
  slug: 'merchant-notices', title: '商家书面通知与送达', initial: '待发送', hideDelete: true,
  statuses: ['待发送', '已发送', '已送达', '已归档'],
  fields: [
    merchantRef(), choice('type', '通知事项', ['补件', '资质变更', '仓库变更', '规则公示', '费率调整', '解除终止', '不可抗力', '联系信息变更', '召回停售'], { table: true }),
    choice('method', '合同送达渠道', ['现场签收', '快递交寄', '电子邮件', '后台发送'], { table: true }),
    note('content', '通知正文'), proof('附件、收件账号及证明'), date('occurred', '发生或计划变更日', { required: false }),
    date('sent', '发出日', { readonly: true }), date('delivered', '送达日', { readonly: true, table: true }),
    text('receipt', '回执编号', { readonly: true, required: false })
  ],
  seed: (i) => ({ title: '往来通知 ' + seq(i), merchantId: related('merchant-onboarding', i),
    type: pick(['补件', '规则公示', '解除终止', '召回停售'], i),
    method: pick(['现场签收', '快递交寄', '电子邮件', '后台发送'], i), content: '请依通知说明提交材料', proof: 'TZ-' + seq(i),
    sent: mockDate(i), delivered: mockDate(i), status: pick(['待发送', '已发送', '已送达', '已归档'], i) }),
  actions: [
    { label: '发出并登记送达规则', from: ['待发送'], fields: [date('sent', '实际发出日'), proof('交寄、发送成功或签收证明')], run: (row, input, ctx) => {
      const sent = dayValue(input.sent)
      if (row.occurred && ['费率调整', '规则公示', '联系信息变更', '仓库变更'].includes(String(row.type))) {
        const lead = row.type === '费率调整' ? 30 : row.type === '规则公示' ? 7 : 3
        ensure(dayValue(row.occurred) >= calendarAfter(sent, lead), '通知提前量不足约定的 ' + lead + ' 日')
      }
      if (row.occurred && ['不可抗力', '资质变更'].includes(String(row.type)))
        ensure(sent <= calendarAfter(row.occurred, 3), '已超过 3 日通知期限')
      const delivered = row.method === '快递交寄' ? calendarAfter(sent, 3) : sent
      result(ctx, 'merchant-notices', row, row.method === '快递交寄' ? '已发送' : '已送达', { sent, delivered, receipt: input.proof })
    }},
    { label: '回填签收回执', from: ['已发送'], fields: [proof('快递签收或回执')], run: (row, input, ctx) => {
      ensure(dayValue(ctx.now) >= dayValue(row.delivered), '尚未到合同送达日')
      result(ctx, 'merchant-notices', row, '已送达', { receipt: input.proof })
    }},
    { label: '确认通知归档', from: ['已送达'], run: (row, _, ctx) => result(ctx, 'merchant-notices', row, '已归档') }
  ]
}

const fulfillment: Resource = {
  slug: 'merchant-fulfillment', title: '接单发货与缺货责任', initial: '待推送', hideDelete: true,
  statuses: ['待推送', '待接单', '已接单', '已发货', '缺货待处理', '异常待复核', '已关闭'],
  fields: [
    skuRef(), text('orderNo', '订单号', { table: true }), choice('mode', '物流方式', ['平台面单月结', '商家自寄', '平台上门揽收', '商家自有账号']),
    flag('preorder', '预售或定制'), currency('goods', '合同供货金额'), number('inventory', '当前可售库存'),
    text('pushAt', '平台推送时间', { readonly: true, required: false }), text('receiveAt', '商家收到时间', { readonly: true, required: false }),
    text('tracking', '有效单号', { readonly: true, required: false, table: true }), currency('penalty', '违约金额', { readonly: true }),
    number('shortageRate', '前一月缺货率 %', { max: 100, required: false }), number('shortageRateThis', '本月缺货率 %', { max: 100, required: false })
  ],
  seed: (i) => ({ title: '供货履约 ' + seq(i), orderNo: 'LY-ORDER-' + seq(i), skuId: related('merchant-skus', i),
    mode: '平台面单月结', preorder: i % 8 === 0, goods: 200 + i, inventory: (i * 3) % 60, shortageRate: i % 14, shortageRateThis: (i + 1) % 15,
    pushAt: mockDate(i) + 'T08:15', receiveAt: mockDate(i) + 'T08:22', tracking: 'MOCK-' + seq(i),
    status: pick(['待推送', '待接单', '已接单', '已发货', '缺货待处理'], i) }),
  actions: [
    { label: '记录推送和接收时间', from: ['待推送'], fields: [text('pushAt', '平台推送北京时间'), text('receiveAt', '商家接收北京时间')], run: (row, input, ctx) => {
      const start = Date.parse(String(input.pushAt))
      const received = Date.parse(String(input.receiveAt))
      ensure(Number.isFinite(start) && received >= start, '接收时间不得早于平台推送')
      result(ctx, 'merchant-fulfillment', row, '待接单', input)
    }},
    { label: '确认接单', from: ['待接单'], fields: [text('acceptedAt', '实际接单北京时间')], run: (row, input, ctx) => {
      const delay = Date.parse(String(input.acceptedAt)) - Date.parse(String(row.receiveAt))
      ensure(Number.isFinite(delay) && delay >= 0, '请填写有效的接单时间')
      result(ctx, 'merchant-fulfillment', row, delay > 7200000 ? '缺货待处理' : '已接单', { ...input, acceptedDelayHours: delay / 3600000 })
    }},
    { label: '登记有效快递单号', from: ['已接单'], fields: [text('tracking', '有效物流单号'), text('shippedAt', '交寄北京时间'), proof('物流交寄或预售书面约定')], run: (row, input, ctx) => {
      ensure(String(input.tracking).trim().length >= 6, '请填写有效快递单号')
      const delay = Date.parse(String(input.shippedAt)) - Date.parse(String(row.pushAt))
      ensure(Number.isFinite(delay) && delay >= 0, '请填写有效的交寄时间')
      const days = row.preorder ? 0 : Math.ceil(Math.max(0, delay - 86400000) / 86400000)
      result(ctx, 'merchant-fulfillment', row, days ? '异常待复核' : '已发货', {
        ...input, days, penalty: Math.min(days * 5, Math.floor(cents(row.goods) * .3) / 100)
      })
    }},
    { label: '登记缺货补救', from: ['缺货待处理', '已接单'], fields: [
      text('reportedAt', '说明时间'), choice('decision', '处置', ['取消', '同价替换', '延期']), text('restock', '补货时间'), proof('书面批准及通知')
    ], run: (row, input, ctx) => {
      const delay = Date.parse(String(input.reportedAt)) - Date.parse(String(row.acceptedAt || row.receiveAt))
      ensure(Number.isFinite(delay) && delay >= 0, '请填写有效的缺货说明时间')
      result(ctx, 'merchant-fulfillment', row, delay > 7200000 || (Number(row.shortageRate) > 10 && Number(row.shortageRateThis) > 10)
        ? '异常待复核' : input.decision === '取消' ? '已关闭' : '已接单', input)
    }},
    { label: '登记虚假发货或私下交易', from: ['已接单', '已发货', '异常待复核'], fields: [
      choice('reason', '异常类型', ['空包、虚假单号或货不对单', '私收、站外交易或泄露']), proof(), number('frequency', '累计经认定次数', { min: 1 })
    ], run: (row, input, ctx) => {
      const penalty = input.reason === '私收、站外交易或泄露' ? Math.max(2000, Number(row.goods) * 5) : 50
      result(ctx, 'merchant-fulfillment', row, '异常待复核', { ...input, penalty, terminationReview: whole(input.frequency, '累计次数', 1) >= 3 })
    }},
    { label: '财务复核责任与索赔', from: ['异常待复核'], fields: [proof('归责、实际损失、代垫运费或物流索赔依据')], run: (row, input, ctx) => {
      result(ctx, 'merchant-fulfillment', row, '已关闭', input)
    }}
  ]
}

export const merchantResources = [onboarding, licenses, contracts, priceList, quality, recalls, brands, notices, fulfillment]
