import {
  water,
  waterActors,
  waterProducts,
  waterStores,
  waterCommunities,
} from '../../mock/water.js';
import { itinerary, formTotal, createKey, access, reviewer, holdsStage, forms } from './model.js';

const people = [
  ['employee', '陈悦', '员工'],
  ['manager', '周宁', '部门主管'],
  ['hr', '林瑶', '人事主管'],
  ['finance', '程敏', '财务复核员'],
  ['city_lead', '高晴', '城市负责人'],
  ['observer', '秦阳', '业务查阅员'],
  ['buyer', '张程', '采购负责人'],
  ['legal', '罗黎', '法务专员'],
  ['risk', '李欣', '风控负责人'],
  ['budget', '何宁', '预算负责人'],
  ['dispatcher', '朱湘', '配送调度'],
  ['warehouse', '杨建', '仓管员'],
  ['channel', '王玲', '城市代理'],
];
const city = waterStores[0].cityId;
export const actors = [
  ...waterActors
    .filter((a) => a.role === 'rider')
    .map((a) => ({ ...a, label: a.name, duties: [], city_id: a.cityId })),
  ...people.map(([id, name, title]) => ({
    id,
    name,
    label: name + ' · ' + title,
    role: 'user',
    department: ['employee', 'manager', 'city_lead', 'observer'].includes(id) ? '运营部' : title,
    duties: [id],
    channel: id === 'channel',
    city_id: city,
  })),
  ...waterActors
    .filter((a) => a.role === 'store')
    .map((a) => ({ ...a, label: a.name, duties: [], city_id: a.cityId })),
  {
    id: 'merchant',
    name: '湘西好物',
    label: '湘西好物 · 商家',
    role: 'merchant',
    duties: [],
    city_id: city,
  },
  {
    id: 'ticket-admin',
    name: '平台票务员',
    label: '平台票务员 · 管理员',
    role: 'admin',
    duties: [],
    city_id: city,
  },
];
export const defaults = {
  rider: 'rider-yong',
  counter: 'rider-yong',
  route: 'rider-yong',
  board: 'observer',
  approval: 'manager',
  apply: 'employee',
  station: 'dispatcher',
  store: 'store-yong',
  merchant: 'merchant',
  channel: 'channel',
  manage: 'ticket-admin',
};
export const actorById = (id) => actors.find((item) => item.id === id);
const copy = (value) => JSON.parse(JSON.stringify(value));
const officeKey = 'liyun.work.office.v1';
const seconds = () => Math.floor(Date.now() / 1000);
const ensure = (condition, message) => {
  if (!condition) throw new Error(message);
};
const stamp = (staff, action, stage, note, version) => ({
  actor: staff.name,
  actor_id: staff.id,
  action,
  stage,
  note,
  version,
  created_at: seconds(),
});
function make(staff, form, key) {
  return {
    id: createKey(),
    applicant_id: staff.id,
    applicant: staff.name,
    department: staff.department,
    city_id: staff.city_id,
    kind: form.kind,
    title: form.title,
    form,
    route: itinerary(form),
    stage: 'manager',
    step: 0,
    version: 1,
    status: 1,
    amount_cents: formTotal(form),
    submit_key: key,
    created_at: seconds(),
    updated_at: seconds(),
    history: [stamp(staff, 'submit', 'applicant', '提交申请', 1)],
  };
}
export function createOffice(storage) {
  function read() {
    const saved = storage.getStorageSync(officeKey);
    const seedVersion = officeKey + '.specialists';
    if (saved && storage.getStorageSync(seedVersion)) return copy(saved);
    const base = {
      reason: '已安排同组人员跟进当天订单，紧急事项可电话联系。',
      start: '2026-12-20',
      end: '2026-12-22',
    };
    const templates = [
      { ...base, kind: 'leave', title: '年假申请 · 3 天', leave_type: '年假', deputy: '李小青' },
      {
        kind: 'expenses',
        title: '门店巡检差旅报销',
        reason: '永定、武陵源两家门店巡检交通费。',
        amount_cents: 32800,
        category: '差旅',
        date: '2026-12-12',
        invoice: 'FP-1212008',
        payee: '陈悦',
      },
      {
        kind: 'purchase',
        title: '仓库防滑垫采购',
        reason: '雨季补充装车区防滑设施。',
        category: '仓储设备',
        quantity: 6,
        price_cents: 7800,
        item: '防滑垫',
        supplier: '湘西供应商',
        date: '2026-12-23',
      },
      {
        kind: 'contracts',
        title: '同城配送合作协议',
        reason: '年度配送与回桶服务。',
        category: '合作协议',
        amount_cents: 13800000,
        counterparty: '武陵配送服务部',
        revision: 'V1.2',
        risk: '高',
        start: '2027-01-01',
        end: '2027-12-31',
      },
    ];
    const rows = saved
      ? copy(saved)
      : templates.map((form, i) => {
          const row = make(actorById('employee'), form, 'sample-' + i);
          row.created_at -= i * 3600 + 600;
          row.history[0].created_at = row.created_at;
          return row;
        });
    // Seed later steps once, keeping existing applications, IDs and decisions on upgrade.
    const specialists = [
      [
        'hr',
        {
          ...templates[0],
          title: '仓库轮班调休',
          leave_type: '调休',
          reason: '上周末盘点加班，本周已完成交接。',
        },
      ],
      [
        'finance',
        {
          ...templates[1],
          title: '社区水站对账交通费',
          amount_cents: 18600,
          invoice: 'FP-1212021',
          reason: '往返水站核对回桶账单。',
        },
      ],
      [
        'buyer',
        {
          ...templates[2],
          title: '水站周转筐采购',
          item: '周转筐',
          quantity: 20,
          price_cents: 2500,
          reason: '补充货架分拣周转筐。',
        },
      ],
      [
        'legal',
        {
          kind: 'seal',
          title: '配送协议用印',
          seal: '合同章',
          document: '社区供水配送协议',
          copies: 2,
          date: '2026-12-21',
          direction: '对外送达',
          reason: '双方各留存一份。',
        },
      ],
      [
        'risk',
        { ...templates[3], title: '年度仓配合作合同', reason: '核对年度仓配履约与异常赔付约定。' },
      ],
      [
        'budget',
        {
          ...templates[2],
          title: '保温箱采购预算确认',
          item: '保温箱',
          quantity: 30,
          price_cents: 9800,
          reason: '本月追加冷链周转器具，预算已调增。',
        },
      ],
    ];
    for (const [stage, form] of specialists) {
      const key = 'sample-review-' + stage;
      if (rows.some((row) => row.submit_key === key)) continue;
      const row = make(actorById('employee'), form, key);
      row.step = stage === 'budget' ? -1 : row.route.indexOf(stage);
      row.stage = stage;
      row.created_at -= 3600;
      row.history[0].created_at = row.created_at;
      for (let i = 0; i < row.step; i++) {
        const step = row.route[i];
        const event = stamp(actorById(step), 'approve', step, '材料已核对', ++row.version);
        event.created_at = row.created_at + (i + 1) * 600;
        row.history.push(event);
      }
      rows.push(row);
    }
    storage.setStorageSync(officeKey, rows);
    storage.setStorageSync(seedVersion, true);
    return rows;
  }
  function show(person, row) {
    const mine = person.id === row.applicant_id;
    const can_review = !!(
      !mine &&
      row.status === 1 &&
      reviewer(person) &&
      holdsStage(person, row.stage) &&
      row.city_id === person.city_id &&
      (row.stage !== 'manager' || person.department === row.department)
    );
    return { ...copy(row), mine, can_review };
  }
  function guard(person) {
    ensure(access(person, 'approval'), '当前岗位未开通移动办公');
  }
  const needsChange = (row) => row.mine && row.status === 1 && row.stage === 'revision';
  return {
    overview(person) {
      guard(person);
      const rows = read().map((row) => show(person, row));
      return {
        pending: rows.filter((r) => r.can_review).length,
        revision: rows.filter(needsChange).length,
      };
    },
    departmentReport(person, now = Date.now()) {
      ensure(access(person, 'board'), '当前岗位未开通部门概览');
      const month = (ms) => new Date(ms + 8 * 3600000).toISOString().slice(0, 7);
      const period = month(now);
      const totals = new Map();
      for (const row of read()) {
        if (
          row.department !== person.department ||
          row.city_id !== person.city_id ||
          month(row.created_at * 1000) !== period
        )
          continue;
        const result = totals.get(row.kind) || {
          kind: row.kind,
          total: 0,
          running: 0,
          revision: 0,
          approved: 0,
          rejected: 0,
          withdrawn: 0,
        };
        result.total++;
        result[
          { 2: 'approved', 3: 'rejected', 4: 'withdrawn' }[row.status] ||
            (row.stage === 'revision' ? 'revision' : 'running')
        ]++;
        totals.set(row.kind, result);
      }
      return {
        period,
        department: person.department,
        rows: [...totals.values()].sort((a, b) => b.total - a.total),
      };
    },
    list(person, tab, page = 1, keyword = '', kind = '') {
      guard(person);
      return read()
        .map((row) => show(person, row))
        .filter((row) =>
          tab === 'mine'
            ? row.mine
            : tab === 'pending'
            ? row.can_review
            : tab === 'revision'
            ? needsChange(row)
            : row.history.some(
                (e) =>
                  e.actor_id === person.id && ['approve', 'reject', 'return'].includes(e.action),
              ),
        )
        .filter(
          (row) =>
            (!kind || kind === row.kind) &&
            row.city_id === person.city_id &&
            [row.title, row.applicant, row.department, forms[row.kind]?.name].some((value) =>
              String(value || '').includes(keyword.trim()),
            ),
        )
        .slice((page - 1) * 30, page * 30);
    },
    detail(person, id) {
      guard(person);
      const row = read().find((x) => x.id === id);
      ensure(row, '未找到申请');
      const result = show(person, row);
      ensure(
        person.city_id === row.city_id &&
          (result.mine || result.can_review || row.history.some((e) => e.actor_id === person.id)),
        '无权查看该申请',
      );
      return result;
    },
    submit(person, form, key) {
      guard(person);
      const rows = read();
      const old = rows.find((item) => item.applicant_id === person.id && item.submit_key === key);
      if (old) {
        ensure(JSON.stringify(old.form) === JSON.stringify(form), '提交内容已变化，请重新申请');
        return show(person, old);
      }
      const row = make(person, copy(form), key);
      storage.setStorageSync(officeKey, [row, ...rows]);
      return show(person, row);
    },
    decide(person, id, input) {
      guard(person);
      const rows = read();
      const row = rows.find((r) => r.id === id);
      ensure(row && row.status === 1 && row.version === input.version, '申请已更新，请刷新');
      const before = show(person, row);
      const { action, form } = input;
      const note = String(input.note || '').trim();
      ensure(note || action === 'approve', '请填写办理意见');
      const stage = row.stage;
      if (action === 'withdraw') {
        ensure(before.mine, '仅申请人可撤回');
        row.status = 4;
      } else if (action === 'resubmit') {
        ensure(before.mine && stage === 'revision' && form?.kind === row.kind, '当前不能补件');
        Object.assign(row, {
          title: form.title,
          form,
          route: itinerary(form),
          stage: 'manager',
          step: 0,
          amount_cents: formTotal(form),
        });
      } else {
        ensure(before.can_review, '当前岗位无权审批');
        if (action === 'reject') row.status = 3;
        else if (action === 'return') row.stage = 'revision';
        else if (action === 'approve') {
          row.step++;
          row.stage = row.route[row.step] || '';
          if (!row.stage) row.status = 2;
        } else throw new Error('无效的审批操作');
      }
      row.version++;
      row.updated_at = seconds();
      if (row.status !== 1) row.stage = '';
      row.history.push(stamp(person, action, stage, note || '同意', row.version));
      storage.setStorageSync(officeKey, [row, ...rows.filter((r) => r.id !== id)]);
      return show(person, row);
    },
  };
}

