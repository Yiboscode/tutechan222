import test from 'node:test';
import assert from 'node:assert/strict';
import {
  access,
  forms,
  initial,
  serialize,
  parseCents,
  formTotal,
  itinerary,
  scanTicket,
  pages,
  statusLabel,
  queueLinks,
} from '../pages/liyun-work/model.js';
import {
  actorById as person,
  actors,
  defaults,
  createOffice,
  prepareDelivery,
  previewStep,
  previewTasks,
  deliveryOverview,
} from '../pages/liyun-work/preview.js';
import { water } from '../mock/water.js';

function store() {
  const data = new Map();
  return {
    getStorageSync: (key) => data.get(key),
    setStorageSync: (key, row) => data.set(key, row),
  };
}
const employee = person('employee'),
  manager = person('manager'),
  hr = person('hr');
const rider = person('rider-yong'),
  other = person('rider-wuling'),
  outside = person('rider-other-city');
const warehouse = person('warehouse'),
  dispatcher = person('dispatcher');
const leave = {
  ...initial('leave'),
  title: '年假',
  reason: '申请休假',
  deputy: '张雷',
  start: '2026-12-18',
  end: '2026-12-20',
};
test('十一个工作入口均有对应身份，业务权限互相隔离', () => {
  assert.equal(Object.keys(pages).length, 11);
  for (const key of Object.keys(pages)) {
    assert.equal(access(null, key), false);
    assert.equal(access(person(defaults[key]), key), true, key);
  }
  for (const actor of actors) {
    assert.equal(access(actor, 'rider'), actor.role === 'rider');
    assert.equal(access(actor, 'counter'), ['rider', 'store'].includes(actor.role));
    assert.equal(access(actor, 'manage'), actor.role === 'admin');
    assert.equal(
      access(actor, 'approval'),
      actor.duties.some((d) => d !== 'observer'),
    );
  }
  assert.equal(access(employee, 'station'), false);
  assert.equal(access(manager, 'counter'), false);
});

test('七类表单均可提交，金额精确到分，采购数量乘单价', () => {
  const fields = {
    leave,
    expenses: { invoice: 'FP01', payee: '张三', amount_cents: '328.09' },
    seal: { document: '送货单' },
    purchase: { item: '包装箱', quantity: '17', supplier: '湘西', price_cents: '3.03' },
    contracts: { counterparty: '永定公司', amount_cents: '149.99', revision: 'V1' },
    trip: { destination: '上海', amount_cents: '5000' },
    outing: { destination: '商超' },
  };
  assert.deepEqual(Object.keys(forms), Object.keys(fields));
  for (const [kind, raw] of Object.entries(fields)) {
    const form = serialize(kind, { ...initial(kind), title: '事项', reason: '业务需要', ...raw });
    assert.deepEqual(serialize(kind, initial(kind, form)), form);
    if (kind === 'purchase') assert.equal(formTotal(form), 5151);
    if (kind === 'expenses') assert.equal(formTotal(form), 32809);
  }
  assert.equal(parseCents('0.09'), 9);
  for (const value of ['-10', '0.001', '1e3', '1000000000.01', 'Infinity', '   '])
    assert.throws(() => parseCents(value));
});
test('无效日期、反向时间、非法份数及缺项不能发起审批', () => {
  assert.throws(() => serialize('leave', { ...leave, start: '2026-02-29' }), /日期/);
  assert.throws(() => serialize('leave', { ...leave, start: '2026-12-21' }), /早于/);
  assert.throws(() => serialize('leave', { ...leave, reason: ' ' }), /说明/);
  assert.throws(
    () =>
      serialize('outing', {
        ...initial('outing'),
        title: '外出',
        reason: '拜访',
        destination: '仓库',
        end_time: '08:00',
      }),
    /时间/,
  );
  assert.throws(
    () =>
      serialize('seal', {
        ...initial('seal'),
        title: '用章',
        reason: '采购',
        document: '合同',
        copies: '100',
      }),
    /份数/,
  );
});
test('审批链覆盖病假、三天年假、外发用章、服务采购、合同风控和出差金额分界', () => {
  const route = (kind, attributes) => itinerary({ kind, ...attributes }).join('/');
  assert.equal(route('leave', leave), 'manager/hr');
  assert.equal(route('leave', { ...leave, end: '2026-12-19' }), 'manager');
  assert.equal(route('leave', { ...leave, end: '2026-12-18', leave_type: '病假' }), 'manager/hr');
  assert.equal(route('seal', { seal: '财务章', direction: '内部留存' }), 'manager/finance');
  assert.equal(route('seal', { direction: '对外送达' }), 'manager/legal');
  assert.equal(route('purchase', { category: '服务' }), 'manager/buyer/legal/finance');
  assert.equal(route('contracts', { risk: '低', amount_cents: 9999999 }), 'manager/legal');
  assert.equal(route('contracts', { risk: '低', amount_cents: 10000000 }), 'manager/legal/risk');
  assert.equal(route('contracts', { risk: '高', amount_cents: 1 }), 'manager/legal/risk');
  assert.equal(route('trip', { amount_cents: 499999 }), 'manager');
  assert.equal(route('trip', { amount_cents: 500000 }), 'manager/finance');
});

