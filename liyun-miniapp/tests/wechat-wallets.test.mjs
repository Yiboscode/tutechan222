import test, { after, beforeEach } from 'node:test';
import assert from 'node:assert/strict';
import { registerHooks, createRequire } from 'node:module';
import { readFileSync } from 'node:fs';
import { ref } from 'vue';

// Exercise the WeChat branches with the same conditional compiler used by the uni-app build.
const { initPreContext, preJs } = createRequire(import.meta.url)('@dcloudio/uni-cli-shared');
initPreContext('mp-weixin');
const buyer = { id: 'buyer', city_id: 'city' };
const order = { id: 'demo_1', user_id: buyer.id, total_cents: 1200, status: 'pending_payment' };
const store = new Map();
const requests = [];
const channels = [
  { id: 'wechat', mode: 'real', channels: ['app', 'jsapi'] },
  { id: 'alipay', mode: 'gateway', channels: ['app', 'page', 'wap'] },
];
const state = {
  configured: 'https://example.invalid/mall-api', preview: () => false,
  path: encodeURIComponent, toast() {}, root: '', openPage() {},
  confirm: async () => { state.confirmed++; return true; },
  useWork: (name, load) => ({ me: ref(buyer), refresh: () => load(buyer) }),
  request: async (url, data) => {
    requests.push([url, data]);
    if (url.startsWith('/payments/methods?')) return { methods: channels, pending_provider: state.pending };
    if (url.endsWith('/payment')) return {
      order_id: order.id, mode: 'jsapi', provider: 'wechatpay',
      payment_params: { nonceStr: 'n', timeStamp: '1', package: 'prepay_id=local', signType: 'RSA', paySign: 'test' },
    };
    if (url.endsWith('/payment/refresh')) return { ...order, provider_state: 'NOTPAY' };
    if (url.startsWith('/orders/')) throw new Error('unexpected payment request');
    if (url === '/water') return { products: [], tickets: {}, progress: {} };
    if (url === '/bootstrap') return { capabilities: {} };
    return { items: [] };
  },
};
globalThis.__wxTest = state;
globalThis.uni = {
  getStorageSync: key => store.get(key), setStorageSync: (key, value) => store.set(key, value),
  getStorageInfoSync: () => ({ keys: [...store.keys()] }), removeStorageSync: key => store.delete(key),
  login: ({ success }) => success({ code: 'local' }),
  requestPayment: args => { state.provider = args.provider; args.fail({ errMsg: 'cancel' }); },
};
const base = new URL('../', import.meta.url).href;
const hook = registerHooks({
  resolve(name, ctx, next) {
    const stub = (src) => ({ shortCircuit: true, url: 'data:text/javascript,' + encodeURIComponent(src) });
    if (name === './work.js') return stub('export const {useWork,request,configured,preview,toast,path,root,openPage,confirm}=globalThis.__wxTest');
    if (name === '@dcloudio/uni-app') return stub('export const onLoad=()=>{},onHide=()=>{},onUnload=()=>{};');
    if (name.endsWith('.vue')) return stub('export default {}');
    return next(name, ctx);
  },
  load(url, ctx, next) {
    if (!url.startsWith(base) || url.includes('/node_modules/')) return next(url, ctx);
    const page = url.endsWith('customer.vue?weixin');
    if (!page && !url.endsWith('.js')) return next(url, ctx);
    const source = readFileSync(new URL(url), 'utf8');
    const script = page ? source.split('<script setup>')[1].split('</script>')[0] +
      '\nexport {refresh,cashier,drawer,methods}' : source;
    return { shortCircuit: true, format: 'module', source: preJs(script) };
  },
});
after(() => { hook.deregister(); delete globalThis.uni; delete globalThis.__wxTest; });
beforeEach(() => {
  requests.length = 0;
  store.clear();
  Object.assign(state, { confirmed: 0, provider: '', pending: null });
});
const wallets = await import('../utils/payment-wallets.js');
const shopping = await import('../pages/liyun-work/shopping.js');
const pay = await import('../pages/liyun-work/payments.js');

