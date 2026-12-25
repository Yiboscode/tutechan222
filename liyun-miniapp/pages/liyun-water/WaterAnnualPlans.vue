<template>
  <view class="annual-plans">
    <button
      v-for="plan in plans"
      :key="plan.size"
      class="annual-plan"
      :aria-label="'年卡方案展示，15升水80桶，' + plan.size + '毫升瓶装水20件，以门店为准。' + action"
      @tap="$emit('browse')"
    >
      <image class="plan-water" src="/static/liyun/figma/ticket-water.jpg" mode="scaleToFill" />
      <image class="plan-guide" :src="dragon" mode="aspectFit" aria-label="澧沄臻品白龙" />
      <text class="plan-note">套餐展示 · 以门店为准</text>
      <text class="plan-buckets">15L（80桶）</text>
      <text class="plan-bottles">{{ plan.size }}ml（20件）</text>
      <text class="plan-bonus">【购年卡赠10桶】</text>
      <text class="plan-price">￥{{ plan.price }}元</text>
      <text class="plan-action">{{ action }} ›</text>
    </button>
  </view>
</template>

<script setup>
  import { dragon } from '../brand.js';
  // Artwork only. The event deliberately carries no SKU, price or entitlements.
  defineProps({ action: { type: String, required: true } });
  defineEmits(['browse']);
  const plans = [
    { size: 500, price: 1680 },
    { size: 330, price: 1680 },
    { size: 520, price: 1780 },
  ];
</script>

<style scoped>
  .annual-plan {
    position: relative;
    display: block;
    overflow: hidden;
    box-sizing: border-box;
    width: 100%;
    height: 420rpx;
    margin: 30rpx 0 0;
    padding: 0;
    color: #101010;
    background: #e1f0f5;
    border-radius: 13rpx;
    line-height: 1.25;
    text-align: left;
    white-space: nowrap;
  }
  .annual-plan::after {
    border: 0;
  }
  .plan-water,
  .plan-guide,
  .plan-note, .plan-buckets, .plan-bottles, .plan-bonus, .plan-price, .plan-action {
    position: absolute;
  }
  .plan-water {
    top: 0;
    left: 0;
    width: 100%;
    height: 100%;
  }
  .plan-guide {
    top: 32rpx;
    right: 102rpx;
    width: 188rpx;
    height: 282rpx;
  }
  .plan-note {
    left: 46rpx;
    top: 37rpx;
    font-size: 23rpx;
    color: #326960;
  }
  .plan-buckets {
    top: 94rpx;
    left: 46rpx;
    font-size: 39rpx;
  }
  .plan-bottles {
    top: 151rpx;
    left: 58rpx;
    font-size: 29rpx;
  }
  .plan-bonus {
    top: 220rpx;
    left: 26rpx;
    font-size: 29rpx;
    color: #ea1717;
  }
  .plan-price {
    top: 327rpx;
    left: 30rpx;
    color: #f5e149;
    font-size: 58rpx;
  }
  .plan-action {
    top: 348rpx;
    right: 121rpx;
    color: #fff;
    font-size: 23rpx;
  }
</style>
