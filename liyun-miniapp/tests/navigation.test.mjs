import assert from 'node:assert/strict';
import test from 'node:test';
import { actors, actorById, createOffice } from '../pages/liyun-work/preview.js';
import { access, reviewer, forms, dutyLabels, roles, pages } from '../pages/liyun-work/model.js';
import {
  dispatchSummary,
  deskMode,
  quickActions,
  accountJobs,
  family,
  workTabs,
  approvalSummary,
  reportTotals,
  personTitle,
} from '../pages/liyun-work/navigation.js';
import { currentStep, moveStop, stopOrder } from '../pages/liyun-work/stops.js';
import { canSimulate, makeTrip, locationAt, TRIP_MS } from '../pages/liyun-shared/trip.js';

const keys = (person) => workTabs(person).map((item) => item.key);
const staff = actorById;
function office() {
  const memory = new Map();
  return createOffice({
    getStorageSync: (k) => memory.get(k),
    setStorageSync: (k, v) => memory.set(k, v),
  });
}

test('各岗位底栏只列已授权业务，可从工作台打开所有岗位，混岗不拦截其他入口', () => {
  assert.deepEqual(keys(null), []);
  assert.deepEqual(keys(staff('rider-yong')), ['hub', 'rider', 'counter', 'route', 'mine']);
  assert.deepEqual(keys(staff('manager')), ['hub', 'pending', 'apply', 'applied', 'mine']);
  assert.deepEqual(keys(staff('employee')), ['hub', 'applied', 'apply', 'revision', 'mine']);
  assert.deepEqual(keys(staff('observer')), ['hub', 'board', 'mine']);
  assert.deepEqual(keys(staff('warehouse')), ['hub', 'station', 'apply', 'applied', 'mine']);
  assert.deepEqual(keys(staff('store-yong')), ['hub', 'store', 'counter', 'mine']);
  assert.deepEqual(keys(staff('merchant')), ['hub', 'merchant', 'mine']);
  assert.deepEqual(keys({ ...staff('observer'), duties: [], online: true }), [
    'hub',
    'customer',
    'mine',
  ]);
  const mixed = { ...staff('rider-yong'), duties: ['manager', 'observer'] };
  assert.deepEqual(accountJobs(mixed), ['rider', 'counter', 'route', 'approval', 'apply', 'board']);
  assert.equal(reviewer(mixed), true);
  assert.ok(personTitle(mixed).includes('部门主管'));
  for (const a of actors) {
    const available = workTabs(a);
    assert.ok(available.length >= 3 && available.length <= 5);
    assert.equal(new Set(keys(a)).size, available.length);
    assert.equal(available[0].key, 'hub');
    assert.equal(available.at(-1).key, 'mine');
    assert.ok(['office', 'special', 'rider', 'commerce'].includes(family(a)));
    for (const item of available) {
      if (['hub', 'mine'].includes(item.key)) continue;
      if (item.key === 'pending') assert.equal(reviewer(a), true);
      assert.equal(
        access(a, ['applied', 'revision', 'pending'].includes(item.key) ? 'approval' : item.key),
        true,
        item.key,
      );
    }
  }
});

test('城市负责人处理本部门待办并阻止自审，已处理申请从其他主管的待办中消失', () => {
  const api = office(),
    lead = staff('city_lead');
  const row = api.list(lead, 'pending')[0];
  assert.equal(row.stage, 'manager');
  for (const x of [
    { ...lead, city_id: '外地' },
    { ...lead, department: '渠道部' },
    { ...lead, id: row.applicant_id },
  ]) {
    assert.equal(api.list(x, 'pending').length, 0);
    assert.throws(() => api.decide(x, row.id, { action: 'approve', version: 1 }), /无权/);
  }
  const advanced = api.decide(lead, row.id, { action: 'approve', version: 1, note: '交接已确认' });
  assert.equal(advanced.stage, 'hr');
  assert.equal(
    api.list(staff('manager'), 'pending').some((item) => item.id === row.id),
    false,
  );
  assert.throws(
    () => api.decide(staff('manager'), row.id, { action: 'approve', version: 1 }),
    /刷新/,
  );
  assert.equal(api.list(staff('hr'), 'pending')[0].id, row.id);
  assert.equal(api.list(lead, 'done')[0].history.at(-1).note, '交接已确认');
});

