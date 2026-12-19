<template>
  <s-layout title="配送路线" :on-share-app-message="false">
    <view class="work journey-page">
      <WorkState v-if="!me" :error="error" @retry="refresh" />
      <template v-else>
        <Identity :me="me" :local="local" job="rider" @change="refresh" />
        <view v-if="ordered.length" class="journey-hero">
          <view class="overview-map" @tap="previewStop = ordered[0]">
            <RouteSketch :trip="firstTrip" />
          </view>
          <view class="spread overview-summary">
            <view class="grow">
              <text class="overview-title">首站 · {{ ordered[0].community || '收货地点' }}</text>
              <text class="overview-count"
                >在途 {{ ordered.length }}{{ more ? '+' : '' }} 单 · {{ more ? '已加载 ' : '共 '
                }}{{ total }} 件商品{{ paused ? ' · ' + paused + ' 单异常' : '' }}</text
              >
            </view>
            <button class="btn sm start-first" @tap="previewStop = ordered[0]">
              <uni-icons type="navigate-filled" color="white" size="16" />模拟导航
            </button>
          </view>
        </view>
        <WorkHero
          v-else
          rider
          compact
          :eyebrow="local ? '模拟数据 · 送达顺序' : '送达顺序'"
          title="暂无在途订单"
          caption="接单后可在这里安排路线"
        />
        <view v-if="!ordered.length" class="block empty">
          <uni-icons type="map" size="44" color="#198e7c" />
          <text class="strong gap">还没有需要配送的地址</text>
          <text class="sub">仅显示自己已接取、尚未送达的订单。</text>
          <button class="btn soft gap" @tap="goPool">前往接单大厅</button>
        </view>
        <template v-else>
          <view class="spread route-tools">
            <view class="route-heading"
              ><text class="strong">送达清单</text>
              <text class="muted" v-if="ordered.length > 1">可调整顺序</text></view
            >
            <view class="line"
              ><text v-if="ordered.length > 1" @tap="reset" class="link">恢复默认</text
              ><text class="link" @tap="refresh">刷新</text></view
            >
          </view>
          <view v-for="(stop, index) in ordered" :key="stop.id" class="route-stop">
            <view class="marker"
              ><text :class="['ordinal', { first: index === 0 }]">{{ index + 1 }}</text></view
            >
            <view class="block stop-card">
              <view class="spread"
                ><text class="main-stop grow">{{ stop.community }}</text
                ><text :class="['badge', { amber: stop.exception_note }]">{{
                  stop.exception_note ? '异常暂停' : deliveryLabels[stop.phase]
                }}</text></view
              >
              <text selectable class="sub">{{ stop.address.detail }}</text>
              <text class="muted"
                >#{{ stop.number.slice(-9) }} · {{ stop.units }} 件{{
                  stop.address.name ? ' · ' + stop.address.name : ''
                }}</text
              >
              <text v-if="stop.exception_note" class="notice">{{ stop.exception_note }}</text>
              <StopActions :row="stop" @preview="previewStop = stop" />
              <view class="spread decision">
                <view v-if="ordered.length > 1" class="sorters">
                  <button
                    class="sort"
                    aria-label="上移一站"
                    :disabled="!index"
                    @tap="move(index, index - 1)"
                    ><uni-icons type="arrow-up" color="#006e5f" size="20"
                  /></button>
                  <button
                    class="sort"
                    aria-label="下移一站"
                    :disabled="index === ordered.length - 1"
                    @tap="move(index, index + 1)"
                    ><uni-icons type="arrow-down" color="#006e5f" size="20"
                  /></button>
                </view>
                <button class="btn sm grow" @tap="handle(stop)">{{ currentStep(stop) }}　›</button>
              </view>
            </view>
          </view>
          <button v-if="more" :disabled="busy" class="btn plain" @tap="load">加载更多站点</button>
        </template>
        <WorkNav v-if="!previewStop" :me="me" current="route" :busy="busy" />
        <RidePreview
          v-if="previewStop"
          :key="previewStop.id"
          :row="previewStop"
          @close="previewStop = null"
        />
      </template>
    </view>
  </s-layout>
