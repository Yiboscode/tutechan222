<template>
  <view class="reference-home">
    <view class="store-header" :style="safeHeader">首页</view>
    <view class="search-band">
      <button class="reference-search" aria-label="搜索商品" @tap="go(paths.search)">
        <uni-icons type="search" size="16" color="#7f8786" />
        <text>搜索桶装水、瓶装水</text>
      </button>
    </view>

    <button class="home-hero" aria-label="澧沄臻品，福利多多，优惠多多，立即开通会员" @tap="go(paths.member)">
      <image class="member-banner" src="/static/liyun/figma/member-wave.jpg" mode="scaleToFill" />
    </button>

    <view class="store-body">
      <view class="benefits">
        <button class="benefit member-strip" @tap="go(paths.member)">
          <text class="benefit-title">加入会员</text>
          <text class="benefit-detail">尊享下单特权</text>
          <text class="benefit-note">{{ connected ? '水票余额　赠水权益' : '积分抵现　生日福利' }}</text>
          <view class="benefit-action">
            <image class="happy-dragon" src="/static/liyun/figma/hello.png" mode="aspectFit" />
            <text class="go-pill">GO ›</text>
          </view>
        </button>
        <button class="benefit entry-rewards" @tap="go(connected ? paths.member : paths.rewards)">
          <text class="benefit-title">{{ connected ? '赠水进度' : '积分享兑' }}</text>
          <text class="benefit-detail">多买多省</text>
          <text class="benefit-detail">{{ connected ? '查看赠水' : '积分享兑' }}</text>
          <view class="benefit-action">
            <image class="happy-dragon" src="/static/liyun/figma/hello.png" mode="aspectFit" />
            <text class="go-pill">GO ›</text>
          </view>
        </button>
      </view>

      <button class="home-promo" @tap="go(paths.promotion)">
        <view class="promo-copy">
          <text class="promo-title">我要推广</text>
          <text class="promo-subtitle">分享给朋友一起省钱喝水</text>
        </view>
        <view class="promo-action">
          <text>健康生活 • 从水开始</text>
          <text class="go-pill">GO ›</text>
        </view>
      </button>

      <view class="shop-shortcuts">
        <view class="home-water-entry">
          <button class="shortcut entry-tickets" @tap="go(paths.tickets)">水票水卡 ›</button>
          <button class="shortcut entry-water" @tap="go(paths.water)">社区订水 ›</button>
        </view>
        <button class="specialty-entry" @tap="go(paths.market)">
          <view class="shop-symbol"><uni-icons type="shop" size="21" color="#117f68" /></view>
          <view class="market-copy">
            <text class="market-title">澧沄臻品商城</text>
            <text class="market-detail">张家界莓茶、蜂蜜、腊味、山珍干货</text>
          </view>
        </button>
        <view class="fixed-actions">
          <button class="tool action-support" aria-label="商城客服" @tap="support">
            <uni-icons type="headphones" size="18" color="#171f1e" />
            <text>客服</text>
          </button>
          <button class="tool action-cart" aria-label="购物车" @tap="go(paths.cart)">
            <uni-icons type="cart" size="18" color="#171f1e" />
            <text>购物车</text>
            <text v-if="cartCount" class="cart-quantity">{{ cartCount > 99 ? '99+' : cartCount }}</text>
          </button>
        </view>
      </view>
      <HomeVideos ref="videos" />
    </view>

    <view v-if="connected" class="home-section online-picks">
      <view class="series-name" @tap="go(paths.catalog)"><view class="series-bar" />{{ heading }}</view>
      <view v-if="loading" class="pick-hint">正在更新商品…</view>
      <view v-else-if="notice" class="pick-hint" @tap="refreshPicks">{{ notice }} · 点此重试</view>
      <view v-else-if="!picks.length" class="pick-hint" @tap="go(paths.catalog)">暂无推荐，浏览全部商品 ›</view>
      <view v-else class="series-products">
        <view v-for="item in picks" :key="item.id" class="featured-card" @tap="openPick(item)">
          <image v-if="item.cover && !failed[item.cover]" class="pick-image" :src="item.cover" mode="aspectFill" @error="fail(item.cover)" />
          <view v-else class="pick-placeholder">暂无图片</view>
          <view class="featured-summary">
            <text class="featured-title">{{ item.name }}</text>
            <view class="featured-price">
              <text>¥{{ formatPrice(item.price_cents) }}</text><text class="pick-state">{{ item.stock ? '查看 ›' : '售罄' }}</text>
            </view>
          </view>
        </view>
      </view>
      <button class="more-picks" @tap="go(paths.catalog)">浏览全部商品 ›</button>
    </view>

    <template v-else>
      <view v-for="(group, index) in groups" :key="group.label" class="home-section">
        <view class="series-name" @tap="go(paths.catalog, { query: group.query, resetFilters: true })">
          <view class="series-bar" />{{ index ? group.label : '健康好水推荐' }}
          <view class="series-more">查看全部<uni-icons type="right" size="13" color="#526e65" /></view>
        </view>
        <view class="featured-card spotlight" v-if="group.product" @tap="openProduct(group.product)">
          <image
            v-if="!failed[group.featured]"
            class="featured-image"
            lazy-load
            @error="fail(group.featured)"
            :src="art + group.featured"
            mode="aspectFill"
          />
          <view v-else class="home-fallback featured-fallback">{{ group.label }}</view>
          <view class="featured-summary">
            <text class="featured-title">{{ group.product.name }}</text>
            <text class="featured-vip" v-if="group.product.originalPrice > group.product.price">会员价</text>
            <view class="featured-price">
              <text>¥{{ formatPrice(group.product.price) }}</text>
              <view class="featured-cart" role="button" aria-label="选择规格" @tap.stop="selectProduct(group.product)">
                <uni-icons type="cart" size="19" color="#ffffff" />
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
            @open="openProduct"
            @sku="selectProduct"
          />
        </view>
      </view>
    </template>
    <view class="brand-footnote" @tap="go(paths.source)">
      <image class="brand-avatar" src="/static/liyun/figma/spring-mascot.jpg" mode="aspectFill" />
      <text>澧沄臻品 · 探秘水源 ›</text>
    </view>

    <SkuSheet v-if="selected" :product="selected" :open="skuOpen" :initial-spec="initialSpec" @close="skuOpen = false" @add="add" @buy="buy" />
    <AuthSheet :open="authOpen" @close="cancelAuth" @confirm="confirmAuth" />
  </view>
