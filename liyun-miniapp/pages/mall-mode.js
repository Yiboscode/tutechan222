// Shared by the main tab pages. Authorization is checked again by the server on every operation.
export const sessionLabelKey = 'liyun.work.label.v1';
export const liveMall = () =>
  !(typeof window !== 'undefined' && window.__LIYUN_OFFLINE_PREVIEW__) &&
  (!!import.meta.env?.SHOPRO_WORK_API || uni.getStorageSync('liyun.work.endpoint.v1') === 'server');

const shoppingTabs = ['goods', 'water', 'ticket', 'cart', 'orders', 'addresses'];

// Only carry a search and an explicitly supplied server product ID through login.
// The offline storefront's id/spec and checkout draft never identify a real item.
function shoppingTarget(tab, options) {
  if (tab !== 'goods' && tab !== 'water') return { tab: shoppingTabs.includes(tab) ? tab : 'water' };
  const target = { tab };
  if (tab === 'goods' && typeof options.query === 'string') {
    const query = Array.from(options.query.trim()).slice(0, 100).join('');
    if (query) target.query = query;
  }
  if (typeof options.productId === 'string' && /^[\w-]{1,96}$/.test(options.productId))
    target.productId = options.productId;
  return target;
}

export function shoppingEntry(options = {}) {
  let query = options.query;
  // H5's router already unescapes query strings. WeChat passes the encoded value.
  // #ifdef MP-WEIXIN
  if (typeof query === 'string' && query.includes('%')) {
    try { query = decodeURIComponent(query); } catch { /* Keep literal percentages. */ }
  }
  // #endif
  return shoppingTarget(options.tab, { query, productId: options.productId });
}

function shoppingParams(tab, options) {
  return Object.entries(shoppingTarget(tab, options))
    .map(([key, value]) => key + '=' + encodeURIComponent(value)).join('&');
}

export const onlinePage = (tab, options = {}) =>
  '/pages/liyun-work/index?go=customer&' + shoppingParams(tab, options);
export const customerPage = (options = {}) =>
  '/pages/liyun-work/customer?' + shoppingParams(options.tab, options);
