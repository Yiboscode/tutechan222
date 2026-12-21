<template>
  <view class="ly-page specialty-home">
    <view class="home-toolbar">
      <button class="home-search" @tap="go(paths.search)">
        <uni-icons type="search" size="18" color="#55776f" />
        <text>搜莓茶、蜂蜜、土家腊味</text>
      </button>
      <button class="home-cart" aria-label="购物车" @tap="go(paths.cart)">
        <uni-icons type="cart" size="23" color="#0a7666" />
        <text v-if="cartCount" class="cart-count">{{ cartCount > 99 ? '99+' : cartCount }}</text>
      </button>
    </view>

    <view class="home-banner">
      <swiper
        class="home-hero"
        circular
        autoplay
        :interval="6000"
        :current="slide"
        @change="slide = $event.detail.current"
      >
        <swiper-item v-for="entry in slides" :key="entry.title">
          <view v-if="entry.guarantee" class="hero-slide guarantee" @tap="go(paths.support)">
            <image class="hero-image" :src="entry.image" mode="aspectFill" />
            <image class="guarantee-mascot" src="/static/liyun/figma/hello.png" mode="aspectFit" />
            <view class="guarantee-caption"><text>{{ entry.title }}</text><text>{{ entry.subtitle }}</text><text class="guarantee-note">活动示例</text></view>
          </view>
          <view v-else class="hero-slide" :class="{ 'hero-tea': entry.query }" @tap="browse(entry.query)">
            <image class="hero-image" :src="entry.image" mode="aspectFill" />
            <view class="hero-shade" />
            <view class="hero-caption">
              <text class="hero-title">{{ entry.title }}</text>
              <text class="hero-copy">{{ entry.subtitle }}</text>
              <text class="hero-link">{{ entry.action }} <uni-icons type="arrowright" size="10" color="#07574e" /></text>
            </view>
          </view>
        </swiper-item>
      </swiper>
      <view class="hero-indicators">
        <button
          v-for="(entry, index) in slides"
          :key="entry.title"
          class="hero-dot"
          :class="{ 'hero-dot-active': slide === index }"
          :aria-label="entry.title"
          @tap="slide = index"
        ><view /></button>
      </view>
    </view>

    <view class="home-shortcuts">
      <button
        v-for="item in shortcuts"
        :key="item.label"
        class="shortcut"
        @tap="item.path ? go(item.path) : browse(item.query)"
      >
        <view class="shortcut-icon" :class="item.tone">
          <uni-icons :type="item.icon" size="21" color="inherit" />
        </view>
        <text>{{ item.label }}</text>
      </button>
    </view>

    <view class="home-benefits">
      <button class="home-benefit benefit-coupon" @tap="go(coupons, { tab: 'coupons' })">
        <uni-icons type="wallet" size="22" color="#ad432f" />
        <text class="benefit-label">我的优惠券</text>
        <uni-icons type="arrowright" size="12" color="#ad432f" />
      </button>
      <button class="home-benefit benefit-points" @tap="go(paths.rewards)">
        <uni-icons type="gift" size="22" color="#0a7666" />
        <text class="benefit-label">积分享兑</text>
        <uni-icons type="arrowright" size="12" color="#0a7666" />
      </button>
    </view>

    <view class="home-section">
      <view class="section-heading">
        <text class="ly-title">特产推荐</text>
        <button class="home-more" @tap="browse()">
          查看全部 <uni-icons type="arrowright" size="12" color="#55776f" />
        </button>
      </view>
      <view class="home-products">
        <ProductCard
          v-for="item in specialties"
          :key="item.id"
          :product="item"
          grid
          reference
          @open="openProduct"
          @sku="selectProduct"
        />
      </view>
    </view>

    <view class="home-section">
      <view class="section-heading"><text class="ly-title">便捷服务</text></view>
      <view class="home-services">
        <button v-for="item in services" :key="item.label" @tap="go(item.path)">
          <uni-icons :type="item.icon" size="19" color="#0a7666" />
          <text>{{ item.label }}</text>
        </button>
      </view>
    </view>

    <SkuSheet
      v-if="selected"
      :product="selected"
      :open="skuOpen"
      @close="skuOpen = false"
      @add="add"
      @buy="buy"
    />
    <AuthSheet :open="authOpen" @close="cancelAuth" @confirm="confirmAuth" />
  </view>
