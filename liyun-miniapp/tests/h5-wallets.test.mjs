import test, { after, beforeEach } from 'node:test';
import assert from 'node:assert/strict';
import { registerHooks, createRequire } from 'node:module';
import { readFileSync } from 'node:fs';
import { ref } from 'vue';

// Run the actual H5-compiled cashier with a synthetic browser, buyer and transport.
const { initPreContext, preJs } = createRequire(import.meta.url)('@dcloudio/uni-cli-shared');
initPreContext('h5');
const origin = 'https://mall.example';
const buyer = { id: 'buyer', city_id: 'city' };
const order = { id: 'o_1', user_id: buyer.id, total_cents: 1, status: 'pending_payment' };
const channels = [
  { id: 'wechat', mode: 'real', channels: ['h5', 'native', 'app', 'jsapi'] },
  { id: 'alipay', mode: 'gateway', channels: ['wap', 'page', 'app'], sandbox: false },
];
const storage = new Map(), requests = [];
function trade(row) {
  const back = origin + '/pages/liyun-work/customer?tab=orders&orderId=' + row.id;
  return {
    order_id: row.id, method: 'alipay', channel: 'wap', mode: 'gateway',
    trade_no: 'T' + row.id, amount_cents: 1, sandbox: false,
    form: {
      action: 'https://openapi.alipay.com/gateway.do',
      fields: {
        app_id: '0000000000000001', sign_type: 'RSA2', sign: 'fixture', method: 'alipay.trade.wap.pay',
        notify_url: origin + '/mall-api/payments/alipay/notify', return_url: back,
        biz_content: JSON.stringify({ product_code: 'QUICK_WAP_WAY', total_amount: '0.01',
          out_trade_no: 'T' + row.id, seller_id: '0000000000000002', quit_url: back }),
      },
    },
  };
}
const state = {
  configured: '/mall-api', preview: () => false,
  root: '', path: encodeURIComponent, openPage() {}, toast: (text) => { state.toastMessage = text; },
  confirm: async () => { state.confirmed++; return true; },
  useWork: (_, load) => ({
    me: ref(buyer), busy: ref(false), currentSession: () => true,
    refresh: () => load(buyer), run: fn => (state.action = fn(buyer)),
  }),
  request: async (url, body) => {
    requests.push([url, body]);
    if (url.startsWith('/payments/methods?')) return { methods: channels, pending_provider: state.pending };
    if (url.startsWith('/orders?')) return { items: state.orders, total: state.orders.length };
    if (url.endsWith('/payment/alipay/refresh')) return state.refresh();
    if (url.endsWith('/payment/alipay')) return trade(state.orders.find(o => url === '/orders/' + o.id + '/payment/alipay'));
    if (url.startsWith('/orders/')) throw new Error('unexpected payment request');
    if (url === '/bootstrap') return { capabilities: { sandbox: false } };
    if (url === '/work/inbox') return [];
    return { items: [] };
  },
};
globalThis.__web = state;
globalThis.uni = {
  setStorageSync: (key, value) => storage.set(key, value), getStorageSync: key => storage.get(key),
  getStorageInfoSync: () => ({ keys: [...storage.keys()] }), removeStorageSync: key => storage.delete(key),
};
globalThis.window = { location: { origin } };
globalThis.document = {
  createElement: () => ({ style: {}, appendChild() {}, remove() {}, submit() { state.submitted++; } }),
  body: { appendChild() {} },
};
const base = new URL('../', import.meta.url).href;
const hook = registerHooks({
  resolve(name, ctx, next) {
    const stub = src => ({ shortCircuit: true, url: 'data:text/javascript,' + encodeURIComponent(src) });
    if (name === './work.js') return stub('export const {useWork,request,configured,preview,toast,path,root,openPage,confirm}=globalThis.__web');
    if (name === '@dcloudio/uni-app') return stub('export const onLoad=fn=>{globalThis.__web.load=fn},onHide=()=>{},onUnload=()=>{};');
    if (name.endsWith('.vue')) return stub('export default {}');
    return next(name, ctx);
  },
  load(url, ctx, next) {
    if (!url.startsWith(base) || url.includes('/node_modules/')) return next(url, ctx);
    const page = url.includes('customer.vue?web=');
    if (!page && !url.endsWith('.js')) return next(url, ctx);
    const source = readFileSync(new URL(url), 'utf8');
    const script = page ? 'const navigator = {userAgent:"Android Mobile"};\n' +
      source.split('<script setup>')[1].split('</script>')[0] +
      '\nexport {refresh,cashier,pay,checkPaid,drawer,methods,checking}' : source;
    return { shortCircuit: true, format: 'module', source: preJs(script) };
  },
});
after(() => {
  hook.deregister();
  for (const key of ['__web', 'uni', 'document', 'window']) delete globalThis[key];
});
beforeEach(() => {
  requests.length = 0;
  storage.clear();
  Object.assign(state, { confirmed: 0, submitted: 0, pending: null, toastMessage: '', orders: [order],
    refresh: () => ({ ...order, provider_state: 'WAIT_BUYER_PAY' }) });
});
const wallets = await import('../utils/payment-wallets.js');
const shop = await import('../pages/liyun-work/shopping.js');
const pay = await import('../pages/liyun-work/payments.js');
let serial = 0;
async function view(args = {}) {
  const page = await import('../pages/liyun-work/customer.vue?web=' + ++serial);
  state.load({ tab: 'orders', ...args });
  await page.refresh();
  return page;
}

