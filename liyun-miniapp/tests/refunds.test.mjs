import test from 'node:test';
import assert from 'node:assert/strict';
import { canRefund, refundRequest } from '../pages/liyun-work/refunds.js';

test('售后只开放可退状态，同一申请驳回后才能重提', () => {
  const order = { status: 'shipped', kind: 'water' };
  for (const status of ['requested', 'approved', 'processing', 'refunded'])
    assert.equal(canRefund({...order, refund:{status}}), false);
  assert.equal(canRefund({...order, refund:{status:'rejected'}}), true);
  assert.equal(canRefund({...order, kind:'gift'}), false);
  for (const kind of ['goods', 'water', 'ticket']) {
    for (const status of ['pending_payment', 'cancelled', 'refund_pending', 'refunded']) {
      const closed = { kind, status, ticket: {remaining: 1} };
      assert.equal(canRefund(closed), false);
      assert.throws(() => refundRequest(closed, 'refund', '不能重复申请'));
    }
  }
  assert.throws(() => refundRequest(order,'refund',' '));
  assert.deepEqual(refundRequest(order,'counterfeit',' 有异味 '), {type:'counterfeit',reason:'有异味'});
});

test('水票可以退未核销或冻结的部分，已全部核销不展示申请', () => {
  const order = { kind:'ticket', status:'paid', ticket:{ remaining:0, frozen:2 } };
  assert.equal(canRefund(order), true);
  const partial = {...order, ticket:{quantity:3,redeemed:2,remaining:1}};
  assert.equal(canRefund(partial), true);
  assert.deepEqual(refundRequest(partial,'refund','仅退余票'), {type:'refund',reason:'仅退余票'});
  const finished = {...partial, status:'refunded', ticket:{quantity:3,redeemed:2,remaining:0,voided:1},
    refund:{status:'refunded',amount_cents:1200}};
  assert.equal(canRefund(finished), false);
  assert.throws(() => refundRequest(finished,'refund','重复退票'));
  assert.equal(canRefund({...order,ticket:{remaining:0}}), false);
  assert.throws(() => refundRequest(order,'counterfeit','核对'));
  assert.deepEqual(refundRequest(order,'refund','未使用'), {type:'refund',reason:'未使用'});
});
