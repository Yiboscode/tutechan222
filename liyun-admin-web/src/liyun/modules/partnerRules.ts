const DAY = 86_400_000
const DEPOSIT_LIMIT = 2_000_000
export const DEMO_DAY = '2026-12-09'
export const FULL_DEPOSIT = DEPOSIT_LIMIT
const REST = new Set(['2027-01-01'])
const CHANNEL_RATES = [600, 450, 300, 150]

export function ensure(condition: unknown, message: string): asserts condition {
  if (!condition) throw new Error(message)
}

export function whole(value: unknown, label: string, minimum = 0) {
  const parsed = Number(value)
  ensure(value !== '' && value !== null && value !== undefined && Number.isSafeInteger(parsed) && parsed >= minimum, label + '无效')
  return parsed
}

export function cents(value: unknown, label = '金额') {
  ensure(/^\d{1,8}(?:\.\d{1,2})?$/.test(String(value ?? '').trim()), label + '须为非负金额，保留至多两位小数')
  const [whole, parts = ''] = String(value).trim().split('.')
  return Number(whole) * 100 + Number(parts.padEnd(2, '0'))
}

export const yuan = (amount: number) => amount / 100
export const percentage = (amount: number, bps: number) => Math.floor(amount * bps / 10000)

export function dayValue(value: unknown) {
  const raw = String(value ?? '')
  const zoned = raw.includes('T') && /(?:Z|[+-]\d{2}:\d{2})$/.test(raw)
  const parsed = zoned ? Date.parse(raw) : NaN
  const date = Number.isFinite(parsed) ? new Date(parsed + 8 * 3600_000).toISOString().slice(0, 10) : raw.slice(0, 10)
  const epoch = Date.parse(date + 'T00:00:00Z')
  ensure(/^\d{4}-\d{2}-\d{2}$/.test(date) && Number.isFinite(epoch) &&
    new Date(epoch).toISOString().startsWith(date), '请输入有效日期')
  return date
}

export function calendarAfter(value: unknown, days: number) {
  const epoch = Date.parse(dayValue(value) + 'T00:00:00Z')
  return new Date(epoch + DAY * days).toISOString().slice(0, 10)
}

export function workingAfter(value: unknown, count: number, overrides: string[] = [], holidays: string[] = []) {
  let date = dayValue(value)
  while (count > 0) {
    date = calendarAfter(date, 1)
    const weekday = new Date(date).getUTCDay()
    if (overrides.includes(date) || (!REST.has(date) && !holidays.includes(date) && weekday >= 1 && weekday <= 5)) count--
  }
  return date
}

export function monthDate(value: unknown, months: number, day?: number) {
  const start = new Date(dayValue(value) + 'T00:00:00Z')
  const result = new Date(Date.UTC(start.getUTCFullYear(), start.getUTCMonth() + months, 1))
  const max = new Date(Date.UTC(result.getUTCFullYear(), result.getUTCMonth() + 1, 0)).getUTCDate()
  result.setUTCDate(Math.min(day ?? start.getUTCDate(), max))
  return result.toISOString().slice(0, 10)
}

export function requiredText(value: unknown, label: string) {
  const text = String(value ?? '').trim()
  ensure(text, '请填写' + label)
  return text
}

export function firstSignature(value: unknown, working: string[] = [], holidays: string[] = []) {
  const raw = String(value ?? '').trim().replace(' ', 'T')
  ensure(/^\d{4}-\d{2}-\d{2}T(?:[01]\d|2[0-3]):[0-5]\d(?::[0-5]\d(?:\.\d+)?)?(?:Z|[+-]\d{2}:\d{2})?$/.test(raw),
    '请按 YYYY-MM-DD HH:mm 填写北京时间签收时间')
  dayValue(raw.slice(0, 10))
  const zoned = /(?:Z|[+-]\d{2}:\d{2})$/.test(raw)
  const epoch = zoned ? Date.parse(raw) : 0
  ensure(Number.isFinite(epoch), '签收时间或时区无效')
  const timestamp = zoned ? new Date(epoch + 8 * 3600_000).toISOString().slice(0, 16) : raw.slice(0, 16)
  const signedDay = dayValue(timestamp)
  return { timestamp, signedDay, dueDate: workingAfter(signedDay, 1, working, holidays) }
}

