<template>
  <OnlineOrderEntry v-if="online" target="water" />
  <s-layout v-else title="社区订水" :on-share-app-message="false">
    <view class="water-page">
      <view class="community-hero">
        <view class="water-stack">
          <text class="hero-label">澧沄 · 社区饮水</text>
          <text class="hero-title">桶装水送到家</text>
          <text class="hero-note">{{ store?.service }} · {{ community?.name }}</text>
        </view>
        <view class="hero-bottle"><WaterBottle /></view>
      </view>

      <view class="water-panel service-panel">
        <WaterScope
          :cities="cities"
          :communities="communities"
          :stores="stores"
          :city="city"
          :community="community"
          :store="store"
          @city="selectCity"
          @community="selectCommunity"
          @store="selectStore"
        />
        <text v-if="!store" class="water-notice">当前小区暂无开通的门店，请切换服务范围。</text>
        <view class="water-row service-links">
          <button class="water-button ghost small" @tap="waterLink('tickets')">水票水卡 ›</button>
          <button class="water-button ghost small" @tap="waterLink('workbench')"
            >门店及配送工作台 ›</button
          >
        </view>
      </view>

      <view class="water-panel">
        <view class="water-row">
          <view class="water-stack">
            <text class="water-subtitle">满 10 桶赠 1 桶</text>
            <text class="water-muted">实付送达并确认，或水票实际核销后累计</text>
          </view>
          <text class="water-tag warn">可兑换 {{ progress.eligible }} 桶</text>
        </view>
        <view class="gift-meter" aria-hidden="true">
          <view
            v-for="index in progress.every"
            :key="index"
            class="gift-mark"
            :class="{
              filled: index <= progress.completed % progress.every || progress.eligible > 0,
            }"
          />
        </view>
        <view class="water-row">
          <text class="water-muted"
            >累计 {{ progress.completed }} 桶 · 已兑 {{ progress.claimed }} 桶</text
          >
          <button
            class="water-button small"
            :disabled="!progress.eligible || !store"
            @tap="submit(true)"
            >兑换赠水</button
          >
        </view>
      </view>

      <view class="water-panel">
        <text class="water-title">上门送水</text>
        <view
          v-for="item in products"
          :key="item.id"
          class="water-row product"
          :class="{ chosen: product.id === item.id }"
          @tap="chooseProduct(item)"
        >
          <view class="product-art"><WaterBottle :volume="item.volume" small /></view>
          <view class="product-text water-stack">
            <text class="product-name">{{ item.name }} · {{ item.volume }}</text>
            <text class="water-muted">{{ item.use }} · 库存 {{ item.available }} 桶</text>
          </view>
          <text class="product-price">¥{{ waterMoney(item.priceCents) }}</text>
        </view>
        <view class="water-field">
          <view class="water-row">
            <text class="water-field-label">本小区收货地址</text>
            <text v-if="accountAddress" class="water-link" @tap="fillAddress">使用地址簿地址</text>
          </view>
          <input
            v-model.trim="address"
            class="water-input"
            maxlength="120"
            placeholder="楼栋、单元及门牌号"
          />
          <!-- #ifdef MP-WEIXIN || H5 -->
          <view v-if="showMapActions" class="water-actions">
            <button class="water-button small ghost" @tap="chooseLocation">{{
              location ? '修改地图选点' : '地图选点'
            }}</button>
            <button v-if="location" class="water-button small ghost" @tap="location = null"
              >清除点位</button
            >
          </view>
          <!-- #endif -->
        </view>
        <view class="water-row water-field">
          <text class="water-field-label">订购桶数</text>
          <view class="water-step">
            <text class="water-step-button" @tap="step(-1)">－</text>
            <input v-model.number="quantity" class="water-step-input" type="number" maxlength="3" />
            <text class="water-step-button" @tap="step(1)">＋</text>
          </view>
        </view>
        <view class="water-row water-rule">
          <text class="water-muted">商品金额</text>
          <text class="water-price">¥{{ waterMoney(total) }}</text>
        </view>
        <view v-if="appPreview" class="wallet-preview">
          <text class="water-field-label">支付方式</text>
          <view class="wallet-options">
            <button v-for="method in wallets" :key="method.id" class="wallet-option"
              :class="{ selected: wallet === method.id }" @tap="wallet = method.id">
              <text class="wallet-mark" :class="method.id">{{ method.mark }}</text>
              <text>{{ method.label }}</text>
            </button>
          </view>
          <text class="water-muted">仅供体验，付款不会扣款或安排配送。</text>
        </view>
        <text v-if="feedback" class="water-notice" :class="{ error: feedbackError }">{{
          feedback
        }}</text>
        <button
          class="water-button wide"
          :disabled="!store || quantity < 1 || quantity > product.available"
          @tap="submit(false)"
          >提交订水订单</button
        >
      </view>

      <view class="water-panel">
        <view class="water-row">
          <text class="water-subtitle">最近的社区订单</text>
          <text class="water-link" @tap="waterLink('tickets?tab=mine')">查看我的水票 ›</text>
        </view>
        <view v-for="item in orders" :key="item.id" class="order water-rule">
          <view class="water-row">
            <view class="water-stack">
              <text class="product-name">{{ item.title }} × {{ item.quantity }}</text>
              <text class="water-muted">{{ item.id }} · {{ waterDate(item.createdAt) }}</text>
            </view>
            <text class="water-tag">{{
              item.kind === 'ticket' && item.status === 'paid'
                ? '待核销'
                : waterOrderLabels[item.status]
            }}</text>
          </view>
          <view v-if="item.address" class="water-muted">{{ item.address }}</view>
          <view v-if="appPreview && item.demoWallet" class="water-muted">
            {{ walletLabel(item.demoWallet) }}
          </view>
          <view
            v-if="item.status === 'pending_payment' || item.status === 'delivered'"
            class="water-actions"
          >
            <button
              v-if="item.status === 'pending_payment'"
              class="water-button small"
              @tap="transition(item, 'pay')"
              >模拟支付 ¥{{ waterMoney(item.totalCents) }}</button
            >
            <button
              v-if="item.status === 'pending_payment'"
              class="water-button ghost small"
              @tap="transition(item, 'cancel')"
              >取消订单</button
            >
            <button
              v-if="item.status === 'delivered'"
              class="water-button small"
              @tap="transition(item, 'receive')"
              >确认收货</button
            >
          </view>
        </view>
        <text v-if="!orders.length" class="water-empty">暂时没有社区订单</text>
      </view>
    </view>
    <ShopSheet v-if="picking" title="地图选点" @close="picking = false">
      <view style="margin-top:14px"><RouteSketch :trip="makeTrip(pickedAddress)" /></view>
      <text class="water-muted">选择模拟送达点，无需获取真实位置。</text>
      <view v-for="a in samplePlaces" :key="a" class="water-row water-rule" @tap="pickedAddress = a">
        <text>{{ a }}</text><uni-icons :type="a === pickedAddress ? 'checkbox-filled' : 'circle'" color="#08786d" size="22" />
      </view>
      <button class="water-button wide" @tap="placeSample">确认送达点</button>
    </ShopSheet>
  </s-layout>
