<template>
  <OnlineOrderEntry v-if="online" target="orders" />
  <view v-else class="ly-page ly-reference ly-with-dock">
    <template v-if="order">
      <view class="order-hero">
        <view class="order-hero-status">{{ order.refund ? '售后处理中' : orderStatuses[order.status] }}</view>
        <view class="order-hero-note">{{ latest?.message }}</view>
      </view>
      <view v-if="order.address" class="ly-card ly-row ly-gap">
        <view class="ly-icon"><uni-icons type="location" size="20" color="#0a7666" /></view>
        <view class="ly-grow">
          <view class="ly-row ly-gap"><text class="ly-strong">{{ order.address.name }}</text><text class="ly-muted">{{ order.address.phone }}</text></view>
          <view>{{ order.address.detail }}</view>
        </view>
      </view>
      <view class="ly-card">
        <text class="ly-subtitle">订单商品</text>
        <view v-for="line in order.lines" :key="line.key" class="ly-row ly-gap ly-detail-row detail-line" @tap="go(paths.product, { id: line.id })">
          <image v-if="line.image" :src="line.image" mode="aspectFill" />
          <view class="ly-grow"><view class="ly-clip ly-strong">{{ line.name }}</view><text class="ly-muted">{{ line.spec }} × {{ line.quantity }}</text></view>
          <text class="ly-strong">¥{{ priceText(line.price) }}</text>
        </view>
        <view class="ly-between detail-amount"><text>订单金额</text><text class="ly-price"><text class="ly-yuan">¥</text>{{ priceText(order.amount) }}</text></view>
      </view>
      <view v-if="order.storeId" class="ly-card">
        <view class="ly-between ly-gap">
          <view><view class="ly-subtitle">电子水卡</view><view class="ly-muted">{{ order.storeName }}</view></view>
          <button v-if="order.payment" class="ly-button ly-button-outline" @tap="go(paths.tickets, { tab: 'mine' })">查看我的水卡</button>
        </view>
      </view>
      <view class="ly-card">
        <text class="ly-subtitle">订单信息</text>
        <view class="ly-between ly-detail-row"><text>订单编号</text><text class="ly-muted" @tap="copyId">{{ order.id }} 复制</text></view>
        <view class="ly-between ly-detail-row"><text>下单时间</text><text class="ly-muted">{{ dayLabel(order.at) }}</text></view>
        <view v-if="order.payment" class="ly-between ly-detail-row"><text>支付方式</text><text class="ly-muted">{{ walletName(order.payment) }}（模拟）</text></view>
        <view v-if="order.note" class="ly-between ly-detail-row"><text>买家留言</text><text class="ly-muted">{{ order.note }}</text></view>
      </view>

      <view id="order-logistics" class="ly-card">
        <view class="ly-between">
          <text class="ly-subtitle">{{ onlyWaterCards ? '订单进度' : '物流与订单进度' }}</text>
          <text v-if="order.status === 'processing' && !order.refund" class="detail-demo" @tap="act('advance')">模拟发货</text>
        </view>
        <view v-for="(entry, index) in history" :key="index" class="detail-timeline">
          <view class="detail-timeline-dot" />
          <view><view>{{ entry.message }}</view><text class="ly-muted">{{ dayLabel(entry.at) }}</text></view>
        </view>
      </view>
      <view v-if="order.review" class="ly-card">
        <view class="ly-subtitle">我的评价</view>
        <view class="detail-review-stars">{{ '★'.repeat(order.review.rating) }}</view>
        <text>{{ order.review.content }}</text>
      </view>

      <view class="ly-dock ly-row ly-gap detail-dock">
        <button class="ly-button ly-button-light" @tap="go(paths.orders)">全部订单</button>
        <button v-if="order.status === 'unpaid'" class="ly-button ly-button-outline" @tap="cancel">取消订单</button>
        <button v-if="order.status === 'unpaid'" class="ly-button" @tap="pay">模拟付款</button>
        <button v-if="order.refund" class="ly-button ly-button-outline" @tap="go(paths.aftersale, { id })">售后进度</button>
        <button v-else-if="order.payment && onlyWaterCards" class="ly-button ly-button-outline" @tap="go(paths.tickets, { tab: 'mine' })">申请水卡退款</button>
        <button v-else-if="order.payment" class="ly-button ly-button-outline" @tap="go(paths.aftersale, { id })">申请售后</button>
        <button v-if="order.status === 'shipped' && !order.refund" class="ly-button" @tap="receive">确认收货</button>
        <button v-if="order.status === 'review' && !order.refund" class="ly-button" @tap="reviewOpen = true">评价商品</button>
      </view>
    </template>
    <SEmpty v-else text="没有找到该订单" icon="/static/order-empty.png" show-action action-text="返回订单" @clickAction="go(paths.orders)" />
    <SuPopup :show="reviewOpen" type="bottom" :round="20" background-color="#ffffff" @close="reviewOpen = false">
      <view class="ly-sheet">
        <view class="ly-between ly-sheet-head">
          <text class="ly-subtitle">评价商品</text>
          <view class="ly-close" @tap="reviewOpen = false"><uni-icons type="closeempty" size="21" color="#627976" /></view>
        </view>
        <view class="detail-rating">
          <text v-for="score in 5" :key="score" :class="{ rated: score <= rating }" @tap="rating = score">★</text>
        </view>
        <textarea v-model="review" class="ly-textarea" maxlength="200" placeholder="商品怎么样？分享你的体验" />
        <button class="ly-button review-submit" @tap="saveReview">发布评价</button>
      </view>
    </SuPopup>
  </view>
