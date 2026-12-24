<template>
  <view class="catalog-panel">
    <view class="catalog-top">
      <view v-if="showCategories || storefront" class="catalog-search ly-row ly-gap">
        <view v-if="storefront" class="catalog-trigger all-products" @tap="go(paths.catalog)">全部商品</view>
        <view v-else class="catalog-trigger" aria-label="商品分类" @tap="openCategories"><uni-icons type="list" size="24" color="#204c44" /></view>
        <view class="search-pill ly-row ly-gap ly-grow" @tap="go(paths.search, online ? { query } : {})">
          <uni-icons type="search" size="18" color="#50746c" />
          <text class="search-value">{{ query || '请输入想要找的商品' }}</text>
        </view>
        <view v-if="query || category" class="catalog-clear" @tap="resetSelection">全部</view>
        <view class="catalog-cart" aria-label="购物车" @tap="go(paths.cart)"><uni-icons type="cart" size="21" color="#0a7666" /></view>
      </view>
      <view v-if="storefront === 'water'" class="water-packaging">
        <view v-for="option in waterPackages" :key="option.label" class="water-option"
          :class="{ 'water-selected': packaging === option.key }" @tap="selectPackage(option.key)">{{ option.label }}</view>
      </view>
      <view class="catalog-toolbar ly-between">
        <text v-for="option in sorts" :key="option.key" class="catalog-option" :class="{ active: sort === option.key || (option.key === 'price' && sort.startsWith('price')) }" @tap="setSort(option.key)">
          {{ option.label }}<text v-if="option.key === 'price'">{{ sort === 'price-desc' ? '↓' : sort === 'price-asc' ? '↑' : '↕' }}</text>
        </text>
        <view class="catalog-switch" aria-label="切换商品布局" @tap="grid = !grid">
          <uni-icons v-if="grid" type="list" size="18" color="#426a62" />
          <view v-else class="catalog-grid-icon"><view class="catalog-cell" /><view class="catalog-cell" /><view class="catalog-cell" /><view class="catalog-cell" /></view>
        </view>
        <text class="catalog-option" :class="{ active: filterActive }" @tap="openFilters">筛选</text>
      </view>
      <view v-if="category || filterActive" class="catalog-selected ly-row ly-gap">
        <text v-if="category" class="ly-chip ly-chip-active" @tap="selectCategory('')">{{ categoryLabel }}{{ volumeMl ? ' / ' + volumeLabel(volumeMl) : '' }} ×</text>
        <text v-if="filterActive" class="ly-chip ly-chip-active" @tap="clearFilters">{{ filterSummary }} ×</text>
      </view>
    </view>

    <view v-if="showDeliveryLogin" class="catalog-login ly-between" @tap="go(paths.water)">
      <text>登录后查看本地送水商品</text><text class="active">去登录 ›</text>
    </view>
    <view v-if="online && more && (sort !== 'featured' || filterActive)" class="catalog-scope">
      排序和筛选适用于已加载的 {{ rows.length }} 件商品
    </view>
    <view v-if="results.length" class="catalog-results" :class="{ 'catalog-is-grid': grid }">
      <ProductCard v-for="item in results" :key="item.listingKey || item.id" :product="item" :grid="grid" :online="online" reference @open="openProduct" @sku="showSku" />
    </view>
    <SEmpty v-else-if="!loading && !problem && !loginRequired" icon="/static/goods-empty.png"
      :text="more ? '已加载的商品中暂无匹配' : '没有找到相关商品'" padding-top="125"
      :show-action="filterActive" action-text="清除筛选" @clickAction="clearFilters" />
    <view v-if="online && (loading || problem || more)" class="catalog-status">
      <text v-if="loading">正在加载商品…</text>
      <template v-else-if="problem">
        <text>{{ problem }}</text>
        <button class="ly-button ly-button-outline" @tap="loadPage(pageNumber + 1)">重试</button>
      </template>
      <button v-else class="ly-button ly-button-outline" @tap="loadPage(pageNumber + 1)">加载更多</button>
    </view>
    <view v-else-if="results.length" class="ly-footer">澧沄臻品 · 天源森泉</view>

    <view v-if="showTop" class="ly-float"><view class="ly-icon ly-icon-white" aria-label="返回顶部" @tap="backToTop"><uni-icons type="arrow-up" color="#0a7666" size="19" /></view></view>

    <SuPopup :show="categoryOpen" type="left" background-color="#ffffff" mask-background-color="rgba(0,0,0,.63)" @close="categoryOpen = false">
      <view class="category-drawer">
        <view class="drawer-head">
          <view class="ly-close" aria-label="关闭分类" @tap="categoryOpen = false"><uni-icons type="closeempty" size="20" color="#627976" /></view>
        </view>
        <view v-if="online" class="live-categories">
          <view class="ly-subtitle">商品分类</view>
          <view v-for="option in catalogKinds" :key="option.label" class="category-child"
            :class="{ active: category === option.key }" @tap="selectCategory(option.key)">
            {{ option.label }}<uni-icons v-if="category === option.key" type="checkmarkempty" size="17" color="#e8321e" />
          </view>
        </view>
        <view v-else class="category-lists">
          <scroll-view scroll-y class="category-parents">
            <view v-for="group in categories" :key="group.key" class="category-parent" :class="{ 'category-parent-active': parentKey === group.key }" @tap="parentKey = group.key">
              {{ group.label }}
            </view>
          </scroll-view>
          <scroll-view scroll-y class="category-children">
            <template v-if="parentKey === 'all'">
              <view class="category-child" :class="{ active: !category }" @tap="selectCategory('')">全部商品</view>
              <view v-for="group in drawerGroups" :key="group.key" class="category-child" @tap="parentKey = group.key">
                {{ group.label }}<uni-icons type="arrowright" size="16" color="#68877e" />
              </view>
            </template>
            <template v-else>
              <view class="category-child" :class="{ active: category === currentGroup.category && !volumeMl }" @tap="selectCategory(currentGroup.category)">全部{{ currentGroup.category }}</view>
              <view v-for="volume in currentGroup.volumes" :key="volume.key" class="category-child" :class="{ active: category === currentGroup.category && volumeMl === volume.key }" @tap="selectCategory(currentGroup.category, volume.key)">
                {{ volume.label }} {{ currentGroup.category }}<uni-icons type="arrowright" size="16" color="#68877e" />
              </view>
            </template>
          </scroll-view>
        </view>
      </view>
    </SuPopup>

    <SuPopup :show="filterOpen" type="right" background-color="#ffffff" mask-background-color="rgba(0,0,0,.63)" @close="filterOpen = false">
      <view class="filter-drawer">
        <view class="drawer-head">
          <view class="ly-close" aria-label="关闭筛选" @tap="filterOpen = false"><uni-icons type="closeempty" size="20" color="#627976" /></view>
        </view>
        <view class="filter-body ly-grow">
          <view class="ly-strong">价格区间</view>
          <view class="ly-row ly-gap filter-price">
            <input v-model="draft.min" class="ly-form-input ly-grow" type="digit" maxlength="9" placeholder="最低价格" />
            <text class="ly-muted">—</text>
            <input v-model="draft.max" class="ly-form-input ly-grow" type="digit" maxlength="9" placeholder="最高价格" />
          </view>
          <view class="ly-strong">{{ online ? '库存状态' : '商品类型' }}</view>
          <view class="filter-types">
            <text v-for="option in types" :key="option.key" class="ly-chip" :class="{ 'ly-chip-active': draft.type === option.key }" @tap="draft.type = option.key">
              {{ option.label }}
            </text>
          </view>
        </view>
        <view class="filter-actions ly-row ly-gap">
          <button class="ly-button ly-button-outline ly-grow" @tap="resetFilterDraft">重置</button>
          <button class="ly-button ly-grow" @tap="applyFilter">确定</button>
        </view>
      </view>
    </SuPopup>

    <SkuSheet v-if="!online && selected" :product="selected" :initial-spec="initialSpec" :open="skuOpen" @close="skuOpen = false" @add="add" @buy="buy" />
    <AuthSheet v-if="!online" :open="authOpen" @close="cancelAuth" @confirm="confirmAuth" />
  </view>
