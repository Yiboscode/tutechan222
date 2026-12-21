<template>
  <view class="reference-home">
    <view class="store-header" :style="safeHeader">
      <view class="brand-lockup" aria-label="澧沄臻品">
        <image class="brand-mark" src="/static/ly-home/spring.svg" mode="aspectFit" />
        <view>
          <text class="brand-title">澧沄臻品</text>
          <text class="brand-spell">LIYUN ZHENPIN</text>
        </view>
      </view>
      <view class="store-tools fixed-actions">
        <button class="tool action-support" aria-label="商城客服" @tap="support">
          <uni-icons type="headphones" size="22" color="#124c42" />
        </button>
        <button class="tool action-cart" aria-label="购物车" @tap="go(paths.cart)">
          <uni-icons type="cart" size="23" color="#124c42" />
          <text v-if="cartCount" class="cart-quantity">{{ cartCount > 99 ? '99+' : cartCount }}</text>
        </button>
      </view>
    </view>
    <view class="search-band">
      <button class="reference-search" aria-label="搜索商品" @tap="go(paths.search)">
        <uni-icons type="search" size="18" color="#65918a" />
        <text class="search-hint">搜索桶装水、瓶装水、土特产</text>
        <text class="search-submit">搜索</text>
      </button>
    </view>

    <view class="billboard">
      <swiper class="home-hero" circular :current="slide" :duration="350" @change="slide = $event.detail.current">
        <swiper-item v-for="entry in slides" :key="entry.title">
          <view class="scene" :class="entry.theme" role="button" :aria-label="entry.title" @tap="go(entry.target)">
            <image v-if="!failed[entry.image]" class="billboard-image" :src="entry.image" mode="aspectFill" @error="fail(entry.image)" />
            <view class="scene-tint" />
            <view class="hero-copy">
              <view class="hero-kicker"><view class="kicker-line" />{{ entry.kicker }}</view>
              <text class="hero-title">{{ entry.title }}</text>
              <view class="hero-cta">{{ entry.action }}<uni-icons type="right" size="13" color="#fff" /></view>
            </view>
            <image v-if="entry.figure" class="hero-figure" :src="entry.figure" mode="aspectFit" />
          </view>
        </swiper-item>
      </swiper>
      <view class="hero-indicators">
        <button v-for="(entry, index) in slides" :key="entry.title" class="hero-dot"
          :class="{ current: slide === index }" :aria-label="'切换到' + entry.title" @tap="slide = index">
          <view class="dot-fill" />
        </button>
      </view>
    </view>

    <view class="store-body">
      <view class="service-panel">
        <view class="home-water-entry">
          <button class="shortcut entry-water" @tap="go(paths.water)">
            <image class="service-icon" src="/static/ly-home/water.svg" mode="aspectFit" />
            <text>社区订水</text>
          </button>
          <button class="shortcut entry-tickets" @tap="go(paths.tickets)">
            <image class="service-icon" src="/static/ly-home/ticket.svg" mode="aspectFit" />
            <text>水票水卡</text>
          </button>
          <button class="shortcut entry-orders" @tap="go(paths.orders)">
            <image class="service-icon" src="/static/ly-home/orders.svg" mode="aspectFit" />
            <text>我的订单</text>
          </button>
          <button class="shortcut entry-rewards" @tap="go(connected ? paths.member : paths.rewards)">
            <image class="service-icon" src="/static/ly-home/gift.svg" mode="aspectFit" />
            <text>{{ connected ? '赠水进度' : '积分享兑' }}</text>
          </button>
          <button class="shortcut home-promo" @tap="go(paths.promotion)">
            <image class="service-icon" src="/static/ly-home/share.svg" mode="aspectFit" />
            <text>我要推广</text>
          </button>
        </view>
        <button class="member-strip" @tap="go(paths.member)">
          <image class="crown" src="/static/ly-home/crown.svg" mode="aspectFit" />
          <text class="member-name">会员中心</text>
          <text class="member-detail">{{ connected ? '水票余额 · 可用权益' : '积分抵现 · 生日福利' }}</text>
          <text class="member-go">查看权益</text>
          <uni-icons type="right" size="12" color="#865220" />
        </button>
      </view>

      <view class="home-categories">
        <button class="category-tile bottle-entry" @tap="go(paths.catalog, { category: '瓶装水', resetFilters: true })">
          <view class="category-copy">
            <text class="category-title">瓶装水</text>
            <text class="category-note">出行随身装</text>
            <view class="category-arrow"><uni-icons type="arrow-right" size="14" color="#167264" /></view>
          </view>
          <view v-if="!failed['bottle']" class="bottle-pair">
            <view class="bottle-silhouette bottle-side">
              <image class="bottle-art" src="/static/liyun/reference-shop/bottle-520.jpg" mode="scaleToFill" @error="fail('bottle')" />
            </view>
            <view class="bottle-silhouette bottle-main">
              <image class="bottle-art" src="/static/liyun/reference-shop/bottle-520.jpg" mode="scaleToFill" @error="fail('bottle')" />
            </view>
          </view>
        </button>
        <button class="category-tile barrel-entry" @tap="go(paths.catalog, { category: '桶装水', resetFilters: true })">
          <view class="category-copy">
            <text class="category-title">桶装水</text>
            <text class="category-note">家庭办公装</text>
            <view class="category-arrow"><uni-icons type="arrow-right" size="14" color="#33798f" /></view>
          </view>
          <image v-if="!failed['barrel']" class="barrel-main" src="/static/liyun/reference-shop/barrel-150-bottle.jpg"
            mode="aspectFit" @error="fail('barrel')" />
        </button>
      </view>

      <button class="specialty-entry" @tap="go(paths.specialties)">
        <image class="specialty-photo" src="/static/liyun/figma/tea-leaves.jpg" mode="aspectFill" />
        <view class="specialty-shade" />
        <view class="specialty-entry-copy">
          <view class="specialty-entry-title">澧沄臻品商城<uni-icons type="right" size="16" color="#315831" /></view>
          <text class="specialty-entry-detail">张家界莓茶 · 蜂蜜 · 腊味 · 山珍干货</text>
        </view>
      </button>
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
onHide(() => { generation++; });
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
// Keep the two store actions to the left of WeChat's system capsule.
// #ifdef MP-WEIXIN
const capsule = uni.getMenuButtonBoundingClientRect();
const windowWidth = uni.getWindowInfo().windowWidth;
safeHeader.value = {
  paddingTop: (capsule.top || 24) + 'px',
  paddingRight: (capsule.left ? windowWidth - capsule.left + 6 : 106) + 'px',
};
// #endif

