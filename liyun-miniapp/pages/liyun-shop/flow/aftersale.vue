<template>
  <view class="ly-page ly-reference aftersale-page">
    <template v-if="order">
      <view class="ly-card">
        <view class="ly-between">
          <text class="ly-subtitle">{{ order.refund ? '售后进度' : '申请退款／售后' }}</text>
          <text v-if="order.refund" class="ly-chip ly-chip-active">待处理</text>
        </view>
        <view class="ly-between ly-detail-row"><text>订单编号</text><text class="ly-muted">{{ order.id }}</text></view>
        <view class="ly-between ly-detail-row"><text>订单金额</text><text class="ly-price"><text class="ly-yuan">¥</text>{{ priceText(order.amount) }}</text></view>
        <template v-if="order.refund">
          <view class="ly-detail-row"><text class="ly-strong">申请原因</text><view>{{ order.refund.reason }}</view></view>
          <text class="ly-muted">提交时间 {{ dayLabel(order.refund.at) }}</text>
        </template>
        <template v-else>
          <view class="refund-input">
            <view class="ly-strong">申请原因</view>
            <textarea v-model="reason" class="ly-textarea" maxlength="200" placeholder="请说明退款或售后的原因" />
          </view>
          <view class="ly-note">这是离线售后申请，不会触发退款。</view>
          <button class="ly-button refund-submit" :disabled="!reason.trim()" @tap="submit">提交申请</button>
        </template>
      </view>
    </template>
    <template v-else>
      <SEmpty v-if="!records.length" text="暂无售后订单" icon="/pages/liyun-shop/flow/static/reference-shop/empty-refund.jpg" padding-top="170" />
      <view v-for="entry in records" :key="entry.id" class="ly-card" @tap="go(paths.aftersale, { id: entry.id })">
        <view class="ly-between"><text class="ly-strong">订单 {{ entry.id }}</text><text class="ly-chip ly-chip-active">待处理</text></view>
        <view class="ly-detail-row">{{ entry.lines[0]?.name }}</view>
        <view class="ly-between"><text class="ly-muted">{{ dayLabel(entry.refund.at) }}</text><text>¥{{ priceText(entry.amount) }}</text></view>
      </view>
    </template>
  </view>
</template>

<script setup>
import SEmpty from '@/sheep/components/s-empty/s-empty.vue';
import { ref } from 'vue';
import { onLoad, onShow } from '@dcloudio/uni-app';
import { priceText, shop } from '@/mock/shop.js';
import { dayLabel, go, paths, toast } from '../shop-ui.js';

const id = ref('');
const records = ref([]);
const order = ref(null);
const reason = ref('');
onLoad((options) => { id.value = String(options.id || ''); });
onShow(() => {
  order.value = id.value ? shop.order(id.value) : null;
  records.value = shop.orders().filter((item) => item.refund);
});
function submit() {
  try {
    order.value = shop.transition(id.value, 'refund', { reason: reason.value });
    toast('售后申请已提交');
  } catch (error) { toast(error); }
}
</script>

<style lang="scss" scoped>
.aftersale-page { background: #fff; }
.refund-input { margin: 18rpx 0; }
.refund-input textarea { margin-top: 15rpx; }
.refund-submit { margin-top: 22rpx; width: 100%; }
</style>