</template>

<script setup>
import { ref } from 'vue';
import { liveMall } from '../../mall-mode.js';
import { onShareAppMessage, onShow } from '@dcloudio/uni-app';
import { products } from '@/mock/catalog.js';
import { shop } from '@/mock/shop.js';
import ProductCard from '../components/ProductCard.vue';
import SkuSheet from '../components/SkuSheet.vue';
import AuthSheet from '../components/AuthSheet.vue';
import { go, paths, toast, useShopCheckout } from '../shop-ui.js';

const coupons = '/pages/liyun-account/extra/assets';
const slides = [
  ...(!liveMall() ? [{
    image: '/static/liyun/figma/tea-leaves.jpg', guarantee: true,
    title: '假一赔十', subtitle: '发现假货平台直赔',
  }] : []),
  {
    image: '/pages/liyun-shop/flow/static/specialty-home/zhangjiajie.jpg',
    title: '张家界土特产',
    subtitle: '山里好茶 · 土家风味',
    action: '逛特产',
  },
  {
    image: '/static/liyun/specialty/green-tea.jpg',
    title: '山里好茶',
    subtitle: '高山莓茶 · 山野绿茶',
    action: '挑好茶',
    query: '茶',
  },
];
const shortcuts = [
  { label: '茶饮', icon: 'star', tone: 'mint', query: '茶' },
  { label: '蜂蜜', icon: 'heart', tone: 'honey', query: '蜂蜜' },
  { label: '腊味', icon: 'fire', tone: 'coral', query: '腊味' },
  { label: '山珍干货', icon: 'bars', tone: 'mint', query: '干货' },
  { label: '全部特产', icon: 'shop', tone: 'mint' },
  { label: '我的订单', icon: 'list', tone: 'coral', path: paths.orders },
  { label: '收货地址', icon: 'location', tone: 'mint', path: paths.addresses },
  { label: '会员中心', icon: 'contact', tone: 'honey', path: paths.member },
];
const services = [
  { label: '社区订水', icon: 'home', path: paths.water },
  { label: '水票水卡', icon: 'wallet', path: paths.tickets },
  { label: '商城客服', icon: 'headphones', path: paths.support },
];
const featuredIds = ['berry-tea', 'specialty-mountain-honey', 'specialty-tujia-bacon', 'specialty-dried-shiitake'];
const specialties = products.filter((item) => featuredIds.includes(item.id));
const slide = ref(0);
const cartCount = ref(0);
const selected = ref(null);
const skuOpen = ref(false);
const { authOpen, startCheckout, cancelAuth, confirmAuth } = useShopCheckout();

function browse(query = '') {
  go(paths.catalog, { category: '特产', query, resetFilters: true });
}

function refreshCart() {
  cartCount.value = shop.cart().reduce((count, line) => count + line.quantity, 0);
}

function openProduct(item) {
  go(paths.product, { id: item.id });
}

function selectProduct(item) {
  selected.value = item;
  skuOpen.value = true;
}

function add({ product, spec, quantity }) {
  try {
    shop.add(product, spec, quantity);
    refreshCart();
    skuOpen.value = false;
    toast('已加入购物车');
  } catch (error) {
    toast(error);
  }
}

function buy(selection) {
  skuOpen.value = false;
  startCheckout(selection);
}

onShow(refreshCart);
onShareAppMessage(() => ({ title: '澧沄臻品 · 张家界土特产', path: paths.specialties }));
</script>