</template>
<script setup>
  import { ref, computed } from 'vue';
  import { deliveryLabels } from './model.js';
  import { useWork, listTasks, openPage, root, path, toast, configured, preview } from './work.js';
  import { moveStop, stopOrder, currentStep } from './stops.js';
  import WorkNav from './WorkNav.vue';
  import RouteSketch from '../liyun-shared/RouteSketch.vue';
  import { makeTrip } from '../liyun-shared/trip.js';
  import WorkState from './WorkState.vue';
  import WorkHero from './WorkHero.vue';
  import StopActions from './StopActions.vue';
  import RidePreview from './RidePreview.vue';
  import { useRidePreview } from './useRidePreview.js';
  import Identity from './Identity.vue';
  const previewStop = useRidePreview();
  const rows = ref([]),
    ids = ref([]),
    more = ref(false);
  let key = '',
    page = 1;
  const ordered = computed(() => stopOrder(rows.value, ids.value));
  const firstTrip = computed(() => makeTrip(ordered.value[0]?.community || ordered.value[0]?.id));
  const total = computed(() => ordered.value.reduce((n, row) => n + row.units, 0));
  const paused = computed(() => ordered.value.filter((row) => !!row.exception_note).length);
  const { me, local, busy, error, run, refresh } = useWork('route', async (person) => {
    previewStop.value = null;
    const list = await listTasks(person, 'mine');
    key = 'liyun.route.v1:' + (preview() ? 'mock' : configured || 'web') + ':' + person.id;
    const saved = uni.getStorageSync(key);
    ids.value = Array.isArray(saved) ? saved : [];
    rows.value = list;
    page = 1;
    more.value = list.length === 30;
    if (!list.length) uni.removeStorageSync(key);
  });
  function load() {
    run(async (person) => {
      const items = await listTasks(person, 'mine', page + 1);
      page++;
      more.value = items.length === 30;
      rows.value.push(...items.filter((item) => !rows.value.some((row) => row.id === item.id)));
    });
  }
  function move(i, to) {
    if (busy.value) return;
    ids.value = moveStop(ordered.value, i, to);
    try {
      uni.setStorageSync(key, ids.value);
    } catch {
      toast('暂时无法保存，顺序仅本次有效');
    }
  }
  function reset() {
    ids.value = [];
    uni.removeStorageSync(key);
  }
  function handle(row) {
    openPage(root + 'delivery?tab=mine&focus=' + path(row.id));
  }
  function goPool() {
    openPage(root + 'delivery?tab=pool', true);
  }
</script>
<style lang="scss">
  @import './work.scss';
</style>
<style scoped>
  .journey-hero {
    margin-bottom: 18rpx;
    overflow: hidden;
    border-radius: 32rpx;
    background: #fff;
    box-shadow: 0 6rpx 22rpx -8rpx #084e4224;
  }
  .overview-summary {
    padding: 17rpx 23rpx;
    gap: 16rpx;
  }
  .overview-title,
  .overview-count {
    display: block;
    overflow: hidden;
    text-overflow: ellipsis;
    white-space: nowrap;
  }
  .overview-title {
    font-size: 30rpx;
    font-weight: 700;
    color: #153e3a;
  }
  .overview-count {
    margin-top: 5rpx;
    font-size: 24rpx;
    color: #58716b;
  }
  .journey-hero .start-first {
    display: flex;
    align-items: center;
    gap: 7rpx;
    flex-shrink: 0;
    min-height: 76rpx;
    padding: 10rpx 22rpx;
    color: white;
    background: #067b65;
    font-size: 26rpx;
    border-radius: 40rpx;
    font-weight: 650;
    margin: 0;
    line-height: 1.4;
  }
  .route-tools {
    margin: 0 5rpx 16rpx;
  }
  .route-heading {
    display: flex;
    align-items: center;
    gap: 13rpx;
  }
  .route-heading .muted {
    font-size: 22rpx;
  }
  .route-stop {
    display: flex;
    gap: 14rpx;
    position: relative;
  }
  .marker {
    position: relative;
    width: 50rpx;
    padding-top: 29rpx;
    flex-shrink: 0;
  }
  .marker:after {
    content: '';
    left: 24rpx;
    width: 2rpx;
    top: 73rpx;
    bottom: -30rpx;
    position: absolute;
    border-left: 3rpx dashed #bdd5ce;
  }
  .route-stop:last-of-type .marker:after {
    display: none;
  }
  .ordinal {
    display: flex;
    align-items: center;
    justify-content: center;
    position: relative;
    background: #d6f3e9;
    color: #086b5d;
    font-weight: 700;
    font-size: 26rpx;
    height: 50rpx;
    border-radius: 100%;
    z-index: 1;
  }
  .ordinal.first {
    background: #097864;
    color: white;
  }
  .journey-page .stop-card {
    flex: 1;
    min-width: 0;
    padding: 22rpx;
  }
  .main-stop {
    font-size: 32rpx;
    font-weight: 700;
    color: #0f3c37;
  }
  .sorters,
  .decision {
    display: flex;
    gap: 10rpx;
  }
  .decision {
    margin-top: 16rpx;
  }
  .sort {
    background: #f0f6f3;
    border: 0;
    border-radius: 16rpx;
    padding: 0;
    width: 77rpx;
    height: 72rpx;
    display: flex;
    align-items: center;
    justify-content: center;
  }
  .sort[disabled] {
    opacity: 0.35;
  }
  .sort:after {
    border: 0;
  }
</style>
