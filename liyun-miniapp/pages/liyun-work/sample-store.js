// H5 review uses only sample records, with no API, token or external payment fallback.
import { products } from '../../mock/catalog.js';
import { waterCities, waterCommunities, waterProducts } from '../../mock/waterFixtures.js';

const storageKey = 'liyun.ui.review.v1';
const city = waterCities[0].id;
const clock = () => Math.floor(Date.now() / 1000);
const area = waterCommunities
  .filter((a) => a.cityId === city)
  .slice(0, 3)
  .map((a) => ({ ...a, city_id: city }));
const water = waterProducts.map((o) => ({
  id: o.id,
  kind: 'water',
  name: o.name.replace('（模拟）', '') + ' ' + o.volume,
  merchant_name: '永定社区店',
  merchant_id: 'water',
  price_cents: o.priceCents,
  stock: o.stock,
}));
const goods = products
  .filter((x) => x.category === '特产')
  .map((o, i) => ({
    id: o.id,
    kind: 'goods',
    name: o.name,
    price_cents: o.price,
    stock: o.stock,
    photo: o.image,
    merchant_name: i % 2 ? '澧沄臻品商城' : '湘西好物',
    merchant_id: 'shop' + (i % 2),
  }))
  .sort((a, b) => Number(b.id === 'berry-tea') - Number(a.id === 'berry-tea'));
const line = (product, quantity = 1) => ({ ...product, quantity, product_id: product.id });
const total = (items) => items.reduce((s, p) => s + p.quantity * p.price_cents, 0);
function initial() {
  const addresses = [
    {
      id: 'ly-a1',
      city_id: city,
      detail: '永定社区 · 云栖苑 2 栋 1208',
      name: '林女士',
      phone: '138****0026',
      is_default: true,
    },
    {
      id: 'ly-a2',
      city_id: city,
      detail: '武陵源社区 · 山水花园 5 栋 301',
      name: '周先生',
      phone: '139****0119',
    },
  ];
  const staff = [
    {
      id: 'employee',
      username: 'chenyue',
      name: '陈悦',
      department: '运营部',
      role: 'user',
      duties: ['employee'],
      city_id: city,
    },
    {
      id: 'manager',
      username: 'zhouning',
      name: '周宁',
      department: '运营部',
      role: 'user',
      duties: ['manager'],
      city_id: city,
    },
  ];
  const orders = [
    'pending_payment',
    'paid',
    'shipped',
    'delivered',
    'completed',
    'paid',
    'shipped',
    'paid',
    'cancelled',
    'refunded',
  ].map((status, i) => {
    const kind = [
      'goods',
      'water',
      'goods',
      'water',
      'goods',
      'goods',
      'water',
      'ticket',
      'goods',
      'goods',
    ][i];
    const item = line(kind === 'goods' ? goods[i % goods.length] : water[0], (i % 3) + 1);
    return {
      kind,
      status,
      id: 'o' + i,
      number: 'LY20261216010' + i,
      user_id: 'employee',
      created_at: clock() - 3600 * (i + 1),
      items: [item],
      total_cents: total([item]),
      address: addresses[0],
      store_id: 'store-yong',
      ...(status === 'shipped'
        ? kind === 'water'
          ? { carrier_code: 'community' }
          : { carrier_code: 'sf', tracking_no: 'SF0000012625' }
        : {}),
      ...(status === 'delivered'
        ? { receipt: '林女士 · 本人签收', signed_at: Date.now() - 3600000, returned_buckets: 2 }
        : {}),
    };
  });
  return {
    v: 1,
    staff,
    budgets: [],
    addresses,
    orders,
    cart: [line(goods[0]), line(goods.find((p) => p.merchant_id !== goods[0].merchant_id))],
    gifts: 1,
    tickets: 8,
    serial: 100,
  };
}
function quote(body, kind) {
  const groups = [];
  for (const entry of body.items || [body]) {
    const o = (kind === 'goods' ? goods : water).find((p) => p.id === entry.product_id);
    if (!o || entry.quantity < 1 || entry.quantity > o.stock) throw Error('请核对商品和库存');
    let group = groups.find((g) => g.merchant_id === o.merchant_id);
    if (!group) {
      group = { merchant_id: o.merchant_id, items: [] };
      groups.push(group);
    }
    group.items.push(line(o, entry.quantity));
  }
  const all = groups.flatMap((g) => g.items);
  return {
    groups,
    quantity: all.reduce((sum, x) => sum + x.quantity, 0),
    total_cents: total(all),
    quote_hash: 'sample',
  };
}

