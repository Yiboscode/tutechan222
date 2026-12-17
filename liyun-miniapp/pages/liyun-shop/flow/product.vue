<template>
  <view class="ly-page ly-reference ly-with-dock product-page">
    <template v-if="product">
      <view id="shop-product">
        <swiper v-if="photos.length" class="product-gallery" :current="photoIndex" @change="photoIndex = $event.detail.current">
          <swiper-item v-for="(photo, index) in photos" :key="photo + index">
            <image class="product-photo" :src="photo" :mode="index === 0 && referenceCover ? 'scaleToFill' : 'aspectFit'" @tap="preview(index)" />
          </swiper-item>
        </swiper>
        <view v-else class="product-photo product-image-empty">{{ product.category }}</view>
        <view v-if="photos.length" class="product-photo-count" aria-label="预览商品图片" @tap="preview(photoIndex)">{{ photoIndex + 1 }}/{{ photos.length }}</view>
      </view>

      <view class="ly-card product-info">
        <view class="ly-between ly-gap">
          <view>
            <view class="ly-row ly-gap">
              <text v-if="original > price" class="member-price">VIP</text>
              <text class="ly-price product-price"><text class="ly-yuan">¥</text>{{ priceText(price) }}</text>
            </view>
            <text v-if="original > price" class="ly-muted product-original-label">销售价 <text class="ly-original">¥{{ priceText(original) }}</text></text>
            <text v-else-if="product.sales || product.sold" class="ly-muted">已售 {{ product.sales || product.sold }} 件</text>
          </view>
          <!-- #ifdef MP-WEIXIN -->
          <button class="product-share" open-type="share" aria-label="分享商品"><uni-icons type="redo" size="20" color="#323232" /><text>分享</text></button>
          <!-- #endif -->
          <!-- #ifndef MP-WEIXIN -->
          <view class="product-share" aria-label="分享商品" @tap="share"><uni-icons type="redo" size="20" color="#323232" /><text>分享</text></view>
          <!-- #endif -->
        </view>
        <view class="ly-title product-title">{{ product.name }}</view>
      </view>

      <view class="ly-card product-options">
        <view class="ly-between ly-detail-row" @tap="skuOpen = true">
          <view class="ly-row ly-gap"><text class="ly-muted">规格</text><text>{{ selectedSpec || listedOption?.name || (specs.length === 1 ? specs[0] : '选择规格、购买数量') }}</text></view>
          <uni-icons type="arrowright" size="17" color="#63827b" />
        </view>
        <view class="ly-between ly-detail-row" @tap="deliveryOpen = true">
          <view class="ly-row ly-gap"><text class="ly-muted">配送</text><text>{{ deliveryText }}</text></view>
          <uni-icons type="arrowright" size="17" color="#63827b" />
        </view>
      </view>

      <view class="product-tabs ly-row">
        <text v-for="tab in tabs" :key="tab.key" :class="{ 'product-tab-active': section === tab.key }" @tap="jump(tab.key)">{{ tab.label }}</text>
      </view>

      <view id="shop-reviews" class="ly-card product-reviews">
        <view class="ly-between" @tap="go(paths.reviews, { id: product.id })">
          <text class="ly-subtitle">商品评价 {{ reviews.length }}</text>
          <view class="ly-row ly-muted">查看全部 <uni-icons type="arrowright" size="15" color="#63827b" /></view>
        </view>
        <view v-if="!reviews.length" class="product-review-note ly-muted">暂无评价</view>
        <view v-for="review in reviews.slice(0, 2)" :key="review.at" class="ly-detail-row">
          <view class="ly-between"><text class="ly-strong">{{ review.author || '商城用户' }}</text><text class="ly-muted">{{ dayLabel(review.at).slice(0, 10) }}</text></view>
          <view class="product-review-note">{{ review.content }}</view>
        </view>
      </view>

      <view class="ly-card ly-between ly-gap">
        <view>
          <view class="ly-subtitle">澧沄臻品商城</view>
          <text class="ly-muted">天源森泉官方商城</text>
        </view>
        <button class="ly-button ly-button-outline" @tap="go(paths.home)">店铺首页</button>
      </view>

      <view id="shop-description" class="ly-card product-description">
        <text class="ly-subtitle">商品详情</text>
        <text v-if="product.description" class="product-description-text">{{ product.description }}</text>
        <image v-for="(photo, index) in detailPhotos" :key="photo + index" class="product-description-image" :src="photo" mode="widthFix" @tap="previewDetail(index)" />
        <ProductGuide :product="product" />
      </view>

      <view class="ly-dock product-dock ly-row ly-gap">
        <view class="product-shortcut" @tap="go(paths.profile)"><uni-icons type="person" size="22" color="#262626" /><text>我的</text></view>
        <view class="product-shortcut" @tap="go(paths.cart)"><uni-icons type="cart" size="22" color="#262626" /><text>购物车</text></view>
        <view class="product-shortcut" @tap="go(paths.home)"><uni-icons type="home" size="22" color="#262626" /><text>首页</text></view>
        <button class="ly-button ly-button-outline ly-grow" :disabled="!stock" @tap="skuOpen = true">加入购物车</button>
        <button class="ly-button ly-grow" :disabled="!stock" @tap="skuOpen = true">立即购买</button>
      </view>
      <view class="ly-float product-service"><view class="ly-icon ly-icon-white" aria-label="客服" @tap="support"><uni-icons type="headphones" size="24" color="#262626" /></view></view>

      <SkuSheet :product="product" :initial-spec="listedSpec" :open="skuOpen" @close="skuOpen = false" @add="add" @buy="buy" />
      <AuthSheet :open="authOpen" @close="cancelAuth" @confirm="confirmAuth" />
      <SuPopup :show="deliveryOpen" type="bottom" :round="20" background-color="#ffffff" @close="deliveryOpen = false">
        <view class="ly-sheet product-delivery-sheet">
          <view class="ly-between ly-sheet-head">
            <text class="ly-subtitle">配送方式</text>
            <view class="ly-close" @tap="deliveryOpen = false"><uni-icons type="closeempty" size="21" color="#627976" /></view>
          </view>
          <view class="ly-row ly-gap"><view class="ly-icon"><uni-icons type="location" size="20" color="#0a7666" /></view><text class="ly-strong">{{ deliveryText }}</text></view>
          <view class="delivery-copy ly-muted">{{ isDigital ? '支付后在订单详情查看电子权益。' : '提交订单前选择收货地址，配送范围和费用以结算页为准。' }}</view>
        </view>
      </SuPopup>
    </template>
    <SEmpty v-else text="商品不存在或已下架" icon="/static/goods-empty.png" action-text="查看全部商品" show-action @clickAction="go(paths.catalog)" />
  </view>
