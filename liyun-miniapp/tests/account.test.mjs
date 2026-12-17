import test from 'node:test';
import assert from 'node:assert/strict';
import {
  ACCOUNT_KEY,
  SELECTED_ADDRESS_KEY,
  createAccountStore,
  parseAddress,
} from '../mock/account.js';

function setup() {
  const map = new Map();
  const storage = {
    getStorageSync: (key) => map.get(key),
    setStorageSync: (key, value) => map.set(key, structuredClone(value)),
    removeStorageSync: (key) => map.delete(key),
  };
  return { map, storage, store: createAccountStore(storage, () => '2026-12-08T01:00:00.000Z') };
}

test('choosing, editing and removing an address keeps checkout storage in sync', () => {
  const { store, map, storage } = setup();
  const first = store.saveAddress({
    name: '陈同学',
    phone: '13800000000',
    detail: '永定区清溪路 10 号',
  });
  const second = store.saveAddress({
    name: '李同学',
    phone: '13900000000',
    detail: '武陵源区溪谷路 6 号',
    isDefault: true,
  });
  assert.equal(store.read().addresses.find((address) => address.id === first.id).isDefault, false);
  assert.equal(store.read().addresses.find((address) => address.id === second.id).isDefault, true);
  store.selectAddress(first.id);
  assert.deepEqual(map.get(SELECTED_ADDRESS_KEY), {
    id: first.id,
    name: first.name,
    phone: first.phone,
    detail: first.detail,
  });
  const persisted = createAccountStore(storage);
  persisted.saveAddress({ ...first, detail: '永定区清溪路 11 号' });
  assert.equal(map.get(SELECTED_ADDRESS_KEY).detail, '永定区清溪路 11 号');
  persisted.removeAddress(first.id);
  assert.equal(map.has(SELECTED_ADDRESS_KEY), false);
});

test('points redemption transfers points to a local coupon and prevents duplicates', () => {
  const { store, map, storage } = setup();
  const initial = store.read().points;
  const result = store.redeem('coupon-10');
  assert.equal(store.read().points, initial - 1000);
  assert.equal(store.read().pointsLedger[0].delta, -1000);
  assert.equal(store.read().coupons[0].code, result.code);
  assert.throws(() => store.redeem('coupon-10'), /已兑换/);
  assert.throws(() => store.redeem('water-case'), /积分不足/);
  assert.equal(map.get(ACCOUNT_KEY).points, initial - 1000);
  assert.equal(createAccountStore(storage).read().coupons[0].code, result.code);
});

test('invalid phone leaves address book and checkout snapshot untouched', () => {
  const { store, map } = setup();
  assert.throws(
    () => store.saveAddress({ name: '王同学', phone: '123', detail: '永定区龙门街' }),
    /手机号/,
  );
  assert.deepEqual(store.read().addresses, []);
  assert.equal(map.has(SELECTED_ADDRESS_KEY), false);
});

test('balance demo records growth and never takes reward points', () => {
  const { store } = setup();
  const before = store.read();
  assert.equal(store.demoRecharge(33.5), 3350);
  assert.equal(store.read().growth, before.growth + 33);
  assert.equal(store.read().points, before.points);
  assert.equal(store.read().balanceLedger[0].amount, 3350);
  assert.equal(store.read().growthLedger[0].id, store.read().balanceLedger[0].id);
});

test('promotion submission requires consent and persists one application per role', () => {
  const { store, storage } = setup();
  const payload = { name: '陈同学', phone: '13800000000', role: 'leader' };
  assert.throws(() => store.applyForPromotion(payload), /请先阅读/);
  const record = store.applyForPromotion({ ...payload, accepted: true });
  assert.equal(record.status, 'pending');
  assert.equal(createAccountStore(storage).read().applications[0].id, record.id);
  assert.throws(() => store.applyForPromotion({ ...payload, accepted: true }), /已提交/);
});

test('paste recognition fills a phone and address without saving automatically', () => {
  assert.deepEqual(
    parseAddress('收货人：陈同学，手机号：13800000000\n地址：湖南省张家界市永定区绿水巷 10 号'),
    {
      name: '陈同学',
      phone: '13800000000',
      detail: '湖南省张家界市永定区绿水巷 10 号',
    },
  );
  assert.throws(() => parseAddress('湖南省张家界市永定区绿水巷 10 号'), /未识别/);
});
