<template>
  <s-layout title="社区服务工作台" :on-share-app-message="false">
    <view class="water-page">
      <view class="workbench-hero">
        <view class="water-stack">
          <text class="hero-title">社区服务工作台</text>
          <text class="hero-note">模拟数据 · 门店交接、配送履约与票务</text>
        </view>
        <text class="hero-link" @tap="waterLink('community')">回社区订水 ›</text>
      </view>

      <view class="water-panel">
        <view class="water-row">
          <text class="water-subtitle">工作台模拟身份</text>
          <text class="water-tag">{{ roleLabels[actor.role] }}</text>
        </view>
        <picker :range="waterActors" range-key="name" :value="actorIndex" @change="selectActor">
          <view class="water-select role-select"
            ><text>{{ actor.name }}</text
            ><text>⌄</text></view
          >
        </picker>
      </view>

      <view class="water-panel water-row">
        <text class="water-subtitle">商家经营</text>
        <text class="water-tag" @tap="openBusiness">合同、质检与结算 ›</text>
      </view>

      <view class="water-segment">
        <su-tabs
          :list="tabs"
          :current="tab"
          :scrollable="false"
          line-color="#087d70"
          :active-style="{ color: '#087d70', fontWeight: '700' }"
          @change="selectTab"
        />
      </view>
      <text v-if="feedback" class="water-notice" :class="{ error: feedbackError }">{{
        feedback
      }}</text>

      <template v-if="tab === 0">
        <form :key="merchantVersion" class="water-panel merchant-form" @submit="submitMerchant">
          <text class="water-title">商户入驻申请</text>
          <text class="water-muted water-paragraph"
            >请使用模拟数据提交申请，平台票务员可模拟审核。</text
          >
          <view class="water-field">
            <text class="water-field-label">商户名称</text>
            <input
              name="name"
              v-model.trim="merchant.name"
              class="water-input"
              maxlength="60"
              placeholder="填写门店或公司名称"
            />
          </view>
          <view class="water-field">
            <text class="water-field-label">联系人</text>
            <input
              name="contact"
              v-model.trim="merchant.contact"
              class="water-input"
              maxlength="25"
              placeholder="填写联系人"
            />
          </view>
          <view class="water-field">
            <text class="water-field-label">联系电话</text>
            <input
              name="phone"
              v-model.trim="merchant.phone"
              class="water-input"
              type="number"
              maxlength="11"
              placeholder="填写模拟手机号码"
            />
          </view>
          <view class="water-field">
            <text class="water-field-label">经营区域</text>
            <view class="water-row">
              <picker
                class="scope-picker"
                :range="waterCities"
                range-key="name"
                :value="merchantCityIndex"
                @change="selectMerchantCity"
              >
                <view class="water-select"
                  ><text>{{ merchantCity?.name }}</text
                  ><text>⌄</text></view
                >
              </picker>
              <picker
                class="scope-picker"
                :range="merchantCommunities"
                range-key="name"
                :value="merchantCommunityIndex"
                :disabled="!merchantCommunities.length"
                @change="selectMerchantCommunity"
              >
                <view class="water-select"
                  ><text>{{ merchantCommunity?.name || '暂无开通小区' }}</text
                  ><text>⌄</text></view
                >
              </picker>
            </view>
          </view>
          <view class="water-field">
            <text class="water-field-label">执照登记号</text>
            <input
              name="license"
              v-model.trim="merchant.license"
              class="water-input"
              maxlength="24"
              placeholder="填写 8–24 位模拟登记号"
            />
          </view>
          <button class="water-button wide" form-type="submit">提交模拟申请</button>
        </form>

        <view class="water-panel">
          <text class="water-subtitle">{{
            actor.role === 'admin' ? '平台入驻审核' : '我的入驻进度'
          }}</text>
          <view class="water-rule work-item" v-for="item in merchantQueue" :key="item.id">
            <view class="water-row">
              <view class="water-stack"
                ><text>{{ item.name }}</text
                ><text class="water-muted"
                  >{{ item.id }} · {{ waterDate(item.createdAt) }}</text
                ></view
              >
              <text class="water-tag" :class="{ done: item.status !== 'pending' }">{{
                merchantLabels[item.status]
              }}</text>
            </view>
            <text v-if="item.note" class="water-muted water-paragraph"
              >审核说明：{{ item.note }}</text
            >
            <view v-if="actor.role === 'admin' && item.status === 'pending'" class="water-actions">
              <button class="water-button small" @tap="approveMerchant(item, true)"
                >通过申请</button
              >
              <button class="water-button ghost small" @tap="openText(item, 'reject')"
                >驳回申请</button
              >
            </view>
          </view>
          <text v-if="!merchantQueue.length" class="water-empty">暂无入驻申请</text>
        </view>
      </template>

      <template v-else-if="tab === 1">
        <view class="water-panel">
          <text class="water-title">发放水票</text>
          <text v-if="actor.role !== 'admin'" class="water-notice"
            >切换到平台票务员后可发放电子水票和生成纸票。</text
          >
          <template v-else>
            <view class="water-actions">
              <button
                :class="['water-button', 'small', issueKind === 'electronic' ? '' : 'ghost']"
                @tap="issueKind = 'electronic'"
                >电子水票</button
              >
              <button
                :class="['water-button', 'small', issueKind === 'paper' ? '' : 'ghost']"
                @tap="issueKind = 'paper'"
                >纸质水票</button
              >
            </view>
            <view class="water-field">
              <text class="water-field-label">绑定门店</text>
              <picker
                :range="waterStores"
                range-key="name"
                :value="issue.storeIndex"
                @change="issue.storeIndex = Number($event.detail.value)"
              >
                <view class="water-select"
                  ><text>{{ issueStore.name }}</text
                  ><text>⌄</text></view
                >
              </picker>
            </view>
            <view class="water-field">
              <text class="water-field-label">适用商品</text>
              <picker
                :range="issueProducts"
                range-key="label"
                :value="issue.productIndex"
                @change="issue.productIndex = Number($event.detail.value)"
              >
                <view class="water-select"
                  ><text>{{ issueProduct.label }}</text
                  ><text>⌄</text></view
                >
              </picker>
            </view>
            <view v-if="issueKind === 'electronic'" class="water-field">
              <view class="water-row">
                <text class="water-field-label">收票账户编号</text>
                <text class="water-link" @tap="issue.customer = waterCustomer()"
                  >填入当前模拟账户</text
                >
              </view>
              <input
                v-model.trim="issue.customer"
                class="water-input"
                maxlength="40"
                placeholder="填写本机模拟用户编号"
              />
            </view>
            <view class="water-field">
              <text class="water-field-label">发放张数</text>
              <input
                v-model.number="issue.quantity"
                class="water-input"
                type="number"
                maxlength="3"
                placeholder="1 至 500 张"
              />
            </view>
            <button class="water-button wide" @tap="submitIssue">{{
              issueKind === 'paper' ? '生成纸票及二维码' : '发放电子水票'
            }}</button>
          </template>
        </view>
        <view v-if="actor.role === 'admin' && issueKind === 'electronic'" class="water-panel">
          <text class="water-subtitle">电子水票发放记录</text>
          <view class="water-rule work-item" v-for="item in electronicQueue" :key="item.id">
            <view class="water-row"
              ><text>{{ item.customer }} · {{ storeName(item.storeId) }}</text
              ><text class="water-tag">{{ item.remaining }} / {{ item.quantity }} 可用</text></view
            >
            <text class="water-muted">{{ item.id }} · {{ waterDate(item.createdAt) }}</text>
          </view>
          <text v-if="!electronicQueue.length" class="water-empty">暂无发放记录</text>
        </view>
        <view v-if="actor.role === 'admin' && issueKind === 'paper'" class="water-panel">
          <text class="water-subtitle">纸票记录</text>
          <view class="water-rule work-item" v-for="item in visiblePaper" :key="item.code">
            <view class="water-row">
              <view class="water-stack"
                ><text>{{ item.serial }} · {{ storeName(item.storeId) }}</text
                ><text class="water-muted">{{ item.batchId }}</text></view
              >
              <text class="water-tag" :class="{ done: item.status !== 'issued' }">{{
                paperLabels[item.status]
              }}</text>
            </view>
            <view class="water-actions">
              <button class="water-button ghost small" @tap="printed = item">查看双联票面</button>
              <button
                v-if="item.status === 'issued'"
                class="water-button ghost small"
                @tap="voidPaper(item)"
                >作废</button
              >
            </view>
          </view>
          <text v-if="!visiblePaper.length" class="water-empty">暂无纸票</text>
          <button
            v-if="paperQueue.length > visiblePaper.length"
            class="water-button ghost wide work-item"
            @tap="paperLimit += 10"
            >查看更多纸票</button
          >
        </view>
      </template>

      <template v-else-if="tab === 2">
        <view class="water-panel">
          <text class="water-title">电子与纸质水票核销</text>
          <text v-if="actor.role === 'admin'" class="water-notice"
            >请以门店或骑手身份执行核销。平台可在这里查看记录和审批退款。</text
          >
          <template v-else>
            <text class="water-muted water-paragraph"
              >请扫描客户出示的电子水票码或票面二维码，也可输入核销码后查询。</text
            >
            <view class="water-field">
              <input
                v-model.trim="scanInput"
                class="water-input"
                maxlength="160"
                placeholder="电子码、纸票码或纸票编号"
                @input="scanned = null"
              />
            </view>
            <view class="water-actions">
              <button class="water-button small" @tap="scanTicket">打开扫码</button>
              <button class="water-button ghost small" @tap="lookup">查询水票</button>
            </view>
            <view v-if="scanned" class="water-rule work-item">
              <view class="water-row">
                <view class="water-stack"
                  ><text>{{ scanned.title }}</text
                  ><text class="water-muted">{{
                    scanned.kind === 'paper'
                      ? storeName(scanned.paper.storeId)
                      : '共可核销 ' + scanned.max + ' 桶'
                  }}</text></view
                >
                <text class="water-tag">{{
                  scanned.kind === 'paper' ? '纸质水票' : '电子水票'
                }}</text>
              </view>
              <view v-if="scanned.kind === 'electronic'" class="water-field">
                <text class="water-field-label">本次交付桶数</text>
                <input
                  v-model.number="redeemCount"
                  class="water-input"
                  type="number"
                  maxlength="3"
                />
              </view>
              <button
                v-else
                class="water-button ghost small work-item"
                @tap="printed = scanned.paper"
                >查看双联票面</button
              >
              <button class="water-button wide work-item" @tap="confirmRedeem"
                >确认交付并核销</button
              >
            </view>
          </template>
        </view>

        <view v-if="actor.role === 'admin'" class="water-panel">
          <text class="water-subtitle">电子水票退款审批</text>
          <view v-for="item in refunds" :key="item.id" class="water-rule work-item">
            <view class="water-row"
              ><text>{{ item.title }}</text
              ><text class="water-tag warn">待审核</text></view
            >
            <text class="water-muted">{{ item.id }}</text>
            <view class="water-actions">
              <button class="water-button small" @tap="decideRefund(item, true)"
                >同意部分退款</button
              >
              <button class="water-button small ghost" @tap="decideRefund(item, false)"
                >驳回</button
              >
            </view>
          </view>
          <text v-if="!refunds.length" class="water-empty">暂无待审水票退款</text>
        </view>
        <view class="water-panel">
          <text class="water-subtitle">核销记录</text>
          <view v-for="item in redemptions" :key="item.id" class="water-row water-rule work-item">
            <view class="water-stack">
              <text
                >{{ item.kind === 'paper' ? item.entries[0].serial : '电子水票' }} ·
                {{ item.staffName }}</text
              >
              <text class="water-muted">{{ waterDate(item.createdAt) }}</text>
            </view>
            <text class="water-tag">−{{ item.quantity }} 桶</text>
          </view>
          <text v-if="!redemptions.length" class="water-empty">当前身份暂无核销记录</text>
        </view>
      </template>

      <template v-else>
        <view class="water-panel">
          <text class="water-title">{{
            actor.role === 'rider' ? '骑手配送任务' : '门店履约订单'
          }}</text>
          <text v-if="actor.role === 'admin'" class="water-notice"
            >请选择门店或骑手身份，查看其负责的订单。</text
          >
          <template v-else>
            <view class="water-actions">
              <button
                :class="['water-button', 'small', deliveryFilter === 'current' ? '' : 'ghost']"
                @tap="deliveryFilter = 'current'"
                >待办 {{ currentCount }}</button
              >
              <button
                :class="['water-button', 'small', deliveryFilter === 'history' ? '' : 'ghost']"
                @tap="deliveryFilter = 'history'"
                >配送记录 {{ historyCount }}</button
              >
            </view>
            <text class="water-muted water-paragraph">{{
              actor.role === 'rider'
                ? '仅可接取同城任务。接单后显示详细地址，送达后由顾客确认收货。'
                : '付款后核对实物并交付社区配送，骑手接单后开始配送。'
            }}</text>
          </template>
        </view>
        <template v-if="actor.role !== 'admin'">
          <view class="water-panel" v-for="item in deliveryItems" :key="item.id">
            <view class="water-row">
              <view class="water-stack"
                ><text class="water-subtitle">{{ item.title }} × {{ item.quantity }}</text
                ><text class="water-muted"
                  >{{ item.id }} · {{ storeName(item.storeId) }}</text
                ></view
              >
              <text class="water-tag">{{ waterOrderLabels[item.status] }}</text>
            </view>
            <text v-if="item.address" selectable class="water-muted water-paragraph">{{
              item.address
            }}</text>
            <view
              v-if="actor.role === 'store' && item.followups.length"
              class="water-rule work-item"
            >
              <text class="water-muted"
                >{{ waterDate(item.followups[0].at) }} · {{ item.followups[0].note }}</text
              >
            </view>
            <view class="water-actions">
              <button
                v-if="actor.role === 'store' && item.status === 'paid'"
                class="water-button small"
                @tap="fulfill(item, 'dispatch')"
                >交付社区配送</button
              >
              <button
                v-if="actor.role === 'store'"
                class="water-button ghost small"
                @tap="openText(item, 'followup')"
                >记录跟进</button
              >
              <button
                v-if="actor.role === 'rider' && item.status === 'shipped'"
                class="water-button small"
                @tap="fulfill(item, 'accept')"
                >接取任务</button
              >
              <button
                v-if="actor.role === 'rider' && item.status === 'delivering'"
                class="water-button small"
                @tap="fulfill(item, 'deliver')"
                >确认送达</button
              >
              <!-- #ifdef MP-WEIXIN || H5 -->
              <button
                v-if="item.location && showMapActions"
                class="water-button ghost small"
                @tap="navigateToOrder(item)"
                >地图导航</button
              >
              <!-- #endif -->
              <button
                v-if="item.address"
                class="water-button ghost small"
                @tap="copyAddress(item.address)"
                >复制配送地址</button
              >
            </view>
          </view>
          <view v-if="!deliveryItems.length" class="water-panel water-empty"
            >当前范围暂无{{ deliveryFilter === 'current' ? '待办' : '配送记录' }}</view
          >
        </template>
      </template>
    </view>

    <su-popup :show="!!printed" round="18" @close="printed = null">
      <view v-if="printed" class="water-sheet water-center">
        <text class="water-title">{{ printed.serial }}</text>
        <text class="water-muted"
          >{{ storeName(printed.storeId) }} · {{ paperLabels[printed.status] }}</text
        >
        <PaperTicket
          :key="printed.code + ':' + printed.status"
          :ticket="printed"
          :store="storeName(printed.storeId)"
          :status="paperLabels[printed.status]"
        />
        <button class="water-button wide ghost" @tap="copyAddress(printed.code)"
          >复制纸质水票码</button
        >
      </view>
    </su-popup>
    <su-popup :show="!!textEntry" round="18" @close="textEntry = null">
      <view v-if="textEntry" class="water-sheet">
        <text class="water-title">{{
          textEntry.kind === 'reject' ? '填写驳回原因' : '填写门店跟进记录'
        }}</text>
        <view class="water-field">
          <textarea v-model.trim="textEntry.value" class="water-input long" maxlength="200" />
        </view>
        <button class="water-button wide" @tap="saveText">保存记录</button>
      </view>
    </su-popup>
    <ShopSheet v-if="routePreview" title="模拟配送路线" @close="routePreview = null">
      <view style="margin:16px 0"><RouteSketch :trip="makeTrip(routePreview.address)" /></view>
      <text class="water-title">{{routePreview.address}}</text>
      <text class="water-muted">模拟路线仅供预览，未调用外部地图。</text>
      <button class="water-button wide" @tap="routePreview=null">返回配送任务</button>
    </ShopSheet>
  </s-layout>
