import test from 'node:test';
import assert from 'node:assert/strict';
import {
  purchaseBody,
  nextQuantity,
  stateText,
  canReceive,
  cover,
  allowedPayments,
} from '../pages/liyun-work/shopping.js';
import { access, initial, serialize } from '../pages/liyun-work/model.js';

const item = { id: 'tea', name: '茶叶', price_cents: 1, stock: 25, quantity: 2 };
test('连接业务后台后会员端与工作人员按账号区分', () => {
  assert.equal(access({ role: 'user' }, 'customer'), false);
  assert.equal(access({ role: 'user', online: true }, 'customer'), true);
  for (const role of ['merchant', 'rider', 'admin', 'store'])
    assert.equal(access({ role, online: true }, 'customer'), false);
});
test('商城结算只提交商品、数量、地址和重试键，不提交客户端价格', () => {
  const base = { address_id: 'a', idempotency_key: 'key' };
  assert.deepEqual(purchaseBody('goods', [item], 'a', 'key'), {
    ...base,
    items: [{ product_id: 'tea', quantity: 2 }],
  });
  assert.deepEqual(purchaseBody('water', [item], 'a', 'key'), {
    ...base,
    product_id: 'tea',
    quantity: 2,
  });
  for (const quantity of [-1, 0, 1.5, 26, NaN, '', '3.1', 'a'])
    assert.throws(() => purchaseBody('goods', [{ ...item, quantity }], 'a', 'k'));
  assert.throws(() => purchaseBody('water', [item, item], 'a', 'k'));
  assert.throws(() => purchaseBody('ticket', [{ ...item, quantity: 1001, stock: 2000 }], 'a', 'k'));
  assert.throws(() => purchaseBody('ticket', [item], '', 'k'));
});
test('支付方式按客户端能力过滤，只显示可用的微信和支付宝', () => {
  const methods = [
    { id: 'bankcard', mode: 'simulated' },
    { id: 'alipay', mode: 'simulated' },
  ];
  assert.deepEqual(allowedPayments({ payment_methods: methods }, 'desktop'), []);
  const sandbox = allowedPayments({ payment_methods: methods, sandbox: true }, 'desktop');
  assert.deepEqual(
    sandbox.map((m) => m.name),
    ['支付宝（模拟）'],
  );
  const real = {
    payments: true,
    payment_methods: [
      { id: 'wechat', mode: 'real', channels: ['jsapi'] },
      { id: 'alipay', mode: 'gateway', channels: ['wap'], sandbox: false },
    ],
  };
  assert.deepEqual(
    allowedPayments(real, 'mp-weixin').map((m) => m.name),
    ['微信支付'],
  );
  assert.deepEqual(
    allowedPayments(real, 'mobile').map((m) => m.name),
    ['支付宝'],
  );
});
test('社区配送必须先签收，快递发货后允许确认，水票付款后待核销', () => {
  const parcel = { status: 'shipped', kind: 'goods', carrier_code: 'ems', tracking_no: 'T101' };
  assert.equal(canReceive(parcel), true);
  assert.equal(canReceive({ ...parcel, carrier_code: 'community' }), false);
  for (const kind of ['water', 'gift', 'goods']) {
    assert.equal(canReceive({ ...parcel, kind }), true);
    assert.equal(canReceive({ ...parcel, kind, tracking_no: ' ' }), false);
    assert.equal(canReceive({ ...parcel, kind, carrier_code: 'community' }), false);
    assert.equal(canReceive({ ...parcel, kind, carrier_code: null }), false);
  }
  assert.equal(canReceive({ ...parcel, kind: 'ticket' }), false);
  assert.equal(canReceive({ status: 'delivered', kind: 'water' }), true);
  assert.equal(canReceive({ status: 'completed' }), false);
  assert.equal(stateText({ kind: 'ticket', status: 'paid' }), '待核销');
  assert.equal(stateText({ status: 'shipped', carrier_code: 'community' }), '等待接单');
});
test('库存下降时减到实际库存，结算须区分直接购买与购物车', () => {
  assert.equal(nextQuantity(5,-1,2), 2);
  assert.equal(nextQuantity(5,-1,0), 0);
  assert.equal(nextQuantity(4,-1,7), 3);
  const lines = [{id:'p', quantity:2, stock:3}];
  assert.equal(purchaseBody('goods', lines, 'a', 'k', true).from_cart, true);
  assert.equal(purchaseBody('goods', lines, 'a', 'k').from_cart, undefined);
});
test('商品图只允许项目媒体目录和本地资源', () => {
  const endpoint = 'https://mall.example/mall-api';
  assert.equal(
    cover({ ...item, images: [{ url: '/mall-api/media/m_01' }] }, endpoint),
    endpoint + '/media/m_01',
  );
  for (const url of [
    '/mall-api/media/../account',
    'https://test.example/file',
    '//other.example/a',
    'data:text/html,test',
  ]) {
    assert.equal(cover({ ...item, images: [{ url }] }, endpoint), '/static/liyun/tea-product.jpg');
  }
});
test('申请字段长度与服务器一致，避免长文本提交后才报错', () => {
  const form = { ...initial('leave'), title: '年假', reason: '申请', deputy: '王'.repeat(60) };
  assert.doesNotThrow(() => serialize('leave', form));
  for (const [key, n] of [
    ['deputy', 61],
    ['title', 101],
    ['reason', 501],
  ])
    assert.throws(() => serialize('leave', { ...form, [key]: '长'.repeat(n) }));
});
