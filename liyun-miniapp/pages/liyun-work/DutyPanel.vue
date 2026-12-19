<template>
  <view v-if="mode" class="duty-panel">
    <view v-if="mode === 'admin'" class="block">
      <text class="strong">开通新账号</text>
      <view
        v-for="entry in onboarding"
        :key="entry.key"
        role="button"
        class="desk-pair"
        @tap="go('manage?create=' + entry.key)"
      >
        <view :class="['duty-mark', entry.color]"
          ><uni-icons :type="entry.icon" size="22" :color="entry.ink"
        /></view>
        <view class="grow"
          ><text class="duty-title">{{ entry.title }}</text
          ><text class="muted">{{ entry.note }}</text></view
        >
        <uni-icons type="arrow-right" size="18" color="#638278" />
      </view>
    </view>
    <view v-if="mode === 'shop'" class="block service-panel">
      <view class="spread"
        ><text class="strong">会员常用</text
        ><text class="link" @tap="go('customer?tab=orders')">我的订单 ›</text></view
      >
      <view class="service-pair">
        <view class="scene-link" @tap="go('customer?tab=water')" role="button"
          ><image class="scene-picture" src="/static/liyun/spring.jpg" mode="aspectFill" aria-hidden="true" /><text class="scene-title"
            >社区订水</text
          ></view
        >
        <view class="scene-link" @tap="go('customer?tab=goods')" role="button"
          ><image class="scene-picture" src="/static/liyun/tea-product.jpg" mode="aspectFill" aria-hidden="true" /><text class="scene-title"
            >土特产</text
          ></view
        >
      </view>
      <view class="service-pair">
        <button class="duty-link" @tap="go('customer?tab=ticket')"
          ><uni-icons type="wallet" size="19" color="#087765" /> 电子水票</button
        >
        <button class="duty-link" @tap="go('customer?tab=addresses')"
          ><uni-icons type="location" size="19" color="#087765" /> 配送地址</button
        >
      </view>
    </view>
    <view class="block common-forms" v-if="mode === 'employee'">
      <text class="strong">常用申请</text>
      <view class="metric-line">
        <view
          v-for="entry in daily"
          :key="entry.key"
          role="button"
          class="metric"
          @tap="go('apply?kind=' + entry.key)"
        >
          <view :class="['duty-mark', entry.color]"
            ><uni-icons :type="entry.icon" :color="entry.ink" size="21"
          /></view>
          <text class="metric-name">{{ entry.title }}</text>
        </view>
      </view>
    </view>
    <view v-if="report" class="block" role="button" @tap="go('board')">
      <view class="spread"
        ><text class="strong">本月部门汇总</text><text class="link">查看分类 ›</text></view
      >
      <view class="metric-line">
        <view class="metric"
          ><text class="duty-value">{{ report.total }}</text
          ><text class="metric-name">申请总数</text></view
        >
        <view class="metric"
          ><text class="duty-value gold">{{ report.running }}</text
          ><text class="metric-name">待审批</text></view
        >
        <view class="metric"
          ><text class="duty-value">{{ report.approved }}</text
          ><text class="metric-name">已通过</text></view
        >
      </view>
      <view class="dealt"
        ><view class="dealt-progress"
          :style="{ width: report.total ? (report.approved * 100) / report.total + '%' : '0%' }"
        ></view
      ></view>
      <text class="muted">{{ me.department }} · 按申请发起月份统计</text>
    </view>
    <view class="block duty-error" v-if="failed" @tap="load" role="button">
      <text class="muted">工作摘要未更新</text><text class="link">点击重试 ›</text>
    </view>
    <view v-else-if="mode === 'employee' && sent.length" class="block">
      <view class="spread"
        ><text class="strong">最近发起</text
        ><text class="link" @tap="go('approval?tab=mine')">全部进度 ›</text></view
      >
      <view
        v-for="row in sent"
        :key="row.id"
        class="desk-pair own-item"
        role="button"
        @tap="go('approval?tab=mine&id=' + path(row.id))"
      >
        <view class="grow"
          ><text class="duty-title">{{ row.title }}</text
          ><text class="muted"
            >{{ forms[row.kind].name }} · {{ dateText(row.updated_at * 1000, true) }}</text
          ></view
        >
        <text :class="['badge', { amber: row.status === 1 }]">{{ statusLabel(row) }}</text>
      </view>
    </view>
    <view v-else-if="fulfillment" class="block stock-card">
      <view class="spread"
        ><text class="strong">{{ mode === 'store' ? '门店交接' : '订单履约' }}</text
        ><text class="link" @tap="load">刷新订单 ›</text></view
      >
      <view class="service-pair">
        <view class="order-count warm" role="button" @tap="orders('paid')"
          ><text>{{ mode === 'store' ? '待交接' : '待发货' }}</text
          ><text class="duty-value gold">{{ fulfillment.paid }}</text></view
        >
        <view class="order-count" role="button" @tap="orders('shipped')"
          ><text>已发货</text><text class="duty-value">{{ fulfillment.shipped }}</text></view
        >
      </view>
      <view v-if="fulfillment.item" class="desk-pair" role="button" @tap="orders('paid')">
        <view class="duty-mark mint"><uni-icons type="shop" size="20" color="#087765" /></view>
        <view class="grow"
          ><text class="duty-title">{{ fulfillment.item }}</text
          ><text class="muted">最近待处理 · {{ fulfillment.units }} 件</text></view
        >
        <text class="link">{{ mode === 'store' ? '去交接' : '去发货' }} ›</text>
      </view>
      <text class="muted gap" v-else>当前没有待处理的订单。</text>
    </view>
    <view
      v-else-if="channel"
      class="block channel-card"
      role="button"
      @tap="go('orders?kind=channel')"
    >
      <view class="spread"
        ><text class="strong">{{ channel.tier || '渠道概况' }}</text
        ><text class="link">查看业绩 ›</text></view
      >
      <view class="metric-line">
        <view class="metric"
          ><text class="duty-value">{{ channel.recruits }}</text
          ><text class="metric-name">有效招募</text></view
        >
        <template v-if="channel.self">
          <view class="metric"
            ><text class="duty-value">{{ channel.buyers }}</text
            ><text class="metric-name">成交客户</text></view
          >
          <view class="metric"
            ><text class="duty-value">{{ channel.month }}</text
            ><text class="metric-name">本月订单</text></view
          >
        </template>
      </view>
    </view>
  </view>
