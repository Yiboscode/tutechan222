import test, { after, beforeEach } from 'node:test';
import assert from 'node:assert/strict';
import { readFileSync } from 'node:fs';
import { registerHooks } from 'node:module';
import { ref } from 'vue';
import { customerPage, onlinePage, shoppingEntry } from '../pages/mall-mode.js';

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
      return stub(`export const { preview, request, useWork, identity, openPage } = globalThis.__onlineTest;
        export const configured = 'https://example.test/mall-api', path = encodeURIComponent, toast = () => {},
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
      'detailError, detailLoading, detailQuantity, remaining, add, quote, close';
    return { shortCircuit: true, format: 'module', source: setup + '\nexport { ' + fields + ' }' };
  },
});
const { go, paths, CATALOG_KEY } = await import('../pages/liyun-shop/shop-ui.js');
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
  Object.assign(state, { member, cart: [], to: '', switched: '', fetchDetail: () => item });
});
after(() => {
  hook.deregister();
  delete globalThis.__onlineTest;
  delete globalThis.uni;
});

test('联网分类、搜索与水票保留本页入口，只有明确的后端商品编号能打开详情', () => {
  go(paths.catalog, { query: '莓茶' });
  assert.equal(state.switched, paths.catalog);
  assert.equal(storage.get(CATALOG_KEY).query, '莓茶');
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
