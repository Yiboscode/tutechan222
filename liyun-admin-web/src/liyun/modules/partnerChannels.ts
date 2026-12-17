import { cities, mockDate, pick, staffNames } from '../model.ts'
import type { Context, Resource, Row, Values } from '../model.ts'
import { choice, currency, date, flag, note, number, proof, record, ref, related, seq, text } from './partnerFields.ts'
import { calendarAfter, cents, channelAllocation, cityRisk, dayValue, ensure, monthDate, promotionThreshold, requiredText, whole, workingAfter, yuan } from './partnerRules.ts'

const ROLES = ['业务员', '业务经理', '企业合伙人', '城市总'] as const
const cityCodes = ['430800', '430700', '430100', '433100', '431200', '430900', '430600', '430400', '430200', '431000']
const cityRef = () => ref('cityId', '城市代理授权', 'city-grants')
const memberRef = () => ref('memberId', '渠道成员', 'channel-members')
const cycleFor = (i: number) => related('city-grants', ((i - 1) % cities.length) + 1)
const mark = (ctx: Context, resource: string, row: Row, status: string, data: Values = {}) =>
  ctx.update(resource, row.id, { ...data, status, checkedBy: ctx.actor, checkedAt: ctx.now })

function exclusive(data: Values, ctx: Context, id?: string) {
  const code = requiredText(data.cityCode, '行政区划代码')
  ensure(/^\d{6}$/.test(code), '请输入六位地级市行政区划代码')
  const starts = dayValue(data.starts)
  const ends = dayValue(data.ends)
  ensure(ends > starts && ends <= monthDate(starts, 36), '授权期限须为 3 年以内')
  ensure(!ctx.rows('city-grants').some((row) => row.id !== id && (row.cityCode === code || row.cityName === data.cityName)
    && ['已生效', '待续签'].includes(row.status) && dayValue(row.starts) <= ends && dayValue(row.ends) >= starts),
  '同一地级市同一有效期仅可签署一个独家授权')
}

const citiesResource: Resource = {
  slug: 'city-grants', title: '城市独家授权与退出', initial: '待法务', hideEdit: true, hideDelete: true,
  statuses: ['待法务', '待签章', '已生效', '待续签', '退出交接', '已交接'],
  fields: [
    choice('cityName', '地级市', cities, { table: true }), text('cityCode', '行政区划编码', { table: true }),
    text('party', '签约主体及执照'), text('districts', '授权区县和经营范围'), date('starts', '生效日'), date('ends', '到期日', { table: true }),
    proof('城市合同、渠道办法、附件及培训签收'), currency('pledge', '独立城市履约金'),
    number('teamTarget', '60 日业务团队指标', { min: 1 }), date('teamDue', '组队截止', { readonly: true }),
    date('renewOn', '续签申请提醒', { readonly: true }), date('handoverDue', '交接截止', { readonly: true }),
    note('boundary', '独家权利、不得代签及费用口径', { readonly: true })
  ],
  seed: (i) => {
    const year = 2026 - Math.floor((i - 1) / cities.length) * 4
      return { title: pick(cities, i) + '城市独代 ' + seq(i), cityName: pick(cities, i), city: pick(cities, i), cityCode: pick(cityCodes, i),
      party: '城市渠道签约主体 ' + i, districts: pick(['中心城区', '授权区县范围', '全市招商范围'], i),
      starts: year + '-11-09', ends: year + 3 + '-11-08', proof: 'CITY-FJ-' + seq(i),
      pledge: 30000 + i * 100, teamTarget: 20 + i % 10, teamDue: calendarAfter(year + '-11-09', 60),
      renewOn: calendarAfter(year + 3 + '-11-08', -60), boundary: '本城市招商与宣传。无代签、收费或分支设立权限。',
      status: year === 2026 ? '已生效' : '已交接' }
  },
  validate(data, ctx, previous) { exclusive(data, ctx, previous?.id) },
  actions: [
    { label: '完成城市合同法务审查', from: ['待法务'], fields: [proof('书面范围和渠道办法档案号')], run: (row, input, ctx) => {
      exclusive(row, ctx, row.id)
      mark(ctx, 'city-grants', row, '待签章', input)
    }},
    { label: '双章签订并启用独家授权', from: ['待签章'], fields: [proof('双章、许可范围、品牌与培训签收')], run: (row, input, ctx) => {
      exclusive(row, ctx, row.id)
      mark(ctx, 'city-grants', row, '已生效', { ...input, city: row.cityName, teamDue: calendarAfter(row.starts, 60), renewOn: calendarAfter(row.ends, -60),
        pledgeDue: workingAfter(ctx.now, 10), boundary: '本城市招商与宣传。无代签、收费或分支设立权限。' })
      ctx.create('city-pledges', { title: row.title + ' 履约金', cityId: row.id, amount: row.pledge,
        due: workingAfter(ctx.now, 10), status: '待缴纳' })
    }},
    { label: '提交书面续签', from: ['已生效'], fields: [proof('续签申请、无重大违约及考核资料')], run: (row, input, ctx) => {
      ensure(dayValue(ctx.now) <= calendarAfter(row.ends, -60), '续签申请应至少提前 60 日提交')
      mark(ctx, 'city-grants', row, '待续签', input)
    }},
    { label: '复核并续签新版本', from: ['待续签'], fields: [proof('新签署文本和规则版本')], run: (row, input, ctx) => {
      const starts = calendarAfter(row.ends, 1)
      const ends = calendarAfter(monthDate(starts, 36), -1)
      exclusive({ ...row, starts, ends }, ctx, row.id)
      ctx.create('city-grants', { ...row, id: undefined, title: row.title + ' 续签', starts, ends, proof: input.proof, status: '已生效',
        teamDue: calendarAfter(starts, 60), renewOn: calendarAfter(ends, -60) })
      mark(ctx, 'city-grants', row, '已生效')
    }},
    { label: '终止并进入三十日交接', from: ['已生效', '待续签'], fields: [proof('书面送达、解除事由及未结款清单')], run: (row, input, ctx) => {
      mark(ctx, 'city-grants', row, '退出交接', { ...input, stopped: dayValue(ctx.now), handoverDue: calendarAfter(ctx.now, 30) })
      ctx.rows('channel-rules').filter((rule) => rule.cityId === row.id && rule.status === '已生效')
        .forEach((rule) => ctx.update('channel-rules', rule.id, { status: '已终止', terminatedOn: dayValue(ctx.now) }))
      ctx.rows('channel-members').filter((member) => member.cityId === row.id && member.status === '已报备')
        .forEach((member) => ctx.update('channel-members', member.id, { cityStopped: dayValue(ctx.now) }))
    }},
    { label: '确认历史对账和交接归档', from: ['退出交接'], fields: [proof('团队、商户、客户、账号与物料的回执')], run: (row, input, ctx) =>
      mark(ctx, 'city-grants', row, '已交接', { ...input, historicalOnly: true }) }
  ]
}

