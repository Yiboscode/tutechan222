<template>
  <s-layout title="商城与订水" :on-share-app-message="false">
    <view class="work market">
      <WorkState v-if="!me" :error="error" @retry="refresh" />
      <template v-else>
        <view class="spread account-bar">
          <text class="muted grow"
            >{{ me.name }} · {{ caps.sandbox ? '模拟数据' : '会员服务' }}</text
          >
          <text class="link" v-if="!preview()" @tap="openPage(root + 'merchant-apply')">商家入驻</text>
          <text class="link" @tap="openPage(root + 'index')">我的工作台 ›</text>
        </view>
        <view class="tabs">
          <view
            v-for="key in tabKeys"
            :key="key"
            :class="['tab', { active: tab === key }]"
            @tap="switchTab(key)"
          >
            {{ shoppingTabs[key]
            }}<text v-if="key === 'cart' && cart.items.length">·{{ cart.items.length }}</text>
          </view>
        </view>
        <view v-if="tab === 'water' || tab === 'goods'" class="block scene">
          <image
            class="bg"
            :src="tab === 'goods' ? '/static/liyun/tea-product.jpg' : '/static/liyun/spring.jpg'"
            mode="aspectFill"
          />
          <view class="tint"></view>
          <view class="intro"
            ><text class="caption">澧 沄 臻 品</text>
            <text class="headline">{{ tab === 'goods' ? '土特产商城' : '社区订水' }}</text>
            <text class="caption">{{
              tab === 'goods' ? '山野风物 · 产地直送' : '社区门店配送到家'
            }}</text></view
          >
        </view>
        <view v-if="tab !== 'orders'" class="block destination" @tap="drawer = 'address'">
          <view class="line"
            ><uni-icons type="location" color="#08786d" size="22" />
            <view class="grow"
              ><text class="mini">{{
                tab === 'ticket' ? '核对服务门店所属地址' : '收货地址'
              }}</text>
              <text class="strong">{{ selected?.detail || '新增收货地址' }}</text>
              <text v-if="selected" class="muted"
                >{{ selected.name }} · {{ selected.phone }}</text
              ></view
            >
            <text class="link">选择 ›</text></view
          >
        </view>
        <view v-if="tab === 'ticket'" class="block hero">
          <view class="spread"
            ><text class="muted">可用水票</text><text class="badge">电子水票</text></view
          >
          <view class="spread gap"
            ><text class="headline">{{ tickets.total }} 桶</text>
            <button class="btn soft sm" :disabled="busy || !tickets.total" @tap="showCode(false)"
              >出示核销码</button
            >
          </view>
          <view v-for="point in tickets.stores" :key="point.store_id" class="spread gap">
            <text class="mini">{{ point.store_name }}</text
            ><text class="mini">可用 {{ point.remaining }} 桶{{ point.frozen ? ' · 冻结 ' + point.frozen + ' 桶' : '' }}</text>
          </view>
          <text v-if="tickets.frozen_total" class="notice">另有 {{ tickets.frozen_total }} 桶因门店停用暂时冻结。请从订单申请退款或联系平台。</text>
          <text class="sub">付款后存入账户。到店或送水时向工作人员出示核销码。</text>
        </view>
        <view v-if="tab === 'water' && progress.available_gifts > 0" class="block spread">
          <text class="strong">可兑换赠水 {{ progress.available_gifts }} 桶</text>
          <button class="btn sm soft" :disabled="busy" @tap="redeem">兑换一桶</button>
        </view>
        <view v-if="tab === 'orders' && messages.length" class="block message-list">
          <view class="spread" @tap="expanded = !expanded">
            <text class="strong">订单通知</text>
            <text class="link">{{ expanded ? '收起' : '查看最近通知' }}</text>
          </view>
          <view v-for="event in (expanded ? messages : messages.slice(0, 1))" :key="event.event_id" class="notice">
            <text>{{ event.message }}</text>
            <text class="mini">{{ event.number }} · {{ dateText(event.created_at * 1000, true) }}</text>
          </view>
        </view>
        <BuyerOrders
          v-if="tab === 'orders'"
          :orders="list"
          :busy="busy"
          :more="more"
          @more="loadMore"
          @refresh="refresh"
          @act="orderAction"
        />
        <template v-else>
          <view class="spread list-head">
            <text class="strong">{{ titles[tab] }}</text>
            <text class="link" @tap="refresh">刷新</text>
          </view>
          <view class="line search" v-if="tab === 'goods'">
            <input
              class="input grow"
              placeholder="搜索特产"
              maxlength="100"
              v-model="query"
              confirm-type="search"
              @confirm="search"
            />
            <button class="btn sm soft" :disabled="busy" @tap="search">搜索</button>
          </view>
          <view v-if="!list.length" class="block empty">
            <text class="strong">{{ tab === 'cart' ? '购物车还是空的' : '暂无可购买的商品' }}</text>
            <button v-if="tab === 'cart'" class="btn soft gap" @tap="switchTab('goods')"
              >逛土特产商城</button
            >
          </view>
          <view v-for="item in list" :key="item.id" class="block offer">
            <view class="line" @tap="showProduct(item)">
              <image v-if="itemPicture(item)" class="picture" :src="itemPicture(item)" mode="aspectFill"
                :data-url="itemPicture(item)" @error="photoFailed" />
              <view v-else class="picture photo-empty">暂无图片</view>
              <view class="grow">
                <text class="strong">{{ item.name }}{{ tab === 'ticket' ? ' · 水票' : '' }}</text>
                <text class="muted">{{ item.merchant_name }}</text>
                <text v-if="canInspect" class="link product-link">商品详情与评价 ›</text>
                <view class="spread gap"
                  ><text class="cost">{{ money(item.price_cents) }}</text>
                  <text class="mini">余 {{ item.stock }} 件</text></view
                >
              </view>
            </view>
            <text class="notice" v-if="tab === 'cart' && qty(item) > item.stock">{{ item.stock ? '库存不足，请点击减号调整到可购数量' : '商品暂无库存，请先移除' }}</text>
            <view class="spread divider">
              <view class="line step">
                <button :disabled="busy || !item.stock || qty(item) <= 1" @tap="adjust(item, -1)">−</button>
                <text class="num">{{ qty(item) }}</text>
                <button :disabled="busy || qty(item) >= item.stock" @tap="adjust(item, 1)"
                  >＋</button
                >
              </view>
              <text v-if="tab === 'cart'" class="link negative" @tap="remove(item)">移除</text>
              <text v-if="tab === 'goods'" class="link" @tap="add(item)">加购</text>
              <button
                v-if="tab !== 'cart'"
                :disabled="busy || !item.stock"
                class="btn sm"
                @tap="quote(item)"
                >{{ buyText[tab] }}</button
              >
            </view>
          </view>
          <button v-if="more" class="btn plain" :disabled="busy" @tap="loadMore">更多商品</button>
          <view class="block spread" v-if="tab === 'cart' && list.length">
            <view
              ><text class="muted">共 {{ list.length }} 种商品</text
              ><text class="cost">{{ money(cart.total_cents) }}</text></view
            >
            <button class="btn" :disabled="busy" @tap="quote()">去结算</button>
          </view>
          <view v-if="tab === 'ticket' && tickets.redemptions?.length" class="block">
            <text class="strong">最近核销</text>
            <view class="pair" v-for="record in tickets.redemptions" :key="record.batch_id + ':' + record.store_id">
              <view
                ><text>{{ record.store_name }}</text
                ><text class="mini">{{ dateText(record.created_at * 1000, true) }}</text></view
              >
              <text>−{{ record.quantity }} 桶</text>
            </view>
          </view>
        </template>

        <ShopSheet v-if="drawer === 'product'" title="商品详情" :busy="busy" @close="close">
          <view v-if="detailLoading" class="empty gap">正在加载商品详情…</view>
          <view v-else-if="detailError" class="empty gap">
            <text class="sub">{{ detailError }}</text>
            <button class="btn soft gap" :disabled="busy" @tap="retryProduct">重新加载</button>
          </view>
          <view v-else-if="product" class="product-detail gap">
            <swiper v-if="photos.length" class="product-gallery" :indicator-dots="photos.length > 1">
              <swiper-item v-for="url in photos" :key="url">
                <image class="detail-photo" :src="url" :data-url="url" mode="aspectFit" @error="photoFailed" />
              </swiper-item>
            </swiper>
            <view v-else class="photo-empty product-missing">商品暂无图片</view>
            <view class="spread gap">
              <text class="cost">{{ money(product.price_cents) }}</text>
              <text class="mini">{{ product.stock ? '库存 ' + product.stock + ' 件' : '暂时缺货' }}</text>
            </view>
            <text class="strong">{{ product.name }}</text>
            <text v-if="product.merchant_name" class="muted">{{ product.merchant_name }}</text>
            <text v-if="product.description" class="sub detail-description">{{ product.description }}</text>
            <view class="spread divider">
              <view class="line step">
                <button :disabled="busy || detailQuantity <= 1" @tap="detailQuantity--">−</button>
                <text class="num">{{ detailQuantity }}</text>
                <button :disabled="busy || detailQuantity >= remaining" @tap="detailQuantity++">＋</button>
              </view>
              <button class="btn sm" :disabled="busy || !remaining" @tap="add(product, detailQuantity)">加入购物车</button>
            </view>
            <text v-if="product.stock && !remaining" class="mini">购物车内该商品已达可购数量</text>
            <button class="btn plain gap" :disabled="busy" @tap="openCart">查看购物车</button>
            <view class="divider">
              <text class="strong">商品评价</text>
              <text v-if="!reviews.length" class="muted gap">暂无评价</text>
              <view v-for="(row, index) in reviews" :key="index" class="product-review">
                <view class="spread">
                  <text class="review-score">{{ row.rating }} 分</text>
                  <text v-if="row.created_at" class="mini">{{ dateText(row.created_at * 1000) }}</text>
                </view>
                <text v-if="row.content" class="sub">{{ row.content }}</text>
              </view>
            </view>
          </view>
        </ShopSheet>
        <DeliveryAddress
          v-if="drawer === 'address'"
          :addresses="addresses"
          :communities="communities"
          :current="selected?.id"
          :busy="busy"
          @close="close"
          @select="select"
          @add="addAddress"
        />
        <ShopSheet v-if="drawer === 'quote'" title="确认订单" :busy="busy" @close="close">
          <text class="sub">{{ selected.name }} · {{ selected.phone }}</text
          ><text class="strong">{{ selected.detail }}</text>
          <view class="divider" v-for="(group, index) in estimate.groups" :key="group.merchant_id">
            <text v-if="estimate.groups.length > 1" class="badge">分单 {{ index + 1 }}</text>
            <view v-for="line in group.items" :key="line.product_id" class="pair">
              <view class="grow"
                ><text>{{ line.name }}{{ kind === 'ticket' ? ' · 水票' : '' }}</text
                ><text class="muted"
                  >{{ money(line.price_cents) }} × {{ line.quantity }}</text
                ></view
              >
              <text>{{ money(line.price_cents * line.quantity) }}</text>
            </view>
          </view>
          <view class="spread gap"
            ><text class="muted"
              >合计 {{ estimate.quantity }} 件 · {{ estimate.groups.length }} 笔订单</text
            ><text class="cost">{{ money(estimate.total_cents) }}</text></view
          >
          <text v-if="estimate.groups.length > 1" class="notice"
            >将按商家拆单，提交后请分别付款。</text
          >
          <button :disabled="busy" class="btn gap" @tap="place">提交订单</button>
        </ShopSheet>
        <ShopSheet v-if="drawer === 'pay'" title="收银台" :busy="busy" @close="close">
          <view class="center gap"
            ><text class="muted">应付金额</text
            ><text class="headline">{{ money(order.total_cents) }}</text></view
          >
          <view>
            <view v-if="checking" class="gap">
              <text v-if="methods.length" class="muted center">订单暂未付款，可继续使用原支付方式。若已扣款，请先查询结果。</text>
              <text v-else class="muted center">已发起{{ walletName(checking) }}，请先核对付款结果。</text>
              <button class="btn gap" @tap="checkPaid" :disabled="busy">查询付款结果</button>
            </view>
            <text class="notice" v-else-if="!methods.length">{{ paymentHint }}</text>
            <button
              v-for="method in methods"
              :key="method.id"
              :disabled="busy"
              class="btn soft gap"
              @tap="pay(method)"
              >{{ checking ? '继续使用' : '' }}{{ method.name }}</button
            >
            <text v-if="hasSimulation" class="mini center gap">模拟付款不会扣款</text>
          </view>
        </ShopSheet>
        <ShopSheet v-if="drawer === 'code'" title="电子水票核销码" :busy="busy" @close="close">
          <WaterQr v-if="preview() && holder.scene && seconds > 0" :value="holder.scene" />
          <image
            v-if="holder.image && seconds > 0"
            :src="holder.image"
            class="code"
            mode="aspectFit"
          />
          <view class="center gap"
            ><text class="strong mono" selectable>{{
              seconds > 0 ? (preview() ? '' : holder.scene) : '核销码已过期'
            }}</text>
            <text v-if="seconds > 0" class="muted">{{ seconds }} 秒后失效</text></view
          >
          <text class="notice">{{ holder.note }}</text>
          <button class="btn soft gap" :disabled="busy" @tap="showCode(true)">更换核销码</button>
        </ShopSheet>
        <TrackingSheet v-if="drawer === 'tracking'" :row="order" @close="close" />
        <ShopSheet v-if="drawer === 'refund'" title="订单售后" :busy="busy" @close="close">
          <text class="sub" selectable>{{ order.number }}</text>
          <view class="block" v-if="order.refund">
            <view class="spread"><text class="strong">{{ refundState[order.refund.status] || '售后处理中' }}</text>
              <text class="link" @tap="orderAction(order, 'refund')">刷新进度</text></view>
            <text class="sub" selectable>售后编号 {{ order.refund.id }}</text>
            <text class="sub">申请原因 · {{ order.refund.reason }}</text>
            <text class="sub" v-if="order.refund.note">处理意见 · {{ order.refund.note }}</text>
            <text class="sub" v-if="order.refund.amount_cents != null && order.refund.status !== 'rejected'">
              {{ order.refund.status === 'requested' ? '预计退款' : '退款金额' }} {{ money(order.refund.amount_cents) }}
            </text>
            <text class="sub" v-if="order.refund.approved_compensation_cents">
              已批准赔偿 {{ money(order.refund.approved_compensation_cents) }}
            </text>
          </view>
          <template v-if="canRefund(order)">
            <text v-if="order.kind === 'ticket'" class="notice">只退尚未核销的水票。提交后暂不可核销，审核通过后未用水票作废。</text>
            <view v-else class="tabs">
              <view :class="['tab', {active: refundType === 'refund'}]" @tap="refundType = 'refund'">普通退款</view>
              <view :class="['tab', {active: refundType === 'counterfeit'}]" @tap="refundType = 'counterfeit'">假货赔付</view>
            </view>
            <textarea class="area gap" v-model="refundReason" maxlength="2000" :disabled="busy" placeholder="请填写退款原因或商品问题" />
            <button class="btn gap" :disabled="busy" @tap="submitRefund">{{ order.refund ? '重新提交申请' : '提交退款申请' }}</button>
          </template>
        </ShopSheet>
        <ShopSheet v-if="drawer === 'review'" title="评价订单" :busy="busy" @close="close">
          <view class="line gap"
            ><text class="muted">评分</text>
            <view v-for="n in 5" :key="n" @tap="rating = n"
              ><uni-icons :type="rating >= n ? 'star-filled' : 'star'" size="27" color="#ebaf35"
            /></view>
          </view>
          <textarea
            class="area"
            v-model="comment"
            maxlength="500"
            placeholder="说说商品和服务体验"
          />
          <button class="btn gap" :disabled="busy" @tap="review">提交评价</button>
        </ShopSheet>
      </template>
    </view>
  </s-layout>