</template>

<script setup>
import SuPopup from '@/sheep/ui/su-popup/su-popup.vue';
import SEmpty from '@/sheep/components/s-empty/s-empty.vue';
import { computed, onBeforeUnmount, reactive, ref, watch } from 'vue';
import * as catalog from '@/mock/catalog.js';
import { catalogGroups, filterProducts, productOptions, shop, volumeLabel } from '@/mock/shop.js';
import { go, paths, toast, useShopCheckout } from '../shop-ui.js';
import { liveMall } from '../../mall-mode.js';
import { hasSession, serverRequest as request } from '../../mall-client.js';
import { catalogKind, catalogKinds, catalogResults, loadCatalog, storefrontProducts } from '../live-catalog.js';
import AuthSheet from './AuthSheet.vue';
import ProductCard from './ProductCard.vue';
import SkuSheet from './SkuSheet.vue';

const props = defineProps({
  online: Boolean,
  revision: Number,
  keyword: { type: String, default: '' },
  navigation: Object,
  showCategories: Boolean,
  storefront: { type: String, default: '' },
  scrollTop: { type: Number, default: 0 },
});
const query = ref(props.keyword);
const category = ref('');
const volumeMl = ref(0);
watch(() => props.keyword, (value) => { query.value = value; });

const grid = ref(props.storefront === 'goods');
const packaging = ref('');
const waterPackages = [
  { key: '', label: '全部饮用水' }, { key: '桶装水', label: '桶装水' }, { key: '瓶装水', label: '瓶装水' },
];
const sort = ref('featured');
const filter = reactive({ min: '', max: '', type: '' });
const draft = reactive({ min: '', max: '', type: '' });
watch(() => props.navigation, (value) => {
  if (!value) return;
  query.value = typeof value.query === 'string' ? value.query.trim() : '';
  category.value = props.online ? catalogKind(value.category) : value.category || '';
  volumeMl.value = props.online ? 0 : Number(value.volumeMl) || 0;
  if (value.resetFilters) clearFilters();
}, { immediate: true });
const showTop = computed(() => props.scrollTop > 320);
const categoryOpen = ref(false);
const filterOpen = ref(false);
const skuOpen = ref(false);
const selected = ref(null);
const initialSpec = ref('');
const { authOpen, startCheckout, cancelAuth, confirmAuth } = useShopCheckout();
const sorts = [
  { key: 'featured', label: '综合' }, { key: 'sales', label: '销量' },
  { key: 'newest', label: '新品' }, { key: 'price', label: '价格' },
];
const types = computed(() => props.online ? [
  { key: '', label: '不限' }, { key: 'available', label: '有库存' }, { key: 'sold-out', label: '已售罄' },
] : [
  { key: '', label: '不限' }, { key: 'physical', label: '实物商品' },
  { key: 'virtual', label: '虚拟商品' }, { key: 'overseas', label: '海淘商品' },
  { key: 'paid_coupon', label: '付费券' }, { key: 'electronic', label: '电子水卡／水票' },
]);
const categoryLabel = computed(() => props.online
  ? catalogKinds.find((entry) => entry.key === category.value)?.label : category.value);