<style lang="scss" scoped>
.specialty-home {
  background: #f2f7f6;
  padding-bottom: 42rpx;
  // #ifdef H5
  padding-bottom: calc(42rpx + var(--window-bottom, 50px));
  // #endif
}

.specialty-home button::after {
  border: 0;
}

.home-toolbar {
  display: flex;
  align-items: center;
  gap: 14rpx;
  padding: 10rpx 22rpx 14rpx;
  background: #fff;
}

.home-search,
.home-cart {
  display: flex;
  align-items: center;
  margin: 0;
  height: 66rpx;
  line-height: 1.3;
}

.home-search {
  flex: 1;
  min-width: 0;
  gap: 12rpx;
  padding: 0 20rpx;
  border-radius: 40rpx;
  background: #f0f5f3;
  color: #55776f;
  text-align: left;
  font-size: 26rpx;
}

.home-cart {
  position: relative;
  justify-content: center;
  flex: 0 0 66rpx;
  padding: 0;
  overflow: visible;
  background: #fff;
}

.cart-count {
  position: absolute;
  top: 3rpx;
  right: -1rpx;
  min-width: 30rpx;
  padding: 2rpx 5rpx;
  border: 2rpx solid #fff;
  border-radius: 24rpx;
  box-sizing: border-box;
  background: #ef351f;
  color: #fff;
  font-size: 19rpx;
  font-weight: 700;
}

.home-banner {
  position: relative;
  margin: 16rpx 22rpx 0;
}

.home-hero {
  height: 308rpx;
  overflow: hidden;
  border-radius: 20rpx;
}

.hero-slide,
.hero-image,
.hero-shade {
  width: 100%;
  height: 100%;
}

.hero-slide {
  position: relative;
  background: #145449;
}

.hero-image,
.hero-shade {
  position: absolute;
  top: 0;
  right: 0;
}

