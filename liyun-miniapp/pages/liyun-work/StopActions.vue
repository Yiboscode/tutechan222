<template>
  <view v-if="row.address" class="stop-actions">
    <button class="way-link go-map" v-if="canSimulate(row)" @tap.stop="emit('preview')"
      ><uni-icons type="navigate-filled" size="18" color="#007760" />模拟导航</button
    >
    <button class="way-link" v-if="row.address.phone" @tap.stop="call"
      ><uni-icons type="phone-filled" size="17" color="#237365" />联系客户</button
    >
    <button class="way-link" v-if="row.address.detail" @tap.stop="copyAddress"
      ><uni-icons type="paperclip" size="17" color="#476b63" />复制地址</button
    >
  </view>
</template>
<script setup>
  import { toast } from './work.js';
  import { canSimulate } from '../liyun-shared/trip.js';
  const props = defineProps({ row: { type: Object, required: true } });
  const emit = defineEmits(['preview']);
  function copyAddress() {
    const detail = props.row.address?.detail;
    if (detail)
      uni.setClipboardData({ data: detail, fail: () => toast('复制失败，可长按详细地址选择') });
  }
  function call() {
    if (props.row.address?.phone)
      uni.makePhoneCall({ phoneNumber: props.row.address.phone, fail: () => toast('拨号未完成') });
  }
</script>
<style scoped>
  .stop-actions {
    display: flex;
    gap: 10rpx;
    flex-wrap: wrap;
    margin: 16rpx 0 0;
  }
  .way-link {
    flex: 1;
    display: flex;
    align-items: center;
    justify-content: center;
    border: 0;
    gap: 5rpx;
    white-space: nowrap;
    line-height: 1.3;
    text-decoration: none;
    font-weight: 600;
    color: #345850;
    border-radius: 16rpx;
    padding: 12rpx 6rpx;
    min-height: 74rpx;
    background: #f1f6f4;
    font-size: 25rpx;
    box-sizing: border-box;
    margin: 0;
  }
  .way-link:after {
    border: 0;
  }
  .go-map {
    color: #00745e;
    background: #dcf6ec;
  }
</style>
