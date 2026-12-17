<template>
  <s-layout :title="title">
    <view class="account-screen assets-reference" :class="'asset-' + tab">
      <view class="tabs">
        <view
          v-for="item in mainTabs"
          :key="item.key"
          class="tab"
          :class="{ active: tab === item.key }"
          @tap="tab = item.key"
          >{{ item.label }}</view
        >
      </view>
      <template v-if="tab === 'coupons'">
        <view class="tabs">
          <view
            v-for="item in couponTabs"
            :key="item.key"
            class="tab"
            :class="{ active: couponTab === item.key }"
            @tap="couponTab = item.key"
            >{{ item.label }}</view
          >
        </view>
        <view v-if="!coupons.length" class="panel empty">
          <image
            class="asset-empty-art"
            src="/pages/liyun-account/extra/static/reference-account/empty-coupons.jpg"
            mode="aspectFit"
          />
          <text class="item-title">{{
            couponTab === 'codes' ? '还没有优惠码' : '暂无' + couponLabel + '优惠券'
          }}</text>
          <text v-if="couponTab === 'unused'" class="meta">可使用积分兑换优惠券</text>
        </view>
        <view v-for="coupon in coupons" :key="coupon.id" class="panel coupon">
          <view class="coupon-top">
            <view class="discount"
              ><text class="coupon-value">¥{{ coupon.value }}</text></view
            >
            <view class="coupon-info">
              <text class="item-title">{{ coupon.name }}</text>
              <text class="meta">{{
                couponTab === 'codes' ? coupon.code : couponNames[coupon.status]
              }}</text>
            </view>
          </view>
          <view class="row coupon-actions">
            <text
              class="text-action row-text"
              @tap="expanded = expanded === coupon.id ? '' : coupon.id"
              >{{ expanded === coupon.id ? '收起说明' : '使用说明' }}</text
            >
            <text class="text-action" @tap="selectedCoupon = coupon">查看券码</text>
            <text v-if="coupon.status === 'unused'" class="text-action" @tap="useCoupon(coupon)"
              >模拟使用</text
            >
          </view>
          <view v-if="expanded === coupon.id" class="detail-group">
            <text class="detail-label">适用范围</text><text class="meta">{{ coupon.rule }}</text>
            <text class="meta" v-if="coupon.expiresAt"
              >有效期至 {{ formatDate(coupon.expiresAt) }}</text
            >
            <text class="meta" v-if="coupon.usedAt">使用日期 {{ formatDate(coupon.usedAt) }}</text>
          </view>
        </view>
        <button class="button full quiet" @tap="open(ACCOUNT + 'rewards')">积分兑换优惠券</button>
      </template>

      <template v-else-if="tab === 'points'">
        <view class="panel hero">
          <view class="spread"
            ><text class="caption">当前积分</text
            ><text class="rules-link" @tap="rules = true">积分使用须知</text></view
          >
          <text class="balance-number">{{ account.points }}</text>
          <view class="actions"
            ><button class="button light" @tap="open(ACCOUNT + 'rewards')">去兑换</button></view
          >
        </view>
        <view class="tabs">
          <view class="tab" :class="{ active: pointTab === 'credit' }" @tap="pointTab = 'credit'"
            >发放明细</view
          >
          <view class="tab" :class="{ active: pointTab === 'debit' }" @tap="pointTab = 'debit'"
            >扣减明细</view
          >
        </view>
        <view v-if="!pointLedger.length" class="panel empty">
          <image
            class="asset-empty-art"
            src="/pages/liyun-account/extra/static/reference-account/empty-ledger.jpg"
            mode="aspectFit"
          />
          <text class="item-title"
            >暂无{{ pointTab === 'credit' ? '发放' : '扣减' }}记录</text
          ></view
        >
        <view v-else class="panel">
          <view v-for="record in pointLedger" :key="record.id" class="row">
            <view class="row-text"
              ><text class="item-title">{{ record.title }}</text
              ><text class="meta">{{ formatDate(record.at) }}</text></view
            >
            <text class="text-action" :class="{ danger: record.delta < 0 }"
              >{{ record.delta > 0 ? '+' : '' }}{{ record.delta }}</text
            >
          </view>
        </view>
      </template>

      <template v-else>
        <view class="panel hero">
          <view class="spread"
            ><text class="caption">模拟余额</text
            ><text
              class="rules-link"
              @tap="balanceView = balanceView === 'records' ? 'recharge' : 'records'"
              >{{ balanceView === 'records' ? '返回充值' : '查看明细' }}</text
            ></view
          >
          <text class="balance-number">¥{{ (account.balance / 100).toFixed(2) }}</text>
          <text class="caption">仅供本机查看，无法支付或提现</text>
        </view>
        <view v-if="balanceView === 'records'" class="panel">
          <text class="section-title">余额明细</text>
          <view v-if="!account.balanceLedger.length" class="empty">
            <image
              class="asset-empty-art"
              src="/pages/liyun-account/extra/static/reference-account/empty-ledger.jpg"
              mode="aspectFit"
            />
            <text class="item-title">暂无余额记录</text>
          </view>
          <view v-for="record in account.balanceLedger" :key="record.id" class="row">
            <view class="row-text"
              ><text class="item-title">{{ record.title }}</text
              ><text class="meta">{{ formatDate(record.at) }}</text></view
            >
            <text class="text-action">+¥{{ (record.amount / 100).toFixed(2) }}</text>
          </view>
        </view>
        <view v-else class="panel">
          <text class="section-title">选择充值金额</text>
          <view class="presets">
            <view
              v-for="preset in presets"
              :key="preset"
              class="preset"
              :class="{ active: amount === preset }"
              @tap="amount = preset"
              >¥{{ preset }}</view
            >
            <view class="preset" :class="{ active: amount === 'custom' }" @tap="amount = 'custom'"
              >自定义金额</view
            >
          </view>
          <input
            v-if="amount === 'custom'"
            v-model="customAmount"
            class="input"
            type="digit"
            maxlength="7"
            placeholder="输入金额，1–5000 元"
          />
          <text class="note">确认后只更新本机余额明细，不会扣款。</text>
          <button class="button full" @tap="recharge">确认模拟充值</button>
        </view>
      </template>

      <CodeSheet
        :open="!!selectedCoupon"
        title="优惠券码"
        :code="selectedCoupon?.code || ''"
        @close="selectedCoupon = null"
      >
        <text v-if="selectedCoupon" class="coupon-rule">{{ selectedCoupon.rule }}</text>
        <button v-if="selectedCoupon" class="button quiet full" @tap="browse">查看适用商品</button>
      </CodeSheet>
      <AccountSheet :open="rules" title="积分使用须知" @close="rules = false">
        <view class="detail-group"
          ><text class="detail-label">积分发放</text
          ><text class="meta"
            >发放、兑换和扣减都记入积分明细。积分不足时，兑换按钮停用。</text
          ></view
        >
        <view class="detail-group"
          ><text class="detail-label">积分使用</text
          ><text class="meta"
            >可在积分享兑页查看券、纯积分和积分加价的可用项目。兑换结果保存在此设备，新增优惠券可在资产页查看。</text
          ></view
        >
        <view class="detail-group"
          ><text class="detail-label">有效期与适用范围</text
          ><text class="meta"
            >领取和使用以发券时公示的规则为准。本机可查看模拟券码和使用记录。</text
          ></view
        >
      </AccountSheet>
    </view>
  </s-layout>
