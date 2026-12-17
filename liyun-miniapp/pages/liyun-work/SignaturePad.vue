<template>
  <view class="signature">
    <view class="sign-controls">
      <text class="sign-label">手写签收</text>
      <view class="sign-actions">
        <text v-if="open" class="sign-action" @tap="clear">重写</text>
        <text class="sign-action" @tap="toggle">{{ open ? '取消签名' : '请收货人签名 ›' }}</text>
      </view>
    </view>
    <view class="sign-board" v-if="open">
      <text class="guide" v-if="!written">请在此处签名</text>
      <canvas
        canvas-id="receiptPad"
        id="receiptPad"
        class="receipt-pad"
        :disable-scroll="true"
        @touchstart.stop.prevent="start"
        @touchmove.stop.prevent="move"
        @touchend="end"
        @touchcancel="end"
        @mousedown="mouseStart"
        @mousemove="mouseMove"
        @mouseup="end"
        @mouseleave="end"
      />
    </view>
    <text v-if="open" class="sign-note"
      >签名将随本次配送回单保存。请收货人核对信息后本人签写。</text
    >
  </view>
</template>
<script setup>
  import { ref, getCurrentInstance, nextTick } from 'vue';
  import { toast } from './work.js';
  import { submitPictures } from './materials.js';

  const props = defineProps({ disabled: Boolean });
  const self = getCurrentInstance().proxy;
  const open = ref(false),
    written = ref(false);
  let context,
    rect,
    last,
    length = 0,
    generation = 0,
    cached;
  function clear() {
    if (props.disabled) return;
    last = null;
    length = 0;
    written.value = false;
    cached = null;
    if (context && rect) {
      context.clearRect(0, 0, rect.width, rect.height);
      context.draw(false);
    }
  }
  async function toggle() {
    if (props.disabled) return;
    clear();
    open.value = !open.value;
    context = null;
    const current = ++generation;
    if (!open.value) return;
    await nextTick();
    uni
      .createSelectorQuery()
      .in(self)
      .select('#receiptPad')
      .boundingClientRect((box) => {
        if (current !== generation) return;
        if (!box?.width) {
          open.value = false;
          return toast('未能打开签名板，请重试');
        }
        rect = box;
        context = uni.createCanvasContext('receiptPad', self);
      })
      .exec();
  }
  function point(e) {
    if (!context || props.disabled) return;
    const t = e.touches?.[0] || e;
    let x = t.x,
      y = t.y;
    // #ifdef H5
    // UniApp may wrap currentTarget. The receipt sheet can scroll after the
    // pad opens, so read the visible canvas bounds from this component.
    const surface = self.$el?.querySelector?.('#receiptPad');
    rect = surface?.getBoundingClientRect?.() || e.currentTarget?.getBoundingClientRect?.() || rect;
    x = t.clientX - rect.left;
    y = t.clientY - rect.top;
    // #endif
    if (!Number.isFinite(x) || !Number.isFinite(y)) return;
    return { x: Math.max(0, Math.min(rect.width, x)), y: Math.max(0, Math.min(rect.height, y)) };
  }
  function start(e) {
    last = point(e);
  }
  function end() {
    last = null;
  }
  function move(e) {
    if (!last) return;
    const here = point(e);
    if (!here) return;
    const distance = Math.hypot(here.x - last.x, here.y - last.y);
    if (distance < 0.4) return;
    length += distance;
    context.setStrokeStyle('#143f38');
    context.setLineWidth(2.6);
    context.setLineCap('round');
    context.beginPath();
    context.moveTo(last.x, last.y);
    context.lineTo(here.x, here.y);
    context.stroke();
    context.draw(true);
    last = here;
    written.value = true;
    cached = null;
  }
  function mouseStart(e) {
    // #ifdef H5
    if (e.button === 0) start(e);
    // #endif
  }
  function mouseMove(e) {
    // #ifdef H5
    if (e.buttons === 1) move(e);
    // #endif
  }
  async function save() {
    if (!open.value) return;
    if (length < 12 || !context) throw new Error('请完成手写签名，或点取消签名');
    if (!cached) {
      const src = await new Promise((resolve, reject) => {
        uni.canvasToTempFilePath(
          {
            canvasId: 'receiptPad',
            fileType: 'png',
            success: (res) => resolve(res.tempFilePath),
            fail: () => reject(new Error('签名未能保存，请重写后再试')),
          },
          self,
        );
      });
      cached = { src };
    }
    const [id] = await submitPictures([cached], 'work_signature');
    return id;
  }
  defineExpose({ save });
</script>
<style scoped>
  .signature {
    margin-top: 20rpx;
  }
  .sign-controls,
  .sign-actions {
    display: flex;
    align-items: center;
    justify-content: space-between;
    gap: 25rpx;
  }
  .sign-label {
    font-weight: 600;
    font-size: 27rpx;
  }
  .sign-action {
    font-size: 25rpx;
    font-weight: 600;
    color: #08786d;
    padding: 10rpx 0;
  }
  .sign-board {
    position: relative;
    border: 1px dashed #74ac9e;
    background: #fbfdfc;
    border-radius: 16rpx;
    margin: 8rpx 0;
  }
  .receipt-pad {
    width: 100%;
    height: 245rpx;
    display: block;
    touch-action: none;
    cursor: crosshair;
    position: relative;
  }
  .guide {
    color: #8ba19a;
    font-size: 28rpx;
    position: absolute;
    left: 0;
    top: 45%;
    text-align: center;
    width: 100%;
    pointer-events: none;
  }
  .sign-note {
    display: block;
    margin-top: 10rpx;
    font-size: 23rpx;
    color: #637c74;
  }
</style>
