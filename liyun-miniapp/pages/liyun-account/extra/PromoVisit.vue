<template>
  <AccountSheet open :title="'模拟扫码 · ' + kind.label" @close="$emit('close')">
    <view class="visit">
      <view class="visit-banner" :class="{ complete: done }">
        <view class="banner-icon">
          <uni-icons
            :type="done ? 'checkbox-filled' : company ? 'shop' : customer ? 'person' : 'personadd'"
            :color="done ? '#0f916d' : '#107665'"
            size="31"
          />
        </view>
        <view class="text-box">
          <text class="heading">{{ title }}</text>
          <text class="intro">{{ description }}</text>
        </view>
      </view>
      <template v-if="company">
        <view class="row"><text>访问来源</text><text class="value">公司统一推广</text></view>
        <view class="row"><text>个人归属</text><text class="value">无</text></view>
        <view class="row"><text>个人提成</text><text class="value">不计提</text></view>
      </template>
      <template v-else>
        <view class="row"
          ><text>{{ customer ? '客户' : '新成员' }}</text
          ><text class="value">{{ kind.visitor }} · {{ kind.phone }}</text></view
        >
        <view class="row"
          ><text>{{ customer ? '推广员编号' : '推荐人编号' }}</text
          ><text class="value">{{ member }}</text></view
        >
        <view v-if="!customer" class="row"
          ><text>加入团队</text><text class="value">澧沄臻品 · 张家界</text></view
        >
        <view v-if="done && customer" class="goods">
          <image
            class="product"
            src="/pages/liyun-account/extra/static/reference-account/water-15.jpg"
            mode="aspectFit"
          />
          <view class="text-box">
            <text class="value">{{ SAMPLE_ORDER.title }}</text>
            <text class="hint">{{
              flow.purchase ? '首单已记入业绩' : '体验绑定后的第一笔消费'
            }}</text>
          </view>
          <text class="price">¥{{ money(SAMPLE_ORDER.amount) }}</text>
        </view>
      </template>
      <text class="notice">模拟数据 · 仅在本机体验，不涉及真实注册、交易或分成</text>
      <button class="visit-btn confirm" @tap="next">{{ action }}</button>
      <view class="visit-tools">
        <button class="visit-btn back" @tap="$emit('close')">返回推广码</button>
        <button v-if="done" class="visit-btn reset" @tap="$emit('reset')">重置本次模拟</button>
      </view>
    </view>
  </AccountSheet>
</template>

<script setup>
  import { computed } from 'vue';
  import AccountSheet from '../AccountSheet.vue';
  import { SAMPLE_ORDER, money } from '../../../mock/promotion.js';
  import { liveMall } from '../../mall-mode.js';

  const props = defineProps({ kind: Object, member: String, flow: Object });
  const emit = defineEmits(['close', 'confirm', 'purchase', 'reset', 'records']);
  const customer = computed(() => props.kind.id === 'customer');
  const company = computed(() => props.kind.id === 'company');
  const done = computed(() => !company.value && !!props.flow[props.kind.id]);
  const title = computed(() => {
    if (company.value) return '澧沄臻品商城';
    if (!done.value) return customer.value ? '确认客户绑定' : '新伙伴注册';
    if (!customer.value) return '已加入直属团队';
    return props.flow.purchase ? '模拟首单已完成' : '客户绑定成功';
  });
  const description = computed(() => {
    if (!done.value) return props.kind.intro;
    if (!customer.value) return '推广员可在直属团队中查看这位新成员。';
    return props.flow.purchase
      ? '客户明细和本月成交金额已更新。'
      : '推广员已能在客户明细中查看这位新客户。';
  });
  const action = computed(() => {
    if (!done.value) return props.kind.action;
    if (!customer.value) return '查看直属团队';
    return props.flow.purchase ? '查看我的客户' : '模拟首单';
  });
  function next() {
    if (company.value) {
      if (liveMall()) {
        uni.showToast({ title: '请在本机模拟模式体验商城', icon: 'none' });
        return;
      }
      emit('close');
      uni.switchTab({ url: '/pages/liyun-shop/home' });
    } else if (!done.value) emit('confirm');
    else if (customer.value && !props.flow.purchase) emit('purchase');
    else emit('records', customer.value ? 'customers' : 'team');
  }
</script>

<style scoped lang="scss">
  .visit {
    padding: 12rpx 2rpx 0;
    color: #193e36;
  }
  .visit-banner,
  .row,
  .goods,
  .visit-tools,
  .banner-icon {
    display: flex;
    align-items: center;
  }
  .visit-banner {
    gap: 21rpx;
    padding: 24rpx;
    background: linear-gradient(120deg, #ddf6ed, #f4f9ec);
    border-radius: 26rpx;
    margin-bottom: 12rpx;
  }
  .banner-icon {
    width: 88rpx;
    height: 88rpx;
    flex: none;
    justify-content: center;
    border-radius: 50%;
    background: #fff;
  }
  .text-box {
    flex: 1;
    min-width: 0;
  }
  .heading,
  .intro,
  .hint,
  .notice {
    display: block;
  }
  .heading {
    font-size: 34rpx;
    font-weight: 750;
  }
  .intro,
  .hint {
    color: #496f64;
    font-size: 25rpx;
    line-height: 1.6;
    margin-top: 7rpx;
  }
  .row {
    min-height: 92rpx;
    justify-content: space-between;
    border-bottom: 1rpx solid #edf2ef;
    font-size: 26rpx;
    color: #5e776f;
    gap: 20rpx;
  }
  .value,
  .price {
    font-weight: 600;
    color: #163f36;
    font-size: 27rpx;
  }
  .goods {
    margin-top: 20rpx;
    gap: 16rpx;
    padding: 12rpx 17rpx;
    background: #f6f9f8;
    border-radius: 20rpx;
  }
  .product {
    width: 90rpx;
    height: 103rpx;
    border-radius: 14rpx;
  }
  .price {
    color: #096e5c;
  }
  .notice {
    font-size: 22rpx;
    text-align: center;
    color: #647973;
    line-height: 1.6;
    margin: 28rpx 0 17rpx;
  }
  .visit .visit-btn {
    border: none;
    display: flex;
    align-items: center;
    justify-content: center;
    background: transparent;
    padding: 0;
    line-height: 1.3;
    border-radius: 0;
    font-size: 26rpx;
  }
  .visit .visit-btn::after {
    border: 0;
  }
  .visit .confirm {
    min-height: 91rpx;
    width: 100%;
    border-radius: 90rpx;
    background: linear-gradient(110deg, #149575, #08725f);
    color: #fff;
    font-weight: 650;
    font-size: 30rpx;
  }
  .visit-tools {
    justify-content: center;
    margin-top: 8rpx;
  }
  .visit-tools .visit-btn {
    height: 78rpx;
    margin: 0;
    padding: 0 35rpx;
    color: #1a7968;
  }
  .visit-tools .reset {
    color: #62796f;
    position: relative;
  }
  .reset::before {
    content: '';
    position: absolute;
    left: 0;
    top: 25rpx;
    width: 1rpx;
    height: 30rpx;
    background: #d4e2de;
  }
</style>
