<template>
  <view class="promo-desk account-screen">
    <image class="scenery" src="/static/liyun/reference-account/promote-hills.jpg" mode="scaleToFill" />
    <view class="mast">
      <view class="brand">
        <text>澧沄臻品</text>
        <text v-if="state.tier && state.personal" class="badge">{{ state.tier }}</text>
      </view>
      <text class="headline">我的推广码</text>
    </view>
    <view class="ticket panel">
      <view v-if="state.type && state.status !== 'login'" class="kinds" role="tablist">
        <button
          v-for="kind in codeKinds"
          :key="kind.id"
          class="kind"
          :class="{ selected: kind.id === state.type }"
          role="tab"
          :aria-selected="kind.id === state.type"
          @tap="choose(kind.id)"
        >
          <uni-icons v-if="!state.personal && kind.id !== 'company'" type="locked" size="14" color="#758c85" />
          {{ kind.label }}
        </button>
      </view>
      <view v-if="state.status === 'ready'" class="code-area">
        <view class="code-frame" role="button" aria-label="放大推广码" @tap="zoom = true">
          <image
            :key="state.type"
            :data-kind="state.type"
            :src="state.code.image"
            :aria-label="state.code.title"
            class="qr"
            mode="aspectFit"
            :show-menu-by-longpress="true"
            @error="imageFailed"
          />
        </view>
        <text class="section-title">{{ state.code.title }}</text>
        <text v-if="state.code.owner" class="meta">{{ state.code.owner }}</text>
        <text class="meta usage">{{ state.code.note }}</text>
        <view class="actions">
          <button class="button quiet fill" @tap="zoom = true">放大查看</button>
          <button
            v-if="state.type !== 'company' && state.referral"
            class="button fill"
            @tap="copy(state.referral)"
          >复制推广编号</button>
          <button v-else class="button fill" @tap="refresh">刷新推广码</button>
        </view>
        <text v-if="state.type !== 'company' && state.referral" class="meta number" selectable>
          推广编号 {{ state.referral }}
        </text>
      </view>
      <view v-else-if="state.status === 'loading'" class="notice">
        <text class="meta">正在读取推广码…</text>
      </view>
      <view v-else class="notice">
        <uni-icons :type="state.status === 'login' ? 'person' : 'info'" size="34" color="#23706b" />
        <text class="meta">{{ state.message || '请登录后查看可用的推广码。' }}</text>
        <button v-if="state.status === 'login'" class="button" @tap="open('/pages/liyun-work/index')">
          进入登录
        </button>
        <button v-else-if="state.status === 'restricted'" class="button" @tap="choose('company')">
          查看公司码
        </button>
        <button v-else class="button" @tap="refresh">重新加载</button>
      </view>
    </view>

    <view v-if="state.channel" class="panel spread channel" role="button" @tap="open('/pages/liyun-work/index?go=channel')">
      <view class="row-text">
        <text class="section-title">渠道经营工作台</text>
        <text class="meta">查看渠道资料与推广业绩</text>
      </view>
      <uni-icons type="right" color="#38776a" size="16" />
    </view>
    <view v-else-if="state.channelError" class="panel channel">
      <text class="meta">渠道岗位查询失败，{{ state.channelError }}</text>
      <button class="button quiet" @tap="refresh">重新查询</button>
    </view>
    <AccountSheet v-if="state.code" :open="zoom" :title="state.code.title" centered @close="zoom = false">
      <image class="qr large" mode="aspectFit" :src="state.code.image" :show-menu-by-longpress="true" />
      <text class="meta usage">{{ state.code.note }}</text>
    </AccountSheet>
  </view>
</template>

<script setup>
  import { onBeforeUnmount, onMounted, reactive, ref } from 'vue';
  import { hasSession, serverRequest } from '../../mall-client.js';
  import AccountSheet from '../AccountSheet.vue';
  import { copy, open } from '../useAccount.js';
  import { codeKinds, createOnlineDesk } from './onlinePromotion.js';

  const props = defineProps({ initial: { type: String, default: '' } });
  const emit = defineEmits(['change']);
  const zoom = ref(false);
  const state = reactive({ status: 'loading', type: '' });
  const desk = createOnlineDesk(state, serverRequest, hasSession);

  function refresh() {
    zoom.value = false;
    desk.refresh(state.type || props.initial);
  }
  function choose(type) {
    if (state.type === type) return;
    zoom.value = false;
    emit('change', type);
    desk.select(type);
  }
  function imageFailed(event) {
    const kind = event.currentTarget?.dataset?.kind;
    if (state.status !== 'ready' || (kind && kind !== state.type)) return;
    zoom.value = false;
    state.code = null;
    state.status = 'error';
    state.message = '推广码图片加载失败，请重新加载';
  }

  onMounted(refresh);
  onBeforeUnmount(desk.dispose);
</script>

<style scoped lang="scss">
  $account-page-selectors: false;
  @import '../account.scss';
</style>
<style scoped>
  .promo-desk {
    position: relative;
    padding: 0 26rpx calc(40rpx + env(safe-area-inset-bottom));
    background: #f2f7f4;
  }
  .scenery {
    position: absolute;
    left: 0;
    top: 0;
    width: 100%;
    height: 360rpx;
    mask-image: linear-gradient(#000 52%, transparent 90%);
  }
  .mast {
    position: relative;
    padding: 39rpx 18rpx 0;
    height: 200rpx;
    box-sizing: border-box;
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
    font-weight: 500;
    letter-spacing: 0;
    padding: 4rpx 13rpx;
    background: rgba(255, 255, 255, 0.72);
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
  .ticket {
    position: relative;
    overflow: hidden;
    padding: 0;
    border-radius: 32rpx;
    box-shadow: 0 12rpx 35rpx rgba(22, 84, 64, 0.085);
  }
  .kinds {
    display: flex;
    border-bottom: 1px solid #edf3ef;
    padding: 0 15rpx;
  }
  .kind {
    position: relative;
    display: flex;
    align-items: center;
    justify-content: center;
    gap: 5rpx;
    flex: 1;
    margin: 0;
    padding: 0;
    height: 99rpx;
    color: #667d77;
    background: #fff;
    font-size: 30rpx;
    border-radius: 0;
  }
  .kind::after {
    border: 0;
  }
  .kind.selected {
    font-weight: 750;
    color: #077a63;
  }
  .kind.selected::before {
    position: absolute;
    content: '';
    height: 7rpx;
    width: 53rpx;
    bottom: 0;
    border-radius: 8rpx;
    background: #0c9a7a;
  }
  .notice,
  .code-area {
    text-align: center;
    padding: 32rpx 30rpx;
  }
  .notice {
    padding: 72rpx 48rpx;
  }
  .notice .button {
    margin-top: 36rpx;
  }
  .code-frame {
    width: 346rpx;
    height: 346rpx;
    padding: 10rpx;
    margin: 0 auto 24rpx;
    border: 2rpx solid #b8dbd1;
    border-radius: 18rpx;
  }
  .qr {
    display: block;
    width: 100%;
    height: 100%;
  }
  .qr.large {
    height: 515rpx;
  }
  .usage {
    font-size: 26rpx;
    color: #526c66;
    line-height: 42rpx;
  }
  .number {
    word-break: break-all;
  }
  .actions {
    padding-top: 28rpx;
    border-top: 2rpx dashed #d1e3df;
  }
  .channel {
    position: relative;
  }
</style>
