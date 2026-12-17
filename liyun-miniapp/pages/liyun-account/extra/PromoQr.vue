<template>
  <view class="qr-output">
    <image
      v-if="file"
      class="qr-image"
      :src="file"
      mode="aspectFit"
      :show-menu-by-longpress="true"
      :aria-label="label + '，点击放大'"
      @tap="$emit('zoom')"
      @error="onError"
    />
    <view v-else-if="failed" class="qr-loading" role="button" @tap="failed = false">
      <uni-icons type="refresh" size="25" color="#267262" />
      <text>点此重新生成</text>
    </view>
    <view v-else class="qr-loading">
      <text>正在生成{{ label }}</text>
      <l-painter
        hidden
        :board="board"
        :pixel-ratio="2"
        isCanvasToTempFilePath
        pathType="url"
        @success="finish"
        @fail="failed = true"
      />
    </view>
  </view>
</template>

<script setup>
  import { ref } from 'vue';
  const props = defineProps({ payload: String, label: String });
  const emit = defineEmits(['ready', 'zoom']);
  const file = ref('');
  const failed = ref(false);
  // The parent keys this component by payload. Keep a quiet zone on the exported PNG too.
  const board = {
    css: { width: '396px', height: '396px', background: '#fff' },
    views: [
      {
        type: 'qrcode',
        text: props.payload,
        css: { position: 'fixed', left: 48, top: 48, width: 300, height: 300, background: '#fff' },
      },
    ],
  };
  function onError() {
    failed.value = true;
    finish('');
  }
  function finish(value) {
    file.value = value;
    emit('ready', { payload: props.payload, file: value });
  }
</script>

<style scoped>
  .qr-output,
  .qr-image,
  .qr-loading {
    width: 100%;
    height: 100%;
    display: block;
  }
  .qr-loading {
    display: flex;
    flex-direction: column;
    align-items: center;
    justify-content: center;
    font-size: 26rpx;
    color: #52716c;
  }
</style>
