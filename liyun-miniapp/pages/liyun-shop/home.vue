<template>
  <view class="reference-home">
    <view class="reference-search" @tap="go(paths.search)">
      <uni-icons type="search" size="16" color="#82878a" />
      <text>搜索桶装水、瓶装水</text>
    </view>

    <view class="billboard">
      <swiper class="home-hero" circular autoplay :interval="4800" :current="slide" @change="slide = $event.detail.current">
        <swiper-item v-for="entry in slides" :key="entry.image">
          <image v-if="!failed[entry.image]" :src="entry.image" mode="aspectFill" class="billboard-image" :aria-label="entry.title" @error="fail(entry.image)" @tap="go(entry.target, entry.params)" />
          <view v-else class="billboard-image home-fallback" @tap="go(entry.target, entry.params)">
            <text>{{ entry.title }}</text><text class="fallback-link">点击查看 ›</text>
          </view>
        </swiper-item>
      </swiper>
      <view class="hero-indicators">
        <button
          v-for="(entry, index) in slides"
          :key="entry.image"
          :aria-label="entry.title"
          class="hero-dot"
          :class="{ current: slide === index }"
          @tap="slide = index"
        />
      </view>
    </view>

    <view class="home-categories">
      <view class="category-tile" @tap="go(paths.catalog, { category: '瓶装水', resetFilters: true })">
        <view>
          <text class="category-title">瓶装水</text>
          <text class="category-copy">天源森泉 天生带甜</text>
          <text class="category-note">随身喝更方便</text>
        </view>
        <image v-if="!failed['bottle-entry.jpg']" class="category-product" :src="art + 'bottle-entry.jpg'" mode="aspectFit" @error="fail('bottle-entry.jpg')" />
        <uni-icons v-else type="right" color="#0d8173" size="18" />
      </view>
      <view class="category-tile" @tap="go(paths.catalog, { category: '桶装水', resetFilters: true })">
        <view>
          <text class="category-title">桶装水</text>
          <text class="category-copy">森林岩隙水 品质更好</text>
          <text class="category-note">家庭／办公优选</text>
        </view>
        <image v-if="!failed['barrel-entry.jpg']" class="category-product" :src="art + 'barrel-entry.jpg'" mode="aspectFit" @error="fail('barrel-entry.jpg')" />
        <uni-icons v-else type="right" color="#0d8173" size="18" />
      </view>
    </view>

    <view class="home-benefits">
      <view class="benefit-tile" @tap="go(paths.member)">
        <text class="benefit-title">加入会员</text>
        <text class="benefit-copy">尊享下单特权</text>
        <view class="benefit-footer"><text>积分抵现 · 生日福利</text><text class="promo-go">GO ›</text></view>
      </view>
      <view class="benefit-tile benefit-rewards" @tap="go(paths.rewards)">
        <text class="benefit-title">积分享兑</text>
        <text class="benefit-copy">多买多省 积分享兑</text>
        <view class="benefit-footer"><text class="promo-go">GO ›</text></view>
      </view>
    </view>

    <view class="home-promo" @tap="go(paths.promotion)">
      <text class="promo-title">我要推广</text>
      <view class="promo-copy"><text class="promo-go">GO ›</text><text>分享给朋友一起省钱喝水</text></view>
    </view>

    <view class="home-water-entry">
      <button @tap="go(paths.tickets)">水票水卡 <text>›</text></button>
      <button @tap="go(paths.water)">社区订水 <text>›</text></button>
    </view>

    <button class="specialty-entry" @tap="go(paths.specialties)">
      <view class="specialty-entry-icon"><uni-icons type="shop" size="23" color="#087969" /></view>
      <view class="specialty-entry-copy">
        <text class="specialty-entry-title">土特产商城</text>
        <text class="specialty-entry-detail">张家界莓茶、蜂蜜、腊味、山珍干货</text>
      </view>
      <uni-icons type="arrowright" size="16" color="#087969" />
    </button>

    <view v-for="group in groups" :key="group.label" class="home-section">
      <view class="series-name" @tap="go(paths.catalog, { query: group.query, resetFilters: true })">
        <text>◈</text> {{ group.label }}
      </view>
      <view class="featured-card" v-if="group.product">
        <image
          v-if="!failed[group.featured]"
          class="featured-image"
          lazy-load
          @error="fail(group.featured)"
          :src="art + group.featured"
          mode="widthFix"
          @tap="openProduct(group.product)"
        />
        <view v-else class="home-fallback featured-fallback" @tap="openProduct(group.product)">{{ group.label }}</view>
        <view class="featured-summary">
          <text class="featured-title" @tap="openProduct(group.product)">{{ group.product.name }}</text>
          <text class="featured-vip">VIP</text>
          <view class="featured-price">
            <text>¥{{ formatPrice(group.product.price) }}</text>
            <view class="featured-cart" aria-label="选择规格" @tap="selectProduct(group.product)">
              <uni-icons type="cart" size="20" color="#f23824" />
            </view>
          </view>
        </view>
      </view>
      <view class="series-products">
        <ProductCard
          v-for="item in group.items"
          :key="item.listingKey || item.id"
          :product="item"
          grid
          reference
          @open="openProduct"
          @sku="selectProduct"
        />
      </view>
    </view>

    <image v-if="!failed.footer" class="brand-footer" lazy-load @error="fail('footer')" :src="art + 'brand-footer.jpg'" mode="widthFix" aria-label="探秘水源" @tap="go(paths.source)" />
    <view class="brand-footnote">天源森泉 · 澧沄臻品</view>

    <view class="fixed-actions">
      <button aria-label="商城客服" @tap="support"><uni-icons type="headphones" size="18" color="#171717" /><text>客服</text></button>
      <button aria-label="购物车" @tap="go(paths.cart)"><uni-icons type="cart" size="18" color="#171717" /><text>购物车</text></button>
    </view>
    <SkuSheet v-if="selected" :product="selected" :open="skuOpen" :initial-spec="initialSpec" @close="skuOpen = false" @add="add" @buy="buy" />
    <AuthSheet :open="authOpen" @close="cancelAuth" @confirm="confirmAuth" />
  </view>
