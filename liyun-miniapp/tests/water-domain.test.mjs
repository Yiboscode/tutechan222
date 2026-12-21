import test from 'node:test';
import assert from 'node:assert/strict';
import { products } from '../mock/catalog.js';
import { createShop } from '../mock/shop.js';
import * as domain from '../mock/water.js';

const storage = () => {
  const values = new Map();
  return {
    getStorageSync: (key) => values.get(key),
    setStorageSync: (key, value) => values.set(key, value),
  };
};
const customer = 'test-customer';
const outlet = domain.waterStores[0].id;
const actor = (key) => domain.waterActors.find((item) => item.id === key);

test('订水演示只记首次模拟渠道，重复确认和无效渠道不会改写记录', () => {
  const store = domain.createWaterStore(storage());
  const order = store.placeOrder({ customer, storeId: outlet, productId: 'water-125',
    quantity: 1, address: '澧水社区模拟路101室', requestId: 'demo-water-wallet' });
  assert.throws(() => store.transition(order.id, 'pay', customer, 'other'), /模拟支付方式无效/);
  assert.equal(store.transition(order.id, 'pay', customer, 'alipay').demoWallet, 'alipay');
  assert.equal(store.transition(order.id, 'pay', customer, 'wechat').demoWallet, 'alipay');
});

test('社区订单只能由对应门店交接、同城骑手接取，配送员送达后客户确认才累计赠水', () => {
  const store = domain.createWaterStore(storage());
  const input = {
    customer,
    storeId: outlet,
    productId: 'water-125',
    quantity: 10,
    address: '澧水社区演示地址 101',
    location: { latitude: 29.11, longitude: 110.47 },
    requestId: 'order-1',
  };
  const order = store.placeOrder(input);
  assert.equal(store.placeOrder(input).id, order.id);
  assert.throws(() => store.placeOrder({ ...input, quantity: 9 }), /订单内容/);
  assert.throws(() => store.transition(order.id, 'dispatch', actor('store-yong')), /付款/);
  store.transition(order.id, 'pay', customer);
  assert.throws(() => store.transition(order.id, 'dispatch', actor('store-wuling')), /本门店/);
  store.transition(order.id, 'dispatch', actor('store-yong'));
  assert.throws(() => store.transition(order.id, 'accept', actor('rider-other-city')), /同城/);
  const [available] = store.deliveryOrders(actor('rider-yong'));
  assert.equal(available.address, undefined);
  assert.equal(available.location, undefined);
  store.transition(order.id, 'accept', actor('rider-yong'));
  assert.equal(store.deliveryOrders(actor('rider-yong'))[0].address, input.address);
  assert.deepEqual(store.deliveryOrders(actor('rider-yong'))[0].location, input.location);
  assert.throws(() => store.transition(order.id, 'deliver', actor('rider-wuling')), /本人/);
  store.transition(order.id, 'deliver', actor('rider-yong'));
  assert.equal(store.giftProgress(customer).eligible, 0);
  assert.throws(() => store.transition(order.id, 'receive', 'other-customer'), /本人/);
  store.transition(order.id, 'receive', customer);
  assert.equal(store.giftProgress(customer).eligible, 1);
  const gift = store.claimGift({ ...input, requestId: 'gift-1' });
  assert.equal(gift.totalCents, 0);
  assert.equal(gift.status, 'paid');
  assert.equal(store.claimGift({ ...input, requestId: 'gift-1' }).id, gift.id);
  assert.throws(() => store.claimGift({ ...input, requestId: 'gift-2' }), /暂无/);
});

test('电子水票付款后才可用，限定服务区域，重复确认幂等，退款作废未使用水票', () => {
  const memory = storage();
  const store = domain.createWaterStore(memory);
  const order = store.placeOrder({
    customer,
    storeId: outlet,
    offerId: 'ticket-125',
    quantity: 3,
    requestId: 'ticket-1',
  });
  assert.throws(() => store.holderCode(customer), /可核销/);
  store.transition(order.id, 'pay', customer);
  const holder = store.holderCode(customer);
  assert.equal(store.holderCode(customer).code, holder.code);
  assert.throws(() => store.previewCode(holder.code, actor('store-wuling')), /门店/);
  assert.throws(() => store.previewCode(holder.code, actor('rider-other-city')), /同城|门店/);
  const result = store.redeem(holder.code, actor('rider-yong'), 1, 'receipt-1');
  assert.equal(result.quantity, 1);
  assert.equal(store.redeem(holder.code, actor('rider-yong'), 1, 'receipt-1').id, result.id);
  assert.throws(() => store.redeem(holder.code, actor('rider-yong'), 2, 'receipt-1'), /内容/);
  assert.throws(() => store.redeem(holder.code, actor('rider-yong'), 3, 'receipt-2'), /剩余/);
  const restored = domain.createWaterStore(memory);
  assert.equal(restored.customerTickets(customer)[0].remaining, 2);
  restored.requestRefund(customer, order.id);
  assert.throws(() => restored.previewCode(holder.code, actor('rider-yong')), /可核销/);
  const refund = restored.decideRefund(order.id, actor('ticket-admin'), true);
  assert.equal(refund.refundedCents, 4400);
  assert.equal(restored.customerTickets(customer)[0].remaining, 0);
  assert.equal(restored.giftProgress(customer).completed, 1);
});

