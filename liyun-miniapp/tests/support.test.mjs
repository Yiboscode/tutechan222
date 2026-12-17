import assert from 'node:assert/strict';
import test from 'node:test';
import { createSupportChat } from '../mock/support.js';

test('a submitted order message and the local reply remain visible after reopening support', () => {
  const saved = new Map();
  const storage = {
    getStorageSync: (key) => saved.get(key),
    setStorageSync: (key, value) => saved.set(key, structuredClone(value)),
  };
  const first = createSupportChat(storage, () => 1796697600000);
  first.send('  水票该怎么核销  ', 'LY-001');
  const reopened = createSupportChat(storage).messages();
  assert.equal(reopened.at(-2).text, '水票该怎么核销');
  assert.equal(reopened.at(-2).orderNumber, 'LY-001');
  assert.equal(reopened.at(-1).sender, 'service');
  assert.match(reopened.at(-1).text, /门店或配送员/);
});

test('empty support messages leave the conversation unchanged', () => {
  const chat = createSupportChat({ getStorageSync() {}, setStorageSync() { assert.fail('nothing to save'); } });
  assert.throws(() => chat.send('  '), /填写/);
});