const groups = props.online ? [] : catalogGroups(catalog.products);
const volumeRank = new Map([4000, 12500, 15000, 520, 330, 500, 18900].map((value, index) => [value, index]));
const drawerGroups = groups.flatMap((group) => {
  if (!group.volumes.length || !['桶装水', '瓶装水'].includes(group.key)) return [{ ...group, category: group.key }];
  return group.volumes.map((volume) => ({
    key: `${group.key}/${volume.key}`,
    category: group.key,
    label: volume.key === 4000 ? '4L×4桶装水' : volume.label.replace(' ', '') + group.label,
    volumes: [volume],
    rank: volumeRank.get(volume.key) ?? 20,
  }));
}).sort((left, right) => (left.rank ?? 100) - (right.rank ?? 100));
const categories = [{ key: 'all', label: '全部' }, ...drawerGroups];
const featuredOrder = new Map(['barrel-150', 'barrel-125', 'barrel-4', 'bottle-520', 'bottle-500', 'bottle-330'].map((id, index) => [id, index]));
const parentKey = ref('all');
const currentGroup = computed(() => drawerGroups.find((group) => group.key === parentKey.value));
const filterActive = computed(() => Boolean(filter.min || filter.max || filter.type));
const browseItems = computed(() => {
  if (props.storefront) return storefrontProducts(catalog.products, props.storefront, packaging.value);
  if (props.showCategories) return catalog.products;
  return catalog.products.flatMap((item) => {
    const options = productOptions(item);
    if (options.length < 2) return [item];
    return options.map((option) => ({
      ...item,
      listingKey: `${item.id}/${option.id}`,
      sourceProduct: item,
      sourceSpec: option.id,
      name: `${option.name} · ${item.name}`,
      price: option.price,
      originalPrice: option.original ?? item.originalPrice,
      specs: [option.name],
    }));
  });
});
const filterSummary = computed(() => {
  const parts = [];
  if (filter.min !== '' || filter.max !== '') parts.push(`${filter.min || '0'}–${filter.max || '不限'} 元`);
  if (filter.type) parts.push(types.value.find((option) => option.key === filter.type)?.label);
  return parts.join(' / ');
});
const rows = ref([]);
const guest = ref(props.online && !hasSession());
const showDeliveryLogin = computed(() => props.online && guest.value && props.storefront !== 'goods' &&
  category.value !== 'goods' && packaging.value !== '瓶装水');