</template>
<script setup>
  import { computed, onMounted, ref } from 'vue';
  import { forms, statusLabel, dateText } from './model.js';
  import { reportTotals, deskMode, dispatchSummary } from './navigation.js';
  import { listApplications, fulfillmentPage, openPage, root, request, path } from './work.js';
  const props = defineProps({
    me: { type: Object, required: true },
    summary: { type: Object, required: true },
  });
  const mode = computed(() => deskMode(props.me));
  const report = computed(() => {
    const data = props.summary.department_report;
    if (
      !data ||
      data.department !== props.me.department ||
      !Array.isArray(data.rows) ||
      !props.me.duties?.some((d) => ['city_lead', 'observer'].includes(d))
    )
      return null;
    return reportTotals(data.rows);
  });
  const onboarding = [
    {
      key: 'user',
      icon: 'staff',
      title: '新增内部员工',
      note: '选择城市，创建后分配部门和岗位',
      color: 'blue',
      ink: '#235f9f',
    },
    {
      key: 'rider',
      icon: 'paperplane',
      title: '开通配送骑手',
      note: '按服务城市接单、送达和回桶',
      color: 'mint',
      ink: '#087765',
    },
  ];
  const daily = [
    { key: 'leave', title: '我要请假', icon: 'calendar', color: 'blue', ink: '#235f9f' },
    { key: 'expenses', title: '费用报销', icon: 'wallet', color: 'sand', ink: '#995904' },
    { key: 'outing', title: '外出登记', icon: 'location', color: 'mint', ink: '#087765' },
  ];
  const go = (target) => openPage(root + target);
  const orders = (tab) => go('orders?kind=' + mode.value + '&status=' + tab);
  const sent = ref([]),
    fulfillment = ref(null),
    channel = ref(null),
    failed = ref(false);
  let fetching = false;
  async function load() {
    if (fetching) return;
    fetching = true;
    failed.value = false;
    try {
      if (mode.value === 'store' || mode.value === 'merchant') {
        const [current, shipped] = await Promise.all(
          ['paid', 'shipped'].map((tab) => fulfillmentPage(mode.value, tab, 1, 1)),
        );
        fulfillment.value = dispatchSummary(current, shipped);
      } else if (mode.value === 'employee') {
        const rows = await listApplications(props.me, 'mine');
        sent.value = rows.slice(0, 2);
      } else if (mode.value === 'channel') {
        const member = await request('/marketing/me');
        const self = member.permissions?.includes('marketing.self')
          ? await request('/marketing/performance')
          : null;
        channel.value = {
          tier: member.tier_name,
          recruits: member.valid_recruits,
          self: !!self,
          buyers: self?.buyer_count,
          month: self?.month_order_count,
        };
      }
    } catch {
      failed.value = true;
    } finally {
      fetching = false;
    }
  }
  onMounted(load);
