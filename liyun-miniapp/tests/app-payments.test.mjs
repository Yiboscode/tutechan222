import test, { beforeEach } from 'node:test';
import assert from 'node:assert/strict';
import { registerHooks } from 'node:module';
import { readFileSync } from 'node:fs';
import { allowedPayments, retryPayments } from '../pages/liyun-work/shopping.js';

// Exercise the actual App checkout with a synthetic build, transport, SDK and clock.
const wx = 'wx0000000000000000', ali = '0000000000000001';
const order = { id: 'o_test', user_id: 'buyer', status: 'pending_payment', total_cents: 1205 };
const channels = [
  { id: 'wechat', mode: 'real', channels: ['jsapi', 'native', 'h5', 'app'] },
  { id: 'alipay', mode: 'gateway', channels: ['app', 'page', 'wap'], sandbox: false },
];
const caps = { payment_methods: channels, payments: true };
const [wechat, alipay] = allowedPayments(caps, 'app');
const state = {}, storage = new Map();
globalThis.__build = {};
globalThis.__transport = {
  confirm: async () => state.confirm,
  path: encodeURIComponent,
  preview: () => state.preview,
  request: async (path, body) => {
    state.calls.push([path, body]);
    if (path.endsWith('/refresh')) return state.refresh();
    return state.create();
  },
};
const hook = registerHooks({
  resolve(name, ctx, next) {
    if (name === './work.js' && ctx.parentURL?.endsWith('/payments.js'))
      return { shortCircuit: true, url: 'data:text/javascript,' + encodeURIComponent(
        'export const configured="https://example.test/mall-api", {preview,request,confirm,path}=globalThis.__transport;') };
    return next(name, ctx);
  },
  load(url, ctx, next) {
    if (!url.endsWith('/liyun-work/app-pay.js')) return next(url, ctx);
    return { format: 'module', shortCircuit: true, source:
      'import.meta.env = globalThis.__build;\n' + readFileSync(new URL(url), 'utf8') };
  },
});
const pay = await import('../pages/liyun-work/payments.js');
const { installedPayments } = await import('../pages/liyun-work/app-pay.js');
hook.deregister();

function wxResult(params = {}) {
  return {
    order_id: order.id, provider: 'wechatpay', mode: 'app', status: 'pending_payment',
    amount_cents: order.total_cents, payment_params: {
      appid: wx, partnerid: '1234567890', nonceStr: 'nonce', timeStamp: '1797800000',
      prepayid: 'test_prepay', package: 'Sign=WXPay', sign: 'sample', ...params,
    },
  };
}
function aliResult(biz = {}, fields = {}) {
  const signed = new URLSearchParams({
    app_id: ali, biz_content: JSON.stringify({
      out_trade_no: 'T1', subject: '茶 + 水 & 1=1', total_amount: '12.05',
      product_code: 'QUICK_MSECURITY_PAY', ...biz,
    }),
    charset: 'utf-8', format: 'json', method: 'alipay.trade.app.pay',
    notify_url: 'https://example.test/notify', sign: 'A+B/==', sign_type: 'RSA2',
    timestamp: '2026-12-20 12:00:01', version: '1.0', ...fields,
  });
  return { method: 'alipay', mode: 'gateway', channel: 'app', order_id: order.id,
    app_id: ali, trade_no: 'T1', amount_cents: order.total_cents, sandbox: false, order_info: signed.toString() };
}
beforeEach(() => {
  storage.clear();
  Object.assign(globalThis.__build, { SHOPRO_ANDROID_WX_APP_ID: wx, SHOPRO_ANDROID_ALIPAY_APP_ID: ali });
  Object.assign(state, { preview: false, confirm: true, create: wxResult, refresh: () => order,
    calls: [], sdk: [], info: { provider: ['wxpay', 'alipay'] } });
  globalThis.uni = {
    getSystemInfoSync: () => ({ platform: 'android' }),
    getProvider: ({ service, success }) => { assert.equal(service, 'payment'); success(state.info); },
    setStorageSync: (key, value) => storage.set(key, value),
    getStorageSync: (key) => storage.get(key),
    getStorageInfoSync: () => ({ keys: [...storage.keys()] }),
    removeStorageSync: (key) => storage.delete(key),
    requestPayment: ({ success, fail, ...options }) => { state.sdk.push(options); success({ status: 'paid' }); },
  };
});

