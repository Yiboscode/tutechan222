<template>
  <view
    class="product-illustration"
    :class="['art-' + variant, { still: still }]"
    aria-hidden="true"
  >
    <view class="light-pool" />
    <view v-if="still" class="ripples">
      <view class="ring ring-outer" />
      <view class="ring ring-inner" />
      <view class="volume-mark"
        ><text>{{ size }}</text></view
      >
    </view>
    <view v-else class="vessel">
      <view class="lid" />
      <view class="label"><text>澧沄</text></view>
    </view>
    <text v-if="!still" class="capacity">{{ size }}</text>
  </view>
</template>

<script setup>
  defineProps({ variant: { type: String, required: true }, size: String, still: Boolean });
</script>

<style scoped>
  .product-illustration {
    --vessel-width: 60rpx;
    --vessel-height: 116rpx;
    --cap-width: 22rpx;
    --water: #5d95a0;
    position: relative;
    display: flex;
    justify-content: center;
    align-items: center;
    width: 100%;
    height: 100%;
    overflow: hidden;
    background: radial-gradient(ellipse at 65% 18%, #e8f8f2 0, #c8e4e2 56%, #a8d0d5 100%);
  }
  .art-slim {
    --vessel-width: 46rpx;
    --vessel-height: 97rpx;
    --water: #75a6b0;
  }
  .art-jug {
    --vessel-width: 76rpx;
    --vessel-height: 98rpx;
    --cap-width: 28rpx;
    --water: #407d9b;
  }
  .art-drum {
    --vessel-width: 89rpx;
    --vessel-height: 105rpx;
    --cap-width: 31rpx;
    --water: #397c88;
  }
  .art-barrel {
    --vessel-width: 101rpx;
    --vessel-height: 117rpx;
    --cap-width: 32rpx;
    --water: #427890;
  }
  .light-pool {
    position: absolute;
    width: 150%;
    height: 56%;
    left: -28%;
    bottom: -19%;
    border-radius: 50%;
    background: #f8fff9ab;
    transform: rotate(-9deg);
  }
  .vessel {
    position: relative;
    width: var(--vessel-width);
    height: var(--vessel-height);
    margin-bottom: 12rpx;
    border: 2rpx solid #ffffffbf;
    border-radius: 34% 34% 18% 18%;
    background: repeating-linear-gradient(0deg, #ffffff12 0 3rpx, transparent 3rpx 22rpx),
      linear-gradient(90deg, var(--water), #dff6f4 39%, #a7ced2 63%, var(--water));
    box-shadow: inset 0 -3rpx 7rpx #20465365, 6rpx 10rpx 14rpx #1b505e36;
  }
  .lid {
    position: absolute;
    top: -8rpx;
    left: 50%;
    transform: translateX(-50%);
    width: var(--cap-width);
    height: 15rpx;
    border-radius: 5rpx 5rpx 4rpx 4rpx;
    background: repeating-linear-gradient(90deg, #23706b 0 3rpx, #45877f 3rpx 6rpx);
  }
  .label {
    position: absolute;
    top: 41%;
    left: 0;
    right: 0;
    padding: 5rpx 0;
    color: #eef8e9;
    font-size: 15rpx;
    text-align: center;
    letter-spacing: 1rpx;
    background: linear-gradient(90deg, #174f4c, #367b68, #174f4c);
  }
  .capacity {
    position: absolute;
    bottom: 9rpx;
    right: 10rpx;
    padding: 3rpx 8rpx;
    border-radius: 12rpx;
    background: #f7fff7df;
    color: #1d635f;
    font-size: 17rpx;
    font-weight: 700;
  }
  .still {
    background: radial-gradient(ellipse at top, #4a9f90, #27676c 65%, #1b4550);
  }
  .still .light-pool {
    opacity: 0.22;
  }
  .ripples,
  .ring,
  .volume-mark {
    display: flex;
    align-items: center;
    justify-content: center;
    width: min(78%, 178rpx);
    height: min(84%, 145rpx);
  }
  .ripples {
    position: relative;
  }
  .ring,
  .volume-mark {
    position: absolute;
    border-radius: 50%;
  }
  .ring {
    border: 2rpx solid #b9ead3b0;
  }
  .ring-outer {
    width: 95%;
    height: 89%;
  }
  .ring-inner {
    width: 75%;
    height: 69%;
  }
  .volume-mark {
    width: 55%;
    height: 48%;
    color: #e7f8e8;
    background: #1c535d;
    font-size: 22rpx;
    font-weight: 700;
  }
</style>
