<template>
  <AccountSheet :open="open" :title="title" :centered="title === '会员码'" @close="$emit('close')">
    <view class="code-box">
      <view class="qr">
        <l-painter v-if="open && code" :key="code" :board="board" />
      </view>
      <view v-if="barcode.length" class="barcode" aria-label="Code 39 一维条码">
        <view
          v-for="(segment, index) in barcode"
          :key="index"
          class="bar"
          :class="{ black: segment.black }"
          :style="{ flexGrow: segment.width }"
        />
      </view>
      <text class="code-value">{{ code }}</text>
      <text class="demo">仅供本地预览</text>
      <button class="copy-code" @tap="copy(code)">复制{{ title }}</button>
      <slot />
    </view>
  </AccountSheet>
</template>

<script setup>
  import { code39Bars } from '../../mock/account.js';
  import { computed } from 'vue';
  import AccountSheet from './AccountSheet.vue';
  import { copy } from './useAccount.js';

  const props = defineProps({ open: Boolean, title: String, code: String });
  defineEmits(['close']);

  const barcode = computed(() => code39Bars(props.code));
  const box = { width: '146px', height: '146px' };
  const board = computed(() => ({
    css: { ...box, background: '#ffffff' },
    views: [{ type: 'qrcode', text: props.code, css: box }],
  }));
</script>

<style scoped>
  .code-box {
    display: flex;
    flex-direction: column;
    align-items: center;
    padding: 28rpx 0;
  }
  .qr {
    width: 146px;
    height: 146px;
    background: #fff;
  }
  .barcode {
    display: flex;
    width: 96%;
    max-width: 520rpx;
    height: 70rpx;
    margin-top: 18rpx;
    background: white;
  }
  .bar {
    flex-basis: 0;
  }
  .bar.black {
    background: #141b1a;
  }
  .code-value {
    font-size: 34rpx;
    letter-spacing: 3rpx;
    font-weight: 720;
    margin-top: 24rpx;
  }
  .demo {
    color: #526d70;
    font-size: 24rpx;
    margin-top: 8rpx;
  }
  .copy-code {
    margin: 20rpx auto 0;
    padding: 0 28rpx;
    color: #1f5f58;
    background: #eaf5f0;
    border-radius: 999rpx;
    font-size: 27rpx;
  }
  .copy-code::after {
    border: none;
  }
</style>
