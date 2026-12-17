import { test } from 'node:test';
import assert from 'node:assert/strict';

const module = () => import('../mock/shop.js');
const bottles = {
  id: 'bottle', name: '波浪森林 520mL', category: '瓶装水', price: 6000,
  originalPrice: 7200, stock: 3, sales: 16, specs: ['单箱', '五箱'],
};
const spring = {
  id: 'spring', name: '天源森泉 15L', category: '桶装水', price: 25000, stock: 4,
  sales: 95, specs: ['十桶'],
};
const card = {
  id: 'card', name: '电子水卡 15L', category: '水票水卡', type: 'digital',
  price: 35000, stock: 2, specs: [],
};

function persisted() {
  const map = new Map();
  return {
    get: (key) => map.get(key),
    set: (key, value) => map.set(key, structuredClone(value)),
  };
}

test('filters name and spec, category and inclusive price range before ordering by sales', async () => {
  const { filterProducts } = await module();
  const catalog = [bottles, spring, card];
  assert.deepEqual(filterProducts(catalog, { query: ' 520ml ' }).map((item) => item.id), ['bottle']);
  assert.deepEqual(filterProducts(catalog, { query: '十桶', category: '桶装水' }).map((item) => item.id), ['spring']);
  assert.deepEqual(filterProducts(catalog, { minimum: 6000, maximum: 25000, order: 'sales' }).map((item) => item.id), ['spring', 'bottle']);
  assert.deepEqual(filterProducts(catalog, { order: 'price-desc', type: 'digital' }).map((item) => item.id), ['card']);
});

test('catalog separates capacity paths and keeps digital listing types independent', async () => {
  const { catalogGroups, filterProducts, productType, productVolume } = await module();
  const small = { ...spring, id: 'small-barrel', name: '澧沄 4 升', volumeMl: 4000 };
  const mid = { ...spring, id: 'mid-barrel', name: '澧沄 12.5 L' };
  const ticket = { ...card, id: 'ticket', kind: 'water_card', volumeMl: 15000 };
  const coupon = { ...card, id: 'coupon', filterType: 'paid_coupon', type: undefined };
  const imported = { ...bottles, id: 'imported', filterType: 'overseas' };
  const catalog = [spring, bottles, mid, small, ticket, coupon, imported];
  assert.equal(productVolume(mid), 12500);
  assert.equal(productVolume({ name: '试饮装 330 毫升' }), 330);
  assert.equal(productVolume({ name: '蜂蜜 520g' }), 0);
  const barrel = catalogGroups(catalog).find((entry) => entry.key === '桶装水');
  assert.deepEqual(barrel.volumes.map(({ key, label }) => [key, label]), [[4000, '4 L'], [12500, '12.5 L'], [15000, '15 L']]);
  assert.deepEqual(filterProducts(catalog, { category: barrel.key, volumeMl: 15000 }).map((item) => item.id), ['spring']);
  assert.deepEqual(filterProducts(catalog, { type: 'electronic' }).map((item) => item.id), ['ticket']);
  assert.deepEqual(filterProducts(catalog, { type: 'overseas' }).map((item) => item.id), ['imported']);
  assert.deepEqual(filterProducts(catalog, { type: 'paid_coupon' }).map((item) => item.id), ['coupon']);
  assert.deepEqual(filterProducts(catalog, { type: 'virtual' }), []);
  assert.equal(productType(imported), 'physical');
  assert.equal(productType(coupon), 'digital');
  assert.deepEqual(filterProducts(catalog, { query: '15L', category: barrel.key }).map((item) => item.id), ['spring']);
});

test('combines identical cart specs and enforces stock across different specs', async () => {
  const { createShop } = await module();
  const storage = persisted();
  const shop = createShop(storage);
  shop.add(bottles, '单箱', 1);
  shop.add(bottles, '单箱', 1);
  shop.add(bottles, '五箱', 1);
  assert.throws(() => shop.add(bottles, '五箱', 1), /库存/);
  const newSession = createShop(storage);
  assert.deepEqual(newSession.cart().map((line) => [line.spec, line.quantity]), [['单箱', 2], ['五箱', 1]]);
});

test('totals use cents and recalculate with checked items only', async () => {
  const { createShop } = await module();
  const shop = createShop(persisted());
  const key = shop.add(bottles, '单箱', 2);
  const otherKey = shop.add(spring, '十桶', 1);
  shop.setSelected(otherKey, false);
  assert.deepEqual(shop.totals(), { count: 2, amount: 12000, original: 14400, discount: 2400 });
  shop.setQuantity(key, 1);
  assert.equal(shop.totals().amount, 6000);
  shop.setSelected(key, false);
  assert.equal(shop.totals().count, 0);
});

test('cart shows the effective promotion only for selected lines and preserves order accounting', async () => {
  const { cartLinePricing, createShop } = await module();
  const shop = createShop(persisted());
  const key = shop.add(bottles, '单箱', 2);
  assert.deepEqual(cartLinePricing(shop.cart()[0]), { price: 6000, original: 7200, discount: 1200 });
  shop.setSelected(key, false);
  assert.deepEqual(cartLinePricing(shop.cart()[0]), { price: 7200, original: 7200, discount: 0 });
  assert.deepEqual(shop.totals(), { count: 0, amount: 0, original: 0, discount: 0 });
  shop.setSelected(key, true);
  assert.equal(shop.startCheckout().discount, 2400);

  const sku = { id: 'sample', name: '试饮装', price: 2000, stock: 1, originalPrice: 0 };
  const independent = shop.startCheckout({ product: { ...bottles, specs: [sku] }, spec: sku.id, quantity: 1 });
  assert.equal(independent.amount, 2000);
  assert.equal(independent.discount, 0);
});

