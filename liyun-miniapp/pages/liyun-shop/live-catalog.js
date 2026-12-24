// The public catalog serves goods, while the private water endpoint is scoped to the buyer's city.
export const catalogKinds = [
  { key: '', label: '全部商品' },
  { key: 'water', label: '社区订水' },
  { key: 'goods', label: '土特产' },
];

export function catalogKind(category) {
  if (['water', '桶装水', '瓶装水', '饮水', '社区订水'].includes(category)) return 'water';
  return ['goods', '土特产', '特产'].includes(category) ? 'goods' : '';
}

// Bottles are ordinary shippable goods. Keep their purchase flow intact even in the water tab.
export function storefrontProducts(items, storefront, packaging = '') {
  if (!storefront) return items;
  return items.filter((item) => {
    const bottled = item.category === '瓶装水';
    if (storefront === 'goods') return item.kind === 'goods' && !bottled;
    if (!bottled && item.kind !== 'water') return false;
    return !packaging || packaging === (bottled ? '瓶装水' : '桶装水');
  });
}

export function catalogImage(item, configured = '') {
  const url = item.images?.[0]?.url;
  if (typeof url !== 'string' || !/^\/mall-api\/media\/[\w-]+$/.test(url)) return '';
  return configured.replace(/\/mall-api\/?$/, '') + url;
}

function checkItems(items, kind, city) {
  if (!Array.isArray(items) || items.some((row) =>
    !row || row.kind !== kind || (city && row.city_id !== city) ||
    typeof row.id !== 'string' || !/^[\w-]{1,96}$/.test(row.id) ||
    typeof row.name !== 'string' || !row.name.trim() ||
    !Number.isSafeInteger(row.price_cents) || row.price_cents < 0 ||
    !Number.isSafeInteger(row.stock) || row.stock < 0
  )) throw new Error('商品数据不完整，请刷新重试');
  return items;
}

export async function loadCatalog(request, {
  cityId = '', kind = '', query = '', page = 1, size = 20, goodsCategory = '',
} = {}) {
  if (!catalogKinds.some((item) => item.key === kind) ||
    !Number.isInteger(page) || page < 1 || page > 100000 ||
    !Number.isInteger(size) || size < 1 || size > 100) throw new Error('商品查询参数无效');
  const keyword = query.trim();
  if (Array.from(keyword).length > 100) throw new Error('关键词不能超过 100 个字');
  const url = '/catalog/products?city_id=' + encodeURIComponent(cityId) +
    '&q=' + encodeURIComponent(keyword) + '&page=' + page + '&page_size=' + size +
    (goodsCategory ? '&category=' + encodeURIComponent(goodsCategory) : '');
  // /water is unpaged. Fetch it once, with the first page only. Never cache its private order history.
  const [water, goods] = await Promise.all([
    kind !== 'goods' && page === 1 ? request('/water') : { products: [] },
    kind !== 'water' ? request(url, undefined, 'GET', true) : { items: [], total: 0 },
  ]);
  const drinks = checkItems(water?.products, 'water', cityId)
    .filter((row) => row.name.toLowerCase().includes(keyword.toLowerCase()));
  const products = checkItems(goods?.items, 'goods', cityId);
  if (!Number.isSafeInteger(goods.total) || goods.total < products.length ||
    (goods.total > (page - 1) * size && products.length === 0))
    throw new Error('商品列表已变化，请刷新重试');
  return {
    items: [...drinks, ...products],
    total: drinks.length + goods.total,
    more: page * size < goods.total,
  };
}

// The backend pages by creation date. Keep that order for 综合 and only sort the rows actually loaded.
export function catalogResults(rows, order, filter) {
  const min = filter.min === '' ? 0 : Math.round(Number(filter.min) * 100);
  const max = filter.max === '' ? Infinity : Math.round(Number(filter.max) * 100);
  const matches = rows.filter((row) => row.price_cents >= min && row.price_cents <= max &&
    (!filter.type || filter.type === (row.stock ? 'available' : 'sold-out')));
  const compare = {
    sales: (a, b) => b.sales_count - a.sales_count,
    newest: (a, b) => b.created_at - a.created_at,
    'price-asc': (a, b) => a.price_cents - b.price_cents,
    'price-desc': (a, b) => b.price_cents - a.price_cents,
  }[order];
  return compare ? matches.sort(compare) : matches;
}
