// Mirror verification/wechat.cjs using the miniapp's own offline cart and order model.
import { createShop } from '../../liyun-miniapp/mock/shop.js';
import { products } from '../../liyun-miniapp/mock/catalog.js';

const store = new Map();
const shop = createShop({
  get: key => structuredClone(store.get(key)),
  set: (key, value) => store.set(key, structuredClone(value)),
});
const tea = products.find(p => p.id === 'berry-tea');
const address = { name: '顾客甲', phone: '00000000000', detail: '永定区模拟收货点' };
shop.add(tea, undefined, 2);
const draft = shop.startCheckout();
const snapshot = Object.fromEntries(store);
const order = shop.submit(draft.id, { address, payment: 'wechat', note: '验货后请签收' });
const orders = shop.orders();
shop.transition(order.id, 'refund', { reason: '调整送达时间' });
process.stdout.write(JSON.stringify({
  draft: draft.id,
  order: order.id,
  snapshot: {
    ...snapshot,
    'liyun:shop-orders': orders,
    'liyun:shop-login': true,
    'liyun:selected-address': address,
    'liyun:shop-search': ['莓茶', '桶装水'],
  },
  aftersale: shop.orders(),
}));