const cityPledges: Resource = {
  slug: 'city-pledges', title: '城市履约金独立台账', initial: '待缴纳', hideEdit: true, hideDelete: true,
  statuses: ['待缴纳', '已确认', '违约扣划', '已退还'],
  fields: [cityRef(), currency('amount', '合同履约金', { table: true }), currency('charged', '扣划金额', { readonly: true }),
    date('due', '缴纳或退还截止', { table: true }), proof('独立银行凭证')],
  seed: (i) => ({ title: '城市履约金 ' + seq(i), cityId: cycleFor(i), amount: 30000 + i * 100,
    charged: 0, due: workingAfter(mockDate(i), 10), proof: 'CSBZ-' + seq(i), status: pick(['待缴纳', '已确认', '已退还'], i) }),
  actions: [
    { label: '确认到账并备案', from: ['待缴纳'], fields: [proof()], run: (row, input, ctx) => mark(ctx, 'city-pledges', row, '已确认', input) },
    { label: '登记违约扣划及追差额', from: ['已确认', '违约扣划'], fields: [currency('charge', '核定本次违约金额'), proof()], run: (row, input, ctx) => {
      const total = cents(input.charge) + cents(row.charged || 0)
      mark(ctx, 'city-pledges', row, '违约扣划', { ...input, charged: yuan(Math.min(total, cents(row.amount))), recovery: yuan(Math.max(0, total - cents(row.amount))) })
    }},
    { label: '解除后无息退还', from: ['已确认', '违约扣划'], fields: [proof('项目与未结事项清清单及银行回单')], run: (row, input, ctx) => {
      const city = record(ctx, 'city-grants', row.cityId, '交接城市')
      ensure(city.status === '已交接', '城市授权交接完成后方可退还')
      mark(ctx, 'city-pledges', row, '已退还', { ...input, refunded: yuan(cents(row.amount) - cents(row.charged || 0)),
        due: calendarAfter(city.stopped || ctx.now, 30) })
    }}
  ]
}