</script>
<style scoped>
  /* UniApp can isolate styles across component boundaries. Keep this card self-contained. */
  .duty-panel,
  .duty-panel .block,
  .duty-panel .duty-link,
  .duty-panel .metric,
  .duty-panel .scene-link,
  .duty-panel .order-count,
  .duty-panel .desk-pair {
    box-sizing: border-box;
  }
  .duty-panel .block {
    background: #fff;
    border-radius: 26rpx;
    padding: 24rpx 26rpx;
    margin: 0 0 20rpx;
    box-shadow: 0 3rpx 12rpx rgba(15, 73, 59, 0.025);
  }
  .duty-panel .spread {
    display: flex;
    align-items: center;
    justify-content: space-between;
    gap: 16rpx;
  }
  .duty-panel .strong {
    display: block;
    font-size: 31rpx;
    line-height: 1.45;
    font-weight: 650;
    color: #153e3a;
    overflow-wrap: anywhere;
  }
  .duty-panel .grow {
    flex: 1;
    min-width: 0;
  }
  .duty-panel .muted {
    color: #5a746f;
    font-size: 24rpx;
    line-height: 1.65;
  }
  .duty-panel .badge {
    display: inline-flex;
    align-items: center;
    padding: 6rpx 15rpx;
    background: #e4f5ee;
    color: #08786d;
    font-size: 23rpx;
    font-weight: 600;
    border-radius: 99rpx;
    flex-shrink: 0;
  }
  .duty-panel .amber {
    background: #fff0d8;
    color: #985400;
  }
  .duty-panel .gap {
    margin-top: 22rpx;
  }
  .desk-pair,
  .duty-error,
  .service-pair,
  .metric-line,
  .metric,
  .duty-mark,
  .order-count,
  .duty-link {
    display: flex;
    align-items: center;
  }
  .desk-pair {
    gap: 18rpx;
    padding-top: 22rpx;
    margin-top: 20rpx;
    border-top: 1rpx solid #edf3f1;
  }
  .duty-title,
  .metric .metric-name,
  .muted,
  .duty-value {
    display: block;
    overflow-wrap: anywhere;
  }
  .duty-title {
    font-size: 28rpx;
    font-weight: 600;
    margin-bottom: 6rpx;
  }
  .duty-mark {
    width: 70rpx;
    height: 70rpx;
    flex-shrink: 0;
    border-radius: 22rpx;
    justify-content: center;
  }
  .mint {
    background: #dcf6ed;
  }
  .blue {
    background: #e3efff;
  }
  .sand {
    background: #fff0db;
  }
  .duty-error {
    justify-content: space-between;
  }
  .duty-panel .link {
    color: #08786d;
    font-weight: 600;
    padding: 8rpx 0;
    font-size: 24rpx;
    white-space: nowrap;
  }
  .metric-line {
    justify-content: space-around;
    gap: 10rpx;
    margin-top: 23rpx;
  }
  .metric {
    flex: 1;
    flex-direction: column;
    color: #43645d;
    gap: 8rpx;
    font-size: 25rpx;
  }
  .duty-value {
    font-size: 42rpx;
    color: #006554;
    font-weight: 700;
    line-height: 1.3;
    font-variant-numeric: tabular-nums;
  }
  .gold {
    color: #a25a06;
  }
  .dealt {
    border-radius: 30rpx;
    overflow: hidden;
    background: #e5eee9;
    height: 12rpx;
    margin: 25rpx 0 14rpx;
  }
  .dealt .dealt-progress {
    height: 100%;
    background: linear-gradient(100deg, #067962, #2ac197);
  }
  .service-pair {
    gap: 18rpx;
    margin-top: 20rpx;
  }
  .order-count {
    padding: 22rpx 20rpx;
    justify-content: space-between;
    border-radius: 18rpx;
    background: #e8f7f2;
    flex: 1;
    color: #095a4d;
  }
  .warm {
    background: #fff3df;
    color: #865211;
  }
  .scene-link {
    position: relative;
    overflow: hidden;
    height: 155rpx;
    border-radius: 18rpx;
    flex: 1;
  }
  .scene-link .scene-picture {
    width: 100%;
    height: 100%;
    display: block;
  }
  .scene-link .scene-title {
    position: absolute;
    left: 0;
    right: 0;
    bottom: 0;
    padding: 34rpx 17rpx 14rpx;
    background: linear-gradient(transparent, #022d23b8);
    color: #fff;
    font-weight: 650;
  }
  .duty-link {
    color: #096553;
    background: #e9f7f2;
    font-size: 26rpx;
    margin: 0;
    gap: 10rpx;
    border: 0;
    justify-content: center;
    border-radius: 16rpx;
    line-height: 1.4;
    min-height: 82rpx;
    padding: 10rpx 0;
    flex: 1;
  }
  .duty-link:after {
    border: 0;
  }
  @media (max-width: 345px) {
    .order-count {
      padding: 18rpx 14rpx;
    }
    .duty-value {
      font-size: 38rpx;
    }
  }
</style>
