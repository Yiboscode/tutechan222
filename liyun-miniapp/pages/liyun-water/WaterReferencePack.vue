<template>
  <view
    class="reference-pack"
    :aria-label="offer.name + '，' + waterMoney(offer.priceCents) + '元'"
  >
    <image
      class="pack-art"
      :src="waterReferenceImage(offer.id)"
      mode="widthFix"
      :aria-label="offer.name"
    />
    <view class="pack-footer"
      ><text>¥</text><text class="pack-price">{{ waterMoney(offer.priceCents) }}</text
      ><text>元</text></view
    >
  </view>
</template>

<script setup>
  import { waterMoney } from '@/mock/waterFixtures.js';
  import { waterReferenceImage } from '@/mock/waterCardContent.js';
  defineProps({ offer: { type: Object, required: true } });
</script>

<style scoped>
  .reference-pack {
    position: relative;
    border-radius: 13rpx;
    overflow: hidden;
    background: #0b6268;
  }
  .pack-art {
    display: block;
    width: 100%;
  }
  .pack-footer {
    display: flex;
    align-items: baseline;
    min-height: 118rpx;
    box-sizing: border-box;
    gap: 5rpx;
    padding: 12rpx 45rpx;
    color: #fff4b4;
    background: linear-gradient(145deg, #176e72, #07616a);
    line-height: 1.22;
    font-size: 27rpx;
  }
  .pack-price {
    font-size: 63rpx;
    letter-spacing: -2rpx;
    font-weight: 740;
  }
</style>
