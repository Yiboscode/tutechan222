<template>
  <view class="ride-overlay" @tap.stop>
    <view class="ride-dim" @tap="close" @touchmove.stop.prevent></view>
    <view class="ride-dialog" role="dialog" aria-modal="true" aria-label="模拟导航">
      <view class="ride-top">
        <text class="ride-title">模拟导航</text>
        <button class="ride-close" aria-label="关闭模拟导航" @tap="close">
          <uni-icons type="closeempty" size="22" color="#345850" />
        </button>
      </view>
      <view class="ride-art">
        <RouteSketch :trip="trip" :position="elapsed > 0 ? position : null" />
        <view class="ride-meter"><view class="ride-progress" :style="{ width: position.percent + '%' }"></view></view>
      </view>
      <view class="ride-state">
        <view class="ride-direction">
          <view :class="['direction-symbol', position.direction, { arrived: position.arrived }]">
            <uni-icons
              :type="position.arrived ? 'checkmarkempty' : 'arrow-up'"
              size="21"
              color="white"
            />
          </view>
          <text class="ride-instruction">{{ instruction }}</text>
        </view>
        <text class="ride-estimate">{{
          position.arrived ? '模拟结束' : remaining + ' · ' + position.minutes + ' 分钟'
        }}</text>
      </view>
      <view class="ride-places">
        <view class="ride-point">
          <text class="ride-letter">起</text>
          <text class="ride-name">{{ row.store || '配送站' }}</text>
        </view>
        <view class="ride-point">
          <text class="ride-letter finish">终</text>
          <view class="ride-name">
            <text>{{ row.community || '收货地点' }}</text>
            <text v-if="row.address?.detail" class="ride-address">{{ row.address.detail }}</text>
          </view>
        </view>
      </view>
      <text class="ride-note">路线和里程为模拟数据，不使用定位，不会自动签到。</text>
      <view class="ride-controls">
        <button class="ride-control ride-exit" @tap="close">返回任务</button>
        <button class="ride-control ride-play" @tap="toggle">{{ control }}</button>
      </view>
    </view>
  </view>
</template>
<script setup>
  import { computed, onUnmounted, ref } from 'vue';
  import { TRIP_MS, makeTrip, locationAt } from '../liyun-shared/trip.js';
  import RouteSketch from '../liyun-shared/RouteSketch.vue';

  const props = defineProps({ row: { type: Object, required: true } });
  const emit = defineEmits(['close']);
  const elapsed = ref(0);
  const running = ref(false);
  const trip = computed(() => makeTrip(props.row.community || props.row.id));
  const position = computed(() => locationAt(trip.value, elapsed.value));
  const instruction = computed(() => {
    if (position.value.arrived) return '模拟到达终点';
    if (!elapsed.value) return '准备出发';
    if (!running.value) return '模拟已暂停';
    return '沿' + position.value.street + '前行';
  });
  const remaining = computed(() => {
    const m = position.value.metres;
    return m >= 1000 ? (m / 1000).toFixed(1) + ' 公里' : m + ' 米';
  });
  const control = computed(() => {
    if (position.value.arrived) return '重新模拟';
    if (running.value) return '暂停模拟';
    return elapsed.value ? '继续模拟' : '开始模拟';
  });
  let timer = null;
  let started = 0;
  function stop() {
    if (timer !== null) clearInterval(timer);
    timer = null;
    running.value = false;
  }
  function tick() {
    elapsed.value = Math.min(TRIP_MS, Math.max(elapsed.value, Date.now() - started));
    if (position.value.arrived) stop();
  }
  function toggle() {
    if (running.value) {
      tick();
      stop();
      return;
    }
    if (position.value.arrived) elapsed.value = 0;
    started = Date.now() - elapsed.value;
    running.value = true;
    timer = setInterval(tick, 100);
  }
  function close() {
    stop();
    emit('close');
  }
  onUnmounted(stop);