export function simulate(db, user, url, body, method = body === undefined ? 'GET' : 'POST') {
  const [path, qs = ''] = url.split('?');
  const params = Object.fromEntries(
    qs
      .split('&')
      .filter(Boolean)
      .map((pair) => pair.split('=').map(decodeURIComponent)),
  );
  const id = () => String(++db.serial);
  function list(items) {
    const start = (+(params.page || 1) - 1) * +(params.page_size || 20);
    return { items: items.slice(start, start + +(params.page_size || 20)), total: items.length };
  }
  const required = (o, message = '未找到模拟记录') => {
    if (!o) throw Error(message);
    return o;
  };
  if (path === '/cities') return { items: waterCities };
  if (path === '/communities') return { items: area };
  if (path === '/admin/users') {
    if (db.staff.some((x) => x.username === body.username))
      throw Error('账号已存在，请更换登录账号');
    db.staff.push({ ...body, id: id(), department: '', duties: [] });
    return { temporary_password: '模拟账号 · 无需密码' };
  }
  if (path === '/work/staff')
    return required(
      db.staff.find((x) => [x.username, x.id, x.name].includes(params.username)),
      '未找到账号，可试试 chenyue 或新增员工',
    );
  if (path.startsWith('/work/staff/'))
    return Object.assign(required(db.staff.find((x) => x.id === path.split('/')[3])), body);
  if (path === '/work/budget') {
    const keys = body || params;
    const same = (x) => ['department', 'period', 'city_id'].every((k) => x[k] === keys[k]);
    let budget = db.budgets.find(same);
    if (!budget) {
      const first =
        keys.department === '运营部' &&
        keys.period === new Date(Date.now() + 28800000).toISOString().slice(0, 7);
      budget = {
        ...keys,
        configured: first,
        limit_cents: first ? 5000000 : 0,
        held_cents: first ? 52000 : 0,
        used_cents: first ? 265000 : 0,
      };
      db.budgets.push(budget);
    }
    if (body) {
      if (body.limit_cents < budget.held_cents + budget.used_cents)
        throw Error('预算不能低于已用和占用金额之和');
      budget.limit_cents = body.limit_cents;
      budget.configured = true;
    }
    return budget;
  }
  if (path === '/marketing/me')
    return {
      tier: 3,
      tier_name: '城市代理',
      referral_code: 'LY6208',
      valid_recruits: 18,
      permissions: ['self', 'team', 'city', 'report'].map((k) => 'marketing.' + k),
    };
  if (path === '/marketing/team')
    return {
      items: ['杨琳', '方薇', '郭浩', '张帆', '沈冰', '孙悦'].map((name, i) => ({
        name,
        id: i,
        tier: (i % 3) + 1,
        active: i !== 5,
      })),
    };
  if (path === '/marketing/performance')
    return {
      completed_sales_cents: 4392000,
      buyer_count: 166,
      completed_order_count: 285,
      month_order_count: 48,
    };
  if (path === '/marketing/report') return { completed_order_count: 1093, revenue_cents: 17563500 };
  if (path === '/store/orders' || path === '/merchant/orders')
    return list(
      db.orders.filter(
        (r) =>
          r.status === params.status &&
          (path === '/store/orders' ? ['water', 'gift'] : ['goods', 'ticket']).includes(r.kind),
      ),
    );
  if (/^\/(store|merchant)\/orders\//.test(path)) {
    const o = required(db.orders.find((r) => r.id === path.split('/')[3] && r.status === 'paid'));
    Object.assign(o, { status: 'shipped', carrier_code: 'community', ...body });
    return o;
  }
  if (path === '/addresses') {
    if (!body) return { items: db.addresses };
    const a = { ...body, id: id() };
    db.addresses.unshift(a);
    return a;
  }
  if (path === '/bootstrap') return { capabilities: { sandbox: true } };
  if (path === '/catalog/products')
    return list(goods.filter((p) => p.name.includes(params.q || '')));
  if (path === '/water')
    return {
      products: water,
      tickets: {
        total: db.tickets,
        stores: [{ store_id: 's', store_name: '永定社区店', remaining: db.tickets }],
        redemptions: [
          { batch_id: 'bt', store_name: '永定社区店', created_at: clock() - 86400, quantity: 2 },
        ],
      },
      progress: { available_gifts: db.gifts },
    };
  if (path === '/water/tickets/holder-code')
    return {
      scene: 'LY' + String(Date.now()).slice(-8),
      ttl_seconds: 120,
      note: '模拟核销码，仅用于查看票面，不会扣减水票。',
    };
  if (path === '/cart' || path.startsWith('/cart/items')) {
    if (path === '/cart/items') {
      const old = db.cart.find((x) => x.id === body.product_id);
      const product = required(goods.find((x) => x.id === body.product_id));
      if ((old?.quantity || 0) + body.quantity > product.stock) throw Error('购买数量超过库存');
      if (old) old.quantity += body.quantity;
      else db.cart.push(line(product, body.quantity));
    } else if (path !== '/cart') {
      const item = required(db.cart.find((x) => x.id === path.split('/')[3]));
      if (method === 'DELETE') db.cart = db.cart.filter((x) => x !== item);
      else item.quantity = body.quantity;
    }
    return { items: db.cart, total_cents: total(db.cart) };
  }
  if (path === '/payments/methods') {
    const methods = [];
    // #ifndef MP-WEIXIN
    methods.push({ id: 'alipay', mode: 'simulated' });
    // #endif
    return { methods, simulation: true };
  }
  if (path === '/orders/settlement') return quote(body, params.kind);
  if (path === '/orders' && !body) return list(db.orders.filter((x) => x.user_id === user.id));
  if (['/orders', '/water/orders', '/water/tickets', '/water/redeem'].includes(path)) {
    const kind = {
      '/orders': 'goods',
      '/water/orders': 'water',
      '/water/tickets': 'ticket',
      '/water/redeem': 'gift',
    }[path];
    if (kind === 'gift') {
      if (!db.gifts) throw Error('暂无可兑换的赠水');
      db.gifts--;
    }
    const groups =
      kind === 'gift'
        ? [{ items: [line({ ...water[0], price_cents: 0 })] }]
        : quote(body, kind).groups;
    const orders = groups.map((g) => {
      const key = id();
      return {
        id: key,
        number: 'LY' + Date.now() + key,
        kind,
        user_id: user.id,
        store_id: 'store-yong',
        created_at: clock(),
        items: g.items,
        address: db.addresses.find((a) => a.id === body.address_id),
        status: kind === 'gift' ? 'paid' : 'pending_payment',
        total_cents: total(g.items),
      };
    });
    if (kind === 'goods' && body.from_cart) {
      const quantities = new Map();
      for (const item of body.items) {
        quantities.set(item.product_id, (quantities.get(item.product_id) || 0) + item.quantity);
      }
      for (const [id, count] of quantities) {
        if ((db.cart.find((row) => row.id === id)?.quantity || 0) < count)
          throw Object.assign(new Error('购物车已变更，请重新结算'), { code: 'CART_CHANGED' });
      }
      db.cart = db.cart.map((row) => ({ ...row, quantity: row.quantity - (quantities.get(row.id) || 0) }))
        .filter((row) => row.quantity > 0);
    }
    db.orders.unshift(...orders);
    return { orders };
  }
  if (path.startsWith('/orders/')) {
    const [, , key, action] = path.split('/');
    const order = required(db.orders.find((x) => x.id === key && x.user_id === user.id));
    if (action === 'tracking') {
      const community = order.carrier_code === 'community' || ['water', 'gift'].includes(order.kind);
      const events = [{ note: '订单已提交', created_at: order.created_at }];
      if (order.tracking_no || community) events.push({
        note: community ? '已安排社区配送' : '商家已填写发货信息',
        created_at: Math.min(clock(), order.created_at + 60),
      });
      if (order.signed_at || order.received_at) events.push({
        note: '已签收', created_at: order.received_at || Math.floor(order.signed_at / 1000),
      });
      return { source: 'sandbox/mock', simulated: true, status: order.status, events };
    }
    if (action === 'pay-sample' && order.status === 'pending_payment') {
      order.paid_at = clock();
      order.status = 'paid';
      order.payment_method_name = body.name;
      if (order.kind === 'ticket') db.tickets += order.items[0].quantity;
    } else if (action === 'cancel' && order.status === 'pending_payment')
      order.status = 'cancelled';
    else if (action === 'receive' && ['delivered', 'shipped'].includes(order.status)) {
      order.status = 'completed';
      order.received_at = clock();
    } else if (action === 'review' && order.status === 'completed') order.review = body;
    else throw Error('订单状态已变化，请刷新');
    return order;
  }
  throw Error('当前仅提供模拟操作');
}
export function sampleRequest(user, url, body, method) {
  const local = uni.getStorageSync(storageKey);
  const db = local?.v === 1 ? local : initial();
  const result = simulate(db, user, url, body, method);
  uni.setStorageSync(storageKey, db);
  return JSON.parse(JSON.stringify(result));
}
