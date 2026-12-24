<template>
  <view class="ly-page ly-reference ly-cart" :class="{ 'ly-cart-empty': !lines.length, 'cart-discount-open': discountOpen }">
    <template v-if="lines.length">
      <view class="cart-shop ly-between">
        <view class="ly-row ly-gap"><uni-icons type="shop" size="18" color="#343434" /><text>澧沄臻品官方商城</text></view>
        <text class="cart-edit" @tap="editing = !editing">{{ editing ? '完成' : '编辑' }}</text>
      </view>
      <view v-for="line in visibleLines" :key="line.key" class="cart-item ly-row ly-gap">
        <view class="ly-check" :class="{ 'ly-checked': line.selected }" aria-label="选择商品" @tap="toggle(line)"><text v-if="line.selected">✓</text></view>
        <image v-if="line.image" class="cart-thumbnail" :src="line.image" mode="aspectFill" @tap="go(paths.product, { id: line.id })" />
        <view class="ly-grow">
          <view class="ly-clip ly-strong cart-title" @tap="go(paths.product, { id: line.id })">{{ line.name }}</view>
          <text class="ly-muted">{{ line.spec }}</text>
          <view class="ly-between cart-item-bottom">
            <view class="cart-pricing">
              <text v-if="line.display.discount" class="cart-member">会员价</text>
              <view><text class="ly-price cart-price"><text class="ly-yuan">¥</text>{{ priceText(line.display.price) }}</text>
                <text v-if="line.display.discount" class="ly-original">¥{{ priceText(line.display.original) }}</text></view>
            </view>
            <SuNumberBox :model-value="line.quantity" :min="1" :max="lineQuantityLimit(line)" @change="quantity(line, $event)" />
          </view>
        </view>
      </view>
      <view class="ly-dock cart-dock ly-between ly-gap">
        <view class="ly-row cart-select-all" @tap="selectAll">
          <view class="ly-check" :class="{ 'ly-checked': allSelected }"><text v-if="allSelected">✓</text></view><text>全选</text>
        </view>
        <button v-if="editing" class="ly-button ly-button-outline cart-action" :disabled="!totals.count" @tap="remove">删除</button>
        <template v-else>
          <view class="ly-grow cart-amount">
            <view class="ly-row ly-gap"><text>合计</text><text class="ly-price cart-total"><text class="ly-yuan">¥</text>{{ priceText(totals.amount) }}</text></view>
            <text v-if="totals.count" class="ly-muted cart-discount" @tap="discountOpen = true">预计优惠 ¥{{ priceText(totals.discount) }} 明细 ⌃</text>
          </view>
          <button class="ly-button cart-action" :disabled="!totals.count" @tap="checkout">去结算（{{ totals.count }}）</button>
        </template>
      </view>
    </template>
    <view v-else class="cart-empty-state">
      <image src="/pages/liyun-shop/flow/static/reference-shop/empty-cart.jpg" mode="aspectFit" />
      <text>暂无商品加入购物车，快去选购</text>
      <button class="ly-button ly-button-outline" @tap="go(paths.catalog)">去逛逛</button>
    </view>

    <view class="cart-navigation">
      <view v-for="item in navigation" :key="item.path" class="cart-navigation-item" @tap="go(item.path)">
        <image :src="item.icon" mode="aspectFit" /><text>{{ item.label }}</text>
      </view>
    </view>

    <SuPopup :show="discountOpen" type="bottom" :round="10" :z-index="2000" background-color="#ffffff" mask-background-color="rgba(0,0,0,.64)" @close="discountOpen = false">
      <view class="ly-sheet cart-discount-sheet">
        <view class="cart-discount-top">
          <text class="ly-subtitle">优惠明细</text>
          <view class="ly-close" @tap="discountOpen = false"><uni-icons type="closeempty" size="20" color="#627976" /></view>
          <text class="ly-muted">实际优惠金额请以下单页为准</text>
        </view>
        <view class="ly-between ly-detail-row"><text>商品金额</text><text>¥{{ priceText(totals.original) }}</text></view>
        <view class="ly-between ly-detail-row"><text>会员优惠</text><text class="cart-discount-value">－¥{{ priceText(totals.discount) }}</text></view>
        <view class="ly-between ly-detail-row"><text>实付金额</text><text class="ly-price"><text class="ly-yuan">¥</text>{{ priceText(totals.amount) }}</text></view>
      </view>
    </SuPopup>
    <AuthSheet :open="authOpen" @close="cancelAuth" @confirm="confirmAuth" />
  </view>
</template>

<script setup>
import SuPopup from '@/sheep/ui/su-popup/su-popup.vue';
import { computed, ref } from 'vue';
import { onShow } from '@dcloudio/uni-app';
import { cartLinePricing, priceText, productImage, shop } from '@/mock/shop.js';
import SuNumberBox from '@/sheep/ui/su-number-box/su-number-box.vue';
import AuthSheet from '../components/AuthSheet.vue';
import { go, paths, toast, useShopCheckout } from '../shop-ui.js';

