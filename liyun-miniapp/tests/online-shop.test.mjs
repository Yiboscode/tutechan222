import test, { after, beforeEach } from 'node:test';
import assert from 'node:assert/strict';
import { readFileSync } from 'node:fs';
import { registerHooks } from 'node:module';
import { ref } from 'vue';
import { customerPage, onlinePage, shoppingEntry } from '../pages/mall-mode.js';
import { useDemoOrder } from '../pages/liyun-shared/demo-order.js';

// Run the actual page setup functions with in-memory navigation and API responses.
// Each import below creates a new page instance. No server or developer tools required.
const member = { id: 'member-1', role: 'user', city_id: 'c1', online: true };
const item = { id: 'p_tea', name: '莓茶', kind: 'goods', price_cents: 5200, stock: 5 };
const state = {};
const storage = new Map();
const calls = [];
const options = (url) => Object.fromEntries(new URL(url, 'https://example.test').searchParams);
const tick = () => new Promise((resolve) => setImmediate(resolve));
let serial = 0;
globalThis.uni = {
  setStorageSync: (key, value) => storage.set(key, value),
  getStorageSync: (key) => storage.get(key),
  navigateTo: ({ url }) => { state.to = url; },
  switchTab: ({ url }) => { state.switched = url; },
};
globalThis.__onlineTest = {
  onLoad: (callback) => { state.load = callback; },
  onHide: (callback) => { state.hide = callback; },
  onUnload: () => {},
  onShow: () => {},
  preview: () => !storage.has('liyun.work.endpoint.v1'),
  toast: (message) => { state.notice = message; },
  identity: async () => state.member,
  openPage: (url) => { state.to = url; },
  useWork: (_job, load) => {
    const me = ref(null);
    return {
      me, busy: ref(false), error: ref(''),
      refresh: async () => { await load(state.member); me.value = state.member; },
      run: (action) => (state.action = Promise.resolve(action(state.member))),
    };
  },
  request: async (url, body) => {
    calls.push({ url, body });
    if (state.checkout) return state.checkout(url, body);
    if (url.startsWith('/catalog/products/')) return state.fetchDetail();
    if (url.startsWith('/catalog/products?')) return { items: [item], total: 1 };
    if (url.startsWith('/communities?')) return { items: [] };
    if (url === '/addresses') return { items: [{ id: 'addr', city_id: 'c1' }] };
    if (url === '/bootstrap') return { capabilities: {} };
    if (url === '/water') return { products: state.water, tickets: {}, progress: {} };
    if (url === '/cart') return { items: state.cart };
    if (url === '/cart/items') return { items: [{ ...item, quantity: body.quantity }] };
    if (url === '/orders/settlement?kind=goods') return { quote_hash: 'estimate' };
    throw new Error('Unexpected request ' + url);
  },
};
const hook = registerHooks({
  resolve(name, ctx, next) {
    const stub = (source) => ({ shortCircuit: true, url: 'data:text/javascript,' + encodeURIComponent(source) });
    if (name === '@dcloudio/uni-app')
      return stub('export const { onLoad, onShow, onHide, onUnload } = globalThis.__onlineTest');
    if (name === './work.js')
      return stub(`export const { preview, request, useWork, identity, openPage, toast } = globalThis.__onlineTest;
        export const configured = 'https://example.test/mall-api', path = encodeURIComponent,
          root = '/pages/liyun-work/', confirm = null, signOut = null, forgetSession = null, queueCounts = null,
          enter = null, listApplications = null, connect = null, canConnect = false, login = null;`);
    if (name === '@/mock/shop.js') return stub('export const shop = {}');
    if (name.endsWith('.vue')) return stub('export default {}');
    return next(name, ctx);
  },
  load(url, ctx, next) {
    if (!url.includes('.vue?instance=')) return next(url, ctx);
    const setup = readFileSync(new URL(url), 'utf8').split('<script setup>')[1].split('</script>')[0];
    const fields = url.includes('index.vue?') ? 'refresh, shop' :
      'refresh, tab, list, drawer, product, query, photos, reviews, photoFailed, itemPicture, showProduct, retryProduct, ' +
      'detailError, detailLoading, detailQuantity, remaining, add, quote, place, order, cart, more, close';
    return { shortCircuit: true, format: 'module', source: setup + '\nexport { ' + fields + ' }' };
  },
});
const { go, paths } = await import('../pages/liyun-shop/shop-ui.js');
async function page(name, args) {
  const view = await import('../pages/liyun-work/' + name + '.vue?instance=' + (++serial));
  state.load(args);
  await view.refresh();
  return view;
}
beforeEach(() => {
  storage.clear();
  storage.set('liyun.work.endpoint.v1', 'server');
  calls.length = 0;
  Object.assign(state, { member, cart: [], to: '', switched: '', fetchDetail: () => item, checkout: null, notice: '' });
});
after(() => {
  hook.deregister();
  delete globalThis.__onlineTest;
  delete globalThis.uni;
});