test('微信商城和订水只提供微信，演示、沙箱和双支付服务配置均不能添加支付宝', async () => {
  const { simulate } = await import('../pages/liyun-work/sample-store.js');
  const sample = simulate({}, buyer, '/payments/methods?orderId=x');
  assert.deepEqual(wallets.demoWallets.map(w => w.id), ['wechat']);
  assert.equal(wallets.walletName('alipay'), '其他支付方式');
  assert.deepEqual(sample.methods, []);
  assert.equal(shopping.alipayForm, undefined);
  for (const methods of [channels, [{ id: 'alipay', mode: 'simulated' }], sample.methods]) {
    const list = shopping.allowedPayments({ payment_methods: methods, sandbox: true, payments: true }, 'mp-weixin');
    assert.deepEqual(list.map(m => m.id), [methods === channels ? 'wechat' : 'test']);
  }
  assert.deepEqual(shopping.retryPayments([{ id: 'alipay', channel: 'app' }], 'alipay', 'NOT_FOUND'), []);
});

test('微信旧订单和来自其他客户端的待付记录不能触发支付宝、改付或误入账', async () => {
  const page = await import('../pages/liyun-work/customer.vue?weixin');
  await page.refresh();
  state.pending = 'alipay';
  await assert.rejects(page.cashier(order), /原支付渠道/);
  assert.equal(page.drawer.value, '');
  assert.deepEqual(page.methods.value, []);
  state.pending = null;
  await page.cashier(order);
  assert.deepEqual(page.methods.value.map(m => m.channel), ['jsapi']);
  assert.equal(requests.some(([url]) => url.startsWith('/orders/')), false);
});

test('微信拒绝旧支付宝调起和查单，微信取消后仍按原渠道查单', async () => {
  for (const entry of [{ channel: 'app' }, { channel: 'wap' }, { simulated: true }])
    await assert.rejects(pay.payOrder(order, { id: 'alipay', ...entry }), /不支持/);
  await assert.rejects(pay.refreshPayment(order.id, 'alipay'), /原支付渠道/);
  assert.equal(state.confirmed, 0);
  assert.equal(requests.length, 0);
  const result = await pay.payOrder(order, { id: 'wechat', name: '微信支付', channel: 'jsapi' });
  assert.equal(result.provider_state, 'NOTPAY');
  assert.equal(state.provider, 'wxpay');
  assert.deepEqual(requests.map(([url]) => url), ['/orders/demo_1/payment', '/orders/demo_1/payment/refresh']);
  const [key] = store.keys();
  store.set(key, { ...store.get(key), method: 'alipay' });
  assert.equal(pay.resumePayment(buyer.id), null);
  assert.equal(store.get(key).method, 'alipay');
});

test('微信模拟订单创建、继续支付与订水底层均拒绝支付宝', async () => {
  const { createShop } = await import('../mock/shop.js');
  const { createWaterStore, waterStores } = await import('../mock/water.js');
  const shop = createShop(store);
  const product = { id: 'tea', name: '莓茶', type: 'physical', price: 1200, stock: 2, specs: ['单盒'] };
  const draft = shop.startCheckout({ product, quantity: 1, spec: '单盒' });
  const address = { detail: '测试路一号' };
  assert.throws(() => shop.submit(draft.id, { address, payment: 'alipay' }), /支付方式/);
  const pending = shop.submit(draft.id, { address });
  assert.throws(() => shop.transition(pending.id, 'pay', { payment: 'alipay' }), /支付方式/);
  assert.equal(shop.transition(pending.id, 'pay', { payment: 'wechat' }).payment, 'wechat');
  const water = createWaterStore(uni);
  const row = water.placeOrder({ customer: buyer.id, storeId: waterStores[0].id, productId: 'water-125',
    quantity: 1, address: '测试社区2栋101', requestId: 'weixin-1' });
  assert.throws(() => water.transition(row.id, 'pay', buyer.id, 'alipay'), /支付方式/);
  assert.equal(water.transition(row.id, 'pay', buyer.id, 'wechat').demoWallet, 'wechat');
});
