<template>
  <view class="entry">
    <uni-icons type="info" size="34" color="#08786d" />
    <text class="heading">这是演示页面的旧链接</text>
    <text class="note">演示订单不会扣款或发货。请回到当前账号核对商品和订单。</text>
    <button class="continue" @tap="open">{{ labels[target] }}</button>
  </view>
</template>

<script setup>
  import { liveMall, onlinePage } from '../mall-mode.js';

  const props = defineProps({ target: { type: String, required: true } });
  const labels = { cart: '查看购物车', orders: '查看我的订单', water: '进入社区订水' };
  function open() {
    if (!liveMall()) return uni.switchTab({ url: '/pages/liyun-shop/home' });
    // Draft IDs, addresses and amounts from the offline store never cross into checkout.
    uni.redirectTo({
      url: onlinePage(props.target),
      fail: () => uni.showToast({ title: '暂时无法打开，请返回首页重试', icon: 'none' }),
    });
  }
</script>

<style scoped>
  .entry { padding: 120rpx 56rpx; display: flex; flex-direction: column; align-items: center; text-align: center; }
  .heading { margin: 28rpx 0 16rpx; color: #193f38; font-size: 35rpx; font-weight: 600; }
  .note { max-width: 520rpx; color: #536c67; font-size: 28rpx; line-height: 1.7; }
  .continue { margin-top: 44rpx; padding: 0 58rpx; line-height: 90rpx; border-radius: 45rpx; font-size: 30rpx; background: #08786d; color: white; }
</style>