test('联网时旧订单、结算和订水入口丢弃演示订单号、地址及金额', () => {
  const old = { id: 'DEMO-1', review: 1, logistics: 1, address: 'demo', amount: '0.01', payment: 'alipay' };
  for (const [path, tab] of [[paths.detail, 'orders'], [paths.orders, 'orders'],
    [paths.checkout, 'cart'], [paths.water, 'water']]) {
    state.to = '';
    go(path, old);
    assert.equal(state.to, onlinePage(tab));
  }
  assert.equal(calls.length, 0);
});

test('演示订单只在离线模式可用，弹窗期间切到联网模式会阻止后续模拟操作', () => {
  storage.clear();
  const { online, inDemo } = useDemoOrder();
  assert.equal(online.value, false);
  assert.equal(inDemo(), true);
  go(paths.detail, { id: 'DEMO-1' });
  assert.equal(state.to, paths.detail + '?id=DEMO-1');
  storage.set('liyun.work.endpoint.v1', 'server');
  assert.equal(inDemo(), false);
  assert.equal(online.value, true);
  assert.equal(useDemoOrder().online.value, true);
  assert.equal(calls.length, 0);
});

test('两种模式下五栏使用 switchTab，原水源和全部商品页可独立打开并返回', () => {
  for (const connected of [true, false]) {
    if (!connected) storage.clear();
    state.to = '';
    for (const path of [paths.home, paths.waterShop, paths.market, paths.member, paths.profile]) {
      go(path);
      assert.equal(state.switched, path);
      assert.equal(state.to, '');
    }
    go(paths.source);
    assert.equal(state.to, paths.source);
    const filters = { query: '莓茶 + 蜂蜜', category: '特产' };
    go(paths.catalog, filters);
    assert.ok(state.to.startsWith(paths.catalog + '?'));
    assert.deepEqual(options(state.to), filters);
    assert.equal(state.switched, paths.profile);
  }
});

test('联网搜索与水票保留本页入口，只有明确的后端商品编号能打开详情', () => {
  go(paths.search, { query: '莓茶 + 蜂蜜' });
  assert.equal(state.to, paths.search + '?query=' + encodeURIComponent('莓茶 + 蜂蜜'));
  go(paths.tickets);
  assert.equal(state.to, paths.tickets);
  assert.equal(options(onlinePage('ticket')).tab, 'ticket');
  go(paths.product, { id: 'p_tea', spec: 'A' });
  assert.deepEqual(options(state.to), { go: 'customer', tab: 'goods' });
  assert.deepEqual(shoppingEntry({ tab: 'goods', productId: '../invalid' }), { tab: 'goods' });
  assert.equal(shoppingEntry({ tab: 'goods', query: '茶'.repeat(101) }).query.length, 100);
});

test('搜索词和商品编号仅通过一次会员登录，随后恢复正确商品及搜索结果', async () => {
  const query = '莓茶 + 蜂蜜 & 100%';
  go(paths.product, { query, productId: item.id, id: 'sample' });
  const target = options(state.to);
  assert.deepEqual(target, { go: 'customer', tab: 'goods', query, productId: item.id });
  state.member = null;
  state.to = '';
  const hub = await page('index', { ...target, query: encodeURIComponent(query) });
  assert.equal(state.to, '');
  state.member = member;
  await hub.refresh();
  assert.equal(state.to, customerPage(target));
  const view = await page('customer', options(state.to));
  assert.equal(view.query.value, query);
  assert.ok(calls.some(({ url }) => url.startsWith('/catalog/products?') && options(url).q === query));
  assert.equal(view.product.value.id, item.id);
  hub.shop();
  assert.equal(state.to, customerPage());
});

test('真实详情显示接口图片及评价，图片无法加载时不替换为本地样图，加购不提交价格', async () => {
  state.fetchDetail = () => ({ ...item, images: [{ url: '/mall-api/media/m_tea' }, { url: 'https://example.test/other' }],
    reviews: [{ rating: 5, content: '回甘' }] });
  const view = await page('customer', { tab: 'goods' });
  view.showProduct(item);
  await tick();
  assert.deepEqual(view.photos.value, ['https://example.test/mall-api/media/m_tea']);
  assert.equal(view.reviews.value[0].content, '回甘');
  view.photoFailed({ currentTarget: { dataset: { url: view.photos.value[0] } } });
  assert.deepEqual(view.photos.value, []);
  assert.equal(view.itemPicture(item), '');
  view.add(view.product.value, 2);
  await state.action;
  assert.deepEqual(calls.at(-1), { url: '/cart/items', body: { product_id: item.id, quantity: 2 } });
  assert.equal(view.remaining.value, 3);
});

