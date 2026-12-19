<template>
  <ShopSheet title="物流进度" :busy="false" @close="$emit('close')">
    <view class="summary">
      <view class="spread"><text class="strong">{{ carrier }}</text>
        <text class="badge">{{ channel }}</text></view>
      <text v-if="row.tracking_no" class="waybill" selectable>{{ row.tracking_no }}</text>
      <text v-if="result?.cached" class="mini">最近查询于 {{ dateText(result.queried_at * 1000, true) }} · 已缓存</text>
    </view>
    <view v-if="loading" class="muted notice">正在查询物流进度…</view>
    <view v-else-if="error" class="notice">
      <text>{{ error }}</text>
      <button class="btn soft gap" @tap="load">重新查询</button>
    </view>
    <template v-else>
      <text v-if="result?.simulated || preview()" class="mini">模拟数据，仅展示订单履约进度</text>
      <view v-if="!events.length" class="notice muted">暂无新的物流记录</view>
      <view v-for="(event, index) in events" :key="index" class="node" :class="{latest: index === 0}">
        <text class="when">{{ event.when }}</text>
        <text class="message">{{ event.label }}</text>
      </view>
    </template>
  </ShopSheet>
</template>
<script setup>
  import { computed, ref, onMounted, onUnmounted } from 'vue';
  import { preview, request, path } from './work.js';
  import { dateText } from './model.js';
  import ShopSheet from '../liyun-shared/ShopSheet.vue';

  const props = defineProps({ row: { type: Object, required: true } });
  defineEmits(['close']);
  const carriers = { shunfeng: '顺丰速运', sf: '顺丰速运', ems: '邮政 EMS', zhongtong: '中通快递',
    shentong: '申通快递', yuantong: '圆通速递', yunda: '韵达快递', community: '社区配送' };
  const carrier = computed(() => carriers[props.row.carrier_code] || props.row.carrier_code || '订单配送');
  const result = ref(null), error = ref(''), loading = ref(true);
  const channel = computed(() => {
    if (preview() || result.value?.simulated) return '模拟物流';
    if (result.value?.source === 'kuaidi100') return '快递100';
    return result.value?.source === 'community_delivery' ? '配送记录' : '履约进度';
  });
  const events = computed(() => {
    const items = [...(result.value?.events || [])];
    if (result.value?.source !== 'kuaidi100') items.sort((a, b) => b.created_at - a.created_at);
    return items.map(item => ({
      when: item.ftime || item.time || (item.created_at ? dateText(item.created_at * 1000, true) : ''),
      label: item.context || item.note || item.status || '配送进度已更新',
    }));
  });
  let closed = false;
  async function load() {
    if (closed) return;
    error.value = '';
    loading.value = true;
    try {
      const data = await request('/orders/' + path(props.row.id) + '/tracking');
      if (!closed) result.value = data;
    } catch (e) {
      if (!closed) error.value = e.message || '查询失败，请稍后重试';
    } finally {
      if (!closed) loading.value = false;
    }
  }
  onMounted(load);
  onUnmounted(() => { closed = true; });
</script>
<style scoped lang="scss">
  $work-component: true;
  @import './work.scss';
  .summary { margin: 24rpx 0; padding: 24rpx; background: #eef9f6; border-radius: 18rpx; }
  .waybill { display:block; font-size: 30rpx; margin-top: 10rpx; word-break: break-all; }
  .notice { padding: 36rpx 12rpx; text-align: center; }
  .node { margin-left: 10rpx; padding: 28rpx 8rpx 0 30rpx; position: relative; color: #576d69; }
  .node:not(:last-child)::before { content:''; position:absolute; width:2rpx; top:46rpx; bottom:-42rpx; left:0; background:#cae3dd; }
  .node::after { content:''; position:absolute; width:14rpx; height:14rpx; left:-6rpx; top:38rpx; border-radius:50%; background:#a0bdb8; }
  .latest { color:#00695a; font-weight:600; }
  .latest::after { background:#008875; box-shadow:0 0 0 6rpx #d4f2ed; }
  .when, .message { display:block; line-height:1.6; overflow-wrap:anywhere; }
  .when { font-size:24rpx; }
  .message { font-size:28rpx; }
</style>
