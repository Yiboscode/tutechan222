import { toCents } from './work.ts'

export interface Refund {
  id: string
  order_id: string
  order_number: string
  status: string
  type: string
  created_at: number
  reason: string
  note?: string
  original_total_cents: number
  amount_cents: number
  expected_compensation_cents?: number
  approved_compensation_cents: number
}

export const refundStates: Record<string, string> = {
  requested: '待审核', rejected: '已驳回', approved: '已通过，待退款',
  processing: '渠道处理中', refunded: '已退款',
}

export function refundDecision(row: Refund, approve: boolean, note: string, compensation: string) {
  if (row.status !== 'requested') throw new Error('当前申请已处理，请刷新列表')
  if (!note.trim() || note.trim().length > 2000) throw new Error('请填写 1 至 2000 字处理意见')
  let cents = 0
  if (approve && row.type === 'counterfeit') {
    try { cents = toCents(compensation) }
    catch { throw new Error('请核对赔偿金额，最多保留两位小数') }
    if (cents > (row.expected_compensation_cents ?? 0)) throw new Error('赔偿金额超过订单约定')
  }
  return { approve, note: note.trim(), approved_compensation_cents: cents }
}
