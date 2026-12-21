<template>
  <view class="ly-page ly-reference ly-white">
    <view class="search-row ly-row ly-gap">
      <view class="search-field ly-row ly-gap ly-grow">
        <uni-icons type="search" size="18" color="#50746c" />
        <input v-model="input" class="ly-grow" confirm-type="search" :maxlength="online ? 100 : 50" placeholder="搜索商品" @confirm="search()" />
        <view v-if="input" class="search-clear" aria-label="清空搜索" @tap="clear"><uni-icons type="clear" size="17" color="#78918c" /></view>
      </view>
      <text class="search-action" @tap="search()">搜索</text>
    </view>
    <view v-if="!result" class="search-history">
      <view v-if="recent.length" class="ly-between">
        <text class="ly-subtitle">最近搜索</text>
        <view class="ly-icon" aria-label="清空最近搜索" @tap="forget"><uni-icons type="trash" size="17" color="#0a7666" /></view>
      </view>
      <view v-if="recent.length" class="search-chips">
        <text v-for="item in recent" :key="item" class="ly-chip" @tap="search(item)">{{ item }}</text>
      </view>
    </view>
    <CatalogPanel v-else :key="online ? 'live' : 'local'" :online="online" :revision="revision"
      :keyword="result" :scroll-top="scrollTop" />
  </view>
</template>

<script setup>
import { ref } from 'vue';
import { onLoad, onPageScroll, onShow } from '@dcloudio/uni-app';
import CatalogPanel from '../components/CatalogPanel.vue';
import { liveMall, shoppingEntry } from '../../mall-mode.js';

const historyKey = 'liyun:shop-search';
const online = ref(liveMall());
const revision = ref(0);
const recent = ref(online.value ? [] : uni.getStorageSync(historyKey) || []);
const input = ref('');
const result = ref('');
const scrollTop = ref(0);
onPageScroll((event) => { scrollTop.value = event.scrollTop; });
onLoad((options) => {
  const { query } = shoppingEntry({ tab: 'goods', query: options?.query });
  if (query) search(query);
});
onShow(() => {
  const connected = liveMall();
  if (online.value !== connected) {
    online.value = connected;
    recent.value = connected ? [] : uni.getStorageSync(historyKey) || [];
    clear();
  }
  if (connected) revision.value++;
});

function search(value = input.value) {
  const text = value.trim();
  if (!text) return;
  input.value = text;
  result.value = text;
  recent.value = [text, ...recent.value.filter((item) => item !== text)].slice(0, 8);
  if (!online.value) uni.setStorageSync(historyKey, recent.value);
  uni.setNavigationBarTitle({ title: '搜索结果' });
}

function clear() {
  input.value = '';
  result.value = '';
  uni.setNavigationBarTitle({ title: '搜索' });
}

function forget() {
  recent.value = [];
  if (!online.value) uni.removeStorageSync(historyKey);
}
</script>

<style lang="scss" scoped>
.search-row { padding: 10rpx 22rpx 16rpx; background: #fff; }
.search-field { background: #f4f4f4; height: 65rpx; border-radius: 34rpx; padding: 0 17rpx; }
.search-field input { font-size: 26rpx; background: transparent; }
.search-clear { display: grid; place-items: center; min-width: 34rpx; }
.search-action { color: #ee3924; font-weight: 660; padding: 16rpx 2rpx; }
.search-history { padding: 18rpx 22rpx; }
.search-chips { display: flex; flex-wrap: wrap; gap: 10rpx; margin-top: 18rpx; }
</style>