</template>

<script setup>
import SuPopup from '@/sheep/ui/su-popup/su-popup.vue';
import SEmpty from '@/sheep/components/s-empty/s-empty.vue';
import { computed, ref } from 'vue';
import { onLoad, onShareAppMessage, onShow } from '@dcloudio/uni-app';
import { products } from '@/mock/catalog.js';
import { priceText, productImage, productOptions, productSpecs, productType, REFERENCE_MEDIA, shop } from '@/mock/shop.js';
import { dayLabel, go, paths, support, toast, useShopCheckout } from '../shop-ui.js';
import AuthSheet from '../components/AuthSheet.vue';
import ProductGuide from '../components/ProductGuide.vue';
import SkuSheet from '../components/SkuSheet.vue';

const id = ref('');
const skuOpen = ref(false);
const deliveryOpen = ref(false);
const selectedSpec = ref('');
const listedSpec = ref('');
const photoIndex = ref(0);
const section = ref('product');
const orders = ref([]);
const { authOpen, startCheckout, cancelAuth, confirmAuth } = useShopCheckout();
const tabs = [
  { key: 'product', label: '商品' }, { key: 'reviews', label: '评价' }, { key: 'description', label: '详情' },
];
const product = computed(() => products.find((item) => String(item.id) === id.value));
const referenceCover = computed(() => product.value && productImage(product.value) !== product.value.image);
const stock = computed(() => Number(product.value?.stock || 0));
const listedOption = computed(() => product.value && productOptions(product.value).find((item) => item.id === listedSpec.value));
const price = computed(() => Number(listedOption.value?.price ?? product.value?.price ?? 0));
const original = computed(() => Number(listedOption.value?.original ?? product.value?.originalPrice ?? product.value?.marketPrice ?? 0));
const specs = computed(() => product.value ? productSpecs(product.value) : []);
const photos = computed(() => {
  const item = product.value;
  if (!item) return [];
  if (item.id === 'barrel-150') return [productImage(item), REFERENCE_MEDIA + 'barrel-150-bottle.jpg'];
  return [...new Set([productImage(item), ...(item.gallery || item.images || [])].filter(Boolean))];
});
const detailPhotos = computed(() => product.value?.detailImages || []);
const isDigital = computed(() => product.value && productType(product.value) !== 'physical');
const deliveryText = computed(() => isDigital.value ? '电子权益' : '商家配送');
const reviews = computed(() => product.value ? [
  ...orders.value.filter((order) => order.review && order.lines.some((line) => line.id === id.value)).map((order) => order.review),
  ...(product.value.reviews || []),
] : []);