const loginRequired = computed(() => showDeliveryLogin.value && (props.storefront === 'water' || category.value === 'water'));
const pageNumber = ref(0);
const loading = ref(false);
const more = ref(false);
const problem = ref('');
let generation = 0;
let cityId = '';
onBeforeUnmount(() => { generation++; });
watch([() => props.revision, query, category], () => {
  if (props.online && props.revision) loadPage(1);
}, { immediate: true });

async function loadPage(page) {
  const current = ++generation;
  const signedIn = hasSession();
  if (page === 1) {
    guest.value = !signedIn;
    cityId = '';
    pageNumber.value = 0;
    more.value = false;
    rows.value = [];
  }
  loading.value = true;
  problem.value = '';
  try {
    if (page === 1 && signedIn) {
      const me = await request('/work/me');
      if (generation !== current) return;
      cityId = me.city_id || '';
    }
    if (!signedIn && category.value === 'water') return;
    const data = await loadCatalog(request, {
      cityId, query: query.value, page,
      kind: signedIn && props.storefront !== 'goods' ? category.value : 'goods',
      goodsCategory: props.storefront === 'water' ? '瓶装水' : '',
    });
    if (generation !== current) return;
    if (signedIn !== hasSession()) return loadPage(1);
    const byId = new Map([...rows.value, ...data.items].map((item) => [item.id, item]));
    rows.value = [...byId.values()];
    pageNumber.value = page;
    more.value = data.more;
  } catch (error) {
    if (generation !== current) return;
    if (signedIn && error.status === 401 && !hasSession()) return loadPage(1);
    problem.value = error.message || '商品加载失败';
  } finally {
    if (generation === current) loading.value = false;
  }
}

const results = computed(() => {
  if (props.online) {
    const items = storefrontProducts(rows.value, props.storefront, packaging.value);
    return catalogResults(items, sort.value, filter);
  }
  const matches = filterProducts(browseItems.value, {
    query: query.value, category: category.value, volumeMl: volumeMl.value, order: sort.value, type: filter.type,
    minimum: filter.min === '' ? undefined : Math.round(Number(filter.min) * 100),
    maximum: filter.max === '' ? undefined : Math.round(Number(filter.max) * 100),
  });
  if (sort.value !== 'featured') return matches;
  return matches.sort((left, right) => (featuredOrder.get(left.id) ?? 100) - (featuredOrder.get(right.id) ?? 100));
});

function backToTop() { uni.pageScrollTo({ scrollTop: 0, duration: 280 }); }
function selectPackage(value) { packaging.value = value; backToTop(); }
function resetSelection() { query.value = ''; selectCategory(''); }
function openCategories() {
  if (props.online) { categoryOpen.value = true; return; }
  const selectedGroup = drawerGroups.find((group) => group.category === category.value &&
    (!volumeMl.value || group.volumes.some((volume) => volume.key === volumeMl.value)));
  parentKey.value = selectedGroup?.key || 'all';
  categoryOpen.value = true;
}
function selectCategory(value, volume = 0) {
  category.value = value;
  volumeMl.value = volume;
  if (props.showCategories) query.value = '';
  categoryOpen.value = false;
  backToTop();
}
function setSort(value) {
  sort.value = value === 'price' ? (sort.value === 'price-asc' ? 'price-desc' : 'price-asc') : value;
  backToTop();
}
function openFilters() { Object.assign(draft, filter); filterOpen.value = true; }
function resetFilterDraft() { Object.assign(draft, { min: '', max: '', type: '' }); }
function clearFilters() { resetFilterDraft(); Object.assign(filter, draft); backToTop(); }
function applyFilter() {
  const min = Number(draft.min);
  const max = draft.max === '' ? Infinity : Number(draft.max);
  if (!Number.isFinite(min) || (draft.max !== '' && !Number.isFinite(max)) || min < 0 || max < min) {
    toast('请检查价格区间');
    return;
  }
  Object.assign(filter, draft);
  filterOpen.value = false;
  backToTop();
}
function showSku(product) {
  if (props.online || liveMall()) { openProduct(product); return; }
  selected.value = product.sourceProduct || product;
  initialSpec.value = product.sourceSpec || '';
  skuOpen.value = true;
}
function openProduct(product) {
  if (props.online !== liveMall()) { toast('当前连接已变化，请重新进入商城'); return; }
  if (props.online) {
    if (product.kind === 'water') go(paths.water, { productId: product.id });
    else go(paths.product, { productId: product.id, query: query.value });
    return;
  }
  go(paths.product, product.sourceSpec ? { id: product.id, spec: product.sourceSpec } : { id: product.id });
}
function add({ product, spec, quantity }) {
  try {
    shop.add(product, spec, quantity);
    skuOpen.value = false;
    toast('已加入购物车');
  } catch (error) { toast(error); }
}
function buy(selection) {
  skuOpen.value = false;
  startCheckout(selection);
}
</script>

