<template>
  <view class="block empty">
    <uni-icons :type="error ? 'info' : 'spinner-cycle'" size="34" color="#08786d" />
    <text class="strong gap">{{ error || '正在读取岗位信息' }}</text>
    <view v-if="error" class="dock">
      <button class="btn plain" @tap="back">岗位工作台</button>
      <button class="btn" @tap="$emit('retry')">重新加载</button>
    </view>
  </view>
</template>
<script setup>
  import { openPage, root } from './work.js';
  defineProps({ error: String });
  defineEmits(['retry']);
  const back = () => openPage(root + 'index', true);
</script>
<style scoped>
  .empty {
    padding: 60rpx 16rpx;
    text-align: center;
  }
  .dock {
    display: flex;
    justify-content: center;
    gap: 12rpx;
    margin-top: 20rpx;
  }
  .btn {
    border: 0;
    font-size: 27rpx;
    background: #08786d;
    color: white;
    border-radius: 16rpx;
  }
  .plain {
    background: #e3f2ec;
    color: #07594e;
  }
  .strong {
    font-weight: 650;
    font-size: 31rpx;
    display: block;
    overflow-wrap: anywhere;
    color: #153e3a;
  }
</style>