onLoad((options) => { id.value = String(options.id || ''); listedSpec.value = String(options.spec || ''); });
onShow(() => { orders.value = shop.orders(); });
onShareAppMessage(() => ({ title: product.value?.name || '澧沄臻品商城', path: sharePath() }));

function jump(key) {
  section.value = key;
  uni.pageScrollTo({ selector: '#shop-' + key, duration: 260, offsetTop: -45 });
}
function preview(index) { uni.previewImage({ current: photos.value[index], urls: photos.value }); }
function previewDetail(index) { uni.previewImage({ current: detailPhotos.value[index], urls: detailPhotos.value }); }
function sharePath() {
  const target = paths.product + '?id=' + encodeURIComponent(id.value);
  return listedSpec.value ? target + '&spec=' + encodeURIComponent(listedSpec.value) : target;
}
function share() {
  let link = sharePath();
  // #ifdef H5
  link = window.location.href;
  // #endif
  uni.setClipboardData({ data: `${product.value.name}\n${link}`, success: () => toast('商品链接已复制'),
    fail: () => uni.showModal({ title: '分享商品', content: link, showCancel: false }) });
}
function add({ product: item, spec, label, quantity }) {
  try {
    shop.add(item, spec, quantity);
    selectedSpec.value = label + ' × ' + quantity;
    skuOpen.value = false;
    toast('已加入购物车');
  } catch (error) { toast(error); }
}
function buy(selection) {
  selectedSpec.value = selection.label + ' × ' + selection.quantity;
  skuOpen.value = false;
  startCheckout(selection);
}
</script>

<style lang="scss" scoped>
.product-page { background: #f3f3f3; }
.product-page .ly-card { margin: 0 0 15rpx; border-radius: 0; padding: 23rpx 27rpx; }
.product-tabs { position: sticky; top: 0; z-index: 4; justify-content: space-around; height: 78rpx; background: #fff; border-bottom: 1rpx solid #f0f0f0; }
.product-tabs text { border-bottom: 3rpx solid transparent; height: 78rpx; line-height: 78rpx; color: #757575; font-size: 26rpx; }
.product-tabs .product-tab-active { color: #222; font-weight: 740; border-color: #f23520; }
#shop-product { position: relative; }
.product-gallery { height: 665rpx; max-height: 60vh; background: #fff; }
.product-image-empty { display: grid; place-items: center; color: #075e52; background: #dcece5; height: 450rpx; }
.product-photo { width: 100%; height: 100%; }
.product-photo-count { position: absolute; right: 26rpx; bottom: 18rpx; background: #131313a6; color: #fff; padding: 4rpx 12rpx; border-radius: 9rpx; font-size: 22rpx; }
.product-title { margin-top: 21rpx; font-size: 29rpx; font-weight: 700; }
.product-price { font-size: 45rpx; }
.product-original-label { color: #a6a6a6; }
.member-price { background: #48342c; color: #ffd7ae; padding: 2rpx 8rpx; border-radius: 7rpx; font-size: 18rpx; font-style: italic; }
.product-share { margin: 0; padding: 4rpx 8rpx; background: #fff; color: #424242; display: grid; justify-items: center; font-size: 19rpx; line-height: 1.4; }
.product-share::after { border: 0; }
.product-page .product-options { padding-top: 0; padding-bottom: 0; }
.product-review-note { margin-top: 15rpx; }
.product-description { line-height: 1.65; }
.product-description-text, .product-description-image { display: block; width: 100%; margin-top: 16rpx; }
.product-dock { gap: 12rpx; padding: 10rpx 24rpx calc(10rpx + env(safe-area-inset-bottom)); }
.product-shortcut { display: flex; flex-direction: column; align-items: center; min-width: 69rpx; font-size: 19rpx; color: #6e6e6e; }
.product-dock button { font-size: 25rpx; min-height: 76rpx; padding: 0 12rpx; white-space: nowrap; }
.product-service { bottom: 190rpx; }
.product-service .ly-icon { width: 86rpx; height: 86rpx; border-radius: 50%; }
.product-delivery-sheet { min-height: 320rpx; }
.delivery-copy { margin: 13rpx 0 0 72rpx; }
</style>