const members: Resource = {
  slug: 'channel-members', title: '渠道组织、人员报备与退出', initial: '待报备', hideDelete: true, hideEdit: true,
  statuses: ['待报备', '已报备', '待培训', '停权', '已退出', '违规清退'],
  fields: [
    cityRef(), choice('level', '合同身份', ROLES, { table: true }), text('district', '授权区县'),
    ref('superior', '直属主管', 'channel-members', { required: false }),
    ref('mentorId', '推荐招募人', 'channel-members', { required: false }), text('identity', '实名证件档案号'),
    text('contact', '联系方式档案号'), text('contract', '签约证据或企业资质'), date('joined', '签约加入', { table: true }),
    date('reported', '备案日期', { readonly: true }), date('reportDue', '备案截止', { readonly: true }),
    flag('trained', '培训考核合格'), date('left', '退出生效日', { readonly: true })
  ],
  seed: (i) => ({ title: pick(staffNames, i) + ' · ' + seq(i), cityId: cycleFor(i), level: pick(ROLES, i),
    district: '签署区县 ' + (i % 6 + 1), identity: 'SF-' + seq(i), contact: 'LX-' + seq(i), contract: 'HT-' + seq(i),
    joined: '2026-11-14', reported: '2026-11-17', reportDue: '2026-11-20', trained: i % 3 !== 0,
    status: pick(['已报备', '已报备', '待培训', '待报备', '停权'], i) }),
  validate(data, ctx) {
    const city = record(ctx, 'city-grants', data.cityId, '城市授权')
    ensure(['已生效', '待续签'].includes(city.status), '城市无有效授权')
    if (data.level === '企业合伙人') requiredText(data.contract, '企业主体签约合同')
    if (data.superior) {
      const parent = record(ctx, 'channel-members', data.superior, '直属主管')
      ensure(parent.cityId === data.cityId && ROLES.indexOf(parent.level as typeof ROLES[number]) >
        ROLES.indexOf(data.level as typeof ROLES[number]), '直属主管应为同一城市的更高层级')
    }
    if (data.mentorId) {
      const mentor = record(ctx, 'channel-members', data.mentorId, '推荐招募人')
      ensure(mentor.cityId === data.cityId, '推荐人员应归属同一城市')
    }
  },
  actions: [
    { label: '备案核验实名和签署身份', from: ['待报备', '待培训'], fields: [date('reported', '实际备案日期'), proof('实名资料与签约附件')], run: (row, input, ctx) => {
      const joined = dayValue(row.joined)
      const reported = dayValue(input.reported)
      ensure(reported >= joined, '备案不能早于签约')
      members.validate?.(row, ctx, row)
      const reportDue = workingAfter(joined, 5)
      mark(ctx, 'channel-members', row, '已报备', { ...input, reportDue, late: reported > reportDue })
    }},
    { label: '核验培训和考核', from: ['待培训', '已报备'], fields: [proof('培训及考核结业')], run: (row, input, ctx) =>
      mark(ctx, 'channel-members', row, row.reported ? '已报备' : '待报备', { ...input, trained: true }) },
    { label: '正常退出或案件清退', from: ['已报备', '停权'], fields: [choice('reason', '退出类型', ['正常退出', '案件清退']), proof()], run: (row, input, ctx) =>
      mark(ctx, 'channel-members', row, input.reason === '正常退出' ? '已退出' : '违规清退', { ...input, left: dayValue(ctx.now) }) }
  ]
}

const assessments: Resource = {
  slug: 'city-quarterly-reviews', title: '城市季度考核与整改', initial: '待复核', hideDelete: true,
  statuses: ['待复核', '达标归档', '整改中', '解约评审'],
  fields: [
    cityRef(), text('quarter', '首期或季度区间', { table: true }), currency('target', '合同签收净 GMV 目标'),
    currency('achieved', '本期签收净 GMV'), number('previous', '前期目标达成率 %'),
    number('ratio', '当前考核达成率 %', { readonly: true, table: true }), number('merchantCount', '有效商户'),
    number('team', '报备团队人数'), number('complaints', '投诉率 %', { max: 100 }), text('plan', '推广计划及执行编号'),
    flag('confirmed', '附件二指标已书面确认'), date('correctDue', '整改截止', { readonly: true })
  ],
  seed: (i) => ({ title: '城市季度考核 ' + seq(i), cityId: cycleFor(i), quarter: '2026 Q4', target: 400000,
    achieved: 180000 + i * 4000, previous: i % 3 === 0 ? 58 : 73, merchantCount: i + 10, team: i + 8,
    complaints: i % 6, plan: 'JDKH-' + seq(i), confirmed: true, status: pick(['待复核', '整改中', '达标归档'], i) }),
  actions: [
    { label: '复算考核及整改条件', from: ['待复核'], fields: [date('assessmentOn', '复核日期'), proof('附件二书面目标和统计凭据')], run: (row, input, ctx) => {
      const city = record(ctx, 'city-grants', row.cityId, '城市授权')
      ensure(row.confirmed && cents(row.target) > 0, '未填写书面考核目标，暂不执行处罚')
      ensure(dayValue(input.assessmentOn) >= monthDate(city.starts, 6), '首期应在生效满六个月后考核')
      const ratio = Number((cents(row.achieved) * 100 / cents(row.target)).toFixed(2))
      const rectify = cityRisk(Number(row.previous), ratio)
      mark(ctx, 'city-quarterly-reviews', row, rectify ? '整改中' : '达标归档', { ...input, ratio,
        correctDue: rectify ? calendarAfter(input.assessmentOn, 30) : '' })
    }},
    { label: '复核整改结果', from: ['整改中'], fields: [number('improved', '整改后达成率 %'), proof()], run: (row, input, ctx) => {
      const improved = Number(input.improved)
      if (improved < 60) ensure(dayValue(ctx.now) >= dayValue(row.correctDue), '未到整改截止日')
      mark(ctx, 'city-quarterly-reviews', row, improved >= 60 ? '达标归档' : '解约评审', { ...input, ratio: improved })
    }}
  ]
}

