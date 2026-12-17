// These codes are deliberately opaque to the old sales, registration and water-ticket scanners.
// No URL, personal details, session data or real registration codes are encoded.
export const CODE_TYPES = [
  {
    id: 'customer',
    label: '客户码',
    marker: 'S',
    headline: '好水好物，送到家',
    use: '客户扫码绑定后，后续消费计入你的业绩',
    action: '确认绑定',
    visitor: '周晓雨',
    phone: '138****0619',
    intro: '确认后，你将成为这位推广员的客户。后续消费计入对方的推广业绩。',
  },
  {
    id: 'referral',
    label: '推荐码',
    marker: 'R',
    headline: '成为品牌伙伴',
    use: '新伙伴扫码注册后，加入你的直属团队',
    action: '确认注册并加入',
    visitor: '宋嘉禾',
    phone: '156****0918',
    intro: '推荐人已自动填入。完成注册后，你将加入这位推荐人的直属团队。',
  },
  {
    id: 'company',
    label: '公司码',
    marker: 'C',
    headline: '来自张家界的好物',
    use: '扫码直达商城，不绑定个人，不产生个人提成',
    action: '进入商城',
    intro: '从公司统一入口进入商城。此次访问不绑定个人，消费不产生个人推广提成。',
  },
];

export const SAMPLE_ORDER = { title: '天源森泉 15L 桶装水', amount: 2500, commission: 150 };
const visitorId = 'new-customer';
const customerNames =
  '刘文静 李春华 王子安 陈芳 吴雨晴 许佳怡 张星宇 赵云 叶丽 罗芊芊 钟慧玲 孙然 何俊文 肖小禾 李秋 杨丽丽 郑文 田园 罗清远 沈一帆 孙微 王思雨 龚梅 张佳'.split(
    ' ',
  );
const teammateNames = '袁思琪 侯家明 陈雯 吴乐 吕远 周佳 刘城 田乐安'.split(' ');
const products = [
  SAMPLE_ORDER,
  { title: '张家界莓茶 250g', amount: 12800, commission: 768 },
  { title: '土家腊肉 500g', amount: 6880, commission: 413 },
  { title: '山野蜂蜜 500g', amount: 8900, commission: 534 },
  { title: '天源森泉 520mL × 24瓶', amount: 4800, commission: 288 },
];
const dayMs = 86400000;
const stamp = (ms) => new Date(ms + 8 * 3600000).toISOString().slice(0, 10);
const dayStart = (day) => Date.parse(day + 'T00:00:00+08:00');

export function makeCode(type, member) {
  const kind = CODE_TYPES.find((entry) => entry.id === type);
  if (!kind) throw new Error('未知的推广码');
  if (type !== 'company' && !/^[A-Z0-9-]{4,24}$/i.test(member || ''))
    throw new Error('模拟编号无效');
  return 'LYZP-MOCK:' + kind.marker + ':' + (type === 'company' ? 'HOME' : member);
}

export function previewFor(payload, member) {
  return CODE_TYPES.find((kind) => makeCode(kind.id, member) === payload) || null;
}

function seed(day) {
  const since = (n) => stamp(dayStart(day) - n * dayMs);
  const people = (names, group, role) =>
    names.map((name, i) => ({
      id: group + (i + 1),
      name,
      phone: ['138', '139', '151'][i % 3] + '****' + (1218 + i * 153),
      joined: since(9 + i * 6),
      role: role[i % role.length],
    }));
  const customers = people(customerNames, 'client', ['客户']);
  const team = people(teammateNames, 'partner', ['业务员', '业务经理', '个体合伙人', '企业合伙人']);
  const orders = Array.from({ length: 100 }, (_, i) => {
    const index = (i * 17 + 3) % customers.length;
    const client = customers[index];
    const age = Math.floor((((i * 7) % 101) / 101) * (9 + index * 6));
    const count = 1 + (i % 3);
    const item = products[i % products.length];
    return {
      id: 'LY' + day.replace(/-/g, '') + String(1068 - i),
      day: since(age),
      client: client.id,
      name: client.name,
      title: item.title,
      count,
      amount: item.amount * count,
      commission: item.commission * count,
    };
  });
  return { customers, team, orders };
}

