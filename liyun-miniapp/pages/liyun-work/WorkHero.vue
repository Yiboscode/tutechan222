<template>
  <view :class="['crew-banner', { compact, 'banner-office': !rider }]">
    <view class="crew-hills"></view>
    <view class="crew-horizon"></view>
    <image
      v-if="ticket"
      aria-hidden="true"
      class="crew-art office-art"
      mode="aspectFit"
      src="/pages/liyun-work/static/voucher.svg"
    />
    <image
      v-else-if="rider"
      aria-hidden="true"
      class="crew-art"
      mode="aspectFit"
      src="/pages/liyun-work/static/rider.svg"
    />
    <image
      v-else
      aria-hidden="true"
      class="crew-art office-art"
      mode="aspectFit"
      src="/pages/liyun-work/static/office.svg"
    />
    <view class="banner-content">
      <view v-if="eyebrow" class="banner-cap"
        ><text class="beacon"></text><text>{{ eyebrow }}</text></view
      >
      <view :class="['banner-title', { 'long-title': title.length > 7 }]">{{ title }}</view>
      <text class="banner-note" v-if="caption">{{ caption }}</text>
      <slot />
    </view>
  </view>
</template>
<script setup>
  defineProps({
    rider: Boolean,
    ticket: Boolean,
    compact: Boolean,
    eyebrow: String,
    title: String,
    caption: String,
  });
</script>
<style scoped>
  .crew-banner {
    position: relative;
    isolation: isolate;
    border-radius: 34rpx;
    overflow: hidden;
    color: #fff;
    background: linear-gradient(111deg, #00584f 0%, #007c69 49%, #20ae92);
    min-height: 243rpx;
    display: flex;
    align-items: center;
    margin-bottom: 22rpx;
    box-shadow: 0 12rpx 28rpx -18rpx #02796079;
  }
  .banner-office {
    background: linear-gradient(118deg, #084d4e, #067a6e 58%, #24ae91);
  }
  .crew-hills,
  .crew-horizon {
    position: absolute;
    pointer-events: none;
    background: #77fbcd1f;
    width: 93%;
    height: 62%;
    right: -30%;
    bottom: -26%;
    transform: rotate(-13deg);
    border-radius: 50%;
  }
  .crew-horizon {
    background: #005d5340;
    bottom: -46%;
    width: 135%;
    right: -8%;
    transform: rotate(4deg);
  }
  .crew-art {
    position: absolute;
    right: -11rpx;
    top: 3%;
    width: 52%;
    height: 94%;
    pointer-events: none;
  }
  .office-art {
    right: -12rpx;
    width: 48%;
    height: 92%;
    top: 4%;
  }
  .banner-content {
    position: relative;
    display: flex;
    align-items: flex-start;
    flex-direction: column;
    padding: 31rpx 0 33rpx 32rpx;
    box-sizing: border-box;
    width: 56%;
    overflow-wrap: anywhere;
  }
  .banner-title {
    font-size: 45rpx;
    font-weight: 750;
    letter-spacing: 0.6rpx;
    line-height: 1.34;
    display: block;
  }
  .banner-cap {
    font-size: 23rpx;
    line-height: 1.45;
    color: #d9fff2;
    display: flex;
    align-items: center;
    gap: 12rpx;
    margin-bottom: 10rpx;
  }
  .beacon {
    width: 11rpx;
    height: 11rpx;
    flex-shrink: 0;
    border-radius: 20rpx;
    background: #f8d675;
    box-shadow: 0 0 0 5rpx #ffe19d20;
  }
  .banner-note {
    font-size: 24rpx;
    line-height: 1.55;
    color: #e2fff6;
    margin-top: 10rpx;
  }
  .compact {
    min-height: 194rpx;
  }
  .compact .crew-art {
    width: 46%;
    right: -7rpx;
  }
  .compact .banner-content {
    padding-top: 24rpx;
    padding-bottom: 26rpx;
  }
  .compact .banner-title {
    font-size: 40rpx;
  }
  .crew-banner .banner-title.long-title {
    font-size: 36rpx;
    max-width: 92%;
  }
</style>
