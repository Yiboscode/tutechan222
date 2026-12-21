import assert from 'node:assert/strict';
import test from 'node:test';
import { waterOffers } from '../mock/waterFixtures.js';
import { ticketEntry } from '../pages/liyun-water/ticketEntry.js';

test('水票页保留所有本地套餐分享、分类和钱包入口', () => {
  assert.deepEqual(ticketEntry({}, false), { tab: 0 });
  assert.deepEqual(ticketEntry({ tab: 'mine' }, false), { tab: 3 });
  const tabs = { card: 0, ticket: 1, group: 2 };
  for (const offer of waterOffers) {
    const entry = ticketEntry({ offer: offer.id, price: '1', bonus: '99' }, false);
    assert.equal(entry.tab, tabs[offer.category]);
    assert.equal(entry.offer, offer);
  }
});

test('联网水票页不会把本地套餐、展示价或赠桶数带入门店选购', () => {
  for (const { id } of waterOffers) {
    const query = { offer: id, price: '1680', bonus: '10' };
    assert.deepEqual(ticketEntry(query, true), { tab: 0 });
    assert.deepEqual(ticketEntry({ ...query, tab: 'mine' }, true), {
      url: '/pages/liyun-work/index?go=customer&tab=ticket',
    });
  }
});

test('水票入口只识别已配置的栏目和套餐', () => {
  for (const connected of [true, false]) {
    assert.deepEqual(ticketEntry({ tab: 'ticket' }, connected), { tab: 1 });
    assert.deepEqual(ticketEntry({ tab: 'group' }, connected), { tab: 2 });
    assert.deepEqual(ticketEntry({ tab: 'unknown', offer: 'annual-80' }, connected), { tab: 0 });
  }
});
