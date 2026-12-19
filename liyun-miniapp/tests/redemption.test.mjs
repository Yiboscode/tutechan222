import test from 'node:test';
import assert from 'node:assert/strict';
import { createHash } from 'node:crypto';
import { counterScope, redemptionJournal } from '../pages/liyun-work/redemption.js';

const endpoint = 'https://fake.invalid/mall-api';
const actor = { id: 'u-staff-A', online: true, role: 'store', city_id: 'city-A' };
const profile = { ...actor, store_id: 'store-1', name: '模拟员工', phone: 'not-a-phone' };
const code = 'Abcdef_51234-FOO';
const response = (quantity) => ({ batch_id: 'batch-1', quantity, staff: actor });
const digest = (items) => createHash('sha256').update(encodeURIComponent(JSON.stringify(items))).digest('hex');

function device() {
  const data = new Map();
  const storage = {
    get: (key) => structuredClone(data.get(key)),
    set: (key, row) => data.set(key, structuredClone(row)),
    remove: (key) => data.delete(key),
  };
  let count = 0;
  const scope = counterScope(endpoint, actor, profile);
  const open = (key = scope) => redemptionJournal(storage, key);
  const options = (request, fields = {}) => ({
    request, code, quantity: 2, person: actor, newKey: () => 'delivery-' + (++count), ...fields,
  });
  return { data, storage, scope, open, options };
}

test('扔掉首个回执后重扫和重开都保留同一交付编号，原码已用尽也可回放，下一次分批领用换新编号', async () => {
  const { data, open, options, scope } = device();
  const posted = [], receipts = new Map();
  let remaining = 2;
  async function server(path, body) {
    assert.equal(path, '/staff/water-tickets/redeem');
    assert.equal(open().read().key, body.idempotency_key);
    posted.push(body);
    if (receipts.has(body.idempotency_key)) return receipts.get(body.idempotency_key);
    assert.ok(remaining >= body.quantity);
    remaining -= body.quantity;
    receipts.set(body.idempotency_key, response(body.quantity));
    if (posted.length === 1) throw new Error('网络中断');
    return receipts.get(body.idempotency_key);
  }
  await assert.rejects(open().submit(options(server)), /网络中断/);
  assert.equal(remaining, 0);
  const row = open().inspect(code);
  assert.equal(row.quantity, 2);
  assert.equal(row.tag, digest([scope, row.key, code]));
  assert.equal(scope, 'liyun.redemption.v1.' + digest([endpoint, actor.id, actor.role, profile.store_id]));
  const saved = JSON.stringify([...data.entries()]);
  for (const secret of [actor.id, profile.store_id, profile.name, profile.phone, code, endpoint])
    assert.ok(!saved.includes(secret));
  await open().submit(options(server, { retry: row.key }));
  assert.deepEqual(posted[0], posted[1]);
  assert.equal(open().read(), null);
  remaining = 3;
  await open().submit(options(server, { quantity: 1 }));
  await open().submit(options(server, { quantity: 2 }));
  assert.equal(remaining, 0);
  assert.equal(new Set(posted.map((r) => r.idempotency_key)).size, 3);
});

test('重试不接受其他码、变更桶数、过期页面或不同编号，人工核对只结束指定交付', async () => {
  const { open, options } = device();
  let posts = 0;
  const timeout = async () => { posts++; throw new Error('超时'); };
  await assert.rejects(open().submit(options(timeout)));
  const row = open().inspect(code);
  assert.throws(() => open().inspect(code.toLowerCase()), /不一致/);
  for (const fields of [{}, { retry: 'other-key' }, { retry: row.key, quantity: 1 },
                        { retry: row.key, code: 'new-code' }, { quantity: 101 }])
    await assert.rejects(open().submit(options(timeout, fields)));
  assert.throws(() => open().close('other-key'));
  assert.deepEqual(open().read(), row);
  assert.equal(posts, 1);
  open().close(row.key);
  await assert.rejects(open().submit(options(timeout, { retry: row.key })));
  assert.equal(posts, 1);
  await assert.rejects(open().submit(options(timeout)));
  assert.notEqual(open().read().key, row.key);
  assert.throws(() => open().close(row.key));
});

test('按服务、员工、门店或骑手城市隔离。身份变化、未绑定门店、模拟账号拒绝办理', async () => {
  const { open, options } = device();
  await assert.rejects(open().submit(options(async () => { throw new Error('断网'); })));
  const rider = { ...actor, role: 'rider' };
  const other = { ...profile, id: 'other' };
  const areas = [
    counterScope('https://another.invalid', actor, profile),
    counterScope(endpoint, actor, { ...profile, store_id: 'other-store' }),
    counterScope(endpoint, other, other),
    counterScope(endpoint, rider, rider),
    counterScope(endpoint, rider, { ...rider, city_id: 'city-B' }),
  ];
  assert.equal(new Set(areas).size, areas.length);
  for (const key of areas) assert.equal(open(key).read(), null);
  for (const [person, user] of [[actor, other], [actor, actor], [actor, rider], [{ ...actor, online: false }, profile]])
    assert.throws(() => counterScope(endpoint, person, user));
  assert.ok(open().read());
});

test('首次确定拒绝可结束编号，网络异常、重复编号冲突和不完整回执保留编号，不自动重发', async () => {
  const { open, options } = device();
  const rejected = async () => { throw Object.assign(new Error('不足'), { status:409, code:'NO_TICKETS' }); };
  await assert.rejects(open().submit(options(rejected)));
  assert.equal(open().read(), null);
  for (const request of [
    async () => { throw Object.assign(new Error('服务器错误'), { status: 500 }); },
    async () => { throw Object.assign(new Error('冲突'), { status: 409, code:'IDEMPOTENCY_CONFLICT' }); },
    async () => ({}), async () => response(1), async () => ({ ...response(2), staff: { id: 'someone-else' } }),
  ]) {
    await assert.rejects(open().submit(options(request)));
    const row = open().read();
    assert.ok(row);
    await assert.rejects(open().submit(options(rejected, {retry:row.key})));
    assert.deepEqual(open().read(), row);
    open().close(row.key);
  }
});

test('本地保存失败、静默丢失或记录损坏时绝不发起扣减', async () => {
  const { open, options, storage, scope, data } = device();
  let calls = 0;
  const request = async () => { calls++; return response(2); };
  storage.set = () => { throw new Error('写入失败'); };
  await assert.rejects(open().submit(options(request)), /写入失败/);
  storage.set = () => {};
  await assert.rejects(open().submit(options(request)), /未发起核销/);
  data.set(scope, { key:'broken' });
  await assert.rejects(open().submit(options(request)), /无法读取/);
  assert.equal(calls, 0);
});