test('刷新和超时使电子核销码失效，纸票仅限发放范围且只能核销一次', () => {
  let current = 1_800_000_000_000;
  const store = domain.createWaterStore(storage(), () => current);
  const manager = actor('ticket-admin');
  assert.throws(
    () =>
      store.issuePaper(actor('rider-yong'), {
        storeId: outlet,
        productId: 'water-125',
        quantity: 1,
      }),
    /平台/,
  );
  const batch = store.issuePaper(manager, { storeId: outlet, productId: 'water-125', quantity: 2 });
  assert.equal(batch.tickets.length, 2);
  const [first, second] = batch.tickets;
  assert.throws(() => store.previewCode(first.code, actor('store-wuling')), /门店/);
  assert.throws(() => store.redeem(first.code, manager, 1), /门店或送水员/);
  assert.equal(store.redeem('t=' + first.code, actor('store-yong'), 1).kind, 'paper');
  assert.throws(() => store.redeem(first.code, actor('rider-yong'), 1), /已核销/);
  store.voidPaper(manager, second.code);
  assert.throws(() => store.previewCode(second.code, actor('rider-yong')), /作废/);
  store.issueElectronic(manager, {
    storeId: outlet,
    productId: 'water-125',
    quantity: 2,
    customer,
  });
  const firstHolder = store.holderCode(customer);
  const refreshed = store.holderCode(customer, true);
  assert.notEqual(firstHolder.code, refreshed.code);
  assert.throws(() => store.previewCode(firstHolder.code, actor('rider-yong')), /失效/);
  current += 10 * 60 * 1000;
  assert.throws(() => store.previewCode(refreshed.code, actor('rider-yong')), /过期/);
});

test('入驻申请持久保存，平台审核控制审批状态并记录驳回原因', () => {
  const memory = storage();
  const store = domain.createWaterStore(memory);
  const form = {
    customer,
    name: '演示饮水行',
    contact: '张先生',
    phone: '13800000000',
    cityId: domain.waterStores[0].cityId,
    communityId: domain.waterStores[0].communityId,
    license: 'DEMO123456',
  };
  const item = store.applyMerchant(form);
  assert.throws(() => store.applyMerchant(form), /处理中/);
  assert.throws(
    () => store.reviewMerchant(item.id, actor('store-yong'), false, '材料缺失'),
    /平台/,
  );
  assert.throws(() => store.reviewMerchant(item.id, actor('ticket-admin'), false, ''), /原因/);
  store.reviewMerchant(item.id, actor('ticket-admin'), false, '材料缺失');
  const restored = domain.createWaterStore(memory);
  assert.equal(restored.merchantApplications(customer)[0].note, '材料缺失');
  const second = restored.applyMerchant(form);
  assert.equal(restored.reviewMerchant(second.id, actor('ticket-admin'), true).status, 'approved');
});

test('待付款订单超时自动取消，跨重载只释放一次库存', () => {
  let time = 1_800_000_000_000;
  const memory = storage();
  const store = domain.createWaterStore(memory, () => time);
  const startingStock = store.stock(outlet, 'water-125');
  const order = store.placeOrder({
    customer,
    storeId: outlet,
    productId: 'water-125',
    quantity: 2,
    address: '测试小区 1 栋',
  });
  assert.equal(store.stock(outlet, 'water-125'), startingStock - 2);
  time += 30 * 60 * 1000;
  assert.throws(() => store.transition(order.id, 'pay', customer), /无法付款/);
  assert.equal(store.customerOrders(customer)[0].status, 'cancelled');
  assert.equal(
    domain.createWaterStore(memory, () => time).stock(outlet, 'water-125'),
    startingStock,
  );
});

test('电子水卡沿用 365 天有效期，按次电子水票保留既有的无固定到期日', () => {
  let time = 1_800_000_000_000;
  const store = domain.createWaterStore(storage(), () => time);
  for (const offerId of ['card-125-60', 'ticket-125']) {
    const order = store.placeOrder({ customer, storeId: outlet, offerId, quantity: 1 });
    store.transition(order.id, 'pay', customer);
  }
  time += 365 * 24 * 60 * 60 * 1000;
  const [ticket, card] = store.customerTickets(customer);
  assert.equal(card.status, 'expired');
  assert.equal(ticket.status, 'active');
  assert.equal(ticket.expiresAt, null);
});

