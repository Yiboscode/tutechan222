<template>
  <view class="promo-desk">
    <image
      class="scenery"
      src="/static/liyun/reference-account/promote-hills.jpg"
      mode="scaleToFill"
    />
    <view class="mast">
      <view class="brand"><text>澧沄臻品</text><text class="badge">模拟数据</text></view>
      <text class="headline">我的推广码</text>
    </view>

    <view class="ticket">
      <view class="kinds" role="tablist">
        <button
          v-for="kind in CODE_TYPES"
          :key="kind.id"
          class="promo-btn kind"
          :class="{ selected: kind.id === active.id }"
          role="tab"
          :aria-selected="active.id === kind.id"
          @tap="switchKind(kind)"
        >
          {{ kind.label }}
        </button>
      </view>
      <view class="code-area">
        <view class="code-frame">
          <!-- WeChat does not remount a single component on a dynamic key alone. -->
          <template v-for="code in codes" :key="code.id">
            <PromoQr
              v-if="active.id === code.id"
              :payload="code.payload"
              :label="code.label"
              @ready="receive"
              @zoom="enlarge"
            />
          </template>
          <view class="edge tl"></view><view class="edge tr"></view> <view class="edge bl"></view
          ><view class="edge br"></view>
        </view>
        <button class="promo-btn zoom" :disabled="!file" :class="{ 'is-pending': !file }" :aria-label="'放大' + active.label" @tap="enlarge">
          <uni-icons type="search" size="15" color="#377d70" />放大
        </button>
      </view>
      <view v-if="active.id !== 'company'" class="identifier" role="button" @tap="copy(member)">
        <text>{{ active.id === 'customer' ? '推广编号' : '推荐编号' }}</text>
        <text class="number">{{ member }}</text
        ><view class="duplicate" aria-label="复制编号"></view>
      </view>
      <view v-else class="identifier"><text class="number official">澧沄臻品官方商城</text></view>
      <text class="usage">{{ active.use }}</text>
      <view class="perforation"></view>
      <view class="actions">
        <button class="promo-btn action" @tap="scan"
          ><uni-icons type="scan" color="#106d60" size="18" />模拟扫码</button
        >
        <button class="promo-btn action" :disabled="!file" :class="{ 'is-pending': !file }" @tap="save"
          ><uni-icons type="download" color="#106d60" size="18" />保存二维码</button
        >
        <button class="promo-btn action primary" @tap="overlay = 'poster'"
          ><uni-icons type="image" color="#fff" size="18" />分享海报</button
        >
      </view>
    </view>

    <view class="summary">
      <view class="summary-top" role="button" @tap="report('sales')">
        <text class="summary-title">推广业绩</text>
        <view class="more">查看明细<uni-icons type="right" color="#697e77" size="13" /></view>
      </view>
      <view class="figures">
        <view class="figure revenue" role="button" @tap="report('sales')">
          <text class="big"><text class="currency">¥</text>{{ money(totals.monthSales) }}</text
          ><text>本月成交</text>
        </view>
        <view class="figure" role="button" @tap="report('customers')">
          <text class="big">{{ data.customers.length }}</text
          ><text>我的客户</text>
        </view>
        <view class="figure" role="button" @tap="report('team')">
          <text class="big">{{ data.team.length }}</text
          ><text>直属团队</text>
        </view>
      </view>
    </view>
    <view class="shortcuts">
      <view
        v-for="item in entries"
        :key="item.name"
        class="shortcut"
        role="button"
        @tap="open(ACCOUNT + item.path)"
      >
        <view class="shortcut-icon" :class="item.tone"
          ><uni-icons :type="item.icon" :color="item.color" size="21"
        /></view>
        <text class="shortcut-title">{{ item.name }}</text>
        <uni-icons type="right" color="#8ba49f" size="13" />
      </view>
    </view>
    <text class="footnote">推广码仅供模拟体验，不会绑定真实账号或产生提成</text>

    <AccountSheet :open="overlay === 'zoom'" :title="active.label" centered @close="close">
      <view class="enlarged">
        <image
          v-if="file"
          :src="file"
          class="large-qr"
          mode="aspectFit"
          :show-menu-by-longpress="true"
        />
        <text class="large-name">{{ active.id === 'company' ? '澧沄臻品官方商城' : member }}</text>
        <text class="footnote">模拟数据 · 仅供预览</text>
        <button class="promo-btn action primary large-save" @tap="save">保存二维码</button>
      </view>
    </AccountSheet>
    <PosterSheet
      :open="overlay === 'poster'"
      :heading="posterText[active.id]"
      :type="active.id"
      :code="member"
      @close="close"
    />
    <PromoVisit
      v-if="overlay === 'visit'"
      :kind="active"
      :member="member"
      :flow="data.flow"
      @confirm="apply('confirm')"
      @purchase="apply('placeOrder')"
      @reset="apply('reset')"
      @records="report"
      @close="close"
    />
  </view>