test('商品下架或错配后可重试，缺图缺评价时数据为空，库存为零不可加购', async () => {
  state.fetchDetail = () => { throw Object.assign(new Error('missing'), { status: 404 }); };
  const view = await page('customer', { tab: 'goods', productId: item.id });
  assert.match(view.detailError.value, /下架/);
  state.fetchDetail = () => ({ ...item, id: 'p_wrong' });
  view.retryProduct();
  await tick();
  assert.equal(view.product.value, null);
  assert.match(view.detailError.value, /异常/);
  state.fetchDetail = () => ({ ...item, stock: 0 });
  view.retryProduct();
  await tick();
  assert.deepEqual(view.photos.value, []);
  assert.deepEqual(view.reviews.value, []);
  assert.equal(view.remaining.value, 0);
  assert.equal(view.detailError.value, '');
});

test('切换账号后旧请求不能重新弹出商品详情，清除之前的关键词', async () => {
  const delayed = Promise.withResolvers();
  state.fetchDetail = () => delayed.promise;
  const view = await page('customer', { tab: 'goods', query: '莓茶', productId: item.id });
  assert.equal(view.detailLoading.value, true);
  state.member = { ...member, id: 'member-2' };
  await view.refresh();
  delayed.resolve(item);
  await tick();
  assert.equal(view.product.value, null);
  assert.equal(view.drawer.value, '');
  assert.equal(view.query.value, '');
});

test('购物车结算使用服务端购物车数量，不携带离线草稿或商品详情参数', async () => {
  state.cart = [{ ...item, quantity: 3 }];
  go(paths.checkout, { id: 'local-draft', productId: item.id, query: '莓茶' });
  assert.deepEqual(options(state.to), { go: 'customer', tab: 'cart' });
  const view = await page('customer', options(state.to));
  view.quote();
  await state.action;
  assert.equal(view.drawer.value, 'quote');
  assert.equal(calls.at(-1).body.from_cart, true);
  assert.deepEqual(calls.at(-1).body.items, [{ product_id: item.id, quantity: 3 }]);
});

const pending = { id: 'o_1', user_id: member.id, total_cents: 1234, status: 'pending_payment' };
async function checkout({ orders = [pending], readOrders, readCart, readMethods, submit } = {}) {
  state.cart = [{ ...item, quantity: 2 }];
  const view = await page('customer', { tab: 'cart' });
  view.quote();
  await state.action;
  assert.equal(view.drawer.value, 'quote');
  calls.length = 0;
  state.checkout = (url, body) => {
    if (url === '/orders') return submit ? submit(body) : { orders };
    if (url.startsWith('/orders?')) return readOrders ? readOrders() : { items: orders, total: orders.length };
    if (url === '/cart') return readCart ? readCart() : { items: [] };
    if (url === '/work/inbox') return [];
    if (url === '/payments/methods?orderId=o_1') return readMethods ? readMethods() : { methods: [] };
    throw new Error('Unexpected request ' + url);
  };
  return view;
}
const unavailable = () => { throw new Error('读取失败'); };

test('支付方式加载失败时保留已创建订单，提示在订单列表重试付款', async () => {
  const view = await checkout({ readMethods: unavailable, readOrders: unavailable });
  view.place();
  await state.action;
  assert.equal(view.drawer.value, '');
  assert.equal(view.tab.value, 'orders');
  assert.deepEqual(view.list.value, [pending]);
  assert.match(state.notice, /订单已创建.*重试付款/);
  assert.deepEqual(calls.filter(({ body }) => body).map(({ url }) => url), ['/orders']);
});

test('收银台登录失效仍由会话处理，不吞掉鉴权错误', async () => {
  const view = await checkout({ readMethods: () => { throw Object.assign(new Error('登录失效'), { status: 401 }); } });
  view.place();
  await assert.rejects(state.action, /登录失效/);
  assert.equal(view.drawer.value, '');
  assert.equal(state.notice, '');
});

test('提交成功即按后端金额打开收银台，不等待订单列表和购物车返回，不自动付款', async () => {
  const list = Promise.withResolvers();
  const cart = Promise.withResolvers();
  const view = await checkout({ readOrders: () => list.promise, readCart: () => cart.promise });
  view.place();
  await tick();
  assert.equal(view.drawer.value, 'pay');
  assert.deepEqual(view.order.value, pending);
  list.resolve({ items: [pending, { ...pending, id: 'earlier' }], total: 2 });
  cart.resolve({ items: [{ id: 'added-later' }] });
  await state.action;
  assert.equal(view.list.value.length, 2);
  assert.equal(view.cart.value.items[0].id, 'added-later');
  assert.equal(state.notice, '');
  assert.deepEqual(calls.filter(({ body }) => body).map(({ url }) => url), ['/orders']);
});

