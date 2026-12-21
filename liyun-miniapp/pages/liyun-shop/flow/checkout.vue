<template>
  <OnlineOrderEntry v-if="online" target="cart" />
  <view v-else class="ly-page ly-reference ly-with-dock">
    <template v-if="draft">
      <view v-if="needsAddress" class="ly-card checkout-address ly-between ly-gap" @tap="go(paths.addresses, { select: 1 })">
        <view class="ly-icon"><uni-icons type="location" size="21" color="#0a7666" /></view>
        <view v-if="address?.detail" class="ly-grow">
          <view class="ly-row ly-gap"><text class="ly-strong">{{ address.name }}</text><text class="ly-muted">{{ address.phone }}</text></view>
          <view>{{ address.detail }}</view>
        </view>
        <view v-else class="ly-grow">
          <view class="ly-subtitle">选择收货地址</view>
          <text class="ly-muted">配送商品需要提供收货地址</text>
        </view>
        <uni-icons type="arrowright" size="18" color="#627976" />
      </view>
      <view v-else class="ly-card"><view class="ly-subtitle">电子权益</view><text class="ly-muted">下单后无需配送地址。</text></view>

      <view v-if="hasCards" class="ly-card">
        <view class="ly-subtitle">水卡核销门店</view>
        <picker class="water-store-picker" mode="selector" :range="waterStores" range-key="name" :value="storeIndex" @change="storeIndex = Number($event.detail.value)">
          <view class="ly-between ly-detail-row">
            <view class="ly-row ly-gap"><uni-icons type="shop" size="19" color="#0a7666" /><text>{{ selectedStore?.name || '请选择门店' }}</text></view>
            <uni-icons type="arrowright" size="17" color="#627976" />
          </view>
        </picker>
        <text class="ly-muted">付款后可在水票水卡中查看，在所选门店核销。</text>
      </view>
      <view class="ly-card">
        <view class="ly-subtitle">澧沄臻品商城</view>
        <view v-for="line in draft.lines" :key="line.key" class="checkout-line ly-row ly-gap ly-detail-row">
          <image v-if="line.image" :src="line.image" mode="aspectFill" />
          <view class="ly-grow">
            <view class="ly-clip ly-strong">{{ line.name }}</view>
            <view class="ly-muted">{{ line.spec }}</view>
            <view v-if="line.type === 'water_card'" class="ly-muted">该门店可售 {{ stockByCard[line.id] }} 份</view>
            <view class="ly-between">
              <text class="ly-price checkout-line-price"><text class="ly-yuan">¥</text>{{ priceText(line.price) }}</text>
              <text class="ly-muted">× {{ line.quantity }}</text>
            </view>
          </view>
        </view>
        <view class="ly-between ly-detail-row"><text>商品金额</text><text>¥{{ priceText(draft.original) }}</text></view>
        <view v-if="draft.discount" class="ly-between ly-detail-row"><text>商品优惠</text><text>－¥{{ priceText(draft.discount) }}</text></view>
        <view class="ly-between ly-detail-row"><text>配送费</text><text>¥0</text></view>
        <input class="ly-form-input" v-model="note" maxlength="120" placeholder="订单留言（选填）" />
      </view>

      <view class="ly-card">
        <view class="ly-subtitle">支付方式</view>
        <view v-for="channel in channels" :key="channel.id" class="ly-between ly-detail-row" @tap="payment = channel.id">
          <view class="ly-row ly-gap">
            <view class="checkout-pay-icon" :class="channel.id">{{ channel.mark }}</view><text class="ly-strong">{{ channel.label }}</text>
          </view>
          <view class="ly-check" :class="{ 'ly-checked': payment === channel.id }"><text v-if="payment === channel.id">✓</text></view>
        </view>
        <view class="ly-note">本次为模拟支付，不会扣款。</view>
      </view>

      <view class="ly-dock ly-row ly-gap">
        <view class="ly-grow"><text class="ly-muted">共 {{ draft.count }} 件</text><view class="ly-price"><text class="ly-yuan">¥</text>{{ priceText(draft.amount) }}</view></view>
        <button class="ly-button ly-button-outline" :disabled="busy" @tap="submit(false)">稍后付款</button>
        <button class="ly-button" :disabled="busy" @tap="submit(true)">模拟支付</button>
      </view>
    </template>
    <SEmpty v-else text="暂无待结算商品" icon="/static/order-empty.png" show-action action-text="返回购物车" @clickAction="go(paths.cart)" />
    <AuthSheet :open="authOpen" @close="authOpen = false" @confirm="login" />
  </view>
