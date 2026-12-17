import { access, reviewer, roles, dutyLabels, pages } from './model.js';

// The server grants capabilities. Destination names and deep links stay local.
export function personTitle(person) {
  if (!person) return '';
  const titles = (person.duties || []).map((d) => dutyLabels[d]).filter(Boolean);
  if (person.role !== 'user' || !titles.length) titles.unshift(roles[person.role] || '岗位账号');
  if (person.channel && !titles.includes(dutyLabels.channel)) titles.push(dutyLabels.channel);
  return titles.join(' · ');
}

const links = {
  hub: ['工作台', 'home', 'index'],
  rider: ['配送', 'paperplane', 'delivery'],
  route: ['路线', 'map', 'route'],
  counter: ['核销', 'scan', 'counter'],
  pending: ['审批', 'checkbox', 'approval?tab=pending'],
  applied: ['进度', 'calendar', 'approval?tab=mine'],
  revision: ['补件', 'folder-add', 'approval?tab=revision'],
  apply: ['申请', 'plusempty', 'apply'],
  station: ['任务', 'map', 'delivery?station=1'],
  store: ['订单', 'shop', 'orders?kind=store'],
  merchant: ['经营', 'shop', 'orders?kind=merchant'],
  channel: ['渠道', 'staff', 'orders?kind=channel'],
  manage: ['管理', 'gear', 'manage'],
  board: ['概览', 'eye', 'board'],
  customer: ['商城', 'shop', 'customer'],
  mine: ['我的', 'person', 'mine'],
};
export function workTabs(me) {
  if (!access(me, 'profile')) return [];
  const can = (job) => access(me, job);
  const office = can('approval');
  let keys;
  if (can('rider')) keys = ['rider', 'counter', 'route'];
  else if (can('store'))
    keys = ['store', 'counter', office ? (reviewer(me) ? 'pending' : 'applied') : null];
  else if (can('merchant'))
    keys = [
      'merchant',
      can('channel') ? 'channel' : null,
      office ? (reviewer(me) ? 'pending' : 'applied') : null,
    ];
  else if (can('station')) keys = ['station', 'apply', reviewer(me) ? 'pending' : 'applied'];
  else if (can('manage'))
    keys = [
      'manage',
      office ? 'apply' : null,
      office ? (reviewer(me) ? 'pending' : 'applied') : null,
    ];
  else if (office)
    keys = [
      reviewer(me) ? 'pending' : can('channel') ? 'channel' : 'applied',
      'apply',
      reviewer(me) || can('channel') ? 'applied' : 'revision',
    ];
  else if (can('board')) keys = ['board'];
  else keys = [can('customer') ? 'customer' : null, can('channel') ? 'channel' : null];
  const chosen = ['hub', ...keys.filter(Boolean), 'mine'];
  return chosen.map((key, i) => {
    const [label, icon, target] = links[key];
    return {
      key,
      label,
      icon,
      target,
      main: chosen.length === 5 && i === 2 && ['apply', 'counter'].includes(key),
    };
  });
}

export const clients = [
  ['rider', '配送与站点', '骑手、调度、仓库、门店', 'paperplane'],
  ['office', '员工与审批', '员工、主管、城市负责人、财务、人事', 'checkbox'],
  ['special', '专业复核', '采购、预算、法务、风控、业务查阅', 'auth'],
  ['commerce', '经营与管理', '商家、渠道、平台管理', 'shop'],
];
export function family(person) {
  if (['rider', 'store'].includes(person.role) || access(person, 'station')) return 'rider';
  if (['merchant', 'admin'].includes(person.role) || person.channel) return 'commerce';
  if (person.duties?.some((d) => ['buyer', 'legal', 'risk', 'budget', 'observer'].includes(d)))
    return 'special';
  return 'office';
}
export function accountJobs(person) {
  const order = [
    'rider',
    'counter',
    'route',
    'station',
    'approval',
    'apply',
    'board',
    'store',
    'merchant',
    'channel',
    'manage',
  ];
  return order.filter((job) => access(person, job));
}
export const quickActions = (person) => {
  const jobs = accountJobs(person);
  if (access(person, 'customer')) jobs.push('customer');
  return jobs.map((key) => ({
    key,
    label: key === 'customer' ? '商城与订水' : pages[key][0],
    icon: key === 'customer' ? 'shop' : pages[key][2],
  }));
};

export function approvalSummary(item) {
  const f = item.form || {};
  if (f.kind === 'leave')
    return [f.leave_type, f.start, f.end && f.end !== f.start ? '至 ' + f.end : '']
      .filter(Boolean)
      .join(' ');
  if (f.kind === 'outing')
    return [f.destination, f.date, [f.start_time, f.end_time].filter(Boolean).join('–')]
      .filter(Boolean)
      .join(' · ');
  if (f.kind === 'trip') return [f.destination, f.transport, f.start].filter(Boolean).join(' · ');
  if (f.kind === 'purchase')
    return [f.item, f.quantity && '× ' + f.quantity, f.supplier].filter(Boolean).join(' · ');
  if (f.kind === 'contracts')
    return [f.counterparty, f.risk && f.risk + '风险'].filter(Boolean).join(' · ');
  if (f.kind === 'seal')
    return [f.seal, f.document, f.copies && f.copies + ' 份'].filter(Boolean).join(' · ');
  return [f.category, f.payee, f.date].filter(Boolean).join(' · ');
}

export function reportTotals(rows = []) {
  const result = { total: 0, running: 0, revision: 0, approved: 0, rejected: 0, withdrawn: 0 };
  for (const k of Object.keys(result))
    result[k] = rows.reduce((sum, r) => sum + (Number(r[k]) || 0), 0);
  return result;
}

// The desk shows a small slice of information from an existing authorized entry.
// Offline users keep the role directory and never fetch online summaries.
export function deskMode(person) {
  if (!person?.online || !access(person, 'profile') || access(person, 'rider')) return '';
  if (access(person, 'manage')) return 'admin';
  if (access(person, 'store')) return 'store';
  if (access(person, 'merchant')) return 'merchant';
  if (access(person, 'board')) return 'board';
  if (reviewer(person)) return '';
  if (access(person, 'channel')) return 'channel';
  if (access(person, 'apply')) return 'employee';
  return access(person, 'customer') ? 'shop' : '';
}

export function dispatchSummary(paid, shipped) {
  const items = paid.items?.[0]?.items || [];
  const names = items.map((item) => item.name).filter(Boolean);
  const item = names.length > 1 ? names[0] + ' 等' + names.length + '种商品' : names[0] || '';
  return {
    paid: paid.total,
    shipped: shipped.total,
    item,
    units: items.reduce((sum, line) => sum + (Number(line.quantity) || 0), 0),
  };
}