for (const [source, options] of [
  ['订单列表', { readOrders: unavailable }],
  ['购物车', { readCart: unavailable }],
  ['订单列表及购物车', { readOrders: unavailable, readCart: unavailable }],
]) {
  test(source + '刷新失败仍可付款，已结算购物车不重复提交', async () => {
    const view = await checkout(options);
    view.place();
    await state.action;
    assert.equal(view.tab.value, 'orders');
    assert.deepEqual(view.list.value, [pending]);
    assert.equal(view.drawer.value, 'pay');
    assert.deepEqual(view.order.value, pending);
    assert.deepEqual(view.cart.value.items, []);
    assert.match(state.notice, /订单已创建/);
    view.place();
    await state.action;
    assert.equal(calls.filter(({ url }) => url === '/orders').length, 1);
  });
}

test('多商家拆单在刷新失败后仍展示所有后端订单，不擅自选择其中一笔付款', async () => {
  const orders = [pending, { ...pending, id: 'o_2', total_cents: 789 }];
  const view = await checkout({ orders, readOrders: unavailable, readCart: unavailable });
  view.place();
  await state.action;
  assert.equal(view.tab.value, 'orders');
  assert.deepEqual(view.list.value, orders);
  assert.equal(view.more.value, false);
  assert.equal(view.drawer.value, '');
  assert.match(state.notice, /分别支付/);
  assert.ok(!calls.some(({ url }) => url.includes('payment')));
});

test('幂等重试拿到非待付款订单时保持后端状态，不再次打开收银台', async () => {
  const orders = [{ ...pending, status: 'cancelled' }];
  const view = await checkout({ orders, readOrders: unavailable });
  view.place();
  await state.action;
  assert.deepEqual(view.list.value, orders);
  assert.equal(view.drawer.value, '');
  assert.ok(!calls.some(({ url }) => url.includes('payment')));
});

test('下单请求超时不进入付款，重试保留相同的服务端报价与幂等键', async () => {
  let attempts = 0;
  const view = await checkout({ submit: () => {
    if (!attempts++) throw new Error('下单请求超时');
    return { orders: [pending] };
  } });
  view.place();
  await assert.rejects(state.action, /下单请求超时/);
  assert.equal(view.drawer.value, 'quote');
  assert.equal(view.tab.value, 'cart');
  assert.equal(view.cart.value.items.length, 1);
  assert.deepEqual(calls.map(({ url }) => url), ['/orders']);
  view.place();
  await state.action;
  const submissions = calls.filter(({ url }) => url === '/orders');
  assert.equal(submissions.length, 2);
  assert.ok(submissions[0].body.idempotency_key);
  assert.equal(submissions[0].body.quote_hash, 'estimate');
  assert.deepEqual(submissions[0].body, submissions[1].body);
  assert.equal(view.drawer.value, 'pay');
});

test('订水仅将当前可供的目标水品置顶，不改变普通订水、水票或其他会员看到的顺序', async () => {
  state.water = ['p_a', 'p_b', 'p_c'].map((id) => ({ id, kind: 'water' }));
  go(paths.water, { productId: 'p_c' });
  const hub = await page('index', options(state.to));
  assert.equal(state.to, customerPage({ tab: 'water', productId: 'p_c' }));
  const selected = await page('customer', options(state.to));
  assert.deepEqual(selected.list.value.map((r) => r.id), ['p_c', 'p_a', 'p_b']);
  state.member = { ...member, id: 'member-2' };
  await selected.refresh();
  assert.deepEqual(selected.list.value.map((r) => r.id), ['p_a', 'p_b', 'p_c']);
  for (const route of [{ tab: 'water' }, { tab: 'water', productId: 'unavailable' }, { tab: 'ticket' }]) {
    const regular = await page('customer', route);
    assert.deepEqual(regular.list.value.map((r) => r.id), ['p_a', 'p_b', 'p_c']);
  }
});

test('离线原型保留原商品页与本机规格，工作台不访问真实详情', async () => {
  storage.clear();
  state.member = { ...member, online: false };
  go(paths.product, { id: 'berry-tea', spec: 'A' });
  assert.equal(state.to, paths.product + '?id=berry-tea&spec=A');
  const view = await page('customer', { tab: 'goods', query: '莓茶', productId: item.id });
  view.showProduct(item);
  assert.equal(view.drawer.value, '');
  assert.equal(calls.some(({ url }) => url.startsWith('/catalog/products/')), false);
});