test('业务查阅员获得当月本部门件数，无法获得单据详情或办理入口', () => {
  const api = office(),
    reader = staff('observer'),
    manager = staff('manager');
  const record = api.list(manager, 'pending')[0];
  const month = api.departmentReport(reader);
  assert.ok(reportTotals(month.rows).total > 0);
  for (const row of month.rows) {
    assert.equal(
      row.total,
      row.approved + row.revision + row.running + row.withdrawn + row.rejected,
    );
    assert.deepEqual(Object.keys(row).sort(), [
      'approved',
      'kind',
      'rejected',
      'revision',
      'running',
      'total',
      'withdrawn',
    ]);
  }
  assert.deepEqual(api.departmentReport({ ...reader, department: '异地' }).rows, []);
  assert.deepEqual(api.departmentReport({ ...reader, city_id: '异地' }).rows, []);
  assert.deepEqual(api.departmentReport(reader, 0).rows, []);
  assert.throws(() => api.departmentReport(manager), /未开通/);
  for (const f of [
    () => api.detail(reader, record.id),
    () => api.submit(reader, record.form, 'x'),
    () => api.list(reader, 'mine'),
    () => api.decide(reader, record.id, { action: 'approve', version: 1 }),
  ]) {
    assert.throws(f, /未开通/);
  }
  const stage = api.decide(manager, record.id, {
    action: 'return',
    version: 1,
    note: '请补充相关凭证',
  });
  assert.equal(stage.stage, 'revision');
  assert.equal(
    reportTotals(api.departmentReport(reader).rows).revision,
    reportTotals(month.rows).revision + 1,
  );
});

test('常用专业复核均有模拟待办，打开后只推进对应节点，预算确认先于部门审批', () => {
  const api = office();
  for (const role of ['hr', 'finance', 'legal', 'buyer', 'risk', 'budget']) {
    const who = staff(role);
    const row = api.list(who, 'pending').find((r) => r.submit_key === 'sample-review-' + role);
    assert.equal(row.stage, role);
    assert.equal(row.history.length, row.version);
    assert.ok(approvalSummary(row));
    const fresh = api.decide(who, row.id, { action: 'approve', version: row.version });
    if (role === 'budget') assert.equal(fresh.stage, 'manager');
    assert.equal(
      api.list(who, 'pending').some((item) => item.id === row.id),
      false,
    );
    assert.equal(api.list(who, 'done')[0].id, row.id);
  }
});

test('七类筛选先于分页，按标题与种类交叉查询，下一单保留筛选条件', () => {
  const api = office(),
    who = staff('manager'),
    emp = staff('employee');
  const source = api.list(who, 'pending')[0].form;
  for (let i = 0; i < 32; i++) api.submit(emp, { ...source, title: '假期调整' + i }, 'leave-' + i);
  assert.ok(api.list(who, 'pending').every((item) => item.kind === 'leave'));
  assert.equal(api.list(who, 'pending', 1, '门店', 'expenses')[0].title, '门店巡检差旅报销');
  assert.equal(api.list(who, 'pending', 2, '调整', 'leave').length, 2);
  assert.equal(api.list(who, 'pending', 1, '调整', 'seal').length, 0);
  for (const kind of Object.keys(forms))
    assert.equal(
      api.list(who, 'pending', 1, '', kind).every((row) => row.kind === kind),
      true,
    );
});

test('配送清单仅保存编号，去重、移除已完结任务并在末尾添加新订单', () => {
  const stop = { phase: 'accepted', address: { detail: '模拟收货地址' } };
  const rows = [
    { ...stop, id: 'a' },
    { ...stop, id: 'b' },
    { ...stop, id: 'c' },
    { ...stop, id: 'd', phase: 'signed' },
    { id: 'e', phase: 'loaded' },
    { ...stop, id: 'f', phase: 'pool' },
  ];
  const sorted = stopOrder(rows, ['b', 'b', 'old', 'd', 'a', 'e', 'f']);
  assert.deepEqual(
    sorted.map((row) => row.id),
    ['b', 'a', 'c'],
  );
  assert.deepEqual(moveStop(sorted, 1, 0), ['a', 'b', 'c']);
  assert.deepEqual(moveStop(sorted, -1, 1), ['b', 'a', 'c']);
  assert.equal(currentStep({ phase: 'checked' }), '签收回单');
  assert.equal(currentStep({ ...stop, exception_note: '临时改约' }), '处理异常');
});

test('模拟地图无需收货坐标，只为有地址、尚未送达的配送任务提供入口', () => {
  for (const phase of ['accepted', 'loaded', 'departed', 'checked']) {
    assert.ok(canSimulate({ phase, address: { detail: '模拟社区' } }));
  }
  for (const row of [
    null,
    {},
    { phase: 'accepted' },
    { phase: 'pool', address: {} },
    { phase: 'signed', address: {} },
    { phase: 'other', address: {} },
  ]) {
    assert.equal(canSimulate(row), false);
  }
});

