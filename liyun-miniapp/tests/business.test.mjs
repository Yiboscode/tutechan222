import test from 'node:test';
import assert from 'node:assert/strict';
import * as business from '../mock/business.js';

const storage = () => {
  const state = new Map();
  return {
    getStorageSync: (key) => state.get(key),
    setStorageSync: (key, value) => state.set(key, value),
  };
};
const time = () => Date.parse('2026-12-04T08:00:00Z');
const supply = { mode: 'supply', product: '莓茶 250g', evidence: '采购单 DEMO-01', unitCost: 2400 };
const service = { mode: 'service', product: '饮用水 18.9L', evidence: '入驻确认 DEMO-02' };

function setup() {
  const memory = storage();
  return { memory, flow: business.createMerchantBusiness(memory, time) };
}
function approve(flow, input) {
  return flow.reviewContract(flow.submitContract(input).id, true);
}

test('商家档案、两种按商品互斥的合同模式与证照/抽检状态可在重载保留', () => {
  const { memory, flow } = setup();
  flow.saveProfile({ name: '清泉演示商家', contact: '样例联系人', phone: '13800000000' });
  const a = approve(flow, supply);
  const b = approve(flow, service);
  assert.equal(a.freightBy, 'platform');
  assert.equal(a.unitCost, 2400);
  assert.equal(b.freightBy, 'merchant');
  assert.equal(b.serviceBps, 2000);
  assert.throws(() => flow.submitContract({ ...service, product: supply.product }), /已有/);
  const license = flow.submitLicense({
    type: 'license',
    number: 'DEMO-0001',
    expiry: '2027-06-30',
  });
  flow.reviewLicense(license.id, true);
  const batch = flow.submitInspection({
    contractId: a.id,
    lot: 'B101',
    sampleDate: '2026-12-04',
    report: '质检参考号 101',
  });
  assert.throws(
    () =>
      flow.submitInspection({
        contractId: a.id,
        lot: 'B101',
        sampleDate: '2026-12-04',
        report: '重复',
      }),
    /已有抽检记录/,
  );
  flow.reviewInspection(batch.id, false, '标签待整改');
  const current = business.createMerchantBusiness(memory, time).read();
  assert.equal(current.profile.name, '清泉演示商家');
  assert.equal(current.licenses[0].status, 'approved');
  assert.equal(current.inspections[0].status, 'failed');
  assert.equal(current.inspections[0].product, supply.product);
});

test('首次有效签收触发按单结算，T+1 跳过节假日，服务费不计运费和平台券', () => {
  const { flow } = setup();
  const item = approve(flow, service);
  assert.equal(business.workingDateAfter('2026-12-04'), '2026-12-07');
  assert.equal(business.workingDateAfter('2026-12-31'), '2027-01-04');
  assert.throws(
    () =>
      flow.createBill({
        contractId: item.id,
        number: 'O-100',
        signedAt: '',
        signedBy: '',
        qty: 1,
        itemPaid: 10000,
      }),
    /签收/,
  );
  const record = flow.createBill({
    contractId: item.id,
    number: 'O-100',
    signedAt: '2026-12-04T21:30',
    signedBy: 'customer',
    qty: 2,
    itemPaid: 10000,
    platformCoupon: 1000,
    freight: 500,
    refunds: 2000,
    deductions: 300,
  });
  assert.equal(record.dueDate, '2026-12-07');
  assert.equal(record.serviceBase, 8000);
  assert.equal(record.fee, 1600);
  assert.equal(record.merchantBeforeDeposit, 7100);
  assert.equal(record.withheld, 1420);
  assert.equal(record.net, 5680);
  assert.equal(
    flow.createBill({
      contractId: item.id,
      number: 'O-100',
      signedAt: '2026-12-06T10:30',
      signedBy: 'courier',
      qty: 2,
      itemPaid: 10000,
    }).signedAt,
    record.signedAt,
  );
  assert.throws(() => flow.postBill(record.id, '2026-12-06'), /T\+1/);
  assert.equal(flow.postBill(record.id, '2026-12-07').posted, 5680);
});