</template>
<script setup>
  import { ref, computed } from 'vue';
  import { onLoad, onHide, onUnload } from '@dcloudio/uni-app';
  import { shoppingEntry } from '../mall-mode.js';
  import { useWork, request, configured, preview, toast, path, root, openPage, confirm } from './work.js';
  import { createKey, money, dateText } from './model.js';
  import { allowedPayments, retryPayments, browserKind, shoppingTabs, checkoutPath, purchaseBody, nextQuantity, cover } from './shopping.js';
  import { canRefund, refundRequest, refundState } from './refunds.js';
  import { payOrder, refreshPayment, resumePayment, clearPayment } from './payments.js';
  import { supportsWallet, walletName } from '../../utils/payment-wallets.js';
  // #ifdef APP-PLUS
  import { installedPayments } from './app-pay.js';
  // #endif
  import WorkState from './WorkState.vue';
  import ShopSheet from '../liyun-shared/ShopSheet.vue';
  import TrackingSheet from './TrackingSheet.vue';
  import BuyerOrders from './BuyerOrders.vue';
  import DeliveryAddress from './DeliveryAddress.vue';
  import WaterQr from '../liyun-shared/WaterQr.vue';

  const tabKeys = Object.keys(shoppingTabs),
    tab = ref('water');
  const titles = { water: '门店可送', ticket: '购买水票', goods: '产地好物', cart: '购物车' };
  const buyText = { water: '立即订水', ticket: '购买水票', goods: '立即购买' };
  const messages = ref([]), expanded = ref(false);
  const list = ref([]),
    cart = ref({ items: [] }),
    addresses = ref([]),
    communities = ref([]),
    caps = ref({}),
    tickets = ref({}),
    progress = ref({});
  const quantities = ref({}),
    addressId = ref(''),
    more = ref(false),
    query = ref(''),
    drawer = ref(''),
    estimate = ref({}),
    kind = ref('');
  const order = ref({}),
    holder = ref({}),
    seconds = ref(0),
    rating = ref(5),
    comment = ref('');
  let client = 'unsupported';
  // #ifdef H5
  client = browserKind(navigator.userAgent);
  // #endif
  // #ifdef MP-WEIXIN
  client = 'mp-weixin';
  // #endif
  // #ifdef APP-PLUS
  client = 'app';
  // #endif
  const paymentHint = client === 'wechat-browser'
    ? '请用手机浏览器打开商城，登录后在订单中使用支付宝付款。'
    : '该商家在当前客户端暂无可用的支付方式，订单已保留。';
  const refundType = ref('refund'), refundReason = ref('');
  const checking = ref('');
  const available = ref([]);
  let pageNumber = 1,
    filter = '',
    openAddresses = false,
    receipt = null,
    timer = null,
    account = '',
    giftKey = '';
  const methods = computed(() => checking.value
    ? retryPayments(available.value, checking.value, order.value.provider_state)
    : available.value);
  async function cashier(row, verifiedProvider = '') {
    const current = loadSequence;
    if (row.user_id !== account) throw new Error('账户已切换，请重新核对订单');
    const info = await request('/payments/methods?orderId=' + path(row.id));
    if (current !== loadSequence) return;
    let options = allowedPayments({
      payment_methods: info.methods, payments: true, sandbox: info.simulation && caps.value.sandbox,
    }, client);
    // #ifdef APP-PLUS
    options = preview() || info.simulation || caps.value.sandbox ? [] : await installedPayments(options);
    if (current !== loadSequence) return;
    // #endif
    const pending = resumePayment(account, row.id);
    const provider = info.pending_provider || verifiedProvider || pending?.method || '';
    if (provider && !supportsWallet(provider))
      throw new Error('订单已在其他渠道发起付款，请回到原支付渠道核对结果，避免重复付款');
    if ((verifiedProvider && verifiedProvider !== provider) || (pending && pending.method !== provider) ||
        (pending?.total_cents != null && pending.total_cents !== row.total_cents))
      throw new Error('支付渠道或订单已变更，请重新核对');
    available.value = options;
    // A list row, SDK callback or cached record cannot authorize a retry. Only a fresh server query can.
    order.value = { ...row };
    if (!verifiedProvider) delete order.value.provider_state;
    checking.value = provider;
    drawer.value = 'pay';
  }
  const hasSimulation = computed(() => methods.value.some((m) => m.simulated));
  const selected = computed(
    () =>
      addresses.value.find((a) => a.id === addressId.value) ||
      addresses.value.find((a) => a.is_default) ||
      addresses.value[0],
  );
  let initialProduct = '', preferredWater = '', detailId = '', detailSequence = 0, loadSequence = 0;
  const product = ref(null), detailError = ref(''), detailLoading = ref(false);
  const detailQuantity = ref(1), failedPhotos = ref([]);
  const canInspect = computed(() => me.value?.online && ['goods', 'cart'].includes(tab.value));
  const photos = computed(() => imageUrls(product.value));
  const reviews = computed(() => Array.isArray(product.value?.reviews)
    ? product.value.reviews.filter((r) => Number.isInteger(r?.rating) && r.rating >= 1 && r.rating <= 5)
    : []);
  const remaining = computed(() => {
    if (!product.value) return 0;
    const inCart = cart.value.items.find((item) => (item.product_id || item.id) === product.value.id);
    return Math.max(0, Math.min(10000, product.value.stock) - (inCart?.quantity || 0));
  });
  function imageUrls(item) {
    if (!Array.isArray(item?.images)) return [];
    const origin = configured.replace(/\/mall-api$/, '');
    const urls = item.images
      .filter((image) => typeof image?.url === 'string' && /^\/mall-api\/media\/[\w-]+$/.test(image.url))
      .map((image) => origin + image.url)
      .filter((url) => !failedPhotos.value.includes(url));
    return [...new Set(urls)];
  }
  function itemPicture(item) {
    if (!preview()) return imageUrls(item)[0] || '';
    return item.photo || cover(item, configured);
  }
  function photoFailed(event) {
    const url = event.currentTarget.dataset.url;
    if (url && !failedPhotos.value.includes(url)) failedPhotos.value.push(url);
  }
  function clearProduct() {
    ++detailSequence;
    detailId = '';
    product.value = null;
    detailQuantity.value = 1;
    detailLoading.value = false;
    detailError.value = '';
  }
  async function loadProduct(id) {
    if (!id || preview()) return;
    clearProduct();
    const current = detailSequence;
    detailId = id;
    drawer.value = 'product';
    detailLoading.value = true;
    try {
      const row = await request('/catalog/products/' + path(id));
      if (current !== detailSequence || preview()) return;
      if (row?.id !== id || row.kind !== 'goods' || !row.name ||
          !Number.isSafeInteger(row.stock) || row.stock < 0 ||
          !Number.isSafeInteger(row.price_cents) || row.price_cents < 0)
        throw new Error('商品信息异常，请刷新后重试');
      product.value = row;
      detailQuantity.value = Math.max(1, Math.min(quantities.value[id] || 1, remaining.value));
    } catch (e) {
      if (current !== detailSequence) return;
      detailError.value = e.status === 404 ? '商品已下架或不存在' : e.message || '商品详情加载失败';
    } finally {
      if (current === detailSequence) detailLoading.value = false;
    }
  }
  function showProduct(item) {
    if (canInspect.value && !drawer.value)
      run(() => { void loadProduct(item.product_id || item.id); });
  }
  function retryProduct() {
    run(() => { void loadProduct(detailId); });
  }
  function openCart() {
    close();
    switchTab('cart');
  }
  let returnedOrderId;
  onLoad((q) => {
    const target = shoppingEntry(q);
    if (tabKeys.includes(target.tab)) tab.value = target.tab;
    openAddresses = target.tab === 'addresses';
    // #ifdef H5
    // Use only the order reference from the return URL. All payment state comes from the server.
    if (!preview() && target.tab === 'orders' && q?.orderId !== undefined)
      returnedOrderId = typeof q.orderId === 'string' && /^[\w-]{1,96}$/.test(q.orderId) ? q.orderId : null;
    // #endif
    if (!preview() && target.tab === 'goods') {
      filter = query.value = target.query || '';
      initialProduct = target.productId || '';
    }
    if (!preview() && target.tab === 'water') preferredWater = target.productId || '';
  });
  function clearCode() {
    if (timer) clearInterval(timer);
    timer = null;
    holder.value = {};
    seconds.value = 0;
  }
  function close() {
    drawer.value = '';
    clearProduct();
    clearCode();
    checking.value = '';
    available.value = [];
    receipt = null;
    estimate.value = {};
  }
  function leave() {
    ++loadSequence;
    ++readSequence;
    if (drawer.value === 'product') close();
    else clearCode();
  }
  onHide(leave);
  onUnload(() => { leave(); close(); });
  const { me, error, busy, refresh, run, currentSession } = useWork('customer', async (person) => {
    const current = ++loadSequence;
    ++readSequence;
    close();
    failedPhotos.value = [];
    if (person.id !== account) {
      if (account) {
        returnedOrderId = undefined;
        query.value = filter = initialProduct = preferredWater = '';
        openAddresses = false;
      }
      addressId.value = '';
      order.value = {};
      cart.value = { items: [] };
      list.value = [];
      addresses.value = [];
      messages.value = [];
      expanded.value = false;
      account = person.id;
      giftKey = '';
    }
    const [a, b, c, d] = await Promise.all([
      request('/addresses'),
      request('/bootstrap'),
      request('/cart'),
      request('/communities?city_id=' + path(person.city_id || '')),
    ]);
    if (current !== loadSequence) return;
    addresses.value = a.items;
    caps.value = b.capabilities;
    cart.value = c;
    communities.value = d.items;
    await read(person);
    if (current !== loadSequence) return;
    if (initialProduct && tab.value === 'goods') {
      const id = initialProduct;
      initialProduct = '';
      void loadProduct(id);
    } else if (openAddresses) {
      drawer.value = 'address';
      openAddresses = false;
    } else if (tab.value === 'orders' && !preview()) {
      const id = returnedOrderId;
      returnedOrderId = undefined;
      if (id === null) return;
      let pending = resumePayment(person.id, id);
      // #ifdef H5
      // A different browser may receive the return URL without the checkout cache.
      if (id && !pending) {
        const known = list.value.find((row) => row.id === id);
        if (known?.user_id !== person.id || known.status !== 'pending_payment') return;
        try {
          const info = await request('/payments/methods?orderId=' + path(id));
          if (current !== loadSequence || info.pending_provider !== 'alipay') return;
          pending = { id, method: 'alipay' };
        } catch {
          toast('付款状态待确认，请从订单中重新查询');
          return;
        }
      }
      // #endif
      if (pending) {
        try {
          const known = list.value.find((item) => item.id === pending.id);
          if (known && known.user_id !== person.id) throw new Error('账户已切换，请刷新订单');
          const row = await refreshPayment(pending.id, pending.method,
            known || { id: pending.id, user_id: person.id, total_cents: pending.total_cents });
          if (current !== loadSequence) return;
          if (row.status === 'pending_payment') await cashier(row, pending.method);
          else await paid(row, person);
        } catch (e) {
          // A transport 404 does not certify that the provider has no transaction.
          if (e.status === 404 && client === 'mp-weixin') clearPayment(pending.id, person.id);
          toast('付款状态待确认，请从订单中重新查询');
        }
      }
    }
  }, () => client === 'app' && busy.value && drawer.value === 'pay');

  let readSequence = 0;
  async function read(person, number = 1, mode = tab.value) {
    const generation = ++readSequence;
    let results,
      next = false;
    if (mode === 'goods' || mode === 'orders') {
      const endpoint =
        mode === 'goods'
          ? '/catalog/products?city_id=' +
            path(selected.value?.city_id || person.city_id || '') +
            '&q=' +
            path(filter)
          : '/orders?kind=';
      const data = await request(endpoint + '&page=' + number + '&page_size=20');
      results = data.items;
      next = number * 20 < data.total;
    } else if (mode === 'cart') results = cart.value.items;
    else {
      const data = await request('/water');
      if (generation !== readSequence) return;
      results = data.products;
      if (mode === 'water' && preferredWater) {
        const index = results.findIndex((item) => item.id === preferredWater);
        if (index > 0) results = [results[index], ...results.slice(0, index), ...results.slice(index + 1)];
      }
      tickets.value = data.tickets;
      progress.value = data.progress;
    }
    if (generation !== readSequence) return;
    if (mode === 'orders' && number === 1) {
      expanded.value = false;
      // Notifications must not block the main order list or leak across account switches.
      if (preview()) {
        messages.value = results.slice(0, 5).map((row) => ({
          event_id: row.id, number: row.number, created_at: row.created_at, message: '订单已提交',
        }));
      } else {
        const user = person.id;
        request('/work/inbox').then((items) => {
          if (generation === readSequence && account === user) messages.value = items;
        }).catch(() => {
          if (generation === readSequence && account === user) messages.value = [];
        });
      }
    }
    tab.value = mode;
    if (number === 1) quantities.value = {};
    list.value = number === 1 ? results : list.value.concat(results);
    pageNumber = number;
    more.value = next;
  }
  async function showTab(mode, person) {
    await read(person, 1, mode);
  }
  const switchTab = (mode) => run((person) => showTab(mode, person));
  const loadMore = () => run((person) => read(person, pageNumber + 1));
  const search = () =>
    run((person) => {
      filter = query.value.trim();
      return read(person);
    });
  const qty = (item) => (tab.value === 'cart' ? item.quantity : quantities.value[item.id] || 1);

  async function chooseAddress(address, person) {
    addressId.value = address.id;
    giftKey = '';
    close();
    if (tab.value === 'goods') await read(person);
  }
  function select(addr) {
    run((person) => chooseAddress(addr, person));
  }
  function addAddress(data) {
    run(async (person) => {
      const added = await request('/addresses', data);
      addresses.value.unshift(added);
      await chooseAddress(added, person);
      toast('已选用新地址');
    });
  }
  function changeCart(next) {
    cart.value = next;
    if (tab.value === 'cart') list.value = next.items;
  }
  function adjust(item, delta) {
    if (busy.value) return;
    const quantity = nextQuantity(qty(item), delta, item.stock, tab.value === 'ticket');
    if (!quantity || quantity === qty(item)) return;
    if (tab.value === 'cart')
      run(async () =>
        changeCart(await request('/cart/items/' + path(item.id), { quantity }, 'PATCH')),
      );
    else quantities.value[item.id] = quantity;
  }
  function add(item, quantity = qty(item)) {
    run(async (person) => {
      const fromDetail = drawer.value === 'product';
      if (fromDetail && (product.value?.id !== item.id || quantity > remaining.value))
        throw new Error('请核对商品和可购数量');
      const current = loadSequence;
      const next = await request('/cart/items', { product_id: item.id, quantity });
      if (current !== loadSequence || account !== person.id) return;
      changeCart(next);
      if (fromDetail) detailQuantity.value = 1;
      toast('已加入购物车');
    });
  }
  function remove(item) {
    run(async () => {
      if (await confirm('移除商品', '确定移除 ' + item.name + ' 吗？'))
        changeCart(await request('/cart/items/' + path(item.id), undefined, 'DELETE'));
    });
  }
  function quote(item) {
    run(async () => {
      if (!selected.value) {
        drawer.value = 'address';
        return;
      }
      const buying = tab.value === 'cart' ? 'goods' : tab.value;
      const lines = item ? [{ ...item, quantity: qty(item) }] : cart.value.items;
      const body = purchaseBody(buying, lines, selected.value.id, createKey(), tab.value === 'cart');
      const totals = await request('/orders/settlement?kind=' + buying, body);
      estimate.value = totals;
      kind.value = buying;
      receipt = { ...body, quote_hash: totals.quote_hash };
      drawer.value = 'quote';
    });
  }
  function place() {
    run(async (person) => {
      if (!receipt) return;
      const current = loadSequence;
      const fromCart = receipt.from_cart;
      let result;
      try {
        result = await request(checkoutPath[kind.value], receipt);
      } catch (e) {
        if (['QUOTE_CHANGED', 'OUT_OF_STOCK', 'PRODUCT_UNAVAILABLE', 'CART_CHANGED'].includes(e.code)) {
          close();
          if (tab.value === 'cart') changeCart(await request('/cart'));
          await read(person);
        }
        throw e;
      }
      if (current !== loadSequence) return;
      close();
      // The checkout response is authoritative even if a subsequent read fails.
      const created = result.orders;
      tab.value = 'orders';
      list.value = created;
      more.value = false;
      messages.value = [];
      quantities.value = {};
      if (fromCart) cart.value = { items: [] };
      let incomplete = false;
      let cashierUnavailable = false;
      function refreshFailed(error) {
        if (error?.status === 401 || error?.code === 'STALE') throw error;
        incomplete = true;
      }
      await Promise.all([
        showTab('orders', person).catch(refreshFailed),
        request('/cart').then((next) => {
          if (current === loadSequence) cart.value = next;
        }, refreshFailed),
        created.length === 1 && created[0].status === 'pending_payment'
          ? cashier(created[0]).catch((error) => {
              refreshFailed(error);
              cashierUnavailable = true;
            })
          : null,
      ]);
      if (current !== loadSequence) return;
      if (created.length > 1) toast('订单已按商家拆分，请分别支付');
      else if (cashierUnavailable) toast('订单已创建，请在订单列表重试付款');
      else if (incomplete) toast('订单已创建，部分信息未刷新，请勿重复下单');
    });
  }
  function redeem() {
    run(async (person) => {
      if (!selected.value) {
        drawer.value = 'address';
        return;
      }
      if (!(await confirm('兑换赠水', '确认配送至 ' + selected.value.detail + ' 吗？'))) return;
      if (!giftKey) giftKey = createKey();
      await request('/water/redeem', { address_id: selected.value.id, idempotency_key: giftKey });
      giftKey = '';
      await showTab('orders', person);
    });
  }

  function submitRefund() {
    run(async (person) => {
      if (preview()) throw new Error('请登录会员服务办理售后');
      const current = order.value;
      const body = refundRequest(current, refundType.value, refundReason.value);
      const description = body.type === 'counterfeit' ? '假货赔付' : '退款';
      if (!(await confirm('确认' + description + '申请', current.number + ' · 提交后请在售后进度中查看办理结果。', '提交'))) return;
      await request('/orders/' + path(current.id) + '/refunds', body);
      close();
      toast('申请已提交，请在售后进度中查看');
      await read(person);
    });
  }
  function orderAction(row, action) {
    if (action === 'tracking') {
      if (busy.value || drawer.value) return;
      order.value = row;
      drawer.value = 'tracking';
      return;
    }
    if (action === 'ticket') {
      switchTab('ticket');
      return;
    }
    run(async (person) => {
      if (action === 'refund') {
        if (preview()) throw new Error('请登录会员服务办理售后');
        const updated = await request('/orders/' + path(row.id));
        if (updated.id !== row.id || updated.user_id !== person.id) throw new Error('请刷新后重新核对订单');
        list.value = list.value.map((item) => item.id === row.id ? updated : item);
        if (drawer.value !== 'refund') {
          refundType.value = 'refund';
          refundReason.value = '';
        }
        order.value = updated;
        drawer.value = 'refund';
        return;
      }
      order.value = row;
      if (action === 'pay') {
        await cashier(row);
        return;
      }
      if (action === 'review') {
        rating.value = 5;
        comment.value = '';
        drawer.value = 'review';
        return;
      }
      const receive = action === 'receive';
      if (
        !(await confirm(
          receive ? '确认收货' : '取消订单',
          receive ? '请确认商品已全部收到。' : '确定取消这笔待付款订单吗？',
        ))
      )
        return;
      await request('/orders/' + path(row.id) + '/' + action, {});
      if (action === 'cancel' && !preview()) clearPayment(row.id, person.id);
      await read(person);
      toast(receive ? '已确认收货' : '已取消订单');
    });
  }
  function review() {
    run(async (person) => {
      if (!comment.value.trim()) throw new Error('请填写评价');
      await request('/orders/' + path(order.value.id) + '/review', {
        rating: rating.value,
        content: comment.value.trim(),
      });
      close();
      await read(person);
      toast('评价已提交');
    });
  }
  async function paid(result, person) {
    if (!result?.id || result.user_id !== person.id) throw new Error('请重新核对订单');
    if (result.status === 'pending_payment') {
      order.value = result;
      toast('暂未确认付款，请稍后查询，避免重复付款');
      return;
    }
    if (!preview()) clearPayment(result.id, person.id);
    close();
    await read(person);
    if (result.paid_at && ['paid', 'shipped', 'delivered', 'completed'].includes(result.status)) toast('付款已确认');
    else toast('订单状态已更新，请核对订单详情');
  }
  function pay(selection) {
    run(async (person) => {
      const current = order.value;
      const method = methods.value.find((m) => m.id === selection.id && m.channel === selection.channel);
      if (current.user_id !== person.id || !method)
        throw new Error('请重新确认订单和支付方式');
      if (preview()) {
        if (!method.simulated || !(await confirm('确认模拟支付', method.name + ' · ' + money(current.total_cents) + '，不会产生实际扣款。', '确认支付'))) return;
        const sample = await request('/orders/' + path(current.id) + '/pay-sample', { name: method.name });
        return paid(sample, person);
      }
      let result;
      // Returning from a native wallet can re-open the page with a different session.
      const active = () => !['app', 'wap', 'page'].includes(method.channel) || (currentSession() &&
        drawer.value === 'pay' && account === person.id && order.value.id === current.id);
      try {
        result = await payOrder(current, method, active);
      } finally {
        const pending = active() && resumePayment(person.id, current.id);
        if (pending) {
          checking.value = pending.method;
          order.value = { ...current, provider_state: null };
        }
      }
      if (!result || !active()) return;
      if (result.redirected) {
        checking.value = method.id;
        return;
      }
      if (result.id !== current.id) throw new Error('订单信息有变化，请刷新核对');
      await paid(result, person);
    });
  }
  function checkPaid() {
    run(async (person) => {
      const expected = order.value;
      const provider = checking.value;
      if (expected.user_id !== person.id) throw new Error('账户已切换，请重新核对订单');
      order.value = { ...expected, provider_state: null };
      const result = await refreshPayment(expected.id, provider, expected);
      if (!currentSession() || drawer.value !== 'pay' || order.value.id !== expected.id ||
          checking.value !== provider) return;
      await paid(result, person);
    });
  }
  function showCode(reissue) {
    run(async () => {
      const data = await request('/water/tickets/holder-code?refresh=' + reissue);
      clearCode();
      holder.value = data;
      tickets.value = { ...tickets.value, ...data.tickets };
      const until = Date.now() + data.ttl_seconds * 1000;
      seconds.value = data.ttl_seconds;
      drawer.value = 'code';
      timer = setInterval(() => {
        seconds.value = Math.max(0, Math.ceil((until - Date.now()) / 1000));
        if (!seconds.value) clearCode();
      }, 1000);
    });
  }
