import assert from 'node:assert/strict';
import test from 'node:test';
import {
  catalogImage, catalogKind, catalogResults, loadCatalog, storefrontProducts,
} from '../pages/liyun-shop/live-catalog.js';
import { products } from '../mock/catalog.js';

const tea = {
  id: 'tea_1', name: '莓茶', city_id: 'c_1', kind: 'goods',
  stock: 7, price_cents: 6801, sales_count: 24, created_at: 100,
  images: [{ url: '/mall-api/media/m_1' }],
};
const honey = {
  ...tea, id: 'honey', name: '蜂蜜', stock: 0, price_cents: 12800, sales_count: 312, created_at: 20,
};
const water = {
  ...tea, id: 'water-2', name: '15L 桶装水', kind: 'water', price_cents: 1600, sales_count: 3, created_at: 203,
};
const filters = { min: '', max: '', type: '' };

test('离线订水商城可区分桶装和瓶装，臻品商城只展示特产，全部商品保留水卡', () => {
  const barrels = storefrontProducts(products, 'water', '桶装水');
  const bottles = storefrontProducts(products, 'water', '瓶装水');
  const goods = storefrontProducts(products, 'goods');
  assert.ok(barrels.length && barrels.every((item) => item.category === '桶装水'));
  assert.ok(bottles.length && bottles.every((item) => item.category === '瓶装水'));
  assert.ok(goods.length && goods.every((item) => item.category === '特产'));
  assert.equal(storefrontProducts(products, 'water').length, barrels.length + bottles.length);
  assert.equal(storefrontProducts(products, ''), products);
  assert.ok(products.some((item) => item.kind === 'water_card'));
});

test('订水商城合并本地配送和公开瓶装商品，访客只请求公开瓶装商品', async () => {
  const bottle = { ...tea, id: 'bottled', name: '山泉水 520ml', category: '瓶装水' };
  const calls = [];
  const request = async (url, body, method, anonymous) => {
    calls.push(url);
    if (url === '/water') return { products: [water] };
    assert.equal(anonymous, true);
    const args = new URL(url, 'https://example.test').searchParams;
    assert.equal(args.get('category'), '瓶装水');
    return { total: 1, items: [bottle] };
  };
  const guest = await loadCatalog(request, { kind: 'goods', goodsCategory: '瓶装水' });
  assert.deepEqual(guest.items, [bottle]);
  assert.equal(calls.includes('/water'), false);
  const signedIn = await loadCatalog(request, { cityId: 'c_1', goodsCategory: '瓶装水' });
  assert.deepEqual(storefrontProducts(signedIn.items, 'water'), [water, bottle]);
  assert.deepEqual(storefrontProducts([...signedIn.items, tea], 'goods'), [tea]);
  assert.equal(bottle.kind, 'goods');
});

test('匿名浏览仅请求公开特产，关键词、城市和页码均传给服务端', async () => {
  const word = '莓茶 & 50%_#';
  const data = await loadCatalog(async (url, body, method, anonymous) => {
    assert.equal(url, '/catalog/products?city_id=c_1&q=' + encodeURIComponent(word) + '&page=1&page_size=1');
    assert.deepEqual([body, method, anonymous], [undefined, 'GET', true]);
    return { total: 2, items: [tea] };
  }, { kind: 'goods', cityId: 'c_1', size: 1, query: ' ' + word + ' ' });
  assert.deepEqual(data, { total: 2, items: [tea], more: true });
});

test('全部商品首屏合并所在城市送水和特产，翻页不重复订水请求或商品', async () => {
  const calls = [];
  const request = async (url) => {
    calls.push(url);
    if (url === '/water') return { products: [water], orders: [{ id: 'not-a-product' }] };
    return { total: 2, items: url.includes('page=1&') ? [tea] : [honey] };
  };
  const first = await loadCatalog(request, { cityId: 'c_1', size: 1 });
  const last = await loadCatalog(request, { cityId: 'c_1', size: 1, page: 2 });
  assert.deepEqual(first.items, [water, tea]);
  assert.equal(first.more, true);
  assert.deepEqual(last.items, [honey]);
  assert.equal(last.more, false);
  assert.equal(calls.length, 3);
  assert.equal(calls.filter((url) => url === '/water').length, 1);
});