test('保证金三路径：扣留至两万元封顶、一次缴纳需凭证、免缴需担保与审批', () => {
  const { flow } = setup();
  const item = approve(flow, supply);
  const bill = flow.createBill({
    contractId: item.id,
    number: 'L-1',
    signedAt: '2026-12-04T09:30',
    signedBy: 'locker',
    qty: 4500,
    itemPaid: 20000000,
  });
  assert.equal(bill.withheld, 2000000);
  assert.equal(
    flow.createBill({
      contractId: item.id,
      number: 'L-2',
      signedAt: '2026-12-04T10:30',
      signedBy: 'courier',
      qty: 1,
      itemPaid: 10000,
    }).withheld,
    0,
  );
  const once = setup().flow;
  const receipt = once.requestDeposit({ mode: 'once', evidence: 'DEMO-RECEIPT-001' });
  assert.equal(once.read().deposit.balance, 0);
  once.reviewDeposit(receipt.id, true);
  assert.equal(once.read().deposit.balance, 2000000);
  const waiver = setup().flow;
  assert.throws(() => waiver.requestDeposit({ mode: 'waive', reason: '首次合作' }), /担保/);
  const application = waiver.requestDeposit({
    mode: 'waive',
    reason: '演示首次合作',
    evidence: '独立担保 DEMO-01',
    expiry: '2027-06-30',
    scope: '指定商品',
  });
  assert.equal(waiver.read().deposit.mode, 'withhold');
  waiver.reviewDeposit(application.id, true);
  assert.equal(waiver.read().deposit.mode, 'waive');
  assert.equal(waiver.read().deposit.balance, 0);
});

test('免缴名单只影响审批范围内且未到期的结算单', () => {
  const { flow } = setup();
  const selected = approve(flow, supply);
  const excluded = approve(flow, service);
  const request = flow.requestDeposit({
    mode: 'waive',
    reason: '首次合作',
    evidence: '独立担保 DEMO-01',
    expiry: '2027-02-28',
    scope: supply.product,
  });
  flow.reviewDeposit(request.id, true);
  const template = { signedAt: '2026-12-04T10:30', signedBy: 'courier', qty: 1, itemPaid: 10000 };
  assert.equal(
    flow.createBill({ ...template, contractId: selected.id, number: 'W-1' }).withheld,
    0,
  );
  assert.equal(
    flow.createBill({ ...template, contractId: excluded.id, number: 'W-2' }).withheld,
    1600,
  );
  assert.equal(
    flow.createBill({
      ...template,
      signedAt: '2027-03-04T10:30',
      contractId: selected.id,
      number: 'W-3',
    }).withheld,
    480,
  );
});

test('三个工作日内提交对账争议只冻结异议金额，无争议部分可模拟记账', () => {
  const { flow } = setup();
  const item = approve(flow, supply);
  const record = flow.createBill({
    contractId: item.id,
    number: 'D-1',
    signedAt: '2026-12-04T09:30',
    signedBy: 'photo',
    qty: 10,
    itemPaid: 32000,
  });
  assert.throws(
    () =>
      flow.raiseDispute(record.id, {
        amount: 1000,
        reason: '数量有异议',
        evidence: 'DEMO-02',
        date: '2026-12-11',
      }),
    /三个工作日/,
  );
  const dispute = flow.raiseDispute(record.id, {
    amount: 5000,
    reason: '数量有异议',
    evidence: 'DEMO-02',
    date: '2026-12-08',
  });
  assert.equal(flow.postBill(record.id, '2026-12-08').posted, 14200);
  assert.equal(flow.read().bills[0].status, 'partially_posted');
  flow.resolveDispute(dispute.id, 'release', '复核签收记录一致');
  assert.equal(flow.postBill(record.id, '2026-12-09').posted, 19200);
  assert.equal(flow.read().bills[0].status, 'posted');
});