</script>
<style lang="scss">
  @import './work.scss';
</style>
<style scoped>
  .message-list .notice {
    display: flex;
    flex-direction: column;
    gap: 8rpx;
    margin-top: 18rpx;
    padding-top: 16rpx;
    border-top: 1rpx solid #edf2f2;
    color: #183f3e;
    font-size: 26rpx;
  }
  .market .account-bar {
    padding: 0 6rpx 14rpx;
  }
  .market .scene {
    position: relative;
    height: 245rpx;
    overflow: hidden;
    background: #0a544e;
    padding: 0;
  }
  .bg,
  .tint {
    position: absolute;
    width: 100%;
    height: 100%;
    inset: 0;
  }
  .tint {
    background: linear-gradient(90deg, #073932e6, rgba(10, 71, 58, 0.42) 58%, transparent);
  }
  .intro {
    position: absolute;
    color: white;
    left: 32rpx;
    bottom: 29rpx;
  }
  .caption {
    display: block;
    font-size: 23rpx;
    color: #e9fcf1;
    margin: 8rpx 0;
  }
  .picture {
    width: 176rpx;
    height: 166rpx;
    flex-shrink: 0;
    background: #ecf4f1;
    border-radius: 20rpx;
  }
  .market .list-head {
    padding: 5rpx 6rpx 20rpx;
  }
  .market .destination {
    padding: 21rpx 25rpx;
  }
  .market .search {
    margin-bottom: 19rpx;
  }
  .market .search .input {
    margin: 0;
    background: white;
  }
  .market .offer .cost {
    color: #08786d;
  }
  .market .product-link {
    display: inline-block;
    margin-top: 6rpx;
    font-size: 24rpx;
  }
  .photo-empty {
    display: flex;
    align-items: center;
    justify-content: center;
    color: #59736e;
    font-size: 24rpx;
  }
  .product-missing {
    height: 168rpx;
    background: #edf5f2;
    border-radius: 20rpx;
  }
  .product-gallery {
    width: 100%;
    height: 390rpx;
    border-radius: 20rpx;
    overflow: hidden;
    background: #f5f8f7;
  }
  .detail-photo {
    width: 100%;
    height: 100%;
  }
  .product-detail {
    overflow-wrap: anywhere;
  }
  .detail-description {
    white-space: pre-wrap;
  }
  .product-review {
    padding: 18rpx 0;
    border-bottom: 1rpx solid #edf2f2;
  }
  .review-score {
    color: #95611d;
    font-size: 26rpx;
    font-weight: 600;
  }
  .market .step button {
    background: #e8f5ef;
    border-radius: 15rpx;
    font-size: 30rpx;
    line-height: 56rpx;
    color: #08786d;
    width: 56rpx;
    padding: 0;
    margin: 0;
  }
  .market .step button[disabled] {
    color: #91aca5;
    background: #f2f6f4;
  }
  .step .num {
    min-width: 43rpx;
    text-align: center;
  }
  .code {
    display: block;
    width: 380rpx;
    height: 380rpx;
    margin: 20rpx auto;
  }
</style>