test('多身份共享审批结果，重复申请不增单，禁止越级、跨部门、跨城市和自审', () => {
  const memory = store(),
    api = createOffice(memory),
    form = serialize('leave', leave);
  const before = api.list(manager, 'pending').length;
  const { id } = api.submit(employee, form, 'once');
  assert.equal(api.submit(employee, form, 'once').id, id);
  assert.equal(api.list(manager, 'pending').length, before + 1);
  assert.throws(() => api.submit(employee, { ...form, title: '更改' }, 'once'), /变化/);
  for (const user of [
    hr,
    { ...manager, department: '财务部' },
    { ...manager, city_id: '其他城市' },
  ]) {
    assert.throws(() => api.detail(user, id), /无权/);
    assert.throws(() => api.decide(user, id, { action: 'approve', version: 1 }), /无权/);
  }
  assert.throws(
    () => api.decide({ ...employee, duties: ['manager'] }, id, { action: 'approve', version: 1 }),
    /无权/,
  );
  assert.throws(() => api.decide(manager, id, { action: 'return', version: 1 }), /意见/);
  assert.equal(api.decide(manager, id, { action: 'approve', version: 1 }).stage, 'hr');
  assert.throws(() => api.decide(manager, id, { action: 'approve', version: 1 }), /刷新/);
  assert.equal(
    api.decide(hr, id, { action: 'return', version: 2, note: '补件' }).stage,
    'revision',
  );
  assert.equal(
    api.decide(employee, id, {
      action: 'resubmit',
      version: 3,
      note: '已修改',
      form: { ...form, deputy: '王华' },
    }).stage,
    'manager',
  );
  api.decide(manager, id, { action: 'approve', version: 4 });
  const done = api.decide(hr, id, { action: 'approve', version: 5 });
  assert.equal(statusLabel(done), '已通过');
  assert.equal(done.history.length, 6);
  assert.equal(createOffice(memory).detail(employee, id).form.deputy, '王华');
  assert.equal(api.list(hr, 'done')[0].id, id);
});
test('撤回或驳回的单据不再出现在待办中，终态禁止重审', () => {
  for (const [action, who, label] of [
    ['withdraw', employee, '已撤回'],
    ['reject', manager, '已驳回'],
  ]) {
    const api = createOffice(store()),
      form = serialize('leave', leave);
    const { id } = api.submit(employee, form, 'once');
    assert.equal(statusLabel(api.decide(who, id, { action, version: 1, note: '取消' })), label);
    assert.equal(
      api.list(manager, 'pending').some((r) => r.id === id),
      false,
    );
    assert.throws(() => api.decide(manager, id, { action: 'approve', version: 2 }), /刷新/);
  }
});