const rules: Resource = {
  slug: 'channel-rules', title: '渠道费率版本与书面通知', initial: '待公布', hideDelete: true, hideEdit: true,
  statuses: ['待公布', '已公告', '已生效', '历史版本', '已终止'],
  fields: [
    cityRef(), text('version', '规则版本', { table: true }), date('notified', '书面公告日'), date('effective', '规则生效日', { table: true }),
    proof('城市合同附签、规则公示回执'), flag('strict', '重点城市采用 10／10／10'),
    number('retention', '保级最低达成率 %', { max: 100 }), text('rates', '费率与空位规则', { readonly: true })
  ],
  seed: (i) => ({ title: '签署渠道规则 ' + seq(i), cityId: cycleFor(i), version: 'V' + Math.ceil(i / 10) + '.0',
    notified: calendarAfter(mockDate(i), -30), effective: mockDate(i), proof: 'GC-BB-' + seq(i), strict: i % 5 === 0,
    retention: 65, rates: '平台费20%，业务员6%／经理4.5%／企业3%／城市1.5%，空层归平台',
    status: i <= 10 ? '已生效' : '历史版本' }),
  validate(data) {
    ensure(dayValue(data.effective) >= calendarAfter(data.notified, 30), '规则变更须提前 30 日书面通知')
  },
  actions: [
    { label: '公告规则并归档回执', from: ['待公布'], fields: [proof()], run: (row, input, ctx) =>
      mark(ctx, 'channel-rules', row, '已公告', input) },
    { label: '按生效日启用新版', from: ['已公告'], run: (row, _, ctx) => {
      const city = record(ctx, 'city-grants', row.cityId, '城市授权')
      const current = dayValue(ctx.now)
      ensure(['已生效', '待续签'].includes(city.status) && current <= dayValue(city.ends), '随城市授权生效或终止')
      ensure(current >= dayValue(row.effective), '尚未到版本生效日')
      ctx.rows('channel-rules').filter((other) => other.id !== row.id && other.cityId === row.cityId && other.status === '已生效')
        .forEach((other) => ctx.update('channel-rules', other.id, { status: '历史版本' }))
      mark(ctx, 'channel-rules', row, '已生效', { rates: '平台费20%，业务员6%／经理4.5%／企业3%／城市1.5%，空层归平台' })
    }}
  ]
}

const codes: Resource = {
  slug: 'channel-codes', title: '外部推广码与授权凭据', initial: '待核验', hideDelete: true,
  statuses: ['待核验', '生效', '已停用'],
  fields: [cityRef(), text('code', '推广码', { table: true }), text('owner', '签约推广主体', { table: true }),
    proof('签约、二维码或投放证据'), date('starts', '生效日'), date('ends', '失效日', { table: true }),
    flag('antiFraud', '签约和反作弊核验通过')],
  seed: (i) => ({ title: '推广授权码 ' + seq(i), cityId: cycleFor(i), code: 'LY-CODE-' + seq(i), owner: '签约推广方 ' + i,
    proof: 'TG-SQ-' + seq(i), starts: '2026-11-12', ends: '2027-01-31', antiFraud: i % 3 !== 0, status: pick(['生效', '待核验', '已停用'], i) }),
  validate(data, ctx, previous) {
    ensure(dayValue(data.ends) > dayValue(data.starts), '推广码结束日须晚于开始日')
    const code = requiredText(data.code, '推广码').toLowerCase()
    ensure(!ctx.rows('channel-codes').some((row) => row.id !== previous?.id && String(row.code).toLowerCase() === code), '推广码已存在')
  },
  actions: [
    { label: '核验投放和反作弊', from: ['待核验'], fields: [proof('签约及资格核验档案')], run: (row, input, ctx) =>
      mark(ctx, 'channel-codes', row, '生效', { ...input, antiFraud: true }) },
    { label: '驳回或停用推广码', from: ['待核验', '生效'], fields: [proof()], run: (row, input, ctx) =>
      mark(ctx, 'channel-codes', row, '已停用', { ...input, antiFraud: false }) }
  ]
}

function qualifiedMember(ctx: Context, id: unknown, level: string, city: unknown, orderDay: string) {
  if (!id) return
  const member = record(ctx, 'channel-members', id, level)
  ensure(member.level === level && member.cityId === city, '参与分账人员必须在对应签约城市和层级')
  if (!['已报备', '已退出'].includes(member.status) || !member.reported || dayValue(member.reported) > orderDay) return
  if (member.left && dayValue(member.left) < orderDay) return
  return member
}

