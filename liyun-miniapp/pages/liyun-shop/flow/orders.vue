<template>
  <OnlineOrderEntry v-if="online" target="orders" />
  <view v-else class="ly-page ly-reference orders-page">
    <view class="orders-toolbar">
      <view class="orders-search ly-row ly-gap">
        <uni-icons type="search" color="#63827b" size="19" />
        <input v-model="query" class="ly-grow" placeholder="搜索商品或订单号" confirm-type="search" />
      </view>
      <scroll-view scroll-x class="orders-scroll" :show-scrollbar="false">
        <view class="orders-tabs ly-row">
          <text v-for="tab in tabs" :key="tab.key" class="orders-tab" :class="{ 'orders-tab-active': tab.key === status }" @tap="status = tab.key">{{ tab.label }}</text>
        </view>
      </scroll-view>
    </view>
    <view v-if="!visibleOrders.length" class="orders-empty">
      <image v-if="emptyImage" :src="emptyImage" class="orders-empty-photo" mode="aspectFit" />
      <view v-else class="orders-empty-icon"><uni-icons :type="emptyIcon" size="34" color="#999" /></view>
      <text class="ly-subtitle">{{ empty }}</text>
      <button v-if="query.trim()" class="ly-button ly-button-outline" @tap="query = ''">清除搜索</button>
      <button v-else-if="!status" class="ly-button ly-button-outline" @tap="go(paths.catalog)">去逛逛</button>
    </view>
    <view v-for="order in visibleOrders" :key="order.id" class="ly-card order-item" @tap="go(paths.detail, { id: order.id })">
      <view class="ly-between ly-gap ly-detail-row order-heading">
        <view class="ly-row ly-gap"><uni-icons type="shop" size="18" color="#0a7666" /><text class="ly-strong">澧沄臻品商城</text></view>
        <text class="order-status">{{ order.refund ? '售后处理中' : orderStatuses[order.status] }}</text>
      </view>
      <view v-for="line in order.lines" :key="line.key" class="order-line ly-row ly-gap ly-detail-row">
        <image v-if="line.image" :src="line.image" mode="aspectFill" />
        <view class="ly-grow">
          <text class="ly-clip ly-strong">{{ line.name }}</text>
          <text class="ly-muted">{{ line.spec }} × {{ line.quantity }}</text>
        </view>
        <text class="ly-strong">¥{{ priceText(line.price) }}</text>
      </view>
      <view class="ly-between order-total">
        <text class="ly-muted">{{ dayLabel(order.at) }}</text>
        <view>共 {{ order.count }} 件 <text class="order-total-money">¥{{ priceText(order.amount) }}</text></view>
      </view>
      <view class="ly-row order-actions">
        <button v-if="order.refund" class="ly-button ly-button-outline" @tap.stop="go(paths.aftersale, { id: order.id })">售后进度</button>
        <button v-else-if="order.status === 'unpaid'" class="ly-button" @tap.stop="go(paths.detail, { id: order.id })">模拟付款</button>
        <button v-else-if="order.status === 'shipped'" class="ly-button ly-button-outline" @tap.stop="go(paths.detail, { id: order.id, logistics: 1 })">查看物流</button>
        <button v-else-if="order.status === 'review'" class="ly-button ly-button-outline" @tap.stop="go(paths.detail, { id: order.id, review: 1 })">去评价</button>
        <button v-else class="ly-button ly-button-outline" @tap.stop="go(paths.detail, { id: order.id })">订单详情</button>
      </view>
    </view>
    <view class="ly-footer" @tap="go(paths.aftersale)">查看退款与售后记录 ›</view>
  </view>
</template>

<script setup>
import { computed, ref } from 'vue';
import { onLoad, onShow } from '@dcloudio/uni-app';
import { orderStatuses, priceText, REFERENCE_MEDIA, shop } from '@/mock/shop.js';
import { dayLabel, go, paths } from '../shop-ui.js';
import OnlineOrderEntry from '../../liyun-shared/OnlineOrderEntry.vue';
import { useDemoOrder } from '../../liyun-shared/demo-order.js';

