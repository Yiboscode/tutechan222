import { computed, ref } from 'vue';
import { ACCOUNT_KEY, SELECTED_ADDRESS_KEY } from '@/mock/account.js';
import { water, waterCities, waterCommunities, waterStores } from '@/mock/water.js';

const authKey = 'liyun.water.consent';
const defaultCustomer = 'LYZP0108';
export const waterCustomer = () => uni.getStorageSync(ACCOUNT_KEY)?.profile?.id || defaultCustomer;
export const isWaterAuthorized = () => uni.getStorageSync(authKey) === waterCustomer();
export const grantWaterAuthorization = () => uni.setStorageSync(authKey, waterCustomer());
export const savedWaterAddress = () => uni.getStorageSync(SELECTED_ADDRESS_KEY)?.detail || '';
export const requestKey = () => Date.now().toString(36) + Math.random().toString(36).slice(2);
export const waterToast = (title) => uni.showToast({ title, icon: 'none', duration: 2300 });
export const waterLink = (page) => uni.navigateTo({ url: '/pages/liyun-water/' + page });

export const waterConfirm = (title, content, confirmText = '确认') =>
  new Promise((resolve) => {
    uni.showModal({
      title,
      content,
      confirmText,
      confirmColor: '#087d70',
      success: ({ confirm }) => resolve(confirm),
      fail: () => resolve(false),
    });
  });

export function useWaterArea() {
  const area = ref(water.selection());
  const communities = computed(() =>
    waterCommunities.filter((item) => item.cityId === area.value.cityId),
  );
  const stores = computed(() =>
    waterStores.filter((item) => item.communityId === area.value.communityId),
  );
  const city = computed(() => waterCities.find((item) => item.id === area.value.cityId));
  const community = computed(() =>
    communities.value.find((item) => item.id === area.value.communityId),
  );
  const store = computed(() => stores.value.find((item) => item.id === area.value.storeId));
  const update = (next) => {
    area.value = water.saveSelection(next);
  };
  const selectCity = (index) => {
    const item = waterCities[index];
    const locality = item && waterCommunities.find((entry) => entry.cityId === item.id);
    const outlet = locality && waterStores.find((entry) => entry.communityId === locality.id);
    if (item)
      update({
        cityId: item.id,
        communityId: locality?.id || '',
        storeId: outlet?.id || '',
        address: '',
        location: null,
      });
  };
  const selectCommunity = (index) => {
    const item = communities.value[index];
    const outlet = item && waterStores.find((entry) => entry.communityId === item.id);
    if (item)
      update({
        ...area.value,
        communityId: item.id,
        storeId: outlet?.id || '',
        address: '',
        location: null,
      });
  };
  const selectStore = (index) => {
    const item = stores.value[index];
    if (item) update({ ...area.value, storeId: item.id });
  };
  return {
    area,
    cities: waterCities,
    communities,
    stores,
    city,
    community,
    store,
    update,
    selectCity,
    selectCommunity,
    selectStore,
  };
}