const attributions: Resource = {
  slug: 'channel-attributions', title: '四级订单归因与分成', initial: '待核算', hideEdit: true, hideDelete: true,
  statuses: ['待核算', '已计提', '不予计提', '部分冲回', '已冲回'],
  description: '每单冻结一次买家、扫码、规则、优惠和订单时间。保护期优先于外部码，缺层余额保留平台。',
  fields: [
    cityRef(), ref('signatureId', '签收凭据', 'merchant-signatures'), ref('ruleId', '规则版本', 'channel-rules'),
    ref('memberId', '业务员', 'channel-members', { required: false }), ref('managerId', '业务经理', 'channel-members', { required: false }),
    ref('partnerId', '企业合伙人', 'channel-members', { required: false }), ref('directorId', '城市总', 'channel-members', { required: false }),
    ref('promotionId', '有效推广码', 'channel-codes', { required: false }), text('buyer', '买家脱敏标识'),
    date('ordered', '下单日'), date('firstTouch', '业务员首扫／首单日', { required: false }),
    flag('newCustomer', '核实为新顾客'), currency('items', '优惠后商品净实付', { table: true }),
    currency('freight', '不计基数的运费', { default: 0 }), currency('rebate', '退款额', { default: 0 }),
    text('basis', '归属判定', { readonly: true, table: true }), currency('gmv', '仅计城市净 GMV', { readonly: true }),
    currency('seller', '业务员 6%', { readonly: true }), currency('manager', '业务经理 4.5%', { readonly: true }),
    currency('enterprise', '企业合伙人 3%', { readonly: true }), currency('director', '城市总 1.5%', { readonly: true }),
    currency('promotion', '站外推广 15%', { readonly: true }), currency('platform', '平台留存', { readonly: true }),
    date('payoutDue', '次月十日前发放', { readonly: true })
  ],
  seed: (i) => ({ title: '渠道计提 ' + seq(i), cityId: cycleFor(i), signatureId: related('merchant-signatures', i), ruleId: related('channel-rules', (i - 1) % 10 + 1),
    memberId: related('channel-members', (i - 1) % 10 + 1), promotionId: i % 3 === 0 ? related('channel-codes', i) : '',
    buyer: 'BUYER-' + seq(i), ordered: calendarAfter(mockDate(i), -1), firstTouch: calendarAfter(mockDate(i), -7),
    newCustomer: i % 3 === 0, items: i % 4 === 0 ? 100 : 100 + i, freight: 12, rebate: 0, basis: pick(['四级渠道', '站外推广新客', '待核算'], i),
    gmv: i % 4 === 0 ? 100 : 100 + i, seller: 6, manager: 4.5, enterprise: 3, director: 1.5, promotion: 15, platform: 5,
    payoutDue: monthDate(mockDate(i), 1, 10), status: pick(['待核算', '已计提', '已计提', '不予计提'], i) }),
  validate(data, ctx, previous) {
    ensure(!ctx.rows('channel-attributions').some((row) => row.id !== previous?.id && row.signatureId === data.signatureId), '该结算单元已有归因快照')
    ensure(cents(data.rebate || 0) <= cents(data.items), '原签收退款超出商品净额')
    dayValue(data.ordered)
  },
  actions: [
    { label: '核验有效签收并锁定分成', from: ['待核算'], run: (row, _, ctx) => {
      const city = record(ctx, 'city-grants', row.cityId, '城市独代')
      const signature = record(ctx, 'merchant-signatures', row.signatureId, '原首签')
      const rule = record(ctx, 'channel-rules', row.ruleId, '签署规则版')
      const orderDay = dayValue(row.ordered)
      ensure(rule.cityId === city.id && ['已生效', '历史版本', '已终止'].includes(rule.status) && dayValue(rule.effective) <= orderDay &&
        (!rule.terminatedOn || orderDay <= dayValue(rule.terminatedOn)), '下单日须使用当时有效的签署规则')
      ensure(orderDay >= dayValue(city.starts) && orderDay <= dayValue(city.ends) && (!city.stopped || orderDay <= dayValue(city.stopped)), '下单日城市独家授权无效')
      if (signature.status === '拒收失效') { mark(ctx, 'channel-attributions', row, '不予计提', { basis: '拒收单，不计提' }); return }
      ensure(signature.status === '有效签收', '未签收时不能计提')
      const signed = dayValue(signature.tDay)
      ensure(signed >= orderDay, '签收日期不能早于下单')
      const chainKeys = ['memberId', 'managerId', 'partnerId', 'directorId'] as const
      const previousOrder = ctx.rows('channel-attributions').filter((entry) => entry.id !== row.id && entry.buyer === row.buyer &&
        ['已计提', '部分冲回', '已冲回'].includes(entry.status) && dayValue(entry.ordered) <= orderDay)
        .sort((first, next) => dayValue(first.ordered).localeCompare(dayValue(next.ordered)))[0]
      const priorBinding = previousOrder?.cityId === city.id && previousOrder.memberId && previousOrder.firstTouch &&
        previousOrder.basis !== '站外推广新客' && orderDay <= calendarAfter(previousOrder.firstTouch, 30) ? previousOrder : null
      const chainSource = priorBinding || row
      const chain = chainKeys.map((key, index) => qualifiedMember(ctx, chainSource[key], ROLES[index]!, city.id, orderDay))
      const code = row.promotionId ? record(ctx, 'channel-codes', row.promotionId, '推广码') : null
      const validCode = Boolean(code && code.cityId === city.id && code.status === '生效' && code.antiFraud &&
        dayValue(code.starts) <= orderDay && orderDay <= dayValue(code.ends))
      const protect = Boolean(priorBinding || (!row.newCustomer && row.firstTouch && orderDay >= dayValue(row.firstTouch) && orderDay <= calendarAfter(row.firstTouch, 30)))
      const suspended = chain.map((member) => member?.status === '已退出' && member.left && dayValue(member.left) < signed)
      const allocation = channelAllocation({
        netItems: cents(row.items), rebate: cents(row.rebate || 0), signed: true, eligibleMember: Boolean(chain[0]),
        protectedRepeat: protect, newCustomer: Boolean(row.newCustomer && !previousOrder), validCode, levels: chain.map(Boolean), exitFactor: 10000
      })
      const shares = allocation.shares.map((share, index) => suspended[index] ? Math.floor(share / 2) : share)
      const sum = shares.reduce((total, share) => total + share, 0)
      mark(ctx, 'channel-attributions', row, allocation.base ? '已计提' : '不予计提', {
        policy: rule.version, basis: allocation.group, firstTouch: chainSource.firstTouch, memberId: chainSource.memberId,
        managerId: chainSource.managerId, partnerId: chainSource.partnerId, directorId: chainSource.directorId,
        gmv: yuan(allocation.base), seller: yuan(shares[0]!), manager: yuan(shares[1]!),
        enterprise: yuan(shares[2]!), director: yuan(shares[3]!), promotion: yuan(allocation.promotion),
        platform: yuan(allocation.fee - allocation.promotion - sum), accruedOn: calendarAfter(signed, 1),
        payoutDue: monthDate(signed, 1, 10), reversed: 0
      })
    }},
    { label: '退款按原快照冲回次期', from: ['已计提', '部分冲回'], fields: [currency('amount', '退款对应净商品额'), date('refundedOn', '退款日期'), proof('退款凭据及原订单')], run: (row, input, ctx) => {
      const amount = cents(input.amount)
      const base = cents(row.gmv)
      const previous = cents(row.reversed || 0)
      ensure(amount > 0 && previous + amount <= base, '累计冲回不得超过原净商品成交额')
      const assess = (key: string) => {
        const original = cents(row[key] || 0)
        return -yuan(Math.floor(original * (previous + amount) / base) - Math.floor(original * previous / base))
      }
      ctx.create('channel-reversals', { title: row.title + ' 次期退款冲回', attributionId: row.id, amount: -yuan(amount),
        seller: assess('seller'), manager: assess('manager'), enterprise: assess('enterprise'), director: assess('director'),
        promotion: assess('promotion'), platform: assess('platform'), due: monthDate(input.refundedOn, 1, 10), proof: input.proof, status: '待次期对账' })
      mark(ctx, 'channel-attributions', row, previous + amount === base ? '已冲回' : '部分冲回', { reversed: yuan(previous + amount) })
    }}
  ]
}