test('工作台待办按岗位生成，退回后只提醒申请人补件，未授权入口不展示', () => {
  const api = createOffice(store());
  const { id } = api.submit(employee, serialize('leave', leave), 'return-to-owner');
  const pending = api.overview(manager);
  assert.equal(pending.pending, api.list(manager, 'pending').length);
  assert.equal(queueLinks(manager, pending)[0].to, 'approval?tab=pending');
  api.decide(manager, id, { action: 'return', version: 1, note: '交接人需确认' });
  assert.equal(api.overview(manager).pending, pending.pending - 1);
  assert.ok(api.list(employee, 'revision').some((row) => row.id === id));
  assert.equal(queueLinks(employee, api.overview(employee))[0].to, 'approval?tab=revision');
  assert.deepEqual(
    queueLinks(employee, { pending: 9, paused: 1, assign: 3, load: 9, pool: 1 }),
    [],
  );
  assert.deepEqual(queueLinks(manager, { pending: -2, revision: null }), []);
  assert.deepEqual(
    queueLinks(warehouse, { assign: 1, load: 8, paused: 2 }).map((r) => r.to),
    ['delivery?station=1&filter=accepted'],
  );
});

test('派单、仓库、骑手与客户共用订单，地址按接单状态显示，签到和异常控制生效', () => {
  const memory = store();
  prepareDelivery(memory);
  prepareDelivery(memory);
  const pool = previewTasks(rider, 'pool');
  assert.equal(pool.length, 2);
  assert.equal(deliveryOverview(rider).pool, pool.length);
  assert.equal(pool[0].address, undefined);
  assert.deepEqual(previewTasks(outside, 'pool'), []);
  const row = pool[0],
    id = row.id;
  assert.throws(
    () => previewStep(warehouse, row, { action: 'assign', rider_id: rider.id }, true),
    /派单/,
  );
  assert.throws(
    () => previewStep(dispatcher, row, { action: 'assign', rider_id: outside.id }, true),
    /派单/,
  );
  previewStep(dispatcher, row, { action: 'assign', rider_id: rider.id }, true);
  assert.throws(() => previewStep(other, row, { action: 'accept' }), /接取/);
  const mine = previewTasks(rider, 'mine').find((o) => o.id === id);
  assert.ok(mine.address.detail);
  assert.equal(deliveryOverview(rider).mine, previewTasks(rider, 'mine').length);
  assert.ok(previewTasks(warehouse, 'station', 1, 'accepted').find((o) => o.id === id));
  const step = (who, action, version, fields = {}) =>
    previewStep(who, mine, { action, version, ...fields }, [warehouse, dispatcher].includes(who));
  assert.throws(() => water.transition(id, 'deliver', rider), /签到/);
  assert.throws(() => step(rider, 'sign', 1, { receipt: '签名', returned_buckets: 0 }), /流程/);
  assert.throws(() => step(warehouse, 'load', 1, { units: mine.units + 1 }), /数量/);
  step(warehouse, 'load', 1, { units: mine.units });
  assert.throws(() => step(rider, 'depart', 1), /更新/);
  step(rider, 'depart', 2);
  assert.throws(() => step(rider, 'checkin', 3, { latitude: 28, longitude: 110 }), /500/);
  step(rider, 'issue', 3, { note: '改约' });
  assert.equal(previewTasks(dispatcher, 'station')[0].exception_note, '改约');
  assert.equal(previewTasks(dispatcher, 'station', 1, 'paused')[0].id, id);
  assert.equal(deliveryOverview(dispatcher).paused, 1);
  assert.ok(!previewTasks(warehouse, 'station', 1, 'accepted').some((o) => o.id === id));
  assert.throws(() => step(rider, 'checkin', 4, mine.address), /异常/);
  step(dispatcher, 'resume', 4);
  step(rider, 'checkin', 5, mine.address);
  step(rider, 'sign', 6, { receipt: '本人', returned_buckets: 1 });
  const done = previewTasks(rider, 'done')[0];
  assert.equal(done.distance_m, 0);
  assert.equal(done.returned_buckets, 1);
  assert.equal(deliveryOverview(rider).delivered_today, 1);
  assert.equal(deliveryOverview(rider).returned_today, 1);
  assert.deepEqual(previewTasks(rider, 'mine', 1, 'all', id), []);
  assert.throws(() => previewTasks(rider, 'pool', 1, 'all', id), /本人/);
  assert.equal(done.address, undefined);
  assert.throws(() => step(rider, 'sign', 6, { receipt: '本人', returned_buckets: 1 }), /状态/);
  assert.equal(row.customer, undefined);
  const owner = ['work-sample-0', 'work-sample-1'].find((customer) =>
    water.customerOrders(customer).some((o) => o.id === id),
  );
  assert.ok(owner);
  assert.equal(water.transition(id, 'receive', owner).status, 'completed');
});