</template>

<script setup>
import SuPopup from '@/sheep/ui/su-popup/su-popup.vue';
import SEmpty from '@/sheep/components/s-empty/s-empty.vue';
import { computed, nextTick, ref } from 'vue';
import { onLoad, onShow } from '@dcloudio/uni-app';
import { orderStatuses, priceText, shop } from '@/mock/shop.js';
import { payableShop } from '@/mock/shop-pay.js';
import { dayLabel, go, paths, toast } from '../shop-ui.js';
import OnlineOrderEntry from '../../liyun-shared/OnlineOrderEntry.vue';
import { useDemoOrder } from '../../liyun-shared/demo-order.js';
import { demoWallets, walletName } from '../../../utils/payment-wallets.js';

const { online, inDemo } = useDemoOrder();
const id = ref('');
const order = ref(null);
const reviewOpen = ref(false);
const rating = ref(5);
const review = ref('');
const onlyWaterCards = computed(() => order.value?.lines.every((line) => line.type === 'water_card'));
const history = computed(() => [...(order.value?.history || [])].reverse());
const latest = computed(() => history.value[0]);

function reload() { if (inDemo()) order.value = shop.order(id.value) || null; }
onLoad((options) => {
  if (!inDemo()) return;
  id.value = String(options.id || '');
  reload();
  if (options.logistics) nextTick(() => uni.pageScrollTo({ selector: '#order-logistics', duration: 220 }));
  if (options.review && order.value?.status === 'review') reviewOpen.value = true;
});
onShow(reload);
function act(action, payload) {
  if (!inDemo()) return false;
  try { order.value = payableShop.transition(id.value, action, payload); return true; } catch (error) { toast(error); return false; }
}
function copyId() { uni.setClipboardData({ data: id.value }); }
function pay() {
  if (!inDemo()) return;
  uni.showActionSheet({
    itemList: demoWallets.map((item) => item.label),
    success(result) {
      const channel = demoWallets[result.tapIndex];
      if (channel && act('pay', { payment: channel.id })) toast('模拟支付成功');
    },
  });
}
function confirm(title, content, action) {
  uni.showModal({ title, content, success(result) { if (result.confirm) act(action); } });
}
function cancel() { confirm('取消订单', '确认取消这笔订单？', 'cancel'); }
function receive() { confirm('确认收货', '收到商品后再确认收货。', 'receive'); }
function saveReview() {
  if (act('review', { content: review.value, rating: rating.value })) {
    reviewOpen.value = false;
    toast('评价已发布');
  }
}
</script>

<style lang="scss" scoped>
.order-hero { background: linear-gradient(138deg, #07594e, #0c826f); color: #fff; padding: 33rpx 27rpx; }
.order-hero-status { font-size: 42rpx; font-weight: 760; }
.order-hero-note { color: #e4f8ee; font-size: 24rpx; margin-top: 10rpx; }
.detail-line image { width: 110rpx; height: 110rpx; border-radius: 13rpx; }
.detail-amount { margin-top: 16rpx; }
.detail-demo { color: #0a7666; font-size: 24rpx; padding: 8rpx; }
.detail-timeline { display: flex; gap: 16rpx; align-items: flex-start; padding: 18rpx 0 0; }
.detail-timeline-dot { width: 15rpx; height: 15rpx; border-radius: 50%; margin-top: 12rpx; background: #0a7666; }
.detail-dock { flex-wrap: wrap; justify-content: flex-end; }
.detail-dock button { min-height: 60rpx; }
.detail-review-stars, .detail-rating .rated { color: #ae6429; }
.detail-rating { display: flex; gap: 20rpx; margin: 10rpx 0 26rpx; color: #b6c8c4; font-size: 52rpx; }
.review-submit { margin-top: 25rpx; width: 100%; }
</style>
