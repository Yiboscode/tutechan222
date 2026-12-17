<template>
  <view class="ly-page ly-reference ly-catalog">
    <CatalogPanel :navigation="navigation" :scroll-top="scrollTop" show-categories />
  </view>
</template>

<script setup>
import { nextTick, ref } from 'vue';
import { onPageScroll, onShow } from '@dcloudio/uni-app';
import CatalogPanel from './components/CatalogPanel.vue';
import { CATALOG_KEY } from './shop-ui.js';

const navigation = ref();
const scrollTop = ref(0);
onPageScroll((event) => { scrollTop.value = event.scrollTop; });
onShow(async () => {
  const selection = uni.getStorageSync(CATALOG_KEY);
  if (!selection) return;
  uni.removeStorageSync(CATALOG_KEY);
  // Let the cached catalog finish reactivating before replacing its results.
  await nextTick();
  navigation.value = selection;
});
</script>

