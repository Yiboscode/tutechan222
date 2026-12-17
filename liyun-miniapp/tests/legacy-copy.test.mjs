import assert from 'node:assert/strict';
import test from 'node:test';
import { ACCOUNT_KEY, createAccountStore } from '../mock/account.js';
import { CHANNEL_KEY, createChannelStore } from '../mock/channel.js';
import { createShop } from '../mock/shop.js';
import { createWaterStore, waterActors, waterStores } from '../mock/water.js';

function localStorage() {
  const values = new Map();
  return {
    getStorageSync: (key) => values.get(key),
    setStorageSync: (key, value) => values.set(key, value),
  };
}

test('已保存的系统账本标题和券规则只在展示时更新', () => {
  const storage = localStorage();
  const account = createAccountStore(storage);
  const saved = account.read();
  saved.profile.nickname = '清泉演示用户';
  saved.balanceLedger = [{ id: 'recharge-0001', title: '余额充值演示' }];
  saved.growthLedger = [{ id: 'recharge-0001', title: '充值演示' }];
  saved.coupons[0].rule = '精选商品可用。此券码供本地交互演示。';
  saved.coupons.push({
    id: 'LY-0002', offerId: 'member-5', status: 'unused',
    rule: '精选商品无门槛，领取后 30 天内可演示使用。',
  });
  storage.setStorageSync(ACCOUNT_KEY, saved);

  const displayed = account.read();
  assert.equal(displayed.balanceLedger[0].title, '余额模拟充值');
  assert.equal(displayed.growthLedger[0].title, '模拟充值');
  assert.deepEqual(displayed.coupons.map(({ rule }) => rule), [
    '精选商品可用。此券码仅供本机模拟使用。',
    '精选商品无门槛，领取后 30 天内可模拟使用。',
  ]);
  assert.equal(displayed.profile.nickname, '清泉演示用户');
  assert.equal(account.useDemoCoupon('welcome-coupon').rule, displayed.coupons[0].rule);
  assert.equal(storage.getStorageSync(ACCOUNT_KEY).coupons[0].rule, saved.coupons[0].rule);
  assert.equal(storage.getStorageSync(ACCOUNT_KEY).balanceLedger[0].title, saved.balanceLedger[0].title);
});

test('渠道旧默认名称只应用于匹配固定 ID 的旧值', () => {
  const storage = localStorage();
  const channel = createChannelStore(storage);
  const saved = channel.read();
  saved.grants[0].agent = '演示城市代理';
  saved.members[0].name = '演示业务员';
  saved.members.push({ ...saved.members[0], id: 'member-0001' });
  storage.setStorageSync(CHANNEL_KEY, saved);

  const displayed = channel.read();
  assert.equal(displayed.grants[0].agent, '模拟城市代理');
  assert.deepEqual(displayed.members.map(({ name }) => name), ['模拟业务员', '演示业务员']);
  assert.equal(channel.setGrantActive('city-demo', false).agent, '模拟城市代理');
  assert.equal(storage.getStorageSync(CHANNEL_KEY).grants[0].agent, '演示城市代理');
  assert.equal(storage.getStorageSync(CHANNEL_KEY).members[0].name, '演示业务员');
});

test('订单旧状态历史按完整句子显示且不回写记录', () => {
  const storage = localStorage();
  const shop = createShop({ get: storage.getStorageSync, set: storage.setStorageSync });
  const messages = [
    '付款成功，电子水卡已发放（演示）', '付款成功（演示）',
    '包裹已发出（演示）', '已提交售后申请（演示）', '已确认收货',
  ];
  const note = '付款成功（演示）';
  const order = {
    id: 'old-order', draftId: 'old-draft', status: 'processing', note,
    history: messages.map((message, at) => ({ message, at })),
  };
  storage.setStorageSync('liyun:shop-orders', [order]);

  const expected = [
    '模拟付款成功，电子水卡已发放', '模拟付款成功',
    '包裹已发出（模拟）', '已提交售后申请（模拟）', '已确认收货',
  ];
  assert.deepEqual(shop.orders()[0].history.map(({ message }) => message), expected);
  assert.equal(shop.order(order.id).note, note);
  assert.equal(shop.submit('old-draft').history[0].message, expected[0]);
  assert.equal(shop.transition(order.id, 'advance').history[0].message, expected[0]);
  assert.deepEqual(storage.getStorageSync('liyun:shop-orders')[0].history.slice(0, 5), order.history);
});

test('旧订水订单及发放票据显示更新后的商品名并保留地址原文', () => {
  const storage = localStorage();
  const water = createWaterStore(storage, () => 1_800_000_000_000);
  const outlet = waterStores[0];
  const manager = waterActors.find(({ role }) => role === 'admin');
  const merchant = waterActors.find(({ storeId }) => storeId === outlet.id);
  const customer = 'legacy-water-customer';
  const oldTitle = '澧沄桶装水（演示）';
  const title = '澧沄桶装水（模拟）';
  const order = water.placeOrder({
    customer, storeId: outlet.id, productId: 'water-125', quantity: 1,
    address: '澧水社区演示地址 101',
  });
  water.issueElectronic(manager, { customer, storeId: outlet.id, productId: 'water-125', quantity: 1 });
  const saved = storage.getStorageSync('liyun.water.v1');
  saved.orders[0].title = oldTitle;
  saved.tickets[0].title = oldTitle + ' · 发放水票';

  assert.equal(water.customerOrders(customer)[0].title, title);
  assert.equal(water.customerOrders(customer)[0].address, '澧水社区演示地址 101');
  assert.equal(water.transition(order.id, 'pay', customer).title, title);
  assert.equal(water.deliveryOrders(merchant)[0].title, title);
  assert.equal(water.customerTickets(customer)[0].title, title + ' · 发放水票');
  assert.equal(water.issuedElectronic(manager)[0].title, title + ' · 发放水票');
  const stored = storage.getStorageSync('liyun.water.v1');
  assert.equal(stored.orders[0].title, oldTitle);
  assert.equal(stored.tickets[0].title, oldTitle + ' · 发放水票');
});