test('安卓只展示已配置的正式 App 渠道，网页与微信小程序保持各自的支付方式', async () => {
  assert.deepEqual(allowedPayments(caps, 'app').map((m) => m.channel), ['app', 'app']);
  assert.deepEqual(allowedPayments(caps, 'mp-weixin').map((m) => m.channel), ['jsapi']);
  assert.deepEqual(allowedPayments(caps, 'mobile').map((m) => m.channel), ['h5', 'wap']);
  assert.deepEqual(allowedPayments(caps, 'desktop').map((m) => m.channel), ['native', 'page']);
  for (const invalid of [
    { ...caps, sandbox: true },
    { ...caps, payment_methods: channels.map((m) => ({ ...m, sandbox: true })) },
    { ...caps, payment_methods: channels.map((m) => ({ ...m, mode: 'simulated' })) },
    { ...caps, payment_methods: channels.map((m) => ({ ...m, channels: ['wap', 'jsapi'] })) },
  ]) assert.deepEqual(allowedPayments(invalid, 'app'), []);
  const methods = [wechat, alipay];
  assert.deepEqual(await installedPayments(methods), methods);
  globalThis.__build.SHOPRO_ANDROID_ALIPAY_APP_ID = '';
  assert.deepEqual(await installedPayments(methods), [wechat]);
  state.info.providers = [{ id: 'wxpay', isAppExist: false }];
  assert.deepEqual(await installedPayments(methods), []);
  globalThis.__build.SHOPRO_ANDROID_ALIPAY_APP_ID = ali;
  state.info = { provider: ['alipay'] };
  assert.deepEqual(await installedPayments(methods), [alipay]);
  uni.getProvider = ({ fail }) => fail();
  assert.deepEqual(await installedPayments(methods), []);
  uni.getSystemInfoSync = () => ({ platform: 'ios' });
  await assert.rejects(pay.payOrder(order, alipay));
  assert.deepEqual(state.calls, []);
});

for (const kind of ['water', 'goods']) {
  for (const method of [wechat, alipay]) {
    test(kind + ' · ' + method.name + ' 使用原生 SDK，支付成功回调不改变服务端待付款状态', async () => {
      const isWx = method.id === 'wechat';
      const reply = isWx ? wxResult() : aliResult();
      state.create = () => reply;
      const result = await pay.payOrder({ ...order, kind }, method);
      assert.deepEqual(result, order);
      assert.deepEqual(state.calls, isWx
        ? [['/orders/o_test/payment', { mode: 'app' }], ['/orders/o_test/payment/refresh', {}]]
        : [['/orders/o_test/payment/alipay', { channel: 'app' }], ['/orders/o_test/payment/alipay/refresh', {}]]);
      assert.deepEqual(state.sdk, [isWx ? { provider: 'wxpay', orderInfo: {
        appid: wx, partnerid: '1234567890', prepayid: 'test_prepay', noncestr: 'nonce',
        timestamp: 1797800000, package: 'Sign=WXPay', sign: 'sample',
      } } : { provider: 'alipay', orderInfo: reply.order_info }]);
      const saved = pay.resumePayment(order.user_id);
      assert.deepEqual(Object.keys(saved).sort(), ['at', 'buyer', 'id', 'method', 'total_cents']);
      assert.equal(saved.total_cents, order.total_cents);
      assert.equal(saved.method, method.id);
      assert.equal(pay.resumePayment('other'), null);
      assert.deepEqual(retryPayments([wechat, alipay], method.id, isWx ? 'NOTPAY' : 'WAIT_BUYER_PAY'), [method]);
    });
  }
}

test('安卓取消授权、SDK 异常及收银台超时均仅查单一次，按服务端结果确认', async (t) => {
  state.refresh = () => ({ ...order, status: 'paid', paid_at: 1, payment_provider: 'wechat' });
  for (const action of [({ fail }) => fail({ errMsg: 'user cancel' }), () => { throw Error('no SDK'); }]) {
    uni.requestPayment = action;
    assert.equal((await pay.payOrder(order, wechat)).status, 'paid');
  }
  t.mock.timers.enable({ apis: ['setTimeout'] });
  let late;
  uni.requestPayment = ({ success }) => { late = success; };
  const pending = pay.payOrder(order, wechat);
  await new Promise((resolve) => setImmediate(resolve));
  t.mock.timers.tick(120000);
  assert.equal((await pending).status, 'paid');
  late();
  assert.equal(state.calls.filter(([path]) => path.endsWith('/refresh')).length, 3);
});