.guarantee-mascot { position: absolute; left: 0; bottom: 0; width: 48%; height: 100%; }
.guarantee-caption { position: absolute; right: 6%; top: 18%; display: flex; flex-direction: column; align-items: center; color: #b61e13; font-size: 30rpx; padding: 12rpx 20rpx; background: rgba(255,255,231,.88); border-radius: 20rpx; }
.guarantee-caption text:first-child { font-size: 46rpx; font-weight: 800; }
.guarantee-note { color: #566439; margin-top: 8rpx; font-size: 20rpx; }
.hero-shade {
  background: linear-gradient(90deg, #073e37 0%, #073e37d9 30%, #0b463e24 78%);
}

.hero-tea {
  background: #e6f3ee;
}

.hero-tea .hero-image {
  width: 60%;
}

.hero-tea .guarantee-mascot { position: absolute; left: 0; bottom: 0; width: 48%; height: 100%; }
.guarantee-caption { position: absolute; right: 6%; top: 18%; display: flex; flex-direction: column; align-items: center; color: #b61e13; font-size: 30rpx; padding: 12rpx 20rpx; background: rgba(255,255,231,.88); border-radius: 20rpx; }
.guarantee-caption text:first-child { font-size: 46rpx; font-weight: 800; }
.guarantee-note { color: #566439; margin-top: 8rpx; font-size: 20rpx; }
.hero-shade {
  background: linear-gradient(90deg, #e6f3ee 34%, #e6f3eecc 48%, #e6f3ee00 66%);
}

.hero-caption {
  position: absolute;
  top: 50%;
  left: 28rpx;
  transform: translateY(-50%);
  color: #fff;
}

.hero-tea .hero-caption {
  color: #07574e;
}

.hero-title, .hero-copy {
  display: block;
}

.hero-title {
  font-size: 48rpx;
  font-weight: 800;
  line-height: 1.18;
}

.hero-copy {
  margin-top: 12rpx;
  font-size: 25rpx;
  line-height: 1.3;
}

.hero-link {
  display: inline-flex;
  align-items: center;
  gap: 5rpx;
  margin-top: 28rpx;
  padding: 0 17rpx;
  border-radius: 30rpx;
  background: #e6f3ee;
  color: #07574e;
  line-height: 50rpx;
  font-size: 23rpx;
  font-weight: 650;
}

.hero-tea .hero-link {
  background: #fff;
}

.hero-indicators {
  position: absolute;
  right: 15rpx;
  bottom: 12rpx;
  display: flex;
  gap: 4rpx;
  padding: 0 6rpx;
  border-radius: 28rpx;
  background: #0c3a36b3;
}

.hero-dot {
  display: flex;
  align-items: center;
  justify-content: center;
  width: 38rpx;
  height: 33rpx;
  margin: 0;
  padding: 0;
  background: transparent;
}

.hero-dot view {
  width: 8rpx;
  height: 8rpx;
  border-radius: 10rpx;
  background: #ffffff80;
}

.hero-dot-active view {
  width: 22rpx;
  background: #fff;
}

.home-shortcuts {
  display: grid;
  grid-template-columns: repeat(4, minmax(0, 1fr));
  gap: 8rpx 0;
  margin: 16rpx 22rpx 0;
  padding: 12rpx 6rpx;
  border-radius: 18rpx;
  background: #fff;
}

.shortcut {
  display: flex;
  flex-direction: column;
  align-items: center;
  gap: 8rpx;
  width: 100%;
  margin: 0;
  padding: 7rpx 1rpx;
  background: #fff;
  color: #183b37;
  line-height: 1.28;
  font-size: 24rpx;
}

.shortcut-icon {
  display: grid;
  place-items: center;
  width: 60rpx;
  height: 60rpx;
  border-radius: 21rpx;
}

.mint {
  background: #e6f3ee;
  color: #0a7666;
}

.honey {
  background: #f7efdf;
  color: #8a5e26;
}

.coral {
  background: #fcece6;
  color: #ad432f;
}

.home-benefits {
  display: grid;
  grid-template-columns: repeat(2, minmax(0, 1fr));
  gap: 12rpx;
  margin: 15rpx 22rpx 0;
}

.home-benefit {
  display: flex;
  align-items: center;
  gap: 10rpx;
  width: 100%;
  min-height: 78rpx;
  margin: 0;
  padding: 0 16rpx;
  border-radius: 15rpx;
  line-height: 1.25;
  font-weight: 650;
  font-size: 25rpx;
}

.benefit-label {
  flex: 1;
  text-align: left;
}

.benefit-coupon {
  background: #f9eee9;
  color: #8e3b2a;
}

.benefit-points {
  background: #e2f1eb;
  color: #07574e;
}

.home-section {
  margin: 22rpx 22rpx 0;
}

.section-heading {
  display: flex;
  align-items: center;
  justify-content: space-between;
  min-height: 46rpx;
  margin-bottom: 12rpx;
}

.home-more {
  display: flex;
  align-items: center;
  gap: 4rpx;
  margin: 0;
  padding: 12rpx 0 12rpx 12rpx;
  background: transparent;
  color: #55776f;
  line-height: 1.3;
  font-size: 24rpx;
}

.home-products {
  --ly-money: #ef351f;
  display: grid;
  grid-template-columns: repeat(2, minmax(0, 1fr));
  gap: 14rpx;
}

.home-services {
  display: grid;
  grid-template-columns: repeat(3, minmax(0, 1fr));
  padding: 4rpx;
  border-radius: 16rpx;
  background: #fff;
}

.home-services button {
  display: flex;
  justify-content: center;
  align-items: center;
  gap: 6rpx;
  width: 100%;
  min-height: 76rpx;
  margin: 0;
  padding: 0 3rpx;
  background: #fff;
  color: #183b37;
  font-size: 24rpx;
  line-height: 1.25;
}
</style>
