<template>
  <view v-if="open" class="account-mask" :class="{ centered }" @tap="$emit('close')">
    <view class="account-sheet" @tap.stop>
      <view class="sheet-heading">
        <text>{{ title }}</text>
        <view class="sheet-close" aria-label="关闭" @tap="$emit('close')">
          <uni-icons type="closeempty" size="23" color="#215d58" />
        </view>
      </view>
      <scroll-view class="sheet-scroll" scroll-y>
        <slot />
      </scroll-view>
    </view>
  </view>
</template>

<script setup>
  defineProps({ open: Boolean, centered: Boolean, title: { type: String, default: '' } });
  defineEmits(['close']);
</script>

<style scoped>
  .account-mask {
    position: fixed;
    z-index: 999;
    inset: 0;
    display: flex;
    align-items: flex-end;
    background: rgba(8, 31, 35, 0.48);
  }
  .account-sheet {
    box-sizing: border-box;
    width: 100%;
    background: #fff;
    color: #153739;
    border-radius: 36rpx 36rpx 0 0;
    padding: 16rpx 28rpx calc(24rpx + env(safe-area-inset-bottom));
  }
  .account-mask.centered {
    align-items: center;
    justify-content: center;
    background: #0009;
  }
  .centered .account-sheet {
    width: 77%;
    border-radius: 14rpx;
    padding: 10rpx 26rpx 22rpx;
  }
  .sheet-heading {
    min-height: 74rpx;
    display: flex;
    align-items: center;
    justify-content: space-between;
    font-size: 34rpx;
    font-weight: 720;
  }
  .sheet-close {
    display: flex;
    align-items: center;
    justify-content: center;
    min-width: 64rpx;
    min-height: 64rpx;
  }
  .sheet-scroll {
    width: 100%;
    max-height: 70vh;
  }
</style>
