<template>
  <view class="paper-ticket">
    <image
      v-if="file"
      class="paper-ticket-preview"
      :src="file"
      mode="widthFix"
      show-menu-by-longpress
      aria-label="纸质水票正反面"
      @tap="zoom"
    />
    <view v-else class="paper-ticket-pending">{{ failed ? '票面生成失败，请关闭后重试' : '正在生成纸票票面' }}</view>
    <l-painter
      v-if="!file && !failed"
      hidden
      :board="board"
      :pixel-ratio="1"
      is-canvas-to-temp-file-path
      path-type="url"
      @success="file = $event"
      @fail="failed = true"
      @faill="failed = true"
    />
    <button
      v-if="ticket.status === 'issued'"
      class="paper-ticket-save" :class="{ 'is-pending': !file }"
      :disabled="!file"
      @tap="save"
    >保存正反面票样</button>
  </view>
</template>

<script setup>
import { computed, onBeforeUnmount, ref } from 'vue';
import { waterActors, waterProducts } from '@/mock/water.js';
import { createPaperTicketArtwork } from './paperTicketArtwork.js';

const props = defineProps({
  ticket: { type: Object, required: true },
  store: { type: String, required: true },
  status: { type: String, required: true },
});

const file = ref('');
const failed = ref(false);
const board = computed(() => createPaperTicketArtwork({
  ticket: props.ticket,
  store: props.store,
  status: props.status,
  product: waterProducts.find((product) => product.id === props.ticket.productId) || { name: '指定桶装水', volume: '' },
  verifier: waterActors.find((actor) => actor.id === props.ticket.redeemedBy),
  redeemedOn: props.ticket.redeemedAt ? new Date(props.ticket.redeemedAt).toLocaleDateString('zh-CN') : '',
}));

// #ifdef H5
onBeforeUnmount(() => {
  if (file.value.startsWith('blob:')) URL.revokeObjectURL(file.value);
});
// #endif

function zoom() {
  uni.previewImage({ urls: [file.value] });
}

function save() {
  if (!file.value || props.ticket.status !== 'issued') return;

  // #ifdef H5
  const link = document.createElement('a');
  link.href = file.value;
  link.download = props.ticket.serial + '-双联水票.png';
  document.body.appendChild(link);
  link.click();
  link.remove();
  // #endif

  // #ifndef H5
  uni.saveImageToPhotosAlbum({
    filePath: file.value,
    success: () => uni.showToast({ title: '票样已保存', icon: 'success' }),
    fail: () => uni.showToast({ title: '保存失败，请检查相册权限', icon: 'none' }),
  });
  // #endif
}
</script>

<style scoped lang="scss">
.paper-ticket-preview,
.paper-ticket-pending {
  display: block;
  width: 100%;
  margin: 16rpx 0;
}

.paper-ticket-pending {
  min-height: 140rpx;
  line-height: 140rpx;
  background: #eaf5f9;
  color: #1c5a77;
  text-align: center;
}

.paper-ticket-save {
  width: 100%;
  min-height: 70rpx;
  margin: 14rpx 0;
  border-radius: 14rpx;
  background: #086c61;
  color: #fff;
  font-size: 26rpx;
}

.paper-ticket-save.is-pending {
  background: #eaf5f9;
  color: #557b8b;
}

.paper-ticket-save::after {
  border: 0;
}
</style>
