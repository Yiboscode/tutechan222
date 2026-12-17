<template>
  <view class="proof-details">
    <text class="receipt-link" @tap="show">{{
      loading ? '读取回单中…' : proof ? '收起签收回单' : '查看签收回单 ›'
    }}</text>
    <view class="receipt-card" v-if="proof">
      <text class="receipt-name">签收人或回单号 · {{ proof.receipt }}</text>
      <text class="receipt-sub" v-if="proof.signed_at">{{
        dateText(proof.signed_at * (local ? 1 : 1000), true)
      }}</text>
      <text class="receipt-sub" v-if="row.kind !== 'goods'"
        >回收空桶 {{ proof.returned_buckets }} 个</text
      >
      <MaterialImages v-if="files.length" :title="label" :ids="files" />
    </view>
  </view>
</template>
<script setup>
  import { computed, ref } from 'vue';
  import MaterialImages from './MaterialImages.vue';
  import { request, path, toast } from './work.js';
  import { dateText } from './model.js';
  const props = defineProps({ row: { type: Object, required: true }, local: Boolean });
  const proof = ref(null),
    loading = ref(false);
  const files = computed(() => [proof.value?.photo_id, proof.value?.signature_id].filter(Boolean));
  const label = computed(() =>
    files.value.length === 2 ? '现场照片与签名' : proof.value?.photo_id ? '现场照片' : '手写签名',
  );
  async function show() {
    if (loading.value) return;
    if (proof.value) {
      proof.value = null;
      return;
    }
    loading.value = true;
    try {
      const row = props.local
        ? props.row
        : await request('/work/deliveries/' + path(props.row.id) + '/receipt');
      if (!row.receipt) throw new Error('此订单暂无签收回单');
      proof.value = row;
    } catch (error) {
      toast(error.message);
    } finally {
      loading.value = false;
    }
  }
</script>
<style scoped>
  .receipt-link {
    display: inline-block;
    padding: 18rpx 0 6rpx;
    color: #08786d;
    font-weight: 600;
    font-size: 26rpx;
  }
  .receipt-card {
    margin-top: 12rpx;
    padding: 22rpx;
    background: #f1f7f4;
    border-radius: 19rpx;
  }
  .receipt-name,
  .receipt-sub {
    display: block;
    word-break: break-all;
    color: #133f38;
    font-size: 26rpx;
  }
  .receipt-sub {
    margin-top: 8rpx;
    font-size: 24rpx;
    color: #537069;
  }
</style>