test('退单后新骑手可以接手，旧骑手无法再操作', () => {
  const memory = store();
  prepareDelivery(memory);
  const row = previewTasks(rider, 'pool')[0];
  previewStep(rider, row, { action: 'accept' });
  const owned = previewTasks(rider, 'mine').find((o) => o.id === row.id);
  previewStep(rider, owned, { action: 'release', version: owned.version, note: '临时换班' });
  water.transition(row.id, 'accept', other);
  assert.throws(
    () => previewStep(rider, owned, { action: 'depart', version: owned.version }),
    /无权/,
  );
  assert.equal(water.transition(row.id, 'deliver', other).status, 'delivered');
});

test('扫码解析区分电子与纸票，保留大小写，不访问二维码中的链接', () => {
  for (const input of [
    't=Ab_cd9',
    'pages/tickets?scene=t%3DAb_cd9',
    'https://example.org/mall-api/qr/t/Ab_cd9',
  ]) {
    assert.deepEqual(scanTicket(input), { code: 'Ab_cd9', kind: 'paper' });
  }
  assert.deepEqual(scanTicket('scene=h%253Dc-0Z'), { code: 'c-0Z', kind: 'electronic' });
  assert.deepEqual(scanTicket('abCD', 'electronic'), { code: 'abCD', kind: 'electronic' });
  for (const input of ['', 'http://example.org', '%mc', 't=foo<bar>', '../1234'])
    assert.throws(() => scanTicket(input));
});

test('审批检索在翻页前生效，按标题、申请人、部门和类型匹配，特殊字符按原文查找', () => {
  const api = createOffice(store());
  const form = serialize('leave', leave);
  const first = api.submit(employee, { ...form, title: '冷库年检 · 50%_甲' }, 'search-first');
  for (let i = 0; i < 32; i++)
    api.submit(employee, { ...form, title: '排班调整 ' + i }, 'search-follow-' + i);
  assert.ok(!api.list(manager, 'pending').some((row) => row.id === first.id));
  for (const q of ['  50%_  ', '冷库', '_甲']) {
    assert.deepEqual(
      api.list(manager, 'pending', 1, q).map((row) => row.id),
      [first.id],
    );
    assert.equal(api.list(manager, 'pending', 2, q).length, 0);
    assert.equal(api.list({ ...manager, department: '其他部门' }, 'pending', 1, q).length, 0);
    assert.equal(api.list({ ...manager, city_id: '其他城市' }, 'pending', 1, q).length, 0);
    assert.equal(api.list(manager, 'done', 1, q).length, 0);
  }
  assert.equal(api.list(employee, 'mine', 1, '不存在的编号').length, 0);
  assert.equal(api.list(manager, 'pending', 2, '排班调整').length, 2);
  for (const q of ['请假', employee.name, employee.department])
    assert.ok(api.list(manager, 'pending', 2, q).some((row) => row.id === first.id));
});
