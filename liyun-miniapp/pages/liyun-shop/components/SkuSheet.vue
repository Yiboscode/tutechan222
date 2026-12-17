<template>
  <SuPopup :show="open" type="bottom" :round="10" background-color="#ffffff" mask-background-color="rgba(0,0,0,.61)" @close="$emit('close')">
    <view v-if="product" class="ly-sheet sku-sheet">
      <view class="ly-row ly-gap ly-sheet-head">
        <image v-if="image" class="sku-image" :src="image" mode="aspectFill" />
        <view class="ly-grow">
          <view v-if="originalPrice > optionPrice" class="ly-muted sku-original">常规价 ¥{{ priceText(originalPrice) }} / 件</view>
          <view class="ly-price"><text v-if="originalPrice > optionPrice" class="sku-member">会员价</text><text class="ly-yuan">¥</text>{{ priceText(optionPrice) }}<text class="ly-muted"> / 件</text></view>
          <view class="ly-muted">库存 {{ optionStock }} 件</view>
          <view class="ly-muted">{{ choice ? '已选 ' + choice.name : '请选择规格' }}</view>
        </view>
        <view class="ly-close" aria-label="关闭" @tap="$emit('close')"><uni-icons type="closeempty" size="21" color="#627976" /></view>
      </view>
      <view class="ly-strong">规格</view>
      <view class="sku-options">
        <text v-for="option in specs" :key="option.id" class="ly-chip" :class="{ 'ly-chip-active': spec === option.id }" @tap="select(option.id)">
          {{ option.name }}
        </text>
      </view>
      <view class="ly-between sku-quantity">
        <text class="ly-strong">购买数量</text>
        <SuNumberBox v-model="quantity" :min="1" :max="Math.max(1, optionStock)" />
      </view>
      <view class="ly-row ly-gap">
        <button class="ly-button ly-button-outline ly-grow" :disabled="!optionStock" @tap="choose('add')">加入购物车</button>
        <button class="ly-button ly-grow" :disabled="!optionStock" @tap="choose('buy')">立即购买</button>
      </view>
    </view>
  </SuPopup>
</template>

<script setup>
import SuPopup from '@/sheep/ui/su-popup/su-popup.vue';
import { computed, ref, watch } from 'vue';
import { priceText, productImage, productOptions } from '@/mock/shop.js';
import SuNumberBox from '@/sheep/ui/su-number-box/su-number-box.vue';
import { toast } from '../shop-ui.js';

const props = defineProps({ product: Object, open: Boolean, initialSpec: String });
const emit = defineEmits(['close', 'add', 'buy']);
const specs = computed(() => props.product ? productOptions(props.product) : []);
const image = computed(() => props.product && productImage(props.product));
const spec = ref('');
const quantity = ref(1);
const choice = computed(() => specs.value.find((option) => option.id === spec.value));
const optionPrice = computed(() => choice.value?.price ?? props.product?.price ?? 0);
const originalPrice = computed(() => choice.value?.original ?? props.product?.originalPrice ?? props.product?.marketPrice ?? 0);
const optionStock = computed(() => Math.min(choice.value?.stock ?? props.product?.stock ?? 0, props.product?.stock ?? 0));

watch(() => [props.open, props.product?.id, props.initialSpec], () => {
  if (!props.open) return;
  const preselected = specs.value.find((option) => option.id === props.initialSpec);
  spec.value = preselected?.id || (specs.value.length === 1 ? specs.value[0].id : '');
  quantity.value = 1;
}, { immediate: true });

function select(id) {
  spec.value = id;
  quantity.value = Math.min(quantity.value, Math.max(1, optionStock.value));
}

function choose(action) {
  if (!spec.value) {
    toast('请先选择规格');
    return;
  }
  emit(action, { product: props.product, spec: spec.value, label: choice.value?.name, quantity: Number(quantity.value) });
}
</script>

<style lang="scss" scoped>
.sku-sheet { --ly-accent: #ff321d; --ly-accent-dark: #e8321e; --ly-money: #ef351f; --ly-ink: #222; --ly-muted: #878787; --ly-bg: #f3f3f3; --ly-soft: #ffedea; border-radius: 15rpx 15rpx 0 0; }
.sku-image { width: 161rpx; height: 161rpx; border-radius: 9rpx; background: #f4f4f4; }
.sku-original { margin-bottom: 5rpx; color: #ef351f; font-weight: 650; }
.sku-member { background: #42383a; color: #ffd3aa; font-size: 17rpx; padding: 2rpx 7rpx; border-radius: 6rpx; margin-right: 7rpx; }
.sku-options { display: flex; flex-wrap: wrap; gap: 12rpx; margin: 18rpx 0; }
.sku-quantity { padding: 16rpx 0 30rpx; }
</style>