</template>

<script setup>
  import { computed, ref } from 'vue';
  import { onLoad } from '@dcloudio/uni-app';
  import { couponStatus } from '../../../mock/account.js';
  import AccountSheet from '../AccountSheet.vue';
  import CodeSheet from '../CodeSheet.vue';
  import { ACCOUNT, CATALOG, confirm, formatDate, open, useAccount } from '../useAccount.js';

  const { account, act, store } = useAccount();
  const tab = ref('coupons');
  const couponTab = ref('unused');
  const pointTab = ref('credit');
  const balanceView = ref('recharge');
  const expanded = ref('');
  const selectedCoupon = ref(null);
  const rules = ref(false);
  const amount = ref(100);
  const customAmount = ref('');
  const presets = [100, 300, 500, 1000, 2000, 3000, 4000, 5000];
  const mainTabs = [
    { key: 'coupons', label: '优惠券' },
    { key: 'points', label: '我的积分' },
    { key: 'balance', label: '我的余额' },
  ];
  const couponTabs = [
    { key: 'unused', label: '未使用' },
    { key: 'used', label: '已使用' },
    { key: 'expired', label: '已失效' },
    { key: 'codes', label: '优惠码' },
  ];
  const couponNames = { unused: '未使用', used: '已使用', expired: '已失效' };
  const title = computed(() => mainTabs.find(({ key }) => key === tab.value)?.label || '个人资产');
  const couponLabel = computed(() => couponTabs.find(({ key }) => key === couponTab.value)?.label);
  const coupons = computed(() =>
    account.value.coupons
      .map((coupon) => ({ ...coupon, status: couponStatus(coupon) }))
      .filter(({ id, status }) =>
        couponTab.value === 'codes'
          ? id !== 'welcome-coupon' && status === 'unused'
          : status === couponTab.value,
      ),
  );
  const pointLedger = computed(() =>
    account.value.pointsLedger.filter(({ delta }) =>
      pointTab.value === 'credit' ? delta > 0 : delta < 0,
    ),
  );
  onLoad((options) => {
    if (mainTabs.some(({ key }) => key === options?.tab)) tab.value = options.tab;
  });
  async function useCoupon(coupon) {
    if (!(await confirm('模拟使用优惠券', '此操作只将优惠券标记为本机已使用，不影响商城订单。')))
      return;
    if (act(() => store.useDemoCoupon(coupon.id), '已记入已使用')) couponTab.value = 'used';
  }
  function browse() {
    uni.switchTab({ url: CATALOG });
  }
  async function recharge() {
    const value = amount.value === 'custom' ? customAmount.value : amount.value;
    if (!(await confirm('确认模拟充值', '此操作仅生成本地记录，不会扣款。'))) return;
    if (act(() => store.demoRecharge(value), '模拟充值已记录') !== null)
      balanceView.value = 'records';
  }
