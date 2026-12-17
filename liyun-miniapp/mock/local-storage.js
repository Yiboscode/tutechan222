export const localStorageAdapter = {
  getStorageSync(key) {
    return uni.getStorageSync(key);
  },
  setStorageSync(key, value) {
    uni.setStorageSync(key, value);
  },
  removeStorageSync(key) {
    uni.removeStorageSync(key);
  },
};