</template>

<script setup>
import { ref } from 'vue';
import { onLoad, onShow, onShareAppMessage } from '@dcloudio/uni-app';
import { pendingPage, receivePromotion } from '../promotion-entry.js';
import ProductCard from './components/ProductCard.vue';
import SkuSheet from './components/SkuSheet.vue';
import AuthSheet from './components/AuthSheet.vue';
import { products } from '@/mock/catalog.js';
import { productOptions, shop } from '@/mock/shop.js';
import { go, paths, support, toast, useShopCheckout } from './shop-ui.js';
import {liveMall} from '../mall-mode.js';

onLoad((query) => receivePromotion(query));
onShow(() => {
  // A configured ordinary HTTPS QR may land on the default tab.
  const page = pendingPage();
  if (page) uni.navigateTo({ url: '/' + page });
});

const art = '/static/liyun/reference-home/';
const slides = [
  { image: art + 'take-zhangjiajie.jpg', title: '带着张家界去见你', target: paths.catalog, params: { resetFilters: true } },
  { image: art + 'deliver-water.jpg', title: '好水直达 轻松订水', target: paths.water },
  { image: art + 'badagongshan.jpg', title: '探秘八大公山', target: paths.source },
];
const slide = ref(0);
const failed = ref({});
function fail(key) { failed.value = { ...failed.value, [key]: true }; }
const selected = ref(null);
const skuOpen = ref(false);
const initialSpec = ref('');
const { authOpen, startCheckout, cancelAuth, confirmAuth } = useShopCheckout();
const product = (id) => products.find((item) => item.id === id);
const formatPrice = (cents) => Number(cents / 100).toLocaleString('zh-CN', { maximumFractionDigits: 2 });

