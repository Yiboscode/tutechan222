<template>
  <s-layout title="推广明细">
    <view class="report">
      <view class="report-banner">
        <view class="spread">
          <text class="banner-title">累计成交金额（元）</text>
          <text class="sample">模拟数据</text>
        </view>
        <text class="total">{{ money(totals.sales) }}</text>
        <view class="spread summary">
          <view
            ><text>本月成交</text><text class="metric">¥{{ money(totals.monthSales) }}</text></view
          >
          <view
            ><text>有效订单</text><text class="metric">{{ totals.orders }} 笔</text></view
          >
          <view
            ><text>累计提成</text><text class="metric">¥{{ money(totals.commission) }}</text></view
          >
        </view>
      </view>
      <view class="tabs" role="tablist">
        <view
          v-for="item in tabs"
          :key="item.key"
          role="tab"
          class="tab"
          :class="{ active: item.key === tab }"
          :aria-selected="item.key === tab"
          @tap="select(item.key)"
        >
          {{ item.name }}
        </view>
      </view>

      <template v-if="tab === 'sales'">
        <view class="surface trend">
          <view class="spread">
            <text class="title">近半年成交</text>
            <text class="muted">单位（元）</text>
          </view>
          <view class="bars">
            <view
              v-for="bar in trend"
              :key="bar.month"
              role="button"
              class="bar-slot"
              :class="{ picked: month === bar.month }"
              :aria-label="bar.month + ' 月成交'"
              @tap="filterMonth(bar.month)"
            >
              <text class="bar-count">{{ bar.display }}</text>
              <view class="bar" :style="{ height: bar.height }"></view>
              <text class="month">{{ bar.label }}</text>
            </view>
          </view>
          <view class="monthly spread" v-if="month">
            <text>{{ month }}　成交 ¥{{ money(monthTotal) }}</text>
            <text class="link" role="button" @tap="filterMonth('')">查看全部</text>
          </view>
          <text v-else class="chart-tip">点击月份查看当月订单</text>
        </view>
        <view class="surface">
          <view class="spread"
            ><text class="title">成交记录</text
            ><text class="muted">共 {{ rows.length }} 笔</text></view
          >
          <view class="record" role="button" v-for="row in shown" :key="row.id" @tap="detail = row">
            <view class="body">
              <text class="name"
                ><text>{{ row.name }}</text
                ><text v-if="row.recent" class="recent">本次模拟</text></text
              >
              <text class="muted line">{{ row.day }} · {{ row.title }}</text>
            </view>
            <view class="amount"
              ><text class="value">¥{{ money(row.amount) }}</text>
              <text class="muted line">提成 ¥{{ money(row.commission) }}</text>
            </view>
            <uni-icons type="right" color="#8aa29a" size="14" />
          </view>
          <text v-if="!rows.length" class="empty">该月暂无成交记录</text>
        </view>
      </template>

      <view v-else class="surface">
        <view class="spread">
          <text class="title">{{ customers ? '客户明细' : '直属成员' }}</text>
          <text class="muted">共 {{ rows.length }} 人</text>
        </view>
        <view class="search">
          <uni-icons type="search" size="19" color="#758c83" />
          <input
            v-model="search"
            maxlength="26"
            confirm-type="search"
            class="search-field"
            placeholder="搜索姓名或手机尾号"
          />
          <view v-if="search" @tap="search = ''" class="clear" aria-label="清空搜索" role="button">
            <uni-icons type="clear" color="#778f85" size="18" />
          </view>
        </view>
        <view
          v-for="(row, i) in shown"
          :key="row.id"
          role="button"
          class="record"
          @tap="detail = row"
        >
          <view class="portrait" :class="'hue-' + (i % 4)">{{ row.name.slice(0, 1) }}</view>
          <view class="body">
            <text class="name"
              ><text>{{ row.name }}</text
              ><text v-if="row.recent" class="recent">本次模拟</text></text
            >
            <text class="muted line">{{ row.phone }}</text>
          </view>
          <view class="amount">
            <text class="value">{{ customers ? '¥' + money(row.sales) : row.role }}</text>
            <text class="muted line">{{
              customers ? row.orders + ' 笔订单' : row.joined + ' 加入'
            }}</text>
          </view>
          <uni-icons type="right" color="#8aa29a" size="14" />
        </view>
        <text v-if="!rows.length" class="empty"
          >没有匹配的{{ customers ? '客户' : '成员' }}，请换个关键词</text
        >
      </view>
      <view class="pager" @tap="limit += 12" role="button" v-if="shown.length < rows.length">
        加载更多<uni-icons type="down" color="#287a69" size="15" />
      </view>
      <text v-else-if="rows.length" class="end">已显示全部记录</text>
    </view>
    <AccountSheet :open="!!detail" :title="detailTitle" @close="detail = null">
      <view class="detail" v-if="detail">
        <view class="person">
          <view class="portrait">{{ detail.name.slice(0, 1) }}</view>
          <view class="body"
            ><text class="title">{{ detail.name }}</text>
            <text class="muted line">{{ detail.phone || detail.title }}</text>
          </view>
          <text class="status">{{ tab === 'sales' ? '已完成' : detail.role }}</text>
        </view>
        <view class="pair spread" v-for="pair in fields" :key="pair[0]">
          <text class="muted">{{ pair[0] }}</text
          ><text>{{ pair[1] }}</text>
        </view>
        <view v-if="customers" class="orders">
          <text class="name">成交记录</text>
          <text v-if="!relatedOrders.length" class="muted line">已绑定，暂未下单</text>
          <view class="record" v-for="order in relatedOrders" :key="order.id">
            <view class="body"
              ><text>{{ order.title }} × {{ order.count }}</text>
              <text class="muted line">{{ order.day }} · {{ order.id }}</text>
            </view>
            <text class="value">¥{{ money(order.amount) }}</text>
          </view>
        </view>
        <text class="end">模拟数据 · 金额仅供预览</text>
      </view>
    </AccountSheet>
  </s-layout>