</template>

<script setup>
  import { computed, ref, watch } from 'vue';
  import { onShow } from '@dcloudio/uni-app';
  import { water, waterDate, waterMoney, waterOrderLabels, waterProducts } from '@/mock/water.js';
  import WaterBottle from './WaterBottle.vue';
  import WaterScope from './WaterScope.vue';
  import OnlineOrderEntry from '../liyun-shared/OnlineOrderEntry.vue';
  import { useDemoOrder } from '../liyun-shared/demo-order.js';
  import {
    grantWaterAuthorization,
    isWaterAuthorized,
    requestKey,
    savedWaterAddress,
    useWaterArea,
    waterConfirm,
    waterCustomer,
    waterLink,
  } from './waterUi.js';

  const { online, inDemo } = useDemoOrder();
  const {
    area,
    cities,
    communities,
    stores,
    city,
    community,
    store,
    update,
    selectCity,
    selectCommunity,
    selectStore,
  } = useWaterArea(online.value ? {} : undefined);
  const address = ref(area.value.address);
  const location = ref(area.value.location || null);
  const accountAddress = ref('');
  const productId = ref(waterProducts[0].id);
  const quantity = ref(1);
  let appPreview = false;
  // #ifdef APP-PLUS
  appPreview = true;
  // #endif
  // #ifdef H5
  appPreview = window.__LIYUN_ANDROID_REVIEW__ === true;
  // #endif
  const wallets = [
    { id: 'wechat', label: '微信支付（模拟）', mark: '微' },
    { id: 'alipay', label: '支付宝支付（模拟）', mark: '支' },
  ];
  const wallet = ref('wechat');
  const walletLabel = (id) => wallets.find((m) => m.id === id)?.label || '模拟支付';
  const orders = ref([]);
  const progress = ref(online.value ? {} : water.giftProgress(waterCustomer()));
  const stockSnapshot = ref({});
  const feedback = ref('');
  const feedbackError = ref(false);
  let pending = false;
  const products = computed(() =>
    waterProducts.map((item) => ({ ...item, available: stockSnapshot.value[item.id] || 0 })),
  );
  const product = computed(
    () => products.value.find((item) => item.id === productId.value) || products.value[0],
  );
  const total = computed(() => Number(quantity.value || 0) * product.value.priceCents);
  watch(
    () => [area.value.communityId, area.value.storeId],
    (next, previous) => {
      if (next[0] === previous[0] && next[1] === previous[1]) return;
      address.value = area.value.address;
      location.value = area.value.location;
      refreshStock();
    },
  );
  onShow(() => {
    if (!inDemo()) return;
    area.value = water.selection();
    accountAddress.value = savedWaterAddress();
    refresh();
  });

  function refresh() {
    orders.value = water.customerOrders(waterCustomer()).slice(0, 8);
    progress.value = water.giftProgress(waterCustomer());
    refreshStock();
  }
  function refreshStock() {
    stockSnapshot.value = store.value
      ? Object.fromEntries(
          waterProducts.map((item) => [item.id, water.stock(store.value.id, item.id)]),
        )
      : {};
  }
  function chooseProduct(item) {
    productId.value = item.id;
    quantity.value = 1;
  }
  function step(delta) {
    quantity.value = Math.max(
      1,
      Math.min(product.value.available, Number(quantity.value || 1) + delta),
    );
  }
  function fillAddress() {
    address.value = accountAddress.value;
    location.value = null;
  }
  let showMapActions = true;
  // #ifdef H5
  showMapActions = !!window.__LIYUN_OFFLINE_PREVIEW__;
  // #endif
  import ShopSheet from '../liyun-shared/ShopSheet.vue';
  import RouteSketch from '../liyun-shared/RouteSketch.vue';
  import { makeTrip } from '../liyun-shared/trip.js';
  const samplePlaces = ['云栖苑 2 栋 1208', '栖云里 3 栋 502', '滨河路 8 号前台'];
  const picking = ref(false), pickedAddress = ref(samplePlaces[0]);
  function placeSample() {
    address.value = pickedAddress.value;
    location.value = {latitude:29.12 + samplePlaces.indexOf(pickedAddress.value)*0.001,longitude:110.48};
    picking.value = false;
  }
  function chooseLocation() {
    // #ifdef H5
    if (window.__LIYUN_OFFLINE_PREVIEW__) { picking.value = true; return; }
    // #endif
    uni.chooseLocation({
      success: (result) => {
        address.value = result.name || result.address || address.value;
        location.value = { latitude: result.latitude, longitude: result.longitude };
      },
      fail: (error) => {
        if (!String(error.errMsg).includes('cancel'))
          tell('地图选点未完成，可手动填写地址。', true);
      },
    });
  }

  function tell(message, error = false, scrollToError = true) {
    feedback.value = message;
    feedbackError.value = error;
    if (error && scrollToError) uni.showToast({ title: message, icon: 'none' });
  }
  async function submit(gift) {
    if (!inDemo() || pending) return;
    pending = true;
    try {
      if (!isWaterAuthorized()) {
        const approved = await waterConfirm(
          '授权社区订水',
          '服务地址和订单使用本机模拟数据，仅保存在当前设备。',
          '同意并继续',
        );
        if (!approved || !inDemo()) return;
        grantWaterAuthorization();
      }
      if (gift && !(await waterConfirm('兑换赠水', '在当前服务门店扣减 1 桶库存并建立配送订单。')))
        return;
      if (!inDemo()) return;
      const input = {
        customer: waterCustomer(),
        storeId: area.value.storeId,
        productId: productId.value,
        quantity: quantity.value,
        address: address.value,
        location: location.value,
        requestId: requestKey(),
      };
      const order = gift ? water.claimGift(input) : water.placeOrder(input);
      update({ ...area.value, address: address.value, location: location.value });
      refresh();
      tell(gift ? '赠水订单已建立，等待门店交接。' : '订单已建立，可在下方完成模拟付款。');
      if (!gift) await transition(order, 'pay');
    } catch (error) {
      tell(error.message, true);
    } finally {
      pending = false;
    }
  }

  async function transition(order, action) {
    if (!inDemo()) return;
    const method = appPreview && action === 'pay' ? wallet.value : undefined;
    const content = {
      pay: [walletLabel(method), '确认模拟支付 ¥' + waterMoney(order.totalCents) + '，本次操作不会扣款。'],
      cancel: ['取消订单', '取消后，已预留的桶装水将释放。'],
      receive: ['确认收货', '确认已收到桶装水，订单将完成。'],
    };
    if (!(await waterConfirm(...content[action])) || !inDemo()) return;
    try {
      water.transition(order.id, action, waterCustomer(), method);
      refresh();
      uni.showToast({
        title: { pay: '模拟支付完成', cancel: '订单已取消', receive: '收货已确认' }[action],
        icon: 'success',
      });
    } catch (error) {
      tell(error.message, true);
    }
  }
