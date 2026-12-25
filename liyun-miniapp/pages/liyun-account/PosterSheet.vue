<template>
  <AccountSheet :open="open" :title="kind.label + '分享海报'" @close="$emit('close')">
    <view class="poster-layout">
      <image
        v-if="file"
        class="poster-preview"
        :src="file"
        mode="aspectFit"
        :show-menu-by-longpress="true"
      />
      <view v-else class="poster-pending" @tap="failed = false"
        ><text>{{ failed ? '生成失败，点击重试' : '正在生成海报' }}</text></view
      >
      <l-painter
        v-if="open && !file && !failed"
        hidden
        :pixel-ratio="3"
        :board="board"
        isCanvasToTempFilePath
        pathType="url"
        @success="file = $event"
        @fail="failed = true"
      />
      <button class="poster-save" :class="{ 'is-pending': !file }" :disabled="!file" @tap="save">保存海报图片</button>
    </view>
  </AccountSheet>
</template>

<script setup>
  import { dragon } from '../brand.js';
  import { computed, ref, watch } from 'vue';
  import AccountSheet from './AccountSheet.vue';
  import { saveImage } from './saveImage.js';
  import { CODE_TYPES, makeCode } from '../../mock/promotion.js';

  const props = defineProps({
    open: Boolean,
    code: String,
    type: { type: String, default: 'customer' },
    heading: { type: String, default: '分享澧沄好物' },
  });
  defineEmits(['close']);
  const kind = computed(() => CODE_TYPES.find((item) => item.id === props.type) || CODE_TYPES[0]);
  const file = ref('');
  const failed = ref(false);
  watch(
    () => props.open,
    () => {
      file.value = '';
      failed.value = false;
    },
  );

  function text(value, top, left, size, color, bold = false) {
    return {
      type: 'text',
      text: value,
      css: {
        position: 'fixed',
        top,
        left,
        fontSize: size,
        color,
        fontWeight: bold ? 'bold' : 'normal',
      },
    };
  }
  function block(top, left, width, height, color, radius = 0) {
    return {
      type: 'view',
      css: { position: 'fixed', top, left, width, height, background: color, borderRadius: radius },
    };
  }
  const board = computed(() => ({
    css: { width: '300px', height: '390px', background: '#eff7f2' },
    views: [
      {
        type: 'image',
        src: '/static/liyun/reference-account/promote-hills.jpg',
        css: { position: 'fixed', top: 0, left: 0, width: 300, height: 144 },
      },
      text('澧 沄 臻 品', 19, 18, 13, '#125d51', true),
      text('张家界 · 山泉与山珍', 43, 18, 11, '#2a6557'),
      {
        type: 'image',
        src: dragon,
        css: { position: 'fixed', top: 6, left: 211, width: 62, height: 93 },
      },
      block(100, 14, 272, 264, '#ffffff', 14),
      text(kind.value.headline, 119, 32, 22, '#113e36', true),
      text(props.heading, 153, 32, 13, '#397969'),
      block(189, 32, 236, 1, '#e1ede8'),
      text(kind.value.label, 222, 32, 19, '#124f46', true),
      text(kind.value.id === 'company' ? '澧沄臻品商城' : props.code, 253, 32, 13, '#35675e', true),
      text(
        { customer: '扫码绑定客户', referral: '扫码加入团队', company: '扫码进入商城' }[
          kind.value.id
        ],
        292,
        32,
        12,
        '#516d69',
      ),
      {
        type: 'qrcode',
        text: makeCode(kind.value.id, props.code),
        css: {
          width: 110,
          height: 110,
          left: 156,
          top: 212,
          position: 'fixed',
          background: '#ffffff',
        },
      },
      text('模拟数据  ·  仅供预览', 369, 95, 11, '#527369'),
    ],
  }));
  function save() {
    saveImage(file.value, 'liyun-' + kind.value.id + '-poster');
  }
</script>

<style scoped>
  .poster-layout {
    display: flex;
    flex-direction: column;
    align-items: center;
    padding: 8rpx 0 16rpx;
  }
  .poster-preview,
  .poster-pending {
    width: 478rpx;
    height: 622rpx;
    max-width: 100%;
    max-height: 50vh;
    border-radius: 23rpx;
  }
  .poster-pending {
    display: flex;
    align-items: center;
    justify-content: center;
    color: #466661;
    background: #eaf5f0;
    font-size: 27rpx;
  }
  .poster-save {
    display: flex;
    align-items: center;
    justify-content: center;
    min-height: 76rpx;
    padding: 0 31rpx;
    border-radius: 999rpx;
    margin-top: 22rpx;
    background: #23706b;
    color: #fff;
    font-size: 27rpx;
  }
  .poster-save.is-pending {
    background: #eaf5f0;
    color: #466661;
  }
  .poster-save::after {
    border: 0;
  }
</style>