</template>

<script setup>
import { ref } from 'vue';
import { onHide, onLoad, onShow, onShareAppMessage } from '@dcloudio/uni-app';
import { pendingPage, receivePromotion } from '../promotion-entry.js';
import HomeVideos from './components/HomeVideos.vue';
import ProductCard from './components/ProductCard.vue';
import SkuSheet from './components/SkuSheet.vue';
import AuthSheet from './components/AuthSheet.vue';
import { products } from '@/mock/catalog.js';
import { productOptions, shop } from '@/mock/shop.js';
import { go, paths, support, toast, useShopCheckout } from './shop-ui.js';
import { liveMall } from '../mall-mode.js';
import { configured, hasSession, serverRequest } from '../mall-client.js';
import { catalogImage, loadCatalog } from './live-catalog.js';

const connected = ref(false);
const loading = ref(false);
const notice = ref('');
const heading = ref('');
const picks = ref([]);
let generation = 0;
const videos = ref(null);
onHide(() => {
  generation++;
  videos.value?.stop();
});
async function refreshPicks() {
  const current = ++generation;
  connected.value = liveMall();
  picks.value = [];
  notice.value = '';
  if (!connected.value) return;
  const signedIn = hasSession();
  heading.value = signedIn ? '健康好水推荐' : '产地好物推荐';
  loading.value = true;
  try {
    const result = await loadCatalog(serverRequest, { kind: signedIn ? 'water' : 'goods', size: 4 });
    if (current !== generation || signedIn !== hasSession()) return;
    picks.value = result.items.slice(0, 4).map(item => ({ ...item, cover: catalogImage(item, configured) }));
  } catch (error) {
    if (current === generation) notice.value = error.status === 401 ? '登录已过期' : '商品加载失败';
  } finally {
    if (current === generation) loading.value = false;
  }
}
function openPick(item) {
  go(item.kind === 'water' ? paths.water : paths.product, { productId: item.id });
}

onLoad((query) => receivePromotion(query));
onShow(() => {
  // A configured ordinary HTTPS QR may land on the default tab.
  const page = pendingPage();
  if (page) uni.navigateTo({ url: '/' + page });
  else {
    syncCartCount();
    refreshPicks();
  }
});

const safeHeader = ref({});
// #ifdef MP-WEIXIN
const capsule = uni.getMenuButtonBoundingClientRect();
safeHeader.value = {
  paddingTop: Math.max(0, (capsule.top || 24) + ((capsule.height || 32) - 44) / 2) + 'px',
};
// #endif