test('模拟社区使用稳定的示意路线，绘图数据不含单号、姓名、经纬度或手机号', () => {
  const row = Object.freeze({
    id: 'order-xyz',
    address: { latitude: 30, longitude: 120, name: '甲', phone: '12345' },
  });
  const trip = makeTrip(row.id);
  assert.deepEqual(trip, makeTrip(row.id));
  assert.ok(!JSON.stringify(trip).includes(row.id));
  assert.ok(!JSON.stringify(trip).includes('12345'));
  assert.notDeepEqual(makeTrip('1'), makeTrip('2'));
  assert.notDeepEqual(makeTrip('永定模拟社区').end, makeTrip('武陵源模拟社区').end);
  assert.ok(!JSON.stringify(makeTrip('永定模拟社区')).includes('永定模拟社区'));
  assert.ok(trip.metres > 0 && trip.minutes > 0);
  assert.ok(makeTrip().legs.length > 1);
});

test('模拟骑行沿街道逐段移动，剩余里程、时间连续递减，最终停在终点', () => {
  for (const key of ['0', '1', '2']) {
    const trip = makeTrip(key);
    let previous = locationAt(trip, -5);
    assert.equal(previous.metres, trip.metres);
    assert.equal(previous.minutes, trip.minutes);
    assert.equal(previous.x, trip.legs[0].x);
    assert.equal(previous.y, trip.legs[0].y);
    const turns = new Set();
    for (let i = 1; i <= 200; i++) {
      const next = locationAt(trip, (TRIP_MS * i) / 200);
      assert.ok(next.metres <= previous.metres && next.minutes <= previous.minutes);
      assert.equal(next.arrived, i === 200);
      assert.ok(Math.hypot(next.x - previous.x, next.y - previous.y) < 4);
      assert.ok(next.x >= 0 && next.x <= 360 && next.y >= 0 && next.y <= 180);
      if (!next.arrived) turns.add(next.direction);
      previous = next;
    }
    assert.ok(turns.size >= 2);
    assert.equal(previous.metres, 0);
    assert.equal(previous.minutes, 0);
    assert.equal(previous.x, trip.end.x);
    assert.equal(previous.y, trip.end.y);
    assert.deepEqual(locationAt(trip, TRIP_MS + 1000), previous);
    assert.deepEqual(locationAt(trip, NaN), locationAt(trip, 0));
  }
});

test('所有基础账号和内部岗位组合的快捷入口、底栏与实际授权一致', () => {
  const grants = Object.keys(dutyLabels);
  assert.deepEqual(new Set(actors.flatMap((person) => person.duties)), new Set(grants));
  const all = [
    [],
    ...grants.map((d) => [d]),
    ...grants.flatMap((d, i) => grants.slice(i + 1).map((other) => [d, other])),
    grants,
  ];
  for (const role of Object.keys(roles)) {
    for (const duties of all) {
      const person = { role, duties, online: true, channel: duties.includes('channel') };
      const shortcuts = quickActions(person).map((item) => item.key);
      const permitted = [...Object.keys(pages), 'customer'].filter((job) => access(person, job));
      assert.deepEqual(shortcuts.sort(), permitted.sort());
      const tabs = workTabs(person);
      assert.ok(tabs.length >= 3 && tabs.length <= 5);
      assert.equal(tabs.filter((t) => t.main).length <= 1, true);
      assert.equal(new Set(tabs.map((x) => x.target)).size, tabs.length);
      for (const tab of tabs.slice(1, -1)) {
        const id = ['pending', 'revision', 'applied'].includes(tab.key) ? 'approval' : tab.key;
        assert.ok(shortcuts.includes(id), tab.key);
        if (tab.key === 'pending') assert.ok(reviewer(person));
      }
    }
  }
});

test('登录后的工作摘要只显示当前职责，交接摘要不带客户资料', () => {
  for (const a of actors) assert.equal(deskMode(a), '');
  for (const [id, mode] of Object.entries({
    'ticket-admin': 'admin',
    'store-yong': 'store',
    merchant: 'merchant',
    observer: 'board',
    city_lead: 'board',
    employee: 'employee',
    warehouse: 'employee',
    channel: 'channel',
    manager: '',
    'rider-yong': '',
  })) {
    const person = { ...staff(id), online: true };
    assert.equal(deskMode(person), mode, id);
  }
  assert.equal(deskMode({ online: true, role: 'user', duties: [] }), 'shop');
  assert.equal(deskMode({ online: true, role: 'unknown', duties: ['employee'] }), '');
  const current = {
    total: 3,
    items: [
      {
        address: { name: '李先生', detail: '收货地点' },
        items: [
          { name: '莓茶', quantity: 2 },
          { name: '蜂蜜', quantity: 1 },
        ],
      },
    ],
  };
  assert.deepEqual(dispatchSummary(current, { total: 0 }), {
    item: '莓茶 等2种商品',
    units: 3,
    paid: 3,
    shipped: 0,
  });
  assert.deepEqual(dispatchSummary({ total: 0, items: [] }, { total: 1 }), {
    item: '',
    units: 0,
    paid: 0,
    shipped: 1,
  });
});
