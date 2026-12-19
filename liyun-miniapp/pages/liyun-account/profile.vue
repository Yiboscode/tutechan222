<template>
  <s-layout title="我的">
    <view class="account-screen profile">
      <view v-if="connected" class="panel hero profile-hero spread" @tap="open(WORK)">
        <view>
          <text class="profile-name">{{ session.name || '登录业务账号' }}</text>
          <text class="caption"
            >{{ session.department || '澧沄臻品' }} ·
            {{ session.name ? '业务后台' : '登录后查看订单与岗位' }}</text
          >
        </view>
        <text>{{ session.name ? '我的工作台' : '登录' }} ›</text>
      </view>
      <view v-else class="panel hero profile-hero">
        <view class="spread">
          <view class="identity" @tap="open(ACCOUNT + 'settings')">
            <image
              v-if="account.profile.avatar"
              class="avatar"
              :src="account.profile.avatar"
              mode="aspectFill"
            />
            <view v-else class="avatar avatar-fallback">{{
              account.profile.nickname.slice(0, 1)
            }}</view>
            <view>
              <text class="profile-name">{{ account.profile.nickname }}</text>
              <text class="caption">{{ level.name }}</text>
            </view>
          </view>
          <view class="settings-button" aria-label="账户设置" @tap="open(ACCOUNT + 'settings')">
            <uni-icons type="gear" color="#ffffff" size="24" />
          </view>
        </view>
        <view class="asset-strip">
          <view class="asset-cell" @tap="open(ACCOUNT + 'assets?tab=balance')">
            <text class="counter">{{ (account.balance / 100).toFixed(2) }}</text
            ><text>余额</text>
          </view>
          <view class="asset-cell" @tap="open(ACCOUNT + 'assets?tab=points')">
            <text class="counter">{{ account.points }}</text
            ><text>积分</text>
          </view>
          <view class="asset-cell" @tap="open(ACCOUNT + 'assets?tab=coupons')">
            <text class="counter">{{ availableCoupons }}</text
            ><text>优惠券</text>
          </view>
          <view class="asset-cell" @tap="showCode = true">
            <uni-icons type="scan" color="#ffffff" size="22" /><text>会员码</text>
          </view>
        </view>
      </view>

      <view v-if="!connected" class="panel">
        <view class="spread">
          <text class="section-title">我的订单</text>
          <text class="text-action" @tap="open(ORDERS)">查看全部 ›</text>
        </view>
        <view class="orders-grid">
          <view
            v-for="step in orderSteps"
            :key="step.status"
            class="order-cell"
            @tap="open(ORDERS + '?status=' + step.status)"
          >
            <uni-icons :type="step.icon" color="#23706b" size="24" />
            <text>{{ step.label }}</text>
          </view>
        </view>
      </view>

      <view class="panel work-entry">
        <view class="spread" @tap="open(WORK)">
          <text class="section-title">岗位工作台</text>
          <text class="text-action"
            >{{ connected ? (session.name ? '我的岗位' : '岗位登录') : '全部岗位' }} ›</text
          >
        </view>
        <view v-if="connected && !session.name" class="sign-hint" @tap="open(WORK)">
          <uni-icons type="staff" size="24" color="#097e69" /><view
            >员工、管理岗、商家与骑手登录<text>登录后查看本人待办、审批和经营业务</text></view
          >
        </view>
        <view class="quick-work" v-if="shownJobs.length">
          <view
            v-for="job in shownJobs"
            :key="job.to"
            class="order-cell"
            @tap="open(WORK + '?go=' + job.to)"
          >
            <view class="job-icon"><uni-icons :type="job.icon" color="#08786d" size="22" /></view>
            <text>{{ job.name }}</text>
          </view>
        </view>
        <view v-if="!connected" class="staff-note" @tap="open(WORK)">
          <text>员工与管理岗 · 主管、人事、财务等</text><text>进入 ›</text>
        </view>
        <view v-else-if="session.name && !shownJobs.length" class="staff-note" @tap="open(WORK)"
          ><text>查看当前账号的岗位权限</text><text>进入 ›</text></view
        >
      </view>

      <view v-if="!connected" class="panel membership-entry" @tap="openMembership">
        <view>
          <text class="item-title">澧沄会员中心</text>
          <text class="meta">成长值 {{ account.growth }} · 查看会员权益</text>
        </view>
        <uni-icons type="right" color="#23706b" size="20" />
      </view>

      <view class="panel">
        <text class="section-title">常用服务</text>
        <view v-for="service in services" :key="service.name" class="row" @tap="open(service.url)">
          <uni-icons :type="service.icon" size="22" color="#23706b" />
          <text class="row-label row-text">{{ service.name }}</text>
          <uni-icons type="right" color="#627b76" size="15" />
        </view>
      </view>
      <CodeSheet
        :open="showCode"
        title="会员码"
        :code="account.profile.id"
        @close="showCode = false"
      />
    </view>
  </s-layout>
