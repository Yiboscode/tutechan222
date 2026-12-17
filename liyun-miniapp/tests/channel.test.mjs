import test from 'node:test';
import assert from 'node:assert/strict';
import { calculateAllocation, createChannelStore, evaluateChannel } from '../mock/channel.js';

test('signed business order assigns each tier its rate and retains a missing tier', () => {
  const result = calculateAllocation({
    amount: '100',
    signed: true,
    eligibleMember: true,
    levels: [true, false, true, true],
  });
  assert.deepEqual(
    result.shares.map(({ amount }) => amount),
    [600, 0, 300, 150],
  );
  assert.equal(result.platform, 950);
  assert.equal(result.gmv, 10000);
});

test('external code applies to new customers and a protected repeat keeps business ownership', () => {
  const input = { amount: 100, signed: true, eligibleMember: true, validCode: true };
  const newOrder = calculateAllocation({ ...input, newCustomer: true });
  assert.equal(newOrder.promotion, 1500);
  assert.equal(newOrder.platform, 500);
  assert.equal(newOrder.gmv, 10000);
  assert.equal(
    newOrder.shares.reduce((total, { amount }) => total + amount, 0),
    0,
  );
  const repeat = calculateAllocation({ ...input, newCustomer: false, protectedRepeat: true });
  assert.equal(repeat.promotion, 0);
  assert.deepEqual(
    repeat.shares.map(({ amount }) => amount),
    [600, 450, 300, 150],
  );
  assert.equal(calculateAllocation({ ...input, signed: false }).gmv, 0);
});

test('an active city grant is unique, and a reported member is available after reload', () => {
  const values = new Map();
  const storage = {
    getStorageSync: (key) => values.get(key),
    setStorageSync: (key, value) => values.set(key, structuredClone(value)),
  };
  const api = createChannelStore(storage, () => '2026-12-08T01:00:00.000Z');
  const input = {
    city: '常德市',
    agent: '样例代理',
    startsOn: '2026-12-08',
    endsOn: '2029-12-07',
    active: true,
  };
  const city = api.saveGrant(input);
  assert.throws(() => api.saveGrant(input), /有效城市授权/);
  const member = api.saveMember({
    grantId: city.id,
    name: '演示成员',
    role: '业务员',
    district: '武陵区',
    joinedOn: '2026-12-08',
    reported: true,
  });
  assert.equal(createChannelStore(storage).read().members[0].id, member.id);
  api.setGrantActive(city.id, false);
  assert.equal(api.read().grants.find(({ id }) => id === city.id).active, false);
});

test('city 60 percent boundary and channel promotion thresholds are evaluated independently', () => {
  assert.equal(
    evaluateChannel({ tier: 1, achieved: 5, previous: 59, current: 60, retentionLine: 70 })
      .qualified,
    true,
  );
  const strict = evaluateChannel({
    tier: 1,
    strict: true,
    achieved: 5,
    previous: 59,
    current: 58,
    retentionLine: 60,
  });
  assert.equal(strict.qualified, false);
  assert.equal(strict.rectify, true);
  assert.equal(strict.downgrade, true);
});

test('disabling a local promotion blocks external attribution and preserves GMV', () => {
  const values = new Map();
  const storage = {
    getStorageSync: (key) => values.get(key),
    setStorageSync: (key, value) => values.set(key, structuredClone(value)),
  };
  const api = createChannelStore(storage);
  api.setPromotionActive(false);
  const form = {
    amount: 100,
    signed: true,
    newCustomer: true,
    validCode: true,
    eligibleMember: false,
  };
  const saved = api.saveAllocation(form);
  assert.equal(saved.promotion, 0);
  assert.equal(saved.gmv, 10000);
  assert.equal(createChannelStore(storage).read().promotionActive, false);
});

test('city and channel use their own quarter attainment values', () => {
  const result = evaluateChannel({
    tier: 0,
    achieved: 10,
    previous: 59,
    current: 58,
    channelPrevious: 72,
    channelCurrent: 71,
    retentionLine: 65,
  });
  assert.equal(result.rectify, true);
  assert.equal(result.downgrade, false);
});