</template>

<script setup>
  import { computed, ref } from 'vue';
  import { onShow } from '@dcloudio/uni-app';
  import AccountSheet from '../AccountSheet.vue';
  import PosterSheet from '../PosterSheet.vue';
  import PromoQr from './PromoQr.vue';
  import PromoVisit from './PromoVisit.vue';
  import { ACCOUNT, copy, open } from '../useAccount.js';
  import { saveImage } from '../saveImage.js';
  import { localStorageAdapter } from '../../../mock/local-storage.js';
  import {
    CODE_TYPES,
    makeCode,
    previewFor,
    createPromotion,
    money,
    summarize,
  } from '../../../mock/promotion.js';

  const props = defineProps({
    member: { type: String, required: true },
    initial: String,
    visit: Boolean,
  });
  const emit = defineEmits(['change']);
  const active = ref(CODE_TYPES.find((item) => item.id === props.initial) || CODE_TYPES[0]);
  const store = createPromotion(localStorageAdapter, props.member);
  const data = ref(store.read());
  const totals = computed(() => summarize(data.value));
  const file = ref('');
  const codes = CODE_TYPES.map((kind) => ({ ...kind, payload: makeCode(kind.id, props.member) }));
  const payload = computed(() => codes.find((code) => code.id === active.value.id).payload);
  const overlay = ref(props.visit ? 'visit' : '');
  const entries = [
    {
      name: '伙伴招募',
      icon: 'personadd',
      color: '#0f8068',
      tone: 'mint',
      path: 'promotion?view=recruit',
    },
    {
      name: '推荐中心',
      icon: 'gift',
      color: '#c07729',
      tone: 'honey',
      path: 'promotion?view=referrals',
    },
    { name: '城市与渠道', icon: 'shop', color: '#3e729d', tone: 'water', path: 'channel' },
  ];
  const posterText = {
    customer: '山泉到家，好物相伴',
    referral: '分享澧沄好物，加入直属团队',
    company: '山泉水与土特产，一站选购',
  };
  onShow(() => {
    data.value = store.read();
  });
  function switchKind(kind) {
    if (active.value.id === kind.id) return;
    file.value = '';
    active.value = kind;
    emit('change', kind.id);
  }
  function receive(image) {
    if (image.payload === payload.value) file.value = image.file;
  }
  function close() {
    overlay.value = '';
  }
  function enlarge() {
    if (file.value) overlay.value = 'zoom';
  }
  function save() {
    saveImage(file.value, 'liyun-mock-' + active.value.id);
  }
  function scan() {
    if (previewFor(payload.value, props.member)) overlay.value = 'visit';
  }
  function apply(action) {
    try {
      store[action](active.value.id);
      data.value = store.read();
    } catch {
      uni.showToast({ title: '本次模拟未保存，请重试', icon: 'none' });
    }
  }
  function report(tab) {
    close();
    open(ACCOUNT + 'promo-report?tab=' + tab);
  }
</script>

