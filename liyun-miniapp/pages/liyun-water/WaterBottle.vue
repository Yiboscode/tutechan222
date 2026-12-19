<template>
  <view class="bottle" :class="{ slim: volume.startsWith('12'), small }" aria-hidden="true">
    <view class="bottle-cap" />
    <view class="bottle-body">
      <view class="bottle-shine" />
      <view class="bottle-label"
        ><text>澧沄</text><text class="bottle-volume">{{ volume }}</text></view
      >
      <view class="bottle-foot" />
    </view>
  </view>
</template>

<script setup>
  defineProps({ volume: { type: String, default: '15 L' }, small: Boolean });
</script>

<style scoped>
  .bottle {
    width: 148rpx;
    height: 182rpx;
    display: flex;
    flex-direction: column;
    align-items: center;
    position: relative;
    transform: rotate(8deg);
    filter: drop-shadow(5rpx 12rpx 9rpx #13423e55);
  }
  .bottle.slim {
    width: 128rpx;
  }
  .bottle.small {
    transform: scale(0.55);
    width: 100rpx;
    height: 96rpx;
    transform-origin: 50% 5%;
  }
  .bottle-cap {
    width: 48rpx;
    height: 19rpx;
    border-radius: 7rpx 7rpx 4rpx 4rpx;
    background: repeating-linear-gradient(90deg, #dceee3 0 5rpx, #aed0c3 5rpx 7rpx);
    position: relative;
    z-index: 1;
  }
  .bottle-body {
    width: 100%;
    height: 159rpx;
    flex: none;
    border: 2rpx solid #dcfff9;
    border-radius: 47% 47% 18% 18% / 36% 36% 16% 16%;
    margin-top: -4rpx;
    position: relative;
    overflow: hidden;
    background: linear-gradient(115deg, #fff9, #b2e2e599 27%, #d4f6ed 43%, #fff8 67%, #76bdb8b0);
  }
  .bottle-shine {
    position: absolute;
    top: 10rpx;
    left: 17rpx;
    width: 15rpx;
    bottom: 20rpx;
    border-radius: 50%;
    background: #fffa;
  }
  .bottle-label {
    width: 100%;
    position: absolute;
    bottom: 28rpx;
    color: #effff9;
    background: linear-gradient(120deg, #087a6a, #149a83);
    display: flex;
    flex-direction: column;
    text-align: center;
    line-height: 1.05;
    padding: 7rpx 0;
    font-weight: 700;
    font-size: 27rpx;
  }
  .bottle-label .bottle-volume {
    font-size: 17rpx;
    font-weight: 500;
    margin-top: 4rpx;
  }
  .bottle-foot {
    position: absolute;
    bottom: 4rpx;
    left: 7rpx;
    right: 7rpx;
    height: 14rpx;
    border-top: 2rpx solid #fff9;
    border-bottom: 2rpx solid #fff9;
    border-radius: 50%;
  }
</style>
