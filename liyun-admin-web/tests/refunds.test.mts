import assert from 'node:assert/strict'
import test from 'node:test'
import { workApi, WorkFailure } from '../src/liyun/work.ts'
import { refundDecision, type Refund } from '../src/liyun/refundDecision.ts'

test('退款申请列表和决策按方法及单号路由', async () => {
  const calls: string[] = []
  const api = workApi(() => 'csrf', async (url, options) => {
    calls.push(options?.method + ' ' + url)
    return Response.json({data:{}})
  })
  await api('/refunds?status=requested')
  await api('/refunds/rf_1/decision', { approve:false })
  await assert.rejects(api('/refunds', {}), WorkFailure)
  await assert.rejects(api('/refunds/rf_1/decision'), WorkFailure)
  assert.deepEqual(calls, ['GET /mall-api/refunds?status=requested', 'POST /mall-api/refunds/rf_1/decision'])
})
test('售后仅待审核时可决策，赔付按分并遵守订单约定', () => {
  const row = { status:'requested', type:'counterfeit', expected_compensation_cents: 2240 } as Refund
  assert.equal(refundDecision(row, true, '复核后同意', '22.40').approved_compensation_cents,2240)
  assert.throws(() => refundDecision(row,true,'复核','22.41'))
  assert.throws(() => refundDecision(row,false,' ','0'))
  assert.throws(() => refundDecision({...row,status:'refunded'},true,'复核','0'))
  assert.equal(refundDecision(row,false,'驳回','22.40').approved_compensation_cents,0)
  assert.equal(refundDecision({...row,type:'refund'},true,'普通退款','22.40').approved_compensation_cents,0)
})