<style scoped lang="scss">
  .promo-desk {
    min-height: calc(100vh - 88rpx);
    box-sizing: border-box;
    position: relative;
    overflow: hidden;
    padding: 0 26rpx calc(40rpx + env(safe-area-inset-bottom));
    background: #f2f7f4;
    color: #133e38;
    font-size: 27rpx;
    font-family: 'PingFang SC', 'Microsoft YaHei', sans-serif;
    .promo-btn {
      display: flex;
      align-items: center;
      justify-content: center;
      margin: 0;
      padding: 0;
      line-height: 1.2;
      font-weight: 500;
      border: 0;
      border-radius: 0;
      background: transparent;
      color: inherit;
      font-size: inherit;
    }
    .promo-btn::after {
      border: 0;
    }
    .promo-btn:active,
    .figure:active,
    .shortcut:active {
      opacity: 0.68;
    }
    .promo-btn.is-pending {
      opacity: 0.55;
    }
  }
  .scenery {
    position: absolute;
    left: 0;
    top: 0;
    width: 750rpx;
    height: 360rpx;
    mask-image: linear-gradient(#000 52%, transparent 90%);
  }
  .mast {
    height: 200rpx;
    box-sizing: border-box;
    position: relative;
    padding: 39rpx 18rpx 0;
  }
  .brand {
    display: flex;
    align-items: center;
    gap: 14rpx;
    font-size: 24rpx;
    font-weight: 650;
    letter-spacing: 4rpx;
    color: #2a6559;
  }
  .badge {
    font-size: 20rpx;
    font-weight: 500;
    letter-spacing: 0;
    padding: 4rpx 13rpx;
    background: rgba(255, 255, 255, 0.68);
    border: 1rpx solid rgba(21, 97, 78, 0.17);
    border-radius: 50rpx;
  }
  .headline {
    display: block;
    margin-top: 7rpx;
    font-size: 50rpx;
    font-weight: 800;
    letter-spacing: 2rpx;
    color: #0d4339;
  }
  .ticket,
  .summary,
  .shortcuts {
    position: relative;
    border-radius: 32rpx;
    background: #fff;
    box-shadow: 0 9rpx 34rpx rgba(30, 85, 69, 0.055);
  }
  .ticket {
    overflow: hidden;
    box-shadow: 0 12rpx 35rpx rgba(22, 84, 64, 0.085);
  }
  .kinds {
    display: flex;
    align-items: stretch;
    border-bottom: 1rpx solid #edf3ef;
    padding: 0 15rpx;
  }
  .kinds .kind {
    flex: 1;
    height: 99rpx;
    position: relative;
    color: #667d77;
    font-size: 30rpx;
  }
  .kinds .selected {
    font-weight: 750;
    color: #077a63;
  }
  .kind.selected::before {
    position: absolute;
    content: '';
    height: 7rpx;
    width: 53rpx;
    bottom: 0;
    left: 50%;
    transform: translateX(-50%);
    border-radius: 8rpx;
    background: #0c9a7a;
  }
  .code-area {
    display: flex;
    justify-content: center;
    position: relative;
    margin: 31rpx auto 14rpx;
  }
  .code-frame {
    width: 346rpx;
    height: 346rpx;
    position: relative;
  }
  .edge {
    width: 34rpx;
    height: 34rpx;
    position: absolute;
    pointer-events: none;
    border-color: #20a286;
    border-style: solid;
  }
  .tl {
    left: 0;
    top: 0;
    border-width: 5rpx 0 0 5rpx;
    border-top-left-radius: 18rpx;
  }
  .tr {
    right: 0;
    top: 0;
    border-width: 5rpx 5rpx 0 0;
    border-top-right-radius: 18rpx;
  }
  .bl {
    left: 0;
    bottom: 0;
    border-width: 0 0 5rpx 5rpx;
    border-bottom-left-radius: 18rpx;
  }
  .br {
    right: 0;
    bottom: 0;
    border-width: 0 5rpx 5rpx 0;
    border-bottom-right-radius: 18rpx;
  }
  .code-area .zoom {
    position: absolute;
    right: 21rpx;
    top: -13rpx;
    gap: 5rpx;
    min-height: 71rpx;
    padding: 0 12rpx;
    color: #377d70;
    font-size: 23rpx;
  }
  .identifier {
    display: flex;
    justify-content: center;
    align-items: center;
    gap: 13rpx;
    min-height: 55rpx;
    color: #517069;
    font-size: 24rpx;
  }
  .number,
  .big {
    font-family: 'DIN Alternate', Arial, sans-serif;
    font-weight: bold;
    font-variant-numeric: tabular-nums;
  }
  .number {
    font-size: 31rpx;
    letter-spacing: 2rpx;
    color: #18473e;
  }
  .number.official {
    font-size: 29rpx;
    letter-spacing: 1rpx;
  }
  .duplicate,
  .duplicate::before {
    box-sizing: border-box;
    width: 19rpx;
    height: 23rpx;
    position: relative;
    border: 2rpx solid #2a8a75;
    border-radius: 4rpx;
  }
  .duplicate {
    margin: 5rpx 0 0 4rpx;
  }
  .duplicate::before {
    position: absolute;
    content: '';
    left: -8rpx;
    top: -8rpx;
    border-right: 0;
    border-bottom: 0;
    border-radius: 4rpx 0 0 0;
  }
  .usage,
  .footnote {
    display: block;
    text-align: center;
    font-weight: 400;
  }
  .usage {
    font-size: 25rpx;
    color: #55716b;
    line-height: 40rpx;
    padding: 0 18rpx;
  }
  .perforation {
    height: 2rpx;
    background: repeating-linear-gradient(90deg, #d1e3df 0 10rpx, transparent 10rpx 20rpx);
    margin: 28rpx 0 0;
    position: relative;
  }
  .perforation::before,
  .perforation::after {
    content: '';
    position: absolute;
    top: -14rpx;
    border-radius: 50%;
    width: 30rpx;
    height: 30rpx;
    background: #f2f7f4;
  }
  .perforation::before {
    left: -15rpx;
  }
  .perforation::after {
    right: -15rpx;
  }
  .actions {
    padding: 26rpx 24rpx 28rpx;
    display: flex;
    gap: 12rpx;
    justify-content: space-between;
  }
  .actions .action,
  .enlarged .action {
    flex: 1;
    gap: 7rpx;
    min-height: 84rpx;
    white-space: nowrap;
    font-size: 25rpx;
    font-weight: 600;
    color: #106d60;
    background: #eaf7f2;
    border-radius: 99rpx;
  }
  .actions .action:nth-child(2) {
    flex: 1.12;
  }
  .actions .primary,
  .enlarged .primary {
    background: linear-gradient(120deg, #138f73, #08735f);
    color: white;
  }
  .summary {
    margin-top: 22rpx;
    padding: 28rpx 32rpx 30rpx;
  }
  .summary-top,
  .figures,
  .more,
  .shortcuts,
  .shortcut,
  .shortcut-icon {
    display: flex;
    align-items: center;
  }
  .summary-top {
    justify-content: space-between;
  }
  .summary-title {
    font-size: 32rpx;
    font-weight: 750;
  }
  .more {
    color: #5c766f;
    font-size: 24rpx;
    gap: 2rpx;
  }
  .figures {
    margin-top: 23rpx;
  }
  .figure {
    display: flex;
    flex: 1;
    align-items: center;
    flex-direction: column;
    line-height: 1.3;
    gap: 8rpx;
    font-size: 24rpx;
    color: #5e766f;
    border-left: 1rpx solid #e8efec;
  }
  .big {
    font-size: 40rpx;
    line-height: 46rpx;
    color: #143e35;
  }
  .revenue {
    align-items: flex-start;
    flex: 1.35;
    border: 0;
  }
  .revenue .big {
    color: #087963;
  }
  .currency {
    font-size: 27rpx;
    margin-right: 4rpx;
  }
  .shortcuts {
    display: block;
    margin-top: 22rpx;
    padding: 2rpx 32rpx;
  }
  .shortcut {
    height: 106rpx;
    font-size: 28rpx;
    font-weight: 600;
    border-bottom: 1rpx solid #edf2ef;
    gap: 22rpx;
  }
  .shortcut:last-child {
    border-bottom: 0;
  }
  .shortcut-title {
    flex: 1;
  }
  .shortcut-icon {
    flex-shrink: 0;
    width: 62rpx;
    height: 62rpx;
    border-radius: 20rpx;
    justify-content: center;
  }
  .mint {
    background: #e3f7ef;
  }
  .honey {
    background: #fff3df;
  }
  .water {
    background: #eaf3fa;
  }
  .footnote {
    color: #637e75;
    font-size: 22rpx;
    line-height: 1.5;
    margin-top: 24rpx;
  }
  .enlarged {
    display: flex;
    align-items: center;
    flex-direction: column;
    padding-bottom: 15rpx;
  }
  .large-qr {
    width: 490rpx;
    height: 490rpx;
    max-width: 100%;
  }
  .large-name {
    font-size: 32rpx;
    font-weight: 700;
    letter-spacing: 2rpx;
  }
  .enlarged .footnote {
    margin: 10rpx auto 25rpx;
  }
  .enlarged .large-save {
    width: 86%;
    flex: none;
  }
</style>
