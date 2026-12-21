import assert from 'node:assert/strict';
import test from 'node:test';
import { createOnlineDesk } from '../pages/liyun-account/extra/onlinePromotion.js';

function response(type) {
  return {
    type,
    title: '标题 ' + type,
    note: '使用说明 ' + type,
    scene: { customer: 's=TEST', referral: 'r=TEST', company: 'c=home' }[type],
    image: 'data:image/png;base64,AQ==',
    owner_name: type !== 'company' ? '测试用户' : undefined,
  };
}

const member = {
  user: { id: 'actor', role: 'user' },
  tier: 0,
  tier_name: '测试等级',
  referral_code: 'TEST',
  permissions: ['marketing.self'],
};

function fixture({ me = member, channel = true, loggedIn = true, code = response, work } = {}) {
  const state = {};
  const calls = [];
  async function request(path, ...extra) {
    calls.push(path);
    assert.deepEqual(extra, []);
    if (path === '/marketing/me') return me;
    if (path === '/work/me') return work ? work() : { id: 'actor', channel };
    const match = path.match(/^\/marketing\/qrcode\?type=(customer|referral|company)$/);
    assert.ok(match, '只允许读取个人信息、岗位和推广码');
    return code(match[1]);
  }
  const desk = createOnlineDesk(state, request, () => loggedIn);
  return { state, calls, desk };
}

test('未登录不请求推广接口，登录失效后清除旧图、编号和渠道入口', async () => {
  const guest = fixture({ loggedIn: false });
  await guest.desk.refresh();
  assert.equal(guest.state.status, 'login');
  assert.deepEqual(guest.calls, []);
  const { desk, state } = fixture({
    code(type) {
      if (type === 'referral') throw Object.assign(new Error('登录过期'), { status: 401 });
      return response(type);
    },
  });
  await desk.refresh();
  assert.ok(state.code);
  await desk.select('referral');
  assert.equal(state.status, 'login');
  assert.equal(state.code, null);
  assert.equal(state.referral, '');
  assert.equal(state.channel, false);
});

test('普通会员和未获营销权限者可看公司码，个人码不发请求，不补造编号', async () => {
  for (const me of [{ ...member, tier: null }, { ...member, permissions: ['marketing.team'] }]) {
    const { desk, state, calls } = fixture({ me, channel: false });
    await desk.refresh();
    assert.equal(state.type, 'company');
    assert.equal(state.code.title, '标题 company');
    assert.equal(state.referral, '');
    assert.equal(state.channel, false);
    for (const type of ['referral', 'customer']) {
      await desk.select(type);
      assert.equal(state.status, 'restricted');
      assert.equal(state.code, null);
    }
    assert.deepEqual(calls, ['/marketing/me', '/work/me', '/marketing/qrcode?type=company']);
  }
});

test('已入营销的授权账号和管理员读取后台返回的个人码与文案', async () => {
  for (const me of [member, { ...member, user: { id: 'actor', role: 'admin' }, permissions: [] }]) {
    const { desk, state } = fixture({ me });
    await desk.refresh('customer');
    assert.equal(state.type, 'customer');
    assert.equal(state.referral, 'TEST');
    assert.equal(state.channel, true);
    await desk.select('referral');
    assert.equal(state.status, 'ready');
    assert.deepEqual(state.code, {
      title: '标题 referral', note: '使用说明 referral', image: response('referral').image, owner: '测试用户',
    });
  }
});

test('岗位授权与个人码权限分别判断，岗位查询失败时仍可查看公司码', async () => {
  const staff = fixture({ me: { ...member, tier: null } });
  await staff.desk.refresh('company');
  assert.equal(staff.state.channel, true);
  assert.equal(staff.state.personal, false);
  const outage = fixture({ work: () => { throw new Error('岗位服务暂不可用'); } });
  await outage.desk.refresh('company');
  assert.equal(outage.state.status, 'ready');
  assert.equal(outage.state.channel, false);
  assert.equal(outage.state.channelError, '岗位服务暂不可用');
});

test('推广码接口错误、错码或无效图片均不回退到本机模拟二维码', async () => {
  for (const [code, expected] of [
    [() => { throw Object.assign(new Error('尚未配置推广码'), { status: 503 }); }, /尚未配置推广码/],
    [() => { throw Object.assign(new Error('权限已变更'), { status: 403 }); }, /权限已变更/],
    [() => response('company'), /无效/],
    [() => ({ ...response('customer'), scene: 's=OTHER' }), /变更/],
    [() => ({ ...response('customer'), image: '' }), /无效/],
  ]) {
    const { desk, state } = fixture({ code });
    await desk.refresh('customer');
    assert.equal(state.status, 'error');
    assert.equal(state.code, null);
    assert.match(state.message, expected);
  }
});

test('快速切换和离开页面时，延迟返回的个人码不能覆盖新状态', async () => {
  let complete;
  const pending = new Promise((resolve) => { complete = resolve; });
  const { desk, state } = fixture({ code: (type) => type === 'customer' ? pending : response(type) });
  await desk.refresh('company');
  const a = desk.select('customer');
  assert.equal(state.code, null);
  await desk.select('referral');
  complete(response('customer'));
  await a;
  assert.equal(state.code.title, '标题 referral');
  const b = desk.select('customer');
  desk.dispose();
  await b;
  assert.equal(state.status, 'hidden');
  assert.equal(state.code, null);
  assert.equal(state.referral, '');
});