test('水类搜索本地匹配实际商品，不包含账户水票或订单', async () => {
  const request = async (...args) => {
    assert.deepEqual(args, ['/water']);
    return { products: [water], orders: [{}], tickets: { total: 20 } };
  };
  const data = await loadCatalog(request, { kind: 'water', query: '15l' });
  assert.deepEqual(data, { items: [water], total: 1, more: false });
  const none = await loadCatalog(request, { kind: 'water', query: '无匹配' });
  assert.deepEqual(none, { items: [], total: 0, more: false });
});

test('请求失败原样上报，重试空列表不会生成模拟商品', async () => {
  const problem = Object.assign(new Error('请先登录'), { status: 401 });
  await assert.rejects(loadCatalog(async () => { throw problem; }, { kind: 'water' }),
    (error) => error === problem);
  const empty = await loadCatalog(async () => ({ items: [], total: 0 }), { kind: 'goods' });
  assert.deepEqual(empty, { items: [], total: 0, more: false });
});

test('缺失价格、非法库存、跨城市或错误类别不作为真实商品展示', async () => {
  for (const patch of [{ price_cents: null }, { price_cents: -1 }, { stock: '2' },
    { stock: -1 }, { city_id: 'c_2' }, { id: '' }, { kind: 'water' }]) {
    const request = async () => ({ items: [{ ...tea, ...patch }], total: 1 });
    await assert.rejects(loadCatalog(request, { kind: 'goods', cityId: 'c_1' }), /商品数据/);
  }
  await assert.rejects(loadCatalog(async () => ({ total: 3, items: [] }), { kind: 'goods' }), /商品列表/);
});

test('非法分页、类别或超长搜索在发送前被拒绝', async () => {
  for (const params of [{ page: 0 }, { page: 100001 }, { size: 0 }, { size: 101 },
    { kind: 'ticket' }, { query: '茶'.repeat(101) }]) {
    await assert.rejects(loadCatalog(() => assert.fail('未通过校验'), params), /参数|关键词/);
  }
});

test('排序、精确到分的价格区间和库存筛选不会改写原数组', () => {
  const rows = Object.freeze([tea, water, honey]);
  assert.deepEqual(catalogResults(rows, 'featured', filters), [tea, water, honey]);
  assert.deepEqual(catalogResults(rows, 'sales', filters), [honey, tea, water]);
  assert.deepEqual(catalogResults(rows, 'newest', filters), [water, tea, honey]);
  assert.deepEqual(catalogResults(rows, 'price-asc', filters), [water, tea, honey]);
  assert.deepEqual(catalogResults(rows, 'price-desc', filters), [honey, tea, water]);
  assert.deepEqual(catalogResults(rows, 'featured', { ...filters, type: 'sold-out' }), [honey]);
  const interval = { min: '68.01', max: '128', type: 'available' };
  assert.deepEqual(catalogResults(rows, 'sales', interval), [tea]);
  assert.deepEqual(catalogResults(rows, 'sales', { ...interval, max: '68' }), []);
});

test('只显示实际后台媒体，缺图时保持空白让卡片显示分类占位', () => {
  assert.equal(catalogImage(tea), '/mall-api/media/m_1');
  assert.equal(catalogImage(tea, 'https://example.invalid/mall-api'), 'https://example.invalid/mall-api/media/m_1');
  assert.equal(catalogImage({ images: [] }), '');
  assert.equal(catalogImage({ images: [{ url: 'https://example.invalid/picture.jpg' }] }), '');
  assert.equal(catalogImage({ images: [{ url: '/mall-api/media/../foo' }] }), '');
});

test('分类入口映射到饮水、特产或全部商品', () => {
  assert.equal(catalogKind('桶装水'), 'water');
  assert.equal(catalogKind('瓶装水'), 'water');
  assert.equal(catalogKind('特产'), 'goods');
  assert.equal(catalogKind('全部商品'), '');
});
