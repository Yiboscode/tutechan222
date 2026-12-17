import { test } from 'node:test';
import assert from 'node:assert/strict';
import {
  CODE_TYPES,
  makeCode,
  previewFor,
  createPromotion,
  summarize,
  matchPeople,
} from '../mock/promotion.js';

const now = Date.parse('2026-12-14T10:20:00+08:00');
const member = 'LYZP0108';

function device() {
  const entries = new Map();
  return {
    entries,
    getStorageSync: (key) => entries.get(key),
    setStorageSync: (key, value) => entries.set(key, structuredClone(value)),
    removeStorageSync: (key) => entries.delete(key),
  };
}

test('三种推广码有独立的模拟标识，公司码不含推广人，非模拟码无法触发预览', () => {
  assert.deepEqual(
    CODE_TYPES.map((kind) => kind.label),
    ['客户码', '推荐码', '公司码'],
  );
  const payloads = CODE_TYPES.map(({ id }) => makeCode(id, member));
  assert.equal(new Set(payloads).size, 3);
  for (const item of CODE_TYPES) {
    const value = makeCode(item.id, member);
    assert.doesNotMatch(value, /https?:|mall-api|sales_code|referral_code|[csr]=/i);
    assert.equal(previewFor(value, member).id, item.id);
    assert.equal(previewFor(value, 'LYZP0002')?.id, item.id === 'company' ? 'company' : undefined);
  }
  assert.equal(makeCode('company', member), makeCode('company', 'LYZP0002'));
  assert.doesNotMatch(makeCode('company', member), /0108/);
  for (const raw of [
    '',
    's=LYZP0108',
    'r=123456',
    'LYZP0108',
    'https://invalid.test/',
    'LYZP-MOCK:X:LYZP0108',
  ]) {
    assert.equal(previewFor(raw, member), null);
  }
  assert.throws(() => makeCode('water', member));
});

test('客户确认绑定后才出现在明细里，重复确认和首单不重复计数，其他会员和团队不受影响', () => {
  const storage = device();
  const store = createPromotion(storage, member, () => now);
  const before = store.read();
  const start = summarize(before);
  assert.equal(storage.entries.size, 0);
  assert.throws(() => store.placeOrder());
  store.confirm('customer');
  store.confirm('customer');
  const pending = store.read();
  assert.equal(pending.customers.length, before.customers.length + 1);
  assert.equal(pending.customers[0].orders, 0);
  assert.equal(summarize(pending).sales, start.sales);
  store.placeOrder();
  store.placeOrder();
  const after = createPromotion(storage, member, () => now + 1000).read();
  assert.equal(after.customers[0].orders, 1);
  assert.equal(after.team.length, before.team.length);
  assert.equal(after.orders.length, before.orders.length + 1);
  assert.equal(summarize(after).sales, start.sales + after.orders[0].amount);
  assert.equal(summarize(after).monthSales, start.monthSales + after.orders[0].amount);
  assert.equal(
    createPromotion(storage, 'LYZP0010', () => now).read().customers.length,
    before.customers.length,
  );
});

test('推荐入队、公司访问和客户绑定相互独立，重置只影响本机的指定预览', () => {
  const storage = device();
  storage.entries.set('liyun:channel-v1', { keep: true });
  const store = createPromotion(storage, member, () => now);
  const seed = store.read();
  store.confirm('company');
  assert.equal(storage.entries.size, 1);
  assert.deepEqual(store.read(), seed);
  assert.throws(() => store.confirm('other'));
  store.confirm('referral');
  store.confirm('referral');
  assert.equal(store.read().team.length, seed.team.length + 1);
  assert.deepEqual(store.read().customers, seed.customers);
  store.confirm('customer');
  store.placeOrder();
  store.reset('customer');
  assert.deepEqual(store.read().orders, seed.orders);
  assert.equal(store.read().team.length, seed.team.length + 1);
  store.reset('referral');
  assert.deepEqual(store.read(), seed);
  assert.deepEqual(storage.entries.get('liyun:channel-v1'), { keep: true });
});

test('推广汇总和客户、订单明细对账，按北京时间跨年归集，可查姓名与尾号', () => {
  const storage = device();
  const store = createPromotion(storage, member, () => now);
  store.confirm('customer');
  store.placeOrder();
  const data = store.read();
  const total = summarize(data);
  assert.equal(total.trend.length, 6);
  assert.equal(total.trend.at(-1).amount, total.monthSales);
  assert.equal(
    total.sales,
    data.customers.reduce((sum, row) => sum + row.sales, 0),
  );
  assert.equal(
    total.orders,
    data.customers.reduce((sum, row) => sum + row.orders, 0),
  );
  assert.equal(
    total.commission,
    data.orders.reduce((sum, row) => sum + row.commission, 0),
  );
  assert.equal(
    matchPeople(data.customers, ' ' + data.customers[0].name + ' ')[0].id,
    data.customers[0].id,
  );
  assert.equal(matchPeople(data.team, data.team[0].phone.slice(-4))[0].id, data.team[0].id);
  assert.deepEqual(matchPeople(data.team, '不存在'), []);
  const next = createPromotion(storage, member, () => Date.parse('2026-12-31T16:01:00Z')).read();
  assert.equal(summarize(next).trend.at(-1).month, '2027-01');
  assert.equal(next.customers.find((c) => c.id === data.customers[0].id).joined, '2026-12-14');
  assert.equal(
    summarize(next).monthSales,
    next.orders.filter((o) => o.day.startsWith('2027-01')).reduce((s, o) => s + o.amount, 0),
  );
});