export function depositWithhold(balance: number, payable: number) {
  ensure(balance >= 0 && balance <= DEPOSIT_LIMIT, '质量保证金余额无效')
  return Math.min(DEPOSIT_LIMIT - balance, percentage(payable, 2000))
}

export function merchantAmounts(input: {
  mode: string
  itemPaid: number
  refund: number
  platformCoupon: number
  deductions: number
  unitCost: number
  quantity: number
  depositMode: string
  depositBalance: number
}) {
  ensure(input.refund <= input.itemPaid, '退款金额不能超过原商品实付')
  const base = input.itemPaid - input.refund
  const serviceFee = input.mode === '平台服务' ? percentage(base, 2000) : 0
  const supply = input.unitCost * input.quantity
  const gross = input.mode === '平台服务' ? base + input.platformCoupon : input.refund
    ? Math.floor(supply * base / input.itemPaid) : supply
  const beforeDeposit = Math.max(0, gross - serviceFee - input.deductions)
  const withheld = input.depositMode === '按货款扣留'
    ? depositWithhold(input.depositBalance, beforeDeposit)
    : 0
  return { base, serviceFee, gross, beforeDeposit, withheld, net: beforeDeposit - withheld }
}

export function qualityAssessment(input: { produced: string; expires: string; supplied: string }) {
  const produced = Date.parse(dayValue(input.produced))
  const expires = Date.parse(dayValue(input.expires))
  const supplied = Date.parse(dayValue(input.supplied))
  ensure(produced < expires && supplied >= produced, '生产、交付与保质日期顺序无效')
  const span = expires - produced
  const remaining = Math.max(0, expires - supplied)
  const ratio = Math.floor(remaining * 100 / span)
  const category = remaining * 3 < span ? '禁止上架' : remaining * 3 < span * 2 ? '临期复核' : '正常'
  return { ratio, category }
}

export function cityRisk(previous: number, current: number) {
  return previous < 60 && current < 60
}

export function channelAllocation(input: {
  netItems: number
  rebate?: number
  signed: boolean
  eligibleMember: boolean
  protectedRepeat: boolean
  newCustomer: boolean
  validCode: boolean
  levels: boolean[]
  exitFactor: number
}) {
  ensure((input.rebate ?? 0) <= input.netItems, '退款金额不能超过原净商品成交额')
  const base = input.signed ? input.netItems - (input.rebate ?? 0) : 0
  const group = !input.signed ? '待有效签收' : input.eligibleMember && input.protectedRepeat
    ? '原业务员保护期' : input.newCustomer && input.validCode
      ? '站外推广新客' : input.eligibleMember ? '四级渠道' : '平台自然单'
  const eligibleChain = ['原业务员保护期', '四级渠道'].includes(group)
  const shares = CHANNEL_RATES.map((rate, index) => eligibleChain && input.levels[index]
    ? percentage(percentage(base, rate), input.exitFactor)
    : 0)
  const promotion = group === '站外推广新客' ? percentage(base, 1500) : 0
  const fee = percentage(base, 2000)
  return { base, fee, group, shares, promotion, platform: fee - promotion - shares.reduce((sum, amount) => sum + amount, 0) }
}

export function promotionThreshold(level: string, strict: boolean) {
  if (level === '业务员') return 10
  if (level === '业务经理') return strict ? 10 : 5
  if (level === '企业合伙人') return strict ? 10 : 3
  throw new Error('城市总任命须通过正式城市独家授权')
}