</template>

<script setup>
  import { computed, ref, watch } from 'vue';
  import { onLoad, onShow } from '@dcloudio/uni-app';
  import AccountSheet from '../AccountSheet.vue';
  import { useAccount } from '../useAccount.js';
  import { createPromotion, matchPeople, money, summarize } from '../../../mock/promotion.js';
  import { localStorageAdapter } from '../../../mock/local-storage.js';
  const { account } = useAccount();
  const store = createPromotion(localStorageAdapter, account.value.profile.id);
  const data = ref(store.read());
  const totals = computed(() => summarize(data.value));
  const tabs = [
    { key: 'sales', name: '业绩明细' },
    { key: 'customers', name: '我的客户' },
    { key: 'team', name: '直属团队' },
  ];
  const tab = ref('sales');
  const search = ref('');
  const month = ref('');
  const detail = ref(null);
  const limit = ref(12);
  const customers = computed(() => tab.value === 'customers');
  const rows = computed(() =>
    tab.value === 'sales'
      ? data.value.orders.filter((row) => row.day.startsWith(month.value))
      : matchPeople(customers.value ? data.value.customers : data.value.team, search.value),
  );
  const shown = computed(() => rows.value.slice(0, limit.value));
  const monthTotal = computed(
    () => totals.value.trend.find((item) => item.month === month.value)?.amount || 0,
  );
  const trend = computed(() => {
    const max = Math.max(1, ...totals.value.trend.map((item) => item.amount));
    return totals.value.trend.map(({ month, amount }) => ({
      month,
      label: Number(month.slice(5)) + '月',
      height: Math.max(2, Math.round((132 * amount) / max)) + 'rpx',
      display: money(amount),
    }));
  });
  const detailTitle = computed(() =>
    tab.value === 'sales' ? '推广订单' : customers.value ? '客户详情' : '成员详情',
  );
  const fields = computed(() => {
    const d = detail.value;
    if (!d) return [];
    if (tab.value === 'sales')
      return [
        ['订单编号', d.id],
        ['成交日期', d.day],
        ['商品数量', d.count],
        ['实付金额', '¥' + money(d.amount)],
        ['推广提成', '¥' + money(d.commission)],
      ];
    if (customers.value)
      return [
        ['绑定来源', '客户码'],
        ['绑定时间', d.joined],
        ['累计消费', '¥' + money(d.sales)],
      ];
    return [
      ['加入方式', '推荐码注册'],
      ['加入时间', d.joined],
      ['推荐人编号', account.value.profile.id],
      ['所属团队', '澧沄臻品 · 张家界'],
    ];
  });
  const relatedOrders = computed(() =>
    data.value.orders.filter((order) => order.client === detail.value?.id),
  );
  watch(search, () => {
    limit.value = 12;
  });
  function select(key) {
    tab.value = key;
    search.value = '';
    detail.value = null;
    month.value = '';
    limit.value = 12;
  }
  function filterMonth(value) {
    month.value = month.value === value ? '' : value;
    limit.value = 12;
  }
  onLoad((options) => {
    if (tabs.some((entry) => entry.key === options?.tab)) select(options.tab);
  });
  onShow(() => {
    data.value = store.read();
  });
</script>