</script>

<style scoped lang="scss" src="../account.scss"></style>
<style scoped>
  .coupon {
    border-left: 6rpx solid #68b193;
  }
  .coupon-top {
    display: flex;
    align-items: center;
    gap: 16rpx;
  }
  .discount {
    padding: 14rpx 18rpx;
    background: #eaf5f0;
    border-radius: 17rpx;
    color: #1e6059;
  }
  .coupon-value {
    font-size: 43rpx;
    font-weight: 750;
    white-space: nowrap;
  }
  .coupon-info {
    flex: 1;
  }
  .coupon-actions {
    gap: 25rpx;
    min-height: 62rpx;
    margin-top: 10rpx;
  }
  .rules-link {
    font-size: 24rpx;
    color: #f2fff7;
    border-bottom: 1rpx solid #ffffff88;
  }
  .presets {
    display: grid;
    grid-template-columns: repeat(3, 1fr);
    gap: 12rpx;
    margin: 18rpx 0;
  }
  .preset {
    padding: 22rpx 8rpx;
    text-align: center;
    border: 1rpx solid #dbeae5;
    border-radius: 17rpx;
    color: #526d70;
    font-size: 25rpx;
  }
  .preset.active {
    background: #eaf5f0;
    border-color: #83b8a6;
    color: #1f5f58;
    font-weight: 700;
  }

  .assets-reference {
    background: #f5f5f5;
    padding: 0 14rpx 38rpx;
    --account-green: #ee291e;
    --account-muted: #777;
    --account-ink: #202020;
  }
  .assets-reference .panel {
    border: 0;
    border-radius: 12rpx;
  }
  .assets-reference .tabs {
    border: 0;
    border-radius: 0;
    padding: 0 8rpx;
    margin-bottom: 6rpx;
  }
  .assets-reference .tab {
    border-radius: 0;
  }
  .assets-reference .tab.active {
    color: #222;
    background: #fff;
    border-bottom: 3rpx solid #ef3326;
  }
  .assets-reference .hero {
    color: #623a1d;
    background: radial-gradient(circle at 82% 80%, #fff5ca 0 7%, transparent 8%),
      linear-gradient(145deg, #fff1c8, #fff9ec 55%, #ffdc9a);
    min-height: 235rpx;
  }
  .assets-reference .hero::before,
  .assets-reference .hero::after {
    border-color: #efd08a;
  }
  .asset-empty-art {
    width: 241rpx;
    height: 241rpx;
  }
  .assets-reference .empty {
    min-height: 410rpx;
  }
  .assets-reference .coupon {
    padding: 14rpx 18rpx;
  }
  .assets-reference .coupon-value {
    color: #ed3928;
  }
  .assets-reference .discount {
    background: #fff8f7;
  }
  .assets-reference .presets {
    grid-template-columns: 1fr;
    gap: 6rpx;
  }
  .assets-reference .preset {
    text-align: left;
    padding-left: 20rpx;
    border-radius: 8rpx;
    min-height: 65rpx;
  }
</style>