</template>

<script setup>
  function openBusiness() {
    uni.navigateTo({ url: '/pages/liyun-water/business' });
  }

  import { computed, ref } from 'vue';
  import { onLoad, onShow } from '@dcloudio/uni-app';
  import {
    water,
    waterActors,
    waterCities,
    waterCommunities,
    waterDate,
    waterMoney,
    waterOrderLabels,
    waterProducts,
    waterStores,
  } from '@/mock/water.js';
  import PaperTicket from './PaperTicket.vue';
  import { requestKey, waterConfirm, waterCustomer, waterLink } from './waterUi.js';

  const tabs = [
    { name: '商户入驻' },
    { name: '水票发放' },
    { name: '扫码核销' },
    { name: '履约配送' },
  ];
  const roleLabels = { admin: '平台', store: '门店', rider: '配送员' };
  const merchantLabels = { pending: '待审核', approved: '已通过', rejected: '已驳回' };
  const paperLabels = { issued: '未使用', redeemed: '已核销', void: '已作废' };
  const actorIndex = ref(1);
  const actor = computed(() => waterActors[actorIndex.value]);
  const tab = ref(3);
  const feedback = ref('');
  const feedbackError = ref(false);
  const issueKind = ref('electronic');
  const issue = ref({ storeIndex: 0, productIndex: 0, customer: waterCustomer(), quantity: 1 });
  const issueStore = computed(() => waterStores[issue.value.storeIndex]);
  const issueProducts = waterProducts.map((item) => ({
    ...item,
    label: item.name + ' · ' + item.volume,
  }));
  const issueProduct = computed(() => issueProducts[issue.value.productIndex]);
  const paperLimit = ref(10);
  const paperQueue = ref([]);
  const visiblePaper = computed(() => paperQueue.value.slice(0, paperLimit.value));
  const electronicQueue = ref([]);
  const printed = ref(null);
  const textEntry = ref(null);
  const merchantVersion = ref(0);
  const merchant = ref({
    name: '',
    contact: '',
    phone: '',
    license: '',
    cityId: waterCities[0].id,
    communityId: waterCommunities[0].id,
  });
  const merchantCity = computed(() =>
    waterCities.find((item) => item.id === merchant.value.cityId),
  );
  const merchantCityIndex = computed(() => waterCities.indexOf(merchantCity.value));
  const merchantCommunities = computed(() =>
    waterCommunities.filter((item) => item.cityId === merchant.value.cityId),
  );
  const merchantCommunity = computed(() =>
    merchantCommunities.value.find((item) => item.id === merchant.value.communityId),
  );
  const merchantCommunityIndex = computed(() =>
    merchantCommunities.value.indexOf(merchantCommunity.value),
  );
  const merchantQueue = ref([]);
  const scanInput = ref('');
  const scanned = ref(null);
  const redeemCount = ref(1);
  const redemptionKey = ref('');
  const redemptions = ref([]);
  const refunds = ref([]);
  const deliveryFilter = ref('current');
  const delivery = ref([]);
  const isHistory = (item) => ['delivered', 'completed'].includes(item.status);
  const historyCount = computed(() => delivery.value.filter(isHistory).length);
  const currentCount = computed(() => delivery.value.length - historyCount.value);
  const deliveryItems = computed(() =>
    delivery.value.filter((item) => isHistory(item) === (deliveryFilter.value === 'history')),
  );
  let busy = false;

  onLoad((query) => {
    const requested = { merchant: 0, issue: 1, redeem: 2, delivery: 3 }[query?.tab];
    if (requested !== undefined) tab.value = requested;
    if (requested === 1) actorIndex.value = 0;
    const selected = waterActors.findIndex((item) => item.id === query?.actor);
    if (selected >= 0 && (requested === 2 || requested === 3)) actorIndex.value = selected;
    if (query?.h || query?.t) {
      tab.value = 2;
      scanInput.value = query.h || query.t;
    }
  });
  onShow(refresh);

  function selectActor(event) {
    actorIndex.value = Number(event.detail.value);
    feedback.value = '';
    scanned.value = null;
    refresh();
  }
  function selectTab(event) {
    tab.value = event.index;
    feedback.value = '';
    refresh();
  }
  function refresh() {
    const manager = actor.value.role === 'admin';
    merchantQueue.value = manager
      ? water.merchantReviewQueue(actor.value)
      : water.merchantApplications(waterCustomer());
    paperQueue.value = manager ? water.issuedPaper(actor.value) : [];
    electronicQueue.value = manager ? water.issuedElectronic(actor.value).slice(0, 10) : [];
    redemptions.value = water.staffRedemptions(actor.value).slice(0, 15);
    refunds.value = manager ? water.pendingRefunds(actor.value) : [];
    delivery.value = manager ? [] : water.deliveryOrders(actor.value);
  }
  function tell(message, error = false) {
    feedback.value = message;
    feedbackError.value = error;
    if (error) uni.showToast({ title: message, icon: 'none' });
  }
  function run(action, message) {
    try {
      const result = action();
      refresh();
      if (message) tell(typeof message === 'function' ? message(result) : message);
      return result;
    } catch (error) {
      tell(error.message, true);
    }
  }
  function storeName(id) {
    return waterStores.find((item) => item.id === id)?.name || '';
  }
  function copyAddress(address) {
    uni.setClipboardData({ data: address });
  }
  let showMapActions = true;
  // #ifdef H5
  showMapActions = !!window.__LIYUN_OFFLINE_PREVIEW__;
  // #endif
  import ShopSheet from '../liyun-shared/ShopSheet.vue';
  import RouteSketch from '../liyun-shared/RouteSketch.vue';
  import { makeTrip } from '../liyun-shared/trip.js';
  const routePreview = ref(null);
  function navigateToOrder(item) {
    // #ifdef H5
    if (window.__LIYUN_OFFLINE_PREVIEW__) { routePreview.value = item; return; }
    // #endif
    uni.openLocation({
      ...item.location,
      name: item.address,
      scale: 16,
      fail: () => tell('地图未打开，可复制详细地址。', true),
    });
  }
  function selectMerchantCity(event) {
    const city = waterCities[Number(event.detail.value)];
    if (!city) return;
    merchant.value.cityId = city.id;
    merchant.value.communityId = waterCommunities.find((item) => item.cityId === city.id)?.id || '';
  }
  function selectMerchantCommunity(event) {
    const item = merchantCommunities.value[Number(event.detail.value)];
    if (item) merchant.value.communityId = item.id;
  }
  function submitMerchant(event) {
    // H5 会合并连续的 input 事件。提交时用表单当下的值，避免末尾字符还没同步到草稿。
    const { name, contact, phone, license } = event.detail.value;
    const { cityId, communityId } = merchant.value;
    const result = run(
      () => water.applyMerchant({ name, contact, phone, license, cityId, communityId, customer: waterCustomer() }),
      '入驻申请已提交，等待平台审核。',
    );
    if (result) {
      Object.assign(merchant.value, { name: '', contact: '', phone: '', license: '' });
      merchantVersion.value++;
    }
  }
  async function approveMerchant(item, approved) {
    if (!(await waterConfirm('通过入驻', '确认通过 ' + item.name + ' 的模拟入驻申请？'))) return;
    run(() => water.reviewMerchant(item.id, actor.value, approved), '申请已通过。');
  }
  function openText(item, kind) {
    textEntry.value = { item, kind, value: '' };
  }
  function saveText() {
    const { item, kind, value } = textEntry.value;
    const saved =
      kind === 'reject'
        ? run(() => water.reviewMerchant(item.id, actor.value, false, value), '申请已驳回。')
        : run(() => water.followup(item.id, actor.value, value), '已保存门店跟进记录。');
    if (saved) textEntry.value = null;
  }
  async function submitIssue() {
    if (busy) return;
    busy = true;
    try {
      const input = {
        ...issue.value,
        storeId: issueStore.value.id,
        productId: issueProduct.value.id,
      };
      const paper = issueKind.value === 'paper';
      if (
        !(await waterConfirm(
          paper ? '生成纸质水票' : '发放电子水票',
          '确认在' + issueStore.value.name + '发放 ' + input.quantity + ' 张？',
        ))
      )
        return;
      if (paper)
        run(
          () => water.issuePaper(actor.value, input),
          (batch) => '已生成 ' + batch.tickets.length + ' 张纸质水票。',
        );
      else
        run(
          () => water.issueElectronic(actor.value, input),
          (ticket) => '已向 ' + ticket.customer + ' 发放 ' + ticket.quantity + ' 张电子水票。',
        );
    } finally {
      busy = false;
    }
  }
  async function voidPaper(item) {
    if (!(await waterConfirm('作废纸票', '确认作废 ' + item.serial + '？作废后不可核销。'))) return;
    run(() => water.voidPaper(actor.value, item.code), '纸票已作废。');
  }
  function scanTicket() {
    // #ifdef H5
    if (window.__LIYUN_OFFLINE_PREVIEW__) {
      uni.showModal({title:'模拟扫码',content:'请从「我的水票」或纸质水票票面复制模拟票码，粘贴后点击「查询水票」。',showCancel:false,confirmText:'知道了',confirmColor:'#08786d'});
      return;
    }
    // #endif
    if (typeof uni.scanCode !== 'function') {
      tell('当前设备不支持扫码，请手动输入票码。', true);
      return;
    }
    uni.scanCode({
      scanType: ['qrCode', 'wxCode'],
      success: (result) => {
        scanInput.value = result.path || result.result || '';
        lookup();
      },
      fail: (error) => {
        if (!String(error.errMsg).includes('cancel')) tell('扫码未完成，请输入票码重试。', true);
      },
    });
  }
  function lookup() {
    scanned.value = null;
    if (!scanInput.value) {
      tell('请先输入或扫描水票码。', true);
      return;
    }
    const match = run(() => water.previewCode(scanInput.value, actor.value));
    if (match) {
      scanned.value = match;
      redeemCount.value = 1;
      redemptionKey.value = requestKey();
      feedback.value = '';
    }
  }
  async function confirmRedeem() {
    if (busy || !scanned.value) return;
    const code = scanned.value.code;
    const quantity = Number(redeemCount.value);
    if (!Number.isInteger(quantity) || quantity < 1 || quantity > scanned.value.max) {
      tell('请输入有效的核销数量。', true);
      return;
    }
    busy = true;
    try {
      if (
        !(await waterConfirm(
          '确认核销',
          '确认已交付 ' + quantity + ' 桶水？确认后将计入核销记录。',
        ))
      )
        return;
      const redeemed = run(
        () => water.redeem(code, actor.value, quantity, redemptionKey.value),
        (result) => '已核销 ' + result.quantity + ' 桶。',
      );
      if (redeemed) {
        scanned.value = null;
        scanInput.value = '';
      }
    } finally {
      busy = false;
    }
  }
  async function decideRefund(item, approved) {
    const text = approved
      ? '确认按未核销数量模拟退款并作废对应券？'
      : '确认驳回退款并恢复剩余水票？';
    if (!(await waterConfirm('审核退款', text))) return;
    run(
      () => water.decideRefund(item.id, actor.value, approved),
      (result) =>
        approved ? '已模拟退款 ¥' + waterMoney(result.refundedCents) + '。' : '退款申请已驳回。',
    );
  }
  async function fulfill(item, action) {
    const prompts = {
      dispatch: ['交付社区配送', '确认已核对订单商品并交给社区配送。'],
      accept: ['接取任务', '接单后可查看完整收货地址。'],
      deliver: ['确认送达', '确认已实际送达，等待顾客确认收货。'],
    };
    if (!(await waterConfirm(...prompts[action]))) return;
    run(
      () => water.transition(item.id, action, actor.value),
      {
        dispatch: '已进入同城配送任务池。',
        accept: '已接取任务。',
        deliver: '已送达，等待顾客确认收货。',
      }[action],
    );
  }
</script>

<style scoped lang="scss">
  @import './water.scss';
  .merchant-form {
    display: block;
  }
  .workbench-hero {
    color: #f6fffc;
    border-radius: 25rpx;
    padding: 28rpx 21rpx;
    display: flex;
    align-items: center;
    justify-content: space-between;
    gap: 10rpx;
    background: linear-gradient(135deg, #165d54, #1e8271);
  }
  .hero-title {
    font-weight: 750;
    font-size: 39rpx;
    line-height: 1.3;
  }
  .hero-note,
  .hero-link {
    color: #d6f4e7;
    font-size: 22rpx;
  }
  .hero-link {
    text-align: right;
    flex: none;
  }
  .role-select,
  .work-item {
    margin-top: 14rpx;
  }
  .scope-picker {
    flex: 1;
    min-width: 0;
  }
</style>