const cartCount = ref(0);
function syncCartCount() {
  cartCount.value = liveMall() ? 0 : shop.cart().reduce((sum, row) => sum + row.quantity, 0);
}

const art = '/static/liyun/reference-home/';
const slides = [
  {
    title: '好水送到家', kicker: '张家界 · 八大公山', action: '立即订水', theme: 'hero-water',
    image: '/static/liyun/reference-account/promote-hills.jpg',
    figure: '/static/liyun/figma/water-guide.png', target: paths.water,
  },
  {
    title: '会员专享礼', kicker: '澧沄臻品 · 会员中心', action: '查看权益', theme: 'hero-member',
    image: '/static/liyun/reference-account/promote-hills.jpg',
    figure: '/static/liyun/figma/hello.png', target: paths.member,
  },
  {
    title: '探秘水源', kicker: '八大公山 · 山泉之旅', action: '走进水源地', theme: 'hero-source',
    image: '/static/liyun/reference-shop/source-stream.jpg', target: paths.source,
  },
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
  background: #f4f7f6;
  color: #14352e;
  padding-bottom: 90rpx;
  font-family: -apple-system, BlinkMacSystemFont, "PingFang SC", "Microsoft YaHei", sans-serif;
}
.reference-home button { padding: 0; margin: 0; background: none; line-height: 1.4; color: inherit; border-radius: 0; }
.reference-home button::after { border: none; }
.reference-home button:active { opacity: .78; }
.store-header {
  box-sizing: border-box;
  position: sticky;
  top: 0;
  z-index: 9;
  display: flex;
  align-items: center;
  justify-content: space-between;
  padding: calc(14rpx + env(safe-area-inset-top)) 22rpx 8rpx 30rpx;
  background: #dbf5eb;
}
.brand-lockup, .store-tools, .reference-home .tool, .reference-home .reference-search {
  display: flex;
  align-items: center;
}
.brand-lockup { gap: 9rpx; }
.brand-mark { width: 60rpx; height: 66rpx; }
.brand-title { display: block; font-size: 36rpx; color: #064c40; font-weight: 800; letter-spacing: 3rpx; line-height: 1.1; }
.brand-spell { display: block; font-size: 15rpx; line-height: 1.3; color: #0a6956; letter-spacing: 2.2rpx; font-weight: 600; margin-top: 4rpx; }
.reference-home .tool { position: relative; width: 80rpx; height: 80rpx; justify-content: center; }
.cart-quantity {
  position: absolute; right: 0; top: 2rpx; min-width: 28rpx; height: 28rpx; padding: 0 5rpx;
  background: #ea5740; color: #fff; font-size: 19rpx; font-weight: 650; line-height: 28rpx;
  border: 3rpx solid #dbf5eb; border-radius: 24rpx; box-sizing: content-box;
}
.search-band { background: #dbf5eb; padding: 8rpx 30rpx 10rpx; }
.reference-home .reference-search {
  height: 79rpx; padding: 0 7rpx 0 24rpx; gap: 12rpx; background: rgba(255,255,255,.95);
  border-radius: 60rpx; box-shadow: 0 3rpx 14rpx rgba(11,100,69,.035); text-align: left;
}
.search-hint { flex: 1; font-size: 26rpx; color: #58786f; }
.search-submit {
  flex: none; padding: 0 34rpx; line-height: 65rpx; font-size: 26rpx; font-weight: 600; border-radius: 46rpx;
  color: #fff; background: #087b62;
}
.billboard { position: relative; background: #dbf5eb; }
.home-hero { width: 100%; height: 376rpx; }
.scene { position: relative; width: 100%; height: 100%; overflow: hidden; }
.billboard-image, .scene-tint { position: absolute; inset: 0; width: 100%; height: 100%; }
.scene-tint { background: linear-gradient(180deg,#dbf5eb 0%,transparent 18%), linear-gradient(90deg,rgba(227,249,236,.87) 0%,rgba(235,253,238,.34) 41%,transparent 62%); }
.hero-figure {
  position: absolute; bottom: 14rpx; right: 97rpx; width: 235rpx; height: 383rpx;
  filter: drop-shadow(0 10rpx 14rpx rgba(9,82,58,.11));
}
.hero-copy { position: absolute; z-index: 1; top: 53rpx; left: 55rpx; color: #073e34; }
.hero-kicker { display: flex; align-items: center; gap: 12rpx; font-size: 23rpx; line-height: 1.4; letter-spacing: 3rpx; color: #256657; font-weight: 550; }
.kicker-line { width: 35rpx; height: 3rpx; background: currentColor; border-radius: 5rpx; }
.hero-title { display: block; font-size: 61rpx; font-weight: 800; letter-spacing: 3rpx; margin: 12rpx 0 28rpx; line-height: 1.25; }
.hero-cta {
  display: inline-flex; align-items: center; justify-content: center; gap: 14rpx;
  border-radius: 50rpx; padding: 0 26rpx 0 32rpx; height: 64rpx; font-weight: 600;
  font-size: 26rpx; color: #fff; background: linear-gradient(105deg,#09987a,#006c53);
  box-shadow: 0 7rpx 17rpx #006a4624;
}
.hero-member .scene-tint { background: linear-gradient(180deg,#dbf5eb,transparent 30%),linear-gradient(90deg,#ffefcc 5%,#fff4dfea 44%,#fff9e1b3); }
.hero-member .hero-copy, .hero-member .hero-kicker { color: #744420; }
.hero-member .hero-cta { background: #834b22; }
.hero-member .hero-figure { right: 55rpx; width: 304rpx; bottom: 18rpx; height: 335rpx; }
.hero-source .scene-tint { background: linear-gradient(180deg,#dbf5eb,transparent 25%),linear-gradient(90deg,#daf7eb 8%,#e8f8eaaf 49%,transparent); }
.hero-indicators { position: absolute; bottom: 27rpx; left: 48rpx; display: flex; }
.reference-home .hero-dot { width: 44rpx; height: 48rpx; display: flex; align-items: center; justify-content: center; }
.dot-fill { width: 12rpx; height: 10rpx; border-radius: 20rpx; background: #175f514d; }
.current .dot-fill { width: 35rpx; background: #087b62; }

.store-body { position: relative; padding: 0 26rpx; margin-top: -26rpx; }
.service-panel { background: white; border-radius: 32rpx; padding: 0 0 18rpx; box-shadow: 0 6rpx 26rpx #2245360b; }
.home-water-entry { display: flex; padding: 24rpx 6rpx 23rpx; }
.reference-home .shortcut { flex: 1; display: flex; align-items: center; flex-direction: column; gap: 9rpx; font-size: 25rpx; color: #193a33; font-weight: 500; }
.service-icon { width: 76rpx; height: 76rpx; }
.reference-home .member-strip {
  display: flex; align-items: center; margin: 0 18rpx; padding: 0 17rpx; height: 80rpx;
  background: linear-gradient(100deg,#fff1d9,#fff8ea 70%,#ffefd5); color: #774618; border-radius: 19rpx;
}
.crown { width: 42rpx; height: 42rpx; margin-right: 10rpx; }
.member-name { font-weight: 700; font-size: 26rpx; }
.member-detail { margin-left: 17rpx; padding-left: 17rpx; border-left: 1px solid #e8cfaa; line-height: 1.1; color: #815525; font-size: 23rpx; }
.member-go { font-size: 23rpx; margin: 0 4rpx 0 auto; font-weight: 600; }

.home-categories { display: flex; gap: 18rpx; margin: 22rpx 0 18rpx; }
.reference-home .category-tile {
  position: relative; flex: 1; height: 203rpx; border-radius: 25rpx; text-align: left;
  background: linear-gradient(120deg,#e4f4e9,#cef0e1); color: #115d48; overflow: hidden;
}
.reference-home .barrel-entry { background: linear-gradient(120deg,#e6f5fc,#d7ebf5); color: #195670; }
.category-copy { position: absolute; top: 25rpx; left: 27rpx; z-index: 1; }
.category-title { display: block; font-size: 35rpx; font-weight: 750; line-height: 1.3; }
.category-note { display: block; font-size: 24rpx; margin-top: 6rpx; opacity: .9; }
.category-arrow { margin-top: 20rpx; display: flex; align-items: center; justify-content: center; width: 49rpx; height: 42rpx; border-radius: 24rpx; background: #ffffffa1; }
.barrel-main {
  position: absolute; height: 177rpx; width: 177rpx; right: -8rpx; bottom: 9rpx;
  mix-blend-mode: multiply; clip-path: inset(0 24% 0 24%);
}
/* Show the bottles from the original 418 × 417 product poster without its price copy. */
.bottle-pair { position: absolute; inset: 0; filter: drop-shadow(2rpx 6rpx 5rpx #095a4021); }
.bottle-silhouette {
  position: absolute; overflow: hidden; border-radius: 18% 18% 9% 9%;
  clip-path: polygon(24% 1%,76% 1%,76% 8%,69% 8%,69% 12%,93% 14%,99% 17%,99% 98%,94% 100%,6% 100%,1% 98%,1% 17%,7% 14%,31% 12%,31% 8%,24% 8%);
}
.bottle-art { position: absolute; width: 674.2%; height: 172.3%; left: -435.5%; top: -44.6%; }
.bottle-main { width: 43rpx; height: 167rpx; right: 37rpx; bottom: 18rpx; }
.bottle-side { width: 35rpx; height: 137rpx; right: 88rpx; bottom: 18rpx; }
.reference-home .specialty-entry {
  position: relative; display: flex; align-items: center; height: 148rpx; border-radius: 25rpx;
  background: #f2f2da; text-align: left; overflow: hidden;
}
.specialty-photo { position: absolute; right: 0; top: 0; width: 62%; height: 100%; }
.specialty-shade { position: absolute; inset: 0; background: linear-gradient(90deg,#f2f2da 38%,#f2f2daf2 46%,#f2f2da99 58%,transparent 80%); }
.specialty-entry-copy { position: relative; padding-left: 29rpx; }
.specialty-entry-title { display: flex; gap: 10rpx; align-items: center; font-size: 33rpx; font-weight: 750; color: #264c2e; }
.specialty-entry-detail { display: block; margin-top: 7rpx; color: #52633c; font-size: 22rpx; }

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