<style lang="scss" scoped>
.catalog-top { position: sticky; z-index: 3; top: 0; background: #fff; border-bottom: 1rpx solid #f1f1f1; }
.catalog-search { padding: 14rpx 22rpx 4rpx; }
.catalog-trigger, .catalog-switch { padding: 10rpx 2rpx; }
.all-products { color: #155d50; font-size: 25rpx; font-weight: 600; }
.water-packaging { display: flex; gap: 16rpx; padding: 16rpx 24rpx 4rpx; }
.water-option { flex: 1; text-align: center; font-size: 26rpx; line-height: 62rpx; background: #edf7f4; border-radius: 32rpx; color: #206c5d; }
.water-selected { background: #087966; color: white; font-weight: 600; }
.catalog-cart { padding: 8rpx 0 8rpx 8rpx; }
.catalog-grid-icon { width: 29rpx; height: 29rpx; display: grid; gap: 3rpx; grid-template-columns: repeat(2, 1fr); }
.catalog-grid-icon .catalog-cell { border: 2rpx solid #426a62; border-radius: 2rpx; }
.search-pill { height: 67rpx; border-radius: 36rpx; background: #f4f4f4; padding: 0 16rpx; color: #8b8b8b; font-size: 25rpx; }
.catalog-clear { color: #eb3722; font-size: 23rpx; }
.search-value { white-space: nowrap; overflow: hidden; text-overflow: ellipsis; }
.catalog-login, .catalog-scope { font-size: 23rpx; color: #626b68; padding: 16rpx 28rpx; background: #fff; }
.live-categories .ly-subtitle { padding: 22rpx 40rpx; }
.catalog-status { display: flex; flex-direction: column; align-items: center; gap: 20rpx; padding: 40rpx 28rpx; font-size: 25rpx; color: #666; }
.catalog-status .ly-button { min-width: 220rpx; border-radius: 40rpx; }
.catalog-toolbar { padding: 10rpx 24rpx 8rpx; min-height: 66rpx; gap: 10rpx; }
.catalog-option { font-size: 25rpx; color: #666; padding: 10rpx 2rpx; }
.active { color: #e8321e; font-weight: 740; }
.catalog-selected { padding: 0 22rpx 12rpx; flex-wrap: wrap; }
.catalog-results { display: grid; grid-template-columns: minmax(0,1fr); gap: 32rpx; padding: 18rpx 28rpx 14rpx; background: #fff; }
.catalog-is-grid { grid-template-columns: repeat(2,minmax(0,1fr)); gap: 19rpx; background: #f6f6f6; }
.category-drawer, .filter-drawer { position: relative; width: 665rpx; max-width: 89vw; min-height: calc(100vh - var(--window-top, 0px)); display: flex; flex-direction: column; padding-top: 15rpx; background: white; }
.category-lists { display: grid; grid-template-columns: 180rpx minmax(0,1fr); }
.category-parents, .category-children { height: calc(100vh - var(--window-top, 0px) - 20rpx); }
.category-parents { background: #f5f5f5; }
.category-parent, .category-child { padding: 32rpx 23rpx; font-size: 24rpx; color: #555; min-height: 102rpx; }
.category-parent-active { color: #e8321e; border-left: 5rpx solid #e8321e; background: #fff; font-weight: 720; }
.category-child { display: flex; justify-content: space-between; align-items: center; margin: 0 18rpx; border-bottom: 1rpx solid #f0f0f0; }
.drawer-head { position: absolute; right: 12rpx; top: 10rpx; z-index: 2; }
.filter-body { padding: 27rpx 24rpx; }
.filter-price { margin: 20rpx 0 35rpx; }
.filter-price .ly-form-input { width: 100%; min-width: 0; height: 69rpx; padding: 0 15rpx; border: 0; background: #f4f4f4; border-radius: 20rpx; }
.filter-types { display: grid; grid-template-columns: repeat(3,minmax(0,1fr)); gap: 14rpx; margin-top: 20rpx; }
.filter-types .ly-chip { justify-content: center; text-align: center; border-radius: 13rpx; min-height: 62rpx; padding: 0 7rpx; }
.filter-types .ly-chip-active { color: #e8321e; background: #ffecea; }
.filter-actions { margin-top: auto; padding: 20rpx 24rpx calc(13rpx + env(safe-area-inset-bottom)); }
.filter-actions .ly-button { border-radius: 13rpx; min-height: 76rpx; }
</style>