</template>

<script setup>
  import { computed, ref } from 'vue';
  import { onShow } from '@dcloudio/uni-app';
  import { MEMBER_LEVELS, couponStatus } from '../../mock/account.js';
  import {
    ACCOUNT,
    ORDERS,
    COMMUNITY,
    TICKETS,
    open,
    openMembership,
    useAccount,
  } from './useAccount.js';
  import CodeSheet from './CodeSheet.vue';
  import { liveMall, sessionLabelKey, onlinePage } from '../mall-mode.js';

  const { account } = useAccount();
  const showCode = ref(false);
  const WORK = '/pages/liyun-work/index';
  const jobs = [
    { name: '骑手配送', icon: 'paperplane', to: 'rider' },
    { name: '移动审批', icon: 'checkbox', to: 'approval' },
    { name: '发起申请', icon: 'compose', to: 'apply' },
    { name: '调度仓储', icon: 'map', to: 'station' },
  ];
  const level = computed(() =>
    MEMBER_LEVELS.slice()
      .reverse()
      .find(({ minimum }) => account.value.growth >= minimum),
  );
  const availableCoupons = computed(
    () => account.value.coupons.filter((coupon) => couponStatus(coupon) === 'unused').length,
  );
  const orderSteps = [
    { label: '待付款', icon: 'wallet', status: 'pending_payment' },
    { label: '待发货', icon: 'shop', status: 'paid' },
    { label: '待收货', icon: 'paperplane', status: 'shipped' },
    { label: '待评价', icon: 'compose', status: 'review' },
    { label: '退款售后', icon: 'refresh', status: 'refund_pending' },
  ];
  const connected = ref(liveMall());
  const session = ref({});
  // Cached labels are hints only. The destination fetches the current user's grants before entry.
  const allowedShortcuts = [
    'rider',
    'route',
    'counter',
    'approval',
    'apply',
    'board',
    'store',
    'station',
    'merchant',
    'manage',
    'channel',
  ];
  const shownJobs = computed(() =>
    !connected.value
      ? jobs
      : !session.value?.name || !Array.isArray(session.value.jobs)
      ? []
      : session.value.jobs
          .filter((j) => allowedShortcuts.includes(j?.key))
          .map((j) => ({ to: j.key, name: j.label, icon: j.icon })),
  );
  onShow(() => {
    connected.value = liveMall();
    session.value = uni.getStorageSync(sessionLabelKey) || {};
  });
  const services = computed(() =>
    connected.value
      ? session.value.role && session.value.role !== 'user'
        ? [{ name: '岗位账号与退出', icon: 'person', url: WORK }]
        : [
            { name: '我的订单', icon: 'list', url: onlinePage('orders') },
            { name: '土特产商城', icon: 'shop', url: onlinePage('goods') },
            { name: '社区订水', icon: 'home', url: onlinePage('water') },
            { name: '水票水卡', icon: 'wallet', url: onlinePage('ticket') },
            { name: '收货地址', icon: 'location', url: onlinePage('addresses') },
            { name: '商家入驻', icon: 'shop', url: '/pages/liyun-work/merchant-apply' },
          ]
      : [
          { name: '收货地址', icon: 'location', url: ACCOUNT + 'addresses' },
          { name: '水票水卡', icon: 'wallet', url: TICKETS },
          { name: '社区订水', icon: 'home', url: COMMUNITY },
          { name: '积分享兑', icon: 'gift', url: ACCOUNT + 'rewards' },
          { name: '我要推广', icon: 'paperplane', url: ACCOUNT + 'promotion' },
          { name: '推荐中心', icon: 'staff', url: ACCOUNT + 'promotion?view=referrals' },
          { name: '门店与配送', icon: 'shop', url: '/pages/liyun-water/workbench' },
          { name: '商家经营', icon: 'shop', url: '/pages/liyun-water/business' },
          { name: '城市与渠道', icon: 'staff', url: '/pages/liyun-account/extra/channel' },
          { name: '账户设置', icon: 'gear', url: ACCOUNT + 'settings' },
        ],
  );