test('安卓拒绝模拟、预览、未确认订单和不可用的通道，不创建支付单', async () => {
  state.preview = true;
  await assert.rejects(pay.payOrder(order, wechat));
  state.preview = false;
  state.confirm = false;
  assert.equal(await pay.payOrder(order, alipay), undefined);
  state.confirm = true;
  for (const method of [{ ...wechat, simulated: true }, { ...alipay, sandbox: true }, { id: 'unknown', channel: 'app' }])
    await assert.rejects(pay.payOrder(order, method));
  state.info = { provider: ['alipay'] };
  await assert.rejects(pay.payOrder(order, wechat));
  assert.deepEqual(state.calls, []);
  assert.deepEqual(state.sdk, []);
});

test('检查微信应付金额、订单与 App 身份，拒绝小程序参数及残缺签名', async () => {
  for (const bad of [
    { ...wxResult(), order_id: 'another' }, { ...wxResult(), amount_cents: 1 },
    { ...wxResult(), mode: 'jsapi' }, { ...wxResult(), provider: 'mock' }, { ...wxResult(), status: 'paid' },
    wxResult({ appid: 'other' }), wxResult({ sign: '' }), wxResult({ timeStamp: 'NaN' }),
    wxResult({ nonceStr: null }), wxResult({ package: 'prepay_id=other' }), wxResult({ prepayid: '' }),
  ]) {
    state.create = () => bad;
    await assert.rejects(pay.payOrder(order, wechat), /收银信息/);
  }
  assert.deepEqual(state.sdk, []);
  assert.equal(storage.size, 0);
});

test('支付宝订单串内外信息均需匹配，拒绝错单、沙箱、重复字段和错误编码', async () => {
  const valid = aliResult();
  for (const bad of [
    { ...valid, order_id: 'another' }, { ...valid, amount_cents: 1 }, { ...valid, sandbox: true },
    { ...valid, mode: 'simulated' }, { ...valid, app_id: 'other' }, { ...valid, channel: 'page' },
    { ...valid, order_info: valid.order_info + '&sign=second' }, { ...valid, order_info: '%Z' },
    aliResult({ product_code: 'QUICK_WAP_WAY' }), aliResult({ total_amount: '0.01' }),
    aliResult({ out_trade_no: 'T2' }), aliResult({}, { app_id: 'other' }), aliResult({}, { sign: '' }),
    aliResult({}, { method: 'alipay.trade.page.pay' }), aliResult({}, { sign_type: 'RSA' }),
  ]) {
    state.create = () => bad;
    await assert.rejects(pay.payOrder(order, alipay), /收银信息/);
  }
  assert.deepEqual(state.sdk, []);
  assert.equal(storage.size, 0);
});

test('切换账号后不打开收银台、不查询原账号订单，已发起的付款仅供原账号恢复', async () => {
  let active = true;
  state.create = () => { active = false; return wxResult(); };
  await assert.rejects(pay.payOrder(order, wechat, () => active), /切换/);
  assert.equal(storage.size, 0);
  assert.deepEqual(state.sdk, []);
  active = true;
  state.create = aliResult;
  uni.requestPayment = ({ success }) => { active = false; success(); };
  await assert.rejects(pay.payOrder(order, alipay, () => active), /切换/);
  assert.equal(state.calls.length, 2);
  assert.equal(pay.resumePayment('other'), null);
  assert.equal(pay.resumePayment('buyer').method, 'alipay');
});

test('服务端查单不匹配或网络失败时保留当前买家待核验记录', async () => {
  for (const mismatch of [{ id: 'other' }, { user_id: 'other' }, { total_cents: 0 }, { payment_provider: 'alipay' }]) {
    state.refresh = () => ({ ...order, ...mismatch });
    await assert.rejects(pay.payOrder(order, wechat), /付款结果/);
  }
  state.refresh = () => { throw new Error('网络异常'); };
  await assert.rejects(pay.payOrder(order, wechat), /网络异常/);
  assert.equal(pay.resumePayment(order.user_id)?.id, order.id);
});

