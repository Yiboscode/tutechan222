import test from 'node:test';
import assert from 'node:assert/strict';
import * as shop from '../pages/liyun-work/shopping.js';

const caps = {
  payments: true, sandbox: false, payment_methods: [
    { id: 'wechat', mode: 'real', channels: ['jsapi', 'native', 'h5'] },
    { id: 'alipay', mode: 'gateway', channels: ['wap', 'page', 'precreate'], sandbox: false },
  ],
};
const choices = (ctx, configuration = caps) =>
  shop.allowedPayments(configuration, ctx).map((m) => [m.id, m.channel]);

test('微信小程序只调用小程序支付，手机浏览器和电脑分开选择已开通产品', () => {
  assert.deepEqual(choices('mp-weixin'), [['wechat', 'jsapi']]);
  assert.deepEqual(choices('mobile'), [['alipay', 'wap']]);
  assert.deepEqual(choices('desktop'), [['alipay', 'page']]);
  assert.deepEqual(choices('wechat-browser'), []);
  assert.deepEqual(choices('alipay-browser'), [['alipay', 'wap']]);
  assert.deepEqual(choices('unsupported'), []);
});

test('没有网页签约时不把支付宝 JSAPI 或当面付用作网页支付', () => {
  const limited = { ...caps, payment_methods: [
    { id: 'alipay', mode: 'gateway', channels: ['jsapi', 'precreate'], sandbox: false },
    { id: 'wechat', mode: 'real', channels: ['jsapi'] },
  ] };
  assert.deepEqual(choices('mobile', limited), []);
  assert.deepEqual(choices('desktop', limited), []);
  assert.deepEqual(choices('mobile', { payment_methods: [{ id: 'alipay', mode: 'gateway', sandbox: false }] }), []);
  assert.deepEqual(choices('mobile', { payment_methods: [{ id: 'alipay', mode: 'gateway', channels: ['wap'] }] }), []);
  assert.deepEqual(choices('mobile', { ...caps, payment_methods: [] }), []);
});

test('区分普通手机浏览器、电脑、微信和支付宝内置浏览器', () => {
  assert.equal(typeof shop.browserKind, 'function');
  assert.equal(shop.browserKind('iPhone Mobile'), 'mobile');
  assert.equal(shop.browserKind('Android MicroMessenger/8.0'), 'wechat-browser');
  assert.equal(shop.browserKind('iPhone AlipayClient'), 'alipay-browser');
  assert.equal(shop.browserKind('Windows NT Chrome'), 'desktop');
  assert.equal(shop.wechatH5Url, undefined);
});

test('收银台返回仅恢复本账号刚发起的订单，过期和跨账号记录清除', () => {
  assert.equal(typeof shop.pendingPayment, 'function');
  const row = { id: 'o_123', buyer: 'u_a', method: 'alipay', at: 2000 };
  assert.equal(shop.pendingPayment(row, 'u_a', 3000)?.id, 'o_123');
  assert.equal(shop.pendingPayment(row, 'u_b', 3000), null);
  assert.equal(shop.pendingPayment(row, 'u_a', 4000000), null);
  assert.equal(shop.pendingPayment({ ...row, id: 'o//p' }, 'u_a', 3000), null);
  assert.equal(shop.pendingPayment({ ...row, method: 'other' }, 'u_a', 3000), null);
});

test('支付宝表单校验网关、下单产品、商户单号及当前服务端订单金额', () => {
  assert.equal(typeof shop.alipayForm, 'function');
  const order = { id: 'o1', total_cents: 1205 };
  const site = 'https://mall.example';
  const back = site + '/pages/liyun-work/customer?tab=orders&orderId=o1';
  const trade = { method: 'alipay', order_id: 'o1', channel: 'wap', trade_no: 'A120', mode: 'gateway', amount_cents: 1205, sandbox: false,
    form: { action: 'https://openapi.alipay.com/gateway.do', fields: {
      method: 'alipay.trade.wap.pay', sign_type: 'RSA2', sign: 'stub', app_id: '0000000000000001',
      return_url: back, notify_url: site + '/mall-api/payments/alipay/notify',
      biz_content: JSON.stringify({ out_trade_no: 'A120', product_code: 'QUICK_WAP_WAY', total_amount: '12.05',
        quit_url: back, seller_id: '0000000000000002' })
    } } };
  const check = (result) => shop.alipayForm(result, order, 'wap', false, site);
  assert.equal(check(trade).action, trade.form.action);
  assert.throws(() => shop.alipayForm(trade, { ...order, total_cents: 1000 }, 'wap', false, site));
  assert.throws(() => shop.alipayForm(trade, order, 'page', false, site));
  assert.throws(() => shop.alipayForm(trade, order, 'wap', false, 'https://another.example'));
  for (const changed of [{ method: 'wechat' }, { order_id: 'o2' }, { channel: 'app' },
    { trade_no: 'A123' }, { sandbox: true }]) assert.throws(() => check({ ...trade, ...changed }));
  const fields = trade.form.fields;
  const biz = JSON.parse(fields.biz_content);
  for (const changed of [{ notify_url: 'https://another.example' }, { return_url: back + '0' },
    { sign: '' }, { app_id: '' }, { method: 'alipay.trade.page.pay' }, { submit: 'oops' },
    ...[{ seller_id: '' }, { quit_url: back + '0' }, { total_amount: '0.01' }, { product_code: 'other' }]
      .map((part) => ({ biz_content: JSON.stringify({ ...biz, ...part }) }))]) {
    assert.throws(() => check({ ...trade, form: { ...trade.form, fields: { ...fields, ...changed } } }));
  }
  trade.form.action = 'https://unexpected.example';
  assert.throws(() => check(trade));
});

test('付款结果待定时仅允许查单，明确未付后只能重试订单原渠道', () => {
  const web = shop.allowedPayments(caps, 'mobile');
  const retry = (method, state, list=web) =>
    shop.retryPayments(list, method, state).map((m) => m.id);
  assert.deepEqual(retry('wechat', 'NOTPAY'), []);
  assert.deepEqual(retry('wechat', 'NOTPAY', shop.allowedPayments(caps, 'mp-weixin')), ['wechat']);
  assert.deepEqual(retry('alipay', 'WAIT_BUYER_PAY'), ['alipay']);
  assert.deepEqual(retry('alipay', 'NOT_FOUND'), ['alipay']);
  for (const state of ['USERPAYING', 'UNKNOWN', 'CLOSED', 'SUCCESS', undefined, 'NOTPAY'])
    assert.deepEqual(retry('alipay', state), []);
  for (const state of ['UNKNOWN', 'USERPAYING', 'CLOSED', 'REFUND', 'WAIT_BUYER_PAY', undefined])
    assert.deepEqual(retry('wechat', state), []);
  assert.deepEqual(retry('wechat', 'NOTPAY', [{id:'wechat', simulated:true}]), []);
  assert.deepEqual(retry('alipay', 'NOT_FOUND', []), []);
  assert.deepEqual(retry('other','NOT_FOUND'), []);
  assert.equal(web.length,1);
});