const cartCount = ref(0);
function syncCartCount() {
  cartCount.value = liveMall() ? 0 : shop.cart().reduce((sum, row) => sum + row.quantity, 0);
}

const art = '/static/liyun/reference-home/';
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
    syncCartCount();
    skuOpen.value = false;
    toast('已加入购物车');
  } catch (error) { toast(error); }
}
function buy(selection) {
  skuOpen.value = false;
  startCheckout(selection);
}
onShareAppMessage(() => ({ title: '澧沄臻品商城', path: paths.home }));
</script>

<style lang="scss" scoped>
.reference-home {
  min-height: 100vh;
  padding-bottom: calc(44rpx + env(safe-area-inset-bottom));
  background: #eff9f6;
  color: #132d2a;
  font-family: -apple-system, BlinkMacSystemFont, 'PingFang SC', 'Microsoft YaHei', sans-serif;
}
.reference-home button {
  box-sizing: border-box;
  padding: 0;
  margin: 0;
  border: none;
  background: none;
  line-height: 1.4;
  color: inherit;
  border-radius: 0;
}
.reference-home button::after { border: none; }
.reference-home button:active { opacity: .82; }
.store-header {
  position: sticky;
  top: 0;
  z-index: 9;
  padding-top: var(--status-bar-height, env(safe-area-inset-top));
  background: white;
  color: #101513;
  line-height: 44px;
  font-size: 17px;
  font-weight: 700;
  text-align: center;
  box-shadow: 0 4rpx 12rpx #10382f07;
}
.search-band { background: white; padding: 16rpx 30rpx; }
.reference-home .reference-search {
  display: flex;
  align-items: center;
  justify-content: center;
  gap: 6rpx;
  height: 68rpx;
  font-size: 25rpx;
  background: #f4f5f5;
  color: #727b79;
  border-radius: 38rpx;
}
.reference-home .home-hero, .member-banner { display: block; width: 100%; height: 500rpx; }
.store-body {
  padding: 32rpx 18rpx 38rpx;
  background: linear-gradient(180deg, #e8f9f5 0, #bdeee3 330rpx, #86d9c8 760rpx, #71cebd 100%);
}
.benefits, .home-water-entry { display: flex; gap: 24rpx; }
.reference-home .benefit {
  position: relative;
  flex: 1;
  min-width: 0;
  height: 192rpx;
  padding: 19rpx 0 0 25rpx;
  color: white;
  border-radius: 18rpx;
  text-align: left;
  background: linear-gradient(155deg, #66c698 0%, #47b792 47%, #27a496 100%);
  text-shadow: 0 2rpx 6rpx #065c4e47;
}
.benefit-title, .benefit-detail, .benefit-note { display: block; }
.benefit-title { font-size: 38rpx; font-weight: 750; letter-spacing: 2rpx; margin-bottom: 3rpx; }
.benefit-detail { font-size: 24rpx; line-height: 31rpx; }
.benefit-note { position: absolute; bottom: 33rpx; font-size: 18rpx; }
.benefit-action {
  position: absolute;
  top: 10rpx;
  right: 10rpx;
  display: flex;
  flex-direction: column;
  align-items: center;
}
.happy-dragon { width: 130rpx; height: 122rpx; }
.go-pill {
  display: block;
  width: 118rpx;
  line-height: 32rpx;
  color: white;
  font-weight: 700;
  font-size: 20rpx;
  text-align: center;
  border-radius: 24rpx;
  background: linear-gradient(105deg, #ffa72f, #ffc43f);
  text-shadow: 0 1rpx 3rpx #b16b10a1;
}
.reference-home .home-promo {
  display: flex;
  align-items: center;
  justify-content: space-between;
  height: 114rpx;
  padding: 0 30rpx;
  margin: 18rpx 0;
  border-radius: 16rpx;
  background: linear-gradient(178deg, #65cdb4, #a0e7d9 45%, #e7faf3 93%);
  box-shadow: inset 0 1rpx 3rpx #fff8;
}
.promo-copy, .market-copy { display: flex; flex-direction: column; align-items: flex-start; }
.promo-title { font-size: 36rpx; font-weight: 750; letter-spacing: 1rpx; }
.promo-subtitle { margin: 7rpx 0 0 62rpx; font-size: 21rpx; }
.promo-action { display: flex; flex-direction: column; align-items: center; gap: 6rpx; font-size: 20rpx; font-weight: 600; }
.promo-action .go-pill { width: 134rpx; line-height: 34rpx; }
.shop-shortcuts { position: relative; }
.home-water-entry { gap: 16rpx; }
.reference-home .shortcut {
  flex: 1;
  height: 68rpx;
  line-height: 68rpx;
  background: #edfaf3e6;
  border-radius: 8rpx;
  font-size: 28rpx;
  color: #175f51;
}
.reference-home .entry-water { padding-right: 30rpx; }
.reference-home .specialty-entry {
  display: flex;
  align-items: center;
  gap: 20rpx;
  padding: 0 22rpx;
  margin-top: 18rpx;
  background: #f2fffd;
  height: 118rpx;
  border-radius: 16rpx;
}
.shop-symbol {
  display: flex;
  align-items: center;
  justify-content: center;
  width: 68rpx;
  height: 68rpx;
  background: #dcf7ef;
  border-radius: 15rpx;
}
.market-title { font-size: 33rpx; font-weight: 700; }
.market-detail { font-size: 23rpx; color: #255c51; margin-top: 4rpx; }
.fixed-actions {
  position: absolute;
  right: 9rpx;
  top: -11rpx;
  display: flex;
  flex-direction: column;
  gap: 18rpx;
}
.reference-home .tool {
  position: relative;
  display: flex;
  flex-direction: column;
  align-items: center;
  justify-content: center;
  width: 88rpx;
  height: 88rpx;
  overflow: visible;
  border-radius: 50%;
  background: white;
  box-shadow: 0 4rpx 14rpx #25594f1c;
  font-size: 18rpx;
  line-height: 1.2;
  color: #171f1e;
}
.cart-quantity {
  position: absolute;
  top: 0;
  right: -4rpx;
  font-size: 18rpx;
  line-height: 26rpx;
  min-width: 26rpx;
  padding: 0 3rpx;
  border-radius: 18rpx;
  color: white;
  background: #dc362c;
}
.home-section { padding: 30rpx 26rpx 0; }
.series-name { display: flex; align-items: center; gap: 14rpx; margin: 4rpx 4rpx 23rpx; font-size: 34rpx; line-height: 1.4; font-weight: 750; }
.series-bar { width: 8rpx; height: 32rpx; background: #0b9675; border-radius: 10rpx; }
.series-more { margin-left: auto; display: flex; align-items: center; gap: 2rpx; font-size: 24rpx; color: #526e65; font-weight: 400; }
.featured-card { background: #fff; overflow: hidden; border-radius: 24rpx; min-width: 0; }
.home-section .spotlight { display: flex; margin-bottom: 18rpx; padding: 15rpx; gap: 23rpx; }
.featured-image, .featured-fallback { display: block; width: 183rpx; height: 183rpx; border-radius: 17rpx; background: #d3eae3; flex-shrink: 0; }
.featured-summary { display: flex; flex-direction: column; flex: 1; align-items: flex-start; gap: 7rpx; padding: 16rpx; }
.spotlight .featured-summary { padding: 5rpx 7rpx 4rpx 0; }
.featured-title { font-size: 27rpx; line-height: 1.45; font-weight: 600; overflow-wrap: anywhere; }
.featured-vip { font-size: 20rpx; color: #78471c; background: #fdf0db; border-radius: 7rpx; padding: 3rpx 10rpx; }
.featured-price { display: flex; align-items: center; justify-content: space-between; align-self: stretch; font-size: 34rpx; font-weight: 700; color: #ed5339; margin-top: auto; }
.featured-cart { background: #087962; display: flex; justify-content: center; align-items: center; width: 67rpx; height: 67rpx; border-radius: 50%; }
.series-products { display: grid; grid-template-columns: repeat(2,minmax(0,1fr)); gap: 18rpx; }
.online-picks .featured-card { display: flex; flex-direction: column; }
.pick-hint, .reference-home .more-picks { padding: 24rpx; font-size: 26rpx; color: #096451; text-align: center; background: #fff; border-radius: 18rpx; }
.reference-home .more-picks { margin-top: 16rpx; }
.pick-image,.pick-placeholder { width: 100%; height: 292rpx; display: flex; align-items: center; justify-content: center; font-size: 26rpx; color: #496963; background: #e4f0eb; }
.pick-state { font-size: 22rpx; color: #247163; }
.brand-avatar { width: 76rpx; height: 76rpx; border-radius: 50%; margin-right: 16rpx; }
.brand-footnote { display: flex; align-items: center; justify-content: center; color: #456f62; font-size: 24rpx; padding: 35rpx 0; }
/* #ifdef H5 */
@media (min-width: 560px) {
  .reference-home { max-width: 560px; margin: 0 auto; }
}
/* #endif */
</style>
