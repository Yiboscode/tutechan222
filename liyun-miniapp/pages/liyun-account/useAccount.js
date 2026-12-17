import { ref } from 'vue';
import { onShow } from '@dcloudio/uni-app';
import { createAccountStore } from '../../mock/account.js';
import { localStorageAdapter } from '../../mock/local-storage.js';

export const ACCOUNT = '/pages/liyun-account/extra/';
export const ORDERS = '/pages/liyun-shop/flow/orders';
export const MEMBERSHIP = '/pages/liyun-account/membership';
export const CATALOG = '/pages/liyun-shop/catalog';
export const COMMUNITY = '/pages/liyun-water/community';
export const TICKETS = '/pages/liyun-water/tickets';

export function useAccount() {
  const store = createAccountStore(localStorageAdapter);
  const account = ref(store.read());

  function refresh() {
    account.value = store.read();
  }

  onShow(refresh);

  function act(action, success = '') {
    try {
      const result = action();
      refresh();
      if (success) uni.showToast({ title: success, icon: 'success' });
      return result;
    } catch (error) {
      uni.showToast({ title: error.message, icon: 'none' });
      return null;
    }
  }

  return { account, store, act };
}

export function openMembership() {
  uni.switchTab({ url: MEMBERSHIP, fail: () => uni.navigateTo({ url: MEMBERSHIP }) });
}

export function open(url) {
  uni.navigateTo({ url });
}

export function confirm(title, content) {
  return new Promise((resolve) => {
    uni.showModal({
      title,
      content,
      confirmColor: '#23706b',
      success: ({ confirm }) => resolve(confirm),
      fail: () => resolve(false),
    });
  });
}

export function formatDate(value) {
  return value.slice(0, 10);
}

export function maskPhone(phone) {
  return phone ? phone.slice(0, 3) + '****' + phone.slice(-4) : '未填写';
}

export function copy(value) {
  uni.setClipboardData({ data: value });
}
