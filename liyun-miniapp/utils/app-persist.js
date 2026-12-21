import persist from 'pinia-plugin-persist-uni';

// The plugin evaluates its fallback storage even when a strategy has a key.
// Android's logic thread has uni storage but no browser window.
const storage = {
  getItem: (key) => uni.getStorageSync(key),
  setItem: (key, value) => uni.setStorageSync(key, value),
};

export default function persistInApp(context) {
  const { options } = context;
  if (!options.persist?.enabled) return;
  return persist({
    ...context,
    options: { ...options, persist: { ...options.persist, H5Storage: storage } },
  });
}
