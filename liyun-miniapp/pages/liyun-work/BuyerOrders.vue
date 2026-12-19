<template>
  <view class="work order-list">
    <view class="spread"
      ><text class="muted">仅显示当前账号提交的订单</text
      ><text class="link" @tap="$emit('refresh')">刷新订单</text></view
    >
    <view class="block empty gap" v-if="!orders.length"><text class="strong">暂无订单</text></view>
    <view class="block gap" v-for="row in orders" :key="row.id">
      <view class="spread">
        <text class="mono">#{{ row.number.slice(-9) }}</text
        ><text class="badge">{{ stateText(row) }}</text>
      </view>
      <text class="mini">{{ dateText(row.created_at * 1000, true) }} · {{ kinds[row.kind] }}</text>
      <view class="pair" v-for="item in row.items" :key="item.product_id"
        ><view class="grow"
          ><text>{{ item.name }}</text>
          <text class="mini">{{ money(item.price_cents) }} × {{ item.quantity }}</text></view
        ><text class="work-value">{{ money(item.price_cents * item.quantity) }}</text>
      </view>
      <view v-if="row.tracking_no" class="sub"
        ><text selectable>{{ row.carrier_code }} · {{ row.tracking_no }}</text></view
      >
      <text v-if="row.status === 'completed' && row.received_at" class="sub"
        >已确认收货 · {{ dateText(row.received_at * 1000, true) }}</text
      >
      <text v-else-if="row.logistics_events?.length" class="sub">{{
        row.logistics_events[row.logistics_events.length - 1].note
      }}</text>
      <view class="spread gap"
        ><text class="muted">{{ row.payment_method_name || '订单金额' }}</text
        ><text class="cost">{{ money(row.total_cents) }}</text></view
      >
      <view v-if="row.status === 'pending_payment'" class="dock">
        <button :disabled="busy" :class="{ 'is-busy': busy }" class="btn plain" @tap="act(row, 'cancel')">取消订单</button>
        <button :disabled="busy" :class="{ 'is-busy': busy }" class="btn" @tap="act(row, 'pay')">去付款</button>
      </view>
      <button
        v-else-if="canReceive(row)"
        :disabled="busy" :class="{ 'is-busy': busy }"
        class="btn gap"
        @tap="act(row, 'receive')"
        >确认收货</button
      >
      <button
        v-else-if="row.kind === 'ticket' && row.status === 'paid'"
        class="btn soft gap"
        @tap="act(row, 'ticket')"
        >查看水票</button
      >
      <button
        v-else-if="row.status === 'completed' && !row.review && row.kind !== 'ticket'"
        class="btn soft gap"
        @tap="act(row, 'review')"
        >评价订单</button
      >
      <text v-else-if="row.review" class="sub">已评价 · {{ row.review.rating }} 星</text>
      <button v-if="row.kind !== 'ticket' && ['shipped','delivered','completed'].includes(row.status)
        && (row.tracking_no || row.carrier_code === 'community' || ['water','gift'].includes(row.kind))"
        class="btn plain gap" :disabled="busy" :class="{ 'is-busy': busy }" @tap="act(row, 'tracking')">查看物流</button>
      <view v-if="!preview() && (row.refund || canRefund(row))" class="spread gap">
        <text class="muted">{{ row.refund ? (refundState[row.refund.status] || '售后处理中') : '售后服务' }}</text>
        <button class="btn soft sm" :disabled="busy" @tap="act(row, 'refund')">
          {{ row.refund ? '售后进度' : '申请退款' }}
        </button>
      </view>
      <ReceiptDetails
        v-if="
          (row.status === 'delivered' || row.status === 'completed') &&
          (row.carrier_code === 'community' || row.kind === 'water' || row.kind === 'gift')
        "
        :row="row" :local="preview()"
      />
    </view>
    <button v-if="more" class="btn plain" :disabled="busy" :class="{ 'is-busy': busy }" @tap="$emit('more')">更多订单</button>
  </view>
</template>
<script setup>
  import { preview } from './work.js';
  import { dateText, money } from './model.js';
  import { stateText, canReceive } from './shopping.js';
  import ReceiptDetails from './ReceiptDetails.vue';
  import { canRefund, refundState } from './refunds.js';
  defineProps({ orders: Array, more: Boolean, busy: Boolean });
  const emit = defineEmits(['act', 'more', 'refresh']);
  const act = (row, action) => emit('act', row, action);
  const kinds = { water: '社区订水', ticket: '电子水票', goods: '土特产', gift: '赠水' };
</script>
<style scoped lang="scss">
  $work-component: true;
  @import './work.scss';
  .work.order-list {
    min-height: 0;
    padding: 0;
    background: transparent;
  }
</style>
