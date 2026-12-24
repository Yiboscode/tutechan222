<template>
  <view class="ly-page ly-reference ly-catalog">
    <CatalogPanel :key="online ? 'live' : 'local'" :online="online" :revision="revision"
      :navigation="navigation" :scroll-top="scrollTop" show-categories />
  </view>
</template>

<script setup>
import { ref } from 'vue';
import { onLoad, onPageScroll } from '@dcloudio/uni-app';
import CatalogPanel from './components/CatalogPanel.vue';
import { useCatalogPage } from './useCatalogPage.js';
import { shoppingEntry } from '../mall-mode.js';

const { online, revision, scrollTop, trackScroll } = useCatalogPage();
onPageScroll(trackScroll);
const navigation = ref();
onLoad((options) => {
  navigation.value = {
    query: shoppingEntry({ tab: 'goods', query: options?.query }).query,
    category: shoppingEntry({ tab: 'goods', query: options?.category }).query,
    volumeMl: options?.volumeMl,
  };
});
</script>