test('H5 的真实、模拟、补付、旧记录和查单路径均无法进入微信支付', async () => {
  assert.deepEqual(wallets.demoWallets.map(m => m.id), ['alipay']);
  assert.equal(wallets.supportsWallet('wechat'), false);
  for (const client of ['mobile', 'desktop', 'alipay-browser', 'app', 'mp-weixin', 'wechat-browser']) {
    for (const methods of [channels, [{ id: 'alipay', mode: 'simulated' }]]) {
      const options = shop.allowedPayments({ payments: true, sandbox: true, payment_methods: methods }, client);
      assert.ok(options.every(m => m.id === 'alipay'));
    }
  }
  for (const channel of ['h5', 'native', 'app', 'jsapi'])
    await assert.rejects(pay.payOrder(order, { id: 'wechat', channel }), /不支持/);
  await assert.rejects(pay.payOrder(order, { id: 'test', simulated: true }), /不支持/);
  await assert.rejects(pay.refreshPayment(order.id, 'wechat', order), /原支付渠道/);
  assert.deepEqual(shop.retryPayments([{ id: 'wechat', channel: 'h5' }], 'wechat', 'NOTPAY'), []);
  assert.equal(requests.length, 0);
  assert.equal(state.confirmed, 0);
  const page = await view();
  state.pending = 'wechat';
  await assert.rejects(page.cashier(order), /原支付渠道/);
  assert.equal(page.drawer.value, '');
});

test('商城、订水和水票提交一分钱 WAP 表单，取消返回只向后端查单，到款后关闭收银台', async () => {
  for (const kind of ['goods', 'water', 'ticket']) {
    state.pending = null;
    const page = await view();
    await page.cashier({ ...order, kind });
    assert.deepEqual(page.methods.value.map(m => m.channel), ['wap']);
    page.pay(page.methods.value[0]);
    await state.action;
    assert.deepEqual(requests.at(-1), ['/orders/o_1/payment/alipay', { channel: 'wap' }]);
    assert.equal(pay.resumePayment(buyer.id, order.id)?.total_cents, 1);
    state.pending = 'alipay';
    state.refresh = () => ({ ...order, provider_state: 'WAIT_BUYER_PAY' });
    const returned = await view({ orderId: order.id, trade_status: 'TRADE_SUCCESS', total_amount: '9.99' });
    assert.equal(returned.checking.value, 'alipay');
    assert.deepEqual(returned.methods.value.map(m => m.channel), ['wap']);
    state.refresh = () => ({ ...order, payment_provider: 'alipay', paid_at: 1, status: 'paid', total_cents: 2 });
    returned.checkPaid();
    await assert.rejects(state.action, /付款结果与订单不一致/);
    assert.deepEqual(returned.methods.value, []);
    state.refresh = () => ({ ...order, payment_provider: 'alipay', paid_at: 1, status: 'paid' });
    returned.checkPaid();
    await state.action;
    assert.equal(state.toastMessage, '付款已确认');
    assert.equal(returned.drawer.value, '');
    assert.equal(pay.resumePayment(buyer.id, order.id), null);
  }
  assert.equal(state.submitted, 3);
  assert.equal(state.confirmed, 3);
});

test('拆单只恢复返回链接指定的那笔，订单标识无效和其他账号都不能误查最近订单', async () => {
  const second = { ...order, id: 'o_2' };
  state.orders.push(second);
  const [method] = shop.allowedPayments({ payment_methods: channels }, 'mobile');
  for (const row of state.orders) await pay.payOrder(row, method);
  state.pending = 'alipay';
  requests.length = 0;
  await view({ orderId: order.id });
  for (const id of ['../o_2', 'o_9', '', ['o_2']]) await view({ orderId: id });
  assert.deepEqual(requests.filter(([url]) => url.endsWith('/refresh')), [['/orders/o_1/payment/alipay/refresh', {}]]);
  assert.equal(pay.resumePayment(buyer.id, second.id).id, second.id);
  storage.clear();
  state.orders = [{ ...order, user_id: 'else' }];
  await view({ orderId: order.id });
  assert.equal(requests.filter(([url]) => url.endsWith('/refresh')).length, 1);
});

test('缓存丢失须确认是本人已发起支付宝的订单，查单异常不可放开补付', async () => {
  for (const provider of [null, 'wechat']) {
    state.pending = provider;
    await view({ orderId: order.id });
    assert.ok(!requests.some(([url]) => url.endsWith('/refresh')));
  }
  state.pending = 'alipay';
  const page = await view({ orderId: order.id });
  assert.equal(page.drawer.value, 'pay');
  state.refresh = () => { throw new Error('查单超时'); };
  page.checkPaid();
  await assert.rejects(state.action, /查单超时/);
  assert.deepEqual(page.methods.value, []);
  assert.equal(state.submitted, 0);
});
