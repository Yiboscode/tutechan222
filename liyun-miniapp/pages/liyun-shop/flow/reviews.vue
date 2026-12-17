<template>
  <view class="ly-page ly-white">
    <SEmpty v-if="!reviews.length" icon="/static/comment-empty.png" text="当前商品暂无评价" padding-top="150" />
    <view v-for="(review, index) in reviews" :key="review.at || index" class="review-row">
      <view class="ly-between ly-gap">
        <view class="ly-row ly-gap">
          <view class="ly-icon"><uni-icons type="person" size="20" color="#087969" /></view>
          <text class="ly-strong">{{ review.author || '商城用户' }}</text>
        </view>
        <text v-if="review.at" class="ly-muted">{{ dayLabel(review.at).slice(0, 10) }}</text>
      </view>
      <view v-if="review.rating" class="review-stars">{{ '★'.repeat(review.rating) }}</view>
      <view class="review-body">{{ review.content }}</view>
    </view>
  </view>
</template>

<script setup>
import SEmpty from '@/sheep/components/s-empty/s-empty.vue';
import { ref, computed } from 'vue';
import { onLoad } from '@dcloudio/uni-app';
import { products } from '@/mock/catalog.js';
import { shop } from '@/mock/shop.js';
import { dayLabel } from '../shop-ui.js';

const id = ref('');
onLoad((options) => { id.value = String(options.id || ''); });
const reviews = computed(() => [
  ...shop.orders().filter((order) => order.review && order.lines.some((line) => line.id === id.value)).map((order) => order.review),
  ...(products.find((item) => String(item.id) === id.value)?.reviews || []),
]);
</script>

<style lang="scss" scoped>
.review-row { padding: 25rpx; border-bottom: 9rpx solid #f0f5f3; }
.review-stars { margin-top: 12rpx; color: #ad6a30; letter-spacing: 4rpx; }
.review-body { margin-top: 14rpx; line-height: 1.65; }
</style>
