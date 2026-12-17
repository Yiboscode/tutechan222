import assert from 'node:assert/strict';
import { existsSync } from 'node:fs';
import test from 'node:test';
import * as content from '../mock/waterCardContent.js';
import { createWaterStore, waterActors, waterStores } from '../mock/water.js';

test('水卡购买授权要求主动勾选，按当前演示账户版本持久保存', () => {
  const state = new Map();
  const storage = {
    getStorageSync: (key) => state.get(key),
    setStorageSync: (key, value) => state.set(key, value),
  };
  const consent = content.createWaterCardConsent(storage);
  assert.equal(consent.accepted('customer'), false);
  assert.throws(() => consent.accept('customer', false), /勾选/);
  assert.equal(state.size, 0);
  consent.accept('customer', true);
  assert.equal(content.createWaterCardConsent(storage).accepted('customer'), true);
  assert.equal(content.createWaterCardConsent(storage).accepted('another-customer'), false);
});

test('水卡评价来自实际完成的本地核销，重载后可查且无法重复评价', () => {
  const state = new Map();
  const storage = {
    getStorageSync: (key) => state.get(key),
    setStorageSync: (key, value) => state.set(key, value),
  };
  const wallet = createWaterStore(storage);
  const store = waterStores[0];
  const buyer = 'buyer';
  const offerId = 'card-125-60';
  const order = wallet.placeOrder({ customer: buyer, storeId: store.id, offerId, quantity: 1 });
  wallet.transition(order.id, 'pay', buyer);
  const [ticket] = wallet.customerTickets(buyer);
  const review = {
    customer: buyer,
    ticketId: ticket.id,
    rating: 5,
    content: '实际交付与水票记录一致。',
  };
  assert.throws(() => wallet.reviewCard(review), /核销/);
  const staff = waterActors.find((actor) => actor.storeId === store.id);
  wallet.redeem(wallet.holderCode(buyer).code, staff, ticket.quantity, 'card-60-complete');
  assert.equal(wallet.customerTickets(buyer)[0].canReview, true);
  assert.throws(() => wallet.reviewCard({ ...review, customer: 'someone-else' }), /本人/);
  assert.throws(() => wallet.reviewCard({ ...review, rating: 6 }), /星/);
  wallet.reviewCard(review);
  assert.throws(() => wallet.reviewCard(review), /已评价/);
  const [reloaded] = createWaterStore(storage).cardReviews(offerId);
  assert.equal(reloaded.content, review.content);
  assert.equal(reloaded.customer, undefined);
});

test('水卡详情额度和含赠桶数跟随统一规格，分享路径可直接打开具体套餐', async () => {
  const { waterOffers } = await import('../mock/waterFixtures.js');
  const { products } = await import('../mock/catalog.js');
  for (const card of waterOffers.filter((item) => item.category === 'card')) {
    const facts = content.waterOfferDetails(card);
    assert.equal(facts.total, card.paid + card.bonus);
    assert.equal(facts.validDays, 365);
    assert.equal(facts.sharePath, '/pages/liyun-water/tickets?offer=' + card.id);
    assert.equal(card.priceCents, products.find((product) => product.id === card.id).price);
    assert.equal(facts.gallery.length, 3);
    assert.equal(new Set(facts.gallery.map((photo) => photo.id)).size, 3);
    assert.equal(facts.gallery.filter((photo) => photo.src).length, 2);
    for (const photo of facts.gallery) {
      if (photo.src) assert.ok(existsSync(new URL('..' + photo.src, import.meta.url)), photo.src);
    }
  }
  const group = content.waterOfferDetails(waterOffers.find((item) => item.category === 'group'));
  const ticket = content.waterOfferDetails(waterOffers.find((item) => item.category === 'ticket'));
  assert.match(group.activity, /筹备/);
  assert.equal(group.canCheckout, false);
  assert.match(ticket.activity, /本地/);
  assert.equal(ticket.canCheckout, true);
  for (const name of [
    'hero',
    'card-intro',
    'ticket',
    'group',
    'member',
    'card-125-60',
    'card-125-100',
    'card-150-60',
    'card-150-120',
    'gold-paper',
    'tutorial-title',
    'benefit',
    'mascot',
    'source',
    'quality',
    'packaging',
    'seal',
    'pump-1',
    'pump-2',
    'pump-3',
    'scenes',
    'sizes',
  ]) {
    assert.ok(existsSync(new URL('..' + content.waterReferenceImage(name), import.meta.url)), name);
  }
});