test('checkout requires an address and consumes selected cart items once', async () => {
  const { createShop } = await module();
  const shop = createShop(persisted());
  const checked = shop.add(bottles, '单箱', 2);
  const later = shop.add(spring, '十桶', 1);
  shop.setSelected(later, false);
  const draft = shop.startCheckout();
  assert.throws(() => shop.submit(draft.id, { payment: 'wechat' }), /地址/);
  const address = { name: '测试用户', phone: '已登记', detail: '测试路 1 号' };
  assert.throws(() => shop.submit(draft.id, { payment: 'bank', address }), /支付/);
  const order = shop.submit(draft.id, { payment: 'wechat', address });
  assert.equal(order.status, 'processing');
  assert.equal(order.amount, 12000);
  assert.equal(shop.submit(draft.id, { payment: 'wechat', address }).id, order.id);
  assert.deepEqual(shop.cart().map((line) => line.key), [later]);
  assert.ok(!shop.cart().some((line) => line.key === checked));
});

test('unpaid orders accept only supported payment methods, with guarded fulfillment and review', async () => {
  const { createShop } = await module();
  const shop = createShop(persisted());
  const draft = shop.startCheckout({ product: card, quantity: 1 });
  let order = shop.submit(draft.id, {});
  assert.equal(order.status, 'unpaid');
  assert.throws(() => shop.transition(order.id, 'advance'), /订单状态/);
  assert.throws(() => shop.transition(order.id, 'pay', { payment: 'wallet' }), /支付/);
  order = shop.transition(order.id, 'pay', { payment: 'alipay' });
  assert.equal(order.payment, 'alipay');
  order = shop.transition(order.id, 'advance');
  assert.equal(order.status, 'shipped');
  order = shop.transition(order.id, 'receive');
  assert.equal(order.status, 'review');
  assert.throws(() => shop.transition(order.id, 'review', { content: '' }), /评价/);
  order = shop.transition(order.id, 'review', { content: '水很好喝', rating: 5 });
  assert.equal(order.status, 'complete');
  assert.equal(order.review.content, '水很好喝');
});

test('after-sale requires a reason and retains the original order and amount', async () => {
  const { createShop } = await module();
  const shop = createShop(persisted());
  const draft = shop.startCheckout({ product: card, quantity: 1 });
  const order = shop.submit(draft.id, { payment: 'alipay' });
  assert.throws(() => shop.transition(order.id, 'refund', { reason: '' }), /原因/);
  const updated = shop.transition(order.id, 'refund', { reason: '无须购买' });
  assert.equal(updated.amount, 35000);
  assert.equal(updated.refund.status, 'requested');
  assert.equal(updated.refund.reason, '无须购买');
  assert.throws(() => shop.transition(order.id, 'refund', { reason: '重复' }), /已有/);
});

test('uses the selected SKU price and stock for cart and direct checkout', async () => {
  const { createShop } = await module();
  const shop = createShop(persisted());
  const item = { ...bottles, stock: 6, specs: [
    { id: 'one', name: '单箱', price: 6000, stock: 4 },
    { id: 'five', name: '五箱', price: 26000, stock: 1 },
  ] };
  const key = shop.add(item, 'five', 1);
  assert.equal(shop.totals().amount, 26000);
  assert.throws(() => shop.setQuantity(key, 2), /库存/);
  assert.equal(shop.startCheckout({ product: item, spec: '五箱', quantity: 1 }).amount, 26000);
});

test('water card checkout requires an outlet and issues the paid SKU in either payment path', async () => {
  const { createShop, productType } = await module();
  const issued = [];
  const shop = createShop(persisted(), (order) => issued.push(order));
  const waterCard = { ...card, id: 'card-125-60', kind: 'water_card', type: undefined };
  assert.equal(productType(waterCard), 'water_card');

  const first = shop.startCheckout({ product: waterCard, quantity: 1 });
  assert.throws(() => shop.submit(first.id, { payment: 'wechat' }), /门店/);
  const immediatelyPaid = shop.submit(first.id, {
    payment: 'wechat', store: { id: 'outlet', name: '送水点' },
  });
  assert.equal(immediatelyPaid.status, 'complete');
  assert.equal(immediatelyPaid.storeId, 'outlet');
  assert.equal(issued[0].lines[0].id, 'card-125-60');
  shop.submit(first.id, {});
  assert.equal(issued.length, 1);

  const second = shop.startCheckout({ product: waterCard, quantity: 2 });
  const unpaid = shop.submit(second.id, { store: { id: 'outlet', name: '送水点' } });
  assert.equal(unpaid.status, 'unpaid');
  assert.equal(issued.length, 1);
  const paid = shop.transition(unpaid.id, 'pay', { payment: 'alipay' });
  assert.equal(paid.status, 'complete');
  assert.equal(issued[1].id, paid.id);
  assert.equal(issued[1].lines[0].quantity, 2);
});