test('微信查无订单只允许原微信 App 重试，不提供其他终端、钱包或模拟支付', () => {
  const methods = [wechat, alipay, { ...wechat, simulated: true }, { ...wechat, sandbox: true },
    ...['jsapi', 'h5', 'native'].map((channel) => ({ ...wechat, channel }))];
  assert.deepEqual(retryPayments(methods, 'wechat', 'NOT_FOUND'), [wechat]);
  assert.deepEqual(retryPayments([alipay], 'wechat', 'NOT_FOUND'), []);
  for (const state of ['UNKNOWN', 'CLOSED', 'USERPAYING', 'SUCCESS', undefined])
    assert.deepEqual(retryPayments(methods, 'wechat', state), []);
});

test('安卓同单不能更换支付方，查单失败或冲突保留原付款记录', async () => {
  state.refresh = () => ({ ...order, provider_state: 'NOT_FOUND' });
  await pay.payOrder(order, wechat);
  await assert.rejects(pay.payOrder(order, alipay), /支付渠道/);
  await assert.rejects(pay.refreshPayment(order.id, 'alipay', order), /支付渠道/);
  assert.equal(state.calls.length, 2);
  assert.equal(pay.resumePayment(order.user_id).method, 'wechat');
  assert.equal(state.sdk.length, 1);
});

const tick = () => new Promise((resolve) => setImmediate(resolve));
let instance = 0;
async function androidPage(t) {
  const hooks = {};
  Object.assign(state, { simulation: false, pending: null, orders: [], toast: '' });
  storage.set('session', 'synthetic');
  uni.showToast = ({ title }) => { state.toast = title; };
  globalThis.__page = {
    onLoad: (fn) => { hooks.load = fn; }, onShow: (fn) => { hooks.show = fn; },
    onHide: (fn) => { hooks.hide = fn; }, onUnload: () => {},
    serverRequest: async (path) => {
      if (path === '/work/me') return { id: order.user_id, role: 'user' };
      if (path === '/bootstrap') return { capabilities: { sandbox: false } };
      if (path === '/water') return { products: [], tickets: {}, progress: {} };
      if (path.startsWith('/orders?')) return { items: state.orders, total: state.orders.length };
      if (path === '/payments/methods?orderId=o_test')
        return { methods: channels, simulation: state.simulation, pending_provider: state.pending };
      if (path === '/work/inbox') return [];
      return { items: [] };
    },
  };
  const pageHook = registerHooks({
    resolve(name, ctx, next) {
      const stub = (code) => ({ shortCircuit: true, url: 'data:text/javascript,' + encodeURIComponent(code) });
      if (name === '@dcloudio/uni-app') return stub(
        'export const onLoad=fn=>globalThis.__page.onLoad(fn), onShow=fn=>globalThis.__page.onShow(fn),' +
        'onHide=fn=>globalThis.__page.onHide(fn), onUnload=fn=>globalThis.__page.onUnload(fn);');
      if (name.endsWith('.vue')) return stub('export default {}');
      if (name === '../mall-client.js') return stub(
        'export const serverRequest=path=>globalThis.__page.serverRequest(path), preview=()=>false, tokenKey="session", modeKey="mode",' +
        'configured="", connection=null, canChoose=null, canConnect=false, forgetSession=null;');
      return next(name, ctx);
    },
    load(url, ctx, next) {
      if (!url.includes('/customer.vue?android=')) return next(url, ctx);
      const setup = readFileSync(new URL(url), 'utf8').split('<script setup>')[1].split('</script>')[0];
      return { shortCircuit: true, format: 'module', source: setup +
        '\nexport { refresh, cashier, pay, checkPaid, drawer, busy, methods, checking }' };
    },
  });
  t.after(() => { pageHook.deregister(); delete globalThis.__page; });
  const page = await import('../pages/liyun-work/customer.vue?android=' + ++instance);
  return { page, hooks };
}

