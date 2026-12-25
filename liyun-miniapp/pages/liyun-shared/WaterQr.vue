<template>
  <view class="water-qr">
    <view class="water-qr-frame">
      <l-painter :key="value" :board="board" width="220rpx" height="220rpx" />
    </view>
    <text class="water-qr-code" selectable>{{ value }}</text>
  </view>
</template>

<script setup>
  import { computed } from 'vue';
  const props = defineProps({
    value: { type: String, required: true },
    kind: { type: String, default: 'h' },
  });
  const board = computed(() => ({
    type: 'view',
    css: { width: '220rpx', height: '220rpx', background: '#ffffff' },
    views: [
      {
        type: 'qrcode',
        text: props.kind + '=' + props.value,
        css: { left: '12rpx', top: '12rpx', width: '196rpx', height: '196rpx' },
      },
    ],
  }));
</script>

<style scoped>
  .water-qr {
    display: flex;
    flex-direction: column;
    align-items: center;
    padding: 8rpx;
  }
  .water-qr-frame {
    width: 220rpx;
    height: 220rpx;
  }
  .water-qr-code {
    letter-spacing: 1rpx;
    font-weight: 650;
    font-size: 24rpx;
    color: #173e36;
  }
</style>
