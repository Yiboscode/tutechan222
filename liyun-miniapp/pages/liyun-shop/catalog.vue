<template>
  <view class="ly-page ly-reference ly-catalog">
    <CatalogPanel :key="online ? 'live' : 'local'" :online="online" :revision="revision"
      :navigation="navigation" :scroll-top="scrollTop" show-categories />
  </view>
</template>

<script setup>
import { nextTick, ref } from 'vue';
import { onPageScroll, onShow } from '@dcloudio/uni-app';
import CatalogPanel from './components/CatalogPanel.vue';
import { CATALOG_KEY } from './shop-ui.js';
import { liveMall } from '../mall-mode.js';

const online = ref(liveMall());
const revision = ref(0);
const navigation = ref();
const scrollTop = ref(0);
onPageScroll((event) => { scrollTop.value = event.scrollTop; });
onShow(async () => {
  const connected = liveMall();
  if (online.value !== connected) {
    navigation.value = undefined;
    revision.value = 0;
    online.value = connected;
  }
  const selection = uni.getStorageSync(CATALOG_KEY);
  if (selection) {
    uni.removeStorageSync(CATALOG_KEY);
    // Let the cached catalog finish reactivating before replacing its results.
    await nextTick();
    navigation.value = selection;
  }
  if (connected) revision.value++;
});
</script>