const lines = ref([]);
const totals = ref(shop.totals());
const editing = ref(false);
const discountOpen = ref(false);
const { authOpen, startCheckout, cancelAuth, confirmAuth } = useShopCheckout();
const navigation = [
  { label: '首页', path: paths.home, icon: '/static/liyun/tabs/home-reference.png' },
  { label: '订水商城', path: paths.waterShop, icon: '/static/liyun/tabs/catalog-reference.png' },
  { label: '臻品商城', path: paths.market, icon: '/static/liyun/tabs/discover-mascot.png' },
  { label: '会员中心', path: paths.member, icon: '/static/liyun/tabs/membership-reference.png' },
  { label: '我的', path: paths.profile, icon: '/static/liyun/tabs/profile-reference.png' },
];
const visibleLines = computed(() => lines.value.map((line) => ({ ...line, image: productImage(line), display: cartLinePricing(line) })));
const allSelected = computed(() => lines.value.length > 0 && lines.value.every((line) => line.selected));

function reload() { lines.value = shop.cart(); totals.value = shop.totals(); }
onShow(reload);
function toggle(line) { shop.setSelected(line.key, !line.selected); reload(); }
function selectAll() { shop.selectAll(!allSelected.value); reload(); }

function lineQuantityLimit(line) {
  const reserved = lines.value.filter((item) => item.id === line.id && item.key !== line.key)
    .reduce((total, item) => total + item.quantity, 0);
  return Math.max(1, Math.min(line.stock - reserved, line.skuStock ?? line.stock));
}
function quantity(line, value) {
  try { shop.setQuantity(line.key, Number(value)); } catch (error) { toast(error); }
  reload();
}
function remove() {
  uni.showModal({
    title: '删除商品', content: '移除选中的购物车商品？',
    success(result) { if (result.confirm) { shop.removeSelected(); reload(); } },
  });
}
function checkout() {
  if (!totals.value.count) return;
  discountOpen.value = false;
  startCheckout();
}
</script>

<style lang="scss" scoped>
.ly-cart { padding-bottom: 226rpx; background: #f3f3f3; }
.ly-cart-empty { background: #fff; }
.cart-shop { padding: 21rpx 28rpx; margin-bottom: 18rpx; background: #fff; border: 0; }
.cart-edit { padding: 7rpx 0 7rpx 20rpx; color: #444; font-size: 25rpx; }
.cart-item { padding: 38rpx 28rpx; background: #fff; border-bottom: 1rpx solid #f1f1f1; }
.cart-thumbnail { width: 178rpx; height: 178rpx; border-radius: 15rpx; flex: 0 0 178rpx; }
.cart-title { font-size: 27rpx; font-weight: 500; }
.cart-item-bottom { margin-top: 12rpx; gap: 5rpx; }
.cart-pricing { min-width: 0; }
.cart-member { color: #ed563e; background: #fef4ef; padding: 1rpx 8rpx; font-size: 20rpx; border-radius: 6rpx; }
.cart-pricing .ly-original { font-size: 19rpx; margin-left: 6rpx; }
.cart-price { font-size: 34rpx; white-space: nowrap; }
.cart-dock { bottom: calc(96rpx + env(safe-area-inset-bottom)); padding: 14rpx 28rpx 36rpx; border-top: 1rpx solid #f1f1f1; }
.cart-select-all { gap: 8rpx; font-size: 23rpx; }
.cart-amount { margin-left: 16rpx; text-align: right; }
.cart-amount .ly-row { justify-content: flex-end; }
.cart-total { font-size: 33rpx; white-space: nowrap; }
.cart-discount { font-size: 20rpx; color: #ee3924; }
.cart-action { padding: 0 18rpx; white-space: nowrap; }
.cart-discount-sheet { min-height: 64vh; }
.cart-discount-open .cart-dock, .cart-discount-open .cart-navigation { z-index: 2100; }
.cart-discount-top { text-align: center; position: relative; display: grid; gap: 8rpx; margin-bottom: 30rpx; }
.cart-discount-top .ly-close { position: absolute; right: 0; top: -10rpx; }
.cart-discount-value { color: #ed3520; }
.cart-empty-state { display: grid; justify-items: center; gap: 24rpx; padding: 315rpx 23rpx 40rpx; color: #777; font-size: 27rpx; }
.cart-empty-state image { width: 210rpx; height: 210rpx; }
.cart-empty-state button { color: #555; border-color: #bfbfbf; min-height: 55rpx; font-size: 24rpx; }
.cart-navigation { position: fixed; inset: auto 0 0; z-index: 10; display: grid; grid-template-columns: repeat(5,minmax(0,1fr)); min-height: 96rpx; padding: 9rpx 0 calc(9rpx + env(safe-area-inset-bottom)); border-top: 1rpx solid #f1f1f1; background: #fff; }
.cart-navigation-item { display: grid; justify-items: center; align-content: center; gap: 8rpx; color: #626262; font-size: 19rpx; }
.cart-navigation-item image { width: 40rpx; height: 40rpx; }
</style>
