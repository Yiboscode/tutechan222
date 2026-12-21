import { ref } from 'vue';
import { shop } from '@/mock/shop.js';
import {liveMall,onlinePage} from '../mall-mode.js';

export const paths = {
  home: '/pages/liyun-shop/home',
  catalog: '/pages/liyun-shop/catalog',
  specialties: '/pages/liyun-shop/flow/specialties',
  cart: '/pages/liyun-shop/flow/cart',
  product: '/pages/liyun-shop/flow/product',
  search: '/pages/liyun-shop/flow/search',
  checkout: '/pages/liyun-shop/flow/checkout',
  orders: '/pages/liyun-shop/flow/orders',
  detail: '/pages/liyun-shop/flow/order-detail',
  reviews: '/pages/liyun-shop/flow/reviews',
  aftersale: '/pages/liyun-shop/flow/aftersale',
  source: '/pages/liyun-shop/source',
  profile: '/pages/liyun-account/profile',
  addresses: '/pages/liyun-account/extra/addresses',
  member: '/pages/liyun-account/membership',
  rewards: '/pages/liyun-account/extra/rewards',
  promotion: '/pages/liyun-account/extra/promotion',
  water: '/pages/liyun-water/community',
  tickets: '/pages/liyun-water/tickets',
  support: '/pages/liyun-services/support',
};

export const LOGIN_KEY = 'liyun:shop-login';
export const CATALOG_KEY = 'liyun:shop-catalog';
const tabs = [paths.home, paths.catalog, paths.source, paths.member, paths.profile];

export function shopAuthorized() { return Boolean(uni.getStorageSync(LOGIN_KEY)); }

export function authorizeShop() { uni.setStorageSync(LOGIN_KEY, true); }

export function useShopCheckout() {
  const authOpen = ref(false);
  let pending;

  function startCheckout(selection) {
    if(liveMall()){go(paths.cart);return;}
    if (!shopAuthorized()) {
      pending = { selection };
      authOpen.value = true;
      return;
    }
    try { go(paths.checkout, { id: shop.startCheckout(selection).id }); }
    catch (error) { toast(error); }
  }
  function cancelAuth() { authOpen.value = false; pending = undefined; }
  function confirmAuth() {
    const next = pending;
    cancelAuth();
    if (!next) return;
    authorizeShop();
    startCheckout(next.selection);
  }

  return { authOpen, startCheckout, cancelAuth, confirmAuth };
}

export function go(path, params = {}) {
  if (liveMall()) {
    let destination;
    switch (path) {
      case paths.specialties: destination = 'goods'; break;
      case paths.product:
      case paths.reviews:
        destination = !params.productId && !params.query &&
          (params.category?.includes('水') || /^(barrel|bottle)/.test(params.id)) ? 'water' : 'goods';
        break;
      case paths.water: destination = 'water'; break;
      case paths.cart:
      case paths.checkout: destination = 'cart'; break;
      case paths.detail:
      case paths.orders: destination = 'orders'; break;
      case paths.addresses: destination = 'addresses'; break;
    }
    if (destination) {
      uni.navigateTo({ url: onlinePage(destination, params) });
      return;
    }
  }
  if (tabs.includes(path)) {
    if (path === paths.catalog && Object.keys(params).length) uni.setStorageSync(CATALOG_KEY, params);
    uni.switchTab({ url: path });
    return;
  }
  const query = Object.entries(params).map(([key, value]) =>
    encodeURIComponent(key) + '=' + encodeURIComponent(value)).join('&');
  uni.navigateTo({ url: path + (query ? '?' + query : '') });
}

export function toast(message) {
  uni.showToast({ title: typeof message === 'string' ? message : message.message, icon: 'none' });
}

export function support() {
  go(paths.support);
}

export function dayLabel(time) {
  const date = new Date(time);
  const pad = (value) => String(value).padStart(2, '0');
  return [date.getFullYear(), pad(date.getMonth() + 1), pad(date.getDate())].join('-') +
    ' ' + [pad(date.getHours()), pad(date.getMinutes())].join(':');
}