test('安卓收银页从钱包返回后保留本单，查单后只可重试原渠道，核实到账再关闭', async (t) => {
  const { page, hooks } = await androidPage(t);
  hooks.load({ tab: 'water' });
  await page.refresh();
  state.simulation = true;
  await page.cashier(order);
  assert.deepEqual(page.methods.value, []);
  state.simulation = false;
  await page.cashier(order);
  assert.deepEqual(page.methods.value, [wechat, alipay]);
  let returnFromWallet;
  uni.requestPayment = ({ fail }) => { returnFromWallet = fail; };
  state.refresh = () => ({ ...order, provider_state: 'NOTPAY' });
  page.pay({ ...wechat });
  await tick();
  assert.equal(page.busy.value, true);
  hooks.hide();
  hooks.show();
  await tick();
  assert.equal(page.drawer.value, 'pay');
  returnFromWallet({ errMsg: 'cancel' });
  await tick();
  assert.equal(page.busy.value, false);
  assert.equal(page.checking.value, 'wechat');
  assert.deepEqual(page.methods.value, [wechat]);
  assert.equal(state.calls.length, 2);
  state.refresh = () => ({ ...order, payment_provider: 'wechat', status: 'paid', paid_at: 1 });
  page.checkPaid();
  await tick();
  assert.equal(page.drawer.value, '');
  assert.equal(state.toast, '付款已确认');
  assert.equal(pay.resumePayment(order.user_id), null);
});

test('微信 App 重试只能依据服务端本次查单，列表行和手动刷新失败均不授权重试', async (t) => {
  const { page, hooks } = await androidPage(t);
  hooks.load({ tab: 'water' });
  await page.refresh();
  state.pending = 'wechat';
  const unpaid = { ...order, payment_provider: null, provider_state: 'NOT_FOUND' };
  await page.cashier(unpaid);
  assert.deepEqual(page.methods.value, []);
  for (const changed of [{ id: 'else' }, { user_id: 'other' }, { total_cents: 0 }, { total_cents: 1 },
    { status: 'paid', paid_at: 1 }, { payment_provider: 'alipay' }]) {
    state.refresh = () => unpaid;
    page.checkPaid();
    await tick();
    assert.deepEqual(page.methods.value, [wechat]);
    state.refresh = () => ({ ...unpaid, ...changed });
    page.checkPaid();
    await tick();
    assert.equal(page.drawer.value, 'pay');
    assert.deepEqual(page.methods.value, []);
    assert.match(state.toast, /付款结果与订单不一致/);
  }
  state.refresh = () => { throw new Error('服务端未确认'); };
  page.checkPaid();
  await tick();
  assert.deepEqual(page.methods.value, []);
  assert.equal(state.sdk.length, 0);
});

test('安卓重开时校验订单列表、原支付记录和查单回执，跨页时仍能核实金额', async (t) => {
  const { page, hooks } = await androidPage(t);
  const unpaid = { ...order, payment_provider: null, provider_state: 'NOT_FOUND' };
  state.refresh = () => unpaid;
  await pay.payOrder(order, wechat);
  hooks.load({ tab: 'orders' });
  state.pending = 'wechat';
  state.refresh = () => { throw Object.assign(new Error('查单失败'), { status: 404 }); };
  await page.refresh();
  assert.equal(page.drawer.value, '');
  assert.equal(pay.resumePayment(order.user_id)?.method, 'wechat');
  for (const changed of [{ id: 'else' }, { user_id: 'other' }, { total_cents: 1 }, { payment_provider: 'alipay' }]) {
    state.refresh = () => ({ ...unpaid, ...changed });
    await page.refresh();
    assert.equal(page.drawer.value, '');
    assert.match(state.toast, /付款状态待确认/);
    assert.equal(pay.resumePayment(order.user_id)?.method, 'wechat');
  }
  state.refresh = () => unpaid;
  state.pending = 'alipay';
  await page.refresh();
  assert.equal(page.drawer.value, '');
  state.pending = 'wechat';
  state.orders = [{ ...order, total_cents: 100 }];
  await page.refresh();
  assert.equal(page.drawer.value, '');
  state.orders = [order];
  await page.refresh();
  assert.equal(page.drawer.value, 'pay');
  assert.deepEqual(page.methods.value, [wechat]);
  page.pay(alipay);
  await tick();
  assert.equal(state.sdk.length, 1);
  assert.equal(page.checking.value, 'wechat');
});
