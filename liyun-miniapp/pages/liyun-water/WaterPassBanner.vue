<template>
  <view class="pass-banner" :class="{ 'is-ticket': ticket }">
    <view class="ripple" />
    <view class="drop large" />
    <view class="drop small" />
    <view class="pass-copy">
      <view class="pass-brands">天源森泉<view class="divider" />澧沄臻品</view>
      <text class="pass-title" :class="{ 'is-product': notice }">{{ title }}</text>
      <text class="pass-note">{{ notice || (ticket ? '森林岩隙水 · 一票壹桶' : '按需兑水，分次核销') }}</text>
      <text v-if="action" class="pass-action">{{ action }}　›</text>
    </view>
    <image class="pass-dragon" :src="dragon" mode="aspectFit" aria-label="澧沄臻品白龙" />
  </view>
</template>

<script setup>
  import { dragon } from '../brand.js';
  defineProps({
    title: { type: String, required: true },
    action: { type: String, default: '' },
    notice: { type: String, default: '' },
    ticket: Boolean,
  });
</script>

<style scoped>
  .pass-banner {
    position: relative;
    display: flex;
    overflow: hidden;
    align-items: center;
    min-height: 320rpx;
    border-radius: 22rpx;
    background: radial-gradient(ellipse at 80% 60%, #fbffff, transparent 50%),
      linear-gradient(120deg, #dcf9f3, #8edcda);
    color: #064f4b;
    text-align: left;
    line-height: 1.28;
  }
  .is-ticket {
    background: radial-gradient(ellipse at 80% 60%, #acf2de 0, transparent 47%),
      linear-gradient(120deg, #006a65, #099b88 58%, #76d8c1);
    color: white;
  }
  .ripple {
    position: absolute;
    width: 145%;
    height: 240rpx;
    bottom: -190rpx;
    left: -12%;
    border-radius: 50%;
    background: #00867530;
    border-top: 3rpx solid #fff8;
    box-shadow: 0 -12rpx #ffffff33, 0 -27rpx #ffffff1f;
    transform: rotate(-7deg);
  }
  .drop {
    position: absolute;
    border-radius: 50%;
    border: 2rpx solid #ffffffaa;
    box-shadow: inset 4rpx 7rpx 8rpx #ffffff80;
  }
  .large { width: 38rpx; height: 38rpx; right: 35rpx; top: 37rpx; }
  .small { width: 21rpx; height: 21rpx; right: 255rpx; top: 76rpx; }
  .pass-copy {
    position: relative;
    display: flex;
    flex-direction: column;
    align-items: flex-start;
    padding: 22rpx 0 22rpx 40rpx;
    width: 56%;
  }
  .pass-brands { display: flex; align-items: center; font-size: 24rpx; font-weight: 650; letter-spacing: 2rpx; }
  .divider { height: 24rpx; margin: 0 18rpx; border-left: 2rpx solid currentColor; opacity: .6; }
  .pass-title { margin: 18rpx 0 9rpx; font-size: 53rpx; font-weight: 800; line-height: 1.2; }
  .is-ticket .pass-title { color: #ffeba6; font-size: 62rpx; }
  .is-ticket .is-product { font-size: 40rpx; }
  .pass-note { font-size: 24rpx; }
  .pass-action {
    margin-top: 22rpx;
    padding: 10rpx 26rpx;
    border-radius: 40rpx;
    background: #057969;
    font-size: 24rpx;
    color: white;
  }
  .pass-dragon { position: absolute; right: 54rpx; width: 196rpx; height: 294rpx; top: 13rpx; }
</style>
