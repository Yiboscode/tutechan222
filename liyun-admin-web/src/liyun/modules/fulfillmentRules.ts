import type { Cell } from '../model.ts'

export function requireValue(condition: unknown, message: string): asserts condition {
  if (!condition) throw new Error(message)
}

export function textValue(value: Cell, label: string) {
  const text = String(value ?? '').trim()
  requireValue(text, '请填写' + label)
  return text
}

export function numberValue(value: Cell, label: string, minimum = 0) {
  const parsed = Number(value)
  requireValue(value !== null && value !== undefined && value !== '' && Number.isFinite(parsed) && parsed >= minimum, label + '必须为有效数字')
  return parsed
}

export function units(value: Cell, label: string, minimum = 1) {
  const parsed = numberValue(value, label, minimum)
  requireValue(Number.isSafeInteger(parsed), label + '必须为整数')
  return parsed
}

export function yuanToCents(value: Cell) {
  const parsed = numberValue(value, '金额')
  const cents = Math.round(parsed * 100)
  requireValue(Number.isSafeInteger(cents) && Math.abs(parsed * 100 - cents) < 0.000001, '金额最多保留两位小数')
  return cents
}

export function assertDeliveryStage(
  job: { stage: number; rider: string; exceptionState: string },
  requestedStage: number,
  rider?: string,
) {
  requireValue(job.stage + 1 === requestedStage, '请按业务顺序办理当前配送步骤')
  requireValue(job.exceptionState !== '待处理', '请由主管处理当前异常后再继续配送')
  if (rider !== undefined) requireValue(job.rider && job.rider === rider, '仅当前指派的骑手可提交配送凭证')
}

export function locationPoint(value: Cell) {
  const parts = String(value ?? '').trim().split(/[，,]/).map((part) => part.trim())
  const [lat, lng] = parts.map(Number)
  requireValue(
    parts.length === 2 && parts.every(Boolean) && Number.isFinite(lat) && Number.isFinite(lng) &&
      Math.abs(lat!) <= 90 && Math.abs(lng!) <= 180,
    '填写有效定位坐标，格式为纬度, 经度',
  )
  return lat!.toFixed(5) + ', ' + lng!.toFixed(5)
}

export function calculateInventory(onHand: number, locked: number, onHandDelta: number, lockedDelta: number) {
  const quantity = onHand + onHandDelta
  const reserved = locked + lockedDelta
  requireValue(
    [onHand, locked, onHandDelta, lockedDelta, quantity, reserved].every(Number.isSafeInteger) &&
      quantity >= 0 && reserved >= 0 && reserved <= quantity,
    '库存不足，不能使结存或预留为负，也不能占用其他订单预留',
  )
  return { quantity, reserved }
}

export function takeWaterBalance(remaining: number, quantity: number, status: string, expiration: string, now: number) {
  requireValue(status === '可用', '当前票券状态不可核销或退款')
  requireValue(Number.isSafeInteger(quantity) && quantity > 0, '本次数量必须是正整数')
  requireValue(Number.isSafeInteger(remaining) && remaining >= quantity, '超过剩余可用余额')
  if (expiration) {
    const expiresAt = Date.parse(expiration.length === 10 ? expiration + 'T23:59:59.999+08:00' : expiration)
    requireValue(Number.isFinite(expiresAt) && expiresAt >= now, '票券已过期')
  }
  return remaining - quantity
}

export function normalizeWaterCode(value: Cell) {
  const code = String(value ?? '').trim().replace(/^(?:[hte]=)/i, '').toUpperCase()
  requireValue(/^(?:TY\d{8,}|[PE]-[A-Z0-9-]{3,64})$/.test(code), '请输入有效的水票编号或核销码')
  return code
}

export function reconciliationFee(distance: number, baseCents: number, perKmCents: number, deductionCents: number) {
  requireValue(
    Number.isFinite(distance) && distance >= 0 &&
      [baseCents, perKmCents, deductionCents].every((value) => Number.isSafeInteger(value) && value >= 0),
    '请核对实际里程及结算金额',
  )
  const amount = Math.round(baseCents + distance * perKmCents - deductionCents)
  requireValue(Number.isSafeInteger(amount) && amount >= 0, '扣款不可超过配送费金额')
  return amount
}

