import test from 'node:test';
import assert from 'node:assert/strict';
import { readFileSync, existsSync } from 'node:fs';
import {
  destinations, parsePromotion, receivePromotion, takePromotion, clearPromotion, pendingPage,
  isCurrent, prepareTicket, takeTicket, registerReferral, bindCustomer,
} from '../pages/promotion-entry.js';
import { scanTicket } from '../pages/liyun-work/model.js';
import { makeCode } from '../mock/promotion.js';

const file = (path) => new URL('../' + path, import.meta.url);
const person = { id: 7, online: true, role: 'user' };
const ticketUser = { id: 2, online: true, role: 'store' };
function scan(scene) {
  receivePromotion({ scene });
  return takePromotion();
}

test('发码页面、编译清单与实体页面一致，推广码和水票都进入现有业务页', () => {
  const manifest = JSON.parse(readFileSync(file('pages.json'), 'utf8'));
  const routes = new Set([
    ...manifest.pages.map((p) => p.path),
    ...manifest.subPackages.flatMap((group) => group.pages.map((p) => group.root + '/' + p.path)),
  ]);
  const java = readFileSync(file('../jianyun_server-master/src/main/java/cn/jianyun/mall/service/PromotionCodes.java'), 'utf8');
  const issued = Object.fromEntries([...java.matchAll(/\b[A-Z]+\("([a-z])", "(pages\/[^"]+)"/g)].map((m) => [m[1], m[2]]));
  assert.deepEqual(issued, destinations);
  for (const page of [...Object.values(issued), 'pages/liyun-work/counter', 'pages/liyun-work/customer']) {
    assert.ok(routes.has(page), page);
    assert.ok(existsSync(file(page + '.vue')), page);
  }
  const app = readFileSync(file('App.vue'), 'utf8');
  for (const hook of ['onLaunch', 'onShow']) assert.ok(app.includes(hook + '(options)'));
  assert.equal(issued.c, 'pages/liyun-shop/home');
  assert.deepEqual(Object.keys(issued).sort(), ['c','h','r','s','t','w']);
});

test('冷启动、已有页热启动及两层 URL 编码均只消费最新码一次，普通恢复不清除，取消或超时即失效', () => {
  const query = { scene: 'r%253DAbc_-1' };
  receivePromotion(query);
  receivePromotion(query);
  assert.equal(pendingPage(), destinations.r);
  const cold = takePromotion();
  assert.equal(cold.code, 'Abc_-1');
  assert.equal(takePromotion(), null);
  receivePromotion({});
  assert.ok(isCurrent(cold));
  receivePromotion({ scene: 's=New1' });
  assert.ok(!isCurrent(cold));
  const warm = takePromotion();
  assert.equal(warm.prefix, 's');
  clearPromotion(warm);
  assert.ok(!isCurrent(warm));
  receivePromotion({ scene: 'h=Test' }, 10);
  assert.equal(takePromotion(600010), null);
  for (const scene of ['c=home', 's=bad', 'broken%']) {
    const prev = scan('s=1234');
    assert.equal(scan(scene), null);
    assert.ok(!isCurrent(prev));
  }
  assert.equal(scan('w=1122').prefix, 'w');
});

test('拒绝错误域名、未配置路径、重复参数、模拟码、多余字段及非法长度', () => {
  const url = 'https://liyunzp.ltd/mall-api/qr/h/a-b_C';
  for (const input of [
    { scene: 1047 }, { q: 'http://liyunzp.ltd/mall-api/qr/h/a-b_C' },
    { q: 'https://other.test/mall-api/qr/h/1234' }, { q: url + '?other=1' },
    { scene: 'h=1234', q: url }, { scene: 'h=' + 'A'.repeat(41) },
    ...['c=team','z=1234', 'h=123', 's=AbcD&r=5678','t%3Dfoo%', 't=P-123456789ABCD',
      'h=H-123456789ABCD', makeCode('company','LYZP0001'),makeCode('referral','LYZP0001'),
      makeCode('customer','LYZP0001')].map((scene) => ({ scene })),
  ]) assert.equal(parsePromotion(input), null);
  assert.deepEqual(parsePromotion({ scene: 'c=home' }), { prefix:'c', code:'home' });
  assert.deepEqual(parsePromotion({ q: encodeURIComponent(url) }), { prefix:'h', code:'a-b_C' });
  assert.equal(parsePromotion({ q: url }, 'https://dev.test/mall-api'), null);
  assert.equal(parsePromotion({ q: url.replace('liyunzp.ltd','dev.test') }, 'https://dev.test/mall-api').code, 'a-b_C');
});

test('推荐注册与确认绑定使用独立参数，拒绝模拟模式、旧码、错误身份和错误业务', async () => {
  const calls = [];
  const request = async (...args) => { calls.push(args); return { status: 'kept' }; };
  const fields = { username: '  test ', password: 'test-only', phone: '13000000000', name: '小王' };
  const r = scan('r=Ref1');
  await assert.rejects(registerReferral(r, false, fields, request));
  await assert.rejects(bindCustomer(r, person, request));
  await registerReferral(r, true, fields, request);
  const s = scan('s=Sale');
  await assert.rejects(registerReferral(r, true, fields, request));
  await assert.rejects(registerReferral(s, true, fields, request));
  await assert.rejects(bindCustomer(s, { ...person, online: false }, request));
  await assert.rejects(bindCustomer(s, ticketUser, request));
  assert.equal(await bindCustomer(s, person, request), '已保留原业务员');
  assert.deepEqual(calls, [
    ['/auth/register', { ...fields, username: 'test', referral_code: 'Ref1' }, 'POST', true],
    ['/marketing/bind', { code: 'Sale' }],
  ]);
  for (const [status, msg] of [['already','已绑定该业务员'], ['bound','绑定成功']])
    assert.equal(await bindCustomer(s, person, async () => ({status})), msg);
});

test('门店和骑手登录后查验电子、纸质水票，换人不可读取，不能自动核销或使用已停用码', () => {
  for (const [prefix, kind] of [['t','paper'],['h','electronic']]) {
    for (const role of ['store', 'rider']) {
      const staff = { ...ticketUser, role };
      const entry = scan(prefix + '=AbC1');
      assert.throws(() => prepareTicket(entry, person));
      assert.throws(() => prepareTicket(entry, { ...staff, online:false }));
      prepareTicket(entry, staff);
      assert.equal(takeTicket({ ...staff, id: 5 }), null);
      prepareTicket(entry, staff);
      const prefill = takeTicket(staff);
      assert.equal(prefill.kind, kind);
      assert.deepEqual(scanTicket(prefill.text), { code:'AbC1', kind });
      assert.equal(takeTicket(staff), null);
      assert.throws(() => prepareTicket(entry, staff));
    }
  }
  assert.throws(() => prepareTicket(scan('w=1122'), ticketUser));
});