</template>

<script setup>
import SEmpty from '@/sheep/components/s-empty/s-empty.vue';
import { computed, ref } from 'vue';
import { onLoad, onShow } from '@dcloudio/uni-app';
import { priceText, shop } from '@/mock/shop.js';
import { availableWaterCards, checkoutWaterCustomer, defaultWaterCardStore, payableShop, waterStores } from '@/mock/shop-pay.js';
import { authorizeShop, go, paths, shopAuthorized, toast } from '../shop-ui.js';
import AuthSheet from '../components/AuthSheet.vue';
import OnlineOrderEntry from '../../liyun-shared/OnlineOrderEntry.vue';
import { useDemoOrder } from '../../liyun-shared/demo-order.js';

const { online, inDemo } = useDemoOrder();
const channels = [
  { id: 'wechat', label: '微信支付（模拟）', mark: '微' },
  { id: 'alipay', label: '支付宝支付（模拟）', mark: '支' },
];
const draft = ref(null);
const address = ref(null);
const note = ref('');
const payment = ref('wechat');
const authOpen = ref(false);
const busy = ref(false);
const currentStore = online.value ? null : defaultWaterCardStore();
const storeIndex = ref(Math.max(0, waterStores.findIndex((store) => store.id === currentStore?.id)));
const selectedStore = computed(() => waterStores[storeIndex.value]);
const hasCards = computed(() => draft.value?.lines.some((line) => line.type === 'water_card'));
const needsAddress = computed(() => draft.value?.lines.some((line) => line.type === 'physical'));
const stockByCard = computed(() => Object.fromEntries((draft.value?.lines || [])
  .filter((line) => line.type === 'water_card')
  .map((line) => [line.id, availableWaterCards(selectedStore.value?.id, line.id)])));
onLoad((options) => {
  if (!inDemo()) return;
  const saved = shop.draft();
  if (saved && saved.id === String(options.id || '')) {
    draft.value = saved;
    authOpen.value = !shopAuthorized();
  }
});
onShow(() => {
  if (!inDemo()) return;
  address.value = uni.getStorageSync('liyun:selected-address') || null;
});

function login() {
  if (!inDemo()) return;
  authorizeShop();
  authOpen.value = false;
  toast('本机授权完成');
}
function submit(payNow) {
  if (!inDemo() || !draft.value || busy.value) return;
  if (!shopAuthorized()) { authOpen.value = true; return; }
  try {
    busy.value = true;
    const order = payableShop.submit(draft.value.id, {
      payment: payNow ? payment.value : '', note: note.value.trim(), address: address.value,
      store: hasCards.value ? selectedStore.value : undefined,
      waterCustomerId: hasCards.value ? checkoutWaterCustomer() : undefined,
    });
    if (payNow) toast('模拟支付成功');
    uni.redirectTo({ url: paths.detail + '?id=' + encodeURIComponent(order.id) });
  } catch (error) { toast(error); } finally { busy.value = false; }
}
</script>

<style lang="scss" scoped>
.checkout-address { line-height: 1.6; }
.checkout-line image { height: 112rpx; width: 112rpx; flex-shrink: 0; border-radius: 12rpx; }
.checkout-line-price { font-size: 32rpx; }
.checkout-pay-icon { height: 42rpx; width: 42rpx; border-radius: 11rpx; display: grid; place-items: center; color: white; font-weight: 700; }
.checkout-pay-icon.wechat { background: #087d50; }
.checkout-pay-icon.alipay { background: #1476a1; }
</style>