<style scoped lang="scss">
  .report,
  .detail {
    color: #183d36;
    font: 27rpx/1.4 'PingFang SC', 'Microsoft YaHei', sans-serif;
    font-variant-numeric: tabular-nums;
  }
  .report {
    min-height: 100vh;
    box-sizing: border-box;
    padding: 24rpx 25rpx calc(35rpx + env(safe-area-inset-bottom));
    background: #f2f7f4;
  }
  .spread,
  .tabs,
  .record,
  .person,
  .search,
  .pager,
  .portrait,
  .clear {
    display: flex;
    align-items: center;
  }
  .spread {
    justify-content: space-between;
  }
  .report-banner {
    padding: 33rpx 34rpx 35rpx;
    border-radius: 28rpx;
    background: radial-gradient(ellipse at 105% -40%, #4db396 17%, transparent 65%),
      linear-gradient(110deg, #0a5149, #107561);
    color: white;
  }
  .sample,
  .status,
  .recent {
    font-size: 22rpx;
    padding: 5rpx 14rpx;
    border-radius: 44rpx;
    background: rgba(255, 255, 255, 0.13);
  }
  .total {
    display: block;
    font: 700 64rpx/1.15 Arial, sans-serif;
    margin: 18rpx 0 33rpx;
  }
  .summary,
  .banner-title {
    color: #d2ede2;
    font-size: 24rpx;
  }
  .metric {
    display: block;
    color: #fff;
    font-weight: 650;
    margin-top: 6rpx;
    font-size: 29rpx;
  }
  .tabs {
    padding: 4rpx 0 20rpx;
  }
  .tab {
    flex: 1;
    position: relative;
    text-align: center;
    font-size: 30rpx;
    color: #5b736b;
    line-height: 95rpx;
  }
  .active {
    font-weight: 700;
    color: #097964;
  }
  .active::after {
    content: '';
    position: absolute;
    bottom: 3rpx;
    left: 50%;
    transform: translateX(-50%);
    width: 58rpx;
    height: 7rpx;
    border-radius: 8rpx;
    background: #0e9778;
  }
  .surface {
    border-radius: 28rpx;
    background: white;
    padding: 29rpx 28rpx 7rpx;
  }
  .title {
    font-size: 32rpx;
    font-weight: 700;
  }
  .muted,
  .chart-tip,
  .end,
  .empty {
    color: #667c75;
    font-size: 24rpx;
  }
  .trend {
    margin-bottom: 20rpx;
    padding-bottom: 20rpx;
  }
  .bars {
    display: flex;
    align-items: flex-end;
    margin: 18rpx -6rpx 0;
    min-height: 218rpx;
  }
  .bar-slot {
    flex: 1;
    display: flex;
    flex-direction: column;
    align-items: center;
    gap: 9rpx;
    font-size: 22rpx;
  }
  .bar {
    background: linear-gradient(#36b796, #b3e4d1);
    width: 45rpx;
    border-radius: 10rpx 10rpx 2rpx 2rpx;
  }
  .bar-count {
    font-size: 20rpx;
    font-weight: 600;
  }
  .month {
    color: #5b736b;
  }
  .picked .bar {
    background: linear-gradient(#ffc764, #eea34b);
  }
  .picked .month {
    font-weight: 650;
    color: #915311;
  }
  .monthly,
  .chart-tip {
    border-top: 1rpx solid #ecf2ef;
    margin-top: 17rpx;
    padding-top: 18rpx;
  }
  .chart-tip,
  .end,
  .empty {
    display: block;
    text-align: center;
    font-size: 23rpx;
  }
  .link,
  .pager {
    color: #0b7661;
  }
  .search {
    gap: 12rpx;
    background: #f3f7f5;
    height: 78rpx;
    border-radius: 41rpx;
    margin-top: 24rpx;
    padding: 0 25rpx;
  }
  .search-field,
  .body {
    flex: 1;
    min-width: 0;
  }
  .search-field {
    background: transparent;
    font-size: 27rpx;
    height: 68rpx;
  }
  .clear {
    height: 69rpx;
    width: 57rpx;
    justify-content: center;
  }
  .record {
    gap: 16rpx;
    padding: 26rpx 0;
    border-bottom: 1rpx solid #edf2ef;
  }
  .record:last-child {
    border-bottom: 0;
  }
  .portrait {
    width: 74rpx;
    height: 74rpx;
    justify-content: center;
    border-radius: 50%;
    background: #dff4eb;
    font-size: 29rpx;
    font-weight: 650;
    color: #1a7163;
    flex: none;
  }
  .hue-1 {
    background: #fbefdb;
    color: #a26220;
  }
  .hue-2 {
    background: #e4eef9;
    color: #447398;
  }
  .hue-3 {
    background: #f9eae1;
    color: #ab614d;
  }
  .name,
  .value {
    font-weight: 650;
    font-size: 29rpx;
  }
  .value {
    color: #0a6959;
  }
  .recent,
  .status {
    color: #166e5d;
    background: #e0f4ec;
    margin-left: 12rpx;
    font-weight: 500;
    white-space: nowrap;
  }
  .recent {
    padding: 3rpx 9rpx;
    font-size: 19rpx;
  }
  .amount {
    text-align: right;
  }
  .line {
    display: block;
    margin-top: 6rpx;
    line-height: 1.4;
  }
  .pager,
  .end {
    justify-content: center;
    padding: 27rpx 0;
  }
  .empty {
    padding: 80rpx 0;
    font-size: 26rpx;
  }
  .person {
    gap: 20rpx;
    background: #f2f8f4;
    margin: 15rpx 0 10rpx;
    border-radius: 22rpx;
    padding: 27rpx;
  }
  .pair {
    min-height: 84rpx;
    padding: 0 10rpx;
    border-bottom: 1rpx solid #edf2ef;
  }
  .pair .muted {
    font-size: 26rpx;
  }
  .orders {
    padding: 25rpx 10rpx 0;
  }
</style>