</script>

<style scoped lang="scss">
  @import './water.scss';
  .wallet-preview { margin: 24rpx 0; }
  .wallet-options { display: flex; gap: 12rpx; margin: 14rpx 0; }
  .wallet-option {
    flex: 1; display: flex; align-items: center; justify-content: center; gap: 7rpx;
    border: 2rpx solid #dce9e5; color: #254d46; border-radius: 16rpx;
    padding: 18rpx 0; background: #fff; line-height: 1.5; font-size: 23rpx;
  }
  .wallet-option::after { border: none; }
  .wallet-option.selected { border-color: #087d70; background: #effbf6; font-weight: 600; }
  .wallet-mark { color: white; border-radius: 8rpx; height: 35rpx; width: 35rpx; }
  .wallet-mark.wechat { background: #078853; }
  .wallet-mark.alipay { background: #157ad2; }
  .community-hero {
    min-height: 214rpx;
    position: relative;
    display: flex;
    align-items: center;
    padding: 30rpx 26rpx;
    border-radius: 25rpx;
    box-sizing: border-box;
    overflow: hidden;
    background: radial-gradient(ellipse at 82% 5%, #64c7ab, transparent 54%),
      linear-gradient(145deg, #186e60, #0d5249);
    color: #fff;
  }
  .community-hero::after {
    content: '';
    position: absolute;
    width: 540rpx;
    height: 260rpx;
    right: -270rpx;
    bottom: -170rpx;
    transform: rotate(-17deg);
    border: 1px solid #b3f8d875;
    border-radius: 50%;
    box-shadow: 0 -12rpx 0 #d1ffef33, 0 -26rpx 0 #d1ffef24, 0 -42rpx 0 #d1ffef18;
    pointer-events: none;
  }
  .hero-label {
    font-size: 23rpx;
    font-weight: 650;
    color: #d0fbeb;
  }
  .hero-title {
    font-size: 48rpx;
    line-height: 1.25;
    color: #fff;
    font-family: 'Songti SC', 'SimSun', serif;
    font-weight: 750;
  }
  .hero-note {
    color: #d6f2e7;
    font-size: 23rpx;
    margin-top: 11rpx;
  }
  .hero-bottle {
    transform: scale(0.84);
    position: absolute;
    right: 36rpx;
    bottom: 13rpx;
  }
  .service-panel {
    margin-top: 14rpx;
  }
  .service-links {
    margin-top: 16rpx;
    justify-content: flex-start;
    flex-wrap: wrap;
  }
  .gift-meter {
    display: flex;
    gap: 7rpx;
    margin: 20rpx 0;
  }
  .gift-mark {
    flex: 1;
    height: 14rpx;
    border-radius: 100rpx;
    background: #e5eee8;
  }
  .gift-mark.filled {
    background: #38a389;
  }
  .product {
    border: 1px solid var(--line);
    padding: 11rpx 15rpx;
    border-radius: 15rpx;
    margin-top: 14rpx;
  }
  .product.chosen {
    border-color: #88beaf;
    background: #eef8f3;
  }
  .product-art {
    height: 100rpx;
    width: 78rpx;
    flex: none;
    display: flex;
    justify-content: center;
  }
  .product-text {
    flex: 1;
  }
  .product-name {
    font-weight: 650;
    font-size: 27rpx;
    line-height: 1.35;
  }
  .product-price {
    font-size: 25rpx;
    font-weight: 750;
    color: #087567;
  }
  .order {
    margin-top: 14rpx;
  }
</style>
