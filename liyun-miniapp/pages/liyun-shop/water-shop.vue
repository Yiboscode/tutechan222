<template>
  <view class="ly-page ly-reference ly-catalog">
    <CatalogPanel :key="online ? 'live' : 'local'" :online="online" :revision="revision"
      :scroll-top="scrollTop" storefront="water" />
  </view>
</template>

<script setup>
import { onPageScroll } from '@dcloudio/uni-app';
import CatalogPanel from './components/CatalogPanel.vue';
import { useCatalogPage } from './useCatalogPage.js';

const { online, revision, scrollTop, trackScroll } = useCatalogPage();
onPageScroll(trackScroll);
</script>