function variant(id, index) {
  const item = product(id);
  const option = productOptions(item)[index];
  return {
    ...item,
    listingKey: `${id}/${option.id}`,
    name: `${option.name} · ${item.name}`,
    price: option.price,
    originalPrice: option.original,
    sourceProduct: item,
    sourceSpec: option.id,
  };
}

const groups = [
  { label: '波浪森林系列', query: 'mL', featured: 'featured-330.jpg', product: variant('bottle-330', 0), items: [
    variant('bottle-520', 0), ...[1, 2, 3].flatMap((index) => [variant('bottle-330', index), variant('bottle-520', index)]),
  ] },
  { label: '我在张家界', query: '500mL', featured: 'featured-500.jpg', product: variant('bottle-500', 2), items: [variant('bottle-500', 3)] },
  { label: '一次性桶装水', query: '桶装水', featured: 'featured-125.jpg', product: variant('barrel-125', 1), items: [variant('barrel-4', 0), variant('barrel-150', 1), variant('barrel-4', 1), variant('barrel-4', 2)] },
];

function openProduct(item) { go(paths.product, { id: item.id, spec: item.sourceSpec }); }
function selectProduct(item) {
  if(liveMall()){go(paths.water);return;}
  selected.value = item.sourceProduct; initialSpec.value = item.sourceSpec; skuOpen.value = true;
}
function add({ product: item, spec, quantity }) {
  try {
    shop.add(item, spec, quantity);
    skuOpen.value = false;
    toast('已加入购物车');
  } catch (error) { toast(error); }
}
function buy(selection) {
  skuOpen.value = false;
  startCheckout(selection);
}
onShareAppMessage(() => ({ title: '天源森泉 · 澧沄臻品', path: paths.home }));
</script>