const promotions: Resource = {
  slug: 'channel-promotions', title: '渠道晋升、保级与降级', initial: '待评估', hideEdit: true, hideDelete: true,
  statuses: ['待评估', '待任命', '已晋升', '保级通过', '待降级', '已降级'],
  fields: [
    memberRef(), ref('ruleId', '规则版本', 'channel-rules'), number('previous', '前季保级达成率 %'),
    number('current', '本季保级达成率 %'), number('eligible', '符合条件的直属人员数', { readonly: true, table: true }),
    number('threshold', '合同晋升门槛', { readonly: true, table: true }), currency('gmv', '本期净成交额'),
    number('orderCount', '本期有效签收单'), proof('培训、考核及逐笔订单证据')
  ],
  seed: (i) => ({ title: '晋升与保级复核 ' + seq(i), memberId: related('channel-members', i), ruleId: related('channel-rules', (i - 1) % 10 + 1),
    previous: 40 + i % 50, current: 45 + i % 50, eligible: i % 11, threshold: pick([10, 5, 3], i),
    gmv: 10000 + i * 400, orderCount: 20 + i, proof: 'JS-PZ-' + seq(i), status: pick(['待评估', '待任命', '保级通过', '待降级'], i) }),
  actions: [
    { label: '核算晋升及两季保级', from: ['待评估'], run: (row, _, ctx) => {
      const member = record(ctx, 'channel-members', row.memberId, '考核成员')
      const rule = record(ctx, 'channel-rules', row.ruleId, '成绩规则')
      ensure(member.cityId === rule.cityId && member.status === '已报备', '成员已报备且规则须属本城市')
      const retention = whole(rule.retention, '合同保级线')
      const downgrade = Number(row.previous) < retention && Number(row.current) < retention
      if (member.level === '城市总') {
        mark(ctx, 'channel-promotions', row, downgrade ? '待降级' : '保级通过', { eligible: 0, threshold: 0 })
        return
      }
      const target = ROLES.indexOf(member.level as typeof ROLES[number])
      const achieved = ctx.rows('channel-members').filter((item) => (item.superior === member.id || (target === 0 && item.mentorId === member.id)) && item.trained &&
        item.status === '已报备' && item.level === ROLES[target]).length
      const threshold = promotionThreshold(String(member.level), Boolean(rule.strict))
      mark(ctx, 'channel-promotions', row, downgrade ? '待降级' : achieved >= threshold ? '待任命' : '保级通过',
        { eligible: achieved, threshold })
    }},
    { label: '审批晋升并更新签约层级', from: ['待任命'], fields: [proof('培训名单、晋升签批及新合同')], run: (row, input, ctx) => {
      const member = record(ctx, 'channel-members', row.memberId, '考核成员')
      const index = ROLES.indexOf(member.level as typeof ROLES[number])
      ensure(index >= 0 && index < 3, '该层级无法继续晋升')
      if (index === 2) {
        ensure(ctx.rows('city-grants').some((city) => city.id === member.cityId && city.status === '已生效' && city.party === member.title), '城市总候选须另行办理正式独家授权')
      }
      ctx.update('channel-members', member.id, { level: ROLES[index + 1], promotionProof: input.proof })
      mark(ctx, 'channel-promotions', row, '已晋升', input)
    }},
    { label: '批准保级降一档', from: ['待降级'], fields: [proof('降级通知及重新晋升条件')], run: (row, input, ctx) => {
      const member = record(ctx, 'channel-members', row.memberId, '考核成员')
      const index = ROLES.indexOf(member.level as typeof ROLES[number])
      ctx.update('channel-members', member.id, { level: ROLES[Math.max(0, index - 1)], demotionProof: input.proof })
      mark(ctx, 'channel-promotions', row, '已降级', input)
    }}
  ]
}