const taskKey = 'liyun.work.delivery.v1';
const storeActor = (id) => waterActors.find((a) => a.storeId === id);
export function prepareDelivery(storage) {
  if (storage.getStorageSync(taskKey)) return;
  // The sample customer is separate from the signed-in shopper. Handoffs use the existing water ledger.
  ['澧水花园 3 栋 102', '观音桥小区 5 栋 301', '滨河公寓 1 栋 208', '中心花园 2 栋 502'].forEach(
    (address, i) => {
      const outlet = waterStores[i === 1 ? 1 : 0];
      const order = water.placeOrder({
        requestId: 'work-seed-' + i,
        customer: 'work-sample-' + i,
        storeId: outlet.id,
        productId: waterProducts[1 + (i % 2)].id,
        quantity: [2, 1, 3, 2][i],
        address,
        location: { latitude: 29.117 + i * 0.004, longitude: 110.479 + i * 0.005 },
      });
      if (order.status === 'pending_payment') water.transition(order.id, 'pay', order.customer);
      if (i === 3) return;
      const entry = water
        .deliveryOrders(storeActor(outlet.id))
        .find((item) => item.id === order.id);
      if (entry.status === 'paid') water.transition(order.id, 'dispatch', storeActor(outlet.id));
      if (i === 2 && !entry.riderId) water.transition(order.id, 'claim', actorById('rider-yong'));
    },
  );
  storage.setStorageSync(taskKey, true);
}
function taskRows(person, tab) {
  const station = tab === 'station';
  ensure(access(person, station ? 'station' : 'rider'), '当前岗位无权查看配送任务');
  const tasks = station
    ? waterStores
        .filter((s) => s.cityId === person.city_id)
        .flatMap((s) => water.deliveryOrders(storeActor(s.id)))
    : water.deliveryOrders(person);
  return tasks
    .filter((o) =>
      ({
        pool: ['shipped'],
        mine: ['delivering'],
        done: ['delivered', 'completed'],
        station: ['shipped', 'delivering'],
      }[tab]?.includes(o.status)),
    )
    .map((o) => {
      const store = waterStores.find((s) => s.id === o.storeId);
      const phase =
        o.status === 'shipped'
          ? 'pool'
          : o.status === 'delivering'
          ? o.proof?.phase || 'accepted'
          : 'signed';
      return {
        id: o.id,
        number: o.id,
        store_id: o.storeId,
        store: store.name,
        community: waterCommunities.find((c) => c.id === store.communityId)?.name,
        rider_name: actorById(o.riderId)?.name,
        kind: o.kind,
        units: o.quantity,
        status: o.status,
        created_at: o.createdAt / 1000,
        items: [
          {
            name: o.title + ' ' + (waterProducts.find((p) => p.id === o.productId)?.volume || ''),
            quantity: o.quantity,
          },
        ],
        address:
          tab === 'mine' ? { detail: o.address, coord_system: 'gcj02', ...o.location } : undefined,
        ...(o.proof || {}),
        phase,
        version: o.proof?.version || 0,
      };
    })
    .sort(
      (a, b) =>
        Number(!!b.exception_note) - Number(!!a.exception_note) || b.created_at - a.created_at,
    );
}
const taskFilter = (row) => (row.exception_note ? 'paused' : row.phase);
export function previewTasks(person, tab, page = 1, filter = 'all', focus = '') {
  ensure(!focus || tab === 'mine', '只能定位本人配送中的订单');
  return taskRows(person, tab)
    .filter(
      (row) => (!focus || row.id === focus) && (filter === 'all' || taskFilter(row) === filter),
    )
    .slice((page - 1) * 30, page * 30);
}
export function deliveryOverview(person) {
  const out = {};
  if (access(person, 'rider')) {
    out.pool = taskRows(person, 'pool').length;
    out.mine = taskRows(person, 'mine').length;
    const localDay = (ms) => Math.floor((ms + 8 * 3600000) / 86400000);
    const today = localDay(Date.now());
    const complete = taskRows(person, 'done').filter(
      (row) => row.signed_at && localDay(row.signed_at) === today,
    );
    out.delivered_today = complete.length;
    out.returned_today = complete.reduce((sum, r) => sum + (r.returned_buckets || 0), 0);
  }
  if (access(person, 'station')) {
    const rows = taskRows(person, 'station');
    const count = (state) => rows.filter((row) => taskFilter(row) === state).length;
    if (person.duties.includes('warehouse')) out.load = count('accepted');
    if (person.duties.includes('dispatcher')) {
      out.assign = count('pool');
      out.paused = count('paused');
    }
  }
  return out;
}
export function previewStep(person, row, input, station) {
  const { action } = input;
  if (action === 'assign') {
    const rider = actorById(input.rider_id);
    ensure(
      person.duties.includes('dispatcher') &&
        rider?.role === 'rider' &&
        rider.city_id === person.city_id,
      '无权派单',
    );
    return water.transition(row.id, 'claim', rider);
  }
  if (station) {
    ensure(
      person.duties.includes(action === 'load' ? 'warehouse' : 'dispatcher'),
      '该岗位无权处理',
    );
    const actor = storeActor(row.store_id);
    ensure(actor && actor.cityId === person.city_id, '仅可处理同城任务');
    return water.deliveryStep(row.id, actor, input);
  }
  ensure(access(person, 'rider'), '请使用骑手账号');
  if (action === 'accept') return water.transition(row.id, 'claim', person);
  return water.deliveryStep(row.id, person, input);
}
