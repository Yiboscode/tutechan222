import assert from 'node:assert/strict';
import test from 'node:test';

test('App 逻辑层没有浏览器窗口时，启动与恢复本机偏好不依赖 sessionStorage', async (t) => {
  assert.equal(typeof window, 'undefined');
  const memory = new Map([['sys-store', '{"theme":"liyun"}']]);
  globalThis.uni = {
    getSystemInfoSync: () => ({ uniPlatform: 'app' }),
    getStorageSync: (key) => memory.get(key),
    setStorage: ({ key, data }) => memory.set(key, data),
    setStorageSync: (key, value) => memory.set(key, value),
  };
  t.after(() => { delete globalThis.uni; });
  const { default: persist } = await import('../utils/app-persist.js');
  const options = { persist: { enabled: true, strategies: [{ key: 'sys-store', paths: ['theme'] }] } };
  let save;
  const store = {
    $id: 'sys',
    $state: { theme: '', transient: 1 },
    $patch: (values) => Object.assign(store.$state, values),
    $subscribe: (fn) => { save = fn; },
  };
  persist({ store, options });
  assert.equal(store.$state.theme, 'liyun');
  store.$state.theme = 'light';
  save();
  assert.deepEqual(JSON.parse(memory.get('sys-store')), { theme: 'light' });
  assert.equal(options.persist.H5Storage, undefined);
});
