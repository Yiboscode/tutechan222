<template>
  <s-layout title="商城客服" :on-share-app-message="false">
    <view class="support">
      <view class="support-intro">
        <view class="support-indicator" />
        <view>
          <text class="support-title">澧沄服务台</text>
          <text class="support-mode">{{ connected ? '自助服务' : '模拟数据' }} · 配送、水票与售后</text>
        </view>
      </view>

      <view v-if="connected" class="online-support">
        <view class="bubble">在订单里查看配送进度或申请售后。查询余票、出示核销码，请进入水票服务。</view>
        <button v-for="choice in services" :key="choice.tab" class="service-link" @tap="showService(choice.tab)">
          <text>{{ choice.title }}</text><uni-icons type="right" size="18" color="#146758" />
        </button>
        <!-- #ifdef MP-WEIXIN -->
        <button class="service-link" open-type="contact">联系微信客服</button>
        <!-- #endif -->
      </view>
      <template v-else>
      <scroll-view class="transcript" scroll-y :scroll-into-view="scrollTarget" scroll-with-animation>
        <view
          v-for="item in messages"
          :id="item.id"
          :key="item.id"
          class="message"
          :class="{ 'message-customer': item.sender === 'customer' }"
        >
          <view class="bubble">
            <text>{{ item.text }}</text>
            <text v-if="item.orderNumber" class="message-order">订单 {{ item.orderNumber }}</text>
          </view>
        </view>
      </scroll-view>

      <view class="composer">
        <view class="topics">
          <button v-for="topic in supportTopics" :key="topic" class="topic" @tap="send(topic)">
            {{ topic }}
          </button>
        </view>
        <input v-model.trim="relatedOrder" class="field" placeholder="关联订单号（可选）" maxlength="40" />
        <view class="compose-row">
          <input
            v-model="draft"
            class="field message-input"
            placeholder="输入你想咨询的事项"
            maxlength="300"
            confirm-type="send"
            @confirm="send()"
          />
          <button class="send" @tap="send()">发送</button>
        </view>
      </view>
      </template>
    </view>
  </s-layout>
</template>

<script setup>
import { nextTick, ref } from 'vue';
import { liveMall, onlinePage } from '../mall-mode.js';
import { onLoad, onShow } from '@dcloudio/uni-app';
import { createSupportChat, supportTopics } from '@/mock/support.js';
import { localStorageAdapter } from '@/mock/local-storage.js';

const connected = ref(liveMall());
const services = [
  { title: '查询配送与申请售后', tab: 'orders' },
  { title: '查看水票与核销码', tab: 'ticket' },
  { title: '选择配送地址', tab: 'addresses' },
];
function showService(tab) { uni.navigateTo({ url: onlinePage(tab) }); }
const chat = createSupportChat(localStorageAdapter);
const messages = ref([]);
onShow(() => {
  connected.value = liveMall();
  messages.value = connected.value ? [] : chat.messages();
  if (!connected.value) scrollToReply();
});
const draft = ref('');
const relatedOrder = ref('');
const scrollTarget = ref('');

function scrollToReply() {
  nextTick(() => { scrollTarget.value = messages.value[messages.value.length - 1]?.id || ''; });
}

onLoad((options) => {
  relatedOrder.value = String(options?.order || '').slice(0, 40);
  scrollToReply();
});

function send(topic = draft.value) {
  try {
    messages.value = chat.send(topic, relatedOrder.value);
    draft.value = '';
    scrollToReply();
  } catch (error) {
    uni.showToast({ title: error.message, icon: 'none' });
  }
}
</script>

<style lang="scss" scoped>
.support { min-height: 88vh; background: #edf6f3; padding: 24rpx; box-sizing: border-box; }
.support-intro { display: flex; gap: 16rpx; align-items: center; padding: 22rpx; border-radius: 20rpx; color: #fff; background: #146758; }
.support-indicator { width: 20rpx; height: 20rpx; border-radius: 50%; background: #a5dfc6; }
.support-title,.support-mode { display: block; }
.support-title { font-size: 34rpx; font-weight: 700; }
.support-mode { color: #d1eee2; margin-top: 6rpx; font-size: 23rpx; }
.online-support { padding-top: 20rpx; }
.service-link { margin-top: 16rpx; display: flex; justify-content: space-between; align-items: center; background: white; font-size: 28rpx; color: #115648; border-radius: 18rpx; line-height: 3; }
.transcript { height: 48vh; margin: 16rpx 0; }
.message { display: flex; margin: 16rpx 0; padding-right: 80rpx; }
.message-customer { justify-content: flex-end; padding: 0 0 0 80rpx; }
.bubble { border: 1rpx solid #d8eae3; border-radius: 17rpx; padding: 19rpx; color: #173f37; font-size: 27rpx; line-height: 1.5; background: #fff; overflow-wrap: anywhere; }
.message-customer .bubble { background: #d5eee1; }
.message-order { display: block; font-size: 22rpx; color: #506d62; margin-top: 7rpx; }
.composer { background: #fff; padding: 18rpx; border-radius: 20rpx; }
.topics,.compose-row { display: flex; flex-wrap: wrap; gap: 10rpx; }
.topic { margin: 0; padding: 0 16rpx; line-height: 58rpx; background: #edf6f3; color: #225f54; font-size: 23rpx; border-radius: 22rpx; }
.topic::after,.send::after { border: 0; }
.field { background: #f4f8f6; height: 68rpx; padding: 0 16rpx; margin-top: 12rpx; border-radius: 12rpx; font-size: 26rpx; }
.message-input { flex: 1 1 220rpx; min-width: 0; }
.send { margin: 12rpx 0 0; background: #087969; color: #fff; line-height: 68rpx; padding: 0 23rpx; font-size: 26rpx; }
</style>
