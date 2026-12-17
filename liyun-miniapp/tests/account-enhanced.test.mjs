import test from 'node:test';
import assert from 'node:assert/strict';
import {
  ACCOUNT_KEY,
  REWARDS,
  SELECTED_ADDRESS_KEY,
  code39Bars,
  createAccountStore,
} from '../mock/account.js';

function fixture() {
  const values = new Map();
  const storage = {
    getStorageSync: (key) => values.get(key),
    setStorageSync: (key, value) => values.set(key, structuredClone(value)),
    removeStorageSync: (key) => values.delete(key),
  };
  const now = () => '2026-12-08T01:00:00.000Z';
  return { values, storage, store: createAccountStore(storage, now), now };
}

test('address fields persist and checkout receives a complete legacy detail string', () => {
  const { store, values, storage, now } = fixture();
  const base = { name: '张同学', phone: '13800000000', detail: '清溪路 10 号' };
  const address = store.saveAddress({
    ...base,
    province: '湖南省',
    city: '张家界市',
    district: '永定区',
    door: '2 栋 101',
    postalCode: '427000',
  });
  store.selectAddress(address.id);
  assert.deepEqual(values.get(SELECTED_ADDRESS_KEY), {
    id: address.id,
    name: base.name,
    phone: base.phone,
    detail: '湖南省张家界市永定区清溪路 10 号 2 栋 101',
  });
  assert.equal(createAccountStore(storage, now).read().addresses[0].postalCode, '427000');
  assert.throws(() => store.saveAddress({ ...base, postalCode: '4270' }), /邮政编码/);
});

test('local binding verification and consent events survive reopening the account', () => {
  const { store, storage, now } = fixture();
  assert.throws(() => store.bindDemoPhone('13900000000', '000000'), /验证码/);
  const code = store.issueDemoPhoneCode('13900000000');
  const updated = store.bindDemoPhone('13900000000', code);
  assert.equal(updated.phone, '13900000000');
  assert.equal(updated.phoneVerifiedAt, now());
  assert.throws(() => store.bindDemoPhone('13900000000', code), /验证码/);
  store.setAgreement('terms', true);
  store.setAgreement('terms', false);
  const reloaded = createAccountStore(storage, now).read();
  assert.equal(reloaded.agreements.terms, false);
  assert.deepEqual(
    reloaded.agreementHistory.map(({ accepted }) => accepted),
    [false, true],
  );
});

test('there are five pure points exchanges and coupon use persists only once', () => {
  const { store, storage, now } = fixture();
  assert.equal(REWARDS.filter(({ group, art }) => group === 'free' && art).length, 5);
  const coupon = store.redeem('coupon-10');
  assert.equal(store.useDemoCoupon(coupon.id).status, 'used');
  assert.throws(() => store.useDemoCoupon(coupon.id), /不可使用/);
  assert.equal(
    createAccountStore(storage, now)
      .read()
      .coupons.find(({ id }) => id === coupon.id).status,
    'used',
  );
});

test('Code39 includes narrow gaps, guard symbols and explicit quiet zones', () => {
  const bars = code39Bars('A');
  assert.equal(bars.length, 31);
  assert.deepEqual(bars[0], { black: false, width: 10 });
  assert.deepEqual(bars.at(-1), { black: false, width: 10 });
  assert.deepEqual(bars.slice(1, 10), bars.slice(21, 30));
  assert.deepEqual(
    bars.slice(11, 20).map(({ width }) => width),
    [2, 1, 1, 1, 1, 2, 1, 1, 2],
  );
  assert.equal(code39Bars('LY-START-0108').filter(({ black }) => black).length, 75);
  assert.deepEqual(code39Bars('无效'), []);
});

test('member welcome coupons are issued once without changing balance or growth', () => {
  const { store } = fixture();
  const before = store.read();
  const claimed = store.claimMemberOffer('member-10');
  assert.equal(claimed.status, 'unused');
  assert.equal(claimed.value, 10);
  assert.throws(() => store.claimMemberOffer('member-10'), /已领取/);
  assert.equal(store.read().balance, before.balance);
  assert.equal(store.read().growth, before.growth);
});