const reversals: Resource = {
  slug: 'channel-reversals', title: '渠道退款次期冲回', report: true, hideCreate: true, hideEdit: true, hideDelete: true,
  statuses: ['待次期对账', '已冲回'],
  fields: [
    ref('attributionId', '原归因快照', 'channel-attributions'), currency('amount', '净商品额冲回', { table: true }),
    currency('seller', '业务员退佣'), currency('manager', '经理退佣'), currency('enterprise', '企业退佣'),
    currency('director', '城市总退佣'), currency('promotion', '推广方退佣'), currency('platform', '平台冲回'),
    date('due', '次期截止', { table: true }), proof()
  ],
  seed: (i) => ({ title: '冲回凭证 ' + seq(i), attributionId: related('channel-attributions', i), amount: -20,
    seller: -1.2, manager: -.9, enterprise: -.6, director: -.3, promotion: 0, platform: -1,
    due: monthDate(mockDate(i), 1, 10), proof: 'CH-' + seq(i), status: pick(['待次期对账', '已冲回'], i) }),
  actions: [{ label: '确认退佣进入次期', from: ['待次期对账'], fields: [proof('次期对账和复核凭证')], run: (row, input, ctx) =>
    mark(ctx, 'channel-reversals', row, '已冲回', input) }]
}

const payouts: Resource = {
  slug: 'channel-payouts', title: '个人及企业渠道月结', initial: '待对账', hideEdit: true, hideDelete: true,
  statuses: ['待对账', '待发放', '已发放', '已撤销'],
  fields: [
    ref('attributionId', '原归因快照', 'channel-attributions'), choice('payee', '收款层级', [...ROLES, '站外推广方'], { table: true }),
    text('account', '实名银行卡或对公账户尾号'), text('invoice', '个税凭证或企业发票'), note('scope', '自然月归集主体和签收范围'),
    currency('gross', '原应付', { readonly: true }), currency('reversal', '本期冲回', { readonly: true }),
    currency('tax', '代扣税额', { default: 0 }), currency('net', '净应付', { readonly: true, table: true }), date('due', '发放截止', { readonly: true }),
    text('receipt', '模拟到账凭证', { readonly: true, required: false })
  ],
  seed: (i) => ({ title: '渠道月结 ' + seq(i), attributionId: related('channel-attributions', i), payee: pick([...ROLES, '站外推广方'], i),
    account: seq(9000 + i), invoice: 'TAX-' + seq(i), scope: '自然月签收及次期退佣',
    gross: 100 + i, reversal: 10, tax: 5, net: 85 + i, due: monthDate(mockDate(i), 1, 10),
    status: pick(['待对账', '待发放', '已发放', '已撤销'], i) }),
  validate(data, ctx, previous) {
    ensure(!ctx.rows('channel-payouts').some((row) => row.id !== previous?.id && row.status !== '已撤销' &&
      row.attributionId === data.attributionId && row.payee === data.payee), '同一原快照与收款层级不能重复发放')
  },
  actions: [
    { label: '复核月度分成、发票与退佣', from: ['待对账'], fields: [date('month', '本次结算月内日期'), proof()], run: (row, input, ctx) => {
      const attribution = record(ctx, 'channel-attributions', row.attributionId, '归因快照')
      ensure(['已计提', '部分冲回', '已冲回'].includes(attribution.status), '订单必须有效签收和计提')
      const columns = ['seller', 'manager', 'enterprise', 'director', 'promotion']
      const payeeIndex = [...ROLES, '站外推广方'].indexOf(row.payee as typeof ROLES[number] | '站外推广方')
      const key = columns[payeeIndex]
      ensure(key, '收款层级错误')
      const subject = attribution[['memberId', 'managerId', 'partnerId', 'directorId'][payeeIndex] || '']
      if (subject) {
        const member = record(ctx, 'channel-members', subject, '原收益人')
        ensure(!member.payoutBlocked && member.status !== '违规清退', '该成员已有暂扣或清退裁决，需按案件处理')
      }
      const targetMonth = dayValue(input.month).slice(0, 7)
      const gross = cents(attribution[key] || 0)
      const reversal = ctx.rows('channel-reversals').filter((entry) => entry.attributionId === attribution.id &&
        String(entry.due).startsWith(targetMonth) && entry.status === '已冲回').reduce((sum, entry) => sum + Math.round(Number(entry[key] || 0) * 100), 0)
      const net = gross + reversal - cents(row.tax || 0)
      ensure(net > 0 && /^\d{4}$/.test(String(row.account).trim()), '核对后无可发放金额或账户尾号错误')
      mark(ctx, 'channel-payouts', row, '待发放', { ...input, gross: yuan(gross), reversal: yuan(reversal), net: yuan(net), due: attribution.payoutDue })
    }},
    { label: '登记模拟发放到账', from: ['待发放'], fields: [proof('纳税、出纳及收款回执')], run: (row, input, ctx) =>
      mark(ctx, 'channel-payouts', row, '已发放', { receipt: input.proof }) },
    { label: '撤销未发放款项', from: ['待对账', '待发放'], fields: [proof()], run: (row, input, ctx) =>
      mark(ctx, 'channel-payouts', row, '已撤销', input) }
  ]
}