const { online, inDemo } = useDemoOrder();
const orders = ref([]);
const query = ref('');
const status = ref('');
const tabs = [
  { key: '', label: '全部', icon: 'list', empty: '暂无订单' },
  { key: 'unpaid', label: '待支付', image: 'empty-pay', empty: '当前没有待支付订单' },
  { key: 'processing', label: '待发货／待消费', image: 'empty-dispatch', empty: '当前没有待发货订单' },
  { key: 'shipped', label: '待收货', image: 'empty-dispatch', empty: '当前没有待收货订单' },
  { key: 'review', label: '待评价', image: 'empty-review', empty: '当前没有待评价订单' },
  { key: 'complete', label: '已完成', icon: 'checkbox', empty: '暂无已完成订单' },
  { key: 'cancelled', label: '已取消', icon: 'closeempty', empty: '暂无已取消订单' },
  { key: 'aftersale', label: '退款售后', image: 'empty-refund', empty: '暂无退款售后订单' },
];
const aliases = { pending_payment: 'unpaid', paid: 'processing', refund_pending: 'aftersale', pending_review: 'review' };
onLoad((options) => {
  const value = aliases[options.status] || options.status || '';
  status.value = tabs.some((item) => item.key === value) ? value : '';
});
onShow(() => { if (inDemo()) orders.value = shop.orders(); });
const visibleOrders = computed(() => {
  const key = query.value.trim().toLowerCase();
  return orders.value.filter((order) => {
    const matchesStatus = !status.value || (status.value === 'aftersale' ? order.refund : order.status === status.value && !order.refund);
    return matchesStatus && (!key || [order.id, ...order.lines.map((line) => line.name)].some((item) => item.toLowerCase().includes(key)));
  });
});
const current = computed(() => tabs.find((tab) => tab.key === status.value));
const empty = computed(() => query.value.trim() ? '没有符合条件的订单' : current.value.empty);
const emptyIcon = computed(() => query.value.trim() ? 'search' : current.value.icon);
const emptyImage = computed(() => !query.value.trim() && current.value.image ? REFERENCE_MEDIA + current.value.image + '.jpg' : '');
</script>

<style lang="scss" scoped>
.orders-page { background: #fff; }
.orders-toolbar { background: #fff; padding: 12rpx 22rpx 0; }
.orders-search { background: #f4f4f4; min-height: 65rpx; border-radius: 34rpx; padding: 0 18rpx; }
.orders-search input { font-size: 25rpx; background: transparent; }
.orders-scroll { white-space: nowrap; }
.orders-tabs { gap: 33rpx; padding: 0 22rpx; width: max-content; }
.orders-tab { display: inline-block; color: #777; font-size: 26rpx; padding: 30rpx 3rpx 18rpx; border-bottom: 3rpx solid transparent; }
.orders-tab-active { color: #292929; border-bottom-color: #fb341e; font-weight: 730; }
.orders-empty { display: flex; flex-direction: column; align-items: center; gap: 19rpx; padding: 124rpx 20rpx 62rpx; }
.orders-empty-icon { display: grid; place-items: center; width: 185rpx; height: 185rpx; border-radius: 50%; background: #f5f5f5; }
.orders-empty-photo { width: 205rpx; height: 205rpx; }
.orders-empty .ly-subtitle { font-size: 26rpx; color: #777; font-weight: 420; }
.orders-empty button { margin-top: 8rpx; }
.order-item { padding-top: 0; }
.order-heading { padding: 18rpx 0; }
.order-status { color: #ed3520; font-size: 24rpx; }
.order-line image { width: 108rpx; height: 108rpx; border-radius: 13rpx; flex-shrink: 0; }
.order-total { margin-top: 17rpx; font-size: 22rpx; }
.order-total-money { color: #ed3520; font-weight: 730; font-size: 30rpx; margin-left: 8rpx; }
.order-actions { justify-content: flex-end; margin-top: 20rpx; }
.order-actions button { min-height: 56rpx; }
</style>