</script>

<style scoped lang="scss" src="./account.scss"></style>
<style scoped>
  .profile-hero {
    padding: 33rpx 28rpx 24rpx;
  }
  .identity {
    display: flex;
    align-items: center;
    gap: 20rpx;
    flex: 1;
    min-width: 0;
  }
  .avatar {
    width: 92rpx;
    height: 92rpx;
    flex: 0 0 auto;
    border-radius: 50%;
  }
  .avatar-fallback {
    display: flex;
    align-items: center;
    justify-content: center;
    background: #dcefe5;
    color: #1a5a52;
    font-size: 38rpx;
    font-weight: 750;
  }
  .profile-name {
    display: block;
    font-size: 40rpx;
    font-weight: 720;
  }
  .settings-button {
    padding: 12rpx;
    background: #ffffff18;
    border-radius: 50%;
  }
  .asset-strip {
    display: grid;
    grid-template-columns: repeat(4, 1fr);
    border-top: 1rpx solid #ffffff40;
    margin-top: 28rpx;
    padding-top: 18rpx;
  }
  .asset-cell {
    display: flex;
    align-items: center;
    flex-direction: column;
    justify-content: flex-end;
    gap: 9rpx;
    font-size: 23rpx;
  }
  .counter {
    font-size: 35rpx;
    font-weight: 740;
  }
  .orders-grid {
    display: grid;
    grid-template-columns: repeat(5, 1fr);
    margin-top: 21rpx;
  }
  .order-cell {
    display: flex;
    flex-direction: column;
    align-items: center;
    gap: 12rpx;
    font-size: 24rpx;
  }
  .membership-entry {
    display: flex;
    align-items: center;
    justify-content: space-between;
    background: #e9f4ec;
    border-color: #d6e8e2;
  }
  .quick-work {
    margin-top: 23rpx;
    display: grid;
    grid-template-columns: repeat(4, 1fr);
  }
  .job-icon {
    display: flex;
    align-items: center;
    justify-content: center;
    height: 72rpx;
    width: 78rpx;
    background: #e5f6f0;
    border-radius: 22rpx;
  }
  .work-entry .order-cell {
    font-size: 25rpx;
  }
  .quick-work {
    row-gap: 22rpx;
  }
  .staff-note,
  .sign-hint {
    padding: 18rpx 4rpx 0;
    margin-top: 23rpx;
    border-top: 1rpx solid #e7efeb;
    display: flex;
    gap: 12rpx;
    align-items: center;
    color: #486962;
    font-size: 23rpx;
    line-height: 1.65;
  }
  .staff-note {
    justify-content: space-between;
  }
  .staff-note text:last-child {
    color: #057969;
    white-space: nowrap;
    font-weight: 600;
  }
  .sign-hint view {
    font-weight: 600;
    color: #16443c;
    font-size: 27rpx;
  }
  .sign-hint text {
    font-size: 23rpx;
    color: #52736b;
    display: block;
    font-weight: 400;
  }
</style>
