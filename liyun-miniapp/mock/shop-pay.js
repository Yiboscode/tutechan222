import { createShop } from './shop.js';
import { water, waterStores } from './water.js';
import { waterCustomer } from '@/pages/liyun-water/waterUi.js';

export { waterStores };

export function defaultWaterCardStore() {
  return waterStores.find((store) => store.id === water.selection().storeId) ?? waterStores[0];
}

export function availableWaterCards(storeId, productId) {
  return water.offerStock(storeId, productId);
}

export const payableShop = createShop(undefined, (order) => {
  const lines = order.lines.filter((line) => line.type === 'water_card');
  if (!lines.length) return;
  water.recordShopCardPayment({
    orderId: order.id,
    customer: order.waterCustomerId,
    storeId: order.storeId,
    lines: lines.map((line) => ({ id: line.id, quantity: line.quantity, price: line.price })),
  });
});

export const checkoutWaterCustomer = waterCustomer;