// Only the three explicit preview operations are stored, separately from the account,
// channel and order stores. Viewing, switching, saving or opening a code writes nothing.
export function createPromotion(storage, member, clock = Date.now) {
  const key = 'liyun:promo-preview-v1:' + member;
  const today = () => stamp(clock());
  function load() {
    const saved = storage.getStorageSync(key) || {};
    const state = {};
    for (const kind of ['customer', 'referral', 'purchase']) {
      const value = saved[kind];
      if (
        typeof value === 'string' &&
        /^\d{4}-\d{2}-\d{2}$/.test(value) &&
        Number.isFinite(dayStart(value))
      ) {
        state[kind] = value;
      }
    }
    if (!state.customer) delete state.purchase;
    return state;
  }
  function read() {
    const day = today();
    const flow = load();
    const { customers, team, orders } = seed(day);
    for (const kind of CODE_TYPES) {
      if (!flow[kind.id]) continue;
      const client = kind.id === 'customer';
      const record = {
        id: client ? visitorId : 'new-partner',
        joined: flow[kind.id],
        name: kind.visitor,
        phone: kind.phone,
        role: client ? '客户' : '新成员',
        recent: true,
      };
      (client ? customers : team).unshift(record);
    }
    if (flow.purchase) {
      orders.unshift({
        ...SAMPLE_ORDER,
        count: 1,
        day: flow.purchase,
        name: CODE_TYPES[0].visitor,
        client: visitorId,
        id: 'LY' + flow.purchase.replace(/-/g, '') + '1108',
        recent: true,
      });
    }
    orders.sort((a, b) => b.day.localeCompare(a.day));
    for (const client of customers) {
      const items = orders.filter((order) => order.client === client.id);
      client.orders = items.length;
      client.sales = items.reduce((sum, item) => sum + item.amount, 0);
    }
    return { day, customers, team, orders, flow };
  }
  function confirm(type) {
    if (type === 'company') return;
    if (!['customer', 'referral'].includes(type)) throw new Error('未知的推广码');
    const state = load();
    if (!state[type]) storage.setStorageSync(key, { ...state, [type]: today() });
  }
  function placeOrder() {
    const state = load();
    if (!state.customer) throw new Error('请先确认绑定');
    if (!state.purchase) storage.setStorageSync(key, { ...state, purchase: today() });
  }
  function reset(type) {
    if (!['customer', 'referral'].includes(type)) return;
    const state = load();
    delete state[type];
    if (type === 'customer') delete state.purchase;
    if (Object.keys(state).length) storage.setStorageSync(key, state);
    else storage.removeStorageSync(key);
  }
  return { read, confirm, placeOrder, reset };
}

export function summarize({ day, orders }) {
  const trend = Array.from({ length: 6 }, (_, i) => {
    const start = new Date(day.slice(0, 7) + '-01T00:00:00Z');
    start.setUTCMonth(start.getUTCMonth() - 5 + i);
    return { month: start.toISOString().slice(0, 7), amount: 0 };
  });
  let sales = 0;
  let commission = 0;
  for (const order of orders) {
    const bucket = trend.find((item) => order.day.startsWith(item.month));
    if (bucket) bucket.amount += order.amount;
    sales += order.amount;
    commission += order.commission;
  }
  return { sales, commission, orders: orders.length, monthSales: trend[5].amount, trend };
}

export function matchPeople(list, text) {
  const query = text.trim();
  return list.filter(
    (person) => person.name.includes(query) || person.phone.slice(-4).includes(query),
  );
}

export const money = (cents) => (cents / 100).toFixed(2);