</script>
<style scoped>
  .ride-overlay,
  .ride-dim {
    position: fixed;
    z-index: 1100;
    left: 0;
    right: 0;
    top: 0;
    bottom: 0;
  }
  .ride-overlay {
    display: flex;
    justify-content: center;
    align-items: flex-end;
    color: #153e3a;
    font-size: 28rpx;
    line-height: 1.45;
  }
  .ride-dim {
    background: rgba(5, 39, 34, 0.48);
  }
  .ride-dialog {
    z-index: 1101;
    position: relative;
    width: 100%;
    max-height: 92vh;
    overflow-y: auto;
    overscroll-behavior: contain;
    box-sizing: border-box;
    background: #fff;
    border-radius: 42rpx 42rpx 0 0;
    padding: 20rpx 28rpx calc(30rpx + env(safe-area-inset-bottom));
  }
  .ride-top,
  .ride-state,
  .ride-direction,
  .ride-controls,
  .ride-point {
    display: flex;
    align-items: center;
    gap: 14rpx;
  }
  .ride-top,
  .ride-state {
    justify-content: space-between;
  }
  .ride-title {
    font-weight: 700;
    font-size: 35rpx;
  }
  .ride-controls .ride-control,
  .ride-close {
    display: flex;
    align-items: center;
    justify-content: center;
    background: #eff6f3;
    color: #254c46;
    font-weight: 650;
    font-size: 29rpx;
    border-radius: 20rpx;
    line-height: 1.3;
    margin: 0;
    padding: 0;
    border: 0;
  }
  .ride-close {
    width: 70rpx;
    height: 70rpx;
    border-radius: 100%;
  }
  .ride-controls .ride-control:after,
  .ride-close:after {
    border: 0;
  }
  .ride-art {
    overflow: hidden;
    border-radius: 26rpx 26rpx 0 0;
    margin-top: 20rpx;
  }
  .ride-meter {
    height: 7rpx;
    background: #dbede6;
  }
  .ride-meter .ride-progress {
    height: 100%;
    background: #00967c;
    transition: width 0.1s linear;
  }
  .ride-state {
    padding: 22rpx;
    border-radius: 0 0 24rpx 24rpx;
    background: #eaf7f1;
    color: #086553;
  }
  .ride-instruction {
    font-size: 29rpx;
    font-weight: 700;
  }
  .ride-estimate {
    font-size: 25rpx;
    white-space: nowrap;
    font-weight: 600;
    font-variant-numeric: tabular-nums;
  }
  .direction-symbol {
    display: flex;
    align-items: center;
    justify-content: center;
    width: 54rpx;
    height: 54rpx;
    flex-shrink: 0;
    border-radius: 50%;
    background: #038e74;
  }
  .direction-symbol.east {
    transform: rotate(90deg);
  }
  .direction-symbol.south {
    transform: rotate(180deg);
  }
  .direction-symbol.arrived {
    transform: none;
  }
  .ride-places {
    margin: 30rpx 3rpx 22rpx;
  }
  .ride-point {
    align-items: flex-start;
    position: relative;
    line-height: 42rpx;
  }
  .ride-point + .ride-point {
    margin-top: 22rpx;
  }
  .ride-point:first-child:after {
    position: absolute;
    content: '';
    top: 40rpx;
    bottom: -24rpx;
    left: 18rpx;
    border-left: 2rpx dashed #c7dcd5;
  }
  .ride-letter {
    width: 36rpx;
    flex-shrink: 0;
    height: 36rpx;
    line-height: 36rpx;
    margin-top: 3rpx;
    border-radius: 100%;
    background: #0b816b;
    color: white;
    font-weight: 700;
    text-align: center;
    font-size: 21rpx;
  }
  .ride-letter.finish {
    background: #ef783e;
  }
  .ride-name {
    flex: 1;
    min-width: 0;
    overflow-wrap: anywhere;
    font-weight: 600;
  }
  .ride-address,
  .ride-note {
    display: block;
    font-weight: 400;
    color: #58736b;
    font-size: 25rpx;
  }
  .ride-note {
    font-size: 23rpx;
    line-height: 1.55;
  }
  .ride-controls {
    gap: 18rpx;
    margin-top: 24rpx;
  }
  .ride-controls .ride-control {
    min-height: 87rpx;
    flex: 1;
  }
  .ride-controls .ride-play {
    color: white;
    background: #047c68;
    flex: 1.55;
  }
  .ride-controls .ride-control:active {
    opacity: 0.78;
  }
</style>