const appeals: Resource = {
  slug: 'channel-appeals', title: '渠道红线、申诉及追偿', initial: '待告知', hideEdit: true, hideDelete: true,
  statuses: ['待告知', '申诉期', '待裁决', '待执行', '已执行'],
  fields: [
    memberRef(), choice('reason', '红线类型', ['假货或三无', '临期异常', '私收及线下交易', '跨区窜货', '虚假新客刷单', '诱导扫码及私分', '泄露机密'], { table: true }),
    date('occurred', '案件核实日期'), proof('草案与证据编号'), date('noticeDue', '五工作日告知截止', { readonly: true }),
    date('appealDue', '五工作日申诉截止', { readonly: true }), date('decisionDue', '十工作日裁决截止', { readonly: true, table: true }),
    note('decision', '裁决和执行记录', { readonly: true, required: false })
  ],
  seed: (i) => ({ title: '渠道风控案件 ' + seq(i), memberId: related('channel-members', i),
    reason: pick(['假货或三无', '虚假新客刷单', '跨区窜货', '泄露机密'], i), occurred: mockDate(i),
    proof: 'QDS-' + seq(i), noticeDue: workingAfter(mockDate(i), 5), appealDue: workingAfter(mockDate(i), 10),
    decisionDue: workingAfter(mockDate(i), 20), status: pick(['待告知', '申诉期', '待裁决', '待执行', '已执行'], i) }),
  actions: [
    { label: '书面告知并记录签收', from: ['待告知'], fields: [date('served', '被申诉人收到告知日'), proof('送达回执')], run: (row, input, ctx) => {
      const served = dayValue(input.served)
      const noticeDue = workingAfter(row.occurred, 5)
      ensure(served >= dayValue(row.occurred), '送达日期不可先于案件核实日期')
      mark(ctx, 'channel-appeals', row, '申诉期', { ...input, noticeDue, appealDue: workingAfter(served, 5), noticeLate: served > noticeDue })
    }},
    { label: '收到书面申诉', from: ['申诉期'], fields: [date('filed', '申诉收到日'), proof('申诉及证据附件')], run: (row, input, ctx) => {
      const filed = dayValue(input.filed)
      ensure(filed >= dayValue(row.served) && filed <= dayValue(row.appealDue), '须在告知后五个工作日内提出申诉')
      mark(ctx, 'channel-appeals', row, '待裁决', { ...input, decisionDue: workingAfter(filed, 10) })
    }},
    { label: '作出书面裁决', from: ['申诉期', '待裁决'], fields: [
      choice('outcome', '裁决措施', ['解除', '暂扣分成', '降级', '清退追偿']), note('decision', '裁决、损失与送达依据'), proof()
    ], run: (row, input, ctx) => {
      if (row.status === '申诉期') ensure(dayValue(ctx.now) > dayValue(row.appealDue), '申诉期尚未结束')
      mark(ctx, 'channel-appeals', row, '待执行', { ...input,
        decisionLate: Boolean(row.decisionDue && dayValue(ctx.now) > dayValue(row.decisionDue)) })
    }},
    { label: '执行并归档裁决', from: ['待执行'], fields: [proof('冻结、清退、追偿或解除的执行档案')], run: (row, input, ctx) => {
      const member = record(ctx, 'channel-members', row.memberId, '受处分成员')
      if (row.outcome === '清退追偿') ctx.update('channel-members', member.id, { status: '违规清退', left: dayValue(ctx.now) })
      if (row.outcome === '暂扣分成') ctx.update('channel-members', member.id, { status: '停权', payoutBlocked: true })
      if (row.outcome === '降级') {
        const current = ROLES.indexOf(member.level as typeof ROLES[number])
        ctx.update('channel-members', member.id, { level: ROLES[Math.max(0, current - 1)] })
      }
      mark(ctx, 'channel-appeals', row, '已执行', input)
    }}
  ]
}

export const channelResources = [citiesResource, cityPledges, members, assessments, rules, codes, attributions, promotions, reversals, payouts, appeals]