<style lang="scss" scoped>
.reference-home { min-height: 100vh; background: linear-gradient(#fff 0 96rpx, #d5f5f1 800rpx, #70ccbd 1600rpx, #d8f4ee 100%); color: #172e29; padding-bottom: 120rpx; }
.reference-search { display: flex; align-items: center; justify-content: center; gap: 7rpx; margin: 14rpx 26rpx 17rpx; height: 70rpx; color: #888c90; background: #f2f2f2; border-radius: 44rpx; font-size: 25rpx; }
.billboard { position: relative; }
.home-hero { width: 100%; height: 500rpx; }
.billboard-image { width: 100%; height: 100%; }
.home-fallback { display:flex; flex-direction:column; align-items:center; justify-content:center; color:#00584e; font-size:42rpx; font-weight:700; background:linear-gradient(135deg,#d6f5ff,#b3eddb); }
.fallback-link { font-size:26rpx; font-weight:400; margin-top:18rpx; }
.featured-fallback { height:260rpx; }
.hero-indicators { position: absolute; bottom: 13rpx; left: 50%; transform: translateX(-50%); display: flex; gap: 9rpx; }
.hero-dot { margin: 0; padding: 0; width: 17rpx; height: 4rpx; border-radius: 5rpx; background: #ffffff88; }
.hero-dot::after, .home-water-entry button::after, .fixed-actions button::after, .specialty-entry::after { border: 0; }
.hero-dot.current { background: #fa2e24; }
.home-categories,.home-benefits { display: grid; grid-template-columns: repeat(2,minmax(0,1fr)); gap: 27rpx; margin: 22rpx 18rpx 0; }
.category-tile { display: flex; align-items: center; min-height: 174rpx; justify-content: space-between; padding: 10rpx 13rpx 10rpx 31rpx; border-radius: 22rpx; background: #f0fffc; }
.category-title,.category-note,.category-copy { display: block; }
.category-title { font-size: 36rpx; line-height: 1.3; font-weight: 800; }
.category-copy,.category-note { color: #22987d; font-size: 21rpx; line-height: 1.4; }
.category-note { font-size: 26rpx; }
.category-product { width: 86rpx; height: 150rpx; flex-shrink: 0; }
.benefit-tile { padding: 17rpx 13rpx 16rpx 27rpx; min-height: 159rpx; background: linear-gradient(160deg,#72c88d,#28a59c); color: #fff; border-radius: 18rpx; }
.benefit-title,.benefit-copy { display: block; }
.benefit-title { font-size: 39rpx; font-weight: 700; }
.benefit-copy { font-size: 25rpx; margin: 1rpx 0 23rpx; }
.benefit-footer { display: flex; gap: 6rpx; justify-content: space-between; align-items: center; font-size: 17rpx; }
.benefit-rewards { text-align: right; }
.benefit-rewards .benefit-footer { justify-content: flex-end; }
.promo-go { display: inline-flex; align-items: center; justify-content: center; min-width: 101rpx; border-radius: 18rpx; background: #ffb739; color: #fff; font-size: 19rpx; font-weight: 700; padding: 2rpx 8rpx; }
.home-promo { background: linear-gradient(#6ed5bd,#e7fbf5); margin: 18rpx 18rpx 0; border-radius: 18rpx; padding: 12rpx 31rpx 19rpx; }
.promo-title { font-size: 37rpx; font-weight: 750; }
.promo-copy { display: flex; align-items: center; gap: 12rpx; font-size: 20rpx; }
.home-water-entry { margin: 19rpx 18rpx; display: flex; gap: 17rpx; }
.home-water-entry button { flex: 1; margin: 0; line-height: 65rpx; background: #e4f7ee; color: #126959; font-size: 27rpx; }
.home-water-entry text { margin-left: 5rpx; }
.specialty-entry {
  display: flex;
  align-items: center;
  gap: 18rpx;
  margin: 19rpx 18rpx 0;
  padding: 19rpx 24rpx;
  border-radius: 18rpx;
  background: #f0fffc;
  color: #172e29;
  text-align: left;
  line-height: 1.35;
}
.specialty-entry-icon {
  display: grid;
  place-items: center;
  flex: 0 0 70rpx;
  height: 70rpx;
  border-radius: 20rpx;
  background: #d5f5ed;
}
.specialty-entry-copy { flex: 1; min-width: 0; }
.specialty-entry-title { display: block; font-size: 32rpx; font-weight: 750; }
.specialty-entry-detail { display: block; margin-top: 4rpx; color: #126959; font-size: 23rpx; }
.home-section { padding: 15rpx 27rpx 19rpx; }
.series-name { width: fit-content; border-radius: 25rpx; padding: 8rpx 23rpx; margin: 10rpx auto 25rpx; background: #138575; color: #fff; font-weight: 700; font-size: 27rpx; }
.series-name text { color: #f4c26a; }
.featured-card { overflow: hidden; border-radius: 19rpx; background: #fff; margin: 0 0 16rpx; }
.featured-image,.brand-footer { width: 100%; display: block; }
.featured-summary { padding: 11rpx 18rpx 13rpx; }
.featured-title { display: block; font-size: 25rpx; }
.featured-vip { display: inline-block; margin-top: 7rpx; border-radius: 8rpx; padding: 1rpx 6rpx; background: #4b342b; font-size: 18rpx; color: #ffe6af; }
.featured-price { display: flex; justify-content: space-between; align-items: center; margin-top: 14rpx; color: #f23824; font-weight: 700; }
.featured-cart { padding: 6rpx 12rpx; }
.series-products { display: grid; grid-template-columns: repeat(2,minmax(0,1fr)); gap: 16rpx; }
.brand-footnote { text-align: center; color: #408477; font-size: 23rpx; padding: 26rpx 0; }
.fixed-actions { position: fixed; z-index: 8; right: 28rpx; bottom: calc(175rpx + env(safe-area-inset-bottom)); display: flex; flex-direction: column; gap: 13rpx; }
.fixed-actions button { width: 91rpx; height: 91rpx; display: flex; flex-direction: column; justify-content: center; align-items: center; gap: 3rpx; padding: 0; margin: 0; font-size: 18rpx; line-height: 1.1; border-radius: 50%; background: #fff; color: #161616; box-shadow: 0 5rpx 18rpx #1852441a; }
</style>
