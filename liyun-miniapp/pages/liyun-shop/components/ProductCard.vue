<template>
  <view class="ly-product-card" :class="{ 'ly-product-grid': grid, 'ly-product-reference': reference }" @tap="$emit('open', product)">
    <image v-if="image && image !== failed" class="ly-product-image" :src="image" mode="aspectFill" lazy-load @error="failed = image" />
    <view v-else class="ly-product-image ly-product-placeholder"><text>{{ product.category }}</text></view>
    <view class="ly-product-info">
      <text class="ly-product-name ly-clip">{{ product.name }}</text>
      <view v-if="online" class="ly-product-stock">
        <text :class="{ sold: !product.stock }">{{ product.stock ? '库存 ' + product.stock : '已售罄' }}</text>
        <text v-if="product.sales_count != null">已售 {{ product.sales_count }}</text>
      </view>
      <text v-else-if="memberPrice" class="ly-member-tag">{{ reference ? 'VIP' : '会员价' }}</text>
      <view class="ly-product-bottom ly-between">
        <view class="ly-row ly-grow">
          <text class="ly-price ly-product-price"><text class="ly-yuan">¥</text>{{ priceText(online ? product.price_cents : product.price) }}</text>
          <text v-if="memberPrice" class="ly-original">¥{{ priceText(memberPrice) }}</text>
        </view>
        <view v-if="!online || product.stock" class="ly-icon ly-cart-icon"
          :aria-label="online ? (product.kind === 'water' ? '去订水' : '查看商品并选购') : '选择规格加入购物车'"
          @tap.stop="$emit('sku', product)">
          <uni-icons type="cart" size="19" :color="reference ? '#ef351f' : '#0a7666'" />
        </view>
      </view>
    </view>
  </view>
</template>

<script setup>
import { computed, ref } from 'vue';
import { priceText, productImage } from '@/mock/shop.js';
import { configured } from '../../mall-client.js';
import { catalogImage } from '../live-catalog.js';

const props = defineProps({ product: { type: Object, required: true }, grid: Boolean, reference: Boolean, online: Boolean });
defineEmits(['open', 'sku']);
const failed = ref('');
const image = computed(() => props.online ? catalogImage(props.product, configured) : productImage(props.product));
const memberPrice = computed(() => {
  if (props.online) return 0;
  const value = props.product.originalPrice || props.product.marketPrice;
  return value > props.product.price ? value : 0;
});
</script>

<style lang="scss" scoped>
.ly-product-card {
  display: flex; min-width: 0; background: #fff; border-radius: 18rpx; overflow: hidden; padding: 12rpx; gap: 16rpx;
}
.ly-product-image { width: 166rpx; height: 166rpx; flex-shrink: 0; border-radius: 12rpx; }
.ly-product-placeholder {
  display: grid; place-items: center; color: #35665d; font-weight: 700;
  background: linear-gradient(145deg, #d3ece6, #b7ddd4);
}
.ly-product-info { display: flex; flex: 1; min-width: 0; flex-direction: column; gap: 8rpx; padding: 7rpx 0 0; }
.ly-product-name { font-size: 25rpx; font-weight: 640; line-height: 1.48; color: #183b37; }
.ly-product-stock { display: flex; flex-wrap: wrap; gap: 6rpx 14rpx; color: #687671; font-size: 21rpx; line-height: 1.45; }
.ly-product-stock .sold { color: #ba381e; }
.ly-product-bottom { margin-top: auto; }
.ly-product-price { font-size: 34rpx; white-space: nowrap; }
.ly-member-tag {
  color: #6d4c2c; background: #f5ead8; border-radius: 7rpx;
  padding: 2rpx 9rpx; align-self: flex-start; font-size: 18rpx; font-weight: 600;
}
.ly-cart-icon { width: 52rpx; height: 52rpx; }
.ly-product-grid { flex-direction: column; padding: 0; gap: 0; }
.ly-product-grid .ly-product-image { height: auto; width: 100%; aspect-ratio: 1; border-radius: 0; }
.ly-product-grid .ly-product-info { min-height: 177rpx; padding: 14rpx; }
.ly-product-grid .ly-product-name { min-height: 74rpx; }
.ly-product-grid .ly-product-price { font-size: 30rpx; }
.ly-product-reference { padding: 0; gap: 24rpx; border-radius: 0; align-items: stretch; }
.ly-product-reference .ly-product-image { width: 224rpx; height: 224rpx; border-radius: 14rpx; }
.ly-product-reference .ly-product-name { font-size: 26rpx; color: #222; font-weight: 500; }
.ly-product-reference .ly-product-info { padding: 2rpx 0 1rpx; }
.ly-product-reference .ly-product-price { font-size: 37rpx; font-weight: 660; }
.ly-product-reference .ly-member-tag { color: #ffdbaf; background: #42383a; font-style: italic; font-size: 16rpx; line-height: 1.25; padding: 2rpx 7rpx; }
.ly-product-reference .ly-cart-icon { background: transparent; }
.ly-product-reference.ly-product-grid { border-radius: 12rpx; overflow: hidden; gap: 0; }
.ly-product-reference.ly-product-grid .ly-product-image { width: 100%; height: auto; aspect-ratio: 1; border-radius: 0; }
.ly-product-reference.ly-product-grid .ly-product-info { padding: 14rpx 15rpx; }
</style>