test('商城同一笔已付款水卡订单只向水票钱包发放一次，整笔校验失败不改变余额', () => {
  const store = domain.createWaterStore(storage());
  const offer = domain.waterOffers.find((item) => item.id === 'card-125-60');
  const input = {
    orderId: 'SHOP-001',
    customer,
    storeId: outlet,
    lines: [{ id: offer.id, quantity: 1, price: offer.priceCents }],
  };
  assert.throws(
    () =>
      store.recordShopCardPayment({
        ...input,
        lines: [...input.lines, { id: 'unknown', quantity: 1, price: 100 }],
      }),
    /水卡/,
  );
  assert.deepEqual(store.customerTickets(customer), []);
  const [issued] = store.recordShopCardPayment(input);
  assert.equal(issued.remaining, 60);
  assert.equal(store.recordShopCardPayment(input)[0].id, issued.id);
  assert.equal(store.customerTickets(customer).length, 1);
  assert.throws(
    () => store.recordShopCardPayment({ ...input, lines: [{ ...input.lines[0], quantity: 2 }] }),
    /不一致/,
  );
});

test('商城直接付款和待付款订单补付使用同一票务钱包和已选门店', () => {
  const local = storage();
  const wallet = domain.createWaterStore(local);
  const shop = createShop({ get: local.getStorageSync, set: local.setStorageSync }, (order) => {
    wallet.recordShopCardPayment({
      orderId: order.id,
      customer: order.waterCustomerId,
      storeId: order.storeId,
      lines: order.lines.filter((line) => line.type === 'water_card'),
    });
  });
  const product = products.find((item) => item.id === 'card-125-60');
  const store = domain.waterStores[0];
  const first = shop.startCheckout({ product, quantity: 1 });
  shop.submit(first.id, { store, waterCustomerId: customer, payment: 'wechat' });
  const second = shop.startCheckout({ product, quantity: 2 });
  const unpaid = shop.submit(second.id, { store, waterCustomerId: customer });
  assert.equal(wallet.customerTickets(customer).length, 1);
  shop.transition(unpaid.id, 'pay', { payment: 'alipay' });
  assert.deepEqual(
    wallet.customerTickets(customer).map((ticket) => ticket.remaining),
    [120, 60],
  );
  assert.ok(wallet.customerTickets(customer).every((ticket) => ticket.storeId === store.id));
  assert.equal(wallet.offerStock(store.id, product.id), product.stock - 3);
});

test('水卡调价后旧订单按对应 SKU 的原报价入账和部分退款，补付仍须验证价格', () => {
  const offer = domain.waterOffers.find((item) => item.id === 'card-125-60');
  const listedPrice = offer.priceCents;
  offer.priceCents = 130000;
  try {
    const wallet = domain.createWaterStore(storage());
    const purchase = {
      orderId: 'BEFORE-PRICE-CHANGE',
      customer,
      storeId: outlet,
      lines: [{ id: offer.id, quantity: 1, price: 69900 }],
    };
    const atPrice = (price, orderId = purchase.orderId) => ({
      ...purchase,
      orderId,
      lines: [{ ...purchase.lines[0], price }],
    });
    assert.throws(() => wallet.recordShopCardPayment(atPrice(79900)), /价格/);
    assert.throws(() => wallet.recordShopCardPayment(atPrice(69899)), /价格/);
    const [issued] = wallet.recordShopCardPayment(purchase);
    assert.equal(wallet.customerOrders(customer)[0].totalCents, 69900);
    assert.equal(wallet.recordShopCardPayment(purchase)[0].id, issued.id);
    assert.throws(() => wallet.recordShopCardPayment(atPrice(130000)), /不一致/);
    wallet.redeem(wallet.holderCode(customer).code, actor('store-yong'), 1, 'PRICE-REFUND');
    wallet.requestRefund(customer, issued.orderId);
    assert.equal(
      wallet.decideRefund(issued.orderId, actor('ticket-admin'), true).refundedCents,
      68735,
    );
    wallet.recordShopCardPayment(atPrice(130000, 'AFTER-PRICE-CHANGE'));
    assert.equal(wallet.customerOrders(customer)[0].totalCents, 130000);
  } finally {
    offer.priceCents = listedPrice;
  }
});

test('旧版本未记录价格的幂等凭据按既有入账金额重试', () => {
  const memory = storage();
  const wallet = domain.createWaterStore(memory);
  const offer = domain.waterOffers.find((item) => item.id === 'card-125-60');
  const input = {
    orderId: 'ALREADY-PAID',
    customer,
    storeId: outlet,
    lines: [{ id: offer.id, quantity: 1, price: offer.priceCents }],
  };
  const [issued] = wallet.recordShopCardPayment(input);
  const state = memory.getStorageSync('liyun.water.v1');
  state.shopPayments[0].fingerprint = JSON.stringify({
    customer,
    storeId: outlet,
    content: [{ offerId: offer.id, quantity: 1 }],
  });
  assert.equal(wallet.recordShopCardPayment(input)[0].id, issued.id);
  assert.equal(wallet.customerTickets(customer).length, 1);
});
